"""Benchmark the three Tinix matching methods on the frozen nested cohorts."""

import argparse
import json
import os

from pymongo import MongoClient
from pyspark.ml.feature import HashingTF, MinHashLSH
from pyspark.ml.functions import vector_to_array
from pyspark.sql import functions as F, types as T

from spark_mongo_utils import DB, OUT, WORK, Stages, read_mongo, save_mongo, start_spark, write_csv

FULL = 606_878
SEED = 42
TABLES = 8
DIMENSIONS = 2**18
JACCARD = 0.80
MAX_BUCKET = 200
REF_BLOCK = 100
MAX_JOIN_HITS = 25_000_000
MAX_REFERENCE_PAIRS = 1_000_000
IDS = ["id_low", "id_high"]
BUCKET = ["block_key", "hash_table_idx", "hash_val"]
SCHEMA = T.StructType([
    *[T.StructField(c, T.LongType()) for c in ("id", "year", "exact_canonical_id")],
    *[T.StructField(c, T.StringType()) for c in (
        "company_key", "title_key", "job_industry", "job_description", "requirements",
        "exact_hash", "location_norm", "experience_norm",
    )],
    T.StructField("quality_flags", T.ArrayType(T.StringType())),
])
EXP_BEFORE = r"\bkinh nghiệm\s*(?:làm việc\s*)?(?:(?:từ|trên|ít nhất|tối thiểu|khoảng|hơn)\s+)?(\d{1,2}(?:[.,]\d+)?(?:\s*[-–]\s*\d{1,2}(?:[.,]\d+)?)?)\s*năm\b"
EXP_AFTER = r"\b(\d{1,2}(?:[.,]\d+)?(?:\s*[-–]\s*\d{1,2}(?:[.,]\d+)?)?)\s*năm\s+(?:kinh nghiệm|làm việc)\b"


def disk(df):
    # Materialize to SSD and truncate lineage before reusing a wide Spark plan.
    return df.checkpoint(eager=True)


def total_pairs(groups):
    return int(groups.select(F.sum(F.col("n") * (F.col("n") - 1) / 2)).first()[0] or 0)


def self_pairs(frame, keys):
    a, b = frame.alias("a"), frame.alias("b")
    return (a.join(b, keys).where(F.col("a.id") < F.col("b.id"))
            .select(F.col("a.id").alias("id_low"), F.col("b.id").alias("id_high")))


def tokens(frame):
    text = F.concat_ws(" ", "title_key", "job_description", "requirements")
    words = F.split(F.regexp_replace(text, r"[^\p{L}\p{N}+#]+", " "), " ")
    return frame.withColumn("tokens", F.array_distinct(F.filter(words, lambda w: w.rlike(r"[\p{L}\p{N}]"))))


def score(pairs, base):
    left = base.select(F.col("id").alias("id_low"), F.col("tokens").alias("tokens_l"))
    right = base.select(F.col("id").alias("id_high"), F.col("tokens").alias("tokens_r"))
    return (pairs.join(left, "id_low").join(right, "id_high")
            .where(F.least(F.size("tokens_l"), F.size("tokens_r")) * 5 >=
                   F.greatest(F.size("tokens_l"), F.size("tokens_r")) * 4)
            .withColumn("intersection_n", F.size(F.array_intersect("tokens_l", "tokens_r")))
            .withColumn("union_n", F.size("tokens_l") + F.size("tokens_r") - F.col("intersection_n"))
            .where(F.col("intersection_n") * 5 >= F.col("union_n") * 4)
            .select(*IDS, (F.col("intersection_n") / F.col("union_n")).alias("jaccard")))


def attach_rules(pairs, attrs):
    names = ("location_norm", "experience_norm", "exp_years", "is_it", "title_key")
    def side(suffix, id_name):
        return attrs.select(F.col("id").alias(id_name), *[F.col(c).alias(f"{c}_{suffix}") for c in names])

    joined = pairs.join(side("l", "id_low"), "id_low").join(side("r", "id_high"), "id_high")
    def differs(c):
        left, right = F.col(f"{c}_l"), F.col(f"{c}_r")
        return left.isNotNull() & right.isNotNull() & (left != right)

    flags = F.array_compact(F.array(
        F.when(differs("location_norm"), "location_diff"),
        F.when(F.col("experience_norm_l").isNull() | F.col("experience_norm_r").isNull() |
               (F.col("experience_norm_l") == "unresolved") | (F.col("experience_norm_r") == "unresolved"),
               "experience_unresolved"),
        F.when(differs("experience_norm") & (F.col("experience_norm_l") != "unresolved") &
               (F.col("experience_norm_r") != "unresolved"), "experience_diff"),
        F.when((F.size("exp_years_l") > 0) & (F.size("exp_years_r") > 0) &
               (F.col("exp_years_l") != F.col("exp_years_r")), "requirement_exp_years_diff"),
    ))
    return (joined.withColumn("flags", flags)
            .withColumn("passes_attributes", F.size("flags") == 0)
            .withColumn("status", F.when(F.col("passes_attributes"), "high")
                        .otherwise("review_needed")))


def attributes(base):
    values = F.array_union(
        F.regexp_extract_all(F.coalesce("requirements", F.lit("")), F.lit(EXP_BEFORE), 1),
        F.regexp_extract_all(F.coalesce("requirements", F.lit("")), F.lit(EXP_AFTER), 1),
    )
    years = F.transform(values, lambda v: F.regexp_replace(
        F.regexp_replace(F.translate(v, ",–", ".-"), r"\s+", ""), r"\b0+(?=\d)", ""))
    return base.select("id", "location_norm", "experience_norm", "is_it", "title_key",
                       F.array_sort(F.array_distinct(years)).alias("exp_years"))


def run(spark, n, exact_only, stages, m):
    sub = f"n{n}"
    pair_path = OUT / "pair_results" / sub
    run_id = f"tinix-m1-{n}"
    guard = {"limit_gib": 9, "timeout_s": 600} if n == FULL else {"limit_gib": 8, "timeout_s": 300}

    with stages.measure("mongo_read_clean"):
        source = disk(read_mongo(spark, "jobs_clean", SCHEMA, None if n == FULL else n))
        assert source.count() == n

    with stages.measure("exact_hash"):
        # Only global canonicals found within the benchmark input are eligible for blocking.
        groups = disk(source.groupBy("exact_hash").agg(F.min("exact_canonical_id").alias("rep"),
                                                       F.count("*").alias("n"),
                                                       F.max((F.col("job_industry") == "IT phần mềm").cast("int")).alias("is_it")))
        totals = groups.agg(F.count("*").alias("classes"), F.count(F.when(F.col("n") > 1, 1)).alias("dup")).first()
        canon = disk(source.where(F.col("id") == F.col("exact_canonical_id"))
                     .join(groups.select("rep", "is_it"), source.id == F.col("rep")).drop("rep"))
        reps_n = canon.count()
        m.update(representatives=reps_n, exact_duplicate_clusters=totals.dup,
                 exact_redundant=n - totals.classes, canonical_outside_cohort=totals.classes - reps_n)

    with stages.measure("blocking"):
        reps = disk(canon.filter(~F.array_contains("quality_flags", "company_missing") &
                                 ~F.array_contains("quality_flags", "company_placeholder"))
                    .withColumn("block_key", F.struct("company_key", "year"))
                    .select("id", "block_key", "is_it", "title_key", "job_description", "requirements",
                            "location_norm", "experience_norm"))
        m["blocking_eligible_representatives"] = reps.count()
        n_per_block = reps.groupBy("block_key").agg(F.count("*").alias("n"))
        m["blocking_pairs"] = total_pairs(n_per_block)
        m["blocking_reduction"] = 1 - m["blocking_pairs"] / m["raw_pairs"]

    if exact_only:
        m["lsh_status"] = "skipped_by_100k_gate"
        return

    with stages.measure("feature_preparation", **guard):
        groups_with_pairs = n_per_block.where("n > 1").select("block_key")
        base = disk(tokens(reps.join(groups_with_pairs, "block_key")).where(F.size("tokens") > 0))
        m["feature_rows"] = base.count()
        attrs = disk(attributes(base))
        attrs.count()

    ref = None
    if n == 10_000:
        with stages.measure("exact_jaccard", **guard):
            allowed = (base.groupBy("block_key").agg(F.count("*").alias("n"))
                       .where(F.col("n").between(2, REF_BLOCK)))
            m["reference_pairs"] = total_pairs(allowed)
            assert 0 < m["reference_pairs"] <= MAX_REFERENCE_PAIRS
            ref = disk(score(self_pairs(base.select("id", "block_key").join(allowed.select("block_key"), "block_key"),
                                        ["block_key"]), base))
            m["reference_positive"] = ref.count()
            assert m["reference_positive"] > 0
            ref.write.mode("overwrite").parquet(str(pair_path / "exact_jaccard_reference"))

    with stages.measure("lsh_buckets", **guard):
        features = HashingTF(inputCol="tokens", outputCol="features", numFeatures=DIMENSIONS, binary=True)
        vectors = features.transform(base.select("id", "block_key", "tokens")).select("id", "block_key", "features")
        model = MinHashLSH(inputCol="features", outputCol="hashes", numHashTables=TABLES, seed=SEED).fit(vectors)
        signatures = disk(model.transform(vectors).select("id", "block_key",
                          F.posexplode("hashes").alias("hash_table_idx", "hash_vector"))
                          .withColumn("hash_val", vector_to_array("hash_vector")[0].cast("long")).drop("hash_vector"))
        signatures.count()
        sizes = disk(signatures.groupBy(*BUCKET).agg(F.count("*").alias("n")))
        oversized = sizes.where(F.col("n") > MAX_BUCKET)
        m["cut_buckets"] = oversized.count()
        m["cut_bucket_hits"] = oversized.agg(F.sum("n")).first()[0] or 0
        m["cut_affected_records"] = signatures.join(oversized.select(*BUCKET), BUCKET).select("id").distinct().count()
        flat = oversized.select("block_key.*", "hash_table_idx", "hash_val", "n").orderBy(F.desc("n"))
        write_csv(OUT / f"{sub}_oversized_buckets.csv", flat.columns, (tuple(row) for row in flat.toLocalIterator()))
        eligible = sizes.where(F.col("n").between(2, MAX_BUCKET))
        m["lsh_bucket_pair_hits"] = total_pairs(eligible)
        print(f"BUCKETS n={n} hits={m['lsh_bucket_pair_hits']} cut={m['cut_buckets']}", flush=True)
        if m["lsh_bucket_pair_hits"] > MAX_JOIN_HITS:
            m["lsh_status"] = "stopped_before_join_pair_budget"
            return

    with stages.measure("lsh_join_score_rules", **guard):
        keys = eligible.select(*BUCKET)
        pairs = disk(self_pairs(signatures.join(keys, BUCKET), BUCKET).dropDuplicates(IDS))
        m["lsh_candidate_pairs"] = pairs.count()
        scored = disk(score(pairs, base))
        m["lsh_jaccard_before"] = scored.count()
        scored.write.mode("overwrite").parquet(str(pair_path / "before_attributes"))
        flagged = disk(attach_rules(scored, attrs))
        high = flagged.where("passes_attributes")
        counts = flagged.agg(F.count(F.when(F.col("passes_attributes"), 1)).alias("high")).first()
        m["lsh_after_attributes"] = counts.high
        m["lsh_review_needed"] = m["lsh_jaccard_before"] - counts.high
        flagged.write.mode("overwrite").parquet(str(pair_path / "after_attributes"))
        m["lsh_candidate_reduction"] = round(1 - m["lsh_candidate_pairs"] / m["raw_pairs"], 10)
        if ref is not None:
            m["reference_found_before"] = ref.join(scored.select(*IDS), IDS, "left_semi").count()
            m["reference_found_after"] = ref.join(high.select(*IDS), IDS, "left_semi").count()
            m["relative_recall_before"] = m["reference_found_before"] / m["reference_positive"]
            m["relative_recall_after"] = m["reference_found_after"] / m["reference_positive"]

    with stages.measure("candidate_selection", **guard):
        it = flagged.where((F.col("is_it_l") == 1) | (F.col("is_it_r") == 1))
        candidates = it.withColumn("candidate_source", F.lit("minhash_lsh"))
        if ref is not None:
            reference_cases = (ref.join(candidates.select(*IDS), IDS, "left_anti")
                               .join(flagged.select(*IDS, "passes_attributes"), IDS, "left")
                               .select(*IDS, "jaccard", F.col("passes_attributes").isNotNull().alias("seen_by_lsh")))
            missing = (attach_rules(reference_cases, attrs)
                       .withColumn("candidate_source", F.when(F.col("seen_by_lsh"), "minhash_lsh_validation")
                                   .otherwise("exact_jaccard_only")).drop("seen_by_lsh"))
            candidates = candidates.unionByName(missing)

        candidates = disk(candidates.withColumn("run_id", F.lit(run_id))
                          .withColumn("_id", F.concat_ws(":", "run_id", *IDS)))
        m["mongo_candidates_expected"] = candidates.count()

    with stages.measure("mongo_write_candidates", **guard):
        with MongoClient(os.environ["MONGO_URI"]) as mongo:
            collection = mongo[DB].duplicate_candidates
            collection.create_index([("run_id", 1), ("id_low", 1), ("id_high", 1)], unique=True)
            if m["mongo_candidates_expected"]:
                save_mongo(candidates, "duplicate_candidates")
            assert collection.count_documents({"run_id": run_id}) == m["mongo_candidates_expected"]

    with stages.measure("csv_export"):
        cols = ["run_id", *IDS, "jaccard", "passes_attributes", "status", "flags", "title_key_l", "title_key_r"]
        csv_data = (candidates.where(F.col("candidate_source") == "minhash_lsh")
                    .withColumn("flags", F.concat_ws("|", "flags")).select(*cols).orderBy(*IDS))
        m["it_candidates"] = csv_data.count()
        write_csv(OUT / f"it_candidates_{n}.csv", cols, (tuple(row) for row in csv_data.coalesce(1).toLocalIterator()))
    m["lsh_status"] = "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int, choices=[10_000, 100_000, FULL])
    ap.add_argument("--exact-only", action="store_true")
    args = ap.parse_args()
    spark = start_spark(f"Tinix-M1-n{args.n}")
    spark.sparkContext.setCheckpointDir(str(WORK / "checkpoints" / f"n{args.n}"))
    stages = Stages(spark, f"n{args.n}")
    path = OUT / f"n{args.n}_metrics.csv"
    m = {"n": args.n, "raw_pairs": args.n * (args.n - 1) // 2, "lsh_status": "started"}
    try:
        run(spark, args.n, args.exact_only, stages, m)
    except Exception as exc:
        m["lsh_status"] = "guard_abort" if any(row[3] == "guard_abort" for row in stages.rows) else "failed"
        m["failure"] = str(exc).splitlines()[0][:300]
        raise
    finally:
        write_csv(path, list(m), [list(m.values())])
        print("BENCHMARK", json.dumps(m, ensure_ascii=False), flush=True)
        spark.stop()


if __name__ == "__main__":
    main()
