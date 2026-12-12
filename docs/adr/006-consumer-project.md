# ADR 006: Cross-domain models live in a separate consumer project

- **Status:** Accepted (2026-12-12)

## Context

An earlier decision (2026-11-22): domain repos document how the sources relate, but never
join each other. The correlation work still needs joins somewhere.

## Decision

This repo (`insights`) holds a dbt project that reads the domains' Parquet exports,
models the day-grain joins, and defines cross-domain metrics. Joins are same-day or
next-day only: Amex transactions arrive through Plaid with midnight placeholder times, so
time of day isn't available. The repo also holds the metrics API, the chatbot, the
synthetic data generator and the findings.

## Alternatives

- **Joins inside a domain repo:** breaks domain ownership.
- **dbt Mesh cross-project refs:** full support needs dbt Cloud.

## Consequences

Domain repos stay self-contained. This repo depends only on published contracts, so a
domain can change its internals freely.
