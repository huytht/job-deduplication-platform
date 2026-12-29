"""Opt in on a single-worker VPS after the normal Web setup. Run from the repo root."""
import json
import os
import re
import secrets
import subprocess
from pathlib import Path

os.umask(0o077)
state = Path("deploy/state")
host = json.loads((state/"config.json").read_text())["domain"]
if not re.fullmatch(r"[a-z0-9.-]+", host):
    raise SystemExit("Invalid domain")
env = state/"web.env"
lines = env.read_text().splitlines()
if any(s.startswith("CAREER_DEMO_") for s in lines):
    raise SystemExit("Demo configuration already present.")
password = secrets.token_hex(32)
script = r"""
const a = db.getSiblingDB("admin");
if (!a.auth(process.env.MONGO_INITDB_ROOT_USERNAME, process.env.MONGO_INITDB_ROOT_PASSWORD)) quit(1);
const d = db.getSiblingDB("career_demo");
if (d.getCollectionNames().length || a.getRole("career_demo_access") || a.getUser("career_demo_web")) quit(2);
const shared = ["jobs_raw","jobs_clean","duplicate_candidates","auto_clusters",
                "company_analytics","canonical_mapping","review_publication"];
const grants = shared.map(collection => ({resource:{db:"tinix",collection},actions:["find","collStats"]}));
grants.push({resource:{db:"career_demo",collection:""},actions:["find","insert","update","remove",
             "createIndex","createCollection","listCollections"]});
a.createRole({role:"career_demo_access", privileges:grants, roles:[]});
a.createUser({user:"career_demo_web",pwd:PASSWORD,roles:[{db:"admin",role:"career_demo_access"}]});
"""
cmd = ["docker","compose","-f","deploy/compose.yml","exec","-T","mongo","mongosh","--quiet","--file","/dev/stdin"]
proc = subprocess.run(cmd, input=script.replace("pwd:PASSWORD","pwd:"+json.dumps(password)).encode(),
                      capture_output=True)
if proc.returncode:
    raise SystemExit("Demo provisioning stopped. Check for existing demo users, roles or collections.")
uri = "mongodb://career_demo_web:"+password+"@mongo:27017/career_demo?authSource=admin"
lines += ["CAREER_DEMO_HOST="+host, "CAREER_DEMO_URI="+uri]
new = state/"web.env.new"
new.write_text("\n".join(lines)+"\n")
new.chmod(0o600)
new.replace(env)
print("Demo workspace configured. Recreate the web service to activate.")
