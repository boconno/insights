"""The semantic layer: build the dbt project and query its metrics (ADR 004).

This is the only module that talks to dbt and MetricFlow, so swapping the semantic
layer later touches one file. The metrics API (ADR 005) will call `Metrics.query`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

TRANSFORM_DIR = Path(__file__).resolve().parents[2] / "transform"


def build(project_dir: Path = TRANSFORM_DIR) -> None:
    """Run `dbt build` (views over the Parquet exports, contracts, time spine)."""
    from dbt.cli.main import dbtRunner

    result = dbtRunner().invoke(
        ["build", "--quiet", "--project-dir", str(project_dir), "--profiles-dir", str(project_dir)]
    )
    if not result.success:
        raise RuntimeError("dbt build failed") from result.exception


def _as_datetime(value: date | datetime | None) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    return datetime.combine(value, datetime.min.time())


@dataclass(frozen=True)
class Result:
    columns: list[str]
    rows: list[tuple]


class Metrics:
    """Metric catalogue and queries over the built project, on a read-only connection."""

    def __init__(self, project_dir: Path = TRANSFORM_DIR) -> None:
        from dbt_metricflow.cli.cli_configuration import CLIConfiguration

        # The profile's `serve` target opens the DuckDB file read-only. The target is read
        # when the profile is loaded, so it's set only for the duration of setup.
        previous = os.environ.get("INSIGHTS_DBT_TARGET")
        os.environ["INSIGHTS_DBT_TARGET"] = "serve"
        try:
            config = CLIConfiguration()
            config.setup(
                dbt_profiles_path=project_dir,
                dbt_project_path=project_dir,
                configure_file_logging=False,
            )
            self._engine = config.mf
            self._sql = config.sql_client
            self._engine.list_metrics()  # connect now, under the serve target
        finally:
            if previous is None:
                os.environ.pop("INSIGHTS_DBT_TARGET", None)
            else:
                os.environ["INSIGHTS_DBT_TARGET"] = previous

    def names(self) -> list[str]:
        return sorted(m.name for m in self._engine.list_metrics())

    def descriptions(self) -> dict[str, dict[str, str | None]]:
        return {
            m.name: {"label": m.label, "description": m.description}
            for m in self._engine.list_metrics(include_dimensions=False)
        }

    def query(
        self,
        metrics: list[str],
        group_by: list[str] | None = None,
        order_by: list[str] | None = None,
        limit: int | None = None,
        start: date | datetime | None = None,
        end: date | datetime | None = None,
        where: list[str] | None = None,
    ) -> Result:
        from metricflow.engine.metricflow_engine import MetricFlowQueryRequest

        request = MetricFlowQueryRequest.create(
            metric_names=metrics,
            group_by_names=group_by or [],
            order_by_names=order_by,
            limit=limit,
            time_constraint_start=_as_datetime(start),
            time_constraint_end=_as_datetime(end),
            where_constraints=where or None,
        )
        df = self._engine.query(request).result_df
        return Result(columns=list(df.column_names), rows=[tuple(r) for r in df.rows])
