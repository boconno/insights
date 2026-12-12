"""The metrics API's pipeline-monitor status: names, counts and times only."""

import json
import os
import stat
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from insights import status
from insights.status import (
    MissingExportError,
    StaleExportError,
    StatusFile,
    check_exports,
    self_check,
)

T0 = datetime(2026, 12, 12, 18, 0, tzinfo=UTC)
MONITOR_SRC = Path(__file__).resolve().parents[2] / "pipeline-monitor" / "src"
EXPORT = "amex/fct_daily_spend_by_category.parquet"


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, **kw):
        self.t += timedelta(**kw)


def fresh_export(root: Path, age: timedelta = timedelta(hours=1)) -> None:
    path = root / EXPORT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"PAR1")
    ts = (T0 - age).timestamp()
    os.utime(path, (ts, ts))


def read(directory: Path) -> dict:
    return json.loads((directory / "status.json").read_text())


def test_success_run_shape(tmp_path):
    fresh_export(tmp_path / "pq")
    clock = Clock()
    sf = StatusFile(tmp_path, now=clock)
    self_check(sf, lambda: 3, tmp_path / "pq", [EXPORT], now=clock)
    doc = read(tmp_path)
    assert set(doc) == {
        "schema_version",
        "pipeline",
        "updated_at",
        "expected_interval_hours",
        "runs",
    }
    assert doc["pipeline"] == "insights" and doc["expected_interval_hours"] == 1
    [run] = doc["runs"]
    assert run["status"] == "success" and run["rows_synced"] == 3
    assert run["failed_step"] is None and run["error_type"] is None
    assert stat.S_IMODE((tmp_path / "status.json").stat().st_mode) == 0o640


@pytest.mark.parametrize(
    ("setup", "step", "error"),
    [
        (lambda root: None, "freshness", "MissingExportError"),
        (lambda root: fresh_export(root, timedelta(hours=31)), "freshness", "StaleExportError"),
    ],
)
def test_export_problems_are_failures(tmp_path, setup, step, error):
    setup(tmp_path / "pq")
    sf = StatusFile(tmp_path, now=Clock())
    self_check(sf, lambda: 1, tmp_path / "pq", [EXPORT], now=Clock())
    [run] = read(tmp_path)["runs"]
    assert (run["status"], run["failed_step"], run["error_type"]) == ("failure", step, error)


def test_a_failing_query_reports_its_class_name_only(tmp_path):
    fresh_export(tmp_path / "pq")

    def boom():
        raise RuntimeError("net_spend was 1234.56 at a planted merchant")

    sf = StatusFile(tmp_path, now=Clock())
    self_check(sf, boom, tmp_path / "pq", [EXPORT], now=Clock())
    text = (tmp_path / "status.json").read_text()
    assert '"error_type": "RuntimeError"' in text and '"failed_step": "query"' in text
    assert "1234" not in text and "merchant" not in text


def test_runs_stay_newest_first_when_the_clock_goes_back(tmp_path):
    clock = Clock()
    sf = StatusFile(tmp_path, now=clock)
    sf.record(clock(), clock(), "success")
    clock.advance(hours=-5)  # after a reboot, before NTP
    sf.record(clock(), clock(), "success")
    runs = read(tmp_path)["runs"]
    assert runs[0]["started_at"] >= runs[1]["started_at"]
    assert runs[0]["finished_at"] >= runs[0]["started_at"]


def test_keeps_30_runs_and_closes_a_crashed_run(tmp_path):
    clock = Clock()
    sf = StatusFile(tmp_path, now=clock)
    for _ in range(35):
        clock.advance(hours=1)
        sf.record(clock(), clock(), "success")
    doc = read(tmp_path)
    assert len(doc["runs"]) == 30
    doc["runs"][0]["status"], doc["runs"][0]["finished_at"] = "running", None
    (tmp_path / "status.json").write_text(json.dumps(doc))
    assert StatusFile(tmp_path).runs[0]["status"] == "canceled"


def test_a_write_failure_never_raises(tmp_path):
    sf = StatusFile(tmp_path / "missing")
    sf.record(T0, T0, "success")  # logs a warning, no exception


def test_no_folder_no_file(tmp_path):
    StatusFile(None).record(T0, T0, "success")
    assert not list(tmp_path.iterdir())


def test_check_exports_accepts_fresh_files(tmp_path):
    fresh_export(tmp_path)
    check_exports(tmp_path, [EXPORT], T0)
    with pytest.raises(StaleExportError):
        check_exports(tmp_path, [EXPORT], T0 + timedelta(hours=40))
    with pytest.raises(MissingExportError):
        check_exports(tmp_path, ["radar/x.parquet"], T0)


def test_run_hourly_runs_until_stopped():
    stop, calls = threading.Event(), []

    def check():
        calls.append(1)
        if len(calls) == 3:
            stop.set()

    status.run_hourly(stop, check, interval_s=0.0)
    assert len(calls) == 3


def test_pipeline_monitor_accepts_the_file(tmp_path, monkeypatch):
    if not (MONITOR_SRC / "pipeline_monitor" / "contract.py").is_file():
        pytest.skip("no pipeline-monitor checkout")
    monkeypatch.syspath_prepend(str(MONITOR_SRC))
    from pipeline_monitor.contract import parse_status

    fresh_export(tmp_path / "pq")
    clock = Clock()
    sf = StatusFile(tmp_path, now=clock)
    self_check(sf, lambda: 2, tmp_path / "pq", [EXPORT], now=clock)
    clock.advance(hours=1)
    self_check(sf, lambda: 2, tmp_path / "nowhere", [EXPORT], now=clock)
    parsed = parse_status(
        json.loads((tmp_path / "status.json").read_text()), expected_name="insights"
    )
    assert len(parsed.runs) == 2
