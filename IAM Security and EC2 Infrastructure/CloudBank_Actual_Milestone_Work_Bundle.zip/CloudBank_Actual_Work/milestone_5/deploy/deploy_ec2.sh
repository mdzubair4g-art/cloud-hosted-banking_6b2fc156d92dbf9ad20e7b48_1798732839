#!/usr/bin/env bash
# Deploy a supplied CloudBank source ZIP on the Milestone 4 Amazon Linux EC2 host.
# The environment file is provisioned separately and is never overwritten here.
set -Eeuo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run with sudo: sudo $0 /path/to/cloudbank-release.zip" >&2
  exit 2
fi
ARCHIVE="${1:-}"
if [[ -z "$ARCHIVE" || ! -f "$ARCHIVE" ]]; then
  echo "Usage: sudo $0 /path/to/cloudbank-release.zip" >&2
  exit 2
fi
ENV_FILE="/etc/cloudbank/cloudbank.env"
if [[ ! -s "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE. Create it securely with SECRET_KEY, AWS_REGION, SNS_TOPIC_ARN and required table names first." >&2
  exit 3
fi

command -v dnf >/dev/null || { echo "This script targets Amazon Linux 2023." >&2; exit 4; }
dnf install -y python3 python3-pip nginx unzip
getent group cloudbank >/dev/null || groupadd --system cloudbank
id cloudbank >/dev/null 2>&1 || useradd --system --gid cloudbank --home-dir /opt/cloudbank --shell /sbin/nologin cloudbank
install -d -o cloudbank -g cloudbank -m 0750 /opt/cloudbank/releases /var/lib/cloudbank /var/log/cloudbank
install -d -o root -g cloudbank -m 0750 /etc/cloudbank
chown root:cloudbank "$ENV_FILE"
chmod 0640 "$ENV_FILE"

RELEASE_ID="$(date -u +%Y%m%dT%H%M%SZ)"
RELEASE_DIR="/opt/cloudbank/releases/$RELEASE_ID"
install -d -o cloudbank -g cloudbank -m 0750 "$RELEASE_DIR"
unzip -q "$ARCHIVE" -d "$RELEASE_DIR"
if [[ ! -f "$RELEASE_DIR/app.py" || ! -f "$RELEASE_DIR/requirements.txt" ]]; then
  echo "The ZIP must contain app.py and requirements.txt at its root." >&2
  exit 5
fi
chown -R cloudbank:cloudbank "$RELEASE_DIR"

python3 -m venv /opt/cloudbank/venv
/opt/cloudbank/venv/bin/python -m pip install --upgrade pip
/opt/cloudbank/venv/bin/pip install -r "$RELEASE_DIR/requirements.txt"
ln -sfn "$RELEASE_DIR" /opt/cloudbank/current
install -o root -g root -m 0644 "$(dirname "$0")/cloudbank.service" /etc/systemd/system/cloudbank.service
install -o root -g root -m 0644 "$(dirname "$0")/nginx-cloudbank.conf" /etc/nginx/conf.d/cloudbank.conf
# Remove the default welcome page config to avoid competing server blocks.
rm -f /etc/nginx/conf.d/default.conf
nginx -t
systemctl daemon-reload
systemctl enable --now cloudbank
systemctl enable --now nginx
systemctl restart cloudbank nginx

for attempt in $(seq 1 20); do
  if curl -fsS http://127.0.0.1/health >/dev/null; then
    echo "CloudBank deployment healthy at http://127.0.0.1/health"
    exit 0
  fi
  sleep 3
done
systemctl --no-pager --full status cloudbank || true
journalctl -u cloudbank -n 80 --no-pager || true
echo "CloudBank did not become healthy. Inspect the logs above before retrying." >&2
exit 10
