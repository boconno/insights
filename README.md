# insights

The consumer layer of a small personal data platform. Domain pipelines (sleep and
recovery, card spending, room activity) each collect and model their own data on a
Raspberry Pi. This repo sits on top of them:

- **Semantic layer:** each metric defined once, so every screen shows the same numbers.
- **Metrics API:** one read-only door to the data, reached through an SSH tunnel.
- **Cross-domain models:** questions that span sources, such as sleep vs spending.
- **Local-LLM chatbot:** asks the API for metrics; never writes SQL, never sees rows.
- **Published findings:** a question, supporting charts in relative terms only, and a
  reviewed takeaway.

It's the platform layer for my other projects:
[amex-pipeline](https://github.com/boconno/amex-pipeline) (card spending) and
[radar-activity](https://github.com/boconno/radar-activity) (living-room activity) are
wired in; [whoop-pipeline](https://github.com/boconno/whoop-pipeline) joins in a later
step, with run health in [pipeline-monitor](https://github.com/boconno/pipeline-monitor).

**Built with:** Python, [dbt](https://www.getdbt.com/) (SQL models with enforced
contracts), [MetricFlow](https://github.com/dbt-labs/metricflow) (dbt's open-source
semantic layer), [DuckDB](https://duckdb.org/) over Parquet,
[FastAPI](https://fastapi.tiangolo.com/), uv, pytest, systemd.

Everything here runs on synthetic data. Real data never leaves the Pi except as
relative, delayed, coarse values approved for publication
([ADR 010](docs/adr/010-public-data-policy.md)).

Status: architecture decided, build starting; the build order is in
[`docs/plan.md`](docs/plan.md).

## Architecture

```mermaid
flowchart LR
  subgraph pi["Raspberry Pi (production, real data)"]
    direction TB
    src["Sources<br/>WHOOP · Plaid · radar"] --> ing["Ingestion<br/>Dagster per domain"]
    ing --> db[("One DuckDB<br/>per domain")]
    db --> dbt["dbt marts<br/>enforced contracts"]
    dbt --> pq[("Parquet exports<br/>of contract marts")]
    pq --> x["Cross-domain models<br/>(this repo)"]
    pq --> sem["Semantic layer<br/>metrics defined once"]
    x --> sem
    sem --> api["Metrics API<br/>read-only, 127.0.0.1"]
    api --> pub["Public transform<br/>relative, delayed, coarse"]
  end
  subgraph mac["Mac (memory only)"]
    dash["Dashboard"]
    chat["Chatbot<br/>local LLM"]
  end
  api -- SSH tunnel --> dash
  api -- SSH tunnel --> chat
  pub -- approved findings --> web["Website<br/>findings pages"]
```

Development runs the same stack on synthetic data on a laptop or in CI
([ADR 007](docs/adr/007-environments.md)).

| Layer | What | ADR |
|---|---|---|
| Ingestion | Dagster, one project per domain repo | [001](docs/adr/001-domain-storage.md) |
| Storage | One DuckDB per domain, plus Parquet exports of contract marts | [001](docs/adr/001-domain-storage.md), [003](docs/adr/003-parquet-handoff.md) |
| Transform | dbt staging → intermediate → marts, with enforced contracts | [002](docs/adr/002-dbt-model-contracts.md) |
| Semantics | Each metric defined once, in this repo, over the domains' published marts | [004](docs/adr/004-semantic-layer.md), [014](docs/adr/014-semantic-layer-spike.md) |
| Cross-domain | Day-grain joins and cross-domain metrics, in this repo | [006](docs/adr/006-consumer-project.md) |
| Serving | One read-only metrics API, reached through an SSH tunnel | [005](docs/adr/005-metrics-api.md), [015](docs/adr/015-api-on-the-pi.md) |
| Consumers | Dashboard and chatbot (real totals, memory only); website findings (relative only) | [009](docs/adr/009-chatbot.md), [010](docs/adr/010-public-data-policy.md), [013](docs/adr/013-published-findings.md) |
| Governance | Sensitivity tier on every column, checked in CI | [008](docs/adr/008-sensitivity-tiers.md) |
| Delivery | Hardened systemd in production, Docker Compose demo, CI on synthetic data | [011](docs/adr/011-packaging-and-ci.md) |

### Decisions

Every choice above is written up as an architecture decision record: context, decision,
alternatives considered and consequences. Full index: [`docs/adr/`](docs/adr/README.md).

| ADR | Decision |
|---|---|
| [001](docs/adr/001-domain-storage.md) | One DuckDB per domain; the Pi is the production system of record |
| [002](docs/adr/002-dbt-model-contracts.md) | dbt layers, with enforced model contracts on published marts |
| [003](docs/adr/003-parquet-handoff.md) | Publish contract marts as Parquet too |
| [004](docs/adr/004-semantic-layer.md) | Semantic layer: metrics defined once in dbt (MetricFlow) |
| [005](docs/adr/005-metrics-api.md) | A read-only metrics API is the only way to read data |
| [006](docs/adr/006-consumer-project.md) | Cross-domain models live in this separate consumer project |
| [007](docs/adr/007-environments.md) | Develop on synthetic data; production stays on the Pi |
| [008](docs/adr/008-sensitivity-tiers.md) | Every column has a sensitivity tier; the public tier is relative values only |
| [009](docs/adr/009-chatbot.md) | Chatbot: a local model that asks for metrics and never writes SQL |
| [010](docs/adr/010-public-data-policy.md) | Relative, delayed, coarse values may be published; totals never |
| [011](docs/adr/011-packaging-and-ci.md) | systemd on the Pi, Docker Compose for the demo, CI on synthetic data |
| [012](docs/adr/012-right-sized-tools.md) | Right-sized tools, and the triggers for scaling up |
| [013](docs/adr/013-published-findings.md) | The website publishes findings: question, relative charts, approved takeaway |
| [014](docs/adr/014-semantic-layer-spike.md) | Semantic models live in this repo, over the Parquet exports (spike results) |
| [015](docs/adr/015-api-on-the-pi.md) | The metrics API on the Pi: TCP loopback and a tunnel-only login |

## Development

Python with [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run pre-commit install   # secrets scan and lint on every commit
uv run insights synth       # synthetic contract marts in out/synthetic/<domain>/<mart>.parquet
uv run insights build       # semantic layer: dbt views over the Parquet, in out/insights.duckdb
uv run insights query --metrics net_spend,purchases --group-by metric_time__month,spend__category_group
uv run insights serve       # metrics API on 127.0.0.1:8765 (contract: docs/api-contract.md)
```

Running it on the Pi: [`deploy/raspberry-pi/`](deploy/raspberry-pi/README.md).

The domain contracts this repo consumes are copied into [`contracts/`](contracts/README.md).
