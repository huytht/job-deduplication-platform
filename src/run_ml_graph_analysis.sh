#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

echo "[1/2] Running Stage 3 PySpark MLlib Triage + Full Graph Resolution + Macro Export..."
docker compose -f docker/docker-compose.yml run --rm spark \
  bash /work/src/spark/submit_spark_job.sh /work/src/spark/ml_triage_and_graph_resolution.py

echo "[2/2] Running Stage 3 Deep R Statistics (Cluster-Robust GLM, K-Means, Graph & Macro Charts)..."
docker compose -f docker/docker-compose.yml run --rm r \
  Rscript --vanilla /work/src/r/08_ml_graph_and_macro_statistics.R /work

echo "Done! Check outputs/benchmarks/stage3_*.csv, outputs/r_tables/stage3_*.csv, outputs/r_figures/stage3_*.png, and MongoDB collections auto_clusters + company_analytics."
