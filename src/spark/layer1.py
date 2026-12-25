"""Read all Tinix records through Spark Connector, normalize, write and verify layer 1."""

import json
import os

from pymongo import MongoClient
from pyspark import StorageLevel
from pyspark.sql import functions as F, Window

from spark_mongo_utils import DB, OUT, WORK, Stages, read_mongo, save_mongo, start_spark, write_csv
from normalization import normalize
from smoke import SCHEMA

ROWS = 606_878
PLACEHOLDERS = ["phòng nhân sự", "công ty", "nhà tuyển dụng", ".", "company confidential"]
AGENCY = r"headhunt|nhân sự|tuyển dụng hộ|recruitment|staffing|bell\s?system24|\bbpo\b|concentrix"
EXACT_FIELDS = ["company_key", "year", "title_key", "location_norm", "experience_norm",
                "job_description", "requirements"]


def main():
    spark = start_spark("Tinix-M1-layer1")
    stages = Stages(spark, "layer1")
    norm = F.udf(normalize, "string")
    try:
        with stages.measure("mongo_read_raw"):
            raw = read_mongo(spark, "jobs_raw", SCHEMA).persist(StorageLevel.DISK_ONLY)
            assert raw.count() == ROWS

        with stages.measure("normalize_exact"):
            levels = F.when(F.col("experience_level") == "Không", "unresolved").otherwise(norm("experience_level"))
            normalized = (raw.withColumn("company_key", norm("company_name"))
                          .withColumn("title_key", norm("job_title"))
                          .withColumn("location_norm", norm("location"))
                          .withColumn("experience_norm", levels)
                          .withColumn("job_description", norm("job_description"))
                          .withColumn("requirements", norm("requirements")))
            flags = F.array_compact(F.array(
                F.when(F.col("company_key").isNull(), "company_missing"),
                F.when(F.col("company_key").isin(PLACEHOLDERS), "company_placeholder"),
                F.when(~F.col("company_key").isin(PLACEHOLDERS) & F.col("company_key").rlike(AGENCY), "agency_name_hint"),
                F.when(F.col("requirements").isNull(), "requirements_missing"),
            ))
            cohorts = (spark.read.schema("id long, cohort_min_n int").option("header", True)
                       .csv(str(WORK / "cohorts.csv")))
            clean = (normalized.withColumn("quality_flags", flags)
                     .withColumn("exact_hash", F.sha2(F.to_json(F.struct(*EXACT_FIELDS), {"ignoreNullFields": "false"}), 256))
                     .withColumn("exact_canonical_id", F.min("id").over(Window.partitionBy("exact_hash")))
                     .join(F.broadcast(cohorts), "id", "left")
                     .fillna({"cohort_min_n": ROWS})
                     .persist(StorageLevel.DISK_ONLY))
            assert clean.count() == ROWS

        with stages.measure("exact_summary"):
            groups = (clean.groupBy("exact_hash", "exact_canonical_id", "company_key", "year")
                      .agg(F.count("*").alias("cluster_size")))
            duplicates = groups.where("cluster_size > 1").persist(StorageLevel.DISK_ONLY)
            dup_rows = duplicates.agg(F.count("*").alias("duplicate_clusters"),
                                      F.sum(F.col("cluster_size") - 1).alias("redundant")).first()
            quality = clean.agg(
                *[F.count(F.when(F.array_contains("quality_flags", f), 1)).alias(f)
                  for f in ("company_missing", "company_placeholder", "agency_name_hint", "requirements_missing")],
                F.count(F.when(F.col("experience_norm") == "unresolved", 1)).alias("experience_unresolved"),
                F.count(F.when(F.col("cohort_min_n") == 10000, 1)).alias("cohort_10k"),
                F.count(F.when(F.col("cohort_min_n") <= 100000, 1)).alias("cohort_100k"),
                F.count(F.when((F.col("cohort_min_n") == 10000) &
                               (F.col("job_industry") == "IT phần mềm"), 1)).alias("it_10k"),
            ).first()
            assert (quality.company_missing, quality.experience_unresolved,
                    quality.cohort_10k, quality.cohort_100k, quality.it_10k) == (106, 19453, 10000, 100000, 1962)
            result = {"rows": ROWS, "exact_clusters_including_singletons": ROWS - dup_rows.redundant,
                      **dup_rows.asDict(), **quality.asDict()}
            write_csv(OUT / "layer1_summary.csv", list(result), [list(result.values())])
            write_csv(OUT / "exact_clusters.csv", duplicates.columns,
                      (tuple(row) for row in duplicates.orderBy(F.desc("cluster_size"), "exact_canonical_id").toLocalIterator()))
            print("LAYER1", json.dumps(result, ensure_ascii=False), flush=True)

        with stages.measure("mongo_write_clean"):
            save_mongo(clean, "jobs_clean")
            with MongoClient(os.environ["MONGO_URI"]) as mongo:
                mongo[DB].jobs_clean.create_index([("company_key", 1), ("year", 1)])
                mongo[DB].jobs_clean.create_index("cohort_min_n")

        with stages.measure("mongo_verify_concentrix"):
            with MongoClient(os.environ["MONGO_URI"]) as mongo:
                collection = mongo[DB].jobs_clean
                assert collection.count_documents({}) == ROWS
                query = {"company_key": "công ty tnhh vietnam concentrix services", "year": 2025}
                members = list(collection.find(query, {"_id": 1, "exact_canonical_id": 1, "job_title": 1}).sort("_id"))
                assert len(members) == 1321
                examples = {}
                for member in members:
                    examples.setdefault(member["exact_canonical_id"], []).append(member["_id"])
                assert all(key == min(ids) for key, ids in examples.items())
                canonical, ids = next((k, ids) for k, ids in examples.items() if len(ids) > 1)
                result = {"rows": len(members), "canonical_count": len(examples),
                          "example_canonical_id": canonical, "example_member_count": len(ids), "example_member_ids": ids[:8]}
                (OUT / "concentrix_2025.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
                print("CONCENTRIX PASS", json.dumps(result), flush=True)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
