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
    assert metrics.names() == [
        "avg_purchase",
        "gross_spend",
        "hours_recorded",
        "net_spend",
        "people_tracked",
        "presence_share",
        "purchases",
        "radar_lab_frames",
        "radar_presence_frames",
        "radar_present_frames_x100",
        "radar_target_frames",
        "refunds",
    ]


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


# --- radar -----------------------------------------------------------------------------


def test_presence_share_by_part_of_day_matches_direct_sql(built):
    result = built.metrics.query(
        ["presence_share", "people_tracked", "hours_recorded"],
        group_by=["activity__part_of_day"],
        order_by=["activity__part_of_day"],
    )
    want = direct(
        built.radar,
        "SELECT CASE WHEN local_hour BETWEEN 5 AND 11 THEN 'morning'"
        " WHEN local_hour BETWEEN 12 AND 16 THEN 'afternoon'"
        " WHEN local_hour BETWEEN 17 AND 21 THEN 'evening' ELSE 'night' END AS part,"
        " 100.0 * sum(present_frames) / sum(presence_frames),"
        " sum(target_frames) / sum(lab_frames), count(*)"
        " FROM MART GROUP BY ALL ORDER BY ALL",
    )
    assert len(result.rows) == len(want) == 4
    for (part, share, people, hours), (w_part, w_share, w_people, w_hours) in zip(
        result.rows, want, strict=True
    ):
        assert part == w_part
        assert float(share) == pytest.approx(float(w_share))
        assert float(people) == pytest.approx(float(w_people))
        assert int(hours) == w_hours


def test_radar_days_follow_local_dates(built):
    result = built.metrics.query(
        ["hours_recorded"],
        group_by=["metric_time__day"],
        start=date(2026, 3, 1),
        end=date(2026, 3, 10),
        order_by=["metric_time__day"],
    )
    want = direct(
        built.radar,
        "SELECT activity_date, count(*) FROM MART"
        " WHERE activity_date BETWEEN '2026-03-01' AND '2026-03-10' GROUP BY 1 ORDER BY 1",
    )
    assert [(d.date(), int(h)) for d, h in result.rows] == want
    # 2026-03-08: clocks go forward, so that local day has at most 23 hours.
    assert dict(want)[date(2026, 3, 8)] <= 23
