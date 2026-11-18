"""Checks for the supplied FactSet history conversion."""

from datetime import datetime

import pytest

from portfolio_engine.data.factset import normalize_rows


def _rows() -> list[tuple[object, ...]]:
    return [
        ("Price History: LQQ-FR",),
        (),
        ("Date", "Price", "CVol", "Open", "Low", "High", "NAV", "Total Return (Gross)"),
        (datetime(2024, 1, 6), 101.0, None, 100.0, 99.0, 102.0, None, 201.0),
        (datetime(2024, 1, 5), 100.0, 50, 99.0, 98.0, 101.0, 100.5, 200.0),
    ]


def test_preserves_price_return_and_weekend_without_filling() -> None:
    result = normalize_rows(_rows(), "LQQ-FR")
    assert [row["date"] for row in result] == ["2024-01-05", "2024-01-06"]
    assert result[0]["price"] == 100.0
    assert result[0]["total_return_gross"] == 200.0
    assert result[0]["nav"] == 100.5
    assert result[1]["weekend"] is True
    assert result[1]["volume"] is None


def test_rejects_duplicate_and_wrong_instrument() -> None:
    rows = _rows()
    with pytest.raises(ValueError, match="instrument header"):
        normalize_rows(rows, "DBPG-DE")
    with pytest.raises(ValueError, match="duplicate observation"):
        normalize_rows(rows + [rows[-1]], "LQQ-FR")


def test_rejects_invalid_prices() -> None:
    rows = _rows()
    rows[-1] = (datetime(2024, 1, 5), -1.0, 50, 99.0, 98.0, 101.0, 100.5, 200.0)
    with pytest.raises(ValueError, match="nonpositive Price"):
        normalize_rows(rows, "LQQ-FR")


def test_world_gross_index_is_not_used_as_a_market_price() -> None:
    rows = [
        ("Price History: MS139003",),
        (),
        ("Date", "Price", "Total Return (Gross, Unhedged)"),
        (datetime(2024, 1, 5), None, 250.0),
    ]
    result = normalize_rows(rows, "MS139003")
    assert result[0]["price"] is None
    assert result[0]["total_return_gross"] == 250.0
