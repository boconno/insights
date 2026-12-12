# Handoff from tv-watch-log (2026-12-12)

Written from a tv-watch-log session; not yet acted on. Pick it up in an insights session
(plan step "TV watch log", tv-watch-log's build step 9).

## 1. Export folder for the new domain

tv-watch-log is deployed on the Pi (user `tvwatch`). Its daily job writes
`fct_watch_sessions.parquet` (internal columns only) to `/var/lib/platform-export/tv`,
but only once that folder exists. Add `tv tvwatch` to the domain list in this repo's
`deploy/raspberry-pi/setup.sh` and re-run it on the Pi.

## 2. Contract, synthetic data, semantic model, metrics

Everything is specified in tv-watch-log's `docs/design.md` (sections 2 and 2b) and the
mart's YAML (`transform/models/marts/_marts__models.yml`):

- Contract mart `fct_watch_sessions`, grain `session_id` (restricted, not exported);
  time dimension `viewing_date` (TV day ending 04:00 local).
- Metrics: `watch_minutes`, `music_minutes`, `watch_sessions`, `avg_session_minutes`,
  `late_watch_minutes`, `last_watch_end`, `titled_share`. Dimensions: `viewing_date`,
  `source`, `is_weekend`, `daypart`, `start_hour_local`. Join to the time spine so days
  without TV are 0 (except `last_watch_end`, null).
- Joins documented in tv-watch-log's `docs/relationships.md` (WHOOP sleep the same TV
  day, HRV the next day).
- Synthetic data: tv-watch-log's `tv synth` shows the shapes; this repo's generator must
  match the contract exactly.

## 3. Seen on the Pi, not investigated

`sudo -u monitor pipelines` at 17:22 ET on 2026-12-12 showed `insights` as
`fail · auto-restart · daemon activating · no status file yet`: the metrics API service
appears to be restarting in a loop. Check with `systemctl status insights-api --no-pager
--lines=0` and `systemctl show -p NRestarts,Result --value insights-api` (safe to paste;
not the journal).
