"""Contract tests for portfolio asset rows and long-only constraints."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from portfolio_engine.app.schemas import (
    BacktestRequest,
    BlackLittermanView,
    OptimizationLabRequest,
    OptimizationRequest,
    PortfolioAssetConfig,
)


def _assets(*rows: dict[str, object]) -> list[PortfolioAssetConfig]:
    return [PortfolioAssetConfig.model_validate(row) for row in rows]


def test_legacy_tickers_are_normalized_to_default_asset_rows() -> None:
    request = OptimizationRequest(tickers=[" spy ", "tlt"])

    assert request.tickers == ["SPY", "TLT"]
    assert request.assets == [
        PortfolioAssetConfig(ticker="SPY"),
        PortfolioAssetConfig(ticker="TLT"),
    ]


def test_asset_rows_define_canonical_universe_and_default_bounds() -> None:
    request = OptimizationRequest(
        assets=_assets(
            {"ticker": "spy", "min_weight": 0.2, "max_weight": 0.7},
            {"ticker": "tlt", "max_weight": 0.8},
            {"ticker": "cash"},
        )
    )

    assert request.tickers == ["SPY", "TLT", "CASH"]
    assert request.assets is not None
    assert request.assets[1].min_weight == 0.0
    assert request.assets[2].max_weight == 1.0


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (
            _assets({"ticker": "SPY"}, {"ticker": "spy"}),
            "tickers must be unique",
        ),
        (
            _assets({"ticker": "SPY"}, {"ticker": "CASH"}),
            "at least two distinct risky assets",
        ),
        (
            _assets(
                {"ticker": "SPY", "min_weight": 0.6},
                {"ticker": "TLT", "min_weight": 0.5},
            ),
            "minimum weights must not exceed one",
        ),
        (
            _assets(
                {"ticker": "SPY", "max_weight": 0.4},
                {"ticker": "TLT", "max_weight": 0.4},
            ),
            "maximum weights must reach at least one",
        ),
    ],
)
def test_universe_rejects_duplicate_or_infeasible_rows(
    rows: list[PortfolioAssetConfig], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        OptimizationRequest(assets=rows)


def test_asset_row_rejects_inverted_bounds_and_out_of_range_target() -> None:
    with pytest.raises(ValidationError, match="min_weight must not exceed"):
        PortfolioAssetConfig(ticker="SPY", min_weight=0.7, max_weight=0.2)
    with pytest.raises(ValidationError, match="target_weight must respect"):
        PortfolioAssetConfig(
            ticker="SPY", target_weight=0.8, min_weight=0.0, max_weight=0.5
        )


def test_manual_targets_must_be_complete_and_sum_to_one() -> None:
    with pytest.raises(ValidationError, match="provided for every asset"):
        BacktestRequest(
            assets=_assets(
                {"ticker": "SPY", "target_weight": 0.6},
                {"ticker": "TLT"},
            )
        )
    with pytest.raises(ValidationError, match="target weights must sum to one"):
        BacktestRequest(
            assets=_assets(
                {"ticker": "SPY", "target_weight": 0.6},
                {"ticker": "TLT", "target_weight": 0.3},
            )
        )


def test_manual_targets_become_backtest_custom_weights() -> None:
    request = BacktestRequest(
        assets=_assets(
            {
                "ticker": "SPY",
                "target_weight": 0.6,
                "min_weight": 0.2,
                "max_weight": 0.7,
            },
            {"ticker": "TLT", "target_weight": 0.4, "max_weight": 0.8},
        )
    )

    assert request.custom_weights == {"SPY": 0.6, "TLT": 0.4}


def test_legacy_custom_weights_must_respect_asset_bounds() -> None:
    with pytest.raises(ValidationError, match="respect asset weight bounds"):
        BacktestRequest(
            assets=_assets(
                {"ticker": "SPY", "min_weight": 0.5},
                {"ticker": "TLT"},
            ),
            custom_weights={"SPY": 0.4, "TLT": 0.6},
        )


def test_optimization_contract_rejects_manual_targets() -> None:
    rows = _assets(
        {"ticker": "SPY", "target_weight": 0.6},
        {"ticker": "TLT", "target_weight": 0.4},
    )
    with pytest.raises(ValidationError, match="not valid for an optimization request"):
        OptimizationRequest(assets=rows)
    with pytest.raises(ValidationError, match="not valid for an optimization lab"):
        OptimizationLabRequest(assets=rows)


def test_legacy_and_structured_universes_must_match() -> None:
    with pytest.raises(ValidationError, match="must describe the same universe"):
        OptimizationRequest(
            tickers=["SPY", "TLT"],
            assets=_assets({"ticker": "SPY"}, {"ticker": "GLD"}),
        )


def test_black_litterman_defaults_to_equal_risky_reference_weights() -> None:
    request = OptimizationRequest(
        strategy="maximum_sharpe",
        return_estimation="black_litterman",
        assets=_assets({"ticker": "SPY"}, {"ticker": "TLT"}, {"ticker": "CASH"}),
    )

    assert request.black_litterman_reference_weights == {"SPY": 0.5, "TLT": 0.5}


def test_black_litterman_rejects_cash_and_invalid_strategy() -> None:
    with pytest.raises(ValidationError, match="cannot include CASH"):
        BlackLittermanView(ticker="CASH", expected_excess_return=0.02, confidence=0.6)
    with pytest.raises(ValidationError, match="require maximum_sharpe"):
        OptimizationRequest(
            strategy="minimum_variance",
            return_estimation="black_litterman",
            tickers=["SPY", "TLT"],
        )
