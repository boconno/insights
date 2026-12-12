"""Write synthetic marts as Parquet in the handoff layout <root>/<domain>/<mart>.parquet."""

from __future__ import annotations

import os
from pathlib import Path

import duckdb

from insights.contracts import Contract

CENT_COLUMNS = {"decimal(12,2)"}


def write_parquet(contract: Contract, rows: list[tuple], root: Path) -> Path:
    """Write rows (amount columns in integer cents) with the contract's exact column types."""
    out_dir = root / contract.domain
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{contract.mart}.parquet"
    tmp = path.with_suffix(".parquet.tmp")

    con = duckdb.connect()
    try:
        raw_cols = ", ".join(
            f"{c.name} {'BIGINT' if c.type in CENT_COLUMNS else c.type.upper()}"
            for c in contract.columns
        )
        con.execute(f"CREATE TABLE raw ({raw_cols})")
        marks = ", ".join("?" for _ in contract.columns)
        con.executemany(f"INSERT INTO raw VALUES ({marks})", rows)
        select = ", ".join(
            f"CAST({c.name} / 100 AS DECIMAL(12,2)) AS {c.name}"
            if c.type in CENT_COLUMNS
            else c.name
            for c in contract.columns
        )
        order = ", ".join(contract.grain)
        con.execute(f"COPY (SELECT {select} FROM raw ORDER BY {order}) TO '{tmp}' (FORMAT parquet)")
    finally:
        con.close()
    os.replace(tmp, path)
    return path
