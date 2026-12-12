"""What the API serves: an explicit allowlist over the semantic layer (ADR 005, 008).

A metric or dimension exists in the API only if it's listed here, and every listed one
must exist in the semantic layer (checked at startup). Dimensions are built only from
`internal` columns; nothing restricted is ever listed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

SCHEMA_VERSION = 1
GRAINS = ("day", "week", "month")
UNITS = ("usd", "count", "percent")
KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")  # same rule as pipeline-monitor's keys
MAX_METRICS = 4
MAX_FILTER_VALUES = 50
MAX_POINTS = 5000  # per series, as in pipeline-monitor's summary contract


@dataclass(frozen=True)
class Dimension:
    """A dimension the API offers, under one name across domains (is_weekend means the
    same for spending and activity), mapped to each domain's semantic-layer name."""

    name: str
    semantic_names: dict[str, str]  # domain -> MetricFlow dimension name
    # How a value becomes a series key (an identifier). None: the value is already one.
    keys: dict[object, str] | None = None

    def semantic_name(self, domain: str) -> str:
        return self.semantic_names[domain]


@dataclass(frozen=True)
class MetricSpec:
    name: str
    domain: str
    unit: str
    dimensions: tuple[str, ...] = field(default_factory=tuple)
    # False for ratios (shares, averages): their points can't be added up or stacked,
    # and a whole period's value needs a query at that grain.
    additive: bool = True


DIMENSIONS = {
    d.name: d
    for d in (
        Dimension("category", {"amex": "spend__category"}),
        Dimension("category_group", {"amex": "spend__category_group"}),
        Dimension(
            "is_weekend",
            {"amex": "spend__is_weekend", "radar": "activity__is_weekend"},
            {True: "weekend", False: "weekday"},
        ),
        Dimension("part_of_day", {"radar": "activity__part_of_day"}),
    )
}

_SPEND_DIMS = ("category", "category_group", "is_weekend")
_ACTIVITY_DIMS = ("part_of_day", "is_weekend")

METRICS = {
    m.name: m
    for m in (
        MetricSpec("net_spend", "amex", "usd", _SPEND_DIMS),
        MetricSpec("gross_spend", "amex", "usd", _SPEND_DIMS),
        MetricSpec("refunds", "amex", "usd", _SPEND_DIMS),
        MetricSpec("purchases", "amex", "count", _SPEND_DIMS),
        MetricSpec("avg_purchase", "amex", "usd", _SPEND_DIMS, additive=False),
        MetricSpec("presence_share", "radar", "percent", _ACTIVITY_DIMS, additive=False),
        MetricSpec("people_tracked", "radar", "count", _ACTIVITY_DIMS, additive=False),
        MetricSpec("hours_recorded", "radar", "count", _ACTIVITY_DIMS),
    )
}


# The Parquet exports the API depends on (relative to INSIGHTS_PARQUET_ROOT), checked
# for freshness by the hourly self-check.
EXPORTS = [
    "amex/fct_daily_spend_by_category.parquet",
    "radar/fct_hourly_activity.parquet",
]


def check(semantic_metric_names: list[str]) -> None:
    """Fail fast if the allowlist names something the semantic layer doesn't have."""
    missing = sorted(set(METRICS) - set(semantic_metric_names))
    if missing:
        raise RuntimeError(f"metrics missing from the semantic layer: {missing}")
    for spec in METRICS.values():
        assert spec.unit in UNITS, spec.name
        assert set(spec.dimensions) <= set(DIMENSIONS), spec.name
        for d in spec.dimensions:
            assert spec.domain in DIMENSIONS[d].semantic_names, (spec.name, d)
