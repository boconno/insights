"""Load the vendored domain contracts in contracts/ (see contracts/README.md)."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "contracts"


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    sensitivity: str


@dataclass(frozen=True)
class Contract:
    domain: str
    mart: str
    grain: tuple[str, ...]
    columns: tuple[Column, ...]

    @property
    def column_names(self) -> list[str]:
        return [c.name for c in self.columns]


def load_contract(domain: str, mart: str) -> Contract:
    doc = json.loads((CONTRACTS_DIR / domain / f"{mart}.json").read_text(encoding="utf-8"))
    return Contract(
        domain=doc["domain"],
        mart=doc["mart"],
        grain=tuple(doc["grain"]),
        columns=tuple(Column(**c) for c in doc["columns"]),
    )


def load_reference(domain: str, name: str) -> list[dict[str, str]]:
    with (CONTRACTS_DIR / domain / f"{name}.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))
