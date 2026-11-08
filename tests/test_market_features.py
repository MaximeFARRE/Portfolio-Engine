from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd

from portfolio_engine.analytics.market_features import calculate_market_feature_values


def test_market_features_keep_source_availability_and_include_all_families() -> None:
    dates = pd.date_range("2020-01-01", periods=800, freq="B", tz="UTC")
    world = pd.Series(range(100, 900), index=dates, dtype=float)
    sp500 = pd.Series(range(200, 1_000), index=dates, dtype=float)
    macro_levels = {
        "VIX": pd.Series(20.0, index=dates),
        "VIX3M": pd.Series(22.0, index=dates),
        "VIX9D": pd.Series(18.0, index=dates),
        "VVIX": pd.Series(100.0, index=dates),
        "EURUSD": pd.Series(1.10, index=dates),
        "ESTR": pd.Series(2.0, index=dates),
        "ECB_EUR_YC_2Y": pd.Series(2.2, index=dates),
        "ECB_EUR_YC_10Y": pd.Series(3.0, index=dates),
    }
    macro_availability = {
        key: pd.Series(dates + pd.Timedelta(hours=16, minutes=15), index=dates)
        for key in macro_levels
    }

    values = calculate_market_feature_values(
        world=world,
        sp500=sp500,
        macro_levels=macro_levels,
        macro_availability=macro_availability,
        computed_at=datetime(2024, 1, 1, tzinfo=UTC),
    )

    assert {"return_252d", "vix_to_sp500_rv20", "estr_level"} <= set(
        values["feature_key"]
    )
    assert values["calculation_version"].eq("market_features_v1").all()
    vix = values.loc[values["feature_key"] == "vix"].iloc[-1]
    assert vix["available_at"].hour == 16
    assert vix["available_at"].minute == 15
    assert values["value"].notna().all()
