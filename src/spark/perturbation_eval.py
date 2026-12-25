"""Controlled perturbation sensitivity benchmark on real Tinix IT postings.

Reads `tinix.jobs_clean` read-only via the MongoDB Spark Connector, constructs
isolated synthetic blocks from up to 200 eligible canonical ``IT phần mềm``
postings (deterministic SEED = 42), applies the exact Layer 1 normalization and
exact-hash rules plus Layer 2 MinHashLSH + attribute-rule pipeline, and writes
pair-level and summary CSV metrics without mutating MongoDB.
"""

from __future__ import annotations

import os
import random
import re
from pathlib import Path

from pyspark.ml.feature import HashingTF, MinHashLSH
from pyspark.sql import functions as F
from pyspark.sql.types import LongType, StringType, StructField, StructType

from benchmark import (
    BUCKET,
    DIMENSIONS,
    EXP_AFTER,
    EXP_BEFORE,
    IDS,
    MAX_BUCKET,
    SCHEMA,
    SEED,
    TABLES,
    attach_rules,
    attributes,
    score,
    self_pairs,
    tokens,
)
from layer1 import EXACT_FIELDS
from spark_mongo_utils import OUT, WORK, read_mongo, start_spark, write_csv
from normalization import normalize

IT_INDUSTRY = "IT phần mềm"
TARGET_BASES = 200
MIN_UNIQUE_TOKENS = 75
BOILERPLATE_FOOTER = (
    "hồ sơ ứng tuyển vui lòng nộp trực tuyến qua hệ thống tuyển dụng"
)

SCENARIO_ORDER = [
    ("dup_html_whitespace", "duplicate", "merge_layer1_and_lsh"),
    ("dup_reorder_sections", "duplicate", "merge_lsh_high"),
    ("dup_boilerplate_wrap", "duplicate", "merge_lsh_high"),
    ("neg_location_diff", "distinct", "reject_to_review"),
    ("neg_exp_level_diff", "distinct", "reject_to_review"),
    ("neg_req_exp_years_diff", "distinct", "reject_to_review"),
    ("ambig_exp_khong", "uncertain", "escalate_review_needed"),
]

EXP_BEFORE_RE = re.compile(EXP_BEFORE, re.IGNORECASE)
EXP_AFTER_RE = re.compile(EXP_AFTER, re.IGNORECASE)

SYNTH_SCHEMA = StructType(
    [
        StructField("id", LongType(), False),
        StructField("block_id", StringType(), False),
        StructField("base_job_id", LongType(), False),
        StructField("role", StringType(), False),
        StructField("scenario", StringType(), False),
        StructField("company_key", StringType(), True),
        StructField("year", LongType(), True),
        StructField("title_key", StringType(), True),
        StructField("job_description", StringType(), True),
        StructField("requirements", StringType(), True),
        StructField("location_raw", StringType(), True),
        StructField("experience_raw", StringType(), True),
    ]
)


def _unique_token_count(title: str, desc: str, req: str) -> int:
    combined = f"{title or ''} {desc or ''} {req or ''}"
    return len(set(combined.split()))


def _normalize_exp_year_token(val: str) -> str:
    cleaned = val.translate(str.maketrans(",–", ".-"))
    cleaned = re.sub(r"\s+", "", cleaned)
    return re.sub(r"\b0+(?=\d)", "", cleaned)


def _replace_exp_years(text: str, new_number: str) -> str | None:
    """Replace matched experience year expressions in text with one consistent target number."""
    first_match = EXP_BEFORE_RE.search(text) or EXP_AFTER_RE.search(text)
    if first_match is None:
        return None
    old_val = _normalize_exp_year_token(first_match.group(1))
    target_norm = _normalize_exp_year_token(new_number)
    target_number = new_number if old_val != target_norm else ("1" if target_norm != "1" else "7")
    replaced = False

    def _sub(match: re.Match[str]) -> str:
        nonlocal replaced
        start = match.start(0)
        g_start, g_end = match.span(1)
        replaced = True
        return (
            match.group(0)[: g_start - start]
            + target_number
            + match.group(0)[g_end - start :]
        )

    out = EXP_BEFORE_RE.sub(_sub, text)
    out = EXP_AFTER_RE.sub(_sub, out)
    if not replaced or normalize(out) == normalize(text):
        return None
    return out


def _pick_distinct_location(orig_loc: str) -> str:
    lower = orig_loc.casefold()
    if "hồ chí minh" not in lower and "tp hcm" not in lower:
        return "hồ chí minh"
    if "hà nội" not in lower:
        return "hà nội"
    if "đà nẵng" not in lower:
        return "đà nẵng"
    return "cần thơ"


def _pick_distinct_exp_level(orig_exp: str) -> str:
    return "trưởng nhóm / giám sát" if orig_exp != "trưởng nhóm / giám sát" else "nhân viên"


def _html_whitespace_noise(text: str | None) -> str | None:
    """Add HTML tags, case variations, and extra whitespace without changing normalized text."""
    if not text:
        return text
    words = text.split(" ")
    mid = max(1, len(words) // 2)
    head = " ".join(words[:mid]).upper()
    tail = " ".join(words[mid:])
    noisy = f"<div class='tinix-wrap'><p>  {head} &nbsp; </p><br/>\n\t<span> {tail} </span></div>"
    if normalize(noisy) != normalize(text):
        noisy = f"<p> {text.upper()} </p>"
    return noisy


def _reorder_description(desc: str) -> str | None:
    """Reorder two halves of job_description while preserving the token set."""
    words = desc.split()
    if len(words) < 20:
        return None
    for divisor in (2, 3, 4):
        cut = len(words) // divisor
        if 1 <= cut < len(words):
            candidate = " ".join(words[cut:] + words[:cut])
            if normalize(candidate) != normalize(desc):
                return candidate
    return None


def _is_base_eligible(row) -> bool:
    if not all(
        [
            row["company_key"],
            row["year"] is not None,
            row["title_key"],
            row["job_description"],
            row["requirements"],
            row["location_norm"],
            row["experience_norm"],
        ]
    ):
        return False
    if row["experience_norm"] == "unresolved":
        return False
    if _unique_token_count(row["title_key"], row["job_description"], row["requirements"]) < MIN_UNIQUE_TOKENS:
        return False
    if _reorder_description(row["job_description"]) is None:
        return False
    return True


def _supports_req_exp_years(row) -> bool:
    title = row["title_key"] or ""
    req = row["requirements"] or ""
    if EXP_BEFORE_RE.search(title) or EXP_AFTER_RE.search(title):
        return False
    return bool(EXP_BEFORE_RE.search(req) or EXP_AFTER_RE.search(req))


def _build_synthetic_rows(selected_rows: list) -> tuple[list[tuple], list[dict]]:
    synth_rows: list[tuple] = []
    pair_specs: list[dict] = []

    for block_idx, row in enumerate(selected_rows, start=1):
        block_id = f"pert_{block_idx:04d}"
        base_syn_id = block_idx * 10
        comp_block = f"{row['company_key']}__{block_id}"
        year_val = int(row["year"])
        base_job_id = int(row["id"])
        title = row["title_key"]
        desc = row["job_description"]
        req = row["requirements"]
        loc = row["location_norm"]
        exp = row["experience_norm"]

        synth_rows.append(
            (
                base_syn_id,
                block_id,
                base_job_id,
                "base",
                "base",
                comp_block,
                year_val,
                title,
                desc,
                req,
                loc,
                exp,
            )
        )

        variants = [
            (
                "dup_html_whitespace",
                "duplicate",
                "merge_layer1_and_lsh",
                dict(
                    title_key=_html_whitespace_noise(title),
                    job_description=_html_whitespace_noise(desc),
                    requirements=_html_whitespace_noise(req),
                    location_raw=_html_whitespace_noise(loc),
                    experience_raw=_html_whitespace_noise(exp),
                ),
            ),
            (
                "dup_reorder_sections",
                "duplicate",
                "merge_lsh_high",
                dict(
                    title_key=title,
                    job_description=_reorder_description(desc),
                    requirements=req,
                    location_raw=loc,
                    experience_raw=exp,
                ),
            ),
            (
                "dup_boilerplate_wrap",
                "duplicate",
                "merge_lsh_high",
                dict(
                    title_key=title,
                    job_description=f"{desc} {BOILERPLATE_FOOTER}",
                    requirements=req,
                    location_raw=loc,
                    experience_raw=exp,
                ),
            ),
            (
                "neg_location_diff",
                "distinct",
                "reject_to_review",
                dict(
                    title_key=title,
                    job_description=desc,
                    requirements=req,
                    location_raw=_pick_distinct_location(loc),
                    experience_raw=exp,
                ),
            ),
            (
                "neg_exp_level_diff",
                "distinct",
                "reject_to_review",
                dict(
                    title_key=title,
                    job_description=desc,
                    requirements=req,
                    location_raw=loc,
                    experience_raw=_pick_distinct_exp_level(exp),
                ),
            ),
        ]

        if _supports_req_exp_years(row):
            mutated_req = _replace_exp_years(req, "5")
            if mutated_req is not None:
                variants.append(
                    (
                        "neg_req_exp_years_diff",
                        "distinct",
                        "reject_to_review",
                        dict(
                            title_key=title,
                            job_description=desc,
                            requirements=mutated_req,
                            location_raw=loc,
                            experience_raw=exp,
                        ),
                    )
                )

        variants.append(
            (
                "ambig_exp_khong",
                "uncertain",
                "escalate_review_needed",
                dict(
                    title_key=title,
                    job_description=desc,
                    requirements=req,
                    location_raw=loc,
                    experience_raw="Không",
                ),
            )
        )

        for offset, (scenario, gold_label, expected_behavior, fields) in enumerate(variants, start=1):
            var_syn_id = base_syn_id + offset
            synth_rows.append(
                (
                    var_syn_id,
                    block_id,
                    base_job_id,
                    "variant",
                    scenario,
                    comp_block,
                    year_val,
                    fields["title_key"],
                    fields["job_description"],
                    fields["requirements"],
                    fields["location_raw"],
                    fields["experience_raw"],
                )
            )
            pair_specs.append(
                {
                    "block_id": block_id,
                    "base_job_id": base_job_id,
                    "base_syn_id": base_syn_id,
                    "variant_syn_id": var_syn_id,
                    "scenario": scenario,
                    "gold_label": gold_label,
                    "expected_behavior": expected_behavior,
                }
            )

    return synth_rows, pair_specs


def _apply_layer1(raw_df):
    """Apply Layer 1 normalization, experience unresolved rule, and exact_hash."""
    norm_udf = F.udf(normalize, StringType())
    df = (
        raw_df.withColumn("company_key", norm_udf("company_key"))
        .withColumn("title_key", norm_udf("title_key"))
        .withColumn("job_description", norm_udf("job_description"))
        .withColumn("requirements", norm_udf("requirements"))
        .withColumn("location_norm", norm_udf("location_raw"))
        .withColumn(
            "experience_norm",
            F.when(F.col("experience_raw") == "Không", F.lit("unresolved")).otherwise(
                norm_udf("experience_raw")
            ),
        )
        .withColumn("is_it", F.lit(True))
        .withColumn("block_key", F.col("block_id"))
    )
    return df.withColumn(
        "exact_hash",
        F.sha2(F.to_json(F.struct(*EXACT_FIELDS), {"ignoreNullFields": "false"}), 256),
    )


def _run_layer2_lsh(spark, clean_df):
    """Run Layer 2 MinHashLSH + bucket pruning + Exact Jaccard + attribute rules."""
    tokenized = tokens(clean_df).filter(F.size("tokens") > 0).cache()
    featurized = (
        HashingTF(inputCol="tokens", outputCol="features", numFeatures=DIMENSIONS, binary=True)
        .transform(tokenized)
    )
    model = MinHashLSH(
        inputCol="features",
        outputCol="hashes",
        numHashTables=TABLES,
        seed=SEED,
    ).fit(featurized)
    hashed = model.transform(featurized).select(
        "id",
        "block_key",
        F.posexplode("hashes").alias("hash_table_idx", "hash_val"),
    )

    valid_buckets = (
        hashed.groupBy(*BUCKET)
        .agg(F.count("*").alias("bucket_size"))
        .filter((F.col("bucket_size") >= 2) & (F.col("bucket_size") <= MAX_BUCKET))
        .drop("bucket_size")
    )
    bucketed = hashed.join(valid_buckets, on=BUCKET, how="inner")
    candidate_pairs = self_pairs(bucketed, BUCKET).dropDuplicates(IDS)

    scored = score(candidate_pairs, tokenized)
    attrs = attributes(clean_df)
    return attach_rules(scored, attrs)


def _compute_binary_metrics(rows: list[dict], pred_field: str) -> dict:
    binary_rows = [r for r in rows if r["gold_label"] in ("duplicate", "distinct")]
    tp = sum(1 for r in binary_rows if r["gold_label"] == "duplicate" and r[pred_field])
    fp = sum(1 for r in binary_rows if r["gold_label"] == "distinct" and r[pred_field])
    tn = sum(1 for r in binary_rows if r["gold_label"] == "distinct" and not r[pred_field])
    fn = sum(1 for r in binary_rows if r["gold_label"] == "duplicate" and not r[pred_field])

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return {
        "n_binary_pairs": len(binary_rows),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
    }


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    ckpt_dir = WORK / "checkpoints" / "perturbation_eval"
    os.makedirs(ckpt_dir, exist_ok=True)

    spark = start_spark("tinix-perturbation-eval")
    try:
        spark.sparkContext.setCheckpointDir(str(ckpt_dir))

        jobs = read_mongo(spark, "jobs_clean", SCHEMA)
        it_canonical = (
            jobs.filter(
                (F.col("job_industry") == IT_INDUSTRY)
                & (F.col("id") == F.col("exact_canonical_id"))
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
            raise RuntimeError(
                "No eligible canonical 'IT phần mềm' rows found in tinix.jobs_clean"
            )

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

        hash_rows = clean_df.select("id", "exact_hash").collect()
        hash_map = {int(r["id"]): r["exact_hash"] for r in hash_rows}

        lsh_results = _run_layer2_lsh(spark, clean_df).collect()
        lsh_map = {
            (int(r["id_low"]), int(r["id_high"])): r
            for r in lsh_results
        }

        pair_records: list[dict] = []
        for spec in pair_specs:
            key = (spec["base_syn_id"], spec["variant_syn_id"])
            orig_hash = hash_map[spec["base_syn_id"]]
            var_hash = hash_map[spec["variant_syn_id"]]
            exact_pred = orig_hash == var_hash

            pred_row = lsh_map.get(key)
            if pred_row is None:
                lsh_candidate = False
                jaccard = ""
                lsh_raw_pred = False
                lsh_status = "none"
                lsh_high_pred = False
                routed_to_review = False
                rule_flags = ""
            else:
                lsh_candidate = True
                jaccard = f"{float(pred_row['jaccard']):.6f}"
                lsh_raw_pred = True
                lsh_status = str(pred_row["status"])
                lsh_high_pred = lsh_status == "high"
                routed_to_review = lsh_status == "review_needed"
                flags = pred_row["flags"] or []
                rule_flags = ";".join(str(flag) for flag in flags)

            pair_records.append(
                {
                    "block_id": spec["block_id"],
                    "base_job_id": spec["base_job_id"],
                    "base_syn_id": spec["base_syn_id"],
                    "variant_syn_id": spec["variant_syn_id"],
                    "scenario": spec["scenario"],
                    "gold_label": spec["gold_label"],
                    "expected_behavior": spec["expected_behavior"],
                    "orig_exact_hash": orig_hash,
                    "variant_exact_hash": var_hash,
                    "exact_hash_pred": exact_pred,
                    "lsh_candidate_found": lsh_candidate,
                    "jaccard": jaccard,
                    "lsh_raw_pred": lsh_raw_pred,
                    "lsh_status": lsh_status,
                    "lsh_high_pred": lsh_high_pred,
                    "routed_to_review": routed_to_review,
                    "rule_flags": rule_flags,
                }
            )

        pair_fields = [
            "block_id",
            "base_job_id",
            "base_syn_id",
            "variant_syn_id",
            "scenario",
            "gold_label",
            "expected_behavior",
            "orig_exact_hash",
            "variant_exact_hash",
            "exact_hash_pred",
            "lsh_candidate_found",
            "jaccard",
            "lsh_raw_pred",
            "lsh_status",
            "lsh_high_pred",
            "routed_to_review",
            "rule_flags",
        ]
        write_csv(
            Path(OUT) / "perturbation_pairs.csv",
            pair_fields,
            [[r[f] for f in pair_fields] for r in pair_records],
        )

        s7_rows = [r for r in pair_records if r["scenario"] == "ambig_exp_khong"]
        s7_total = len(s7_rows)

        methods = [
            ("exact_hash", "exact_hash_pred", False),
            ("lsh_before_rules", "lsh_raw_pred", False),
            ("lsh_after_rules", "lsh_high_pred", True),
        ]
        summary_rows: list[dict] = []
        for method_name, pred_field, has_review in methods:
            m = _compute_binary_metrics(pair_records, pred_field)
            s7_false_merge = sum(1 for r in s7_rows if r[pred_field])
            s7_review = sum(1 for r in s7_rows if r["routed_to_review"]) if has_review else 0
            s7_non_merge = (s7_total - s7_false_merge) / s7_total if s7_total > 0 else 0.0
            s7_escalate = s7_review / s7_total if s7_total > 0 else 0.0
            summary_rows.append(
                {
                    "method": method_name,
                    "seed": SEED,
                    "it_canonical_pool": len(it_canonical),
                    "eligible_general_pool": len(eligible_general),
                    "eligible_full7_pool": len(eligible_full7),
                    "selected_blocks": len(selected),
                    "total_pairs": len(pair_records),
                    **m,
                    "s7_total": s7_total,
                    "s7_false_auto_merge": s7_false_merge,
                    "s7_routed_to_review": s7_review,
                    "s7_non_merge_safety_rate": round(s7_non_merge, 6),
                    "s7_review_escalation_rate": round(s7_escalate, 6),
                }
            )

        summary_fields = list(summary_rows[0].keys())
        write_csv(
            Path(OUT) / "perturbation_summary.csv",
            summary_fields,
            [[r[f] for f in summary_fields] for r in summary_rows],
        )

        print(
            f"Perturbation eval finished: {len(selected)} base blocks, "
            f"{len(pair_records)} controlled pairs written to {OUT}"
        )
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
