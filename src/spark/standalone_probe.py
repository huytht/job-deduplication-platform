"""Small no-write check that a Spark job runs on multiple Standalone workers."""

import socket
import time

from pyspark.sql import SparkSession


def inspect_partition(values):
    values = list(values)
    time.sleep(0.25)
    yield socket.gethostname(), len(values), sum(values)


def main():
    spark = SparkSession.builder.appName("Tinix-Standalone-Probe").getOrCreate()
    try:
        spark.sparkContext.setLogLevel("ERROR")
        rows = spark.sparkContext.parallelize(range(10_000), 8).mapPartitions(inspect_partition).collect()
        workers = sorted({row[0] for row in rows})
        total_rows = sum(row[1] for row in rows)
        total_sum = sum(row[2] for row in rows)

        print(f"SPARK_STANDALONE_PROBE workers={workers} partitions={len(rows)}")
        print(f"SPARK_STANDALONE_PROBE rows={total_rows} sum={total_sum}")

        if len(workers) < 2:
            raise RuntimeError(f"Expected tasks on two workers; observed {workers}")
        if total_rows != 10_000 or total_sum != sum(range(10_000)):
            raise RuntimeError("Distributed aggregate does not match the known result")
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
