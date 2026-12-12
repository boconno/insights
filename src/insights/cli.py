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


def _build(_args: argparse.Namespace) -> None:
    from insights import semantic

    semantic.build()
    print("built the semantic layer")


def _query(args: argparse.Namespace) -> None:
    from insights.semantic import Metrics

    result = Metrics().query(
        args.metrics, group_by=args.group_by, order_by=args.group_by, limit=args.limit
    )
    print("\t".join(result.columns))
    for row in result.rows:
        print("\t".join("" if v is None else str(v) for v in row))


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="insights")
    sub = parser.add_subparsers(dest="command", required=True)
    synth = sub.add_parser("synth", help="write synthetic contract marts as Parquet")
    synth.add_argument("--out", type=Path, default=Path("out/synthetic"))
    synth.add_argument("--start", type=date.fromisoformat, default=date(2026, 1, 1))
    synth.add_argument("--days", type=int, default=365)
    synth.add_argument("--seed", type=int, default=7)
    synth.set_defaults(func=_synth)
    build = sub.add_parser("build", help="build the dbt project over the Parquet exports")
    build.set_defaults(func=_build)
    query = sub.add_parser("query", help="query metrics through the semantic layer")
    query.add_argument("--metrics", type=_csv, required=True, help="comma-separated")
    query.add_argument("--group-by", type=_csv, default=[], help="e.g. metric_time__month")
    query.add_argument("--limit", type=int)
    query.set_defaults(func=_query)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
