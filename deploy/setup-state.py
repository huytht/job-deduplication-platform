"""Initialize private local configuration and render Nginx for the VPS."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil

def nginx(domain, token, tls=False):
    challenge = "location ^~ /.well-known/acme-challenge/ { root /var/www/job-platform-acme; }"
    proxy = """
    location / {
        proxy_pass http://127.0.0.1:8088;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Tinix-Proxy TOKEN;
        proxy_read_timeout 180s;
    }
"""
    common = """server_tokens off;
    client_max_body_size 2m;
    add_header X-Content-Type-Options nosniff always;
    add_header Referrer-Policy same-origin always;
"""
    plain = f"server {{ listen 80; listen [::]:80; server_name {domain}; {common} {challenge}\n"
    if not tls:
        return plain + proxy.replace("TOKEN", token) + "}\n"
    return (plain + "location / { return 301 https://$host$request_uri; } }\n"
            + f"server {{ listen 443 ssl; listen [::]:443 ssl; server_name {domain}; {common}\n"
            + f"ssl_certificate /etc/letsencrypt/live/{domain}/fullchain.pem;\n"
            + f"ssl_certificate_key /etc/letsencrypt/live/{domain}/privkey.pem;\n"
            + "ssl_protocols TLSv1.2 TLSv1.3;\n" + proxy.replace("TOKEN", token) + "}\n")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("domain")
    parser.add_argument("--nginx", action="store_true")
    parser.add_argument("--nginx-tls", action="store_true")
    args = parser.parse_args()
    state = Path("deploy/state")
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    config = state/"config.json"
    if config.exists():
        c = json.loads(config.read_text())
        if c["domain"] != args.domain:
            raise SystemExit("Existing deployment uses another domain.")
    else:
        c = dict(domain=args.domain, root_password=secrets.token_hex(32),
                 web_password=secrets.token_hex(32), proxy_token=secrets.token_hex(32))
        config.write_text(json.dumps(c))
        config.chmod(0o600)
    if args.nginx or args.nginx_tls:
        Path("/var/www/job-platform-acme").mkdir(parents=True,exist_ok=True)
        site = Path("/etc/nginx/sites-available/job-platform")
        if site.exists():
            shutil.copy2(site, state/"nginx.previous")
        site.write_text(nginx(args.domain,c["proxy_token"],args.nginx_tls))
        site.chmod(0o600)
        link = Path("/etc/nginx/sites-enabled/job-platform")
        if not link.exists():
            link.symlink_to(site)
        return
    for name, content in [
        ("mongo.env", "MONGO_INITDB_ROOT_USERNAME=platform_root\nMONGO_INITDB_ROOT_PASSWORD="+c["root_password"]+"\n"),
        ("web.env", "MONGO_URI=mongodb://tinix_web:"+c["web_password"]+"@mongo:27017/tinix?authSource=admin\nTINIX_PROXY_TOKEN="+c["proxy_token"]+"\n")
    ]:
        path=state/name
        path.write_text(content)
        path.chmod(0o600)
    # Import serving files only once. Re-runs preserve publications and current indexes.
    if not (state/"outputs").exists():
        shutil.copytree(args.bundle/"outputs",state/"outputs")

if __name__ == "__main__":
    main()
