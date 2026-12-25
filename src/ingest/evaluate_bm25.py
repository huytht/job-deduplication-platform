"""Read-only correctness and timing on a frozen historical index; no invented relevance labels."""
from collections import defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import time
from src.search_terms import terms
from src.web.search_index import SearchIndex

QUERIES=['java','python backend','kế toán','c++','nhân viên','chuyên viên kinh doanh']
ROOT=Path(__file__).resolve().parents[2]


def main():
    service=SearchIndex(ROOT/'outputs/search_index');meta=service.manifest()
    dest=ROOT/'outputs/search_index/runs'/meta['run_id']/'evaluation'
    if dest.exists():raise SystemExit('Evaluation already exists')
    dest.mkdir()
    trials=[];summaries=[];reference=[];pool={}
    for q in QUERIES:
        ids,_=service.search(q=q,limit=None)
        conn,_=service.connect();keys=terms(q);marks=','.join('?' for _ in keys)
        frequencies=dict(conn.execute(f'SELECT term,df FROM term_stats WHERE term IN ({marks})',keys))
        scores=defaultdict(float);seen=defaultdict(set)
        for term,job_id,tf,length in conn.execute(f'SELECT p.term,p.job_id,p.tf,j.title_length FROM postings p JOIN jobs j ON j.job_id=p.job_id WHERE p.term IN ({marks})',keys):
            idf=math.log(1+(meta['rows']-frequencies[term]+.5)/(frequencies[term]+.5))
            scores[job_id]+=idf*tf*2.2/(tf+1.2*(.25+.75*length/meta['title_average_length']))
            seen[job_id].add(term)
        complete=sorted(i for i in scores if len(seen[i])==len(keys))
        assert ids==complete,(q,'AND result set differs')
        expected=sorted(complete,key=lambda i:(-scores[i],i))[:21]
        ranked,_,_=service.ranked(q=q,limit=21)
        assert [r['id'] for r in ranked]==expected,(q,'independent rank differs')
        assert all(math.isclose(r['score'],scores[r['id']],rel_tol=1e-12,abs_tol=1e-12) for r in ranked)
        for repeat in range(6):
            order=['id','bm25'] if repeat%2==0 else ['bm25','id']
            for method in order:
                start=time.perf_counter()
                result=service.search(q=q,limit=21)[0] if method=='id' else [r['id'] for r in service.ranked(q=q,limit=21)[0]]
                elapsed=1000*(time.perf_counter()-start)
                assert result==(ids[:21] if method=='id' else expected)
                trials.append({'query':q,'method':method,'trial':repeat,'first':int(repeat==0),'milliseconds':elapsed,'returned':len(result)})
        for method,results in [('id',ids[:10]),('bm25',expected[:10])]:
            for rank,i in enumerate(results,1):
                title=conn.execute('SELECT title FROM jobs WHERE job_id=?',(i,)).fetchone()[0]
                reference.append({'query':q,'method':method,'rank':rank,'job_id':i,'title':title})
                pool[(q,i)]={'query':q,'job_id':i,'title':title,'relevance_0_to_3':'','note':''}
        conn.close()
        row={'query':q,'matches':len(ids),'independent_top21_equal':True,'all_ids_sha256':hashlib.sha256(json.dumps(ids).encode()).hexdigest()}
        for method in ['id','bm25']:
            times=[r['milliseconds'] for r in trials if r['query']==q and r['method']==method and not r['first']]
            row[method]={'median_ms':statistics.median(times),'min_ms':min(times),'max_ms':max(times)}
        summaries.append(row)
    def write(name,rows):
        with (dest/name).open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    write('trials.csv',trials);write('ranking_reference.csv',reference)
    blind=list(pool.values());random.Random(42).shuffle(blind);write('relevance_candidates.csv',blind)
    (dest/'summary.json').write_text(json.dumps({'queries':summaries,'trials':len(trials),'relevance_status':'awaiting_independent_judgments','scope':'title AND, Top21, same immutable snapshot, SQL vs independent Python; no HTTP or MongoDB in timing'},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summaries,ensure_ascii=False))

if __name__=='__main__':main()
