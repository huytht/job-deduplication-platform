"""Stage 3: Automated Multi-Feature MLlib Triage, Graph Resolution & Macro Profiles.

Non-destructive against all Milestone 1 / Stage 2 collections and outputs:
  - Reads `tinix.jobs_clean`, `tinix.jobs_raw` (completeness & raw attributes),
    and `outputs/benchmarks/pair_results/n606878/after_attributes`.
  - Evaluates 3 PySpark MLlib classifiers (LogisticRegression, RandomForest, GBT)
    using Group-Disjoint 5-Fold CV on 1,200 labeled IT pairs (S1-S6) plus separate
    guard evaluation on 200 ambiguous S7 pairs (SEED = 42), then
    performs batch three-way automated triage across all 1,113,112 real pairs.
  - Builds full-scale Graph Connected Components on 490,331 `high` edges with
    edge-threshold sensitivity (0.80..0.95), Sparse-Chain Pruning Guard, and
    completeness-based automated canonical selection across all 606,878 postings.
  - Exports Stage 3 CSV tables and writes ONLY two new additive MongoDB
    collections: `tinix.auto_clusters` and `tinix.company_analytics`.
"""

from __future__ import annotations

import hashlib
import math
import os
import random
from collections import Counter, defaultdict
from statistics import median
from time import perf_counter

from pymongo import MongoClient
from pyspark.ml.classification import (
    GBTClassifier,
    LogisticRegression,
    RandomForestClassifier,
)
from pyspark.ml.feature import NGram, VectorAssembler
from pyspark.ml.functions import vector_to_array
from pyspark.sql import functions as F, types as T

from benchmark import (
    EXP_AFTER,
    EXP_BEFORE,
    IDS,
    SCHEMA,
    SEED,
    attributes,
    disk,
)
from spark_mongo_utils import DB, OUT, WORK, read_mongo, start_spark, write_csv
from perturbation_eval import (
    IT_INDUSTRY,
    SYNTH_SCHEMA,
    TARGET_BASES,
    _apply_layer1,
    _build_synthetic_rows,
    _is_base_eligible,
    _supports_req_exp_years,
)

RAW_EXTRA_SCHEMA = T.StructType(
    [
        T.StructField("id", T.LongType(), False),
        T.StructField("job_title", T.StringType(), True),
        T.StructField("salary", T.StringType(), True),
        T.StructField("benefits", T.StringType(), True),
        T.StructField("education_level", T.StringType(), True),
        T.StructField("job_type", T.StringType(), True),
        T.StructField("job_position", T.StringType(), True),
    ]
)

FEATURE_COLS = [
    "unigram_jaccard",
    "bigram_jaccard",
    "title_jaccard",
    "desc_len_ratio",
    "req_len_ratio",
    "same_location",
    "same_exp_level",
    "same_exp_years",
    "has_unresolved_exp",
    "exact_hash_match",
]

FEATURE_LABELS_VI = {
    "unigram_jaccard": "Jaccard unigram (nội dung đầy đủ)",
    "bigram_jaccard": "Jaccard 2-gram từ (trật tự cụm từ)",
    "title_jaccard": "Jaccard chức danh công việc",
    "desc_len_ratio": "Tỷ lệ độ dài mô tả công việc",
    "req_len_ratio": "Tỷ lệ độ dài yêu cầu ứng viên",
    "same_location": "Khớp địa điểm làm việc chuẩn hóa",
    "same_exp_level": "Khớp cấp bậc kinh nghiệm",
    "same_exp_years": "Khớp số năm kinh nghiệm (regex)",
    "has_unresolved_exp": "Cờ kinh nghiệm chưa phân giải ('Không')",
    "exact_hash_match": "Trùng tuyệt đối SHA-256 (Tầng 1)",
}

AGENCY_PATTERN = r"(headhunt|staffing|recruitment|tuyển dụng hộ|bellsystem24|\bbpo\b|concentrix)"


def _roc_auc_binary(y_true: list[int], y_score: list[float]) -> float:
    """Compute exact ROC AUC via trapezoidal integration over ranked predictions."""
    n_pos = sum(y_true)
    n_neg = len(y_true) - n_pos
    if n_pos == 0 or n_neg == 0:
        return 0.0
    paired = sorted(zip(y_score, y_true), key=lambda x: x[0], reverse=True)
    tp = fp = prev_tp = prev_fp = 0
    auc = 0.0
    prev_score = None
    for score_val, label_val in paired:
        if prev_score is not None and score_val != prev_score:
            auc += (fp - prev_fp) * (tp + prev_tp) / 2.0
            prev_tp, prev_fp = tp, fp
        if label_val == 1:
            tp += 1
        else:
            fp += 1
        prev_score = score_val
    auc += (fp - prev_fp) * (tp + prev_tp) / 2.0
    return auc / (n_pos * n_neg)


def _classification_metrics(y_true: list[int], y_pred: list[int], y_score: list[float]) -> dict:
    tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 1)
    fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 1)
    tn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 0)
    fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 0)
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    auc = _roc_auc_binary(y_true, y_score)
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(prec, 6),
        "recall": round(rec, 6),
        "f1": round(f1, 6),
        "auc_roc": round(auc, 6),
    }


def _prepare_node_features(df):
    """Build distinct unigram, bigram, title tokens, lengths, and attribute columns per job id."""
    full_text = F.concat_ws(" ", F.coalesce("title_key", F.lit("")), F.coalesce("job_description", F.lit("")), F.coalesce("requirements", F.lit("")))
    ordered_words = F.filter(
        F.split(F.regexp_replace(full_text, r"[^\p{L}\p{N}+#]+", " "), " "),
        lambda w: w.rlike(r"[\p{L}\p{N}]"),
    )
    title_words = F.array_distinct(
        F.filter(
            F.split(F.regexp_replace(F.coalesce("title_key", F.lit("")), r"[^\p{L}\p{N}+#]+", " "), " "),
            lambda w: w.rlike(r"[\p{L}\p{N}]"),
        )
    )
    base_df = (
        df.withColumn("ordered_words", ordered_words)
        .withColumn("uni_tokens", F.array_distinct(F.col("ordered_words")))
        .withColumn("title_tokens", title_words)
        .withColumn("desc_len", F.length(F.coalesce("job_description", F.lit(""))))
        .withColumn("req_len", F.length(F.coalesce("requirements", F.lit(""))))
    )
    bg_df = NGram(n=2, inputCol="ordered_words", outputCol="bigrams_raw").transform(base_df)
    years_raw = F.array_union(
        F.regexp_extract_all(F.coalesce("requirements", F.lit("")), F.lit(EXP_BEFORE), 1),
        F.regexp_extract_all(F.coalesce("requirements", F.lit("")), F.lit(EXP_AFTER), 1),
    )
    exp_years = F.array_sort(
        F.array_distinct(
            F.transform(
                years_raw,
                lambda v: F.regexp_replace(
                    F.regexp_replace(F.translate(v, ",–", ".-"), r"\s+", ""), r"\b0+(?=\d)", ""
                ),
            )
        )
    )
    return bg_df.select(
        "id",
        "uni_tokens",
        F.array_distinct("bigrams_raw").alias("bi_tokens"),
        "title_tokens",
        "desc_len",
        "req_len",
        "location_norm",
        "experience_norm",
        "exact_hash",
        exp_years.alias("exp_years"),
    )


def _jaccard_col(col_l, col_r):
    inter = F.size(F.array_intersect(col_l, col_r))
    union = F.size(col_l) + F.size(col_r) - inter
    return F.when(union > 0, inter.cast("double") / union.cast("double")).otherwise(F.lit(0.0))


def _len_ratio_col(col_l, col_r):
    mx = F.greatest(col_l, col_r)
    mn = F.least(col_l, col_r)
    return F.when(mx > 0, mn.cast("double") / mx.cast("double")).otherwise(F.lit(1.0))


def _extract_pair_features(pairs_df, node_df):
    """Join node features for id_low and id_high and compute the 10-feature ML vector."""
    cols = [c for c in node_df.columns if c != "id"]
    left = node_df.select(F.col("id").alias("id_low"), *[F.col(c).alias(f"{c}_l") for c in cols])
    right = node_df.select(F.col("id").alias("id_high"), *[F.col(c).alias(f"{c}_r") for c in cols])

    j = pairs_df.join(left, "id_low").join(right, "id_high")
    same_loc = (
        F.when(F.col("location_norm_l").isNotNull() & F.col("location_norm_r").isNotNull(),
               F.when(F.col("location_norm_l") == F.col("location_norm_r"), F.lit(1.0)).otherwise(F.lit(0.0)))
        .otherwise(F.lit(0.5))
    )
    unres_l = F.col("experience_norm_l").isNull() | (F.col("experience_norm_l") == "unresolved")
    unres_r = F.col("experience_norm_r").isNull() | (F.col("experience_norm_r") == "unresolved")
    same_exp = (
        F.when(~unres_l & ~unres_r,
               F.when(F.col("experience_norm_l") == F.col("experience_norm_r"), F.lit(1.0)).otherwise(F.lit(0.0)))
        .otherwise(F.lit(0.5))
    )
    ny_l = F.size("exp_years_l")
    ny_r = F.size("exp_years_r")
    same_years = (
        F.when((ny_l == 0) & (ny_r == 0), F.lit(1.0))
        .when((ny_l > 0) & (ny_r > 0), F.when(F.col("exp_years_l") == F.col("exp_years_r"), F.lit(1.0)).otherwise(F.lit(0.0)))
        .otherwise(F.lit(0.5))
    )
    return j.select(
        *pairs_df.columns,
        _jaccard_col("uni_tokens_l", "uni_tokens_r").alias("unigram_jaccard"),
        _jaccard_col("bi_tokens_l", "bi_tokens_r").alias("bigram_jaccard"),
        _jaccard_col("title_tokens_l", "title_tokens_r").alias("title_jaccard"),
        _len_ratio_col("desc_len_l", "desc_len_r").alias("desc_len_ratio"),
        _len_ratio_col("req_len_l", "req_len_r").alias("req_len_ratio"),
        same_loc.alias("same_location"),
        same_exp.alias("same_exp_level"),
        same_years.alias("same_exp_years"),
        F.when(unres_l | unres_r, F.lit(1.0)).otherwise(F.lit(0.0)).alias("has_unresolved_exp"),
        F.when(F.col("exact_hash_l") == F.col("exact_hash_r"), F.lit(1.0)).otherwise(F.lit(0.0)).alias("exact_hash_match"),
    )


def run_module_3a_ml_triage(spark, jobs_clean):
    """Train/validate LR, RF, GBT via Group-Disjoint 5-Fold CV and score 1.11M real pairs."""
    it_canonical = (
        jobs_clean.filter((F.col("job_industry") == IT_INDUSTRY) & (F.col("id") == F.col("exact_canonical_id")))
        .select("id", "company_key", "year", "title_key", "job_description", "requirements", "location_norm", "experience_norm")
        .orderBy("id")
        .collect()
    )
    eligible_general = [r for r in it_canonical if _is_base_eligible(r)]
    eligible_full7 = [r for r in eligible_general if _supports_req_exp_years(r)]
    rng = random.Random(SEED)
    if len(eligible_full7) >= TARGET_BASES:
        selected = rng.sample(eligible_full7, TARGET_BASES)
    else:
        full7_ids = {r["id"] for r in eligible_full7}
        rem = [r for r in eligible_general if r["id"] not in full7_ids]
        selected = list(eligible_full7) + rng.sample(rem, max(0, TARGET_BASES - len(eligible_full7)))
    selected.sort(key=lambda r: int(r["id"]))

    # Deterministic 5-fold assignment strictly grouped by base_job_id
    base_ids = [int(r["id"]) for r in selected]
    shuffled_bases = list(base_ids)
    random.Random(SEED).shuffle(shuffled_bases)
    fold_map = {bid: idx % 5 for idx, bid in enumerate(shuffled_bases)}

    synth_rows, pair_specs = _build_synthetic_rows(selected)
    raw_df = spark.createDataFrame(synth_rows, schema=SYNTH_SCHEMA)
    clean_synth = disk(_apply_layer1(raw_df))
    synth_node_df = disk(_prepare_node_features(clean_synth))

    pair_schema = T.StructType(
        [
            T.StructField("id_low", T.LongType(), False),
            T.StructField("id_high", T.LongType(), False),
            T.StructField("base_job_id", T.LongType(), False),
            T.StructField("fold", T.IntegerType(), False),
            T.StructField("scenario", T.StringType(), False),
            T.StructField("gold_label", T.StringType(), False),
            T.StructField("label", T.DoubleType(), False),
        ]
    )
    synth_pairs_df = spark.createDataFrame(
        [
            (
                s["base_syn_id"],
                s["variant_syn_id"],
                s["base_job_id"],
                fold_map[s["base_job_id"]],
                s["scenario"],
                s["gold_label"],
                1.0 if s["gold_label"] == "duplicate" else 0.0,
            )
            for s in pair_specs
        ],
        schema=pair_schema,
    )

    assembler = VectorAssembler(inputCols=FEATURE_COLS, outputCol="features", handleInvalid="keep")
    synth_feat_df = disk(assembler.transform(_extract_pair_features(synth_pairs_df, synth_node_df)))
    bin_df = synth_feat_df.filter(F.col("gold_label").isin("duplicate", "distinct")).cache()
    s7_df = synth_feat_df.filter(F.col("gold_label") == "uncertain").cache()
    bin_df.count()
    s7_df.count()

    model_specs = [
        ("logistic_regression", "Logistic Regression (MLlib)", lambda: LogisticRegression(maxIter=50, regParam=0.05, featuresCol="features", labelCol="label")),
        ("random_forest", "Random Forest (100 trees, depth=6)", lambda: RandomForestClassifier(numTrees=100, maxDepth=6, seed=SEED, featuresCol="features", labelCol="label")),
        ("gbt_classifier", "Gradient Boosted Trees (40 iter, depth=5)", lambda: GBTClassifier(maxIter=40, maxDepth=5, seed=SEED, featuresCol="features", labelCol="label")),
    ]

    model_summary_rows = []
    fitted_full_models = {}

    for key, label_name, builder in model_specs:
        oof_y, oof_pred, oof_prob = [], [], []
        t_cv0 = perf_counter()
        for fold in range(5):
            train_fold = bin_df.filter(F.col("fold") != fold)
            val_fold = bin_df.filter(F.col("fold") == fold)
            clf = builder().fit(train_fold)
            preds = (
                clf.transform(val_fold)
                .withColumn("p_dup", vector_to_array("probability")[1])
                .select("label", "prediction", "p_dup")
                .collect()
            )
            for r in preds:
                oof_y.append(int(r["label"]))
                oof_pred.append(int(r["prediction"]))
                oof_prob.append(float(r["p_dup"]))
        cv_seconds = round(perf_counter() - t_cv0, 3)
        cv_metrics = _classification_metrics(oof_y, oof_pred, oof_prob)

        # Full fit on 1,200 binary pairs + S7 3-way triage audit
        t_full0 = perf_counter()
        full_model = builder().fit(bin_df)
        fit_seconds = round(perf_counter() - t_full0, 3)
        fitted_full_models[key] = full_model

        s7_preds = (
            full_model.transform(s7_df)
            .withColumn("p_dup", vector_to_array("probability")[1])
            .select("p_dup", "has_unresolved_exp")
            .collect()
        )
        s7_auto_merge = s7_borderline = s7_auto_keep = 0
        for r in s7_preds:
            p_val = float(r["p_dup"])
            unres = float(r["has_unresolved_exp"]) >= 0.5
            if p_val >= 0.85 and not unres:
                s7_auto_merge += 1
            elif p_val <= 0.20:
                s7_auto_keep += 1
            else:
                s7_borderline += 1

        model_summary_rows.append(
            {
                "model_key": key,
                "model_label": label_name,
                "n_binary_oof": len(oof_y),
                **cv_metrics,
                "cv_5fold_seconds": cv_seconds,
                "full_fit_seconds": fit_seconds,
                "s7_auto_merge": s7_auto_merge,
                "s7_borderline_exception": s7_borderline,
                "s7_auto_keep_separate": s7_auto_keep,
            }
        )

    write_csv(
        OUT / "stage3_ml_models.csv",
        list(model_summary_rows[0].keys()),
        [[r[f] for f in model_summary_rows[0].keys()] for r in model_summary_rows],
    )

    # Export Feature Importances for RF & GBT (+ normalized |coef| for LR)
    imp_rows = []
    lr_coefs = [abs(float(x)) for x in fitted_full_models["logistic_regression"].coefficients.toArray()]
    lr_sum = sum(lr_coefs) or 1.0
    rf_imps = [float(x) for x in fitted_full_models["random_forest"].featureImportances.toArray()]
    gbt_imps = [float(x) for x in fitted_full_models["gbt_classifier"].featureImportances.toArray()]
    for idx, feat in enumerate(FEATURE_COLS):
        imp_rows.append(
            {
                "feature": feat,
                "feature_label_vi": FEATURE_LABELS_VI[feat],
                "rf_importance": round(rf_imps[idx], 6),
                "gbt_importance": round(gbt_imps[idx], 6),
                "lr_abs_coef_share": round(lr_coefs[idx] / lr_sum, 6),
            }
        )
    imp_rows.sort(key=lambda r: r["rf_importance"], reverse=True)
    write_csv(
        OUT / "stage3_ml_feature_importance.csv",
        list(imp_rows[0].keys()),
        [[r[f] for f in imp_rows[0].keys()] for r in imp_rows],
    )

    # Full-scale Automated Three-Way Triage across ALL 1,113,112 real pairs in n606878/after_attributes
    real_pairs = spark.read.parquet(str(OUT / "pair_results" / "n606878" / "after_attributes")).select(*IDS, "status")
    distinct_ids = real_pairs.select(F.col("id_low").alias("id")).union(real_pairs.select(F.col("id_high").alias("id"))).distinct()
    real_sub = jobs_clean.join(distinct_ids, "id")
    real_nodes = disk(_prepare_node_features(real_sub))
    real_feats = disk(assembler.transform(_extract_pair_features(real_pairs, real_nodes)))

    rf_best = fitted_full_models["random_forest"]
    t_inf0 = perf_counter()
    triaged = (
        rf_best.transform(real_feats)
        .withColumn("p_dup", vector_to_array("probability")[1])
        .withColumn(
            "ml_decision",
            F.when((F.col("p_dup") >= 0.85) & (F.col("has_unresolved_exp") < 0.5), F.lit("auto_merge"))
            .when(F.col("p_dup") <= 0.20, F.lit("auto_keep_separate"))
            .otherwise(F.lit("borderline_exception")),
        )
    )
    triage_counts = (
        triaged.groupBy("status", "ml_decision")
        .agg(
            F.count("*").alias("pair_count"),
            F.mean("unigram_jaccard").alias("mean_uni_jaccard"),
            F.mean("bigram_jaccard").alias("mean_bi_jaccard"),
            F.mean("title_jaccard").alias("mean_title_jaccard"),
            F.mean("p_dup").alias("mean_prob"),
        )
        .orderBy("status", "ml_decision")
        .collect()
    )
    inf_seconds = round(perf_counter() - t_inf0, 3)

    total_real = sum(int(r["pair_count"]) for r in triage_counts)
    triage_rows = [
        {
            "rule_status": r["status"],
            "ml_decision": r["ml_decision"],
            "pair_count": int(r["pair_count"]),
            "share_total": round(int(r["pair_count"]) / total_real, 6),
            "mean_uni_jaccard": round(float(r["mean_uni_jaccard"]), 4),
            "mean_bi_jaccard": round(float(r["mean_bi_jaccard"]), 4),
            "mean_title_jaccard": round(float(r["mean_title_jaccard"]), 4),
            "mean_prob": round(float(r["mean_prob"]), 4),
            "inference_seconds": inf_seconds,
        }
        for r in triage_counts
    ]
    write_csv(
        OUT / "stage3_ml_triage_real.csv",
        list(triage_rows[0].keys()),
        [[r[f] for f in triage_rows[0].keys()] for r in triage_rows],
    )
    bin_df.unpersist()
    s7_df.unpersist()
    print(f"STAGE3_3A finished: 5-fold CV & 1.11M real triage in {inf_seconds}s", flush=True)


def _connected_components(edges: list[tuple[int, int, float]], min_jaccard: float) -> list[tuple[list[int], list[tuple[int, int, float]]]]:
    """Run deterministic Union-Find on filtered undirected edges and return components of size >= 2."""
    parent: dict[int, int] = {}
    used_edges: list[tuple[int, int, float]] = []

    def find(x: int) -> int:
        while parent.get(x, x) != x:
            parent[x] = parent.get(parent[x], parent[x])
            x = parent[x]
        return parent.setdefault(x, x)

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    for u, v, j in edges:
        if j >= min_jaccard:
            union(u, v)
            used_edges.append((u, v, j))

    comp_nodes: dict[int, list[int]] = defaultdict(list)
    for node in parent:
        comp_nodes[find(node)].append(node)
    comp_edges: dict[int, list[tuple[int, int, float]]] = defaultdict(list)
    for u, v, j in used_edges:
        comp_edges[find(u)].append((u, v, j))

    results = []
    for root, nodes in comp_nodes.items():
        if len(nodes) >= 2:
            results.append((sorted(nodes), comp_edges[root]))
    return results


def run_module_3b_graph_and_macro(spark, jobs_clean):
    """Run full-scale graph resolution, chain-risk guard, macro CSVs, and additive Mongo outputs."""
    after_attr = spark.read.parquet(str(OUT / "pair_results" / "n606878" / "after_attributes"))
    high_edges = [
        (int(r["id_low"]), int(r["id_high"]), float(r["jaccard"]))
        for r in after_attr.where("passes_attributes").select("id_low", "id_high", "jaccard").toLocalIterator()
    ]

    # 1. Edge threshold sensitivity sweep
    sens_rows = []
    for tau in (0.80, 0.85, 0.90, 0.95):
        comps = _connected_components(high_edges, tau)
        sizes = sorted(len(nodes) for nodes, _ in comps)
        densities = []
        sparse_cnt = 0
        for nodes, es in comps:
            n = len(nodes)
            d = (2.0 * len(es)) / (n * (n - 1)) if n >= 2 else 1.0
            densities.append(d)
            if n >= 3 and d < 0.50:
                sparse_cnt += 1
        n_edges_used = sum(len(es) for _, es in comps)
        n_nodes = sum(sizes)
        sens_rows.append(
            {
                "config": f"tau_{tau:.2f}",
                "min_jaccard": tau,
                "chain_guard": False,
                "n_edges": n_edges_used,
                "n_components": len(comps),
                "n_nodes_in_components": n_nodes,
                "n_removed_near_dups": n_nodes - len(comps),
                "max_component_size": sizes[-1] if sizes else 0,
                "median_component_size": round(float(median(sizes)), 2) if sizes else 0.0,
                "p95_component_size": sizes[int(0.95 * (len(sizes) - 1))] if sizes else 0,
                "n_sparse_components": sparse_cnt,
                "mean_edge_density": round(sum(densities) / len(densities), 4) if densities else 1.0,
            }
        )

    # 2. Production Graph Resolution (tau = 0.80 + Chain-Risk Pruning Guard >= 0.90)
    raw_comps = _connected_components(high_edges, 0.80)
    guarded_comps: list[tuple[list[int], list[tuple[int, int, float]], bool]] = []
    chain_components_found = 0
    chain_edges_pruned = 0

    for nodes, es in raw_comps:
        n = len(nodes)
        density = (2.0 * len(es)) / (n * (n - 1))
        if n >= 3 and density < 0.50:
            chain_components_found += 1
            sub_comps = _connected_components(es, 0.90)
            kept_edges = sum(len(se) for _, se in sub_comps)
            chain_edges_pruned += len(es) - kept_edges
            for snodes, ses in sub_comps:
                guarded_comps.append((snodes, ses, True))
        else:
            guarded_comps.append((nodes, es, False))

    g_sizes = sorted(len(nodes) for nodes, _, _ in guarded_comps)
    g_dens = [(2.0 * len(es)) / (len(nodes) * (len(nodes) - 1)) for nodes, es, _ in guarded_comps]
    g_sparse = sum(1 for nodes, es, _ in guarded_comps if len(nodes) >= 3 and (2.0 * len(es)) / (len(nodes) * (len(nodes) - 1)) < 0.50)
    sens_rows.append(
        {
            "config": "tau_0.80_chain_guarded",
            "min_jaccard": 0.80,
            "chain_guard": True,
            "n_edges": sum(len(es) for _, es, _ in guarded_comps),
            "n_components": len(guarded_comps),
            "n_nodes_in_components": sum(g_sizes),
            "n_removed_near_dups": sum(g_sizes) - len(guarded_comps),
            "max_component_size": g_sizes[-1] if g_sizes else 0,
            "median_component_size": round(float(median(g_sizes)), 2) if g_sizes else 0.0,
            "p95_component_size": g_sizes[int(0.95 * (len(g_sizes) - 1))] if g_sizes else 0,
            "n_sparse_components": g_sparse,
            "mean_edge_density": round(sum(g_dens) / len(g_dens), 4) if g_dens else 1.0,
        }
    )
    write_csv(
        OUT / "stage3_graph_sensitivity.csv",
        list(sens_rows[0].keys()),
        [[r[f] for f in sens_rows[0].keys()] for r in sens_rows],
    )
    print(f"STAGE3_3B graph guard: chain_found={chain_components_found}, edges_pruned={chain_edges_pruned}, comps={len(guarded_comps)}", flush=True)

    # Map each exact_canonical_id in a graph component to component index
    exact_rep_to_comp: dict[int, int] = {}
    comp_meta: dict[int, dict] = {}
    for cidx, (nodes, es, was_guarded) in enumerate(guarded_comps):
        d = (2.0 * len(es)) / (len(nodes) * (len(nodes) - 1))
        mean_j = sum(e[2] for e in es) / len(es)
        comp_meta[cidx] = {
            "nodes": nodes,
            "edge_density": round(d, 4),
            "mean_jaccard": round(mean_j, 4),
            "chain_guarded": was_guarded,
        }
        for u in nodes:
            exact_rep_to_comp[u] = cidx

    # 3. Load compact attributes for ALL 606,878 records (joining jobs_raw extra fields)
    jobs_raw_extra = read_mongo(spark, "jobs_raw", RAW_EXTRA_SCHEMA)
    joined_compact = (
        jobs_clean.select(
            "id",
            "year",
            "exact_canonical_id",
            "company_key",
            "job_industry",
            "location_norm",
            "experience_norm",
            "quality_flags",
            F.length(F.coalesce("job_description", F.lit(""))).alias("desc_len"),
            F.length(F.coalesce("requirements", F.lit(""))).alias("req_len"),
        )
        .join(jobs_raw_extra, "id", "left")
        .select(
            "id",
            "year",
            "exact_canonical_id",
            "company_key",
            "job_industry",
            "location_norm",
            "experience_norm",
            F.array_contains("quality_flags", "company_missing").alias("q_missing"),
            F.array_contains("quality_flags", "company_placeholder").alias("q_placeholder"),
            F.array_contains("quality_flags", "agency_name_hint").alias("q_agency"),
            F.array_contains("quality_flags", "requirements_missing").alias("q_req_miss"),
            "desc_len",
            "req_len",
            "job_title",
            "salary",
            "benefits",
            "education_level",
        )
    )

    records: dict[int, tuple] = {}
    # Tuple index:
    # 0:id, 1:year, 2:exact_cid, 3:company_key, 4:industry, 5:loc, 6:exp,
    # 7:q_miss_or_ph, 8:q_agency, 9:q_req_miss, 10:desc_len, 11:req_len,
    # 12:title, 13:salary, 14:completeness_score
    exact_groups: dict[int, list[int]] = defaultdict(list)

    def _has_text(val) -> bool:
        if val is None:
            return False
        s = str(val).strip().lower()
        return bool(s) and s not in ("none", "null", "n/a", "chưa cập nhật", "không")

    for r in joined_compact.toLocalIterator():
        jid = int(r["id"])
        ecid = int(r["exact_canonical_id"])
        q_bad_comp = bool(r["q_missing"]) or bool(r["q_placeholder"])
        dlen = int(r["desc_len"] or 0)
        rlen = int(r["req_len"] or 0)
        comp_score = (
            (1.0 if _has_text(r["salary"]) else 0.0)
            + (1.0 if not bool(r["q_req_miss"]) else 0.0)
            + (1.0 if _has_text(r["benefits"]) else 0.0)
            + (1.0 if _has_text(r["education_level"]) else 0.0)
            + (1.0 if r["location_norm"] else 0.0)
            + (1.0 if (r["experience_norm"] and r["experience_norm"] != "unresolved") else 0.0)
            + 0.001 * min(500, dlen + rlen)
        )
        records[jid] = (
            jid,
            int(r["year"]) if r["year"] is not None else 0,
            ecid,
            r["company_key"],
            r["job_industry"] or "(không rõ)",
            r["location_norm"] or "(không rõ)",
            r["experience_norm"] or "(không rõ)",
            q_bad_comp,
            bool(r["q_agency"]),
            bool(r["q_req_miss"]),
            dlen,
            rlen,
            r["job_title"] or "",
            r["salary"] or "",
            comp_score,
        )
        exact_groups[ecid].append(jid)

    # 4. Assemble Full Automated Clusters (combining Layer 1 exact groups + Layer 2 Graph components)
    # Key for every job: final cluster key = ("G", cidx) if exact_canonical_id in graph comp else ("E", exact_canonical_id)
    full_clusters: dict[tuple[str, int], list[int]] = defaultdict(list)
    for ecid, member_ids in exact_groups.items():
        if ecid in exact_rep_to_comp:
            ckey = ("G", exact_rep_to_comp[ecid])
        else:
            ckey = ("E", ecid)
        full_clusters[ckey].extend(member_ids)

    job_to_final_canonical: dict[int, int] = {}
    cluster_size_hist: Counter[int] = Counter()
    rich_mongo_clusters = []

    for ckey, members in full_clusters.items():
        cluster_size_hist[len(members)] += 1
        # Completeness-based canonical selection (highest completeness, smallest id tie-break)
        canon_id = min(members, key=lambda mid: (-records[mid][14], mid))
        for mid in members:
            job_to_final_canonical[mid] = canon_id

        if len(members) >= 2:
            crec = records[canon_id]
            distinct_exact = len({records[m][2] for m in members})
            n_exact_col = len(members) - distinct_exact
            n_near_col = distinct_exact - 1
            is_graph = ckey[0] == "G"
            meta = comp_meta[ckey[1]] if is_graph else {"edge_density": 1.0, "mean_jaccard": 1.0, "chain_guarded": False}
            has_it = any(records[m][4] == IT_INDUSTRY for m in members)
            if has_it or is_graph or len(members) >= 4:
                rich_mongo_clusters.append(
                    {
                        "_id": f"{ckey[0]}:{canon_id}",
                        "cluster_type": "graph_and_exact" if (is_graph and n_exact_col > 0) else ("graph_near" if is_graph else "exact_only"),
                        "company_key": crec[3] or "(không rõ)",
                        "year": crec[1],
                        "job_industry": crec[4],
                        "has_it": has_it,
                        "location_norm": crec[5],
                        "experience_norm": crec[6],
                        "cluster_size": len(members),
                        "n_exact_collapsed": n_exact_col,
                        "n_near_collapsed": n_near_col,
                        "edge_density": meta["edge_density"],
                        "mean_jaccard": meta["mean_jaccard"],
                        "chain_guarded": meta["chain_guarded"],
                        "canonical_id": canon_id,
                        "canonical_title": crec[12],
                        "canonical_salary": crec[13],
                        "completeness_score": round(crec[14], 3),
                        "member_ids": sorted(members)[:25],
                        "member_titles": [records[m][12] for m in sorted(members)[:10]],
                    }
                )

    write_csv(
        OUT / "stage3_graph_cluster_sizes.csv",
        ["cluster_size", "n_clusters", "total_jobs"],
        [[sz, cnt, sz * cnt] for sz, cnt in sorted(cluster_size_hist.items())],
    )

    # 5. Macro Before/After counts across 5 dimensions + Company Profiles + Full-Table GLM CSV
    macro_counts: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
    # Company aggregates
    comp_stats: dict[str, list] = {}
    # Identify top 8 industries on raw data for clean GLM buckets
    ind_counter = Counter(rec[4] for rec in records.values())
    top_inds = {name for name, _ in ind_counter.most_common(8)}

    # Precompute raw company job counts for log_company_size
    comp_raw_cnt: Counter[str] = Counter()
    for rec in records.values():
        bcomp = f"unknown-row:{rec[0]}" if (not rec[3] or rec[7]) else rec[3]
        comp_raw_cnt[bcomp] += 1

    glm_rows = []
    for jid, rec in records.items():
        year_str = str(rec[1])
        ind = rec[4]
        loc = rec[5]
        exp = rec[6]
        has_sal = "Có thông tin lương" if _has_text(rec[13]) else "Khuyết/Chưa rõ lương"
        is_exact_rep = 1 if jid == rec[2] else 0
        is_auto_rep = 1 if jid == job_to_final_canonical[jid] else 0

        for dim, key_val in (("year", year_str), ("industry", ind), ("location", loc), ("experience_norm", exp), ("salary_disclosed", has_sal)):
            bucket = macro_counts[(dim, key_val)]
            bucket[0] += 1
            bucket[1] += is_exact_rep
            bucket[2] += is_auto_rep

        bcomp = f"unknown-row:{jid}" if (not rec[3] or rec[7]) else rec[3]
        if bcomp not in comp_stats:
            # [n_raw, n_exact, n_auto, any_agency, n_unres, n_req_miss, n_sal, desc_lens, years_set, ind_counter]
            comp_stats[bcomp] = [0, 0, 0, False, 0, 0, 0, [], set(), Counter()]
        cs = comp_stats[bcomp]
        cs[0] += 1
        cs[1] += is_exact_rep
        cs[2] += is_auto_rep
        cs[3] = cs[3] or rec[8]
        cs[4] += 1 if exp == "unresolved" else 0
        cs[5] += 1 if rec[9] else 0
        cs[6] += 1 if _has_text(rec[13]) else 0
        cs[7].append(rec[10])
        cs[8].add(rec[1])
        cs[9][ind] += 1

        ind_bucket = IT_INDUSTRY if ind == IT_INDUSTRY else (ind if ind in top_inds else "Ngành khác")
        comp_hash = int(hashlib.md5(bcomp.encode("utf-8")).hexdigest()[:12], 16)
        glm_rows.append(
            (
                comp_hash,
                rec[1],
                1 - is_exact_rep,
                1 - is_auto_rep,
                round(math.log1p(comp_raw_cnt[bcomp]), 4),
                1 if rec[8] else 0,
                1 if _has_text(rec[13]) else 0,
                0 if rec[9] else 1,
                1 if exp == "unresolved" else 0,
                round(math.log1p(rec[10]), 4),
                ind_bucket,
            )
        )

    macro_out = [
        [dim, val, counts[0], counts[1], counts[2]]
        for (dim, val), counts in sorted(macro_counts.items(), key=lambda x: (x[0][0], -x[1][0], x[0][1]))
    ]
    write_csv(
        OUT / "stage3_before_after_macro.csv",
        ["dimension", "group_value", "raw_count", "exact_count", "auto_final_count"],
        macro_out,
    )

    comp_rows = []
    mongo_company_docs = []
    for bcomp, cs in comp_stats.items():
        n_raw, n_ex, n_au = cs[0], cs[1], cs[2]
        ex_rate = (n_raw - n_ex) / n_raw
        near_rate = (n_ex - n_au) / n_raw
        tot_rate = (n_raw - n_au) / n_raw
        top_ind = cs[9].most_common(1)[0][0]
        med_dlen = round(float(median(cs[7])), 1) if cs[7] else 0.0
        comp_rows.append(
            {
                "bootstrap_company": bcomp,
                "n_raw": n_raw,
                "n_exact_unique": n_ex,
                "n_auto_final": n_au,
                "exact_dup_rate": round(ex_rate, 6),
                "near_dup_rate": round(near_rate, 6),
                "total_dup_rate": round(tot_rate, 6),
                "is_agency": 1 if cs[3] else 0,
                "pct_unresolved_exp": round(cs[4] / n_raw, 6),
                "pct_missing_req": round(cs[5] / n_raw, 6),
                "pct_salary_disclosed": round(cs[6] / n_raw, 6),
                "median_desc_len": med_dlen,
                "n_years_active": len(cs[8]),
                "top_industry": top_ind,
            }
        )
    comp_rows.sort(key=lambda r: (-r["n_raw"], r["bootstrap_company"]))
    comp_fields = list(comp_rows[0].keys())
    write_csv(OUT / "stage3_company_profiles.csv", comp_fields, [[r[f] for f in comp_fields] for r in comp_rows])

    write_csv(
        OUT / "stage3_glm_dataset.csv",
        [
            "company_id_hash",
            "year",
            "is_exact_dup",
            "is_auto_dup",
            "log_company_size",
            "is_agency",
            "has_salary",
            "has_req",
            "is_unresolved_exp",
            "log_desc_len",
            "industry_bucket",
        ],
        glm_rows,
    )

    # Write ONLY additive MongoDB collections: tinix.auto_clusters & tinix.company_analytics
    rich_mongo_clusters.sort(key=lambda d: (-int(d["has_it"]), -d["cluster_size"], d["_id"]))
    kept_clusters = [d for d in rich_mongo_clusters if d["has_it"]] + [d for d in rich_mongo_clusters if not d["has_it"]][:1500]
    for r in comp_rows[:1000]:
        mongo_company_docs.append({"_id": r["bootstrap_company"], **r})

    with MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=10000) as mongo:
        db = mongo[DB]
        db.auto_clusters_staging.drop()
        if kept_clusters:
            db.auto_clusters_staging.insert_many(kept_clusters, ordered=False)
            db.auto_clusters_staging.create_index([("has_it", -1), ("cluster_size", -1)])
            db.auto_clusters_staging.create_index([("cluster_type", 1), ("year", 1)])
            db.auto_clusters_staging.rename("auto_clusters", dropTarget=True)
        db.company_analytics_staging.drop()
        if mongo_company_docs:
            db.company_analytics_staging.insert_many(mongo_company_docs, ordered=False)
            db.company_analytics_staging.create_index([("n_raw", -1)])
            db.company_analytics_staging.create_index([("total_dup_rate", -1)])
            db.company_analytics_staging.rename("company_analytics", dropTarget=True)

    print(
        f"STAGE3_3B done: 606878 -> exact={len(exact_groups)} -> auto_final={len(full_clusters)}; "
        f"mongo auto_clusters={len(kept_clusters)}, company_analytics={len(mongo_company_docs)}",
        flush=True,
    )


def main():
    os.makedirs(OUT, exist_ok=True)
    ckpt_dir = WORK / "checkpoints" / "stage3"
    os.makedirs(ckpt_dir, exist_ok=True)

    spark = start_spark("Tinix-Stage3-Auto-And-Stats")
    try:
        spark.sparkContext.setCheckpointDir(str(ckpt_dir))
        jobs_clean = read_mongo(spark, "jobs_clean", SCHEMA).cache()
        jobs_clean.count()
        run_module_3a_ml_triage(spark, jobs_clean)
        run_module_3b_graph_and_macro(spark, jobs_clean)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
