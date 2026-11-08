"""Tests for descriptive market-monitor zone classifications."""

from portfolio_engine.analytics.market_zones import classify_market_zone


def test_vix_zones_match_the_macro_monitor_boundaries() -> None:
    assert classify_market_zone("vix", 14.99).id == "complacency"  # type: ignore[union-attr]
    assert classify_market_zone("vix", 15.0).id == "normal"  # type: ignore[union-attr]
    assert classify_market_zone("vix", 20.0).id == "tension"  # type: ignore[union-attr]
    assert classify_market_zone("vix", 30.0).id == "extreme_stress"  # type: ignore[union-attr]


def test_world_trend_and_drawdown_zones_are_descriptive() -> None:
    assert classify_market_zone("distance_sma_200d", -0.11).id == "far_below"  # type: ignore[union-attr]
    assert classify_market_zone("distance_sma_200d", 0.05).id == "above"  # type: ignore[union-attr]
    assert classify_market_zone("drawdown_252d", -0.20).id == "material"  # type: ignore[union-attr]
    assert classify_market_zone("drawdown_252d", -0.02).id == "near_high"  # type: ignore[union-attr]


def test_zone_classifier_leaves_unqualified_metrics_unlabeled() -> None:
    assert classify_market_zone("estr_level", 3.0) is None
    assert classify_market_zone("return_252d", 0.15) is None
    assert classify_market_zone("vix", None) is None
