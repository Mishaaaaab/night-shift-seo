#!/usr/bin/env bash
# Connects the Google Sheet and the emails to the site on the server, checks the token and restarts the site. Run it on the server:
#
#   bash night-shift-seo/deploy/set-google.sh
#
# Both values are in the .env file on your own computer.
set -euo pipefail

APP=/opt/night-shift
SETTINGS=/etc/night-shift.env

while true; do
  read -rp "Web app address (starts with https://script.google.com): " URL
  URL=$(grep -oE -m1 'https://script\.google\.com/macros/s/[A-Za-z0-9_-]+/exec' <<<"$URL" | head -n 1 || true)
  if [ -z "$URL" ]; then echo "This is not the address of a web app. Try again."; continue; fi
  read -rsp "Token (paste it and press Enter, it stays hidden): " TOKEN; echo
  TOKEN=$(grep -oE -m1 '[0-9a-f-]{72}' <<<"$TOKEN" | head -n 1 || true)
  if [ -z "$TOKEN" ]; then echo "No token arrived. It has 72 characters. Try again."; continue; fi
  # The values go through standard input, so they never show up in the list of running programs.
  if printf '%s\n%s\n' "$URL" "$TOKEN" | "$APP/.venv/bin/python" -c '
import json, sys, urllib.request
url, token = sys.stdin.read().split()
request = urllib.request.Request(url, json.dumps({"token": token, "tasks": []}).encode(), {"Content-Type": "application/json"})
try:
    error = json.loads(urllib.request.urlopen(request, timeout=60).read()).get("error", "")
except (OSError, ValueError) as e:
    sys.exit(f"The web app does not answer: {e}")
if error == "Wrong token":
    sys.exit("Google does not accept this token.")
if "4 columns" in error:
    sys.exit("The script in the Google Sheet is old. Paste the new google/Code.gs and deploy a new version.")
'; then break; fi
  echo "Try again, or press Ctrl+C to stop."
done

sudo sed '/^GOOGLE_WEBHOOK_/d' "$SETTINGS" | cat - <(printf 'GOOGLE_WEBHOOK_URL="%s"\nGOOGLE_WEBHOOK_TOKEN="%s"\n' "$URL" "$TOKEN") \
  | sudo install -m 600 /dev/stdin "$SETTINGS.new"
sudo mv "$SETTINGS.new" "$SETTINGS"
sudo systemctl restart night-shift
for _ in $(seq 20); do
  if curl -fsS http://127.0.0.1:8700/health >/dev/null 2>&1; then echo "Done. The Google Sheet and the emails are connected."; exit 0; fi
  sleep 1
done
sudo journalctl -u night-shift -n 20 --no-pager; exit 1
