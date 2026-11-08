"""Materialization and point-in-time retrieval helpers for market features."""
from __future__ import annotations

from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

import pandas as pd

from portfolio_engine.analytics.market_features import (
    MARKET_FEATURE_VERSION,
    SP500_SOURCE,
    WORLD_SOURCE,
    calculate_market_feature_values,
)

if TYPE_CHECKING:
    from portfolio_engine.data.store import DataStore

_MACRO_SERIES = (
    "VIX", "VIX3M", "VIX9D", "VVIX", "EURUSD", "ESTR",
    "ECB_EUR_YC_2Y", "ECB_EUR_YC_10Y",
)


def materialize_market_features(
    store: DataStore, *, force: bool = False
) -> dict[str, object]:
    """Persist all currently calculable features from cached qualified inputs."""
    world = _daily_prices(store, WORLD_SOURCE, date(2000, 1, 1))
    sp500 = _daily_prices(store, SP500_SOURCE, date(1969, 1, 1))
    levels, availability = zip(*(_macro_series(store, key) for key in _MACRO_SERIES))
    macro_levels = dict(zip(_MACRO_SERIES, levels, strict=True))
    macro_availability = dict(zip(_MACRO_SERIES, availability, strict=True))
    if world.empty or sp500.empty or any(series.empty for series in macro_levels.values()):
        raise ValueError("Cannot materialize market features from incomplete cached inputs.")

    values = calculate_market_feature_values(
        world=world,
        sp500=sp500,
        macro_levels=macro_levels,
        macro_availability=macro_availability,
        computed_at=datetime.now(UTC),
    )
    latest = store.get_latest_market_feature_observation(MARKET_FEATURE_VERSION)
    if latest is not None and not force:
        values = values.loc[pd.to_datetime(values["observation_date"]).dt.date > latest]
    store.insert_market_feature_values(values)
    return {
        "calculation_version": MARKET_FEATURE_VERSION,
        "rows_written": len(values),
        "latest_observation": values["observation_date"].max() if not values.empty else latest,
    }


def load_market_feature_panel(
    store: DataStore,
    feature_keys: list[str],
    decision_times: pd.DatetimeIndex,
    *,
    calculation_version: str = MARKET_FEATURE_VERSION,
) -> pd.DataFrame:
    """Return last feature values available at each decision timestamp.

    It is intentionally an as-of join on ``available_at``; callers still make
    execution timing explicit in their backtest configuration.
    """
    if not feature_keys or decision_times.empty:
        return pd.DataFrame(index=decision_times)
    observations = store.get_market_feature_values(
        feature_keys=feature_keys, calculation_version=calculation_version
    )
    if observations.empty:
        return pd.DataFrame(index=decision_times, columns=feature_keys, dtype=float)
    decisions = pd.DataFrame(
        {"decision_time": pd.to_datetime(decision_times, utc=True).as_unit("us")}
    )
    panels: list[pd.Series] = []
    for key in feature_keys:
        history = observations.loc[observations["feature_key"] == key].copy()
        history["available_at"] = history["available_at"].dt.as_unit("us")
        history = history.sort_values("available_at")
        merged = pd.merge_asof(
            decisions.sort_values("decision_time"), history[["available_at", "value"]],
            left_on="decision_time", right_on="available_at", direction="backward",
        )
        panels.append(pd.Series(merged["value"].to_numpy(), index=decision_times, name=key))
    return pd.concat(panels, axis=1)


def _daily_prices(store: DataStore, symbol: str, start: date) -> pd.Series[float]:
    prices = store.get_prices(symbol, start=start)
    if not isinstance(prices, pd.Series):
        raise TypeError(f"Expected a price series for {symbol}.")
    prices.index = pd.to_datetime(prices.index, utc=True).normalize()
    return prices.groupby(level=0).last().sort_index()


def _macro_series(store: DataStore, series_id: str) -> tuple[pd.Series[float], pd.Series[datetime]]:
    frame = store.get_macro_series(series_id)
    if frame.empty:
        return pd.Series(dtype=float), pd.Series(dtype="datetime64[ns, UTC]")
    frame = frame.loc[:, ["observation_date", "publication_date", "value"]].copy()
    frame["observation_date"] = pd.to_datetime(frame["observation_date"], utc=True).dt.normalize()
    frame["publication_date"] = pd.to_datetime(frame["publication_date"], utc=True)
    frame["value"] = pd.to_numeric(frame["value"], errors="coerce")
    latest = frame.dropna(subset=["value"]).sort_values("publication_date").groupby("observation_date").last()
    return latest["value"].astype(float), latest["publication_date"]
