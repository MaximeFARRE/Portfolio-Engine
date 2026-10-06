"""Integration tests for systematic composite strategies and backtests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.backtest.engine import run_backtest
from portfolio_engine.backtest.execution import ExecutionConfig
from portfolio_engine.strategies.composite import SystematicStrategy
from portfolio_engine.strategies.definition import (
    AllocationSpec,
    RegimeSpec,
    SignalSpec,
    StrategyDefinition,
    VolatilityTargetSpec,
    compile_strategy,
    validate_strategy_definition,
)


@pytest.fixture
def multi_asset_prices() -> pd.DataFrame:
    """Generate 2 years of daily price data for 3 assets."""
    np.random.seed(42)
    dates = pd.date_range(start="2023-01-01", periods=500, freq="B")
    # AAPL steady up, TLT volatile down, GLD steady up
    ret_a = np.random.normal(0.0008, 0.01, 500)
    ret_b = np.random.normal(-0.0005, 0.015, 500)
    ret_c = np.random.normal(0.0004, 0.008, 500)

    p_a = 100.0 * np.exp(np.cumsum(ret_a))
    p_b = 100.0 * np.exp(np.cumsum(ret_b))
    p_c = 100.0 * np.exp(np.cumsum(ret_c))

    return pd.DataFrame({"AAPL": p_a, "TLT": p_b, "GLD": p_c}, index=dates)


def test_systematic_strategy_signal_and_vol_targeting(
    multi_asset_prices: pd.DataFrame,
) -> None:
    """Test SystematicStrategy with trend filter and volatility targeting."""
    strat = SystematicStrategy(
        name="Trend_Vol_Target_ERC",
        method="equal_risk_contribution",
        lookback_periods=60,
        signal_type="sma_trend",
        signal_parameters={"lookback": 50},
        target_volatility=0.08,
        volatility_lookback=21,
    )

    rebalance_dates = pd.date_range(start="2023-06-01", end="2024-12-01", freq="MS")
    signals = strat.generate_signals(multi_asset_prices, rebalance_dates)

    assert len(signals) > 0
    for _dt, alloc in signals.items():
        w_dict = alloc.weights
        # Total weights must be <= 1.0
        tot = sum(w_dict.values())
        assert tot <= 1.0 + 1e-6


def test_systematic_strategy_backtest_execution(
    multi_asset_prices: pd.DataFrame,
) -> None:
    """Test running a realistic backtest on a SystematicStrategy."""
    strat = SystematicStrategy(
        name="Momentum_HRP_Strategy",
        method="hierarchical_risk_parity",
        lookback_periods=60,
        signal_type="cross_sectional_momentum",
        signal_parameters={"lookback": 60, "skip_recent": 5, "top_k": 2},
        target_volatility=0.10,
    )

    cfg = ExecutionConfig(
        transaction_cost_rate=0.0005,
        slippage_rate=0.0002,
    )

    rebalance_dates = pd.date_range(start="2023-06-01", end="2024-11-01", freq="MS")
    signals = strat.generate_signals(multi_asset_prices, rebalance_dates)

    res = run_backtest(
        prices=multi_asset_prices,
        signals=signals,
        initial_cash=100_000.0,
        execution_config=cfg,
    )

    assert res is not None
    assert len(res.nav) > 0
    final_nav = float(res.nav.iloc[-1])
    assert final_nav > 0.0


def test_declarative_systematic_strategy_compilation() -> None:
    """Test compiling StrategyDefinition with signals and volatility targeting."""
    definition = StrategyDefinition(
        name="Multi_Overlay_Strat",
        universe=["AAPL", "MSFT", "GLD"],
        allocation=AllocationSpec(type="erc", lookback_periods=63),
        signals=SignalSpec(
            type="sma_trend",
            parameters={"lookback": 100},
        ),
        volatility_target=VolatilityTargetSpec(
            target_volatility=0.12,
            lookback_periods=21,
            max_leverage=1.0,
        ),
        regime=RegimeSpec(
            type="drawdown_filter",
            parameters={"drawdown_threshold": -0.15},
            deleveraging_factor=0.50,
        ),
    )

    valid, errors = validate_strategy_definition(definition)
    assert valid is True
    assert len(errors) == 0

    compiled = compile_strategy(definition)
    assert isinstance(compiled, SystematicStrategy)
    assert compiled.signal_type == "sma_trend"
    assert compiled.target_volatility == 0.12
    assert compiled.regime_type == "drawdown_filter"
