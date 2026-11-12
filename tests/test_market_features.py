from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from portfolio_engine.analytics.market_features import calculate_market_feature_values
from portfolio_engine.analytics.market_feature_store import (
    MARKET_FEATURE_VERSION,
    load_market_feature_panel,
    materialize_market_features,
)
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import MacroPoint, MarketBar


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
        key: pd.Series(dates + pd.to_timedelta("16:15:00"), index=dates)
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
    assert values["calculation_version"].eq("market_features_v2").all()
    vix = values.loc[values["feature_key"] == "vix"].iloc[-1]
    assert vix["available_at"].hour == 16
    assert vix["available_at"].minute == 15
    assert values["value"].notna().all()


def test_feature_store_materializes_and_loads_only_available_values() -> None:
    store = DataStore(":memory:")
    dates = pd.date_range("2020-01-01", periods=800, freq="B", tz="UTC")
    bars: list[MarketBar] = []
    points: list[MacroPoint] = []
    macro_names = {
        "VIX": 20.0, "VIX3M": 22.0, "VIX9D": 18.0, "VVIX": 100.0,
        "EURUSD": 1.10, "ESTR": 2.0, "ECB_EUR_YC_2Y": 2.2,
        "ECB_EUR_YC_10Y": 3.0,
    }
    for position, timestamp in enumerate(dates):
        bars.extend([
            MarketBar("MSCI:990100:NETR", timestamp.to_pydatetime(), 100 + position, 100 + position, 100 + position, 100 + position, 0.0, "test"),
            MarketBar("^GSPC", timestamp.to_pydatetime(), 200 + position, 200 + position, 200 + position, 200 + position, 0.0, "test"),
        ])
        for name, base in macro_names.items():
            points.append(
                MacroPoint(
                    name, timestamp.date(), timestamp.to_pydatetime() + timedelta(hours=16), base + position * 0.001, "test"
                )
            )
    store.insert_market_bars(bars)
    store.insert_macro_series(points)

    first = materialize_market_features(store)
    second = materialize_market_features(store)
    panel = load_market_feature_panel(
        store,
        ["return_252d", "vix"],
        pd.DatetimeIndex([dates[-1] + timedelta(hours=12), dates[-1] + timedelta(days=1)]),
    )

    assert first["rows_written"] > 0
    assert second["rows_written"] == 0
    assert store.get_latest_market_feature_observation(MARKET_FEATURE_VERSION) == dates[-1].date()
    assert panel.iloc[0]["vix"] == pytest.approx(20.0 + 798 * 0.001)
    assert panel.iloc[1]["vix"] == pytest.approx(20.0 + 799 * 0.001)
    assert panel["return_252d"].notna().all()
