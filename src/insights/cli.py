"""Command line: `insights synth` writes synthetic contract marts for development."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from insights.contracts import load_contract
from insights.synthetic import amex
from insights.synthetic.write import write_parquet


def _synth(args: argparse.Namespace) -> None:
    contract = load_contract("amex", "fct_daily_spend_by_category")
    rows = amex.generate(args.start, args.days, args.seed)
    path = write_parquet(contract, rows, args.out)
    print(f"wrote {len(rows)} rows to {path}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="insights")
    sub = parser.add_subparsers(dest="command", required=True)
    synth = sub.add_parser("synth", help="write synthetic contract marts as Parquet")
    synth.add_argument("--out", type=Path, default=Path("out/synthetic"))
    synth.add_argument("--start", type=date.fromisoformat, default=date(2026, 1, 1))
    synth.add_argument("--days", type=int, default=365)
    synth.add_argument("--seed", type=int, default=7)
    synth.set_defaults(func=_synth)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
