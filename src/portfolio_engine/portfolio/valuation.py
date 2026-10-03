"""Time-series valuation for static portfolios."""

from __future__ import annotations

import numpy as np
import pandas as pd

from portfolio_engine.portfolio.state import Portfolio


def portfolio_nav_series(
    portfolio: Portfolio, prices: pd.DataFrame
) -> pd.Series[float]:
    """Value fixed holdings at every supplied timestamp.

    Prices must be complete, positive and finite. This function does not
    rebalance, forward-fill, or infer missing prices; it only values the
    holdings already present in ``portfolio``.
    """
    _validate_price_history(prices)
    symbols = [position.instrument.symbol for position in portfolio.positions]
    missing_symbols = set(symbols).difference(prices.columns)
    if missing_symbols:
        raise ValueError(f"price history is missing symbols: {sorted(missing_symbols)}")

    selected_prices = prices.loc[:, symbols]
    price_values = selected_prices.to_numpy(dtype=float)
    if not np.isfinite(price_values).all() or (price_values <= 0.0).any():
        raise ValueError("price history must contain only positive finite values")

    quantities = np.array([position.quantity for position in portfolio.positions])
    nav_values = price_values @ quantities + portfolio.cash
    return pd.Series(nav_values, index=prices.index, name="NAV", dtype=float)


def _validate_price_history(prices: pd.DataFrame) -> None:
    if not isinstance(prices, pd.DataFrame):
        raise TypeError("prices must be a pandas DataFrame")
    if not isinstance(prices.index, pd.DatetimeIndex):
        raise TypeError("prices must have a DatetimeIndex")
    if prices.index.empty:
        raise ValueError("prices must not be empty")
    if prices.index.hasnans:
        raise ValueError("prices index must not contain NaT")
    if prices.index.has_duplicates or not prices.index.is_monotonic_increasing:
        raise ValueError("prices index must be strictly increasing and unique")
    if prices.columns.has_duplicates:
        raise ValueError("prices columns must be unique")
