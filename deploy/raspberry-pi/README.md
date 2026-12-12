# Running the metrics API on a Raspberry Pi

The Pi already runs the domain pipelines. This adds the platform's read-only metrics API
(insights ADR 005, 015): it reads the domains' Parquet exports and answers metric
queries on `127.0.0.1:8765`. The Mac reaches it through an SSH tunnel with a key that
can do nothing else. It opens no ports, adds no firewall rules, and never touches
whoop-pipeline's user, files or services.

## How it is set up

| What | Where | Who can read it |
|---|---|---|
| Code | `/opt/insights` (a clone of a git bundle) | everyone; only root can change it |
| Catalogue: views over the Parquet, no data copy | `/var/lib/insights/insights.duckdb` | `insights` only (0700) |
| dbt artifacts (no data) | `/opt/insights/transform/target` | `insights` only (0700) |
| Domain exports | `/var/lib/platform-export/<domain>/*.parquet` | the domain's user and the `platform-export` group (0640, folder 2750) |
| Settings (no secrets) | `/etc/insights/settings.env` | everyone |
| Status for pipeline-monitor: hourly self-check | `/var/lib/pipeline-status/insights/status.json` | `insights` and the `pipeline-status` group |
| Tunnel key | `/var/lib/metrics-tunnel/.ssh/authorized_keys` | root and `metrics-tunnel` |

- **`insights`**: a system user with no password and no login shell. Only its service gets
  the `platform-export` group, so nothing else reads the exports through it.
- **`insights-api`**: starts at boot. Before serving, it rebuilds the catalogue in a
  separate process; it waits (retrying every 5 minutes) until the domains' first exports
  exist. Sandboxed, loopback-only networking, 600 MB memory cap, lower CPU priority.
- **`metrics-tunnel`**: a login with no password and no shell. Its only key is limited to
  forwarding `127.0.0.1:8765`; it can't run commands, open a shell or reach anything else.

## Deploy order

1. The domain (for example amex-pipeline) is updated to a version that exports Parquet.
2. pipeline-monitor lists `insights` in `/etc/pipeline-monitor/pipelines.toml` and its
   `setup.sh` has created `/var/lib/pipeline-status/insights`.
3. This `setup.sh` creates the export folders, so the domain's next run can write them.
4. The domain runs once (its daily schedule, or a manual run); then the API starts by
   itself within 5 minutes.

## First install

On the Mac:
```sh
ssh-keygen -t ed25519 -N "" -C metrics-tunnel -f ~/.ssh/metrics_tunnel_ed25519
git -C ~/projects/insights bundle create /tmp/insights.bundle HEAD main
scp /tmp/insights.bundle ~/.ssh/metrics_tunnel_ed25519.pub <user>@<pi>.local:
rm /tmp/insights.bundle
```
The key has no passphrase because the Mac app uses it unattended; it can only forward to
the API.

On the Pi:
```sh
sudo git clone ~/insights.bundle /opt/insights
less /opt/insights/deploy/raspberry-pi/setup.sh          # read it first
sudo /opt/insights/deploy/raspberry-pi/setup.sh --tunnel-key ~/metrics_tunnel_ed25519.pub
rm ~/insights.bundle ~/metrics_tunnel_ed25519.pub
```
*Safe to paste:* all of `setup.sh`'s output.

## Update

```sh
git -C ~/projects/insights bundle create /tmp/insights.bundle HEAD main   # Mac
scp /tmp/insights.bundle <user>@<pi>.local: && rm /tmp/insights.bundle    # Mac
sudo /opt/insights/deploy/raspberry-pi/update.sh ~/insights.bundle && rm ~/insights.bundle   # Pi
```

## Checks (Pi, safe to paste)

```sh
systemctl is-active insights-api && systemctl show -p NRestarts --value insights-api
sudo systemd-analyze verify /etc/systemd/system/insights-api.service
systemd-analyze security insights-api --no-pager | tail -1
curl -s 127.0.0.1:8765/v1/health
sudo ls -ld /var/lib/platform-export/* /var/lib/pipeline-status/insights
sudo -u monitor pipelines
sudo ufw status
```

## From the Mac

```sh
ssh -N -L 8765:127.0.0.1:8765 -i ~/.ssh/metrics_tunnel_ed25519 metrics-tunnel@<pi>.local
curl -s 127.0.0.1:8765/v1/health       # in another terminal; safe to paste
curl -s 127.0.0.1:8765/v1/metrics      # the catalogue: names only, safe to paste
```
`/v1/query` answers hold real totals: they're for the dashboard and chatbot, which keep
them in memory only. Don't paste or save them.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `activating (auto-restart)`, journal says `waiting for exports` | the domain hasn't exported yet: wait for its next run |
| `status=31/SYS` | a system call outside `@system-service`: report the unit's journal line names only |
| tunnel says `administratively prohibited` | the forward isn't to `127.0.0.1:8765`, or sshd has `AllowTcpForwarding` off |
