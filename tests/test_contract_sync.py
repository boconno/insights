"""Vendored contracts must match the domain repo, when a local checkout is available."""

import os
from pathlib import Path

import pytest
import yaml

from insights.contracts import CONTRACTS_DIR, load_contract

AMEX_DIR = Path(
    os.environ.get("AMEX_PIPELINE_DIR", Path(__file__).resolve().parents[2] / "amex-pipeline")
)
MARTS_YML = AMEX_DIR / "transform" / "models" / "marts" / "_marts__models.yml"
CATEGORIES = AMEX_DIR / "transform" / "seeds" / "spend_categories.csv"

needs_amex = pytest.mark.skipif(not MARTS_YML.is_file(), reason="no amex-pipeline checkout")


@needs_amex
def test_amex_daily_mart_matches_the_domain():
    models = {m["name"]: m for m in yaml.safe_load(MARTS_YML.read_text())["models"]}
    model = models["fct_daily_spend_by_category"]
    contract = load_contract("amex", "fct_daily_spend_by_category")
    assert model["config"]["contract"]["enforced"] is True
    assert model["meta"]["grain"] == list(contract.grain)
    domain_cols = [(c["name"], c["data_type"]) for c in model["columns"]]
    assert domain_cols == [(c.name, c.type) for c in contract.columns]


@needs_amex
def test_amex_categories_match_the_domain():
    vendored = (CONTRACTS_DIR / "amex" / "spend_categories.csv").read_text()
    assert vendored == CATEGORIES.read_text()


def test_every_column_has_a_known_sensitivity_tier():
    contract = load_contract("amex", "fct_daily_spend_by_category")
    assert {c.sensitivity for c in contract.columns} <= {"internal", "restricted"}


RADAR_DIR = Path(
    os.environ.get("RADAR_ACTIVITY_DIR", Path(__file__).resolve().parents[2] / "radar-activity")
)
RADAR_MARTS_YML = RADAR_DIR / "transform" / "models" / "marts" / "_marts__models.yml"


@pytest.mark.skipif(not RADAR_MARTS_YML.is_file(), reason="no radar-activity checkout")
def test_radar_hourly_mart_matches_the_domain():
    (model,) = yaml.safe_load(RADAR_MARTS_YML.read_text())["models"]
    contract = load_contract("radar", "fct_hourly_activity")
    assert model["name"] == contract.mart
    assert model["config"]["contract"]["enforced"] is True
    assert model["meta"]["grain"] == list(contract.grain)
    domain_cols = [(c["name"], c["data_type"], c["meta"]["sensitivity"]) for c in model["columns"]]
    assert domain_cols == [(c.name, c.type, c.sensitivity) for c in contract.columns]
