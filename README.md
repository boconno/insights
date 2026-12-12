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

Everything here runs on synthetic data. Real data never leaves the Pi except as
relative, delayed, coarse values approved for publication
([ADR 010](docs/adr/010-public-data-policy.md)).

Status: architecture decided, build starting. Decisions are in
[`docs/adr/`](docs/adr/README.md); the build order is in [`docs/plan.md`](docs/plan.md).

## Development

Python with [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run pre-commit install   # secrets scan and lint on every commit
```
