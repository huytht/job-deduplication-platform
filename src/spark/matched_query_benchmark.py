"""Matched query benchmark: on-demand Tinix dedup summary vs materialized summary.

The measured request is the top ten ``(company_key, year)`` groups by records
removed after the exact-hash + MinHashLSH + attribute-rule + graph stages. The
raw arm recomputes that result from the fixed 10k cohort in the source Parquet.
The materialized arm reads the same summary, written once to a new Parquet path.
No MongoDB connection, source mutation, Spark cache, or project output overwrite.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any

from pyspark.ml.feature import HashingTF, MinHashLSH
from pyspark.ml.functions import vector_to_array
from pyspark.sql import SparkSession, Window, functions as F, types as T

from benchmark import (
    DIMENSIONS,
    JACCARD,
    MAX_BUCKET,
    SEED,
    TABLES,
    attach_rules,
    attributes,
    disk,
    score,
    self_pairs,
    tokens,
)
from layer1 import EXACT_FIELDS, PLACEHOLDERS
from normalization import normalize
from ml_triage_and_graph_resolution import _connected_components

FULL_SOURCE = Path("/work/data/data.parquet")
COHORTS = Path("/work/outputs/.m1_work/cohorts.csv")
RAW_COLUMNS = [
    "id", "year", "job_title", "company_name", "location", "experience_level",
    "job_description", "requirements", "job_industry", "salary", "benefits",
    "education_level",
]
SUMMARY_COLUMNS = [
    "company_key", "year", "raw_rows", "exact_unique", "after_graph_unique",
    "exact_redundant", "near_redundant", "auto_removed",
]
SUMMARY_SCHEMA = T.StructType([
    T.StructField("company_key", T.StringType(), True),
    T.StructField("year", T.LongType(), True),
    *[T.StructField(c, T.LongType(), False) for c in SUMMARY_COLUMNS[2:]],
])
COHORT_SCHEMA = T.StructType([
    T.StructField("id", T.LongType(), False),
    T.StructField("cohort_min_n", T.IntegerType(), False),
])
MAX_BUCKET_PAIR_HITS = 3_000_000
EXPECTED_ROWS = 10_000
EXPECTED_IT_ROWS = 1_962
PLACEHOLDER_KEYS = list(PLACEHOLDERS)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def result_hash(rows: list[dict[str, Any]]) -> str:
    return hashlib.sha256(canonical_json(rows).encode("utf-8")).hexdigest()


def safe_int(value: Any) -> int:
    return int(value) if value is not None else 0


def has_text(value: Any) -> bool:
    if value is None:
        return False
    text = str(value).strip().lower()
    return bool(text) and text not in ("none", "null", "n/a", "chưa cập nhật", "không")


def result_sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
    company = row["company_key"]
    year = row["year"]
    return (
        -int(row["auto_removed"]),
        -int(row["raw_rows"]),
        (0, "") if company is None else (1, str(company)),
        (0, 0) if year is None else (1, int(year)),
    )


def spark_top_ten(df) -> list[dict[str, Any]]:
    rows = (
        df.select(*SUMMARY_COLUMNS)
        .orderBy(
            F.desc("auto_removed"),
            F.desc("raw_rows"),
            F.col("company_key").asc_nulls_first(),
            F.col("year").asc_nulls_first(),
        )
        .limit(10)
        .collect()
    )
    return [{key: row[key] for key in SUMMARY_COLUMNS} for row in rows]


def load_cohort(spark, cohorts_path: Path):
    cohort = (
        spark.read.schema(COHORT_SCHEMA).option("header", True).csv(str(cohorts_path))
        .where(F.col("cohort_min_n") == EXPECTED_ROWS)
        .select("id")
    )
    selected_count = cohort.count()
    if selected_count != EXPECTED_ROWS:
        raise RuntimeError(f"Expected {EXPECTED_ROWS} cohort IDs, found {selected_count}")
    return F.broadcast(cohort)


def graph_components(high_edges: list[tuple[int, int, float]]):
    """Apply the production tau=.80 graph and sparse-component tau=.90 guard."""
    raw_components = _connected_components(high_edges, JACCARD)
    guarded: list[tuple[list[int], list[tuple[int, int, float]], bool]] = []
    sparse_components = 0
    pruned_edges = 0

    for nodes, edges in raw_components:
        size = len(nodes)
        density = (2.0 * len(edges)) / (size * (size - 1))
        if size >= 3 and density < 0.50:
            sparse_components += 1
            sub_components = _connected_components(edges, 0.90)
            pruned_edges += len(edges) - sum(len(sub_edges) for _, sub_edges in sub_components)
            guarded.extend((sub_nodes, sub_edges, True) for sub_nodes, sub_edges in sub_components)
        else:
            guarded.append((nodes, edges, False))
    return guarded, sparse_components, pruned_edges


def compute_query(
    spark: SparkSession,
    checkpoint_dir: Path,
    data_path: Path,
    cohorts_path: Path,
):
    """Compute the exact same top-ten result that the materialized arm reads."""
    stages: dict[str, float] = {}
    started = time.perf_counter()
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    spark.sparkContext.setCheckpointDir(checkpoint_dir.as_uri())

    t0 = time.perf_counter()
    cohort = load_cohort(spark, cohorts_path)
    raw = (
        spark.read.parquet(str(data_path))
        .select(*RAW_COLUMNS)
        .join(cohort, "id", "inner")
    )
    normalize_udf = F.udf(normalize, T.StringType())
    experience = F.when(F.col("experience_level") == "Không", F.lit("unresolved")) \
        .otherwise(normalize_udf("experience_level"))
    clean = (
        raw.withColumn("company_key", normalize_udf("company_name"))
        .withColumn("title_key", normalize_udf("job_title"))
        .withColumn("location_norm", normalize_udf("location"))
        .withColumn("experience_norm", experience)
        .withColumn("job_description", normalize_udf("job_description"))
        .withColumn("requirements", normalize_udf("requirements"))
        .withColumn(
            "exact_hash",
            F.sha2(F.to_json(F.struct(*EXACT_FIELDS), {"ignoreNullFields": "false"}), 256),
        )
        .withColumn("exact_canonical_id", F.min("id").over(Window.partitionBy("exact_hash")))
    )
    clean = disk(clean)
    row_count = clean.count()
    industry_counts = {
        row["job_industry"]: int(row["count"])
        for row in clean.groupBy("job_industry").count().collect()
    }
    if row_count != EXPECTED_ROWS or industry_counts.get("IT phần mềm", 0) != EXPECTED_IT_ROWS:
        raise RuntimeError(f"Unexpected sample composition rows={row_count} IT={industry_counts.get('IT phần mềm', 0)}")
    stages["read_normalize_exact_s"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    representatives = (
        clean.where(F.col("id") == F.col("exact_canonical_id"))
        .where(~F.col("company_key").isin(PLACEHOLDER_KEYS) | F.col("company_key").isNull())
        .where(F.col("company_key").isNotNull())
        .withColumn("is_it", F.when(F.col("job_industry") == "IT phần mềm", 1).otherwise(0))
        .withColumn("block_key", F.struct("company_key", "year"))
        .select(
            "id", "block_key", "is_it", "title_key", "job_description", "requirements",
            "location_norm", "experience_norm", "job_industry",
        )
    )
    reps_count = representatives.count()
    base = disk(tokens(representatives).where(F.size("tokens") > 0))
    feature_rows = base.count()
    attrs = disk(attributes(base))
    attrs.count()
    n_per_block = base.groupBy("block_key").agg(F.count("*").alias("n"))
    blocking_pair_upper_bound = int(
        n_per_block.where(F.col("n") >= 2)
        .agg(F.sum(F.col("n") * (F.col("n") - 1) / 2).alias("hits"))
        .first()["hits"] or 0
    )
    if blocking_pair_upper_bound > MAX_BUCKET_PAIR_HITS:
        raise RuntimeError(
            f"Blocking pair upper-bound exceeded before LSH: {blocking_pair_upper_bound}"
        )

    vectors = HashingTF(
        inputCol="tokens", outputCol="features", numFeatures=DIMENSIONS, binary=True
    ).transform(base.select("id", "block_key", "tokens"))
    lsh = MinHashLSH(
        inputCol="features", outputCol="hashes", numHashTables=TABLES, seed=SEED
    ).fit(vectors)
    signatures = disk(
        lsh.transform(vectors)
        .select(
            "id", "block_key",
            F.posexplode("hashes").alias("hash_table_idx", "hash_vector"),
        )
        .withColumn("hash_val", vector_to_array("hash_vector")[0].cast("long"))
        .drop("hash_vector")
    )
    sizes = disk(signatures.groupBy("block_key", "hash_table_idx", "hash_val").agg(F.count("*").alias("n")))
    oversized = sizes.where(F.col("n") > MAX_BUCKET)
    cut_buckets = oversized.count()
    eligible = sizes.where(F.col("n").between(2, MAX_BUCKET)).select(
        "block_key", "hash_table_idx", "hash_val"
    )
    stages["feature_lsh_prepare_s"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    pairs = disk(
        self_pairs(signatures.join(eligible, ["block_key", "hash_table_idx", "hash_val"]),
                   ["block_key", "hash_table_idx", "hash_val"])
        .dropDuplicates(["id_low", "id_high"])
    )
    candidate_pairs = pairs.count()
    scored = disk(score(pairs, base))
    jaccard_pairs = scored.count()
    flagged = disk(attach_rules(scored, attrs))
    high_edges = [
        (int(row["id_low"]), int(row["id_high"]), float(row["jaccard"]))
        for row in flagged.where("passes_attributes")
        .select("id_low", "id_high", "jaccard")
        .orderBy("id_low", "id_high")
        .toLocalIterator()
    ]
    high_count = len(high_edges)
    stages["lsh_jaccard_rules_s"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    guarded, sparse_components, pruned_edges = graph_components(high_edges)
    rep_to_component: dict[int, int] = {}
    for component_index, (nodes, _, _) in enumerate(guarded):
        for node in nodes:
            rep_to_component[node] = component_index

    records: dict[int, dict[str, Any]] = {}
    exact_groups: dict[int, list[int]] = {}
    exact_unique_by_block: dict[tuple[str | None, int | None], set[int]] = {}
    for row in clean.select(
        "id", "year", "exact_canonical_id", "company_key", "job_industry",
        "location_norm", "experience_norm", "salary", "requirements", "benefits",
        "education_level", "job_description",
    ).toLocalIterator():
        jid = int(row["id"])
        exact_id = int(row["exact_canonical_id"])
        year = int(row["year"]) if row["year"] is not None else None
        company = row["company_key"]
        desc_len = len(row["job_description"] or "")
        req_len = len(row["requirements"] or "")
        completeness = (
            float(has_text(row["salary"]))
            + float(row["requirements"] is not None)
            + float(has_text(row["benefits"]))
            + float(has_text(row["education_level"]))
            + float(bool(row["location_norm"]))
            + float(bool(row["experience_norm"] and row["experience_norm"] != "unresolved"))
            + 0.001 * min(500, desc_len + req_len)
        )
        records[jid] = {
            "id": jid,
            "exact_id": exact_id,
            "company_key": company,
            "year": year,
            "completeness": completeness,
        }
        exact_groups.setdefault(exact_id, []).append(jid)
        exact_unique_by_block.setdefault((company, year), set()).add(exact_id)

    full_clusters: dict[tuple[str, int], list[int]] = {}
    for exact_id, member_ids in exact_groups.items():
        component = rep_to_component.get(exact_id)
        cluster_key = ("G", component) if component is not None else ("E", exact_id)
        full_clusters.setdefault(cluster_key, []).extend(member_ids)

    final_canonical: dict[int, int] = {}
    final_unique_by_block: dict[tuple[str | None, int | None], set[int]] = {}
    for members in full_clusters.values():
        canonical = min(members, key=lambda jid: (-records[jid]["completeness"], jid))
        for jid in members:
            final_canonical[jid] = canonical
            row = records[jid]
            final_unique_by_block.setdefault((row["company_key"], row["year"]), set()).add(canonical)

    raw_counts: dict[tuple[str | None, int | None], int] = {}
    for row in records.values():
        key = (row["company_key"], row["year"])
        raw_counts[key] = raw_counts.get(key, 0) + 1

    all_blocks = set(raw_counts)
    summary_rows = []
    for company, year in all_blocks:
        raw_n = raw_counts[(company, year)]
        exact_n = len(exact_unique_by_block[(company, year)])
        final_n = len(final_unique_by_block[(company, year)])
        summary_rows.append({
            "company_key": company,
            "year": year,
            "raw_rows": raw_n,
            "exact_unique": exact_n,
            "after_graph_unique": final_n,
            "exact_redundant": raw_n - exact_n,
            "near_redundant": exact_n - final_n,
            "auto_removed": raw_n - final_n,
        })
    summary_rows.sort(key=result_sort_key)
    stages["graph_canonical_summary_s"] = round(time.perf_counter() - t0, 3)

    stats = {
        "input_rows": row_count,
        "input_it_rows": industry_counts.get("IT phần mềm", 0),
        "blocking_eligible_representatives": reps_count,
        "feature_rows": feature_rows,
        "blocking_pair_upper_bound_before_lsh": blocking_pair_upper_bound,
        "cut_buckets": cut_buckets,
        "lsh_candidate_pairs": candidate_pairs,
        "jaccard_ge_0_80_pairs": jaccard_pairs,
        "high_edges_after_rules": high_count,
        "guarded_components": len(guarded),
        "sparse_components_guarded": sparse_components,
        "guard_pruned_edges": pruned_edges,
        "company_year_groups": len(summary_rows),
    }
    stages["total_s"] = round(time.perf_counter() - started, 3)
    return summary_rows, stats, stages


def write_protocol(
    path: Path,
    run_id: str,
    data_path: Path,
    cohorts_path: Path,
    data_hash: str,
    cohort_hash: str,
):
    text = f"""# Matched query benchmark protocol

- Run: `{run_id}`
- Source: `{data_path}` (read-only), SHA-256 `{data_hash}`
- Fixed cohort: `{cohorts_path}`, filter `cohort_min_n = 10000`, SHA-256 `{cohort_hash}`
- Cohort rule: existing seed-42 nested sample; expected 10,000 rows including 1,962 `IT phần mềm` rows.
- Query: top 10 `(company_key, year)` groups by `auto_removed`, then `raw_rows`; ties sort by company and year.
- On-demand arm: source Parquet → same 10k cohort → existing normalization and seven-field exact hash → MinHashLSH (`k=8`, dimensions `2^18`, seed 42, bucket cap 200) → exact Jaccard `>= 0.80` → existing attribute rules → production connected-components rule and sparse-component guard → completeness-based canonical selection → company/year summary.
- Materialized arm: compute the identical full summary once and write it to a new Parquet directory; each query reads that directory from disk. No `.cache()`/`.persist()` is used between or within measured requests. Local disk checkpoints are used per raw request to truncate Spark lineage, as in the existing benchmark implementation.
- Trial protocol: one raw query before materialization is recorded separately; materialization build time includes reading, computing and writing; one first disk-read query is recorded separately; five matched query pairs then alternate arm order.
- Cache context: the first raw scan precedes the build and may warm the operating-system page cache for the source Parquet. The build time is therefore an observed warm-source build, not a measured cold-start build; no filesystem cache is cleared.
- Runtime: existing Spark image, `local[2]`, driver memory 3 GiB, container memory limit 5 GiB, no network, no package installation.
- Writes: only this run directory. The source Parquet, existing benchmark files and MongoDB are not written. The benchmark stops if cohort checks or pair-budget guard fail.
- Scope: exact-hash, LSH, attribute and graph path on the 10k cohort. The independent MLlib RF triage, full 606,878-row materialization, MongoDB/API latency, and true duplicate-label accuracy are outside this benchmark. This measures a repeated query-preparation workflow, not a universal full-system speedup.
"""
    path.write_text(text, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=FULL_SOURCE)
    parser.add_argument("--cohorts", type=Path, default=COHORTS)
    parser.add_argument("--repetitions", type=int, default=5)
    args = parser.parse_args()
    if args.repetitions < 5:
        raise ValueError("At least five matched repetitions are required")
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {args.output}")
    if not args.data.is_file() or not args.cohorts.is_file():
        raise FileNotFoundError("Source Parquet or fixed cohort file is missing")
    args.output.mkdir(parents=True, exist_ok=False)
    run_id = args.output.name
    data_hash = sha256_file(args.data)
    cohort_hash = sha256_file(args.cohorts)
    write_protocol(
        args.output / "protocol.md", run_id, args.data, args.cohorts, data_hash, cohort_hash
    )

    startup_start = time.perf_counter()
    spark = (
        SparkSession.builder.appName(f"Tinix-MatchedQuery-{run_id}")
        .master("local[2]")
        .config("spark.driver.memory", "3g")
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.default.parallelism", "2")
        .config("spark.driver.maxResultSize", "256m")
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.local.dir", "/tmp/tinix-spark-local")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    startup_s = round(time.perf_counter() - startup_start, 3)
    trials: list[dict[str, Any]] = []
    pipeline_stats = None
    pipeline_stages = None
    raw_reference: list[dict[str, Any]] | None = None
    checkpoint_root = Path("/tmp/tinix-query-checkpoints")

    def run_raw(label: str, pair: int | None, order: int | None):
        nonlocal pipeline_stats, pipeline_stages, raw_reference
        checkpoint_dir = checkpoint_root / f"{run_id}-{label}"
        summary, stats, stages = compute_query(spark, checkpoint_dir, args.data, args.cohorts)
        result = summary[:10]
        if pipeline_stats is None:
            pipeline_stats = stats
            pipeline_stages = stages
        elif stats != pipeline_stats:
            raise AssertionError(f"Raw pipeline counts changed: {stats} != {pipeline_stats}")
        if raw_reference is None:
            raw_reference = result
        elif result != raw_reference:
            raise AssertionError(f"Raw query result differs from its first run in {label}")
        matches_reference = result == raw_reference
        trials.append({
            "arm": "raw_parquet_on_demand",
            "trial": label,
            "matched_pair": pair,
            "order_in_pair": order,
            "seconds": stages["total_s"],
            "result_sha256": result_hash(result),
            "rows": len(result),
            "matches_reference": matches_reference,
            "stages_json": canonical_json(stages),
        })
        return result

    def run_materialized(label: str, pair: int | None, order: int | None, path: Path, reference):
        start = time.perf_counter()
        result = spark_top_ten(spark.read.schema(SUMMARY_SCHEMA).parquet(str(path)))
        elapsed = round(time.perf_counter() - start, 3)
        matches = result == reference
        if not matches:
            raise AssertionError(f"Materialized result differs from raw reference in {label}")
        trials.append({
            "arm": "materialized_parquet_query",
            "trial": label,
            "matched_pair": pair,
            "order_in_pair": order,
            "seconds": elapsed,
            "result_sha256": result_hash(result),
            "rows": len(result),
            "matches_reference": matches,
            "stages_json": "{}",
        })
        return result

    try:
        # Record the first on-demand request before building the materialized output.
        raw_first = run_raw("first_raw", None, None)
        (args.output / "reference_top10.json").write_text(
            json.dumps({"sha256": result_hash(raw_first), "rows": raw_first},
                       ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        materialized_path = args.output / "materialized_company_year_summary"
        build_start = time.perf_counter()
        materialized_rows, build_stats, build_stages = compute_query(
            spark,
            checkpoint_root / f"{run_id}-materialize-build",
            args.data,
            args.cohorts,
        )
        summary_df = spark.createDataFrame(materialized_rows, schema=SUMMARY_SCHEMA)
        summary_df.write.mode("errorifexists").parquet(str(materialized_path))
        build_s = round(time.perf_counter() - build_start, 3)
        if build_stats != pipeline_stats:
            raise AssertionError(f"Materialization build counts differ from raw query: {build_stats} != {pipeline_stats}")
        if materialized_rows[:10] != raw_first:
            raise AssertionError("Materialized build summary differs from first raw query")

        materialized_first = run_materialized(
            "first_materialized", None, None, materialized_path, raw_first
        )

        for pair in range(1, args.repetitions + 1):
            if pair % 2 == 1:
                run_raw(f"pair_{pair}_raw", pair, 1)
                run_materialized(f"pair_{pair}_materialized", pair, 2, materialized_path, raw_first)
            else:
                run_materialized(f"pair_{pair}_materialized", pair, 1, materialized_path, raw_first)
                run_raw(f"pair_{pair}_raw", pair, 2)

        trial_columns = [
            "arm", "trial", "matched_pair", "order_in_pair", "seconds",
            "result_sha256", "rows", "matches_reference", "stages_json",
        ]
        with (args.output / "query_trials.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=trial_columns)
            writer.writeheader()
            writer.writerows(trials)

        paired_raw = [r["seconds"] for r in trials if r["arm"] == "raw_parquet_on_demand" and r["matched_pair"] is not None]
        paired_mat = [r["seconds"] for r in trials if r["arm"] == "materialized_parquet_query" and r["matched_pair"] is not None]
        all_hashes_equal = len({r["result_sha256"] for r in trials}) == 1
        if not all_hashes_equal or any(r["matches_reference"] is not True for r in trials):
            raise AssertionError("At least one query result failed exact reference equality")
        raw_median = median(paired_raw)
        materialized_median = median(paired_mat)
        saving = raw_median - materialized_median
        break_even = math.ceil(build_s / saving) if saving > 0 else None
        summary = {
            "run_id": run_id,
            "status": "PASS",
            "source_parquet_sha256": data_hash,
            "cohorts_sha256": cohort_hash,
            "spark_version": spark.version,
            "master": "local[2]",
            "driver_memory": "3g",
            "spark_startup_seconds_excluded_from_query": startup_s,
            "build_seconds_including_compute_and_parquet_write": build_s,
            "build_stats": build_stats,
            "build_pipeline_stages_seconds": build_stages,
            "first_raw_query_seconds": next(r["seconds"] for r in trials if r["trial"] == "first_raw"),
            "first_materialized_query_seconds": next(r["seconds"] for r in trials if r["trial"] == "first_materialized"),
            "matched_repetitions": args.repetitions,
            "raw_query_seconds": {
                "median": raw_median,
                "min": min(paired_raw),
                "max": max(paired_raw),
                "trials": paired_raw,
            },
            "materialized_query_seconds": {
                "median": materialized_median,
                "min": min(paired_mat),
                "max": max(paired_mat),
                "trials": paired_mat,
            },
            "median_query_saving_seconds": saving,
            "speedup_ratio_from_medians": round(raw_median / materialized_median, 4) if materialized_median > 0 else None,
            "estimated_break_even_queries_after_materialization": break_even,
            "all_result_hashes_equal": all_hashes_equal,
            "result_sha256": result_hash(raw_first),
            "top10_result": raw_first,
            "limitations": [
                "This is a 10k-cohort query-preparation benchmark, not a 606,878-row full-pipeline or MongoDB/API benchmark.",
                "It runs Exact Hash + MinHashLSH + attribute rules + graph/guard; the independent MLlib RF branch is omitted.",
                "It validates identical computed output, not duplicate-label accuracy on natural pairs.",
                "No Spark cache/persist is used; the OS page cache is not cleared, so repeated trials are warm-cache measurements.",
                "The initial raw scan precedes materialization and may warm the source Parquet in the OS page cache; the measured build time is not a cold-start build estimate.",
                "The one-time build includes Parquet scan, transformations, graph resolution and materialized Parquet write; Spark startup is reported separately.",
            ],
        }
        (args.output / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(summary, ensure_ascii=False), flush=True)
    finally:
        spark.stop()
        shutil.rmtree(checkpoint_root, ignore_errors=True)


if __name__ == "__main__":
    main()
