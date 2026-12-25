#!/bin/sh
set -eu
docker compose -f docker/docker-compose.yml run --rm --no-deps r \
  Rscript --vanilla /work/src/r/06_cluster_statistical_inference.R /work
