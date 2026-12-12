# ADR 005: A read-only metrics API is the only way to read data

- **Status:** Accepted (2026-12-12)

## Context

Several readers are coming: the private dashboard, the chatbot, the findings export and
later notebooks. Without a shared entry point each would get its own SSH key, its own
query code and its own copy of what "spend" means, and the numbers would drift apart.

A serving layer ("metrics API", "headless BI") is one small program that every reader
asks. A request such as *metric `total_spend`, by `category`, monthly, last 90 days* is
checked against an allowlist, turned into SQL by the semantic layer, run on a read-only
connection, and answered in one fixed JSON shape.

## Decision

- A small Python HTTP service (FastAPI) on the Pi, bound to `127.0.0.1` only. The Mac
  reaches it through an SSH tunnel; no ports open on the Pi.
- Endpoints: list metrics and dimensions; query a metric by dimensions, grain, time range
  and allowlisted filters; health.
- Responses follow one versioned JSON contract, shaped like the existing pipeline-monitor
  summary series (`[time, key, value]`), so one chart renderer serves every reader.
- It opens DuckDB or Parquet **read-only**, caps rows and runtime, and never returns raw
  SQL or database errors.
- It runs as its own system user with the standard systemd sandbox and reports to
  pipeline-monitor.

## Alternatives

- **Forced-command SSH tools:** they work, but every reader reimplements the client and
  it isn't a standard interface.
- **GraphQL:** more machinery than needed.
- **Direct database access:** no single place to enforce access rules.

## Consequences

One door to secure, log and test. The transport can change (tunnel today, an
authenticated endpoint if this is ever hosted) without changing callers.
pipeline-monitor's `summary.json` becomes a cached extract and can retire once the
dashboard reads the API.
