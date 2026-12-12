#!/usr/bin/env bash
# Set up (or update) the insights metrics API on a Raspberry Pi: 64-bit Raspberry Pi OS /
# Debian 13. Runs as root, so read it first. Safe to run again: update.sh runs it.
# It never touches whoop-pipeline's user, files or services.
#
#   sudo git clone ~/insights.bundle /opt/insights        (see README.md)
#   sudo /opt/insights/deploy/raspberry-pi/setup.sh [--tunnel-key <public key file>]
#
# What it creates (see README.md in this folder):
#   /opt/insights                      the code, owned by root
#   /var/lib/insights                  the catalogue (views only), owned by "insights", 0700
#   /var/lib/platform-export/<domain>  each domain's Parquet handoff folder: owned by the
#                                      domain's user, group platform-export, 2750
#   metrics-tunnel                     a login whose only key can forward to 127.0.0.1:8765
set -euo pipefail

APP=/opt/insights
ETC=/etc/insights
HERE="$APP/deploy/raspberry-pi"
SERVICE_USER=insights
SERVICE=insights-api
EXPORT_GROUP=platform-export
EXPORT_ROOT=/var/lib/platform-export
# <domain> <the domain's service user>: the users that write each export folder.
DOMAINS="amex amex radar radar"
TUNNEL_USER=metrics-tunnel
TUNNEL_HOME=/var/lib/metrics-tunnel
API_PORT=8765
UV_VERSION=0.13.5 # the version the project is developed with

say() { echo "   $*"; }
die() { echo "error: $*" >&2; exit 2; }

TUNNEL_KEY_FILE=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --tunnel-key) TUNNEL_KEY_FILE="${2:-}"; shift 2 ;;
    *) die "unknown option: $1" ;;
  esac
done

[[ $EUID -eq 0 ]] || die "run with sudo"
[[ $(uname -m) == aarch64 ]] || die "needs a 64-bit OS (aarch64)"
[[ -f $APP/pyproject.toml ]] || die "clone the repo to $APP first"

echo "== packages"
apt-get install -y --no-install-recommends git curl ca-certificates python3

echo "== uv $UV_VERSION"
if [[ $(uv --version 2>/dev/null | awk '{print $2}') != "$UV_VERSION" ]]; then
  curl -LsSf "https://astral.sh/uv/$UV_VERSION/install.sh" |
    env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
fi

echo "== groups and the service user: $SERVICE_USER (no login shell)"
getent group "$EXPORT_GROUP" >/dev/null || groupadd --system "$EXPORT_GROUP"
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --user-group --no-create-home \
    --home-dir /var/lib/insights --shell /usr/sbin/nologin "$SERVICE_USER"
fi
# The service gets platform-export through its unit (SupplementaryGroups), not here.
usermod --groups "" "$SERVICE_USER"

echo "== code: owned by root, read-only for the service (dbt's target folder excluded)"
find "$APP" -path "$APP/transform/target" -prune -o \
  -exec chown root:root {} + -exec chmod go-w {} +
(cd "$APP" && UV_PYTHON_DOWNLOADS=never uv sync --locked --no-dev)
install -d -o "$SERVICE_USER" -g "$SERVICE_USER" -m 0700 "$APP/transform/target"

echo "== export folders: written by each domain, read by the platform-export group"
install -d -o root -g root -m 0755 "$EXPORT_ROOT"
while read -r domain user; do
  [[ -n "$domain" ]] || continue
  if ! id -u "$user" >/dev/null 2>&1; then
    say "skipping $domain: its user $user doesn't exist yet"
    continue
  fi
  install -d -o "$user" -g "$EXPORT_GROUP" -m 2750 "$EXPORT_ROOT/$domain"
  say "export folder ready: $EXPORT_ROOT/$domain (owner $user)"
done <<< "$(tr ' ' '\n' <<< "$DOMAINS" | paste - -)"

echo "== settings"
install -d -o root -g root -m 0755 "$ETC"
install -o root -g root -m 0644 "$HERE/settings.env" "$ETC/settings.env"

echo "== tunnel login: $TUNNEL_USER (can only forward to 127.0.0.1:$API_PORT)"
if ! id -u "$TUNNEL_USER" >/dev/null 2>&1; then
  useradd --system --user-group --home-dir "$TUNNEL_HOME" --no-create-home \
    --shell /usr/sbin/nologin "$TUNNEL_USER"
fi
usermod --groups "" "$TUNNEL_USER"
# '*' = no password at all (as opposed to '!', a locked account, which some sshd setups
# refuse even for key logins).
usermod --password '*' "$TUNNEL_USER"
install -d -o root -g root -m 0755 "$TUNNEL_HOME"
install -d -o root -g "$TUNNEL_USER" -m 0750 "$TUNNEL_HOME/.ssh"
if [[ -n "$TUNNEL_KEY_FILE" ]]; then
  [[ -f "$TUNNEL_KEY_FILE" ]] || die "key file not found: $TUNNEL_KEY_FILE"
  [[ "$(grep -c . "$TUNNEL_KEY_FILE")" -eq 1 ]] || die "key file must hold exactly one key"
  read -r key_type key_body _ < "$TUNNEL_KEY_FILE"
  [[ "$key_type" == "ssh-ed25519" ]] || die "expected an ssh-ed25519 public key"
  [[ "$key_body" =~ ^[A-Za-z0-9+/]+=*$ ]] || die "that doesn't look like a public key"
  tmp="$(mktemp)"
  # restrict: no shell, PTY, agent or X11; port-forwarding back on, but permitopen allows
  # only the API. The forced command means a login without -N does nothing.
  printf 'restrict,port-forwarding,permitopen="127.0.0.1:%s",command="/bin/false" %s %s %s\n' \
    "$API_PORT" "$key_type" "$key_body" "metrics-tunnel" > "$tmp"
  install -o root -g "$TUNNEL_USER" -m 0640 "$tmp" "$TUNNEL_HOME/.ssh/authorized_keys"
  rm -f "$tmp"
  say "installed the tunnel key"
elif [[ ! -f "$TUNNEL_HOME/.ssh/authorized_keys" ]]; then
  say "no --tunnel-key given: the Mac can't reach the API until you rerun with --tunnel-key"
fi

echo "== service"
install -o root -g root -m 0644 "$HERE/$SERVICE.service" "/etc/systemd/system/$SERVICE.service"
systemctl daemon-reload
systemctl enable "$SERVICE.service"
systemctl restart "$SERVICE.service" || true  # waits (retrying) for missing exports

echo "== checks"
if sshd -T 2>/dev/null | grep -qiE '^(allowusers|allowgroups) '; then
  say "NOTE: sshd has AllowUsers/AllowGroups set. $TUNNEL_USER must be allowed there to"
  say "      connect; that's an SSH config change, so decide on it separately."
fi
if sshd -T 2>/dev/null | grep -qiE '^allowtcpforwarding (no|remote)$'; then
  say "NOTE: sshd has AllowTcpForwarding off, so the tunnel can't work; that's an SSH"
  say "      config change, so decide on it separately."
fi
systemctl --no-pager --lines=0 status "$SERVICE.service" || true
echo "== done"
