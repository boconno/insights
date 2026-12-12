# ADR 007: Develop on synthetic data; production stays on the Pi

- **Status:** Accepted (2026-12-12)

## Context

Fast iteration wants local data, but real data stays on the Pi
([ADR 010](010-public-data-policy.md)). Companies solve this by keeping production
personal data out of development.

## Decision

A generator in this repo produces realistic fake data matching each domain's contract
marts, seeded so runs repeat.

| Environment | Where | Data |
|---|---|---|
| dev | Mac, CI, Docker demo | synthetic |
| prod | the Pi | real |

The only real data that reaches the Mac is metrics API responses, held in memory and
never written to disk, cached or logged.

## Alternatives

- **An encrypted local copy of real marts:** faster exploration, but a second copy to
  protect.
- **Developing against prod over the tunnel:** slow, and it puts real data into every
  debugging session.

## Consequences

Anyone can run the whole stack from the public repo. A generator must change in the same
commit as the contract it mirrors.
