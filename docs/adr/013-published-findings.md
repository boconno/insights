# ADR 013: The website publishes findings: question, relative charts, approved takeaway

- **Status:** Accepted (2026-12-12)

## Context

The public website should ask questions such as *"Does poor sleep change credit card
spending?"*, show supporting charts, and give a takeaway, possibly drafted by the local
LLM, all within [ADR 010](010-public-data-policy.md).

## Decision

1. **Questions are written down before the answers are looked at.** Each finding is a
   YAML file in `findings/`: the question, the metrics, the grouping (for example nights
   in the bottom quarter of sleep performance vs the rest), the comparison (next-day
   spend relative to a typical day) and the minimum sample. Fixing questions ahead of
   time prevents fishing through many combinations until one looks dramatic by chance.
2. **Code computes the statistics, never the LLM:** effect size with a bootstrap
   confidence interval, sample size and period, all relative per ADR 010.
3. **The LLM only drafts the words**, from those statistics alone, never from rows. It
   must state the sample size, avoid causal claims ("is linked with", not "causes"), and
   say "not enough data yet" below the minimum sample.
4. **The owner approves the takeaway** by committing it next to the question, with a
   fingerprint of the statistics it describes. If later data moves the result
   materially, the charts keep updating but the takeaway returns to "under review" until
   approved again.

### A finding page

- The question as the headline.
- Charts, for example: two indexed weekly lines (sleep and spend, baseline 100); a bar of
  next-day spend after poor sleep as a percent above or below typical, with its interval;
  a scatter of weekly z-scores.
- The takeaway, the sample size, the period, and a link to the method in this repo.

## Alternatives

- **Live public dashboards:** more to leak, and less interesting to read.
- **LLM-published takeaways without review:** models overstate weak results, and nothing
  should go public unseen.

## Consequences

Each finding is reproducible from public code plus private data. Amex history began at
the first Plaid sync, so expect "not enough data yet" for the first few months.

WHOOP's API is daily only (cycles, recovery, sleep, workouts; no heart-rate stream), so a
question like "does movie genre change heart rate?" is first asked as genre vs that
night's sleep and next-day HRV, once the TV watch log runs. Live heart rate during
viewing would need a new source, such as WHOOP's Bluetooth heart-rate broadcast recorded
on the Pi; that gets its own ADR if pursued.
