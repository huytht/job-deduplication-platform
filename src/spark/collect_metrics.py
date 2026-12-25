"""Collect task spill from Spark event logs and combine the benchmark CSVs."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path

OUT = Path("outputs/benchmarks")
EVENTS = Path("outputs/.m1_work/events")
SIZES = (10_000, 100_000, 606_878)


def load_csv(path):
    with path.open(encoding="utf8", newline="") as handle:
        return list(csv.DictReader(handle))


def event_spill():
    latest = {}
    for path in sorted(EVENTS.iterdir(), key=lambda p: p.stat().st_mtime):
        if not path.is_file() or path.name.startswith(".") or path.name.endswith(".inprogress"):
            continue
        app = None
        stage_group = {}
        spills = defaultdict(lambda: [0, 0])
        with path.open(encoding="utf8") as handle:
            for line in handle:
                event = json.loads(line)
                name = event["Event"]
                if name == "SparkListenerApplicationStart":
                    app = event["App Name"]
                elif name == "SparkListenerJobStart":
                    group = (event.get("Properties") or {}).get("spark.jobGroup.id")
                    if group:
                        for stage in event["Stage IDs"]:
                            stage_group.setdefault(stage, group)
                elif name == "SparkListenerTaskEnd":
                    group = stage_group.get(event["Stage ID"])
                    if group:
                        metrics = event.get("Task Metrics") or {}
                        spills[group][0] += metrics.get("Disk Bytes Spilled", 0)
                        spills[group][1] += metrics.get("Memory Bytes Spilled", 0)
        if app:
            latest[app] = dict(spills)
    return latest


def collect():
    event_logs = event_spill()
    layer1 = load_csv(OUT / "layer1_stages.csv")
    all_stages = []
    records = []
    for n in SIZES:
        path = OUT / f"n{n}_metrics.csv"
        if not path.exists():
            continue
        result = load_csv(path)[0]
        phases = load_csv(OUT / f"n{n}_stages.csv")
        app = f"Tinix-M1-n{n}"
        missing_events = app not in event_logs
        result["peak_rss_mib"] = round(max(int(p["peak_rss_bytes"]) for p in phases) / 2**20, 2)
        result["disk_spill_bytes"] = "" if missing_events else sum(x[0] for x in event_logs[app].values())
        result["memory_spill_bytes"] = "" if missing_events else sum(x[1] for x in event_logs[app].values())
        for p in phases:
            result[p["stage"] + "_s"] = p["seconds"]
        if n == SIZES[-1]:
            result.update({p["stage"] + "_s": p["seconds"] for p in layer1})
        all_stages.extend(stage_rows(phases, event_logs.get(app), str(n)))
        records.append(result)
    if not records:
        raise ValueError("no benchmark results")
    all_stages += list(stage_rows(layer1, event_logs.get("Tinix-M1-layer1"), "layer1"))
    write_csv(OUT / "benchmark_stages.csv", all_stages)
    write_csv(OUT / "benchmark_summary.csv", records)
    return records


def stage_rows(phases, spill, scope):
    for row in phases:
        disk, memory = ("", "") if spill is None else spill.get(row["stage"], (0, 0))
        yield {"scope": scope, **row, "disk_spill_bytes": disk, "memory_spill_bytes": memory}


def write_csv(path, rows):
    columns = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", encoding="utf8", newline="") as handle:
        writer = csv.DictWriter(handle, columns)
        writer.writeheader()
        writer.writerows(rows)


def gate(records):
    row = next(r for r in records if r["n"] == "100000")
    seconds = sum(float(row.get(k, 0)) for k in ("feature_preparation_s", "lsh_buckets_s", "lsh_join_score_rules_s"))
    approved = (row["lsh_status"] == "ok" and seconds <= 150 and
                float(row["peak_rss_mib"]) <= 7168 and row["disk_spill_bytes"] != "" and
                int(row["disk_spill_bytes"]) <= 1024**3)
    result = {"run_full_lsh": approved, "algorithm_s": round(seconds, 3),
              "peak_rss_mib": row["peak_rss_mib"], "disk_spill_bytes": row["disk_spill_bytes"],
              "limits": "algorithm <= 150s, RSS <= 7 GiB, disk spill <= 1 GiB, LSH complete"}
    (OUT / "full_gate.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(json.dumps(result))
    return approved


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", action="store_true")
    options = parser.parse_args()
    records = collect()
    if options.gate:
        raise SystemExit(0 if gate(records) else 2)
