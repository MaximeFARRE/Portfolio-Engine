"""Tests for tactical indicators and opportunistic deployment policies."""

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.capital.tactical import (
    DrawdownDipIndicator,
    TacticalDeploymentPolicy,
    TrendExtensionIndicator,
)


def test_trend_extension_indicator() -> None:
    dates = pd.date_range("2020-01-01", periods=250, freq="B")
    # Base price of 100, then surges to 150 (way above 50-day SMA)
    prices_val = np.full(250, 100.0)
    prices_val[-20:] = 150.0  # +50% surge
    prices = pd.Series(prices_val, index=dates)

    indicator = TrendExtensionIndicator(window=50, overheated_threshold=0.10, dip_threshold=-0.05)
    signals = indicator.compute_signal(prices)

    # Initial flat period should be neutral (0.0)
    assert signals.iloc[50] == 0.0

    # During +50% surge, signal must reach maximum overheated level (+1.0)
    assert signals.iloc[-1] == 1.0


def test_drawdown_dip_indicator() -> None:
    dates = pd.date_range("2020-01-01", periods=100, freq="B")
    prices_val = np.full(100, 100.0)
    # Peak at 100, then crash to 80 (-20% drawdown)
    prices_val[-10:] = 80.0
    prices = pd.Series(prices_val, index=dates)

    indicator = DrawdownDipIndicator(lookback_window=50, mild_dip_threshold=-0.05, deep_dip_threshold=-0.15)
    signals = indicator.compute_signal(prices)

    # Near peak: cautious
    assert signals.iloc[10] == 0.2
    # During deep crash (-20% <= -15%): maximum dip signal (-1.0)
    assert signals.iloc[-1] == -1.0


def test_tactical_deployment_policy_weight_adjustment() -> None:
    dates = pd.date_range("2020-01-01", periods=100, freq="B")
    prices = pd.Series(100.0, index=dates)

    indicator = TrendExtensionIndicator(window=20, overheated_threshold=0.10)
    policy = TacticalDeploymentPolicy(
        indicator=indicator,
        reference_asset="SPY",
        min_deployment_rate=0.25,
        max_deployment_rate=2.0,
        staging_asset="CASH",
    )

    targets = {"SPY": 0.50, "TLT": 0.50}

    # Case 1: Market neutral (multiplier = 1.0) -> unchanged weights
    adj_neutral = policy.adjust_target_weights(targets, multiplier=1.0)
    assert pytest.approx(adj_neutral["SPY"]) == 0.50
    assert pytest.approx(adj_neutral["TLT"]) == 0.50

    # Case 2: Market overheated (multiplier = 0.25) -> SPY cut down, surplus to CASH
    adj_hot = policy.adjust_target_weights(targets, multiplier=0.25)
    # SPY was 0.50, now 0.50 * 0.25 = 0.125
    assert pytest.approx(adj_hot["SPY"], abs=1e-3) == 0.125
    assert pytest.approx(adj_hot["CASH"], abs=1e-3) == 0.375
    assert pytest.approx(adj_hot["TLT"], abs=1e-3) == 0.50
    assert pytest.approx(sum(adj_hot.values())) == 1.0

    # Case 3: Market dip / crash (multiplier = 1.5) -> SPY boosted
    # Start with some CASH available: SPY 0.40, TLT 0.40, CASH 0.20
    targets_with_cash = {"SPY": 0.40, "TLT": 0.40, "CASH": 0.20}
    adj_dip = policy.adjust_target_weights(targets_with_cash, multiplier=1.5)
    # SPY boosted from 0.40 to 0.40 * 1.5 = 0.60, CASH reduced from 0.20 to 0.0
    assert pytest.approx(adj_dip["SPY"], abs=1e-3) == 0.60
    assert pytest.approx(adj_dip["CASH"], abs=1e-3) == 0.0
    assert pytest.approx(adj_dip["TLT"], abs=1e-3) == 0.40
    assert pytest.approx(sum(adj_dip.values())) == 1.0


def test_tactical_deployment_does_not_dilute_other_assets_when_cash_is_limited() -> None:
    indicator = TrendExtensionIndicator(window=20)
    policy = TacticalDeploymentPolicy(
        indicator=indicator,
        reference_asset="SPY",
        staging_asset="CASH",
    )
    # Available CASH is only 0.10, but SPY wants to expand from 0.40 to 0.80 (needs +0.40)
    targets = {"SPY": 0.40, "TLT": 0.50, "CASH": 0.10}
    adj = policy.adjust_target_weights(targets, multiplier=2.0)

    # Cash should be completely deployed (0.0)
    assert pytest.approx(adj["CASH"], abs=1e-4) == 0.0
    # SPY absorbs all available cash (0.40 + 0.10 = 0.50)
    assert pytest.approx(adj["SPY"], abs=1e-4) == 0.50
    # TLT is unmodulated and MUST NOT be diluted from its 0.50 allocation
    assert pytest.approx(adj["TLT"], abs=1e-4) == 0.50
    assert pytest.approx(sum(adj.values())) == 1.0



def test_tactical_backtest_rejects_short_allocation() -> None:
    from portfolio_engine.backtest.engine import run_backtest
    from portfolio_engine.core import Instrument
    from portfolio_engine.portfolio import Allocation

    dates = pd.date_range("2024-01-01", periods=3, freq="D")
    prices = pd.DataFrame({"SPY": [100.0, 101.0, 102.0]}, index=dates)
    signal = Allocation({Instrument("SPY", "USD"): -0.5}, cash_weight=1.5, allow_leverage=True)
    policy = TacticalDeploymentPolicy(TrendExtensionIndicator(window=5), "SPY")
    with pytest.raises(ValueError, match="do not support leverage"):
        run_backtest(prices, {dates[0]: signal}, 1000, tactical_policy=policy)
