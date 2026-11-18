"""Deterministic, next-observation execution backtesting."""

from __future__ import annotations

from collections.abc import Mapping
from math import isfinite
from typing import TYPE_CHECKING, cast

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from portfolio_engine.capital.schedule import CapitalFlowSchedule
    from portfolio_engine.capital.tactical import TacticalDeploymentPolicy

from portfolio_engine.backtest.execution import (
    ExecutionConfig,
    apply_financing,
    execute_orders,
)
from portfolio_engine.backtest.orders import orders_for_target
from portfolio_engine.backtest.types import BacktestResult, ExecutedFill
from portfolio_engine.portfolio.state import Allocation, Portfolio, Position


def _adapt_signal(
    signal: Allocation,
    current_date: pd.Timestamp,
    row_number: int,
    prices: pd.DataFrame,
    tactical_policy: TacticalDeploymentPolicy | None,
    capital_schedule: CapitalFlowSchedule | None,
) -> Allocation:
    if tactical_policy is None and (
        capital_schedule is None or capital_schedule.staged_entry is None
    ):
        return signal

    if signal.allow_leverage:
        raise ValueError("tactical or staged allocations do not support leverage or short positions")

    inst_by_sym = {inst.symbol: inst for inst in signal.weights}
    raw_weights = {inst.symbol: w for inst, w in signal.weights.items()}
    raw_weights["CASH"] = signal.cash_weight

    # 1. Staged entry transition if active
    if capital_schedule is not None and capital_schedule.staged_entry is not None:
        staged_df = capital_schedule.calculate_staged_weights(prices.index, raw_weights)
        raw_weights = staged_df.loc[current_date].to_dict()

    # 2. Tactical modulation if active
    if tactical_policy is not None and row_number > 0:
        # Strict No Look-Ahead Bias: uses prices strictly up to row_number - 1 (prior close)
        ref_asset = tactical_policy.reference_asset
        if ref_asset in prices.columns:
            historical_ref = prices[ref_asset].iloc[:row_number]
            multiplier_series = tactical_policy.deployment_multiplier(historical_ref)
            multiplier = float(multiplier_series.iloc[-1])
            raw_weights = tactical_policy.adjust_target_weights(raw_weights, multiplier)

    cash_w = float(raw_weights.pop("CASH", 0.0))
    adapted_weights = {
        inst_by_sym[sym]: float(w)
        for sym, w in raw_weights.items()
        if sym in inst_by_sym and w > 0.0
    }
    total_alloc = sum(adapted_weights.values()) + cash_w
    if total_alloc > 0.0:
        adapted_weights = {k: v / total_alloc for k, v in adapted_weights.items()}
        cash_w = 1.0 - sum(adapted_weights.values())

    return Allocation(
        weights=adapted_weights,
        cash_weight=cash_w,
        allow_leverage=signal.allow_leverage,
    )


def run_backtest(
    prices: pd.DataFrame,
    signals: Mapping[pd.Timestamp, Allocation],
    initial_cash: float,
    execution_config: ExecutionConfig | None = None,
    *,
    total_return_prices: pd.DataFrame | None = None,
    capital_schedule: CapitalFlowSchedule | None = None,
    tactical_policy: TacticalDeploymentPolicy | None = None,
    base_currency: str = "USD",
) -> BacktestResult:
    """Run a portfolio backtest using executable prices and optional total returns.

    A signal dated ``t`` is observed only after the price at ``t`` is known and
    is executed using the next supplied price row. Signals on the final price
    date are rejected because no valid execution observation exists.

    ``prices`` must contain observable executable/mark prices. When supplied,
    ``total_return_prices`` must have identical labels and represents a separate
    adjusted or total-return series. The difference between its period return
    and the executable-price return is reinvested into position quantities
    before next-observation execution. If omitted, the backtest is price-return
    only and no distributions or corporate-action return adjustments are made.
    """
    price_values = _validate_prices(prices)
    total_return_values = (
        price_values
        if total_return_prices is None
        else _validated_total_return_prices(total_return_prices, prices)
    )
    price_index = cast(pd.DatetimeIndex, prices.index)
    if not isfinite(initial_cash) or initial_cash <= 0.0:
        raise ValueError("initial_cash must be finite and strictly positive")
    _validate_signals(signals, price_index)
    config = execution_config or ExecutionConfig()

    if capital_schedule is not None:
        cash_flows = capital_schedule.generate_cash_flows(price_index)
        declared_initial = capital_schedule.total_initial_capital()
        if declared_initial > 0.0 and not np.isclose(
            declared_initial, initial_cash, rtol=0.0, atol=1e-9
        ):
            raise ValueError(
                "capital_schedule initial capital must match initial_cash"
            )
        # ``initial_cash`` is the engine's authoritative opening funding even
        # when the schedule only describes later savings contributions.
        if declared_initial == 0.0:
            cash_flows.iloc[0] += initial_cash
    else:
        cash_flows = pd.Series(0.0, index=price_index, dtype=float)
        cash_flows.iloc[0] = initial_cash

    portfolio = Portfolio(cash=initial_cash, base_currency=base_currency)
    nav_values: list[float] = []
    holding_rows: list[dict[str, float]] = []
    executed_fills: list[ExecutedFill] = []
    symbols = list(prices.columns)
    for row_number, timestamp in enumerate(prices.index):
        current_prices = _prices_at(symbols, price_values, row_number)
        if row_number > 0:
            if capital_schedule is not None:
                deposit = float(cash_flows.iloc[row_number])
                if deposit > 0.0:
                    portfolio = Portfolio(
                        positions=portfolio.positions,
                        cash=portfolio.cash + deposit,
                        base_currency=portfolio.base_currency,
                    )
            previous_prices = _prices_at(symbols, price_values, row_number - 1)
            elapsed_days = float(
                (price_index[row_number] - price_index[row_number - 1]).total_seconds()
                / 86_400.0
            )
            portfolio = apply_financing(
                portfolio, previous_prices, config, elapsed_days=elapsed_days
            )
            portfolio = _apply_total_return_adjustment(
                portfolio,
                symbols,
                price_values,
                total_return_values,
                row_number,
            )
            signal = signals.get(prices.index[row_number - 1])
            if signal is not None:
                effective_signal = _adapt_signal(
                    signal,
                    timestamp,
                    row_number,
                    prices,
                    tactical_policy,
                    capital_schedule,
                )
                orders = orders_for_target(portfolio, effective_signal, current_prices)
                portfolio, fills = execute_orders(
                    portfolio,
                    orders,
                    current_prices,
                    config,
                    allow_borrowing=effective_signal.allow_leverage,
                )
                executed_fills.extend(ExecutedFill(timestamp, fill) for fill in fills)

        nav_values.append(portfolio.value(current_prices))
        quantities = {
            position.instrument.symbol: position.quantity
            for position in portfolio.positions
        }
        holding_rows.append(
            {symbol: quantities.get(symbol, 0.0) for symbol in symbols}
            | {"CASH": portfolio.cash}
        )

    return BacktestResult(
        nav=pd.Series(nav_values, index=prices.index, name="NAV", dtype=float),
        holdings=pd.DataFrame(holding_rows, index=prices.index, dtype=float),
        fills=tuple(executed_fills),
        execution_config=config,
        cash_flows=cash_flows,
    )


def annualized_turnover(
    result: BacktestResult, periods_per_year: float = 252.0
) -> float:
    """Return one-way traded notional divided by mean NAV and annualized."""
    if not isfinite(periods_per_year) or periods_per_year <= 0.0:
        raise ValueError("periods_per_year must be finite and strictly positive")
    if result.nav.empty or not result.fills:
        return 0.0

    total_traded_notional = sum(
        abs(fill.fill.order.quantity * fill.fill.execution_price)
        for fill in result.fills
    )
    mean_nav = float(result.nav.mean())
    if not isfinite(mean_nav) or mean_nav <= 0.0:
        return 0.0
    years = max(len(result.nav) / periods_per_year, 0.1)
    return float((total_traded_notional / 2.0) / (mean_nav * years))


def total_transaction_cost(result: BacktestResult) -> float:
    """Return transaction fees paid across all executed fills."""
    return float(sum(fill.fill.transaction_cost for fill in result.fills))


def _validate_prices(prices: pd.DataFrame) -> np.ndarray:
    if not isinstance(prices, pd.DataFrame):
        raise TypeError("prices must be a pandas DataFrame")
    if not isinstance(prices.index, pd.DatetimeIndex):
        raise TypeError("prices must have a DatetimeIndex")
    if prices.index.empty or not len(prices.columns):
        raise ValueError("prices must have at least one timestamp and symbol")
    if (
        prices.index.hasnans
        or prices.index.has_duplicates
        or not prices.index.is_monotonic_increasing
    ):
        raise ValueError(
            "prices index must be strictly increasing, unique, and non-missing"
        )
    if prices.columns.has_duplicates or not all(
        isinstance(symbol, str) and symbol for symbol in prices.columns
    ):
        raise ValueError("prices columns must be unique non-empty symbols")
    try:
        values = prices.to_numpy(dtype=float)
    except (TypeError, ValueError) as error:
        raise ValueError("prices must be numeric") from error
    if not np.isfinite(values).all() or (values <= 0.0).any():
        raise ValueError("prices must be finite and strictly positive")
    return values


def _validated_total_return_prices(
    total_return_prices: pd.DataFrame, market_prices: pd.DataFrame
) -> np.ndarray:
    values = _validate_prices(total_return_prices)
    if not total_return_prices.index.equals(market_prices.index) or not (
        total_return_prices.columns.equals(market_prices.columns)
    ):
        raise ValueError(
            "total_return_prices must have the same index and columns as prices"
        )
    return values


def _apply_total_return_adjustment(
    portfolio: Portfolio,
    symbols: list[str],
    market_values: np.ndarray,
    total_return_values: np.ndarray,
    row_number: int,
) -> Portfolio:
    """Reinvest the return not explained by executable-price appreciation."""
    symbol_columns = {symbol: column for column, symbol in enumerate(symbols)}
    total_returns = (
        total_return_values[row_number] / total_return_values[row_number - 1]
    )
    market_returns = market_values[row_number] / market_values[row_number - 1]
    quantity_factors = total_returns / market_returns
    positions = tuple(
        Position(
            position.instrument,
            position.quantity
            * quantity_factors[symbol_columns[position.instrument.symbol]],
        )
        for position in portfolio.positions
    )
    return Portfolio(positions, portfolio.cash, portfolio.base_currency)


def _validate_signals(
    signals: Mapping[pd.Timestamp, Allocation], price_index: pd.DatetimeIndex
) -> None:
    for timestamp, allocation in signals.items():
        if not isinstance(timestamp, pd.Timestamp):
            raise TypeError("signal timestamps must be pandas Timestamps")
        if not isinstance(allocation, Allocation):
            raise TypeError("signals must contain Allocation values")
        if timestamp not in price_index:
            raise ValueError("signal timestamps must be in the price index")
        if timestamp == price_index[-1]:
            raise ValueError("signals on the final price date cannot be executed")


def _prices_at(
    symbols: list[str], values: np.ndarray, row_number: int
) -> dict[str, float]:
    return {
        symbol: float(values[row_number, column])
        for column, symbol in enumerate(symbols)
    }
