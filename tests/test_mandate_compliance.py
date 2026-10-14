"""Tests for Portfolio Mandate, UCITS Compliance and Drift Analytics."""

from __future__ import annotations

import pytest

from portfolio_engine.portfolio.mandate import (
    ComplianceSeverity,
    MandateRules,
    UcitsMode,
    check_mandate_compliance,
    check_ucits_compliance,
    compute_portfolio_drift,
)


def test_ucits_etf_cis_compliance_pass() -> None:
    # 5 ETFs at 19% + 5% Cash = 100%
    weights = {
        "SPY": 0.19,
        "QQQ": 0.19,
        "VGK": 0.19,
        "BND": 0.19,
        "GLD": 0.19,
        "CASH": 0.05,
    }
    results = check_ucits_compliance(weights, mode=UcitsMode.ETF_CIS)
    assert len(results) == 1
    assert results[0].passed is True
    assert results[0].rule_name == "UCITS_ETF_20_PERCENT_CAP"


def test_ucits_etf_cis_compliance_breach() -> None:
    # SPY at 25% (> 20% limit)
    weights = {
        "SPY": 0.25,
        "QQQ": 0.15,
        "VGK": 0.20,
        "BND": 0.20,
        "GLD": 0.15,
        "CASH": 0.05,
    }
    results = check_ucits_compliance(weights, mode=UcitsMode.ETF_CIS)
    assert len(results) == 1
    assert results[0].passed is False
    assert results[0].severity == ComplianceSeverity.BREACH
    assert "SPY" in results[0].affected_symbols
    assert results[0].current_value == pytest.approx(0.25)


def test_ucits_5_10_40_single_issuer_breach() -> None:
    # AAPL at 12% (> 10% limit)
    weights = {
        "AAPL": 0.12,
        "MSFT": 0.08,
        "AMZN": 0.08,
        "GOOGL": 0.08,
        "NVDA": 0.04,
        "CASH": 0.60,
    }
    results = check_ucits_compliance(weights, mode=UcitsMode.STANDARD_5_10_40)
    single_res = next(r for r in results if r.rule_name == "UCITS_5_10_40_SINGLE_ISSUER_10PCT")
    assert single_res.passed is False
    assert "AAPL" in single_res.affected_symbols


def test_ucits_5_10_40_aggregate_breach() -> None:
    # 5 stocks at 9% = 45% (> 40% aggregate limit for positions between 5% and 10%)
    weights = {
        "AAPL": 0.09,
        "MSFT": 0.09,
        "AMZN": 0.09,
        "GOOGL": 0.09,
        "NVDA": 0.09,
        "META": 0.04,
        "TSLA": 0.04,
        "CASH": 0.47,
    }
    results = check_ucits_compliance(weights, mode=UcitsMode.STANDARD_5_10_40)
    agg_res = next(r for r in results if r.rule_name == "UCITS_5_10_40_AGGREGATE_40PCT")
    assert agg_res.passed is False
    assert agg_res.current_value == pytest.approx(0.45)
    assert len(agg_res.affected_symbols) == 5


def test_ucits_5_10_40_pass() -> None:
    # 4 stocks at 9% = 36% (<= 40%), rest <= 5%
    weights = {
        "AAPL": 0.09,
        "MSFT": 0.09,
        "AMZN": 0.09,
        "GOOGL": 0.09,
        "NVDA": 0.04,
        "META": 0.04,
        "TSLA": 0.04,
        "CASH": 0.52,
    }
    results = check_ucits_compliance(weights, mode=UcitsMode.STANDARD_5_10_40)
    assert all(r.passed for r in results)


def test_full_mandate_compliance() -> None:
    rules = MandateRules(
        ucits_mode=UcitsMode.ETF_CIS,
        min_cash_pct=0.03,
        max_cash_pct=0.15,
        max_equity_pct=0.60,
        min_equity_pct=0.40,
    )
    asset_classes = {
        "SPY": "equity",
        "VGK": "equity",
        "BND": "fixed_income",
        "IEF": "fixed_income",
        "AGG": "fixed_income",
        "CASH": "cash",
    }

    # Case 1: Compliant (all ETFs <= 20%, equity 40%, cash 5%)
    valid_weights = {
        "SPY": 0.20,
        "VGK": 0.20,
        "BND": 0.20,
        "IEF": 0.20,
        "AGG": 0.15,
        "CASH": 0.05,
    }
    rep_ok = check_mandate_compliance(valid_weights, rules, asset_classes)
    assert rep_ok.is_compliant is True
    assert rep_ok.has_warnings is False
    assert "CONFORME" in rep_ok.summary

    # Case 2: Excess equity (70% > 60%) + Low cash (1% < 3%)
    invalid_weights = {
        "SPY": 0.40,  # also breaches ETF 20% cap!
        "VGK": 0.30,  # also breaches ETF 20% cap!
        "BND": 0.29,
        "CASH": 0.01,
    }
    rep_bad = check_mandate_compliance(invalid_weights, rules, asset_classes)
    assert rep_bad.is_compliant is False
    assert rep_bad.has_warnings is True  # low cash is warning
    assert len(rep_bad.breaches) >= 2  # ETF 20% cap + max equity


def test_compute_portfolio_drift() -> None:
    target = {
        "SPY": 0.40,
        "BND": 0.40,
        "GLD": 0.15,
        "CASH": 0.05,
    }
    # Market moved: SPY went up to 46% (+6% drift > 3%), BND fell to 34% (-6% drift)
    current = {
        "SPY": 0.46,
        "BND": 0.34,
        "GLD": 0.15,
        "CASH": 0.05,
    }
    drifts = compute_portfolio_drift(current, target, tolerance_pct=0.03)

    spy_drift = next(d for d in drifts if d.symbol == "SPY")
    assert spy_drift.is_exceeded is True
    assert spy_drift.rebalance_direction == "SELL"
    assert spy_drift.drift_pct == pytest.approx(0.06)

    bnd_drift = next(d for d in drifts if d.symbol == "BND")
    assert bnd_drift.is_exceeded is True
    assert bnd_drift.rebalance_direction == "BUY"
    assert bnd_drift.drift_pct == pytest.approx(-0.06)

    gld_drift = next(d for d in drifts if d.symbol == "GLD")
    assert gld_drift.is_exceeded is False
    assert gld_drift.rebalance_direction == "HOLD"
