# Vendored contracts

Copies of the domain contract marts this repo consumes, so the synthetic generator, the
semantic layer and CI can work without the domain repos or their data (ADR 003, 007).

```
contracts/<domain>/<mart>.json        columns, types, grain, sensitivity tier (ADR 008)
contracts/<domain>/<reference>.csv    fixed category lists the domain owns
```

Each JSON names the domain file and commit it was copied from. When a domain changes a
contract, update the copy and the generator in the same commit.
`tests/test_contract_sync.py` compares the copies with a local checkout of the domain repo
when one is present (`AMEX_PIPELINE_DIR`, default `../amex-pipeline`) and skips otherwise,
so CI runs without it.

| Domain | Mart | Why this one |
|---|---|---|
| amex | `fct_daily_spend_by_category` | The grain mart: weekly, monthly and summary figures are rollups of it, which the semantic layer computes (ADR 004) instead of copying them |

Not consumed, on purpose: `fct_daily_spend_by_merchant` (merchant names are restricted,
ADR 008), `fct_spend_by_time_of_day` (Amex sends no real purchase times) and the
private `fct_transactions`. radar and WHOOP marts are added when their contracts exist
(plan steps 9 and 10).

## Synthetic output layout

`uv run insights synth --out out/synthetic` writes the same layout the domains' Parquet
exports will use on the Pi (ADR 003):

```
<root>/<domain>/<mart>.parquet
```
