"""Import a prepared database and install the existing application roles."""
import json
from pathlib import Path
import subprocess
import sys

state=Path("deploy/state")
c=json.loads((state/"config.json").read_text())
base=["docker","compose","-f","deploy/compose.yml","exec","-T","mongo"]
uri="mongodb://platform_root:"+c["root_password"]+"@127.0.0.1:27017/?authSource=admin"
if sys.argv[1]=="restore":
    command=base+["mongorestore","--config","/dev/stdin","--archive=/tmp/seed.gz","--gzip","--nsInclude=tinix.*"]
    payload=json.dumps({"uri":uri})
elif sys.argv[1]=="roles":
    payload="db.getSiblingDB('admin').auth('platform_root',"+json.dumps(c["root_password"])+");\n"
    # The dump contains application collections only, never admin users/roles.
    payload+="const accounts = "+json.dumps([dict(user="tinix_web",password=c["web_password"],role="tinix_web_role")])+";\n"
    # The original bootstrap creates views; omit any restored view before recreating it.
    payload+="for(const n of ['v_company_analytics','v_auto_clusters','v_job_quality']) { if(db.getSiblingDB('tinix').getCollectionInfos({name:n,type:'view'}).length) db.getSiblingDB('tinix').getCollection(n).drop(); }\n"
    payload+="function upsertRole(x) { const a=db.getSiblingDB('admin'); if(a.getRole(x.role)) a.updateRole(x.role,{privileges:x.privileges,roles:x.roles}); else a.createRole(x); }\n"
    payload+="function upsertUser(x) { const a=db.getSiblingDB('admin'); if(a.getUser(x.user)) a.updateUser(x.user,{pwd:x.pwd,roles:x.roles}); else a.createUser(x); }\n"
    payload+=Path("docker/mongo_roles.js").read_text().replace("admin.createRole(", "upsertRole(").replace("admin.createUser(", "upsertUser(")+"\n"+Path("docker/enable_product_access.js").read_text()
    command=base+["mongosh","--quiet","--file","/dev/stdin"]
else:
    raise SystemExit("Unknown task")
p=subprocess.run(command,input=payload.encode(),capture_output=True)
if p.returncode:
    # Keep parser errors from disclosing the credential-bearing input line.
    raise SystemExit("MongoDB task failed. Inspect database state locally before retrying.")
print("MongoDB task completed:",sys.argv[1])
