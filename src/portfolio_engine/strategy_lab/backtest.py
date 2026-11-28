"""Daily long-only portfolio simulations using BT and Financial Data Engine."""

from dataclasses import dataclass
from typing import Mapping

import bt
import numpy as np
import pandas as pd
from scipy.optimize import brentq

from portfolio_engine import data


@dataclass
class BacktestResult:
    """Simulation histories and assumptions; NAV and cash are in base currency."""

    nav: pd.Series
    cash: pd.Series
    weights: pd.DataFrame
    positions: pd.DataFrame
    transactions: pd.DataFrame
    exposure: pd.Series | None
    benchmark: pd.Series | None
    metadata: dict


class _StatPrices(pd.Series):
    def calc_perf_stats(self):
        # Analytics owns the conventions. BT still runs its execution and accounting.
        return {}


class _ExecutionBacktest(bt.Backtest):
    """Use the BT 1.4 execution loop without its FFN report."""

    def _compute_stat_prices(self):
        return _StatPrices(self.strategy.prices)


class _RebalanceAfterFees(bt.Algo):
    """Size trades for net target weights; BT executes and books the trades."""

    def __init__(self, fee_rate: float):
        super().__init__()
        self.fee_rate = fee_rate

    def __call__(self, target):
        weights = target.temp["weights"]
        prices = target.universe.loc[target.now, weights.index]
        current = pd.Series({name: target.children[name].value if name in target.children else 0.0
                             for name in weights.index})
        before = target.value
        def balance(after):
            return after + self.fee_rate * (weights * after - current).abs().sum() - before

        after = brentq(balance, 0.0, before) if self.fee_rate else before
        quantities = (weights * after - current) / prices
        # Sell first, so the strategy never relies on borrowing to fund a buy.
        for name, quantity in quantities.sort_values().items():
            if abs(quantity * prices[name]) > before * 1e-12:
                target.transact(float(quantity), child=name)
        return True


def _weights(values: Mapping[str, float], assets: list[str]) -> dict[str, float]:
    if set(values) - set(assets):
        raise ValueError("Unknown asset in target weights")
    result = {name: float(values.get(name, 0.0)) for name in assets}
    if any(not np.isfinite(x) or x < 0 for x in result.values()) or sum(result.values()) > 1 + 1e-10:
        raise ValueError("Weights must be finite, non-negative and sum to at most one")
    return result


def _simulate(
    prices: pd.DataFrame,
    initial_weights: Mapping[str, float],
    *,
    decisions: Mapping[str, Mapping[str, float]] | None = None,
    rebalance: str | None = None,
    fee_rate: float = 0.0,
    initial_cash: float = 1_000_000.0,
    leverage: Mapping[str, float] | None = None,
    benchmark: pd.Series | None = None,
) -> BacktestResult:
    """Run the engine on validated levels; synthetic frames are reserved for tests."""
    data.validate_levels(prices)
    prices = prices.astype(float)
    if not np.isfinite(initial_cash) or initial_cash <= 0 or not np.isfinite(fee_rate) or not 0 <= fee_rate < 1:
        raise ValueError("Invalid initial cash or fee rate")
    if rebalance not in (None, "monthly", "quarterly", "yearly"):
        raise ValueError("Unsupported rebalance frequency")
    assets = list(prices.columns)
    initial = _weights(initial_weights, assets)
    if leverage is not None and set(leverage) != set(assets):
        raise ValueError("Supply an exposure factor for every asset")
    leverages = None if leverage is None else {name: float(value) for name, value in leverage.items()}
    if leverages is not None and any(not np.isfinite(x) or x < 0 for x in leverages.values()):
        raise ValueError("Leverage must be finite and non-negative")

    # Initial allocation is known before the first observation. Decisions made
    # at a close can execute only at the next observation.
    targets = {prices.index[0]: initial}
    if rebalance:
        periods = prices.index.to_period({"monthly": "M", "quarterly": "Q", "yearly": "Y"}[rebalance])
        for i in range(len(prices) - 1):
            if periods[i] != periods[i + 1]:
                targets[prices.index[i + 1]] = initial
    for day, allocation in (decisions or {}).items():
        decision = pd.Timestamp(day)
        if decision.tz is not None or decision not in prices.index:
            raise ValueError("Decision date must be an observed, timezone-naive session")
        position = prices.index.searchsorted(decision, side="right")
        if position >= len(prices):
            raise ValueError("Decision has no subsequent execution session")
        execution = prices.index[position]
        if execution in targets:
            raise ValueError("Multiple decisions target the same execution date")
        targets[execution] = _weights(allocation, assets)
    target_frame = pd.DataFrame.from_dict(targets, orient="index", columns=assets).sort_index()
    strategy = bt.Strategy("portfolio", [bt.algos.WeighTarget(target_frame), _RebalanceAfterFees(fee_rate)])
    test = _ExecutionBacktest(strategy, prices, initial_capital=initial_cash, integer_positions=False,
                       commissions=lambda quantity, price: abs(quantity * price) * fee_rate,
                       progress_bar=False)
    test.run()
    nav = test.strategy.values.reindex(prices.index).rename("nav")
    cash = test.strategy.cash.reindex(prices.index).rename("cash")
    if (cash < -initial_cash * 1e-8).any():
        raise ValueError("BT produced negative cash; target weights and costs are infeasible")
    weights = test.security_weights.reindex(index=prices.index, columns=assets, fill_value=0).fillna(0)
    positions = test.positions.reindex(index=prices.index, columns=assets, fill_value=0).fillna(0)
    if (positions != 0).any().any():
        trades = test.strategy.get_transactions().copy()
    else:
        trades = pd.DataFrame(columns=["price", "quantity"], index=pd.MultiIndex.from_arrays([[], []], names=["Date", "Security"]))
    trades["commission"] = trades["price"].abs() * trades["quantity"].abs() * fee_rate
    if benchmark is not None:
        benchmark = benchmark.reindex(prices.index).astype(float)
        if not np.isfinite(benchmark.to_numpy()).all() or (benchmark <= 0).any():
            raise ValueError("Benchmark must have a finite positive level on every session")
        benchmark = (benchmark / benchmark.iloc[0] * initial_cash).rename("benchmark")
    exposure = None if leverages is None else weights.mul(pd.Series(leverages), axis=1).sum(axis=1).rename("exposure")
    return BacktestResult(nav, cash, weights, positions, trades, exposure,
                          benchmark, {"fee_rate": fee_rate, "initial_cash": initial_cash,
                                      "leverage": leverages, "execution": "next observed close after decision",
                                      "initial_allocation": "first close; determined before the sample",
                                      "initial_weights": initial, "decisions": dict(decisions or {}),
                                      "rebalance": rebalance})


def run_backtest(
    initial_weights: Mapping[str, float],
    start: str,
    end: str,
    *,
    currency: str,
    benchmark: str | None = None,
    decisions: Mapping[str, Mapping[str, float]] | None = None,
    rebalance: str | None = None,
    fee_rate: float = 0.0,
    initial_cash: float = 1_000_000.0,
    leverage: Mapping[str, float] | None = None,
    allow_index_proxy: bool = False,
    strategy: Mapping | None = None,
    availability: str | None = None,
    warmup_start: str | None = None,
    expected_sessions: list[str] | None = None,
    calendar_policy: str = "strict",
    _inputs: data.MarketInputs | None = None,
) -> BacktestResult:
    """Read Data Engine levels and simulate; dates are inclusive ISO dates.

    Explicitly permit index proxies for descriptive research only. Prices must
    share one currency, be total-return levels and have matching sessions.
    """
    history_start = start if warmup_start is None else warmup_start
    if pd.Timestamp(history_start) > pd.Timestamp(start):
        raise ValueError("Warmup must start on or before the simulation start")
    inputs = _inputs or data.load_market_inputs(initial_weights, history_start, end, currency,
                                               benchmark, allow_index_proxy, expected_sessions, calendar_policy)
    levels = inputs.window(start, end)
    metadata = inputs.series
    asset_levels = levels.loc[:, list(initial_weights)]
    benchmark_levels = levels[benchmark] if benchmark else None
    effective_initial = _weights(initial_weights, list(initial_weights))
    if decisions is not None and availability != "assumed_next_session":
        raise ValueError("Manual decisions require availability='assumed_next_session'; verify their inputs independently")
    if strategy is not None:
        from portfolio_engine.strategy_lab.strategies import PASSIVE, generate_targets

        if decisions is not None or rebalance is not None:
            raise ValueError("A strategy cannot be combined with manual decisions or rebalance")
        spec = dict(strategy)
        name = spec.pop("name")
        if name not in PASSIVE and availability != "assumed_next_session":
            raise ValueError("Active strategies require availability='assumed_next_session'; current data is not point-in-time")
        if name == "leveraged_rotation":
            assets = list(initial_weights)
            if len(assets) != 2 or leverage != {assets[0]: 1, assets[1]: 2}:
                raise ValueError("Rotation requires explicit x1 and x2 exposure factors")
            for asset, factor in zip(assets, (1, 2)):
                info = metadata[asset]
                details = info.get("metadata") or {}
                if (info.get("kind") != "market" or details.get("instrument_type") != "etf"
                        or details.get("leverage_factor") != factor
                        or (factor == 2 and details.get("leverage_reset") != "daily")):
                    raise ValueError(f"ETF identity, leverage and daily reset must be verified in Data Engine metadata: {asset}")
        if name == "equal_weight":
            effective_initial = {asset: 1 / len(initial_weights) for asset in initial_weights}
        if name not in PASSIVE:
            effective_initial = dict.fromkeys(initial_weights, 0.0)
        history = inputs.window(history_start, end).loc[:, list(initial_weights)]
        decisions = generate_targets(history, name, initial_weights, exposure_factors=leverage,
                                     decision_start=levels.index[0], **spec)
        if name not in PASSIVE and not decisions:
            raise ValueError("Insufficient warmup for any executable strategy decision")
    result = _simulate(asset_levels, effective_initial, decisions=decisions, rebalance=rebalance,
                       fee_rate=fee_rate, initial_cash=initial_cash, leverage=leverage,
                       benchmark=benchmark_levels)
    result.metadata.update(inputs.provenance(start, end, history_start=history_start))
    result.metadata.update({"start": start, "end": end, "currency": currency, "benchmark": benchmark,
                            "strategy": dict(strategy) if strategy else None, "availability": availability,
                            "warning": "Historical availability and revisions are unverified; index proxies are not tradable."})
    return result
