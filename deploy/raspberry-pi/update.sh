#!/usr/bin/env bash
# Update the Pi's code from a git bundle copied over from the Mac (see README.md), then
# re-run setup, which restarts the service:
#   sudo /opt/insights/deploy/raspberry-pi/update.sh ~/insights.bundle
set -euo pipefail

[[ $EUID -eq 0 ]] || { echo "error: run with sudo" >&2; exit 2; }
BUNDLE=${1:?usage: update.sh <path to insights.bundle>}
git -C /opt/insights bundle verify "$BUNDLE" >/dev/null
git -C /opt/insights pull --ff-only "$BUNDLE" main
exec /opt/insights/deploy/raspberry-pi/setup.sh
