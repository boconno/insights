# ADR 009: Chatbot: a local model that asks for metrics and never writes SQL

- **Status:** Accepted (2026-12-12); amended 2026-12-12 (where it lives, what was learned
  building it)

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

## Amendment (2026-12-12): built into the Mac app

- **Where:** a Chat page in pipeline-monitor's Mac app, not a separate insights app. That
  app already holds the tunnel client, response validation, the chart renderer and the
  memory-only rules, so the chat reuses them instead of copying them.
- **Runtime:** Ollama (Homebrew service, 127.0.0.1:11434) with `qwen3:8b` (about 5 GB),
  through its OpenAI-compatible endpoint. Model and port are settings; any
  OpenAI-compatible server on loopback works.
- **What made a small model accurate,** found by asking real questions of synthetic data
  and checking the answers against SQL:
  - *Thinking off* (`reasoning_effort: none`) and a cap on each reply. With thinking on,
    a question took minutes and could fill the 4K context and never finish.
  - *Code does the arithmetic.* Each lookup returns the sums per group and the mean per
    period per group, so "do I spend more on weekends?" compares per day (5 weekdays
    against 2 weekend days), and the model quotes numbers rather than adding them.
  - *Code does the dates.* The prompt lists exact ranges for "last month", "this year"
    and so on, and a lookup that reaches an unfinished period says so in its result.
  - *The catalogue and each dimension's value names in the prompt,* so "groceries" maps
    to the category dimension rather than a near miss such as the food group.
  - *Every answer shows its lookups* (metric, split, grain, dates), so a wrong lookup is
    visible to the reader.
- Each lookup opens its own API connection: the model can think longer than the API
  keeps an idle connection open.
