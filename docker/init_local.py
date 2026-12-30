"""First run only. Create a private, local Compose project with empty MongoDB."""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DOCKER = ROOT / "docker"
PRIVATE = ROOT / ".secrets"
COMPOSE = ["docker", "compose", "-f", "docker/docker-compose.yml"]


def write_private(name, value):
    with (PRIVATE / name).open("x", encoding="utf-8") as stream:
        stream.write(value)


def mongo(code):
    proc = subprocess.run(COMPOSE + ["exec", "-T", "mongo", "mongosh", "--quiet",
                                     "--file", "/dev/stdin"],
                          input=code, text=True, capture_output=True)
    if proc.returncode:
        raise SystemExit("MongoDB bootstrap failed. Preserve .secrets and the volume. "
                         "Check docker compose logs mongo. Do not retry on existing data.")


def main():
    os.chdir(ROOT)
    os.umask(0o077)
    project = os.environ.get("COMPOSE_PROJECT_NAME", "")
    if not re.fullmatch(r"joblocal[a-z0-9_-]*", project):
        raise SystemExit("Set COMPOSE_PROJECT_NAME to a new project starting with joblocal.")
    if PRIVATE.exists() or PRIVATE.is_symlink():
        raise SystemExit("Refusing to replace an existing .secrets directory.")
    volumes = subprocess.check_output(["docker", "volume", "ls", "-q"], text=True).splitlines()
    if project + "_mongo_data" in volumes:
        raise SystemExit("Existing MongoDB volume. Choose a different project name.")
    PRIVATE.mkdir(mode=0o700)
    users = [{"user": "tinix_" + name, "password": secrets.token_hex(32),
              "role": "root" if name == "admin" else "tinix_" + name + "_role"}
             for name in ("admin", "etl", "web", "viewer", "reviewer", "publisher")]
    write_private("accounts.json", json.dumps(users, indent=2) + "\n")
    for service, account in zip(("spark", "web"), users[1:3]):
        template = (DOCKER / (service + ".env.example")).read_text()
        write_private(service + ".env", template.replace("REPLACE_WITH_LOCAL_PASSWORD", account["password"]))
    subprocess.run([sys.executable, "src/ingest/prepare_product_secrets.py"], check=True)
    for directory in ("data", "outputs/benchmarks", "outputs/.m1_work/events",
                      "outputs/.spark-local", "outputs/.ivy2", "outputs/search_index/events",
                      "outputs/search_index/runs", "outputs/r_tables", "outputs/r_figures", "docs"):
        Path(directory).mkdir(parents=True, exist_ok=True)
    subprocess.run(COMPOSE + ["--profile", "tools", "config", "-q"], check=True)
    subprocess.run(COMPOSE + ["up", "-d", "--wait", "mongo"], check=True)
    # The first administrator is created over localhost inside the new container.
    admin = 'const first = ' + json.dumps(users[0]) + ';\nconst a = db.getSiblingDB("admin");\n'
    mongo(admin + 'a.createUser({user:first.user,pwd:first.password,roles:["root"]});')
    mongo(admin + 'a.auth(first.user, first.password);\nconst accounts = ' +
          json.dumps(users[1:]) + ';\n' + (DOCKER / "mongo_roles.js").read_text())
    subprocess.run([sys.executable, "docker/mongo_admin.py", "--file",
                    "docker/enable_product_access.js"], check=True)
    print("Local MongoDB ready. Keep .secrets private. Project:", project)


if __name__ == "__main__":
    main()
