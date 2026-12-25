#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/work/src:/work/src/spark${PYTHONPATH:+:$PYTHONPATH}"
export PYSPARK_PYTHON=python
export OPENBLAS_NUM_THREADS=1

spark_master="${SPARK_MASTER:-local[4]}"
driver_memory="${SPARK_DRIVER_MEMORY:-6g}"
submit_args=(--master "$spark_master" --driver-memory "$driver_memory")

if [[ "$spark_master" == spark://* ]]; then
  submit_args+=(
    --deploy-mode client
    --conf "spark.executor.memory=${SPARK_EXECUTOR_MEMORY:-768m}"
    --conf "spark.executor.cores=${SPARK_EXECUTOR_CORES:-1}"
    --conf "spark.executor.instances=${SPARK_EXECUTOR_INSTANCES:-2}"
    --conf "spark.cores.max=${SPARK_MAX_CORES:-2}"
  )
  if [[ -n "${SPARK_DRIVER_HOST:-}" ]]; then
    submit_args+=(--conf "spark.driver.host=${SPARK_DRIVER_HOST}")
  fi
  if [[ -n "${SPARK_DRIVER_BIND_ADDRESS:-}" ]]; then
    submit_args+=(--conf "spark.driver.bindAddress=${SPARK_DRIVER_BIND_ADDRESS}")
  fi
fi

exec spark-submit \
  "${submit_args[@]}" \
  --conf spark.local.dir=/work/outputs/.spark-local \
  --conf spark.jars.ivy=/work/outputs/.ivy2 \
  --conf spark.jars.ivySettings=/work/src/spark/ivysettings.xml \
  --conf spark.sql.shuffle.partitions=48 \
  --conf spark.ui.enabled=false \
  --conf spark.eventLog.enabled=true \
  --conf spark.eventLog.dir=file:///work/outputs/.m1_work/events \
  --packages org.mongodb.spark:mongo-spark-connector_2.12:10.7.0 "$@"
