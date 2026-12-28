"""Verify transfer integrity before importing any serving data."""
import hashlib
import json
from pathlib import Path
import sys
root=Path(sys.argv[1]).resolve()
manifest=json.loads((root/"sha256.json").read_text())
if "mongo.archive.gz" not in manifest:raise SystemExit("Missing MongoDB archive in manifest")
for name,expected in manifest.items():
    p=(root/name).resolve()
    if not p.is_relative_to(root):raise SystemExit("Invalid manifest path")
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    if h.hexdigest()!=expected:raise SystemExit("Bundle verification failed: "+name)
for name in ["search_index","canonical_serving","product_job_filters"]:
    if not (root/"outputs"/name/"current.json").is_file():
        raise SystemExit("Missing current manifest: "+name)
print("Bundle integrity verified.")
