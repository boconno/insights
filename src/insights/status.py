"""pipeline-monitor status for the always-on metrics API (pipeline-monitor's
docs/status-contract.md).

Each hour counts as one run: a small self-check query through the semantic layer, and a
freshness check on the domains' Parquet exports. The file holds names, counts and times
only (the run's start and end, success or failure, the failing step and an error class
name, and how many points the self-check returned). Never values.

Written only when INSIGHTS_STATUS_DIR is set (on the Pi: /var/lib/pipeline-status/insights).
Errors are logged by type and never raised: a broken status folder must not stop the API.
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1
PIPELINE = "insights"
EXPECTED_INTERVAL_HOURS = 1
MAX_RUNS = 30
FILE_NAME = "status.json"
STATUS_DIR_ENV = "INSIGHTS_STATUS_DIR"
PARQUET_ROOT_ENV = "INSIGHTS_PARQUET_ROOT"
# The domains export once a day; a file older than this means a missed run upstream.
STALE_AFTER = timedelta(hours=30)

Now = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso(t: datetime) -> str:
    return t.astimezone(UTC).isoformat(timespec="seconds")


class StaleExportError(Exception):
    """A domain's Parquet export is older than STALE_AFTER."""


class MissingExportError(Exception):
    """An expected Parquet export doesn't exist."""


def check_exports(root: Path, expected: list[str], now: datetime) -> None:
    """Raise if any expected `<domain>/<mart>.parquet` is missing or stale."""
    for relative in expected:
        path = root / relative
        try:
            modified = datetime.fromtimestamp(path.stat().st_mtime, UTC)
        except FileNotFoundError:
            raise MissingExportError from None
        if now - modified > STALE_AFTER:
            raise StaleExportError


class StatusFile:
    """Keeps the last MAX_RUNS runs (newest first) and rewrites the file on each change."""

    def __init__(self, directory: Path | None, now: Now = utc_now):
        self.directory = directory
        self.now = now
        self.runs: list[dict[str, Any]] = []
        if directory is not None:
            self._load()

    def _load(self) -> None:
        """Keep earlier runs across restarts. A run left 'running' by a crash is closed."""
        try:
            doc = json.loads((self.directory / FILE_NAME).read_text())
            runs = [r for r in doc["runs"] if isinstance(r, dict)][:MAX_RUNS]
        except FileNotFoundError:
            return
        except Exception as e:
            log.warning("ignoring the previous status file (%s)", type(e).__name__)
            return
        for run in runs:
            if run.get("status") == "running":
                run["status"] = "canceled"
                run["finished_at"] = doc.get("updated_at") or run["started_at"]
        self.runs = runs

    def record(
        self,
        started_at: datetime,
        finished_at: datetime,
        status: str,
        points: int = 0,
        failed_step: str | None = None,
        error_type: str | None = None,
    ) -> None:
        # The contract needs runs newest first. The Pi has no battery-backed clock, so right
        # after boot the time can be behind the last run: never start before it.
        start = iso(started_at)
        if self.runs and start < self.runs[0]["started_at"]:
            start = self.runs[0]["started_at"]
        self.runs.insert(
            0,
            {
                "started_at": start,
                "finished_at": max(iso(finished_at), start),
                "status": status,
                "trigger": "schedule",
                "failed_step": failed_step,
                "error_type": error_type,
                "rows_synced": points,
            },
        )
        del self.runs[MAX_RUNS:]
        self.write()

    def document(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "pipeline": PIPELINE,
            "updated_at": iso(self.now()),
            "expected_interval_hours": EXPECTED_INTERVAL_HOURS,
            "runs": self.runs,
        }

    def write(self) -> None:
        if self.directory is None:
            return
        try:
            write_atomic(self.directory, json.dumps(self.document(), indent=2) + "\n")
        except Exception as e:
            log.warning("couldn't write the pipeline-monitor status file (%s)", type(e).__name__)


def write_atomic(directory: Path, text: str) -> None:
    """Temp file in the same folder, mode 0640, fsync, then rename over status.json."""
    tmp = directory / (FILE_NAME + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o640)
    try:
        os.fchmod(fd, 0o640)  # the service runs with UMask=0077
        view = memoryview(text.encode())
        while view:
            view = view[os.write(fd, view) :]
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, directory / FILE_NAME)


def self_check(
    status: StatusFile,
    query: Callable[[], int],
    parquet_root: Path | None,
    expected: list[str],
    now: Now = utc_now,
) -> None:
    """One run: freshness of the exports, then a tiny query. Never raises."""
    started = now()
    step = "freshness"
    try:
        if parquet_root is not None:
            check_exports(parquet_root, expected, started)
        step = "query"
        points = query()
    except Exception as e:  # noqa: BLE001 - reported by class name, never raised
        status.record(started, now(), "failure", failed_step=step, error_type=type(e).__name__)
        return
    status.record(started, now(), "success", points=points)


def run_hourly(stop, check: Callable[[], None], interval_s: float = 3600.0) -> None:
    """Call `check` now and then every interval until `stop` (a threading.Event) is set."""
    while not stop.is_set():
        started = time.monotonic()
        check()
        stop.wait(max(0.0, interval_s - (time.monotonic() - started)))


def status_dir() -> Path | None:
    value = os.environ.get(STATUS_DIR_ENV)
    return Path(value) if value else None


def parquet_root() -> Path | None:
    value = os.environ.get(PARQUET_ROOT_ENV)
    return Path(value) if value else None
