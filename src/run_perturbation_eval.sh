#!/bin/sh
set -eu
docker compose -f docker/docker-compose.yml up -d mongo
docker compose -f docker/docker-compose.yml run --rm --no-deps spark \
  bash /work/src/spark/submit_spark_job.sh /work/src/spark/perturbation_eval.py
docker compose -f docker/docker-compose.yml run --rm --no-deps r \
  Rscript /work/src/r/05_controlled_perturbation_evaluation.R
