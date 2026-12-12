# Handoff to whoop-pipeline: join the data platform (plan step 10)

Written from an insights session on 2026-12-12; not yet acted on. Pick it up in a
**whoop-pipeline session**: whoop's files, user and services are only changed from there,
under its own `CLAUDE.md` and `docs/security.md` (synthetic data only, the user runs every
real-data and Pi command, leak and deploy tests before commit). Then come back here for
the insights half.

Read first: the ADR index (`docs/adr/README.md`), ADRs 001-003, 006-008, and the
`data-platform` skill's checklist. amex-pipeline is the reference domain (Dagster + dbt,
like whoop); radar-activity is the other one.

## Part A: in whoop-pipeline

### A1. A contract mart

Publish **`fct_cycles`** first: one row per WHOOP cycle, `cycle_date` (local wake-up
date) as the daily time dimension. It already joins the others by local date:
`spend_date` (amex) and `activity_date` (radar). `fct_sleeps` and `fct_workouts` can follow
later if a metric needs them; don't publish them speculatively (ADR 012).

In `transform/models/marts/_marts__models.yml` (ADR 002):

- `config: {contract: {enforced: true}}` with a `data_type` on every column.
- `meta: {grain: [cycle_start_at_utc], join_keys: {cycle_date: local date}}` (match
  amex's and radar's `meta` shape).
- `meta: {sensitivity: internal}` on every published column (ADR 008). Health values are
  sensitive but numeric: `internal` means served to the owner's own consumers only, and
  ADR 010 keeps actual values off the public site anyway. Anything free text or an
  identifier from WHOOP would be `restricted` and not exported. Decide with the user
  whether `skin_temp_c` and `blood_oxygen_pct` are worth publishing at all.
- Keep `is_in_progress`: the semantic layer will leave out the open cycle.

### A2. The Parquet export (ADR 003)

Copy amex's `src/amex_pipeline/orchestration/export.py`: a `platform_export` asset after
the dbt build, `exportable_columns` from the manifest (refuses an untagged column, drops
`restricted`), temp file, `fchmod 0640`, `fsync`, rename, into
`WHOOP_EXPORT_DIR=/var/lib/platform-export/whoop`. Written only when that variable is set,
metadata counts only, errors through `safe_errors`. Report it in the existing
pipeline-monitor status as a step.

### A3. Docs and tests

- `docs/relationships.md`: the mart, time semantics (a cycle runs wake to wake; a sleep
  crossing midnight belongs to the wake-up date), how it relates to `spend_date` and
  `activity_date`. Joins happen only in insights (ADR 006).
- `CLAUDE.md`: a short "Joining the platform" section like radar-activity's.
- Tests: the export on synthetic data (columns, mode 0640, no restricted column, atomic),
  plus a cross-check against `insights/contracts/whoop/fct_cycles.json` that skips when
  insights isn't checked out (see radar-activity's `tests/test_platform.py`).
- `tests/test_leaks.py` and `tests/test_deploy.py` still pass; gitleaks clean.

### A4. Deployment files

- Both `whoop-dagster-*.service`: `ReadWritePaths=-/var/lib/platform-export/whoop`.
  `systemd-analyze security` must not get worse.
- `settings.env`: `WHOOP_EXPORT_DIR`.
- Deploy README: the order in "Deploy order" below.

## Part B: back in insights

1. `contracts/whoop/fct_cycles.json` copied from the mart; a case in
   `tests/test_contract_sync.py`.
2. `src/insights/synthetic/whoop.py` matching the contract exactly, with a hook to plant
   effects (step 11 will look for sleep vs spending and room time); add it to
   `GENERATORS`.
3. Source, contract-enforced `stg_whoop__cycles`, and `transform/models/semantic/whoop.yml`.
   Likely metrics: average recovery, HRV, resting heart rate, day strain, hours asleep,
   sleep performance, cycles recorded. All but the count are ratios (`additive=False` in
   `catalog.py`). Exclude in-progress cycles. Dimensions: `is_weekend`.
4. `catalog.py`: metrics, a `whoop` entry in `is_weekend`'s semantic names, the export in
   `EXPORTS`. `deploy/raspberry-pi/setup.sh`: `DOMAINS` adds `whoop whoop`.
5. Tests: metrics equal direct SQL on synthetic data; API queries.

The dashboards and chat in pipeline-monitor pick up the new domain from the catalogue
without changes.

## Deploy order on the Pi (user runs every command)

1. insights `setup.sh` with `whoop whoop` in `DOMAINS`: creates
   `/var/lib/platform-export/whoop` (owner `whoop`, group `platform-export`).
2. whoop-pipeline update, then one run (scheduled or manual) so the export exists. Not
   near 09:00 America/New_York unless it's the scheduled run itself.
3. Only then the insights update: the API refuses to start until every export in
   `EXPORTS` exists (it retries every 5 minutes, which shows as restarts in
   pipeline-monitor).
