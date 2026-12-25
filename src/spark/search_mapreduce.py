"""Build historical title postings and global facets with actual RDD MapReduce."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import operator
from pathlib import Path
import socket
import time

from pyspark import StorageLevel
from pyspark.sql import SparkSession
from src.search_terms import terms, tokens


def emit_postings(row):
    # Map: key=(term, id), value=1. reduceByKey removes repeated emissions.
    for term in terms(row.job_title):
        yield ((term, int(row.id)), 1)


def emit_term_frequencies(row):
    for term, frequency in Counter(tokens(row.job_title)).items():
        yield ((term, int(row.id)), frequency)


def emit_facets(row):
    for field in ('job_industry', 'location', 'year'):
        value = row[field]
        yield ((field, '' if value is None else str(value)), 1)


def partition_info(index, rows):
    yield index, socket.gethostname(), sum(1 for _ in rows)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source', default='/work/data/data.parquet')
    parser.add_argument('--output', required=True)
    parser.add_argument('--bm25', action='store_true')
    args=parser.parse_args()
    dest=Path(args.output)
    if dest.exists():
        raise SystemExit('Use a new output directory; existing results are never overwritten')
    dest.mkdir(parents=True)
    begin=time.perf_counter();spark=SparkSession.builder.appName('Tinix-Search-MapReduce').getOrCreate()
    spark.sparkContext.setLogLevel('WARN')
    metrics={'started_at':datetime.now(timezone.utc).isoformat(), 'app_id':spark.sparkContext.applicationId,
             'master':spark.sparkContext.master, 'partitions':8,'title_tokenizer':'nfc_casefold_alnum_plus_hash_v1'}
    try:
        source=spark.read.parquet(args.source).select('id','job_title','company_name','job_industry','location','year').repartition(8).persist(StorageLevel.DISK_ONLY)
        t=time.perf_counter();metrics['rows']=source.count();metrics['read_materialize_s']=time.perf_counter()-t
        metrics['partition_execution']=[{'partition':i,'host':h,'rows':n} for i,h,n in source.rdd.mapPartitionsWithIndex(partition_info).collect()]
        t=time.perf_counter()
        if args.bm25:
            postings=source.rdd.flatMap(emit_term_frequencies).reduceByKey(operator.add,8).map(lambda kv:(kv[0][0],kv[0][1],int(kv[1]))).persist(StorageLevel.DISK_ONLY)
            schema='term string, job_id long, tf long'
        else:
            postings=source.rdd.flatMap(emit_postings).reduceByKey(operator.add,8).map(lambda kv:(kv[0][0],kv[0][1])).persist(StorageLevel.DISK_ONLY)
            schema='term string, job_id long'
        spark.createDataFrame(postings,schema).write.mode('errorifexists').parquet(str(dest/'postings'))
        metrics['postings']=postings.count();metrics['postings_mapreduce_write_s']=time.perf_counter()-t
        if args.bm25:
            t=time.perf_counter()
            stats=postings.map(lambda row:(row[0],(1,row[2]))).reduceByKey(lambda a,b:(a[0]+b[0],a[1]+b[1]),8).map(lambda kv:(kv[0],kv[1][0],kv[1][1]))
            spark.createDataFrame(stats,'term string, df long, total_tf long').write.mode('errorifexists').parquet(str(dest/'term_stats'))
            lengths=source.rdd.map(lambda row:(int(row.id),len(tokens(row.job_title)))).persist(StorageLevel.DISK_ONLY)
            spark.createDataFrame(lengths,'job_id long, title_length long').write.mode('errorifexists').parquet(str(dest/'lengths'))
            metrics.update({'schema_version':2,'title_total_tokens':lengths.map(lambda r:r[1]).sum(),'bm25_k1':1.2,'bm25_b':0.75,'term_stats_write_s':time.perf_counter()-t})
            metrics['title_average_length']=metrics['title_total_tokens']/metrics['rows']
        t=time.perf_counter()
        facets=source.rdd.flatMap(emit_facets).reduceByKey(operator.add,8).map(lambda kv:(kv[0][0],kv[0][1],int(kv[1])))
        spark.createDataFrame(facets,'field string, value string, count long').write.mode('errorifexists').parquet(str(dest/'facets'))
        metrics['facets_mapreduce_write_s']=time.perf_counter()-t
        source.write.mode('errorifexists').parquet(str(dest/'documents'))
        metrics['spark_total_s']=time.perf_counter()-begin
        (dest/'spark_metrics.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2)+'\n')
    finally:
        spark.stop()


if __name__=='__main__':main()
