"""The synthetic amex mart must match its vendored contract and the domain's rules."""

from datetime import date, timedelta
from pathlib import Path

import duckdb
import pytest

from insights.cli import main
from insights.contracts import load_contract
from insights.synthetic import amex
from insights.synthetic.write import write_parquet

CONTRACT = load_contract("amex", "fct_daily_spend_by_category")
START, DAYS = date(2026, 1, 1), 120


@pytest.fixture(scope="module")
def parquet(tmp_path_factory) -> Path:
    rows = amex.generate(START, DAYS, seed=7)
    return write_parquet(CONTRACT, rows, tmp_path_factory.mktemp("synthetic"))


def query(path: Path, sql: str) -> list[tuple]:
    with duckdb.connect() as con:
        return con.execute(sql.replace("MART", f"read_parquet('{path}')")).fetchall()


def test_layout_matches_the_handoff(parquet):
    assert parquet.parent.name == "amex"
    assert parquet.name == "fct_daily_spend_by_category.parquet"


def test_columns_and_types_match_the_contract(parquet):
    described = query(parquet, "SELECT column_name, column_type FROM (DESCRIBE SELECT * FROM MART)")
    expected = [(c.name, c.type.upper()) for c in CONTRACT.columns]
    assert described == expected


def test_dense_and_unique_on_the_grain(parquet):
    categories = len(amex.spend_categories())
    total, distinct, days = query(
        parquet,
        "SELECT count(*), count(DISTINCT (spend_date, category)), count(DISTINCT spend_date)"
        " FROM MART",
    )[0]
    assert total == distinct == DAYS * categories
    assert days == DAYS


def test_only_spend_categories_with_their_groups(parquet):
    expected = {(c["category"], c["category_group"]) for c in amex.spend_categories()}
    found = set(query(parquet, "SELECT DISTINCT category, category_group FROM MART"))
    assert found == expected
    assert not {"card_payment", "transfer", "fees"} & {c for c, _ in found}


def test_amount_rules(parquet):
    bad = query(
        parquet,
        "SELECT count(*) FROM MART WHERE purchase_count < 0 OR gross_spend < 0 OR refunds < 0"
        " OR net_spend <> gross_spend - refunds OR (purchase_count = 0 AND gross_spend <> 0)",
    )[0][0]
    assert bad == 0


def test_realistic_shape(parquet):
    weekday, weekend = (
        r[0]
        for r in query(
            parquet,
            "SELECT avg(n) FROM (SELECT spend_date, sum(purchase_count) AS n FROM MART"
            " GROUP BY spend_date) GROUP BY isodow(spend_date) >= 6"
            " ORDER BY isodow(spend_date) >= 6",
        )
    )
    assert weekend > weekday  # weekends are busier
    assert query(parquet, "SELECT count(*) FROM MART WHERE refunds > 0")[0][0] > 0
    bills = query(
        parquet,
        "SELECT DISTINCT day(spend_date) FROM MART"
        " WHERE category = 'subscriptions' AND purchase_count > 0",
    )
    assert {d for (d,) in bills} == {3, 15, 27}


def test_same_seed_same_data_and_different_seed_differs():
    a = amex.generate(START, 30, seed=1)
    assert a == amex.generate(START, 30, seed=1)
    assert a != amex.generate(START, 30, seed=2)


def test_day_multiplier_plants_a_recoverable_effect():
    boosted = {START + timedelta(days=d) for d in range(0, 200, 3)}

    def mult(day):
        return 1.5 if day in boosted else 1.0

    rows = amex.generate(START, 200, seed=3, day_multiplier=mult)
    per_day: dict[date, int] = {}
    for day, _cat, _grp, count, *_ in rows:
        per_day[day] = per_day.get(day, 0) + count
    on = sum(per_day[d] for d in boosted) / len(boosted)
    off = sum(v for d, v in per_day.items() if d not in boosted) / (200 - len(boosted))
    assert on > off * 1.2


def test_rejects_an_empty_range():
    with pytest.raises(ValueError):
        amex.generate(START, 0, seed=1)


def test_cli_writes_the_mart(tmp_path, capsys):
    main(["synth", "--out", str(tmp_path), "--days", "10", "--seed", "5"])
    assert (tmp_path / "amex" / "fct_daily_spend_by_category.parquet").is_file()
    assert "wrote" in capsys.readouterr().out
    assert not list(tmp_path.rglob("*.tmp"))
