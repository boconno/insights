# Metrics API contract (schema version 1)

The one read-only door to the platform's data ([ADR 005](adr/005-metrics-api.md)).
Readers ask for metrics; the semantic layer writes the SQL. Implementation:
`src/insights/api/`. Allowlist: `src/insights/api/catalog.py`.

## Where it listens

Never on a network address.

| Mode | Command | Used for |
|---|---|---|
| TCP on `127.0.0.1` | `insights serve --port 8765` | development, and the Pi: the Mac reaches it through the `metrics-tunnel` login, whose key can forward only to `127.0.0.1:8765` ([ADR 015](adr/015-api-on-the-pi.md)) |
| Unix socket, mode 0660 | `insights serve --socket <path>` | setups where the socket folder's permissions are the gate and no SSH forwarding is involved |

There is no `--host` option.

## Endpoints

| Method and path | Returns |
|---|---|
| `GET /v1/health` | `{"status": "ok", "schema_version": 1}` |
| `GET /v1/metrics` | the catalogue: grains, and each metric's `name`, `domain`, `unit`, `label`, `description`, `dimensions`, `additive` (false for ratios such as shares and averages: don't add or stack their points; ask at a coarser grain for a whole period) |
| `POST /v1/query` | series for a query (below) |
| `GET /v1/openapi.json` | the OpenAPI description (no interactive docs page) |

## `POST /v1/query`

```json
{
  "metrics": ["purchases", "avg_purchase"],
  "group_by": "category",
  "grain": "week",
  "start": "2026-02-01",
  "end": "2026-05-31",
  "filter": {"category": ["coffee", "groceries"]}
}
```

| Field | Rules |
|---|---|
| `metrics` | 1 to 4 names from the catalogue, no repeats |
| `group_by` | optional; one dimension every requested metric allows |
| `grain` | `day`, `week` (Monday start) or `month` |
| `start`, `end` | dates, inclusive, at most 3 years apart. **Buckets that overlap the window come back whole** (a weekly query starting on a Wednesday includes that whole week) |
| `filter` | optional; dimension → 1 to 50 values, each an identifier (`[a-z][a-z0-9_]*`, at most 40 characters). Not for dimensions whose keys are derived (`is_weekend`) |

Unknown fields are rejected.

### Response

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-12T21:20:33+00:00",
  "series": [
    {
      "name": "purchases",
      "grain": "week",
      "unit": "count",
      "points": [["2026-01-26", "coffee", 4.0], ["2026-01-26", "groceries", 3.0]]
    }
  ]
}
```

One series per requested metric, in request order. Points are `[time, key, value]`, the
same shape as pipeline-monitor's summary contract: `time` is the bucket's first day,
`key` is a dimension value as an identifier (or `null` with no `group_by`), and `value`
is a finite number. A missing point means no data for that bucket (for example an
average with no purchases). At most 5,000 points per series. Units: `usd`, `count` or `percent` (0 to 100).

## Errors

Errors name a code and a field, never a value, SQL or database message.

| Status | `error` | When |
|---|---|---|
| 400 | `unknown_metric`, `duplicate_metric`, `unknown_dimension`, `end_before_start`, `window_too_long`, `unknown_filter`, `bad_filter_values`, `too_many_points`, `mixed_domains` | a request the catalogue or limits don't allow (`mixed_domains`: a split or filter over metrics from more than one domain; ask per domain) |
| 422 | `invalid_request` | wrong types, missing or unknown fields |
| 500 | `query_failed` | anything unexpected (logged by exception type only) |
| 504 | `query_timeout` | a query over 10 seconds |

## Guarantees

- Read-only: queries run on an in-memory database with the catalogue attached
  `READ_ONLY` ([ADR 014](adr/014-semantic-layer-spike.md)).
- One query at a time (one connection, small machine).
- Only allowlisted metrics and dimensions built from `internal` columns
  ([ADR 008](adr/008-sensitivity-tiers.md)); the allowlist is checked against the
  semantic layer at startup.
- Request bodies and results are never logged; the access log has method, path and status.
- Readers on the Mac keep responses in memory only ([ADR 007](adr/007-environments.md)).

## Changing the contract

Adding a metric or dimension to the catalogue is not a contract change. Anything that
changes the request or response shape is a new `schema_version` and a new path prefix
(`/v2/`), with `/v1/` kept until every reader has moved.
