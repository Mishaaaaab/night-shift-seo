#!/usr/bin/env bash
# Puts the agency on a free Oracle Cloud server with Ubuntu 24.04. Run it on the server, as the user "ubuntu":
#
#   git clone https://github.com/Mishaaaaab/night-shift-seo.git
#   bash night-shift-seo/deploy/oracle.sh
#
# It asks for the Claude API key and a demo password and stores them in /etc/night-shift.env, readable by root only.
# Run it again to update the site after new code was pushed. Add your own domain as the first argument if you have one.
set -euo pipefail

REPO=https://github.com/Mishaaaaab/night-shift-seo.git
APP=/opt/night-shift
SETTINGS=/etc/night-shift.env

sudo apt-get update -q
sudo DEBIAN_FRONTEND=noninteractive apt-get install -yq git python3-venv caddy curl

HOST=${1:-}
if [ -z "$HOST" ] && sudo test -f "$SETTINGS"; then HOST=$(sudo sed -n 's/^AGENCY_HOST=//p' "$SETTINGS"); fi
if [ -z "$HOST" ]; then
  IP=$(curl -fsS4 https://checkip.amazonaws.com | tr -d '[:space:]')
  HOST="${IP//./-}.sslip.io"  # a free name that always points to this address
fi

if ! sudo test -f "$SETTINGS"; then
  # The input stays hidden, so say what arrived. Only the key itself is kept if the paste brought anything else along.
  while read -rsp "Claude API key (paste it and press Enter, it stays hidden): " KEY; echo
    KEY=$(grep -oE -m1 'sk-ant-[A-Za-z0-9_-]{20,}' <<<"$KEY" | head -n 1 || true)
    [ "$(grep -o 'sk-ant-' <<<"$KEY" | wc -l)" -ne 1 ]
  do echo "One key is needed, it starts with sk-ant-. Nothing arrived, or it was pasted more than once. Try again."; done
  echo "Key received, ${#KEY} characters."
  while read -rsp "Demo password, at least 10 characters (hidden too): " PASSWORD; echo; [ "${#PASSWORD}" -lt 10 ]; do
    echo "Only ${#PASSWORD} characters arrived. Try again."
  done
  echo "Password received, ${#PASSWORD} characters."
  # Quotes would end the value early, so they are not allowed in it.
  case "$KEY$PASSWORD" in *[\"\'\\]*) echo "Please use a password without quotes and backslashes."; exit 1;; esac
  printf 'AGENCY_HOST=%s\nAGENCY_PORT=8700\nAGENCY_MAX_AI_CALLS=60\nANTHROPIC_API_KEY="%s"\nAGENCY_DEMO_PASSWORD="%s"\n' \
    "$HOST" "$KEY" "$PASSWORD" | sudo install -m 600 /dev/stdin "$SETTINGS"
else
  sudo sed -i "s|^AGENCY_HOST=.*|AGENCY_HOST=$HOST|" "$SETTINGS"
fi

# The key for the encrypted data is made once and never shown. Without it the database and the backups cannot be read.
if ! sudo grep -q '^AGENCY_DATA_KEY=' "$SETTINGS"; then
  printf 'AGENCY_DATA_KEY="%s"\n' "$(openssl rand -base64 32)" | sudo tee -a "$SETTINGS" >/dev/null
fi

id night-shift >/dev/null 2>&1 || sudo useradd --system --home "$APP" --shell /usr/sbin/nologin night-shift
if [ -d "$APP/.git" ]; then sudo git -C "$APP" pull --ff-only; else sudo git clone --depth 1 "$REPO" "$APP"; fi
sudo python3 -m venv "$APP/.venv"
sudo "$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"
sudo install -d -o night-shift -g night-shift -m 700 "$APP/agency/data"

sudo tee /etc/systemd/system/night-shift.service >/dev/null <<UNIT
[Unit]
Description=Night Shift SEO agency
After=network-online.target
Wants=network-online.target

[Service]
User=night-shift
WorkingDirectory=$APP
EnvironmentFile=$SETTINGS
Environment=PYTHONDONTWRITEBYTECODE=1
Environment=TZ=Europe/Riga
ExecStart=$APP/.venv/bin/python agency/server.py
Restart=always
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
CapabilityBoundingSet=
UMask=0077
ReadWritePaths=$APP/agency/data

[Install]
WantedBy=multi-user.target
UNIT

# Caddy receives visitors, gets the https certificate by itself and passes requests on.
printf '%s {\n\tencode gzip\n\treverse_proxy 127.0.0.1:8700\n}\n' "$HOST" | sudo tee /etc/caddy/Caddyfile >/dev/null

# Oracle's Ubuntu image blocks everything except SSH in its own firewall.
for PORT in 80 443; do
  sudo iptables -C INPUT -p tcp --dport $PORT -j ACCEPT 2>/dev/null || sudo iptables -I INPUT -p tcp --dport $PORT -j ACCEPT
done
if command -v netfilter-persistent >/dev/null; then sudo netfilter-persistent save; fi

sudo systemctl daemon-reload
sudo systemctl enable -q night-shift caddy
sudo systemctl restart night-shift caddy
sleep 3
curl -fsS http://127.0.0.1:8700/health >/dev/null || { sudo journalctl -u night-shift -n 20 --no-pager; exit 1; }
echo "The agency is running. Open https://$HOST"
echo "If it does not open, allow ports 80 and 443 in Oracle: Networking > your network > Security Lists > Ingress rules."
