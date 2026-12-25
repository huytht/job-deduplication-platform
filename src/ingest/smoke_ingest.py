"""Sample 250 IT software and 750 other Tinix records and upsert them to MongoDB."""

from bisect import bisect_left
import os
from pathlib import Path
import random

import pyarrow.parquet as pq
from pymongo import MongoClient, ReplaceOne

SOURCE_REVISION = "679c3a17347ff6ce769d9bf510c122a087493cf6"
DB_NAME = "tinix_milestone0"


def read_sample(path):
    parquet = pq.ParquetFile(path)
    it, other = [], []
    offset = 0
    for batch in parquet.iter_batches(columns=["job_industry"]):
        for index, industry in enumerate(batch.column(0).to_pylist(), start=offset):
            (it if industry == "IT phần mềm" else other).append(index)
        offset += batch.num_rows

    rand = random.Random(42)
    positions = sorted(rand.sample(it, 250) + rand.sample(other, 750))
    offset = 0
    docs = []
    for batch in parquet.iter_batches(batch_size=4096):
        start = bisect_left(positions, offset)
        stop = bisect_left(positions, offset + batch.num_rows)
        if start != stop:
            docs.extend(batch.take([index - offset for index in positions[start:stop]]).to_pylist())
        offset += batch.num_rows
    for doc in docs:
        doc["_id"] = doc["id"]
        doc["source_revision"] = SOURCE_REVISION
    return docs


def main():
    docs = read_sample(Path("data/data.parquet"))
    assert len(docs) == len({d["_id"] for d in docs}) == 1000
    with MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=10000) as mongo:
        db = mongo[DB_NAME]
        db.jobs_raw.create_index([("job_industry", 1), ("year", 1)])
        db.jobs_raw.bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs])
        stored = db.jobs_raw.count_documents({"source_revision": SOURCE_REVISION})
        it = db.jobs_raw.count_documents({"source_revision": SOURCE_REVISION, "job_industry": "IT phần mềm"})
        assert stored == 1000 and it == 250, (stored, it)
        print(f"PARQUET -> MONGODB PASS mongo={mongo.server_info()['version']} raw={stored} IT={it} other={stored-it}")


if __name__ == "__main__":
    main()
