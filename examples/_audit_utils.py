"""Shared reporting utilities for the executable audit examples."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt

import numpy as np
import pandas as pd

from portfolio_engine import (
    annualized_volatility,
    cagr,
    calmar_ratio,
    load_yahoo_adjusted_close,
    load_yahoo_close,
    maximum_drawdown,
    sharpe_ratio,
    simple_returns,
    sortino_ratio,
)
from portfolio_engine.backtest_types import BacktestResult

START = "2005-01-01"
END = "2025-01-01"
INITIAL_VALUE = 10_000.0
PERIODS_PER_YEAR = 252.0


@dataclass(frozen=True, slots=True)
class Performance:
    """The common performance output requested by the project audit."""

    cagr: float
    volatility: float
    max_drawdown: float
    sharpe: float
    sortino: float
    calmar: float
    final_value: float


def load_adjusted_prices(tickers: tuple[str, ...]) -> pd.DataFrame:
    """Load and inner-align Yahoo adjusted closes without filling observations."""
    series = [load_yahoo_adjusted_close(ticker, START, END) for ticker in tickers]
    prices = pd.concat(series, axis=1, join="inner").dropna()
    if prices.empty:
        raise RuntimeError("Yahoo returned no common adjusted-price observations")
    return prices


def load_market_and_total_return_prices(
    tickers: tuple[str, ...],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load raw execution prices and adjusted returns on one common calendar."""
    market = pd.concat(
        [load_yahoo_close(ticker, START, END) for ticker in tickers],
        axis=1,
        join="inner",
    ).dropna()
    total_return = load_adjusted_prices(tickers)
    common_index = market.index.intersection(total_return.index)
    if common_index.empty:
        raise RuntimeError("Yahoo returned no common market/total-return observations")
    return market.loc[common_index], total_return.loc[common_index]


def performance(nav: pd.Series[float]) -> Performance:
    """Calculate engine metrics from a complete NAV series."""
    returns = simple_returns(nav).dropna()
    return Performance(
        cagr=cagr(nav),
        volatility=annualized_volatility(returns, PERIODS_PER_YEAR),
        max_drawdown=maximum_drawdown(returns),
        sharpe=sharpe_ratio(returns, PERIODS_PER_YEAR),
        sortino=sortino_ratio(returns, PERIODS_PER_YEAR),
        calmar=calmar_ratio(returns, PERIODS_PER_YEAR),
        final_value=float(nav.iloc[-1]),
    )


def reference_performance(nav: pd.Series[float]) -> Performance:
    """Independently calculate the same metrics with an initial-wealth anchor."""
    values = nav.to_numpy(dtype=float)
    returns = values[1:] / values[:-1] - 1.0
    elapsed_days = (nav.index[-1] - nav.index[0]).total_seconds() / 86_400.0
    geometric_return = (values[-1] / values[0]) ** (
        PERIODS_PER_YEAR / len(returns)
    ) - 1.0
    wealth = values / values[0]
    max_drawdown = float(np.min(wealth / np.maximum.accumulate(wealth) - 1.0))
    downside = float(np.sqrt(np.mean(np.minimum(returns, 0.0) ** 2)))
    return Performance(
        cagr=float((values[-1] / values[0]) ** (365.0 / elapsed_days) - 1.0),
        volatility=float(np.std(returns, ddof=1) * sqrt(PERIODS_PER_YEAR)),
        max_drawdown=max_drawdown,
        sharpe=float(
            np.mean(returns) / np.std(returns, ddof=1) * sqrt(PERIODS_PER_YEAR)
        ),
        sortino=float(np.mean(returns) / downside * sqrt(PERIODS_PER_YEAR)),
        calmar=float(geometric_return / abs(max_drawdown)),
        final_value=float(values[-1]),
    )


def print_performance(
    title: str, observed: Performance, reference: Performance
) -> None:
    """Print engine results alongside an independent numerical calculation."""
    print(title)
    print("-" * len(title))
    rows = (
        ("CAGR", observed.cagr, reference.cagr, True),
        ("Annualized volatility", observed.volatility, reference.volatility, True),
        ("Max Drawdown", observed.max_drawdown, reference.max_drawdown, True),
        ("Sharpe (rf=0)", observed.sharpe, reference.sharpe, False),
        ("Sortino (rf=0)", observed.sortino, reference.sortino, False),
        ("Calmar", observed.calmar, reference.calmar, False),
        ("Final portfolio value", observed.final_value, reference.final_value, False),
    )
    print(f"{'Metric':<27} {'Engine':>15} {'Reference':>15} {'Abs. diff':>12}")
    for label, engine_value, reference_value, percent in rows:
        if percent:
            engine_text = f"{engine_value:.2%}"
            reference_text = f"{reference_value:.2%}"
        elif label == "Final portfolio value":
            engine_text = f"${engine_value:,.2f}"
            reference_text = f"${reference_value:,.2f}"
        else:
            engine_text = f"{engine_value:.4f}"
            reference_text = f"{reference_value:.4f}"
        print(
            f"{label:<27} {engine_text:>15} {reference_text:>15} "
            f"{abs(engine_value - reference_value):>12.3g}"
        )


def turnover_by_execution(result: BacktestResult) -> pd.Series[float]:
    """Return one-way traded notional divided by same-date post-trade NAV."""
    notionals: dict[pd.Timestamp, float] = {}
    for executed in result.fills:
        notional = abs(executed.fill.order.quantity * executed.fill.execution_price)
        notionals[executed.timestamp] = (
            notionals.get(executed.timestamp, 0.0) + notional
        )
    return pd.Series(
        {
            timestamp: notional / float(result.nav.loc[timestamp])
            for timestamp, notional in notionals.items()
        },
        dtype=float,
        name="one_way_turnover",
    ).sort_index()


def print_data_assumptions(
    prices: pd.DataFrame, *, separate_execution_prices: bool = False
) -> None:
    """Print the market-data and cost assumptions used by every example."""
    print(
        f"Period: {prices.index[0].date()} to {prices.index[-1].date()} "
        f"({len(prices):,} common observations)"
    )
    if separate_execution_prices:
        print("Execution/marks: Yahoo raw Close; returns: separate adjusted Close")
        print("Total-return adjustment: distributions reinvested at the current close")
    else:
        print(
            "Data: Yahoo Finance auto-adjusted daily Close; inner-aligned; no filling"
        )
    print("Costs: zero transaction costs, slippage, taxes, and explicit fees")
    print("Risk-free rate: 0%; annualization: 252 observations; CAGR: 365 days")
