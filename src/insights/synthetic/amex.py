"""Synthetic `amex.fct_daily_spend_by_category`: dense, one row per day and spend category.

Purchases are drawn per category from a daily chance and a log-normal amount, with
weekend shifts and a few monthly bills; a small share of shopping is later refunded.
Amounts are kept in integer cents, so `net_spend = gross_spend - refunds` holds exactly.

`day_multiplier` lets a caller plant a known effect (for example higher spending after
poor-sleep days), so statistics code can be tested against an answer it should find.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from insights.contracts import load_reference


@dataclass(frozen=True)
class Profile:
    chance: float  # probability of at least one purchase on a weekday
    median: float  # median purchase, USD
    sigma: float = 0.5  # log-normal spread
    weekend: float = 1.0  # multiplier on chance at weekends
    refund: float = 0.0  # chance a purchase is refunded within the data
    bill_days: tuple[int, ...] = ()  # fixed days of month (replaces the daily chance)


PROFILES: dict[str, Profile] = {
    "groceries": Profile(0.30, 55, 0.6, weekend=1.8),
    "food_delivery": Profile(0.12, 32, 0.35, weekend=1.5),
    "restaurants": Profile(0.12, 48, 0.5, weekend=2.0),
    "fast_food": Profile(0.15, 13, 0.35),
    "coffee": Profile(0.45, 6, 0.25, weekend=0.6),
    "alcohol": Profile(0.06, 30, 0.5, weekend=2.5),
    "clothing": Profile(0.03, 70, 0.6, refund=0.15),
    "online_shopping": Profile(0.10, 35, 0.8, refund=0.08),
    "department_stores": Profile(0.04, 45, 0.6, weekend=1.6, refund=0.05),
    "electronics": Profile(0.008, 150, 0.8, refund=0.10),
    "convenience": Profile(0.10, 9, 0.4),
    "general_shopping": Profile(0.04, 28, 0.6),
    "rideshare": Profile(0.08, 22, 0.45, weekend=1.7),
    "gas": Profile(0.05, 45, 0.25),
    "transport_other": Profile(0.10, 6, 0.6),
    "travel": Profile(0.008, 300, 0.7, refund=0.05),
    "entertainment": Profile(0.04, 25, 0.6, weekend=1.8),
    "fitness": Profile(0.0, 60, 0.05, bill_days=(5,)),
    "health_medical": Profile(0.03, 25, 0.7),
    "personal_care": Profile(0.02, 45, 0.4),
    "home_utilities": Profile(0.0, 80, 0.15, bill_days=(1, 20)),
    "home_goods": Profile(0.03, 40, 0.8, weekend=1.8, refund=0.05),
    "pets": Profile(0.03, 35, 0.5),
    "subscriptions": Profile(0.0, 12, 0.4, bill_days=(3, 15, 27)),
    "services": Profile(0.02, 60, 0.7),
    "uncategorized": Profile(0.04, 20, 0.8),
}

DayMultiplier = Callable[[date], float]


def spend_categories() -> list[dict[str, str]]:
    """The domain's spend categories (`is_spend = true`) in the domain's order."""
    return [r for r in load_reference("amex", "spend_categories") if r["is_spend"] == "true"]


def _cents(rng: random.Random, profile: Profile, factor: float) -> int:
    amount = profile.median * factor * math.exp(rng.gauss(0.0, profile.sigma))
    return max(1, round(amount * 100))


def generate(
    start: date,
    days: int,
    seed: int,
    day_multiplier: DayMultiplier | None = None,
) -> list[tuple]:
    """Rows in contract column order; amounts in integer cents (cast on write)."""
    if days < 1:
        raise ValueError("days must be at least 1")
    rng = random.Random(seed)
    categories = spend_categories()
    missing = {c["category"] for c in categories} - PROFILES.keys()
    if missing:
        raise ValueError(f"no profile for categories: {sorted(missing)}")

    pending_refunds: dict[tuple[date, str], int] = {}
    rows: list[tuple] = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        weekend = day.isoweekday() >= 6
        mult = day_multiplier(day) if day_multiplier else 1.0
        for cat in categories:
            name, profile = cat["category"], PROFILES[cat["category"]]
            count = gross = 0
            if profile.bill_days:
                if day.day in profile.bill_days:
                    count, gross = 1, _cents(rng, profile, 1.0)
            else:
                chance = min(0.95, profile.chance * (profile.weekend if weekend else 1.0) * mult)
                while rng.random() < chance and count < 6:
                    count += 1
                    cents = _cents(rng, profile, 1.0)
                    gross += cents
                    if rng.random() < profile.refund:
                        when = day + timedelta(days=rng.randint(3, 21))
                        pending_refunds[(when, name)] = pending_refunds.get((when, name), 0) + cents
                    chance *= 0.35  # further purchases the same day are rarer
            refunds = pending_refunds.pop((day, name), 0)
            rows.append((day, name, cat["category_group"], count, gross, refunds, gross - refunds))
    return rows
