"""Ingest the pinned Tinix snapshot into the dedicated Milestone 1 database."""

import csv
import hashlib
import os
from pathlib import Path
from time import perf_counter

import pyarrow.parquet as pq
from pymongo import MongoClient, ReplaceOne

from smoke_ingest import SOURCE_REVISION

ROWS = 606_878
DB_NAME = "tinix"
CHECKSUM = "4d5e11b58490edc40900386986de71e844cd9f0f3a5fc714418747f66462f834"


def main():
    path = Path("data/data.parquet")
    with path.open("rb") as handle:
        assert hashlib.file_digest(handle, "sha256").hexdigest() == CHECKSUM
    start = perf_counter()
    parquet = pq.ParquetFile(path)
    assert parquet.metadata.num_rows == ROWS
    with MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=10000) as mongo:
        raw = mongo[DB_NAME].jobs_raw
        initial = raw.estimated_document_count()
        assert raw.count_documents({"source_revision": {"$ne": SOURCE_REVISION}}) == 0
        processed = 0
        for batch in parquet.iter_batches(batch_size=4000):
            docs = batch.to_pylist()
            for doc in docs:
                doc["_id"], doc["source_revision"] = doc["id"], SOURCE_REVISION
            if initial == 0:
                raw.insert_many(docs, ordered=False)
            else:
                raw.bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs], ordered=False)
            processed += len(docs)
            if processed % 80000 == 0:
                print(f"Ingest {processed:,}/{ROWS:,}", flush=True)
        write_s = perf_counter() - start
        raw.create_index([("job_industry", 1), ("year", 1)])
        count = raw.count_documents({})
        it = raw.count_documents({"job_industry": "IT phần mềm"})
        assert count == ROWS and it == 1962
        total_s = perf_counter() - start
        with Path("outputs/benchmarks/ingest.csv").open("w", encoding="utf8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["rows", "it_rows", "ingest_write_s", "index_verify_s", "ingest_total_s", "mode", "mongo", "source_revision"])
            writer.writerow([count, it, round(write_s, 3), round(total_s - write_s, 3), round(total_s, 3),
                             "initial_insert" if initial == 0 else "upsert", mongo.server_info()["version"], SOURCE_REVISION])
        print(f"INGEST PASS rows={count} IT={it} total_s={total_s:.3f}", flush=True)


if __name__ == "__main__":
    main()
