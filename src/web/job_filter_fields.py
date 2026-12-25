"""Conservative, serving-only interpretation of original recruitment fields.

Numeric bands use [lower, upper); source closed ranges match by intersection.
Open source bounds remain open. Experience 0-containing ranges do not imply an
explicit no-experience offer. Missing salary periods/currencies are unsupported.
"""
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

PARSER_POLICY_VERSION=2

SALARY_OPTIONS=[{'value':v,'label':l} for v,l in [('lt10','Dưới 10 triệu VND/tháng'),('10_20','10 đến dưới 20 triệu VND/tháng'),('20_30','20 đến dưới 30 triệu VND/tháng'),('gte30','Từ 30 triệu VND/tháng'),('negotiable','Thỏa thuận / thương lượng'),('unknown','Chưa rõ mức lương')]]
EXPERIENCE_OPTIONS=[{'value':v,'label':l} for v,l in [('no_experience','Không yêu cầu kinh nghiệm'),('lt1','Dưới 1 năm'),('1_3','1 đến dưới 3 năm'),('3_5','3 đến dưới 5 năm'),('gte5','Từ 5 năm'),('unknown','Chưa rõ kinh nghiệm')]]

def normalized(value):
    return ' '.join(unicodedata.normalize('NFC',str(value or '')).casefold().split())

def overlap(lo,hi,lower,upper,open_hi=False):
    return lo < upper and (hi > lower or (hi == lower and not open_hi))

def salary(value):
    s=normalized(value)
    if s in ('thỏa thuận','thoả thuận','thương lượng','negotiable'):return 'negotiable',['negotiable']
    if not s or s in ('không','đang cập nhật','0 vnd'):return 'unknown',['unknown']
    if re.search(r'\busd\b|\$|eur',s):return 'unsupported_currency',[]
    if not re.search(r'\bvnd\b|vnđ|đồng',s):
        return ('missing_currency',[]) if re.search(r'\d',s) else ('unknown',['unknown'])
    if not re.search(r'\bmonth\b|/tháng|\btháng\b',s) or re.search(r'\byear\b|/năm|\bnăm\b|\bday\b|\bngày\b|\bhour\b|\bgiờ\b',s):return 'unsupported_period',[]
    s=re.sub(r'\s*(vnd|vnđ|đồng)\s*(month|/tháng|tháng)\s*$','',s).strip()
    number=r'(?:\d{1,3}(?:\.\d{3})+|\d+)'
    m=re.fullmatch(fr'({number})(?:\s*-\s*({number}))?',s)
    if not m:return 'unknown',['unknown']
    lo=int(m[1].replace('.',''));hi=int((m[2] or m[1]).replace('.',''))
    if lo<=0 or hi<lo:return 'unknown',['unknown']
    return 'numeric',[name for name,a,b in [('lt10',0,10e6),('10_20',10e6,20e6),('20_30',20e6,30e6),('gte30',30e6,float('inf'))] if overlap(lo,hi,a,b)]

def experience(value):
    s=normalized(value)
    if s in ('không yêu cầu kinh nghiệm','không cần kinh nghiệm','chưa có kinh nghiệm'):return 'explicit_none',['no_experience']
    if s=='không' or not s:return 'unknown',['unknown']
    m=re.fullmatch(r'(từ |trên |hơn |dưới |< |lên đến )?(\d+(?:,\d+)?)(?:\s*-\s*(\d+(?:,\d+)?))?\s*năm(?: kinh nghiệm)?',s)
    if not m:return 'unknown',['unknown']
    prefix=m[1] or '';lo=float(m[2].replace(',','.'));hi=float((m[3] or m[2]).replace(',','.'));open_hi=False
    if hi<lo:return 'unknown',['unknown']
    if prefix in ('trên ','hơn ','từ ') and not m[3]:hi=float('inf')
    if prefix in ('dưới ','< ','lên đến '):hi=lo;lo=0;open_hi=prefix!='lên đến '
    return 'numeric',[name for name,a,b in [('lt1',0,1),('1_3',1,3),('3_5',3,5),('gte5',5,float('inf'))] if overlap(lo,hi,a,b,open_hi)]

class JobFilterFields:
    def __init__(self,root):self.root=Path(root)
    def snapshot(self):
        try:
            pointer=json.loads((self.root/'current.json').read_text())
            run=pointer['run_id']
            if not isinstance(run,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',run):raise ValueError('Invalid filter snapshot')
            return self.root/'runs'/run
        except (ValueError,KeyError,TypeError) as error:raise FileNotFoundError('Invalid job filter pointer') from error
    def connect(self):
        snapshot=self.snapshot()
        try:
            meta=json.loads((snapshot/'manifest.json').read_text())
            current=json.loads((self.root.parent/'search_index'/'current.json').read_text())['run_id']
            if meta.get('index_run')!=current:raise ValueError('Job filter snapshot is stale')
            if meta.get('version')!=2 or meta.get('parser_policy_version')!=PARSER_POLICY_VERSION or meta.get('rows')!=606878:raise ValueError('Incomplete job filter data')
        except (ValueError,KeyError,TypeError) as error:raise FileNotFoundError('Job filter snapshot unavailable') from error
        return sqlite3.connect((snapshot/'filters.sqlite3').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    def options(self):
        try:
            conn=self.connect()
            try:education=[{'value':r[0],'label':r[1]} for r in conn.execute('SELECT value,label FROM education ORDER BY label')]
            finally:conn.close()
            return dict(advanced_filters_available=True,salary_options=SALARY_OPTIONS,experience_options=EXPERIENCE_OPTIONS,education_options=education)
        except (OSError,ValueError,sqlite3.Error):return dict(advanced_filters_available=False,salary_options=SALARY_OPTIONS,experience_options=EXPERIENCE_OPTIONS,education_options=[])
    def attach(self,conn):
        check=self.connect()
        try:path=check.execute('PRAGMA database_list').fetchone()[2]
        finally:check.close()
        conn.execute('ATTACH DATABASE ? AS jobfilters',(Path(path).as_uri()+'?mode=ro&immutable=1',))
    def mongo_predicates(self,salary_band='',experience_band='',education=''):
        conn=self.connect();out={}
        try:
            for field,band in [('salary',salary_band),('experience_level',experience_band)]:
                if band:out[field]={'$in':[json.loads(r[0]) for r in conn.execute('SELECT raw FROM facets WHERE field=? AND band=?',(field,band))]}
            if education:out['education_level']={'$in':[json.loads(r[0]) for r in conn.execute("SELECT raw FROM facets WHERE field='education_level' AND band=?",(normalized(education),))]}
        finally:conn.close()
        from bson import BSON
        if len(BSON.encode(out))>4*1024*1024:raise ValueError('Bộ lọc vượt giới hạn kích thước an toàn.')
        return out


def sql_predicates(salary_band='',experience_band='',education=''):
    clauses=[];values=[]
    for field,band in [('salary_band',salary_band),('experience_band',experience_band)]:
        if band:
            clauses.append(f"EXISTS (SELECT 1 FROM jobfilters.members f WHERE f.job_id=j.job_id AND f.field=? AND f.band=?)");values.extend((field,band))
    if education:
        clauses.append('EXISTS (SELECT 1 FROM jobfilters.members f WHERE f.job_id=j.job_id AND f.field=? AND f.band=?)');values.extend(('education',normalized(education)))
    return clauses,values
