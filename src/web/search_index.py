"""Read-only serving adapter for Spark-generated historical title postings."""
from src.web.industry_labels import clean_label, industry_key
from threading import Lock
import json
from pathlib import Path
import re
import sqlite3
import time
from src.search_terms import fold, terms
from src.web.canonical_mapping import CanonicalMapping


class SearchIndex:
    def __init__(self, root):
        self.root=Path(root)
        self.mapping=CanonicalMapping(self.root.parent/"canonical_serving")
        from src.web.job_filter_fields import JobFilterFields
        self.job_filters=JobFilterFields(self.root.parent/'product_job_filters')
        self._industry_lock = Lock()
        self._industry_run = None
        self._aliases = {}

    def manifest(self):
        try:
            run=json.loads((self.root/'current.json').read_text())['run_id']
            if not isinstance(run,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',run):return None
            meta=json.loads((self.root/'runs'/run/'manifest.json').read_text())
            if meta.get('rows')!=606878 or meta.get('title_tokenizer')!='nfc_casefold_alnum_plus_hash_v1':return None
            if not (self.root/'runs'/run/'search.sqlite3').is_file():return None
            return meta
        except (OSError,ValueError,KeyError):return None

    def connect(self):
        meta=self.manifest()
        if not meta:raise FileNotFoundError('Historical search index is unavailable')
        conn=sqlite3.connect((self.root/'runs'/meta['run_id']/'search.sqlite3').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
        deadline=time.monotonic()+3.0
        conn.set_progress_handler(lambda:int(time.monotonic()>deadline),10000)
        return conn,meta

    @staticmethod
    def statement(q='',company='',location='',industry='',year=None,after=0,limit=51,scan=False,industry_values=None,salary_band='',experience_band='',education='',representative_only=False):
        keys=terms(q)
        if len(keys)>8:raise ValueError('Nhập tối đa 8 từ khóa tiêu đề hoặc chọn tìm trong nội dung.')
        values=[];clauses=['j.job_id > ?'];tail=[int(after or 0)]
        order_by = 'j.job_id'
        if scan:
            source='jobs j'
            for key in keys:clauses.append('instr(j.title_terms,?) > 0');tail.append(' '+key+' ')
        elif keys:
            hits=' INTERSECT '.join('SELECT job_id FROM postings WHERE term=?' for _ in keys)
            source=f'jobs j JOIN ({hits}) hits ON hits.job_id=j.job_id';values.extend(keys)
        elif salary_band or education or experience_band:
            # Start with the ordered (field, band, job_id) index. A salary band
            # is considerably more selective than a typical experience band.
            from src.web.job_filter_fields import normalized
            if salary_band:
                field, band, salary_band = 'salary_band', salary_band, ''
            elif education:
                field, band, education = 'education', normalized(education), ''
            else:
                field, band, experience_band = 'experience_band', experience_band, ''
            source = 'jobfilters.members m CROSS JOIN jobs j ON j.job_id=m.job_id'
            clauses = ['m.field=?', 'm.band=?', 'm.job_id > ?']
            values.extend((field, band))
            order_by = 'm.job_id'
        else:source='jobs j'
        for name,value in [('company_key',company),('location_key',location)]:
            if value:
                escaped=fold(value).replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
                clauses.append(f"j.{name} LIKE ? ESCAPE '\\'");tail.append('%'+escaped+'%')
        if industry:
            labels=industry_values or [industry]
            clauses.append('j.industry IN ('+','.join('?' for _ in labels)+')');tail.extend(labels)
        if year is not None:clauses.append('j.year=?');tail.append(int(year))
        if representative_only:
            clauses.append("EXISTS (SELECT 1 FROM canonicalmap.mapping cm WHERE cm.id=j.job_id AND cm.is_auto_canonical=1)")
        from src.web.job_filter_fields import sql_predicates
        extra,extra_values=sql_predicates(salary_band,experience_band,education)
        clauses.extend(extra);tail.extend(extra_values)
        sql=f'SELECT j.job_id FROM {source} WHERE '+ ' AND '.join(clauses)+' ORDER BY '+order_by
        values.extend(tail)
        if limit is not None:sql+=' LIMIT ?';values.append(int(limit))
        return sql,values

    def search(self,**kwargs):
        conn,meta=self.connect()
        try:
            if kwargs.get("representative_only"):self.mapping.attach(conn)
            if any(kwargs.get(k) for k in ('salary_band','experience_band','education')):self.job_filters.attach(conn)
            if kwargs.get('industry'):kwargs['industry_values']=self.industry_aliases(kwargs['industry'])
            sql,values=self.statement(**kwargs)
            return [r[0] for r in conn.execute(sql,values)],meta
        finally:conn.close()

    def industry_counts(self):
        conn,_=self.connect()
        try:return dict(conn.execute("SELECT value,count FROM facets WHERE field='job_industry'"))
        finally:conn.close()

    def location_suggestions(self, limit=100):
        """Offer observed province labels only, without manufacturing a district hierarchy."""
        from src.web.province_labels import province_options
        conn,_=self.connect()
        try:
            rows=conn.execute("SELECT value,count FROM facets WHERE field='location' AND length(value) BETWEEN 2 AND 60")
            return province_options(rows, limit=limit)
        finally:conn.close()

    def industry_aliases(self, value):
        meta = self.manifest()
        if not meta:
            raise FileNotFoundError('Historical search index is unavailable')
        with self._industry_lock:
            if self._industry_run != meta['run_id']:
                aliases = {}
                for label in self.industry_counts():
                    aliases.setdefault(industry_key(label), []).append(label)
                self._aliases = aliases
                self._industry_run = meta['run_id']
            return sorted(self._aliases.get(industry_key(value), [clean_label(value)]))

    def ranked(self, q, **kwargs):
        from src.web.bm25 import ranked_search
        conn,meta=self.connect()
        try:
            if kwargs.get('representative_only'):self.mapping.attach(conn)
            if meta.get('schema_version')!=2:raise FileNotFoundError('BM25 index unavailable')
            if any(kwargs.get(k) for k in ('salary_band','experience_band','education')):self.job_filters.attach(conn)
            if kwargs.get('industry'):kwargs['industry_values']=self.industry_aliases(kwargs['industry'])
            rows,scope=ranked_search(conn,meta,q,**kwargs)
            return rows,meta,scope
        finally:conn.close()
