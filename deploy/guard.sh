#!/usr/bin/env bash
# Backups and emergency sign-in on the server:
#
#   bash night-shift-seo/deploy/guard.sh list                 shows the encrypted copies
#   bash night-shift-seo/deploy/guard.sh backup               makes a copy now
#   bash night-shift-seo/deploy/guard.sh restore NAME         puts a copy back, the present state is saved first
#   bash night-shift-seo/deploy/guard.sh mfa-off EMAIL        for an owner who lost the phone and the recovery codes
set -euo pipefail

APP=/opt/night-shift
[ "${1:-}" = restore ] && { sudo systemctl stop night-shift; trap 'sudo systemctl start night-shift' EXIT; }
sudo systemd-run --quiet --pipe --wait --collect -p User=night-shift -p WorkingDirectory="$APP" -p EnvironmentFile=/etc/night-shift.env \
  -p Environment=TZ=Europe/Riga -p Environment=PYTHONDONTWRITEBYTECODE=1 "$APP/.venv/bin/python" agency/guard.py "$@"
