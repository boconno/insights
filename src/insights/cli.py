"""Command line: `insights synth` writes synthetic contract marts for development."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from insights.contracts import load_contract
from insights.synthetic import amex, radar
from insights.synthetic.write import write_parquet

# Each domain's synthetic generator, by contract (ADR 007).
GENERATORS = {
    ("amex", "fct_daily_spend_by_category"): amex.generate,
    ("radar", "fct_hourly_activity"): radar.generate,
}


def _synth(args: argparse.Namespace) -> None:
    for (domain, mart), generate in GENERATORS.items():
        contract = load_contract(domain, mart)
        rows = generate(args.start, args.days, args.seed)
        path = write_parquet(contract, rows, args.out)
        print(f"wrote {len(rows)} rows to {path}")


def _build(_args: argparse.Namespace) -> None:
    from insights import semantic, status
    from insights.api import catalog

    root = status.parquet_root()
    if root is not None:
        missing = [e for e in catalog.EXPORTS if not (root / e).is_file()]
        if missing:
            # On the Pi, systemd retries until the domains' first exports exist.
            raise SystemExit(f"waiting for exports: {', '.join(missing)}")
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


def bind_socket(path: Path):
    """A listening Unix socket at `path`, mode 0660, replacing a stale one."""
    import os
    import socket
    import stat

    if path.exists() or path.is_symlink():
        if not stat.S_ISSOCK(path.lstat().st_mode):
            raise SystemExit(f"refusing to replace {path}: not a socket")
        path.unlink()
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    old = os.umask(0o177)  # never world- or group-writable while it's being created
    try:
        sock.bind(str(path))
    finally:
        os.umask(old)
    os.chmod(path, 0o660)
    sock.listen(64)
    return sock


def _serve(args: argparse.Namespace) -> None:
    """Serve the metrics API on 127.0.0.1 or a Unix socket, never on another address."""
    import logging

    import uvicorn

    from insights.api.app import create_app

    # dbt and MetricFlow log generated SQL at debug level; keep them quiet in the server.
    for name in ("dbt", "metricflow", "dbt_metricflow"):
        logging.getLogger(name).setLevel(logging.WARNING)
    if args.socket:
        # uvicorn's own `uds` option makes the socket world-writable (0666), so bind it
        # here: owner and group may connect (the SSH tunnel's login is in the group).
        sock = bind_socket(args.socket)
        app = create_app(on_shutdown=lambda: args.socket.unlink(missing_ok=True))
        uvicorn.run(app, fd=sock.fileno(), log_level="info")
    else:
        uvicorn.run(create_app(), host="127.0.0.1", port=args.port, log_level="info")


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
    serve = sub.add_parser("serve", help="serve the read-only metrics API (127.0.0.1 only)")
    where = serve.add_mutually_exclusive_group()
    where.add_argument("--port", type=int, default=8765, help="TCP port on 127.0.0.1")
    where.add_argument("--socket", type=Path, help="Unix socket path instead of TCP")
    serve.set_defaults(func=_serve)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
