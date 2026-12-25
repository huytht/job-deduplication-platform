#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

echo "[1/2] Running Stage 2 PySpark comparative evaluation & 5-point scaling (read-only)..."
docker compose -f docker/docker-compose.yml run --rm spark \
  bash /work/src/spark/submit_spark_job.sh /work/src/spark/compare_text_methods_and_scaling.py

echo "[2/2] Running Stage 2 R statistical modeling & visualization..."
docker compose -f docker/docker-compose.yml run --rm r \
  Rscript --vanilla /work/src/r/07_text_methods_and_scaling.R /work

echo "Done! Check outputs/benchmarks/stage2_*.csv, outputs/r_tables/stage2_*.csv, and outputs/r_figures/stage2_*.png"
