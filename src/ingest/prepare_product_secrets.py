"""Create only the missing private proxy token, without printing credentials."""
import os
from pathlib import Path
import secrets


def main():
    folder = Path(__file__).resolve().parents[2] / '.secrets'
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / 'proxy.env'
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print('Proxy credential already exists; preserved.')
        return
    with os.fdopen(fd, 'w') as stream:
        stream.write('TINIX_PROXY_TOKEN=' + secrets.token_urlsafe(48) + '\n')
    print('Private proxy credential created.')


if __name__ == '__main__':
    main()
