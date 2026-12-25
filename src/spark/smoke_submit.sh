#!/bin/sh
set -eu
export PYTHONPATH="/work/src${PYTHONPATH:+:$PYTHONPATH}"
export PYSPARK_PYTHON=python
exec spark-submit \
  --master 'local[4]' \
  --driver-memory 6g \
  --conf spark.local.dir=/work/outputs/.spark-local \
  --conf spark.jars.ivy=/work/outputs/.ivy2 \
  --conf spark.jars.ivySettings=/work/src/spark/ivysettings.xml \
  --conf spark.sql.shuffle.partitions=16 \
  --conf spark.ui.enabled=false \
  --packages org.mongodb.spark:mongo-spark-connector_2.12:10.7.0 \
  src/spark/smoke.py
