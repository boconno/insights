# ADR 001: One DuckDB per domain; the Pi is the system of record

- **Status:** Accepted (2026-12-12; describes what was already in place)

## Context

Each source (WHOOP, Amex via Plaid, radar) has its own repo, service user, secrets and
schedule on a Raspberry Pi. Volume is small: thousands of rows a year per domain.

## Decision

Keep one DuckDB file per domain, written only by that domain's pipeline. Production data
lives only on the Pi (see [ADR 010](010-public-data-policy.md) for the one exception).

## Alternatives

- **One shared database:** couples the domains and mixes their secrets and failure modes.
- **Postgres:** a server to run and patch, for no gain at this volume.

## Consequences

Strong isolation between domains. Any query across domains has to go through a separate
consumer project ([ADR 006](006-consumer-project.md)).
