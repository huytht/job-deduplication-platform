#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH=/work
export PYSPARK_PYTHON=python
export OPENBLAS_NUM_THREADS=1
exec spark-submit --master spark://spark-master:7077 --deploy-mode client \
  --driver-memory 1g --conf spark.driver.host=spark-client --conf spark.driver.bindAddress=0.0.0.0 \
  --conf spark.executor.memory=768m --conf spark.executor.cores=1 --conf spark.cores.max=2 \
  --conf spark.executor.instances=2 --conf spark.executorEnv.PYSPARK_PYTHON=python \
  --conf spark.executorEnv.PYTHONPATH=/work --conf spark.sql.shuffle.partitions=8 \
  --conf spark.local.dir=/tmp/tinix-mr-local --conf spark.driver.maxResultSize=256m \
  --conf spark.eventLog.enabled=true --conf spark.eventLog.dir=file:/work/outputs/search_index/events \
  src/spark/search_mapreduce.py "$@"
