"""The metrics API: one read-only door to the platform's data (ADR 005).

Requests name metrics, at most one dimension to split by, a grain and a date window; the
semantic layer writes the SQL. Responses are series of [time, key, value] points, the
same shape as pipeline-monitor's summary contract, so one renderer draws them all.

Errors name fields and error codes, never values or SQL. Request bodies and results are
never logged. Bind to 127.0.0.1 or a Unix socket only (see `insights serve`).
"""

from __future__ import annotations

import asyncio
import logging
import math
import threading
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from insights import status
from insights.api import catalog

log = logging.getLogger(__name__)

QUERY_TIMEOUT_S = 10.0
MAX_WINDOW_DAYS = 3 * 366


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metrics: list[str] = Field(min_length=1, max_length=catalog.MAX_METRICS)
    group_by: str | None = None
    grain: Literal["day", "week", "month"]
    start: date
    end: date
    filter: dict[str, list[str]] = Field(default_factory=dict)


class ApiError(Exception):
    def __init__(self, status: int, code: str, field: str | None = None):
        self.status, self.code, self.field = status, code, field


def _error(status: int, code: str, field: str | None = None) -> JSONResponse:
    body = {"error": code}
    if field:
        body["field"] = field
    return JSONResponse(status_code=status, content=body)


def _validate(q: Query) -> None:
    for name in q.metrics:
        if name not in catalog.METRICS:
            raise ApiError(400, "unknown_metric", "metrics")
    if len(set(q.metrics)) != len(q.metrics):
        raise ApiError(400, "duplicate_metric", "metrics")
    allowed = set.intersection(*(set(catalog.METRICS[m].dimensions) for m in q.metrics))
    if q.group_by is not None and q.group_by not in allowed:
        raise ApiError(400, "unknown_dimension", "group_by")
    if (q.group_by or q.filter) and len({catalog.METRICS[m].domain for m in q.metrics}) > 1:
        # One dimension can't split two sources; ask for each domain separately.
        raise ApiError(400, "mixed_domains", "metrics")
    if q.end < q.start:
        raise ApiError(400, "end_before_start", "end")
    if (q.end - q.start).days > MAX_WINDOW_DAYS:
        raise ApiError(400, "window_too_long", "end")
    for dim, values in q.filter.items():
        if dim not in allowed or catalog.DIMENSIONS[dim].keys is not None:
            raise ApiError(400, "unknown_filter", "filter")
        if not values or len(values) > catalog.MAX_FILTER_VALUES:
            raise ApiError(400, "bad_filter_values", "filter")
        if not all(catalog.KEY_RE.fullmatch(v) for v in values):
            raise ApiError(400, "bad_filter_values", "filter")


def _domain(q: Query) -> str:
    return catalog.METRICS[q.metrics[0]].domain


def _where(q: Query) -> list[str]:
    # Values are identifiers (checked above), so quoting them is safe.
    clauses = []
    for dim, values in sorted(q.filter.items()):
        semantic = catalog.DIMENSIONS[dim].semantic_name(_domain(q))
        listed = ", ".join(f"'{v}'" for v in sorted(set(values)))
        clauses.append(f"{{{{ Dimension('{semantic}') }}}} IN ({listed})")
    return clauses


def _key(dim: catalog.Dimension | None, value: object) -> str | None:
    if dim is None:
        return None
    key = dim.keys.get(value) if dim.keys is not None else value
    if not (isinstance(key, str) and catalog.KEY_RE.fullmatch(key)):
        return None
    return key


def _number(value: object) -> float | None:
    if value is None:
        return None
    number = float(value) if isinstance(value, Decimal | int | float) else None
    if number is None or not math.isfinite(number) or abs(number) > 1e9:
        return None
    return round(number, 4)


def _time(value: object) -> str | None:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return None


def run_query(metrics, q: Query) -> dict:
    """Validate, query the semantic layer, and shape the response."""
    _validate(q)
    dim = catalog.DIMENSIONS[q.group_by] if q.group_by else None
    time_col = f"metric_time__{q.grain}"
    semantic_dim = dim.semantic_name(_domain(q)) if dim else None
    group_by = [time_col] + ([semantic_dim] if semantic_dim else [])
    result = metrics.query(
        q.metrics,
        group_by=group_by,
        order_by=group_by,
        start=q.start,
        end=q.end,  # inclusive; MetricFlow widens the window to whole grain periods
        where=_where(q),
    )
    index = {name: i for i, name in enumerate(result.columns)}
    series = []
    for name in q.metrics:
        points = []
        for row in result.rows:
            t = _time(row[index[time_col]])
            key = _key(dim, row[index[semantic_dim]]) if dim else None
            value = _number(row[index[name]])
            if t is None or value is None or (dim is not None and key is None):
                continue  # no data for that bucket, or a value outside the contract
            points.append([t, key, value])
        if len(points) > catalog.MAX_POINTS:
            raise ApiError(400, "too_many_points", "grain")
        spec = catalog.METRICS[name]
        series.append({"name": name, "grain": q.grain, "unit": spec.unit, "points": points})
    return {
        "schema_version": catalog.SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "series": series,
    }


def describe(metrics) -> dict:
    labels = metrics.descriptions()
    return {
        "schema_version": catalog.SCHEMA_VERSION,
        "grains": list(catalog.GRAINS),
        "metrics": [
            {
                "name": spec.name,
                "domain": spec.domain,
                "unit": spec.unit,
                "label": labels.get(spec.name, {}).get("label"),
                "description": labels.get(spec.name, {}).get("description"),
                "dimensions": list(spec.dimensions),
                "additive": spec.additive,
            }
            for spec in catalog.METRICS.values()
        ],
    }


def _self_check_query(metrics) -> int:
    """A tiny query through the whole stack; returns how many points came back."""
    today = datetime.now(UTC).date()
    q = Query(metrics=["purchases"], grain="month", start=today.replace(day=1), end=today)
    body = run_query(metrics, q)
    return len(body["series"][0]["points"])


def create_app(metrics=None, on_shutdown=None) -> FastAPI:
    """The app. `metrics` is an insights.semantic.Metrics; loaded at startup if omitted.
    `on_shutdown` runs when the server stops (uvicorn re-raises SIGTERM after shutdown,
    so code after `uvicorn.run` may never run)."""
    state: dict = {"metrics": metrics}
    lock = threading.Lock()  # one query at a time: one DuckDB connection, small Pi

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if state["metrics"] is None:
            from insights.semantic import Metrics

            state["metrics"] = Metrics()
        catalog.check(state["metrics"].names())
        stop = threading.Event()
        monitor = None
        directory = status.status_dir()
        if directory is not None:
            status_file = status.StatusFile(directory)

            def check() -> None:
                with lock:
                    status.self_check(
                        status_file,
                        lambda: _self_check_query(state["metrics"]),
                        status.parquet_root(),
                        catalog.EXPORTS,
                    )

            monitor = threading.Thread(
                target=status.run_hourly, args=(stop, check), name="status", daemon=True
            )
            monitor.start()
        try:
            yield
        finally:
            stop.set()
            if monitor is not None:
                monitor.join(timeout=5)
            if on_shutdown is not None:
                on_shutdown()

    app = FastAPI(
        title="insights metrics API",
        version=str(catalog.SCHEMA_VERSION),
        docs_url=None,
        redoc_url=None,
        openapi_url="/v1/openapi.json",
        lifespan=lifespan,
    )

    @app.exception_handler(RequestValidationError)
    async def invalid(_request: Request, exc: RequestValidationError) -> JSONResponse:
        loc = exc.errors()[0].get("loc", ()) if exc.errors() else ()
        field = ".".join(str(p) for p in loc[1:] if not isinstance(p, int)) or None
        return _error(422, "invalid_request", field)

    @app.exception_handler(ApiError)
    async def api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return _error(exc.status, exc.code, exc.field)

    @app.exception_handler(Exception)
    async def unexpected(_request: Request, exc: Exception) -> JSONResponse:
        log.error("query failed (%s)", type(exc).__name__)
        return _error(500, "query_failed")

    def _locked(fn, *args):
        with lock:
            return fn(*args)

    @app.get("/v1/health")
    async def health() -> dict:
        return {"status": "ok", "schema_version": catalog.SCHEMA_VERSION}

    @app.get("/v1/metrics")
    async def list_metrics() -> dict:
        return describe(state["metrics"])

    @app.post("/v1/query")
    async def query(q: Query) -> dict:
        try:
            return await asyncio.wait_for(
                run_in_threadpool(_locked, run_query, state["metrics"], q), QUERY_TIMEOUT_S
            )
        except TimeoutError:
            raise ApiError(504, "query_timeout") from None

    return app
