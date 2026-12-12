# ADR 014: Semantic models live in this repo, over the Parquet exports

- **Status:** Accepted (2026-12-12). Supersedes the "where" part of
  [ADR 004](004-semantic-layer.md); its choice of MetricFlow stands.

## Context

ADR 004 chose MetricFlow and asked for a spike first. The spike ran dbt-core 1.12.7,
dbt-duckdb 1.11.1 and dbt-metricflow 0.16.0 (metricflow 0.214) on a year of synthetic
amex data.

| Check | Result |
|---|---|
| Compiles and runs against DuckDB | Yes: `mf validate-configs` clean, queries run |
| Totals match direct SQL | Yes, to the cent (now a test) |
| Memory, in-process engine | About 180 MB peak on the Mac (arm64); confirm on the Pi in step 6 |
| Speed | About 0.9 s to load, about 10 ms per query after that |
| Read-only queries | Not by default: dbt-duckdb opens its main database read-write and ignores `read_only` there |
| Telemetry | MetricFlow's goes to the local Python log only; dbt's is switched off in `dbt_project.yml` |

Two findings change the design:

1. **One manifest.** MetricFlow answers from a single dbt project's manifest. With
   dbt-core (no dbt Cloud Mesh), semantic models defined in amex-pipeline can't be
   queried from here without pulling the whole amex project in as a package.
2. **Read-only needs an attachment.** dbt-duckdb honours `read_only` only for attached
   databases.

## Decision

- Semantic models and metrics for every domain live in this repo's dbt project
  (`transform/models/semantic/`), over thin staging views of the domains' Parquet exports.
  Each staging view has an enforced contract mirroring `contracts/<domain>/`, so a
  domain change fails here first.
- Domains keep owning their marts, contracts, documentation and sensitivity tags
  (ADR 002, 008). This repo owns the meaning of metrics across them.
- The DuckDB file here holds only views over the Parquet, so it holds no copy of the data.
- Queries use the profile's `serve` target: an in-memory database with the built catalogue
  attached `READ_ONLY`. Builds and queries run in separate processes, because dbt-duckdb
  keeps one database environment per process. Tests check both.
- `insights.semantic` is the only module that touches dbt and MetricFlow, so swapping the
  semantic layer later (for example to Boring Semantic Layer) changes one file.

## Alternatives

- **Domain repos as dbt packages:** keeps definitions next to the marts, but drags each
  domain's models and sources into this build.
- **dbt Cloud Mesh:** solves cross-project refs, but needs a hosted service.

## Consequences

One place to review every metric definition, and one manifest for the API. A domain
contract change means updating `contracts/`, the staging view and possibly a metric, in
one commit here. Plan step 3 runs entirely in this repo; amex-pipeline's step 4 adds only
sensitivity tags and the Parquet export (its model contracts already exist).
