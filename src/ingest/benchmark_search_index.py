"""Matched title-token scan vs postings, same snapshot and complete result IDs."""
import csv
import hashlib
import json
from pathlib import Path
import sqlite3
import statistics
import time
from src.web.search_index import SearchIndex

ROOT=Path(__file__).resolve().parents[2]


def main():
    service=SearchIndex(ROOT/'outputs/search_index');meta=service.manifest()
    if not meta:raise SystemExit('Activate the verified index first')
    run=ROOT/'outputs/search_index/runs'/meta['run_id'];out=run/'benchmark';out.mkdir(exist_ok=False)
    conn=sqlite3.connect((run/'search.sqlite3').as_uri()+'?mode=ro&immutable=1',uri=True)
    queries=['java','python','kế toán','c++','nhân viên'];trials=[];summary=[]
    try:
        for query in queries:
            reference=None;groups={'scan':[],'index':[]}
            for repeat in range(6):
                for method in (['scan','index'] if repeat%2==0 else ['index','scan']):
                    sql,params=service.statement(q=query,limit=None,scan=method=='scan')
                    start=time.perf_counter();ids=[r[0] for r in conn.execute(sql,params)];elapsed=(time.perf_counter()-start)*1000
                    signature=hashlib.sha256(','.join(map(str,ids)).encode()).hexdigest()
                    if reference is None:reference=signature
                    if signature!=reference:raise RuntimeError('Different complete results for '+query)
                    trials.append({'query':query,'repeat':repeat,'phase':'first' if repeat==0 else 'warm','method':method,'milliseconds':round(elapsed,6),'matches':len(ids),'result_sha256':signature})
                    if repeat:groups[method].append(elapsed)
            row={'query':query,'matches':len(ids),'result_sha256':reference}
            for method,values in groups.items():
                row.update({method+'_median_ms':round(statistics.median(values),3),method+'_min_ms':round(min(values),3),method+'_max_ms':round(max(values),3)})
            summary.append(row)
        with (out/'trials.csv').open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(trials[0]));writer.writeheader();writer.writerows(trials)
        result={'scope':'Same immutable historical snapshot, all matching IDs, AND title tokens. First calls separate, five alternating warm pairs/query. No Mongo/HTTP/tunnel/concurrent-load timing.','run_id':meta['run_id'],'all_results_equal':True,'trials':len(trials),'summary':summary}
        (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False))
    finally:conn.close()


if __name__=='__main__':main()
