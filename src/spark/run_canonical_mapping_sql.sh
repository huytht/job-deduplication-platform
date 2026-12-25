#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/work/src:/work/src/spark${PYTHONPATH:+:$PYTHONPATH}"
export PYSPARK_PYTHON=python
export OPENBLAS_NUM_THREADS=1
jars=(/work/outputs/.ivy2/jars/*.jar)
[[ -f "${jars[0]}" ]] || { echo 'Cached connector jars are required; no download is attempted.' >&2; exit 1; }
jar_list=$(IFS=,; echo "${jars[*]}")
exec spark-submit --master 'local[4]' --driver-memory 4g \
 --jars "$jar_list" --conf spark.ui.enabled=false \
 --conf spark.sql.shuffle.partitions=48 \
 --conf spark.local.dir=/work/outputs/.spark-local \
 /work/src/spark/canonical_mapping_sql.py "$@"
