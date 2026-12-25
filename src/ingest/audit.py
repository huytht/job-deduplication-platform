"""Profile the 15 largest company/year groups and sample ambiguous experience labels."""

import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path
import random
import re

import pyarrow.parquet as pq

from normalization import digest, normalize

PLACEHOLDER = re.compile(
    r"^(?:(?:công ty|doanh nghiệp|nhà tuyển dụng) )?"
    r"(?:ẩn danh|giấu tên|không tiết lộ|không công khai|không cung cấp|"
    r"không xác định|chưa xác định|chưa cập nhật|confidential|undisclosed|"
    r"n/a|unknown|anonymous)(?: (?:company|employer))?$"
)
ANONYMITY_HINT = re.compile(r"\b(?:confidential|ẩn danh|giấu tên|không tiết lộ|không công khai|undisclosed)\b")
GENERIC_NAMES = {"công ty", "nhà tuyển dụng", "phòng nhân sự", "-", "."}
AGENCY_HINT = re.compile(r"headhunt|nhân sự|tuyển dụng hộ|recruitment|staffing")


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parquet", type=Path)
    parser.add_argument("--outputs", type=Path, default=Path("outputs"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    args.outputs.mkdir(parents=True, exist_ok=True)
    parquet = pq.ParquetFile(args.parquet)

    counts = Counter()
    companies = Counter()
    missing_company = 0
    for batch in parquet.iter_batches(columns=["company_name", "year"]):
        for company, year in zip(*(col.to_pylist() for col in batch.columns), strict=True):
            key = normalize(company)
            if key is None:
                missing_company += 1
            elif year is not None:
                counts[key, year] += 1
                companies[key] += 1
    top = sorted(counts, key=lambda key: (-counts[key], key))[:15]
    top_keys = set(top)

    fingerprints = defaultdict(set)
    originals = defaultdict(Counter)
    rand = random.Random(args.seed)
    experience_sample = []
    experience_count = 0
    fields = ["company_name", "year", "job_title", "job_description", "requirements", "experience_level"]
    for batch in parquet.iter_batches(batch_size=8192, columns=fields):
        columns = [col.to_pylist() for col in batch.columns]
        for company, year, title, desc, req, exp in zip(*columns, strict=True):
            key = normalize(company), year
            if key in top_keys:
                originals[key][company] += 1
                fingerprints[key].add(digest(key[0], normalize(title), normalize(desc), normalize(req)))
            if exp != "Không":
                continue
            experience_count += 1
            if len(experience_sample) < 15:
                experience_sample.append((title, " ".join((req or "").split())[:480]))
            else:
                index = rand.randrange(experience_count)
                if index < 15:
                    experience_sample[index] = (title, " ".join((req or "").split())[:480])

    top_rows = []
    for key in top:
        count, remaining = counts[key], len(fingerprints[key])
        names = [name for name, _ in originals[key].most_common(2)]
        top_rows.append((*key, count, count * (count - 1) // 2,
                         remaining, remaining * (remaining - 1) // 2, *names, *[""] * (2 - len(names))))
    write_csv(args.outputs / "m0_top15_groups.csv",
              ("company_key", "year", "raw_rows", "raw_pairs", "remaining_rows",
               "remaining_pairs", "company_name_1", "company_name_2"), top_rows)
    write_csv(args.outputs / "m0_experience_sample.csv", ("job_title", "requirements_prefix"),
              experience_sample)
    flags = [(name, count, "placeholder_candidate") for name, count in companies.most_common()
             if PLACEHOLDER.fullmatch(name) or name in GENERIC_NAMES]
    flags += [(name, count, "anonymity_name_hint") for name, count in companies.most_common()
              if ANONYMITY_HINT.search(name) and not PLACEHOLDER.fullmatch(name)]
    flags += [(name, count, "agency_name_hint") for name, count in companies.most_common()
              if AGENCY_HINT.search(name) and name not in GENERIC_NAMES][:15]
    write_csv(args.outputs / "m0_company_flags.csv", ("company_key", "raw_rows", "flag"), flags)
    print(f"COMPANY FLAGS missing={missing_company} placeholders={sum(1 for _, _, tag in flags if tag == 'placeholder_candidate')}")
    print(f"AUDIT PASS rows={parquet.metadata.num_rows} groups={len(counts)} "
          f"experience_khong={experience_count} sampled={len(experience_sample)} seed={args.seed}")
    for key, year, before, pairs, after, remaining_pairs, *names in top_rows:
        print(f"{key} | {year} | {before} | {pairs} | {after} | {remaining_pairs} | {' / '.join(filter(None, names))}")


if __name__ == "__main__":
    main()
