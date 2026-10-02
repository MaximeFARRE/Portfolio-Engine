"""Tests for portfolio NAV time-series valuation."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.instruments import Instrument
from portfolio_engine.portfolio import Allocation, Portfolio, Position, rebalance
from portfolio_engine.valuation import portfolio_nav_series


def _spy_total_return_prices() -> pd.DataFrame:
    return pd.DataFrame(
        {"SPY": [100.0, 102.5, 97.375, 110.0]},
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]),
    )


def test_golden_one_hundred_percent_spy_reproduces_total_return_series() -> None:
    prices = _spy_total_return_prices()
    spy = Instrument("SPY")
    initial_cash = 1_000.0
    portfolio = rebalance(
        Portfolio(cash=initial_cash),
        Allocation({spy: 1.0}),
        {"SPY": 100.0},
    )

    nav = portfolio_nav_series(portfolio, prices)
    expected = initial_cash * prices["SPY"] / prices["SPY"].iloc[0]

    assert np.allclose(nav.to_numpy(), expected.to_numpy(), rtol=1e-12, atol=1e-12)


def test_nav_series_values_fixed_positions_and_cash() -> None:
    prices = pd.DataFrame(
        {"SPY": [100.0, 120.0], "AGG": [50.0, 55.0]},
        index=pd.to_datetime(["2024-01-02", "2024-01-03"]),
    )
    portfolio = Portfolio(
        positions=(Position(Instrument("SPY"), 1.0), Position(Instrument("AGG"), 2.0)),
        cash=25.0,
    )

    assert portfolio_nav_series(portfolio, prices).tolist() == pytest.approx(
        [225.0, 255.0]
    )


@pytest.mark.parametrize("invalid_price", [math.nan, math.inf, 0.0, -1.0])
def test_nav_series_rejects_missing_or_invalid_held_price(invalid_price: float) -> None:
    prices = _spy_total_return_prices()
    prices.loc[prices.index[1], "SPY"] = invalid_price
    portfolio = Portfolio(positions=(Position(Instrument("SPY"), 1.0),))

    with pytest.raises(ValueError, match="positive finite"):
        portfolio_nav_series(portfolio, prices)


def test_nav_series_rejects_missing_symbol_and_invalid_calendar() -> None:
    portfolio = Portfolio(positions=(Position(Instrument("SPY"), 1.0),))

    with pytest.raises(ValueError, match="missing symbols"):
        portfolio_nav_series(
            portfolio, pd.DataFrame(index=pd.date_range("2024-01-02", periods=2))
        )
    with pytest.raises(ValueError, match="increasing"):
        portfolio_nav_series(
            portfolio,
            pd.DataFrame(
                {"SPY": [100.0, 101.0]},
                index=pd.to_datetime(["2024-01-03", "2024-01-02"]),
            ),
        )
