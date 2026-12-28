"""Export application DB and serving outputs from an existing project, without secrets."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",required=True,type=Path,help="Existing project with data and .secrets/accounts.json")
    parser.add_argument("--out",required=True,type=Path,help="New private output directory")
    args=parser.parse_args()
    source=args.source.resolve()
    args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    try:
        accounts=json.loads((source/".secrets/accounts.json").read_text())
        a=next(a for a in accounts if a["user"]=="tinix_admin")
        from urllib.parse import quote
        uri="mongodb://"+quote(a["user"],safe="")+":"+quote(a["password"],safe="")+"@127.0.0.1:27017/?authSource=admin"
        cmd=["docker","compose","-f","docker/docker-compose.yml","exec","-T","mongo","mongodump","--config","/dev/stdin","--db","tinix","--archive","--gzip"]
        with (args.out/"mongo.archive.gz").open("wb") as file:
            p=subprocess.run(cmd,cwd=source,input=json.dumps({"uri":uri}).encode(),stdout=file,stderr=subprocess.PIPE)
        if p.returncode:
            raise RuntimeError("Database export failed. Check credentials and source MongoDB service.")
        outputs=args.out/"outputs"
        outputs.mkdir()
        required=["search_index","product_job_filters","canonical_serving"]
        optional=["user_insights","product","r_tables","r_figures","benchmarks","web"]
        for name in required+optional:
            original=source/"outputs"/name
            if not original.exists():
                if name in required: raise FileNotFoundError(name)
                continue
            # Exclude large offline CSV/training artifacts; the Web reads benchmark summaries only.
            if name=="benchmarks":
                (outputs/name).mkdir()
                for f in original.glob("*.csv"):
                    if f.stat().st_size<5_000_000:shutil.copy2(f,outputs/name/f.name)
            else:
                shutil.copytree(original,outputs/name,symlinks=False)
        manifest={}
        for p in args.out.rglob("*"):
            if p.is_file():
                h=hashlib.sha256()
                with p.open("rb") as f:
                    for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
                manifest[str(p.relative_to(args.out))]=h.hexdigest()
        (args.out/"sha256.json").write_text(json.dumps(manifest,indent=2))
        (args.out/"EXPORT_COMPLETE").touch()
        print("Export complete. Transfer this private directory over SSH:",args.out)
    except Exception:
        print("Incomplete export. Do not deploy this directory.")
        raise

if __name__=="__main__":
    main()
