"""Run mongosh with local credentials without putting passwords in argv/history."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote


def redact(text, accounts):
    for item in accounts:
        secret = item.get("password", "")
        if secret:
            for variant in (secret, json.dumps(secret)[1:-1], quote(secret, safe="")):
                text = text.replace(variant, "[REDACTED]")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--account', default='tinix_admin')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--eval')
    source.add_argument('--file', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    accounts = json.loads((root / '.secrets/accounts.json').read_text())
    account = next(a for a in accounts if a['user'] == args.account)
    auth = 'const login = ' + json.dumps(account) + ';\n'
    auth += 'db.getSiblingDB("admin").auth(login.user, login.password);\n'
    code = args.file.read_text() if args.file else args.eval
    command = ['docker', 'compose', '-f', 'docker/docker-compose.yml',
               'exec', '-T', 'mongo', 'mongosh', '--quiet', '--file', '/dev/stdin']
    wrapped = ('try {\n' + auth + code + '\n'
               '} catch (error) { console.error(error.name + ": " + error.message); quit(1); }\n')
    result = subprocess.run(command, input=wrapped, text=True, cwd=root, capture_output=True)
    sys.stdout.write(redact(result.stdout, accounts))
    sys.stderr.write(redact(result.stderr, accounts))
    raise SystemExit(result.returncode)


if __name__ == '__main__':
    main()
