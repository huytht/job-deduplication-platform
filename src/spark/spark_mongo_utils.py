"""Shared Spark and Mongo plumbing for the Tinix Milestone 1 jobs."""
from contextlib import contextmanager
import csv
import os
from pathlib import Path
from threading import Event, Thread
from time import perf_counter

from pyspark.sql import SparkSession

DB = "tinix"
WORK = Path("outputs/.m1_work")
OUT = Path("outputs/benchmarks")
BLOCK = ["company_key", "year"]


def write_csv(path, fields, rows):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        writer.writerows(rows)
    tmp.replace(path)


def mongo_options(collection):
    return {"connection.uri": os.environ["MONGO_URI"], "database": DB, "collection": collection}


def read_mongo(spark, collection, schema, n=None):
    reader = (spark.read.format("mongodb").options(**mongo_options(collection))
              .option("partitioner", "com.mongodb.spark.sql.connector.read.partitioner.SamplePartitioner")
              .option("partitioner.options.partition.size", "32").schema(schema))
    if n:
        reader = reader.option("aggregation.pipeline", '[{"$match":{"cohort_min_n":{"$lte":%d}}}]' % n)
    return reader.load()


def save_mongo(df, collection):
    (df.write.format("mongodb").options(**mongo_options(collection))
     .option("operationType", "replace").option("idFieldList", "_id")
     .option("upsertDocument", "true").mode("append").save())


def start_spark(name):
    spark = SparkSession.builder.appName(name).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


def resident_bytes():
    total = 0
    for path in Path("/proc").glob("[0-9]*/status"):
        try:
            with path.open() as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        total += int(line.split()[1]) * 1024
                        break
        except (OSError, ValueError):
            continue
    return total


class Stages:
    """Measure each action; sample summed process RSS inside the dedicated container."""
    def __init__(self, spark, name):
        self.sc = spark.sparkContext
        self.path = OUT / f"{name}_stages.csv"
        self.rows = []

    @contextmanager
    def measure(self, name, limit_gib=None, timeout_s=None):
        self.sc.setJobGroup(name, name, interruptOnCancel=True)
        stop = Event()
        result = {"peak": resident_bytes(), "guard": ""}
        start = perf_counter()

        def monitor():
            while not stop.wait(0.25):
                result["peak"] = max(result["peak"], resident_bytes())
                if limit_gib and result["peak"] > limit_gib * 1024**3:
                    result["guard"] = f"RSS exceeded {limit_gib} GiB"
                if timeout_s and perf_counter() - start > timeout_s:
                    result["guard"] = f"elapsed exceeded {timeout_s}s"
                if result["guard"]:
                    self.sc.cancelJobGroup(name)
                    break

        worker = Thread(target=monitor, daemon=True)
        worker.start()
        status = "ok"
        try:
            yield
        except BaseException:
            status = "guard_abort" if result["guard"] else "failed"
            raise
        finally:
            stop.set()
            worker.join()
            self.sc.setLocalProperty("spark.jobGroup.id", None)
            self.sc.setLocalProperty("spark.job.description", None)
            self.sc.setLocalProperty("spark.job.interruptOnCancel", None)
            elapsed = round(perf_counter() - start, 3)
            rss = max(result["peak"], resident_bytes())
            self.rows.append((name, elapsed, rss, status, result["guard"]))
            write_csv(self.path, ["stage", "seconds", "peak_rss_bytes", "status", "guard"], self.rows)
            print(f"STAGE {name} {status} seconds={elapsed} rss_mib={rss/2**20:.1f} {result['guard']}", flush=True)
        if result["guard"]:
            raise RuntimeError(result["guard"])
