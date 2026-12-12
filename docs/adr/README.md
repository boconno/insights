# Architecture decision records

Each record states one decision: its context, what was decided, the alternatives
considered, and the consequences. Statuses follow the usual lifecycle: Proposed →
Accepted, and later Superseded by a newer record (which links back). Records are never
edited after acceptance except to mark them superseded; a change is a new record.

| ADR | Decision | Status |
|---|---|---|
| [001](001-domain-storage.md) | One DuckDB per domain; the Pi is the production system of record | Accepted |
| [002](002-dbt-model-contracts.md) | dbt layers, with enforced model contracts on published marts | Accepted |
| [003](003-parquet-handoff.md) | Publish contract marts as Parquet too | Accepted |
| [004](004-semantic-layer.md) | Semantic layer: metrics defined once in dbt (MetricFlow) | Accepted; location superseded by 014 |
| [005](005-metrics-api.md) | A read-only metrics API is the only way to read data | Accepted |
| [006](006-consumer-project.md) | Cross-domain models live in this separate consumer project | Accepted |
| [007](007-environments.md) | Develop on synthetic data; production stays on the Pi | Accepted |
| [008](008-sensitivity-tiers.md) | Every column has a sensitivity tier; the public tier is relative values only | Accepted |
| [009](009-chatbot.md) | Chatbot: a local model that asks for metrics and never writes SQL | Accepted |
| [010](010-public-data-policy.md) | Relative, delayed, coarse values may be published; totals never | Accepted |
| [011](011-packaging-and-ci.md) | systemd on the Pi, Docker Compose for the demo, CI on synthetic data | Accepted |
| [012](012-right-sized-tools.md) | Right-sized tools, and the triggers for scaling up | Accepted |
| [013](013-published-findings.md) | The website publishes findings: question, relative charts, approved takeaway | Accepted |
| [014](014-semantic-layer-spike.md) | Semantic models live in this repo, over the Parquet exports | Accepted |
| [015](015-api-on-the-pi.md) | The metrics API on the Pi: TCP loopback and a tunnel-only login | Accepted |

All records were accepted on 2026-12-12.

## Layers

| Layer | What | ADR |
|---|---|---|
| Sources | WHOOP API, Plaid (Amex), radar sensor, later the TV watch log | — |
| Ingestion | Dagster, one project per domain repo | 001 |
| Storage | One DuckDB per domain on the Pi, plus Parquet exports of contract marts | 001, 003 |
| Transform | dbt staging → intermediate → marts, with model contracts | 002 |
| Semantics | Metrics and dimensions in YAML in this repo, over the domains' Parquet | 004, 014 |
| Cross-domain | This repo: day-grain joins and cross-domain metrics | 006 |
| Serving | Read-only metrics API on the Pi at 127.0.0.1, reached through an SSH tunnel | 005, 015 |
| Consumers | Mac dashboard and chatbot (real totals) · website findings (relative only) | 009, 010, 013 |
| Cross-cutting | Sensitivity tiers · dev/prod environments · CI and packaging · run health in pipeline-monitor | 007, 008, 011 |
