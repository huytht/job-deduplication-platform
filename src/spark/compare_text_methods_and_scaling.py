"""Stage 2 read-only experiments: comparative baselines + parameter grid (2A) & 5-point scaling (2B).

Reads `tinix.jobs_clean` read-only via MongoDB Spark Connector without mutating MongoDB
or overwriting M1 files (`n10000_*`, `n100000_*`, `n606878_*`, `benchmark_summary.csv`).
Outputs:
  - outputs/benchmarks/stage2_method_grid.csv
  - outputs/benchmarks/stage2_extra_scaling.csv
"""

from __future__ import annotations

import os
import random
from time import perf_counter

from pyspark.ml.feature import HashingTF, IDF, MinHashLSH, NGram, Normalizer
from pyspark.ml.functions import vector_to_array
from pyspark.sql import functions as F, types as T

from benchmark import (
    BUCKET,
    DIMENSIONS,
    IDS,
    MAX_BUCKET,
    REF_BLOCK,
    SCHEMA,
    SEED,
    TABLES,
    attach_rules,
    attributes,
    disk,
    score,
    self_pairs,
    tokens,
    total_pairs,
)
from spark_mongo_utils import OUT, WORK, Stages, read_mongo, resident_bytes, start_spark, write_csv
from perturbation_eval import (
    IT_INDUSTRY,
    SYNTH_SCHEMA,
    TARGET_BASES,
    _apply_layer1,
    _build_synthetic_rows,
    _is_base_eligible,
    _supports_req_exp_years,
)

CLEAN_SCHEMA = T.StructType(list(SCHEMA.fields) + [T.StructField("cohort_min_n", T.IntegerType())])
EXTRA_SCALES = (30_000, 250_000)
MAX_EXTRA_REF_PAIRS = 2_000_000


def _exact_jaccard_all(pairs_df, base_tokens_df):
    """Compute exact Jaccard similarity on candidate pairs without a 0.80 floor."""
    left = base_tokens_df.select(F.col("id").alias("id_low"), F.col("tokens").alias("tokens_l"))
    right = base_tokens_df.select(F.col("id").alias("id_high"), F.col("tokens").alias("tokens_r"))
    return (
        pairs_df.join(left, "id_low")
        .join(right, "id_high")
        .withColumn("intersection_n", F.size(F.array_intersect("tokens_l", "tokens_r")))
        .withColumn("union_n", F.size("tokens_l") + F.size("tokens_r") - F.col("intersection_n"))
        .withColumn(
            "sim",
            F.when(F.col("union_n") > 0, F.col("intersection_n") / F.col("union_n")).otherwise(F.lit(0.0)),
        )
        .select(*IDS, "sim")
    )


def _evaluate_predictions(pair_specs, exact_pairs, rule_pass_map, sim_map, threshold, uses_rules):
    """Evaluate precision/recall/F1 on the 1,200 binary pairs plus S3 & S7 metrics."""
    tp = fp = tn = fn = 0
    s3_total = s3_hits = 0
    s7_false_merge = s7_routed_to_review = 0

    for spec in pair_specs:
        key = (spec["base_syn_id"], spec["variant_syn_id"])
        is_exact = key in exact_pairs
        raw_hit = is_exact or (sim_map.get(key, 0.0) >= threshold)
        passes_attr = rule_pass_map[key]

        if uses_rules:
            pred_merge = is_exact or (raw_hit and passes_attr)
            routed = (not is_exact) and raw_hit and (not passes_attr)
        else:
            pred_merge = raw_hit
            routed = False

        gold = spec["gold_label"]
        if gold == "duplicate":
            if pred_merge:
                tp += 1
            else:
                fn += 1
            if spec["scenario"] == "dup_boilerplate_wrap":
                s3_total += 1
                if pred_merge:
                    s3_hits += 1
        elif gold == "distinct":
            if pred_merge:
                fp += 1
            else:
                tn += 1
        elif gold == "uncertain":
            if pred_merge:
                s7_false_merge += 1
            elif routed:
                s7_routed_to_review += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    s3_recall = s3_hits / s3_total if s3_total > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
        "s3_recall": round(s3_recall, 6),
        "s7_false_merge": s7_false_merge,
        "s7_routed_to_review": s7_routed_to_review,
    }


def run_part_2a_method_grid(spark, jobs_clean):
    """Evaluate Exact Hash, MinHashLSH grid, Word 2-gram Jaccard, and TF-IDF Cosine on 1,400 pairs."""
    it_canonical = (
        jobs_clean.filter(
            (F.col("job_industry") == IT_INDUSTRY) & (F.col("id") == F.col("exact_canonical_id"))
        )
        .select(
            "id",
            "company_key",
            "year",
            "title_key",
            "job_description",
            "requirements",
            "location_norm",
            "experience_norm",
        )
        .orderBy("id")
        .collect()
    )
    eligible_general = [r for r in it_canonical if _is_base_eligible(r)]
    eligible_full7 = [r for r in eligible_general if _supports_req_exp_years(r)]
    if not eligible_general:
        raise RuntimeError("No eligible canonical 'IT phần mềm' rows found in tinix.jobs_clean")

    rng = random.Random(SEED)
    if len(eligible_full7) >= TARGET_BASES:
        selected = rng.sample(eligible_full7, TARGET_BASES)
    else:
        full7_ids = {r["id"] for r in eligible_full7}
        remaining = [r for r in eligible_general if r["id"] not in full7_ids]
        needed = max(0, TARGET_BASES - len(eligible_full7))
        selected = list(eligible_full7) + rng.sample(remaining, min(needed, len(remaining)))
    selected.sort(key=lambda r: int(r["id"]))

    synth_rows, pair_specs = _build_synthetic_rows(selected)
    raw_df = spark.createDataFrame(synth_rows, schema=SYNTH_SCHEMA)
    clean_df = _apply_layer1(raw_df).cache()
    clean_df.count()

    t_hash0 = perf_counter()
    hash_map = {int(r["id"]): r["exact_hash"] for r in clean_df.select("id", "exact_hash").collect()}
    exact_hash_seconds = round(perf_counter() - t_hash0, 3)

    exact_pairs = {
        (spec["base_syn_id"], spec["variant_syn_id"])
        for spec in pair_specs
        if hash_map[spec["base_syn_id"]] == hash_map[spec["variant_syn_id"]]
    }

    attrs = attributes(clean_df).cache()
    all_pair_df = spark.createDataFrame(
        [(s["base_syn_id"], s["variant_syn_id"], 1.0) for s in pair_specs],
        schema=T.StructType(
            [
                T.StructField("id_low", T.LongType(), False),
                T.StructField("id_high", T.LongType(), False),
                T.StructField("jaccard", T.DoubleType(), False),
            ]
        ),
    )
    rule_pass_map = {
        (int(r["id_low"]), int(r["id_high"])): bool(r["passes_attributes"])
        for r in attach_rules(all_pair_df, attrs).select(*IDS, "passes_attributes").collect()
    }

    tokenized_uni = tokens(clean_df).filter(F.size("tokens") > 0).cache()
    tokenized_uni.count()
    featurized_uni = HashingTF(
        inputCol="tokens", outputCol="features", numFeatures=DIMENSIONS, binary=True
    ).transform(tokenized_uni).cache()
    featurized_uni.count()

    text_col = F.concat_ws(" ", "title_key", "job_description", "requirements")
    words_raw = F.split(F.regexp_replace(text_col, r"[^\p{L}\p{N}+#]+", " "), " ")
    ordered_df = (
        clean_df.withColumn("ordered_tokens", F.filter(words_raw, lambda w: w.rlike(r"[\p{L}\p{N}]")))
        .filter(F.size("ordered_tokens") > 0)
        .cache()
    )
    ordered_df.count()
    block_pairs_all = self_pairs(clean_df.select("id", "block_key"), ["block_key"]).cache()
    block_pairs_all.count()

    rows_out: list[dict] = []

    def append_eval(family, label, k_tables, tau, uses_rules, seconds, sim_map):
        metrics = _evaluate_predictions(pair_specs, exact_pairs, rule_pass_map, sim_map, tau, uses_rules)
        rows_out.append(
            {
                "family": family,
                "config_label": label,
                "num_hash_tables": k_tables,
                "threshold": f"{tau:.2f}",
                "uses_rules": uses_rules,
                "seconds": seconds,
                **metrics,
            }
        )

    # 1. Exact Hash baseline
    append_eval("exact_hash", "Exact Hash (Layer 1)", 0, 1.00, False, exact_hash_seconds, {})

    # 2. MinHashLSH (unigram) grid: numHashTables in {2, 4, 8, 12} x tau in {0.70, 0.80, 0.90, 0.95}
    for k in (2, 4, 8, 12):
        t0 = perf_counter()
        model = MinHashLSH(
            inputCol="features", outputCol="hashes", numHashTables=k, seed=SEED
        ).fit(featurized_uni)
        hashed = model.transform(featurized_uni).select(
            "id", "block_key", F.posexplode("hashes").alias("hash_table_idx", "hash_val")
        )
        valid_buckets = (
            hashed.groupBy(*BUCKET)
            .agg(F.count("*").alias("n"))
            .filter(F.col("n").between(2, MAX_BUCKET))
            .drop("n")
        )
        cand_pairs = self_pairs(hashed.join(valid_buckets, BUCKET), BUCKET).dropDuplicates(IDS)
        scored_rows = _exact_jaccard_all(cand_pairs, tokenized_uni).collect()
        elapsed = round(perf_counter() - t0, 3)
        sim_map = {(int(r["id_low"]), int(r["id_high"])): float(r["sim"]) for r in scored_rows}

        for uses_rules in (False, True):
            for tau in (0.70, 0.80, 0.90, 0.95):
                append_eval(
                    "minhash_lsh_unigram",
                    f"MinHashLSH (k={k})",
                    k,
                    tau,
                    uses_rules,
                    elapsed,
                    sim_map,
                )

    # 3. Word 2-gram (Bigram) Jaccard within blocks
    t_bg = perf_counter()
    bigram_df = (
        NGram(n=2, inputCol="ordered_tokens", outputCol="bigrams_raw")
        .transform(ordered_df)
        .withColumn("tokens", F.array_distinct("bigrams_raw"))
        .filter(F.size("tokens") > 0)
        .select("id", "tokens")
    )
    bg_rows = _exact_jaccard_all(block_pairs_all, bigram_df).collect()
    bg_seconds = round(perf_counter() - t_bg, 3)
    bg_map = {(int(r["id_low"]), int(r["id_high"])): float(r["sim"]) for r in bg_rows}

    for uses_rules in (False, True):
        for tau in (0.70, 0.80, 0.90):
            append_eval("word_bigram_jaccard", "Word 2-gram Jaccard", 0, tau, uses_rules, bg_seconds, bg_map)

    # 4. TF-IDF + Cosine Similarity within blocks (PySpark MLlib HashingTF + IDF + Normalizer)
    t_tf = perf_counter()
    tf_df = HashingTF(
        inputCol="ordered_tokens", outputCol="tf", numFeatures=DIMENSIONS, binary=False
    ).transform(ordered_df)
    tfidf_df = IDF(inputCol="tf", outputCol="tfidf").fit(tf_df).transform(tf_df)
    norm_df = Normalizer(inputCol="tfidf", outputCol="norm_vec", p=2.0).transform(tfidf_df).select("id", "norm_vec")
    dot_udf = F.udf(lambda a, b: float(a.dot(b)) if (a is not None and b is not None) else 0.0, T.DoubleType())
    cos_rows = (
        block_pairs_all.join(norm_df.select(F.col("id").alias("id_low"), F.col("norm_vec").alias("v_l")), "id_low")
        .join(norm_df.select(F.col("id").alias("id_high"), F.col("norm_vec").alias("v_r")), "id_high")
        .withColumn("sim", dot_udf("v_l", "v_r"))
        .select(*IDS, "sim")
        .collect()
    )
    cos_seconds = round(perf_counter() - t_tf, 3)
    cos_map = {(int(r["id_low"]), int(r["id_high"])): float(r["sim"]) for r in cos_rows}

    for uses_rules in (False, True):
        for tau in (0.70, 0.80, 0.90, 0.95):
            append_eval("tfidf_cosine", "TF-IDF Cosine", 0, tau, uses_rules, cos_seconds, cos_map)

    for df in (clean_df, attrs, tokenized_uni, featurized_uni, ordered_df, block_pairs_all):
        df.unpersist()

    fields = [
        "family",
        "config_label",
        "num_hash_tables",
        "threshold",
        "uses_rules",
        "seconds",
        "tp",
        "fp",
        "tn",
        "fn",
        "precision",
        "recall",
        "f1",
        "s3_recall",
        "s7_false_merge",
        "s7_routed_to_review",
    ]
    write_csv(OUT / "stage2_method_grid.csv", fields, [[r[f] for f in fields] for r in rows_out])
    print(f"STAGE2_2A wrote {len(rows_out)} rows to {OUT / 'stage2_method_grid.csv'}", flush=True)


def _select_nested_ids(jobs_clean, target_n: int) -> list[int]:
    """Deterministically build a nested cohort of size target_n preserving whole blocks."""
    base_tier = 10_000 if target_n <= 100_000 else 100_000
    next_tier = 100_000 if target_n <= 100_000 else 606_878

    base_ids = [
        int(r["id"])
        for r in jobs_clean.where(F.col("cohort_min_n") <= base_tier).select("id").collect()
    ]
    remaining = target_n - len(base_ids)
    if remaining <= 0:
        return base_ids[:target_n]

    block_rows = (
        jobs_clean.where(F.col("cohort_min_n") == next_tier)
        .withColumn(
            "tie_id",
            F.when(F.col("company_key").isNull(), F.col("id")).otherwise(F.lit(0)),
        )
        .groupBy("company_key", "year", "tie_id")
        .agg(F.collect_list("id").alias("ids"))
        .collect()
    )
    block_rows.sort(key=lambda r: (r["company_key"] or "", int(r["year"]), int(r["tie_id"])))
    random.Random(SEED).shuffle(block_rows)

    selected_ids = list(base_ids)
    for row in block_rows:
        ids = [int(x) for x in row["ids"]]
        if len(ids) <= remaining:
            selected_ids.extend(ids)
            remaining -= len(ids)
        if remaining == 0:
            break
    if remaining > 0:
        selected_set = set(selected_ids)
        for row in block_rows:
            ids = sorted(int(x) for x in row["ids"])
            if len(ids) > remaining and ids[0] not in selected_set:
                selected_ids.extend(ids[:remaining])
                remaining = 0
                break
    assert len(selected_ids) == target_n, f"Expected {target_n}, got {len(selected_ids)}"
    return selected_ids


def run_part_2b_extra_scaling(spark, jobs_clean):
    """Benchmark intermediate nested scales N = 30,000 and N = 250,000 read-only."""
    rows_out: list[dict] = []

    for n in EXTRA_SCALES:
        stages = Stages(spark, f"stage2_n{n}")
        guard = {"limit_gib": 8, "timeout_s": 420}
        m = {
            "n": n,
            "raw_pairs": n * (n - 1) // 2,
            "reference_pairs": "",
            "reference_positive": "",
            "exact_jaccard_s": "",
            "relative_recall_before": "",
            "relative_recall_after": "",
        }

        selected_ids = _select_nested_ids(jobs_clean, n)
        id_df = spark.createDataFrame([(jid,) for jid in selected_ids], schema=T.StructType([T.StructField("id", T.LongType(), False)]))
        source = disk(jobs_clean.join(F.broadcast(id_df), "id").drop("cohort_min_n"))
        assert source.count() == n

        with stages.measure("exact_hash"):
            groups = disk(
                source.groupBy("exact_hash").agg(
                    F.min("exact_canonical_id").alias("rep"),
                    F.count("*").alias("n"),
                    F.max((F.col("job_industry") == IT_INDUSTRY).cast("int")).alias("is_it"),
                )
            )
            totals = groups.agg(F.count("*").alias("classes"), F.count(F.when(F.col("n") > 1, 1)).alias("dup")).first()
            canon = disk(
                source.where(F.col("id") == F.col("exact_canonical_id"))
                .join(groups.select("rep", "is_it"), source.id == F.col("rep"))
                .drop("rep")
            )
            reps_n = canon.count()
            m.update(
                representatives=reps_n,
                exact_duplicate_clusters=int(totals.dup),
                exact_redundant=n - int(totals.classes),
                canonical_outside_cohort=int(totals.classes) - reps_n,
            )

        with stages.measure("blocking"):
            reps = disk(
                canon.filter(
                    ~F.array_contains("quality_flags", "company_missing")
                    & ~F.array_contains("quality_flags", "company_placeholder")
                )
                .withColumn("block_key", F.struct("company_key", "year"))
                .select(
                    "id",
                    "block_key",
                    "is_it",
                    "title_key",
                    "job_description",
                    "requirements",
                    "location_norm",
                    "experience_norm",
                )
            )
            m["blocking_eligible_representatives"] = reps.count()
            n_per_block = reps.groupBy("block_key").agg(F.count("*").alias("n"))
            m["blocking_pairs"] = total_pairs(n_per_block)
            m["blocking_reduction"] = round(1 - m["blocking_pairs"] / m["raw_pairs"], 10)

        with stages.measure("feature_preparation", **guard):
            groups_with_pairs = n_per_block.where("n > 1").select("block_key")
            base = disk(tokens(reps.join(groups_with_pairs, "block_key")).where(F.size("tokens") > 0))
            m["feature_rows"] = base.count()
            attrs = disk(attributes(base))
            attrs.count()

        ref = None
        if n == 30_000:
            allowed = base.groupBy("block_key").agg(F.count("*").alias("n")).where(F.col("n").between(2, REF_BLOCK))
            ref_pairs_count = total_pairs(allowed)
            if 0 < ref_pairs_count <= MAX_EXTRA_REF_PAIRS:
                with stages.measure("exact_jaccard", **guard):
                    m["reference_pairs"] = ref_pairs_count
                    ref = disk(
                        score(
                            self_pairs(
                                base.select("id", "block_key").join(allowed.select("block_key"), "block_key"),
                                ["block_key"],
                            ),
                            base,
                        )
                    )
                    m["reference_positive"] = ref.count()

        with stages.measure("lsh_buckets", **guard):
            features = HashingTF(inputCol="tokens", outputCol="features", numFeatures=DIMENSIONS, binary=True)
            vectors = features.transform(base.select("id", "block_key", "tokens")).select("id", "block_key", "features")
            model = MinHashLSH(inputCol="features", outputCol="hashes", numHashTables=TABLES, seed=SEED).fit(vectors)
            signatures = disk(
                model.transform(vectors)
                .select("id", "block_key", F.posexplode("hashes").alias("hash_table_idx", "hash_vector"))
                .withColumn("hash_val", vector_to_array("hash_vector")[0].cast("long"))
                .drop("hash_vector")
            )
            signatures.count()
            sizes = disk(signatures.groupBy(*BUCKET).agg(F.count("*").alias("n")))
            oversized = sizes.where(F.col("n") > MAX_BUCKET)
            m["cut_buckets"] = oversized.count()
            m["cut_bucket_hits"] = int(oversized.agg(F.sum("n")).first()[0] or 0)
            m["cut_affected_records"] = signatures.join(oversized.select(*BUCKET), BUCKET).select("id").distinct().count()
            eligible = sizes.where(F.col("n").between(2, MAX_BUCKET))
            m["lsh_bucket_pair_hits"] = total_pairs(eligible)

        with stages.measure("lsh_join_score_rules", **guard):
            keys = eligible.select(*BUCKET)
            pairs = disk(self_pairs(signatures.join(keys, BUCKET), BUCKET).dropDuplicates(IDS))
            m["lsh_candidate_pairs"] = pairs.count()
            scored = disk(score(pairs, base))
            m["lsh_jaccard_before"] = scored.count()
            flagged = disk(attach_rules(scored, attrs))
            counts = flagged.agg(F.count(F.when(F.col("passes_attributes"), 1)).alias("high")).first()
            m["lsh_after_attributes"] = int(counts.high)
            m["lsh_review_needed"] = m["lsh_jaccard_before"] - m["lsh_after_attributes"]
            m["lsh_candidate_reduction"] = round(1 - m["lsh_candidate_pairs"] / m["raw_pairs"], 10)
            if ref is not None and m["reference_positive"]:
                high = flagged.where("passes_attributes")
                ref_before = ref.join(scored.select(*IDS), IDS, "left_semi").count()
                ref_after = ref.join(high.select(*IDS), IDS, "left_semi").count()
                m["relative_recall_before"] = round(ref_before / m["reference_positive"], 6)
                m["relative_recall_after"] = round(ref_after / m["reference_positive"], 6)

        stage_times = {row[0]: row[1] for row in stages.rows}
        peak_rss = max((row[2] for row in stages.rows), default=resident_bytes())
        m["peak_rss_mib"] = round(peak_rss / 2**20, 2)
        m["exact_hash_s"] = stage_times.get("exact_hash", "")
        m["blocking_s"] = stage_times.get("blocking", "")
        m["feature_preparation_s"] = stage_times.get("feature_preparation", "")
        if "exact_jaccard" in stage_times:
            m["exact_jaccard_s"] = stage_times["exact_jaccard"]
        m["lsh_buckets_s"] = stage_times.get("lsh_buckets", "")
        m["lsh_join_score_rules_s"] = stage_times.get("lsh_join_score_rules", "")
        m["lsh_compute_s"] = round(
            float(stage_times["exact_hash"])
            + float(stage_times["blocking"])
            + float(stage_times["feature_preparation"])
            + float(stage_times["lsh_buckets"])
            + float(stage_times["lsh_join_score_rules"]),
            3,
        )
        rows_out.append(m)
        print(f"STAGE2_2B n={n} compute={m['lsh_compute_s']}s pairs={m['lsh_candidate_pairs']}", flush=True)

    fields = [
        "n",
        "raw_pairs",
        "representatives",
        "exact_duplicate_clusters",
        "exact_redundant",
        "canonical_outside_cohort",
        "blocking_eligible_representatives",
        "blocking_pairs",
        "blocking_reduction",
        "feature_rows",
        "reference_pairs",
        "reference_positive",
        "cut_buckets",
        "cut_bucket_hits",
        "cut_affected_records",
        "lsh_bucket_pair_hits",
        "lsh_candidate_pairs",
        "lsh_jaccard_before",
        "lsh_after_attributes",
        "lsh_review_needed",
        "lsh_candidate_reduction",
        "relative_recall_before",
        "relative_recall_after",
        "peak_rss_mib",
        "exact_hash_s",
        "blocking_s",
        "feature_preparation_s",
        "exact_jaccard_s",
        "lsh_buckets_s",
        "lsh_join_score_rules_s",
        "lsh_compute_s",
    ]
    write_csv(OUT / "stage2_extra_scaling.csv", fields, [[r[f] for f in fields] for r in rows_out])
    print(f"STAGE2_2B wrote {len(rows_out)} rows to {OUT / 'stage2_extra_scaling.csv'}", flush=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    ckpt_dir = WORK / "checkpoints" / "stage2"
    os.makedirs(ckpt_dir, exist_ok=True)

    spark = start_spark("Tinix-Stage2-Eval")
    try:
        spark.sparkContext.setCheckpointDir(str(ckpt_dir))
        jobs_clean = read_mongo(spark, "jobs_clean", CLEAN_SCHEMA).cache()
        jobs_clean.count()
        run_part_2a_method_grid(spark, jobs_clean)
        run_part_2b_extra_scaling(spark, jobs_clean)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
