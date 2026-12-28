#!/usr/bin/env bash
# Ubuntu/Debian VPS with systemd. Run from a clone with an exported serving bundle.
set -Eeuo pipefail
umask 077
cd "$(dirname "$(readlink -f "$0")")/.."
if [[ ${1:-} == --help ]]; then
  echo 'sudo bash deploy/run-all.sh DOMAIN EMAIL /absolute/path/serving-bundle'
  exit 0
fi
[[ $EUID == 0 && $# == 3 ]] || { echo 'Use sudo bash deploy/run-all.sh DOMAIN EMAIL BUNDLE' >&2; exit 2; }
domain=$1 email=$2 bundle=$(readlink -f "$3")
[[ $domain =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ && $domain == *.* && $domain != *..* && ${#domain} -le 253 ]] || exit 2
[[ $email =~ ^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$ ]] || exit 2
[[ -d /run/systemd/system ]] || { echo 'Requires systemd on Debian/Ubuntu.' >&2; exit 1; }
[[ -f $bundle/EXPORT_COMPLETE && -f $bundle/mongo.archive.gz && -d $bundle/outputs ]] || { echo 'Missing serving bundle. Run export-serving.py on source host first.' >&2; exit 1; }
# No secrets in argv, Git, or logs.
mkdir -p deploy/state
chmod 700 deploy/state
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y nginx certbot python3 ca-certificates curl util-linux
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  . /etc/os-release
  [[ $ID == ubuntu || $ID == debian ]] || { echo 'Supported OS: Ubuntu or Debian.' >&2; exit 1; }
  install -d -m 755 /etc/apt/keyrings
  curl -fsSL "https://download.docker.com/linux/$ID/gpg" -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/$ID ${UBUNTU_CODENAME:-$VERSION_CODENAME} stable" > /etc/apt/sources.list.d/job-platform-docker.list
  apt-get update
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
systemctl enable --now docker nginx
python3 deploy/verify-bundle.py "$bundle"
python3 deploy/setup-state.py "$bundle" "$domain"
compose=(docker compose -f deploy/compose.yml)
"${compose[@]}" config -q
"${compose[@]}" up -d mongo redis
ready=0
for attempt in {1..60}; do
  if "${compose[@]}" exec -T mongo mongosh --quiet --eval 'quit(db.getSiblingDB("admin").auth(process.env.MONGO_INITDB_ROOT_USERNAME,process.env.MONGO_INITDB_ROOT_PASSWORD)?0:1)' >/dev/null 2>&1; then ready=1; break; fi
  sleep 2
done
[[ $ready == 1 ]] || { echo 'MongoDB did not become ready.' >&2; exit 1; }
# A completed import is never repeated automatically.
if [[ ! -f deploy/state/import.complete ]]; then
  mongo_id=$("${compose[@]}" ps -q mongo)
  docker cp "$bundle/mongo.archive.gz" "$mongo_id:/tmp/seed.gz"
  python3 deploy/mongo-task.py restore
  touch deploy/state/import.complete
fi
python3 deploy/mongo-task.py roles
"${compose[@]}" up -d --build web
ready=0
for attempt in {1..90}; do
  if curl --fail --silent http://127.0.0.1:8088/ >/dev/null; then ready=1; break; fi
  sleep 2
done
[[ $ready == 1 ]] || { echo 'Web failed to start. Inspect docker compose -f deploy/compose.yml logs web.' >&2; exit 1; }
"${compose[@]}" run --rm --no-deps -v "$PWD/deploy/state:/run/tinix-secrets" web python -m src.ingest.bootstrap_product_users
if [[ -f /etc/letsencrypt/live/$domain/fullchain.pem ]]; then
  python3 deploy/setup-state.py "$bundle" "$domain" --nginx-tls
else
  python3 deploy/setup-state.py "$bundle" "$domain" --nginx
fi
nginx -t
systemctl reload nginx
certbot certonly --webroot -w /var/www/job-platform-acme --non-interactive --agree-tos --email "$email" --cert-name "$domain" -d "$domain" --keep-until-expiring
python3 deploy/setup-state.py "$bundle" "$domain" --nginx-tls
nginx -t
systemctl reload nginx
install -m 750 deploy/renew-certificates.sh /usr/local/sbin/job-platform-renew
install -m 644 deploy/job-platform-renew.service /etc/systemd/system/
install -m 644 deploy/job-platform-renew.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now job-platform-renew.timer
curl --fail --silent "https://$domain/" >/dev/null
echo "Ready: https://$domain/"
echo 'Initial UI credentials (root-only): deploy/state/ui_accounts.json'
echo 'Renewal verification: sudo certbot renew --dry-run'
