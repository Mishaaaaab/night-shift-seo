#!/usr/bin/env bash
# Replaces the Claude API key on the server, checks it with Anthropic (free) and restarts the site. Run it on the server:
#
#   bash night-shift-seo/deploy/set-key.sh
set -euo pipefail

APP=/opt/night-shift
SETTINGS=/etc/night-shift.env

while true; do
  read -rsp "New Claude API key (paste it ONCE and press Enter, it stays hidden): " KEY; echo
  KEY=$(grep -oE -m1 'sk-ant-[A-Za-z0-9_-]{20,}' <<<"$KEY" | head -n 1 || true)
  if [ -z "$KEY" ]; then echo "No key arrived. It starts with sk-ant-. Try again."; continue; fi
  if [ "$(grep -o 'sk-ant-' <<<"$KEY" | wc -l)" -gt 1 ]; then echo "The key was pasted more than once. Try again."; continue; fi
  echo "Key received, ${#KEY} characters. Checking it..."
  # The key goes through standard input, so it never shows up in the list of running programs.
  if "$APP/.venv/bin/python" -c '
import os, sys
os.environ["ANTHROPIC_API_KEY"] = sys.stdin.read().strip()
import anthropic
try:
    anthropic.Anthropic(timeout=30).models.list(limit=1)
except anthropic.APIStatusError as e:
    sys.exit(f"Anthropic does not accept it: {e.status_code} {e.message}")
' <<<"$KEY"; then break; fi
  echo "Try again, or press Ctrl+C to stop."
done

sudo sed '/^ANTHROPIC_API_KEY=/d' "$SETTINGS" | cat - <(printf 'ANTHROPIC_API_KEY="%s"\n' "$KEY") | sudo install -m 600 /dev/stdin "$SETTINGS.new"
sudo mv "$SETTINGS.new" "$SETTINGS"
sudo systemctl restart night-shift
for _ in $(seq 20); do
  if curl -fsS http://127.0.0.1:8700/health >/dev/null 2>&1; then echo "Done. The key works and the site is running."; exit 0; fi
  sleep 1
done
sudo journalctl -u night-shift -n 20 --no-pager; exit 1
