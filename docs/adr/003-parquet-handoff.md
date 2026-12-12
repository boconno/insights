# ADR 003: Publish contract marts as Parquet too

- **Status:** Accepted (2026-12-12)

## Context

The consumer project and any future engine need to read domain marts without opening
another domain's live database file, which might be mid-write.

## Decision

After each successful run, each domain writes its contract marts to Parquet in a shared
read-only folder: write to a temporary name, `fsync`, then rename, the same rules as the
pipeline-monitor status files. Consumers read the Parquet, never a domain's DuckDB.

## Alternatives

- **DuckDB `ATTACH … (READ_ONLY)`:** simpler, but ties consumers to DuckDB and to the
  domain's write timing.
- **Iceberg tables:** catalog overhead with no benefit at this size.

## Consequences

An open, engine-neutral handoff between domains. Moving to Postgres, MotherDuck or
BigQuery later means loading Parquet, not rewriting pipelines.
