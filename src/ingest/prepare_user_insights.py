"""Build a versioned historical user-dashboard aggregate from read-only sources.

Refuses overwrites. Does not modify MongoDB, existing search/filter sidecars,
or research outputs. Reuses exact serving-layer parsers and industry grouping.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from typing import Any

from pymongo import MongoClient

from src.web.industry_labels import clean_label, grouped_industries, industry_key
from src.web.job_filter_fields import (
    EXPERIENCE_OPTIONS,
    PARSER_POLICY_VERSION,
    SALARY_OPTIONS,
    experience,
    normalized,
    salary,
)

INSIGHTS_VERSION = 1
EXPECTED_ROWS = 606878
TOP_INDUSTRIES = 8
OTHER_PREVIEW_LIMIT = 20
GENERIC_INDUSTRY_KEYS = frozenset({"chưa xác định", "nghề nghiệp khác"})

SALARY_COVERAGE_META = (
    ("numeric", "Lương số VND/tháng đủ điều kiện", False, None, None),
    ("negotiable", "Thỏa thuận / thương lượng", True, "salary_band", "negotiable"),
    ("unknown", "Chưa rõ mức lương", True, "salary_band", "unknown"),
    ("unsupported_period", "Thiếu hoặc khác kỳ trả lương", False, None, None),
    ("missing_currency", "Thiếu đơn vị tiền tệ", False, None, None),
    ("unsupported_currency", "Ngoại tệ (USD/EUR)", False, None, None),
)
SALARY_NUMERIC_BANDS = tuple(opt for opt in SALARY_OPTIONS if opt["value"] not in ("negotiable", "unknown"))
EXP_ELIGIBLE_BANDS = tuple(opt for opt in EXPERIENCE_OPTIONS if opt["value"] != "unknown")


def _share(count: int, denom: int) -> float:
    return round(count / denom, 6) if denom > 0 else 0.0


def _empty_scope() -> dict[str, Any]:
    return {
        "total": 0,
        "industry_counts": Counter(),
        "industry_missing": 0,
        "salary_status": Counter(),
        "salary_bands": Counter(),
        "exp_status": Counter(),
        "exp_bands": Counter(),
        "edu_counts": Counter(),
        "edu_missing": 0,
    }


def _build_scope_payload(
    bucket: dict[str, Any],
    allowed_keys: dict[str, str],
    edu_labels: dict[str, str],
) -> dict[str, Any]:
    total = int(bucket["total"])
    ind_counter: Counter[str] = bucket["industry_counts"]
    sorted_inds = sorted(ind_counter.items(), key=lambda kv: (-kv[1], kv[0]))

    def _ind_entry(label: str, cnt: int, is_generic: bool = False) -> dict[str, Any]:
        k = industry_key(label)
        filter_label = allowed_keys.get(k)
        return {
            "key": k,
            "label": label,
            "count": int(cnt),
            "share": _share(cnt, total),
            "filterable": filter_label is not None,
            "filter_param": "industry" if filter_label is not None else None,
            "filter_value": filter_label,
            "is_generic": is_generic,
        }

    named_inds = [(lbl, cnt) for lbl, cnt in sorted_inds if industry_key(lbl) not in GENERIC_INDUSTRY_KEYS]
    generic_inds = [(lbl, cnt) for lbl, cnt in sorted_inds if industry_key(lbl) in GENERIC_INDUSTRY_KEYS]

    top_rows = [_ind_entry(lbl, cnt, False) for lbl, cnt in named_inds[:TOP_INDUSTRIES]]
    tail_rows = sorted(generic_inds + named_inds[TOP_INDUSTRIES:], key=lambda kv: (-kv[1], kv[0]))
    other_count = sum(cnt for _, cnt in tail_rows)
    generic_count = sum(cnt for _, cnt in generic_inds)
    other_preview = [_ind_entry(lbl, cnt, industry_key(lbl) in GENERIC_INDUSTRY_KEYS) for lbl, cnt in tail_rows[:OTHER_PREVIEW_LIMIT]]

    sal_status: Counter[str] = bucket["salary_status"]
    sal_bands: Counter[str] = bucket["salary_bands"]
    salary_numeric_jobs = int(sal_status["numeric"])
    salary_band_rows = [
        {
            "key": opt["value"],
            "label": opt["label"],
            "count": int(sal_bands[opt["value"]]),
            "share_of_eligible": _share(int(sal_bands[opt["value"]]), salary_numeric_jobs),
            "filterable": True,
            "filter_param": "salary_band",
            "filter_value": opt["value"],
        }
        for opt in SALARY_NUMERIC_BANDS
    ]
    coverage_rows = [
        {
            "key": key,
            "label": label,
            "count": int(sal_status[key]),
            "share": _share(int(sal_status[key]), total),
            "filterable": filterable,
            "filter_param": fparam,
            "filter_value": fval,
        }
        for key, label, filterable, fparam, fval in SALARY_COVERAGE_META
    ]

    exp_status: Counter[str] = bucket["exp_status"]
    exp_bands: Counter[str] = bucket["exp_bands"]
    exp_numeric = int(exp_status["numeric"])
    exp_explicit_none = int(exp_status["explicit_none"])
    exp_eligible = exp_numeric + exp_explicit_none
    exp_unknown = int(exp_status["unknown"])
    exp_band_rows = [
        {
            "key": opt["value"],
            "label": opt["label"],
            "count": int(exp_bands[opt["value"]]),
            "share_of_eligible": _share(int(exp_bands[opt["value"]]), exp_eligible),
            "filterable": True,
            "filter_param": "experience_band",
            "filter_value": opt["value"],
        }
        for opt in EXP_ELIGIBLE_BANDS
    ]

    edu_counter: Counter[str] = bucket["edu_counts"]
    sorted_edu = sorted(edu_counter.items(), key=lambda kv: (-kv[1], edu_labels.get(kv[0], kv[0])))
    edu_items = []
    for key, cnt in sorted_edu:
        label = edu_labels.get(key, key)
        note = "Nhãn nguồn “Không” chưa chứng minh vị trí không yêu cầu bằng cấp." if key == "không" else ""
        edu_items.append(
            {
                "key": key,
                "label": label,
                "count": int(cnt),
                "share": _share(int(cnt), total),
                "filterable": True,
                "filter_param": "education",
                "filter_value": key,
                "note": note,
            }
        )

    edu_missing = int(bucket["edu_missing"])
    edu_known = total - edu_missing
    ind_missing = int(bucket["industry_missing"])

    # Mandatory internal consistency assertions per scope
    assert sum(r["count"] for r in top_rows) + other_count + ind_missing == total, "Industry sum mismatch"
    assert sum(r["count"] for r in coverage_rows) == total, "Salary coverage sum mismatch"
    assert exp_eligible + exp_unknown == total, "Experience coverage sum mismatch"
    assert sum(r["count"] for r in edu_items) + edu_missing == total, "Education sum mismatch"

    return {
        "totals": {
            "jobs": total,
            "industry_groups": len(sorted_inds),
            "salary_numeric_jobs": salary_numeric_jobs,
            "experience_numeric_jobs": exp_numeric,
            "experience_explicit_none_jobs": exp_explicit_none,
            "experience_unknown_jobs": exp_unknown,
            "education_known_jobs": edu_known,
            "education_missing_jobs": edu_missing,
        },
        "industry": {
            "overlapping": False,
            "denominator": total,
            "missing_count": ind_missing,
            "group_count": len(sorted_inds),
            "top": top_rows,
            "other": {
                "key": "__other__",
                "label": "Các nhóm ngành còn lại",
                "count": int(other_count),
                "share": _share(other_count, total),
                "group_count": len(tail_rows),
                "generic_count": int(generic_count),
                "generic_labels": [lbl for lbl, _ in generic_inds],
                "filterable": False,
                "preview": other_preview,
            },
        },
        "salary": {
            "overlapping": True,
            "eligible_denominator": salary_numeric_jobs,
            "total_denominator": total,
            "unit": "VND/tháng",
            "bands": salary_band_rows,
            "coverage": coverage_rows,
        },
        "experience": {
            "overlapping": True,
            "eligible_denominator": exp_eligible,
            "total_denominator": total,
            "unit": "năm",
            "bands": exp_band_rows,
            "unknown": {
                "key": "unknown",
                "label": "Chưa rõ kinh nghiệm (gồm nhãn “Không”)",
                "count": exp_unknown,
                "share_of_total": _share(exp_unknown, total),
                "filterable": True,
                "filter_param": "experience_band",
                "filter_value": "unknown",
            },
        },
        "education": {
            "overlapping": False,
            "denominator": total,
            "missing_count": edu_missing,
            "items": edu_items,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parents[2]
    search_root = project_root / "outputs" / "search_index"
    filter_root = project_root / "outputs" / "product_job_filters"
    job_filters_json = project_root / "outputs" / "product" / "job_filters.json"

    out_dir: Path = args.output
    out_dir.mkdir(parents=True, exist_ok=True)
    insights_path = out_dir / "insights.json"
    manifest_path = out_dir / "manifest.json"
    if insights_path.exists() or manifest_path.exists():
        raise SystemExit("Refusing overwrite; choose a new output directory")

    index_run = json.loads((search_root / "current.json").read_text(encoding="utf-8"))["run_id"]
    filter_run = json.loads((filter_root / "current.json").read_text(encoding="utf-8"))["run_id"]
    filter_meta = json.loads((filter_root / "runs" / filter_run / "manifest.json").read_text(encoding="utf-8"))
    if filter_meta.get("index_run") != index_run:
        raise SystemExit("Job filter snapshot does not match active search index")
    if filter_meta.get("parser_policy_version") != PARSER_POLICY_VERSION or filter_meta.get("rows") != EXPECTED_ROWS:
        raise SystemExit("Job filter snapshot version or row count mismatch")

    search_db = search_root / "runs" / index_run / "search.sqlite3"
    filter_db = filter_root / "runs" / filter_run / "filters.sqlite3"

    sconn = sqlite3.connect(search_db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        global_raw_ind_counts = dict(sconn.execute("SELECT value, count FROM facets WHERE field='job_industry'"))
        expected_year_counts = {int(y): int(c) for y, c in sconn.execute("SELECT year, COUNT(*) FROM jobs GROUP BY year")}
        expected_search_total = int(sconn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])
    finally:
        sconn.close()

    fconn = sqlite3.connect(filter_db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        edu_labels = {str(v): str(lbl) for v, lbl in fconn.execute("SELECT value, label FROM education ORDER BY label")}
        expected_members = {
            (str(f), str(b)): int(c)
            for f, b, c in fconn.execute("SELECT field, band, COUNT(DISTINCT job_id) FROM members GROUP BY field, band")
        }
    finally:
        fconn.close()

    allowed_raw = json.loads(job_filters_json.read_text(encoding="utf-8"))["industries"]
    allowed_labels, allowed_counts = grouped_industries(allowed_raw, global_raw_ind_counts)
    allowed_keys = {industry_key(lbl): lbl for lbl in allowed_labels}

    # Global canonical display label for every raw industry string
    _, all_global_grouped = grouped_industries(list(global_raw_ind_counts.keys()), global_raw_ind_counts)
    key_to_label = {industry_key(lbl): lbl for lbl in all_global_grouped}

    buckets: dict[str, dict[str, Any]] = defaultdict(_empty_scope)
    year_counts: Counter[int] = Counter()
    total_rows = 0

    client = MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=5000)
    db = client.tinix
    projection = {"year": 1, "job_industry": 1, "salary": 1, "experience_level": 1, "education_level": 1}
    for row in db.jobs_raw.find({}, projection).sort("_id", 1).batch_size(3000):
        total_rows += 1
        yr_raw = row.get("year")
        yr_int = int(yr_raw) if isinstance(yr_raw, (int, float)) and not isinstance(yr_raw, bool) else None
        target_keys = ["all"]
        if yr_int is not None:
            year_counts[yr_int] += 1
            target_keys.append(str(yr_int))

        ind_k = industry_key(row.get("job_industry"))
        ind_lbl = key_to_label.get(ind_k, clean_label(row.get("job_industry"))) if ind_k else ""

        sal_status, sal_bands = salary(row.get("salary"))
        exp_status, exp_bands = experience(row.get("experience_level"))
        edu_val = normalized(row.get("education_level"))

        for sk in target_keys:
            b = buckets[sk]
            b["total"] += 1
            if ind_lbl:
                b["industry_counts"][ind_lbl] += 1
            else:
                b["industry_missing"] += 1
            b["salary_status"][sal_status] += 1
            for band in sal_bands:
                b["salary_bands"][band] += 1
            b["exp_status"][exp_status] += 1
            for band in exp_bands:
                b["exp_bands"][band] += 1
            if edu_val:
                b["edu_counts"][edu_val] += 1
            else:
                b["edu_missing"] += 1

    # Strict cross-checks against active sidecars
    assert total_rows == EXPECTED_ROWS == expected_search_total, f"Row count mismatch: {total_rows} vs {expected_search_total}"
    assert dict(year_counts) == expected_year_counts, f"Year counts mismatch: {dict(year_counts)} vs {expected_year_counts}"

    all_b = buckets["all"]
    for lbl, exp_cnt in allowed_counts.items():
        actual_cnt = all_b["industry_counts"][lbl]
        assert actual_cnt == exp_cnt, f"Industry dropdown mismatch for {lbl!r}: {actual_cnt} vs {exp_cnt}"

    for (field, band), exp_cnt in expected_members.items():
        if field == "salary_band":
            actual_cnt = all_b["salary_bands"][band]
        elif field == "experience_band":
            actual_cnt = all_b["exp_bands"][band]
        elif field == "education":
            actual_cnt = all_b["edu_counts"][band]
        else:
            continue
        assert actual_cnt == exp_cnt, f"Member count mismatch for {(field, band)}: {actual_cnt} vs {exp_cnt}"

    for key, exp_cnt in (filter_meta["statuses"]["salary"]).items():
        assert all_b["salary_status"][key] == exp_cnt, f"Salary status mismatch for {key}"
    for key, exp_cnt in (filter_meta["statuses"]["experience_level"]).items():
        assert all_b["exp_status"][key] == exp_cnt, f"Experience status mismatch for {key}"

    available_years = sorted(year_counts.keys())
    year_series = {
        "scope": "historical_all_years",
        "overlapping": False,
        "denominator": total_rows,
        "items": [
            {
                "key": str(yr),
                "year": yr,
                "label": str(yr),
                "count": int(year_counts[yr]),
                "share": _share(int(year_counts[yr]), total_rows),
            }
            for yr in available_years
        ],
    }
    assert sum(item["count"] for item in year_series["items"]) == total_rows

    scopes = {"all": _build_scope_payload(buckets["all"], allowed_keys, edu_labels)}
    for yr in available_years:
        scopes[str(yr)] = _build_scope_payload(buckets[str(yr)], allowed_keys, edu_labels)

    created_at = datetime.now(timezone.utc).isoformat()
    payload = {
        "version": INSIGHTS_VERSION,
        "index_run": index_run,
        "filter_run": filter_run,
        "parser_policy_version": PARSER_POLICY_VERSION,
        "created_at": created_at,
        "available_years": available_years,
        "year_series": year_series,
        "scopes": scopes,
    }
    insights_bytes = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    insights_path.write_bytes(insights_bytes)

    manifest = {
        "version": INSIGHTS_VERSION,
        "run_id": out_dir.name,
        "index_run": index_run,
        "filter_run": filter_run,
        "parser_policy_version": PARSER_POLICY_VERSION,
        "filter_sqlite_sha256": filter_meta.get("sqlite_sha256"),
        "rows": total_rows,
        "available_years": available_years,
        "created_at": created_at,
        "insights_sha256": hashlib.sha256(insights_bytes).hexdigest(),
        "allowed_industry_groups": len(allowed_labels),
        "total_grouped_industries": scopes["all"]["totals"]["industry_groups"],
        "policy": (
            "Derived read-only aggregate from jobs_raw validated against active search_index "
            "and product_job_filters sidecars. Salary/experience bands overlap via interval intersection."
        ),
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.activate:
        if out_dir.parent.name != "runs" or out_dir.parents[1].name != "user_insights":
            raise ValueError("Expected outputs/user_insights/runs/<run_id>")
        pointer = out_dir.parents[1] / "current.tmp.json"
        pointer.write_text(json.dumps({"run_id": out_dir.name}) + "\n", encoding="utf-8")
        os.replace(pointer, out_dir.parents[1] / "current.json")

    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == "__main__":
    main()
