"""The metrics API: allowlisted metrics, contract-shaped series, values-free errors."""

from datetime import date

import duckdb
import pytest
from fastapi.testclient import TestClient

from insights.api import catalog
from insights.api.app import create_app

pytestmark = pytest.mark.slow

WINDOW = {"start": "2026-02-01", "end": "2026-05-31"}


@pytest.fixture(scope="module")
def client(built):
    with TestClient(create_app(built.metrics)) as c:
        yield c


def post(client, **body):
    return client.post("/v1/query", json={"grain": "month", **WINDOW, **body})


def direct(parquet, sql):
    with duckdb.connect() as con:
        return con.execute(sql.replace("MART", f"read_parquet('{parquet}')")).fetchall()


def test_health(client):
    assert client.get("/v1/health").json() == {"status": "ok", "schema_version": 1}


def test_catalogue_lists_only_the_allowlist(client):
    body = client.get("/v1/metrics").json()
    assert body["grains"] == ["day", "week", "month"]
    names = [m["name"] for m in body["metrics"]]
    assert names == list(catalog.METRICS)
    net = next(m for m in body["metrics"] if m["name"] == "net_spend")
    assert net["unit"] == "usd" and net["label"] == "Net spend" and net["description"]
    assert set(net["dimensions"]) == {"category", "category_group", "is_weekend"}
    assert net["additive"] is True


def test_monthly_total_matches_direct_sql(client, built):
    body = post(client, metrics=["net_spend"]).json()
    assert body["schema_version"] == 1 and body["generated_at"].endswith("+00:00")
    [series] = body["series"]
    assert series["name"] == "net_spend" and series["grain"] == "month" and series["unit"] == "usd"
    want = direct(
        built.parquet,
        "SELECT strftime(date_trunc('month', spend_date), '%Y-%m-%d'), sum(net_spend) FROM MART"
        " WHERE spend_date BETWEEN '2026-02-01' AND '2026-05-31' GROUP BY 1 ORDER BY 1",
    )
    assert [(t, v) for t, k, v in series["points"]] == [(t, float(v)) for t, v in want]
    assert all(k is None for _, k, _ in series["points"])


def test_split_by_a_dimension_and_filter(client, built):
    body = post(
        client,
        metrics=["purchases", "avg_purchase"],
        group_by="category",
        grain="week",
        filter={"category": ["coffee", "groceries"]},
    ).json()
    purchases, avg = body["series"]
    assert {k for _, k, _ in purchases["points"]} == {"coffee", "groceries"}
    assert purchases["unit"] == "count" and avg["unit"] == "usd"
    total = sum(v for _, _, v in purchases["points"])
    [(want,)] = direct(
        built.parquet,
        "SELECT sum(purchase_count) FROM MART WHERE category IN ('coffee', 'groceries')"
        # buckets overlapping the window come back whole: Monday of the first week
        # through Sunday of the last
        " AND spend_date BETWEEN date_trunc('week', DATE '2026-02-01')"
        " AND date_trunc('week', DATE '2026-05-31') + INTERVAL 6 DAY",
    )
    assert total == float(want)


def test_boolean_dimension_becomes_identifier_keys(client):
    [series] = post(client, metrics=["net_spend"], group_by="is_weekend").json()["series"]
    assert {k for _, k, _ in series["points"]} == {"weekday", "weekend"}


def test_points_follow_the_summary_contract(client):
    [series] = post(client, metrics=["gross_spend"], group_by="category", grain="day").json()[
        "series"
    ]
    assert 0 < len(series["points"]) <= catalog.MAX_POINTS
    for t, key, value in series["points"]:
        assert date.fromisoformat(t)
        assert catalog.KEY_RE.fullmatch(key)
        assert isinstance(value, float)


@pytest.mark.parametrize(
    ("body", "status", "code", "field"),
    [
        ({"metrics": ["drop table"]}, 400, "unknown_metric", "metrics"),
        ({"metrics": ["net_spend", "net_spend"]}, 400, "duplicate_metric", "metrics"),
        (
            {"metrics": ["net_spend"], "group_by": "canonical_merchant"},
            400,
            "unknown_dimension",
            "group_by",
        ),
        (
            {"metrics": ["net_spend"], "start": "2026-05-01", "end": "2026-01-01"},
            400,
            "end_before_start",
            "end",
        ),
        (
            {"metrics": ["net_spend"], "start": "2020-01-01", "end": "2026-01-01"},
            400,
            "window_too_long",
            "end",
        ),
        (
            {"metrics": ["net_spend"], "filter": {"category": ["x' OR 1=1 --"]}},
            400,
            "bad_filter_values",
            "filter",
        ),
        (
            {"metrics": ["net_spend"], "filter": {"is_weekend": ["weekend"]}},
            400,
            "unknown_filter",
            "filter",
        ),
        (
            {"metrics": ["net_spend", "presence_share"], "group_by": "is_weekend"},
            400,
            "mixed_domains",
            "metrics",
        ),
        ({"metrics": ["net_spend"], "sql": "select 1"}, 422, "invalid_request", "sql"),
        ({"metrics": ["net_spend"], "grain": "hour"}, 422, "invalid_request", "grain"),
        ({"metrics": []}, 422, "invalid_request", "metrics"),
    ],
)
def test_errors_name_fields_never_values(client, body, status, code, field):
    response = post(client, **body)
    assert response.status_code == status
    assert response.json() == {"error": code, "field": field}
    assert "OR 1=1" not in response.text and "select" not in response.text


def test_unexpected_failures_say_nothing_specific(built):
    class Broken:
        def names(self):
            return built.metrics.names()

        def query(self, *a, **k):
            raise RuntimeError("SELECT secret FROM somewhere")

    with TestClient(create_app(Broken()), raise_server_exceptions=False) as c:
        response = post(c, metrics=["net_spend"])
    assert response.status_code == 500
    assert response.json() == {"error": "query_failed"}


def test_startup_fails_if_the_allowlist_names_a_missing_metric(built, monkeypatch):
    class Thin:
        def names(self):
            return ["net_spend"]

    with pytest.raises(RuntimeError, match="missing"), TestClient(create_app(Thin())):
        pass


def test_no_interactive_docs(client):
    assert client.get("/docs").status_code == 404
    assert client.get("/v1/openapi.json").status_code == 200


def test_writes_the_monitor_status_at_startup(built, tmp_path, monkeypatch):
    monkeypatch.setenv("INSIGHTS_STATUS_DIR", str(tmp_path))
    monkeypatch.setenv("INSIGHTS_PARQUET_ROOT", str(built.parquet.parent.parent))
    with TestClient(create_app(built.metrics)):
        for _ in range(50):
            if (tmp_path / "status.json").exists():
                break
            import time

            time.sleep(0.05)
    import json

    [run] = json.loads((tmp_path / "status.json").read_text())["runs"]
    # The synthetic export was written just now (fresh); the query runs end to end.
    assert run["status"] == "success", run


# --- radar -----------------------------------------------------------------------------


def test_radar_presence_by_part_of_day(client, built):
    body = post(client, metrics=["presence_share"], group_by="part_of_day").json()
    [series] = body["series"]
    assert series["unit"] == "percent"
    assert {k for _, k, _ in series["points"]} == {"morning", "afternoon", "evening", "night"}
    assert all(0 <= v <= 100 for _, _, v in series["points"])
    want = direct(
        built.radar,
        "SELECT 100.0 * sum(present_frames) / sum(presence_frames) FROM MART"
        " WHERE activity_date BETWEEN '2026-02-01' AND '2026-02-28'"
        " AND local_hour BETWEEN 17 AND 21",
    )[0][0]
    feb_evening = next(v for t, k, v in series["points"] if t == "2026-02-01" and k == "evening")
    assert feb_evening == pytest.approx(float(want), abs=1e-3)


def test_is_weekend_works_for_each_domain(client):
    for metric in ("net_spend", "presence_share"):
        [series] = post(client, metrics=[metric], group_by="is_weekend").json()["series"]
        assert {k for _, k, _ in series["points"]} == {"weekday", "weekend"}


def test_two_domains_by_month_without_a_split(client):
    body = post(client, metrics=["net_spend", "presence_share"]).json()
    spend, presence = body["series"]
    assert [t for t, _, _ in spend["points"]] == [t for t, _, _ in presence["points"]]
    assert len(spend["points"]) == 4


def test_ratio_metrics_are_marked_not_additive():
    """Every ratio metric in the semantic layer is additive=False in the catalogue."""
    import yaml

    from insights.semantic import TRANSFORM_DIR

    ratios = set()
    for path in (TRANSFORM_DIR / "models" / "semantic").glob("*.yml"):
        for m in yaml.safe_load(path.read_text()).get("metrics", []):
            if m["type"] != "simple":
                ratios.add(m["name"])
    for spec in catalog.METRICS.values():
        assert spec.additive == (spec.name not in ratios), spec.name
