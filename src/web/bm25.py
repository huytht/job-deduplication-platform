"""BM25 over Spark title frequencies. AND candidates, positive scores, stable keyset."""
from src.web.industry_labels import industry_key
import base64
import hashlib
import json
import math
from src.search_terms import fold, terms
from src.web.canonical_mapping import MAPPING_RUN

K1 = 1.2
B = 0.75


def term_score(tf, length, average_length, document_frequency, documents):
    """Reference implementation. Query terms are unique, not frequency boosted."""
    idf = math.log1p((documents - document_frequency + 0.5) / (document_frequency + 0.5))
    return idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * length / average_length))


def scope_key(meta, q, company, location, industry, year, salary_band='',experience_band='',education='',representative_only=False,mapping_run_id=MAPPING_RUN):
    value = [mapping_run_id,bool(representative_only),meta['run_id'], terms(q), fold(company), fold(location), industry_key(industry), year, salary_band,experience_band,fold(education),2 if (salary_band or experience_band or education) else None]
    return hashlib.sha256(json.dumps(value,ensure_ascii=False).encode()).hexdigest()[:24]


def cursor_encode(scope, score, job_id):
    return base64.urlsafe_b64encode(json.dumps([scope,score,job_id],separators=(',',':')).encode()).decode().rstrip('=')


def cursor_decode(value, scope):
    try:
        if len(value)>240:raise ValueError()
        key,score,job_id=json.loads(base64.b64decode(value+'='*(-len(value)%4),altchars=b'-_',validate=True))
        if key!=scope or type(score) not in (int,float) or not math.isfinite(score) or score<0 or type(job_id) is not int or job_id<0:raise ValueError()
        return score,job_id
    except (ValueError,TypeError,UnicodeError) as error:
        raise ValueError('Mốc trang không hợp lệ hoặc bộ lọc/phiên chỉ mục đã thay đổi. Tìm lại từ trang đầu.') from error


def ranked_search(conn, meta, q, company='', location='', industry='', year=None, after=None, limit=51, industry_values=None,salary_band='',experience_band='',education='',representative_only=False,mapping_run_id=MAPPING_RUN):
    keys=terms(q)
    if not keys or len(keys)>8:raise ValueError('BM25 nhận từ 1 đến 8 từ khóa trong tên vị trí.')
    scope=scope_key(meta,q,company,location,industry,year,salary_band,experience_band,education,representative_only,mapping_run_id)
    boundary=cursor_decode(after,scope) if after else None
    placeholders=','.join('?' for _ in keys)
    frequencies=dict(conn.execute(f'SELECT term,df FROM term_stats WHERE term IN ({placeholders})',keys))
    if len(frequencies)!=len(keys):return [],scope
    avg=meta['title_average_length']
    cases=' '.join('WHEN ? THEN ?' for _ in keys)
    values=[]
    for key in keys:values.extend((key,math.log1p((meta['rows']-frequencies[key]+0.5)/(frequencies[key]+0.5))))
    values.append(avg)
    score=f'SUM((CASE p.term {cases} END)*p.tf*2.2/(p.tf+1.2*(0.25+0.75*j.title_length/?)))'
    clauses=[f'p.term IN ({placeholders})'];values.extend(keys)
    for field,value in [('company_key',company),('location_key',location)]:
        if value:
            escaped=fold(value).replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
            clauses.append(f"j.{field} LIKE ? ESCAPE '\\'");values.append('%'+escaped+'%')
    if industry:
        labels=industry_values or [industry]
        clauses.append('j.industry IN ('+','.join('?' for _ in labels)+')');values.extend(labels)
    if year is not None:clauses.append('j.year=?');values.append(year)
    if representative_only:clauses.append("EXISTS (SELECT 1 FROM canonicalmap.mapping cm WHERE cm.id=j.job_id AND cm.is_auto_canonical=1)")
    from src.web.job_filter_fields import sql_predicates
    extra,extra_values=sql_predicates(salary_band,experience_band,education)
    clauses.extend(extra);values.extend(extra_values)
    sql=f'WITH ranked AS (SELECT j.job_id,{score} AS score FROM postings p JOIN jobs j ON j.job_id=p.job_id WHERE '+ ' AND '.join(clauses)+' GROUP BY j.job_id HAVING count(*)=?) SELECT job_id,score FROM ranked'
    values.append(len(keys))
    if boundary:
        sql+=' WHERE score < ? OR (score = ? AND job_id > ?)';values.extend((boundary[0],boundary[0],boundary[1]))
    sql+=' ORDER BY score DESC,job_id ASC LIMIT ?';values.append(limit)
    return [{'id':row[0],'score':row[1]} for row in conn.execute(sql,values)],scope
