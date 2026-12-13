"""Small independent checks for the research calendar."""

from pathlib import Path
from runpy import run_path

import pandas as pd
import pytest

audit = run_path(
    str(Path(__file__).parents[1] / "docs/recherche/secteurs/lot1/audit.py")
)
schedule = audit["schedule"]


def test_closed_day_excluded_and_incomplete_month_ignored():
    days = pd.to_datetime(
        ["2001-12-28", "2001-12-31", "2002-01-01", "2002-01-02", "2002-01-03"]
    )
    result = schedule(days, days.delete(2))
    assert len(result) == 1
    row = result.iloc[0]
    assert str(row.cutoff) == "2001-12-28"
    assert str(row.decision) == "2001-12-31"
    assert str(row.execution) == "2002-01-02"
    assert row.quarterly


def test_missing_month_is_not_a_valid_next_session():
    days = pd.to_datetime(["2020-01-30", "2020-01-31", "2020-03-02"])
    with pytest.raises(ValueError, match="month"):
        schedule(days, days)


def test_reject_wrong_return_variant(monkeypatch):
    from types import SimpleNamespace
    from portfolio_engine import data

    def fake_inputs(assets, start, end, currency, **options):
        assert len(assets) == 10 and not any("REAL_ESTATE" in s for s in assets)
        assert options["benchmark"] == "MSCI_EUROPE_NET_EUR"
        assert options["calendar_policy"] == "intersection"
        return SimpleNamespace(
            series={
                assets[0]: {
                    "provider": "msci",
                    "currency": "EUR",
                    "adjustment": "price return",
                }
            }
        )

    monkeypatch.setattr(data, "load_market_inputs", fake_inputs)
    with pytest.raises(ValueError, match="Unexpected series definition"):
        audit["panel"]("EU")
