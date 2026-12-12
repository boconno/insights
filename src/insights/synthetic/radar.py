"""Synthetic `radar.fct_hourly_activity`: one row per recorded hour, counts only.

A living-room radar: someone is usually in the room in the morning and evening, more
during the day at weekends, and rarely overnight. About 40,000 frames an hour (90 ms
frames); a few hours are missing, as when the recorder restarts or the radar freezes.

Local time is America/New_York, the same zone the domain's dbt var uses, so hours on the
night the clocks change behave as they do on the Pi (two UTC hours share 1 AM local).

`hour_multiplier` lets a caller plant a known effect (for example more time in the room
on evenings after poor sleep), so statistics code can be tested against a known answer.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo("America/New_York")
FRAMES_PER_HOUR = 40_000
MISSING_HOURS = 0.01  # share of hours with no recording

# Typical share of the hour someone is in the room, by local hour (weekdays).
WEEKDAY = [2, 1, 1, 1, 1, 2, 10, 45, 35, 8, 5, 5, 10, 8, 5, 6, 12, 40, 70, 80, 85, 75, 45, 10]
WEEKEND = [5, 2, 1, 1, 1, 1, 3, 15, 45, 55, 50, 45, 40, 45, 50, 55, 50, 55, 65, 80, 85, 80, 55, 20]


def generate(
    start: date,
    days: int,
    seed: int = 7,
    hour_multiplier: Callable[[datetime], float] | None = None,
) -> list[tuple]:
    """Rows in contract column order. `hour_multiplier(local_start)` scales presence."""
    rng = random.Random(seed)
    first = datetime(start.year, start.month, start.day, tzinfo=LOCAL).astimezone(UTC)
    rows = []
    for h in range(days * 24):
        utc = first + timedelta(hours=h)
        local = utc.astimezone(LOCAL)
        if rng.random() < MISSING_HOURS:
            continue
        typical = (WEEKEND if local.weekday() >= 5 else WEEKDAY)[local.hour] / 100
        if hour_multiplier is not None:
            typical *= hour_multiplier(local)
        share = min(1.0, max(0.0, rng.gauss(typical, 0.08)))
        frames = FRAMES_PER_HOUR - rng.randint(0, 400)
        lab = frames - rng.randint(0, 50)
        presence = lab - rng.randint(0, 20)
        present = round(presence * share)
        people = 1.0 + (0.6 if local.weekday() >= 5 and rng.random() < 0.4 else 0.0)
        targets = round(present * people + (lab - present) * rng.uniform(0.0, 0.05))
        rows.append(
            (
                utc.replace(tzinfo=None),
                local.replace(tzinfo=None),
                local.date(),
                local.hour,
                frames,
                lab,
                presence,
                present,
                targets,
                rng.randint(0, 5),
            )
        )
    return rows
