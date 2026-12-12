# ADR 002: dbt layers with enforced model contracts on published marts

- **Status:** Accepted (2026-12-12)

## Context

whoop-pipeline and amex-pipeline already model staging → intermediate → marts. Their
contract marts are documented, but nothing enforces their shape. radar-activity isn't on
dbt.

## Decision

Mark each published mart `access: public` with `contract: {enforced: true}`, so a column
or type change fails the build until the model gets a new version. Internal models stay
`access: protected`.

## Alternatives

- **Docs-only contracts:** they drift from the SQL.
- **A separate schema registry:** too heavy for this size.

## Consequences

Downstream layers can rely on mart shapes. Breaking changes become deliberate and visible
in review.
