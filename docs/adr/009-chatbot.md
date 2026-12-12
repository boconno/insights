# ADR 009: Chatbot: a local model that asks for metrics and never writes SQL

- **Status:** Accepted (2026-12-12)

## Context

The model must run locally. A 4 GB Pi can't host a useful one; the Mac (16 GB) can run
7–14B models.

## Decision

- Run the model on the Mac behind an OpenAI-compatible endpoint (Ollama, llama.cpp or
  MLX), so models swap freely.
- Its tools are the metrics API's endpoints: list metrics, query a metric. It sees totals
  only, never rows or merchant text.
- Answers can include a chart drawn by the dashboard's renderer from the same JSON
  contract.
- No saved transcripts, debug logging off, and no network for the model beyond the tunnel.

## Alternatives

- **Text-to-SQL:** more flexible, but small models make mistakes and it exposes rows.
- **A hosted model:** breaks the local-only goal.

## Consequences

Safe and accurate by construction. Questions outside the metric catalogue get "not
covered yet", which shows which metric to add next.
