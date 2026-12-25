"""Create initial product users without printing passwords or resetting users.

Run in a one-off Web container with only .secrets mounted at /run/tinix-secrets.
The production Web container does not mount that directory.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets

from src.web.app import db
from src.web.auth import hash_password


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--credentials-file', type=Path,
                        default=Path('/run/tinix-secrets/ui_accounts.json'))
    args = parser.parse_args()
    path = args.credentials_file
    if path.exists():
        accounts = json.loads(path.read_text())
    else:
        labels = {'admin': 'Quản trị Tinix', 'reviewer': 'Người rà soát',
                  'publisher': 'Người xuất bản', 'viewer': 'Người xem'}
        accounts = [{'username': role, 'role': role, 'display_name': label,
                     'password': secrets.token_urlsafe(24)} for role, label in labels.items()]
        with path.open('x', encoding='utf-8') as handle:
            json.dump(accounts, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
        path.chmod(0o600)
    for account in accounts:
        if db.app_users.find_one({'username': account['username']}):
            print('Kept existing user:', account['username'])
            continue
        now = datetime.now(timezone.utc)
        db.app_users.insert_one({'username': account['username'],
                                 'display_name': account['display_name'],
                                 'role': account['role'], 'active': True,
                                 'password_hash': hash_password(account['password']),
                                 'created_at': now, 'updated_at': now,
                                 'password_changed_at': now})
        print('Created user:', account['username'], 'role:', account['role'])
    print('Passwords are in the protected local credentials file; not displayed.')


if __name__ == '__main__':
    main()
