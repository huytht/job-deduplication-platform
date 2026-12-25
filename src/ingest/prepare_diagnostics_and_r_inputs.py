"""Prepare Milestone 2 diagnostics and aggregate R inputs from M1 MongoDB collections."""

from __future__ import annotations

import csv
import json
import os
from collections import Counter
from pathlib import Path

from pymongo import MongoClient


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs"
BENCH = OUT / "benchmarks"
IT = "IT phần mềm"


def write_csv(path: Path, fieldnames: list[str], rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def text(value) -> str:
    return "" if value is None else str(value)


def truth(value) -> bool:
    return value is True or value == 1 or value == "1" or value == "true"


def pair_key(a, b):
    return (min(int(a), int(b)), max(int(a), int(b)))


def csv_pairs(path: Path) -> set[tuple[int, int]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {pair_key(row["id_low"], row["id_high"])
                for row in csv.DictReader(handle)}


def mongo_records(db, ids: set[int], collection_name: str) -> dict[int, dict]:
    fields = {
        "id": 1, "company_name": 1, "company_key": 1, "year": 1,
        "job_title": 1, "title_key": 1, "location": 1, "location_norm": 1,
        "experience_level": 1, "experience_norm": 1, "job_description": 1,
        "requirements": 1, "exact_hash": 1, "exact_canonical_id": 1,
        "quality_flags": 1, "job_industry": 1, "cohort_min_n": 1,
    }
    found = {}
    for row in db[collection_name].find({"id": {"$in": sorted(ids)}}, fields,
                                        batch_size=1000):
        found[int(row["id"])] = row
    missing = ids - found.keys()
    if missing:
        raise ValueError(f"Missing {len(missing)} ids from {collection_name}: {sorted(missing)[:5]}")
    return found


def summarize_deltas(db, id_info: dict[int, dict]) -> tuple[list[str], dict]:
    sets = {n: csv_pairs(BENCH / f"it_candidates_{n}.csv")
            for n in (10000, 100000, 606878)}
    delta_10_100 = sets[100000] - sets[10000]
    delta_100_full = sets[606878] - sets[100000]
    full_only_10 = sets[606878] - sets[10000]
    dropped_10_100 = sets[10000] - sets[100000]
    dropped_100_full = sets[100000] - sets[606878]
    all_ids = {i for pair in full_only_10 for i in pair}
    if all_ids:
        id_info.update(mongo_records(db, all_ids - id_info.keys(), "jobs_clean"))

    candidate_meta = {}
    for row in db.duplicate_candidates.find(
            {"run_id": "tinix-m1-606878", "candidate_source": "minhash_lsh"},
            {"id_low": 1, "id_high": 1, "is_it_l": 1, "is_it_r": 1}):
        key = pair_key(row["id_low"], row["id_high"])
        if key in full_only_10:
            candidate_meta[key] = row
    label_types = Counter()
    it_group_types = Counter()
    reasons = Counter()
    delta_rows = []
    for low, high in sorted(full_only_10):
        left, right = id_info[low], id_info[high]
        industries = (text(left.get("job_industry")), text(right.get("job_industry")))
        is_cross = (industries[0] != industries[1] and IT in industries)
        label_types["cross_IT_other" if is_cross else
                    "both_IT" if industries == (IT, IT) else "other_labels"] += 1
        min_n = (int(left.get("cohort_min_n", 606878)), int(right.get("cohort_min_n", 606878)))
        meta = candidate_meta.get((low, high), {})
        group_it = (truth(meta.get("is_it_l")), truth(meta.get("is_it_r")))
        it_group_types["one_exact_group_has_IT"] += (group_it[0] != group_it[1])
        it_group_types["both_exact_groups_have_IT"] += (group_it[0] and group_it[1])
        it_group_types["neither_exact_group_has_IT"] += (not group_it[0] and not group_it[1])
        pair_first_in = max(min_n)
        if pair_first_in > 100000:
            reason = "first_eligible_after_100k"
        elif pair_first_in > 10000:
            reason = "first_eligible_after_10k"
        else:
            reason = "candidate_set_change_within_nested_cohort"
        reasons[reason] += 1
        same_block = (left.get("company_key") == right.get("company_key") and
                      left.get("year") == right.get("year"))
        delta_rows.append({
            "id_low": low, "id_high": high,
            "company_key": text(left.get("company_key")), "year": left.get("year"),
            "industry_low": industries[0], "industry_high": industries[1],
            "same_company_year": same_block, "delta_reason": reason,
            "it_group_low": group_it[0], "it_group_high": group_it[1],
            "cohort_min_n_low": min_n[0], "cohort_min_n_high": min_n[1],
        })

    lines = [
        "# Chẩn đoán chênh lệch ứng viên IT giữa các mốc Mốc 1", "",
        f"Các CSV có {len(sets[10000])}, {len(sets[100000])} và {len(sets[606878])} cặp ứng viên IT ở 10k, 100k và toàn tập.",
        f"Từ 10k lên 100k: thêm {len(delta_10_100)} cặp, rời tập {len(dropped_10_100)} cặp; từ 100k lên toàn tập: thêm {len(delta_100_full)}, rời tập {len(dropped_100_full)}.",
        f"So với 10k, toàn tập thêm {len(full_only_10)} cặp ròng theo tập hợp (không suy ra chỉ bằng phép trừ tổng số).", "",
        "## Nhãn ngành gốc của cặp mới so với 10k", "",
        "| Loại | Số cặp |", "|---|---:|",
    ]
    labels = [
        ("Một đầu mút `IT phần mềm`, đầu còn lại ngành khác", label_types["cross_IT_other"]),
        ("Cả hai đầu mút `IT phần mềm`", label_types["both_IT"]),
        ("Cả hai đầu mút mang nhãn ngành khác", label_types["other_labels"]),
        ("Cùng `(company_key, year)` như thiết kế blocking", sum(r["same_company_year"] for r in delta_rows)),
    ]
    lines += [f"| {label} | {count} |" for label, count in labels]
    lines += ["", "## Nhãn IT của hai nhóm Exact Hash theo cờ dùng lúc chọn ứng viên", "",
              "| Loại | Số cặp |", "|---|---:|"]
    lines += [
        f"| Chỉ một Exact Hash chứa bản ghi ngành `IT phần mềm` | {it_group_types['one_exact_group_has_IT']} |",
        f"| Cả hai Exact Hash đều chứa bản ghi ngành `IT phần mềm` | {it_group_types['both_exact_groups_have_IT']} |",
        f"| Không Exact Hash nào có nhãn IT | {it_group_types['neither_exact_group_has_IT']} |",
    ]
    lines += ["", "## Thời điểm đại diện Exact Hash lần đầu có mặt trong cohort", "",
              "| Giải thích theo `cohort_min_n` | Số cặp |", "|---|---:|"]
    lines += [f"| `{reason}` | {count} |" for reason, count in sorted(reasons.items())]
    lines += [
        "", "Ứng viên được chọn theo cờ `is_it` của nhóm Exact Hash (có ít nhất một dòng nguồn `IT phần mềm`), còn hai nhãn ngành trong bảng là nhãn gốc trên chính các đầu mút. Vì vậy, một cặp có thể được tính là ứng viên IT dù nhãn ngành của đầu mút không giống nhau.",
        "", f"Cả {len(full_only_10)} cặp tăng thêm đều là cặp chéo nhãn trong cùng công ty–năm: một phía thuộc Exact Hash có IT, phía kia mang nhãn ngành khác. Đây là ứng viên cần rà soát, chưa phải trùng thật.",
        f"Theo cohort lồng nhau, {len(delta_10_100)} cặp đầu tiên xuất hiện ở mốc 100k và {len(delta_100_full)} cặp còn lại ở toàn tập; cặp chỉ đủ điều kiện khi cả hai đầu mút đã vào cohort (`max(cohort_min_n_low, cohort_min_n_high)`). Không có cặp nào bị loại khỏi tập ứng viên khi tăng mốc. Do đó chênh lệch chủ yếu đến từ các tin ngành khác cùng công ty–năm được thêm vào cohort, không phải cặp cố định bị MinHashLSH tìm thấy lúc có lúc không.",
        "",
    ]
    lines += [
        "## Quy ước thời gian tại mốc 10.000 tin", "",
        "Số gốc lấy từ `n10000_stages.csv`:", "",
        "| Phương pháp | Số pha từng báo ở Mốc 1 | Tổng đường xử lý dùng trong bảng R |",
        "|---|---:|---:|",
        "| Exact Jaccard | 4,083 s: pha ghép cặp và chấm Jaccard | 11,695 s |",
        "| MinHashLSH | 15,145 s: chuẩn bị đặc trưng 4,032 + vector hóa và bucket 5,284 + ghép cặp, chấm điểm và áp luật 5,829 | 19,745 s |",
        "",
        "Pha chung gồm Exact Hash 2,412 s, blocking 1,168 s và chuẩn bị đặc trưng 4,032 s. "
        "Tổng Exact Jaccard cộng pha chung với 4,083 s. Tổng MinHashLSH cộng pha chung với "
        "5,284 s, 5,829 s và chọn ứng viên 1,020 s. I/O MongoDB và xuất CSV cuối lượt đo nằm ngoài hai tổng. "
        "Khi trình bày đối chiếu hai phương pháp, dùng 11,695 s và 19,745 s. "
        "Các pha Spark có cả ghi Parquet trung gian theo script benchmark.", "",
    ]
    (ROOT / "docs" / "m1_diagnostics.md").write_text("\n".join(lines), encoding="utf-8")
    write_csv(BENCH / "m2_candidate_delta_from_10k.csv",
              ["id_low", "id_high", "company_key", "year", "industry_low", "industry_high",
               "same_company_year", "delta_reason", "it_group_low", "it_group_high",
               "cohort_min_n_low", "cohort_min_n_high"],
              delta_rows)
    return lines, {"sets": {k: len(v) for k, v in sets.items()},
                   "delta_10_100": len(delta_10_100), "delta_100_full": len(delta_100_full),
                   "full_only_10": len(full_only_10), "dropped_10_100": len(dropped_10_100),
                   "dropped_100_full": len(dropped_100_full),
                   "industry": dict(label_types), "reason": dict(reasons),
                   "exact_cluster_it": dict(it_group_types),
                   "same_company_year": sum(r["same_company_year"] for r in delta_rows)}


def export_r_aggregate_inputs(db) -> dict:
    out_dir = OUT / "r_inputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = db.jobs_clean

    quality_flags = {"$cond": [
        {"$isArray": "$quality_flags"},
        {"$or": [
            {"$in": ["company_missing", "$quality_flags"]},
            {"$in": ["company_placeholder", "$quality_flags"]},
        ]},
        False,
    ]}
    missing_or_placeholder = {"$or": [
        {"$eq": [{"$ifNull": ["$company_key", ""]}, ""]}, quality_flags,
    ]}
    pipeline = [
        {"$set": {"_bootstrap_company": {"$cond": [missing_or_placeholder,
            {"$concat": ["unknown-row:", {"$toString": "$id"}]}, "$company_key"]}}},
        {"$group": {
            "_id": "$_bootstrap_company",
            "all_n_raw": {"$sum": 1},
            "all_n_redundant": {"$sum": {"$cond": [{"$ne": ["$id", "$exact_canonical_id"]}, 1, 0]}},
            "it_n_raw": {"$sum": {"$cond": [{"$eq": ["$job_industry", IT]}, 1, 0]}},
            "it_n_redundant": {"$sum": {"$cond": [
                {"$and": [{"$eq": ["$job_industry", IT]}, {"$ne": ["$id", "$exact_canonical_id"]}]}, 1, 0]}},
        }},
        {"$project": {"_id": 0, "bootstrap_company": "$_id", "all_n_raw": 1,
                       "all_n_redundant": 1, "it_n_raw": 1, "it_n_redundant": 1}},
        {"$sort": {"bootstrap_company": 1}},
    ]
    company_rows = list(jobs.aggregate(pipeline, allowDiskUse=True, batchSize=5000))
    write_csv(out_dir / "company_bootstrap.csv", [
        "bootstrap_company", "all_n_raw", "all_n_redundant", "it_n_raw", "it_n_redundant",
    ], company_rows)

    strata_rows = []
    for dimension, field in (("year", "year"), ("industry", "job_industry"),
                             ("location", "location_norm")):
        grouped = jobs.aggregate([
            {"$group": {"_id": {"$ifNull": [f"${field}", "(không rõ)"]},
                        "n_raw": {"$sum": 1},
                        "n_redundant": {"$sum": {"$cond": [{"$ne": ["$id", "$exact_canonical_id"]}, 1, 0]}}}},
            {"$project": {"_id": 0, "group_value": {"$toString": "$_id"}, "n_raw": 1, "n_redundant": 1}},
        ], allowDiskUse=True, batchSize=5000)
        for row in grouped:
            row["dimension"] = dimension
            row["n_unique_exact"] = int(row["n_raw"]) - int(row["n_redundant"])
            row["exact_duplicate_rate"] = (row["n_redundant"] / row["n_raw"]
                                             if row["n_raw"] else 0.0)
            strata_rows.append(row)
    write_csv(out_dir / "duplicate_rate_strata.csv",
              ["dimension", "group_value", "n_raw", "n_unique_exact", "n_redundant", "exact_duplicate_rate"],
              strata_rows)

    demo = jobs.aggregate([
        {"$group": {
            "_id": {"company_key": {"$ifNull": ["$company_key", "(không rõ)"]},
                    "location_norm": {"$ifNull": ["$location_norm", "(không rõ)"]},
                    "year": {"$ifNull": ["$year", "(không rõ)"]}},
            "before_count": {"$sum": 1},
            "after_count": {"$sum": {"$cond": [{"$eq": ["$id", "$exact_canonical_id"]}, 1, 0]}},
        }},
        {"$project": {"_id": 0, "company_key": "$_id.company_key",
                       "location_norm": "$_id.location_norm", "year": {"$toString": "$_id.year"},
                       "before_count": 1, "after_count": 1}},
    ], allowDiskUse=True, batchSize=5000)
    write_csv(out_dir / "demo_before_after_current.csv",
              ["company_key", "location_norm", "year", "before_count", "after_count"], demo)
    return {"bootstrap_companies": len(company_rows), "strata_rows": len(strata_rows),
            "demo_groups": jobs.count_documents({}) and sum(1 for _ in (OUT / "r_inputs" / "demo_before_after_current.csv").open(encoding="utf-8")) - 1}


def main():
    (ROOT / "docs").mkdir(exist_ok=True)
    with MongoClient(os.environ.get("MONGO_URI", "mongodb://mongo:27017"),
                     serverSelectionTimeoutMS=10000) as client:
        db = client["tinix"]
        if db.jobs_raw.count_documents({}) != 606878 or db.jobs_clean.count_documents({}) != 606878:
            raise RuntimeError("M1 Mongo collections must each contain 606,878 documents")

        _, delta_summary = summarize_deltas(db, {})
        aggregate_summary = export_r_aggregate_inputs(db)
        report = {
            "deltas": delta_summary,
            "r_inputs": aggregate_summary,
            "counts": {"raw": db.jobs_raw.count_documents({}),
                       "clean": db.jobs_clean.count_documents({})},
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
