# ADR 010: Relative, delayed, coarse values may be published; totals never

- **Status:** Accepted (2026-12-12). Amends the 2026-12-09 data policy.

## Context

The 2026-12-09 policy: data lives only on the Pi, with no copies on the Mac or in the
cloud. The goal now is a public website that shows whether things go up or down and how
they relate, without revealing actual card spend or health values.

## Policy as amended

Data stays on the Pi, with one exception: **derived relative values** may leave it for
the public website, through the metrics API's public transform, when all of these hold:

1. **No units.** Indexes (baseline = 100), percent change, z-scores, ranks, correlations
   and effect sizes only. No dollars, bpm, hours or counts, and no axis that reads in
   those units.
2. **No way back.** One fixed normalisation per metric, and its baseline is never
   published, so values can't be turned back into amounts or combined with another
   series to recover them.
3. **Coarse.** Weekly or 7-day rolling at the finest, with spikes capped, so one large
   purchase or one bad night can't be picked out.
4. **Delayed.** At least 14 days old, so nothing shows current routines, travel or
   location.
5. **Enough data.** Buckets with too few nights or transactions are dropped, not shown.
6. **Reviewed.** Nothing new goes public until the owner approves it
   ([ADR 013](013-published-findings.md)).

The private dashboard and chatbot are unchanged: real totals, held in memory only.

## How it ships

A scheduled job on the Pi builds the findings file through the public transform and
pushes it out to the website host (Cloudflare KV, R2 or a Pages direct upload) with a
narrowly scoped token. The site reads that file. Data never goes into a git repository,
because git history is permanent; only approved wording does.

## Alternatives

- **Publish totals at a coarse grain:** rejected; actual spend and health values stay
  private.
- **No public output:** loses the portfolio's most visible piece.

## Consequences

The same metric definitions everywhere ([ADR 004](004-semantic-layer.md),
[ADR 005](005-metrics-api.md)), with amounts only on the owner's screens. The public
surface is one small, auditable file, with no live connection back to the Pi.
