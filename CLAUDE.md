# CLAUDE.md

Guidance for Claude Code in this repository.

## Project

The consumer layer over the Pi's domain pipelines: semantic layer, read-only metrics API,
cross-domain models, local-LLM chatbot and published findings. Decisions:
`docs/adr/` (read the index first). Progress: `docs/plan.md`. Python with uv (`uv add`,
`uv run`; never `pip install`).

## Commands

- Tests: `uv run pytest` · lint: `uv run ruff check . && uv run ruff format --check .`
- Secrets scan before commit: `uv run pre-commit run --all-files`
- Dev data and semantic layer: `uv run insights synth && uv run insights build`, then
  `uv run insights query --metrics net_spend --group-by metric_time__month`
- Metrics API: `uv run insights serve` (127.0.0.1 or `--socket`, never another address).
  Contract: `docs/api-contract.md`; allowlist: `src/insights/api/catalog.py`. Errors name
  fields and codes, never values or SQL; never log request bodies or results.
- `insights.semantic` is the only module that imports dbt or MetricFlow (ADR 014). Build
  and query in separate processes; queries use the read-only `serve` target.

## Rules

- **Synthetic data only** in this repo, in tests and in development (ADR 007). Real data
  stays on the Pi; API responses on the Mac are held in memory only, never written,
  cached or logged.
- **Public output is relative only** (ADR 010): no units, baseline never published,
  weekly or coarser with spikes capped, at least 14 days delayed, small buckets dropped,
  owner-approved. Never commit data, only code and approved wording.
- The chatbot and the LLM never write SQL and never see rows or merchant text (ADR 009,
  013). Statistics are computed in code.
- Read domains only through their published contracts (Parquet exports, semantic
  models); never open another repo's database or touch its services (ADR 003, 006).
- Each step is one reviewed commit; stop for approval before committing.

## Security

- Raspberry Pi: follow `~/.claude/CLAUDE.md` and the `pi-security` skill. The user runs
  every command on the Pi; give exact commands and say which output is safe to paste.
- Never touch whoop-pipeline's files, user or services from this repo.
- No new ports; the API binds to 127.0.0.1 and is reached through the `metrics-tunnel`
  login, whose key can only forward to 127.0.0.1:8765 (ADR 015). Deploy guide:
  `deploy/raspberry-pi/README.md`. Run `tests/test_deploy.py` after changing deploy files.
- This repo is meant to be public: no user names, hostnames, IPs or emails in committed
  files (use `<user>@<pi>.local`), and no real merchant names.
