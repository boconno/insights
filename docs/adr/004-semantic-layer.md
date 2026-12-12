# ADR 004: Semantic layer: metrics defined once in dbt (MetricFlow)

- **Status:** Accepted (2026-12-12). Where semantic models live: superseded by
  [ADR 014](014-semantic-layer-spike.md), after the spike.

## Context

The same numbers must match in the private dashboard, the chatbot and the public
findings. Today amex-pipeline's summary writer computes its own totals in Python, so a
second consumer would mean a second copy of the logic.

## Decision

Define semantic models, dimensions and metrics in YAML in the repo that owns the mart
(for example `total_spend` by `category` and `metric_time`). Cross-domain metrics live in
this repo. The metrics API ([ADR 005](005-metrics-api.md)) compiles every request
through MetricFlow.

Before building on it, a short spike on synthetic amex data confirms that MetricFlow
compiles and runs queries against DuckDB, and measures its memory use on a 4 GB Pi.

## Alternatives

- **Cube:** strong, but adds a Node service and a second modelling language.
- **A home-made YAML-to-SQL layer:** fine for a few metrics, less recognisable.
- **Boring Semantic Layer (Ibis-based):** light and Python-native; the fallback if the
  spike fails.

## Consequences

One definition per metric, versioned in git and documented by dbt. radar-activity needs
semantic models too, so it moves to dbt (build plan step 9).
