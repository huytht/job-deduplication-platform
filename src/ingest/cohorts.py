"""Build nested, reproducible benchmark cohorts while prioritizing complete company/year groups."""
from collections import defaultdict
import csv
from pathlib import Path
import random

import pyarrow.parquet as pq

from normalization import normalize

SEED = 42
LIMITS = (10_000, 100_000)
WORK = Path("outputs/.m1_work")


def main():
    groups = defaultdict(list)
    selected = {}
    file = pq.ParquetFile("data/data.parquet")
    for batch in file.iter_batches(columns=["id", "company_name", "year", "job_industry"]):
        for jid, company, year, industry in zip(*(c.to_pylist() for c in batch.columns), strict=True):
            if industry == "IT phần mềm":
                selected[jid] = LIMITS[0]
            else:
                key = normalize(company)
                groups[(key, year, jid if key is None else 0)].append(jid)
    assert len(selected) == 1962
    original_groups = len(groups)
    keys = sorted(groups, key=lambda k: (k[0] or "", k[1], k[2]))
    random.Random(SEED).shuffle(keys)
    partial = []
    for limit in LIMITS:
        remaining = limit - len(selected)
        for key in keys:
            rows = groups.get(key)
            if rows and len(rows) <= remaining:
                selected.update((jid, limit) for jid in rows)
                remaining -= len(rows)
                del groups[key]
            if remaining == 0:
                break
        if remaining:
            key = next(k for k in keys if k in groups)
            assert len(groups[key]) > remaining
            taken = sorted(groups[key])[:remaining]
            selected.update((jid, limit) for jid in taken)
            groups[key] = sorted(set(groups[key]) - set(taken))
            partial.append((limit, *key, remaining))
        assert len(selected) == limit

    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK / "cohorts.csv").open("w", encoding="utf8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("id", "cohort_min_n"))
        writer.writerows(sorted(selected.items()))
    print(f"COHORT PASS seeds={SEED} nested={LIMITS} it_in_10k=1962 other_groups={original_groups} partial={partial}", flush=True)


if __name__ == "__main__":
    main()
