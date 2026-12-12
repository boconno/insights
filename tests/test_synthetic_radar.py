"""Synthetic radar mart: the contract's columns and types, sparse hours, local time."""

from datetime import date

import duckdb
import pytest

from insights.contracts import load_contract
from insights.synthetic import radar
from insights.synthetic.write import write_parquet


@pytest.fixture(scope="module")
def parquet(tmp_path_factory):
    contract = load_contract("radar", "fct_hourly_activity")
    return write_parquet(
        contract, radar.generate(date(2026, 1, 1), 120, seed=3), tmp_path_factory.mktemp("pq")
    )


def q(parquet, sql):
    with duckdb.connect() as con:
        return con.execute(sql.replace("MART", f"read_parquet('{parquet}')")).fetchall()


def test_columns_and_types_match_the_contract(parquet):
    contract = load_contract("radar", "fct_hourly_activity")
    got = q(parquet, "SELECT column_name, column_type FROM (DESCRIBE SELECT * FROM MART)")
    assert [(n, t.lower()) for n, t in got] == [(c.name, c.type) for c in contract.columns]


def test_unique_hours_some_missing_and_counts_nest(parquet):
    (rows, hours, bad) = q(
        parquet,
        "SELECT count(*), count(DISTINCT hour_start_utc), count(*) FILTER (WHERE"
        " present_frames > presence_frames OR presence_frames > lab_frames"
        " OR lab_frames > frames OR present_frames < 0) FROM MART",
    )[0]
    assert rows == hours and bad == 0
    assert 0.97 * 120 * 24 < rows < 120 * 24  # about 1% of hours missing


def test_local_time_and_the_spring_change(parquet):
    # 2026-03-08 02:00 local doesn't exist: the clocks jump from 2 to 3.
    hours = q(parquet, "SELECT local_hour FROM MART WHERE activity_date = '2026-03-08'")
    assert 2 not in {h for (h,) in hours}
    (mismatch,) = q(
        parquet,
        "SELECT count(*) FROM MART WHERE activity_date != hour_start_local::date"
        " OR local_hour != hour(hour_start_local)",
    )[0]
    assert mismatch == 0


def test_evenings_busier_than_nights(parquet):
    share = dict(
        q(
            parquet,
            "SELECT local_hour BETWEEN 18 AND 21, sum(present_frames) / sum(presence_frames)"
            " FROM MART WHERE local_hour BETWEEN 18 AND 21 OR local_hour BETWEEN 1 AND 4"
            " GROUP BY 1",
        )
    )
    assert share[True] > 0.6 > 0.1 > share[False]


def test_same_seed_same_rows_and_a_planted_effect():
    a = radar.generate(date(2026, 1, 1), 14, seed=5)
    assert a == radar.generate(date(2026, 1, 1), 14, seed=5)
    doubled = radar.generate(date(2026, 1, 1), 14, seed=5, hour_multiplier=lambda t: 2.0)
    assert sum(r[7] for r in doubled) > 1.5 * sum(r[7] for r in a)
