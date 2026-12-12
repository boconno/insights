# ADR 011: systemd on the Pi, Docker Compose for the demo, CI on synthetic data

- **Status:** Accepted (2026-12-12)

## Context

The Pi's systemd sandboxing is a security asset, and 4 GB leaves little room for
container overhead. Reviewers want to run things with one command.

## Decision

- Production keeps hardened systemd units (own system user, `ProtectSystem=strict`,
  `ProtectHome=yes`, `PrivateTmp=yes`, `NoNewPrivileges=yes`, empty
  `CapabilityBoundingSet=`, `UMask=0077`).
- `docker compose up` in this repo runs the metrics API, a dashboard and a small model
  against synthetic data.
- GitHub Actions run `dbt build`, contract tests, sensitivity-tier tests and API tests on
  synthetic data for every push, plus a gitleaks scan.

## Alternatives

- **Containers on the Pi too:** one runtime everywhere, but more memory and weaker
  per-service sandboxing unless configured carefully.

## Consequences

Two run modes to keep in step, both driven by the same configuration through environment
variables.
