#!/usr/bin/env bash
set -Eeuo pipefail
exec 9>/run/lock/job-platform-certbot.lock
flock -n 9 || exit 0
exec certbot renew --quiet --deploy-hook 'nginx -t && systemctl reload nginx'
