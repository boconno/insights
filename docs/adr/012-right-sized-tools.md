# ADR 012: Right-sized tools, and the triggers for scaling up

- **Status:** Accepted (2026-12-12)

## Context

One user, a handful of sources, low volume, one small machine.

## Decision

No Kafka, Spark, Kubernetes, cloud warehouse, Iceberg catalog or separate BI server.
Revisit if any of these happens:

- data grows past what DuckDB handles comfortably on the Pi;
- more than one person needs access;
- a source has to be near-real-time;
- the Pi becomes unreliable.

## Consequences

Every piece earns its place. Because of [ADR 003](003-parquet-handoff.md),
[004](004-semantic-layer.md) and [005](005-metrics-api.md), scaling up later means
changing storage and transport, not redesigning the system.
