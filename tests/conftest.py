"""Shared fixture: synthetic Parquet plus a built semantic layer, once per test session."""

import subprocess
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pytest

from insights.contracts import load_contract
from insights.synthetic import amex, radar
from insights.synthetic.write import write_parquet


@dataclass
class Built:
    metrics: object  # insights.semantic.Metrics
    parquet: Path  # amex's mart
    root: Path
    radar: Path  # radar's mart


@pytest.fixture(scope="session")
def built(tmp_path_factory) -> Built:
    root = tmp_path_factory.mktemp("semantic")
    contract = load_contract("amex", "fct_daily_spend_by_category")
    parquet = write_parquet(contract, amex.generate(date(2026, 1, 1), 200, seed=11), root / "pq")
    radar_contract = load_contract("radar", "fct_hourly_activity")
    radar_pq = write_parquet(
        radar_contract, radar.generate(date(2026, 1, 1), 200, seed=11), root / "pq"
    )
    mp = pytest.MonkeyPatch()
    mp.setenv("INSIGHTS_PARQUET_ROOT", str(root / "pq"))
    mp.setenv("INSIGHTS_DUCKDB_DIR", str(root))
    # Build in a separate process, as in production: dbt-duckdb keeps one database
    # environment per process, so building here would leave a writable connection behind.
    subprocess.run(
        [sys.executable, "-c", "from insights.semantic import build; build()"], check=True
    )
    from insights.semantic import Metrics

    yield Built(Metrics(), parquet, root, radar_pq)
    mp.undo()
