"""Verification tests for Lot 6 FDE fundamental & factor benchmark inventory audit."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pandas as pd

LOT6_DIR = Path(__file__).parents[1] / "docs/recherche/secteurs/lot6"
if str(LOT6_DIR) not in sys.path:
    sys.path.insert(0, str(LOT6_DIR))

from audit_lot6 import run_lot6  # noqa: E402


def test_lot6_audit_outputs_are_complete_and_consistent(tmp_path: Path):
    """Running Lot 6 audit produces all expected CSV/JSON artifacts with validated factor benchmarks."""
    run_lot6(tmp_path)

    meta = json.loads((tmp_path / "meta.json").read_text())
    assert meta["total_providers"] >= 30
    assert meta["total_series"] >= 1000
    assert meta["lot7_fundamental_feasible_now"] is False
    assert meta["factor_benchmarks_ready_for_lot10"] >= 35

    gaps = pd.read_csv(tmp_path / "fundamental_gaps_audit.csv")
    assert len(gaps) == 7
    assert "DISPONIBLE_COMPLET" in set(gaps["status"])
    assert "ABSENT" in set(gaps["status"])

    factors = pd.read_csv(tmp_path / "available_factor_benchmarks.csv")
    sids = set(factors["series_id"])
    for required in (
        "MSCI_USA_VALUE_NET_USD",
        "MSCI_USA_GROWTH_NET_USD",
        "MSCI_USA_QUALITY_NET_USD",
        "MSCI_USA_MIN_VOL_NET_USD",
        "MSCI_USA_MOMENTUM_NET_USD",
        "MSCI_EUROPE_VALUE_NET_EUR",
        "MSCI_EUROPE_GROWTH_NET_EUR",
        "MSCI_EUROPE_QUALITY_NET_EUR",
        "MSCI_EUROPE_MIN_VOL_NET_EUR",
        "MSCI_EUROPE_MOMENTUM_NET_EUR",
        "FRENCH_US_HML",
        "FRENCH_EUROPE_HML",
        "AQR_QMJ_USA",
        "AQR_QMJ_EUROPE",
    ):
        assert required in sids
