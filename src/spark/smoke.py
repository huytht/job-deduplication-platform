"""Read and write MongoDB through Spark Connector and export the smoke summary."""

import csv
import os
from pathlib import Path
import sys

from pyspark.sql import SparkSession, Window, functions as F, types as T

from normalization import normalize

DB_NAME = "tinix_milestone0"
NUMBERS = ("_id", "id", "year")
TEXT = (
    "job_title", "company_name", "salary", "location", "job_type", "job_industry",
    "experience_level", "education_level", "job_position", "job_description",
    "benefits", "requirements", "source_revision",
)
SCHEMA = T.StructType(
    [T.StructField(name, T.LongType()) for name in NUMBERS] +
    [T.StructField(name, T.StringType()) for name in TEXT]
)
NORMALIZE = F.udf(normalize, T.StringType())


def main():
    spark = SparkSession.builder.appName("Tinix-M0").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    uri = os.environ["MONGO_URI"]
    options = {"connection.uri": uri, "database": DB_NAME}
    try:
        jvm = spark.sparkContext._jvm
        java = jvm.java.lang.System.getProperty("java.version")
        scala = jvm.scala.util.Properties.versionNumberString()
        connector = jvm.java.lang.Thread.currentThread().getContextClassLoader().loadClass(
            "com.mongodb.spark.sql.connector.MongoTableProvider"
        ).getProtectionDomain().getCodeSource().getLocation().toString().rsplit("/", 1)[-1]
        assert spark.version == "3.5.8" and java.startswith("17.") and scala.startswith("2.12.")
        assert "mongo-spark-connector_2.12-10.7.0.jar" in connector, connector
        assert sys.version_info[:2] == (3, 11) and Path(os.environ["JAVA_HOME"], "bin/java").exists()
        print(f"RUNTIME java={java} JAVA_HOME={os.environ['JAVA_HOME']} python={sys.version.split()[0]} "
              f"spark={spark.version} scala={scala} connector={connector}", flush=True)

        raw = spark.read.format("mongodb").options(**options, collection="jobs_raw").schema(SCHEMA).load().cache()
        assert raw.count() == 1000 and raw.where(F.col("job_industry") == "IT phần mềm").count() == 250
        print("MONGODB -> PYSPARK PASS raw=1000 IT=250", flush=True)
        normalized = [NORMALIZE(F.col(name)).alias(name) for name in TEXT if name != "source_revision"]
        clean = (raw.withColumn("company_key", NORMALIZE("company_name"))
            .withColumn("title_key", NORMALIZE("job_title")).withColumn(
                "exact_hash", F.sha2(F.to_json(F.struct(
                *normalized, F.col("year").alias("year"),
                F.when(F.col("company_key").isNull() | F.col("title_key").isNull(), F.col("_id")).alias("incomplete_key_id"),
                ), {"ignoreNullFields": "false"}), 256)
            ).withColumn("exact_canonical_id", F.min("_id").over(Window.partitionBy("exact_hash"))).cache())

        (clean.write.format("mongodb").options(**options, collection="jobs_clean")
         .option("operationType", "replace").option("idFieldList", "_id")
         .option("upsertDocument", "true").mode("append").save())

        saved = spark.read.format("mongodb").options(**options, collection="jobs_clean").schema(clean.schema).load().cache()
        assert saved.count() == 1000
        assert clean.exceptAll(saved).count() == 0 and saved.exceptAll(clean).count() == 0
        print("PYSPARK -> MONGODB PASS clean=1000 roundtrip_fields=all", flush=True)

        summary = (saved.withColumn("sample_group", F.when(F.col("job_industry") == "IT phần mềm",
                                                          "IT phần mềm").otherwise("Ngành khác"))
                   .groupBy("sample_group").agg(
                       F.count("*").alias("raw_rows"),
                       F.sum(F.when(F.col("_id") == F.col("exact_canonical_id"), 1).otherwise(0)).alias("exact_canonical_rows")
                   ).withColumn("redundant_rows", F.col("raw_rows") - F.col("exact_canonical_rows"))
                   .orderBy("sample_group"))
        output = Path("outputs/smoke_summary.csv")
        rows = summary.collect()
        assert sum(row.raw_rows for row in rows) == 1000
        tmp = output.with_suffix(".csv.tmp")
        with tmp.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(summary.columns)
            writer.writerows(rows)
        tmp.replace(output)
        print(f"MONGODB -> CSV PASS rows=1000 groups={len(rows)} path={output}", flush=True)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
