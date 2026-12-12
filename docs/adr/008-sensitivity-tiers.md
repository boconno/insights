# ADR 008: Every column has a sensitivity tier; the public tier is relative values only

- **Status:** Accepted (2026-12-12)

## Context

Merchant names are personal and a prompt-injection risk. Health data is sensitive. Some
results will be published in relative form ([ADR 010](010-public-data-policy.md)).

## Decision

Tag every mart column in dbt `meta.sensitivity`:

| Tier | Meaning | Served to |
|---|---|---|
| `internal` | Real values allowed | Private dashboard, chatbot (memory only) |
| `restricted` | Never served: merchant text, descriptions, IDs, accounts | Nobody |

A dbt test fails any untagged column. The metrics API exposes only metrics and dimensions
built from `internal` columns.

**Public** isn't a column tag. It's a transform the API applies on the way out: an
internal metric becomes public only as an index, percent change, z-score, rank or effect
size, never in its own units, under the rules in ADR 010.

## Alternatives

- **Rules kept only in API code:** they drift from the models.
- **Database roles:** DuckDB has none.

## Consequences

Governance lives next to the data definition and is checked in CI.
