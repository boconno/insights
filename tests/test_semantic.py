"""The semantic layer builds on synthetic data and its metrics equal direct SQL (ADR 004)."""

from datetime import date
from decimal import Decimal

import duckdb
import pytest

pytestmark = pytest.mark.slow


def direct(parquet, sql):
    with duckdb.connect() as con:
        return con.execute(sql.replace("MART", f"read_parquet('{parquet}')")).fetchall()


def test_catalogue(built):
    metrics = built.metrics
    assert metrics.names() == ["avg_purchase", "gross_spend", "net_spend", "purchases", "refunds"]


def test_monthly_by_group_matches_direct_sql(built):
    metrics, parquet = built.metrics, built.parquet
    result = metrics.query(
        ["net_spend", "purchases"],
        group_by=["metric_time__month", "spend__category_group"],
        order_by=["metric_time__month", "spend__category_group"],
    )
    assert result.columns == [
        "metric_time__month",
        "spend__category_group",
        "net_spend",
        "purchases",
    ]
    got = [(m.date(), g, Decimal(str(n)), int(p)) for m, g, n, p in result.rows]
    want = direct(
        parquet,
        "SELECT date_trunc('month', spend_date)::date, category_group, sum(net_spend),"
        " sum(purchase_count) FROM MART GROUP BY ALL ORDER BY ALL",
    )
    assert got == [(m, g, n, int(p)) for m, g, n, p in want]


def test_ratio_metric_and_time_window(built):
    metrics, parquet = built.metrics, built.parquet
    result = metrics.query(
        ["avg_purchase"],
        group_by=["spend__category"],
        start=date(2026, 3, 1),
        end=date(2026, 3, 31),
        order_by=["spend__category"],
    )
    want = dict(
        direct(
            parquet,
            "SELECT category, sum(gross_spend) / nullif(sum(purchase_count), 0) FROM MART"
            " WHERE spend_date BETWEEN '2026-03-01' AND '2026-03-31' GROUP BY ALL",
        )
    )
    assert len(result.rows) == len(want)
    for category, value in result.rows:
        if want[category] is None:
            assert value is None
        else:
            assert float(value) == pytest.approx(float(want[category]))


def test_queries_use_a_read_only_connection(built):
    metrics = built.metrics
    with pytest.raises(Exception, match="(?i)read.only"):
        metrics._sql.execute("CREATE TABLE insights.main.should_fail (x INTEGER)")


def test_catalogue_holds_views_not_data(built):
    metrics = built.metrics
    tables = metrics._sql.query(
        "SELECT table_name, table_type FROM information_schema.tables"
        " WHERE table_catalog = 'insights'"
    ).rows
    assert tables and all(kind == "VIEW" for _, kind in tables)
