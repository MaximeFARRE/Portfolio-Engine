"""Point-in-time historical features used by the market monitor and research."""
from __future__ import annotations
from datetime import UTC, datetime
import pandas as pd
from portfolio_engine.analytics.bce_market_indicators import calculate_bce_market_indicators
from portfolio_engine.analytics.price_indicators import calculate_price_indicators
from portfolio_engine.analytics.vix_indicators import (
    calculate_vix_curve_indicators,
    calculate_vix_indicators,
)

MARKET_FEATURE_VERSION = "market_features_v2"
WORLD_SOURCE = "MSCI:990100:NETR"
SP500_SOURCE = "^GSPC"
def calculate_market_feature_values(
    *,
    world: pd.Series[float],
    sp500: pd.Series[float],
    macro_levels: dict[str, pd.Series[float]],
    macro_availability: dict[str, pd.Series[datetime]],
    computed_at: datetime | None = None,
) -> pd.DataFrame:
    """Return long-form features with their earliest safe availability timestamp."""
    computed = computed_at or datetime.now(UTC)
    records: list[pd.DataFrame] = []
    world_availability = _market_close_availability(world)
    price = calculate_price_indicators(world, include_p1=True)
    records.append(_to_records(price, WORLD_SOURCE, world_availability, computed))

    vix = macro_levels["VIX"]
    vix_availability = macro_availability["VIX"]
    records.append(_to_records(vix.to_frame("vix"), "VIX", vix_availability, computed))
    for key in ("VIX3M", "VIX9D", "VVIX"):
        records.append(
            _to_records(
                macro_levels[key].to_frame(key.lower()),
                key,
                macro_availability[key],
                computed,
            )
        )
    vix_features = calculate_vix_indicators(vix, sp500)
    records.append(
        _to_records(
            vix_features,
            "VIX,^GSPC",
            _max_availability(vix_availability, _market_close_availability(sp500)),
            computed,
        )
    )
    curve = calculate_vix_curve_indicators(
        vix, macro_levels["VIX9D"], macro_levels["VIX3M"]
    )
    records.append(
        _to_records(
            curve,
            "VIX,VIX9D,VIX3M",
            _max_availability(
                vix_availability,
                macro_availability["VIX9D"],
                macro_availability["VIX3M"],
            ),
            computed,
        )
    )

    bce = calculate_bce_market_indicators(
        macro_levels["EURUSD"],
        macro_levels["ESTR"],
        macro_levels["ECB_EUR_YC_2Y"],
        macro_levels["ECB_EUR_YC_10Y"],
    )
    records.extend(
        [
            _to_records(
                bce.filter(regex=r"^eurusd_"),
                "EURUSD",
                macro_availability["EURUSD"],
                computed,
            ),
            _to_records(
                bce.filter(regex=r"^estr_"), "ESTR", macro_availability["ESTR"], computed
            ),
            _to_records(
                bce.filter(regex=r"^euro_curve_"),
                "ECB_EUR_YC_2Y,ECB_EUR_YC_10Y",
                _max_availability(
                    macro_availability["ECB_EUR_YC_2Y"],
                    macro_availability["ECB_EUR_YC_10Y"],
                ),
                computed,
            ),
        ]
    )
    return pd.concat(records, ignore_index=True).dropna(subset=["value"])
def _to_records(
    features: pd.DataFrame,
    source_series: str,
    availability: pd.Series[datetime],
    computed_at: datetime,
) -> pd.DataFrame:
    if features.empty:
        return _empty_records()
    stacked = features.stack(future_stack=True).rename("value").reset_index()
    stacked.columns = ["observation_date", "feature_key", "value"]
    stacked["observation_date"] = pd.to_datetime(stacked["observation_date"], utc=True)
    available = pd.to_datetime(availability, utc=True)
    stacked["available_at"] = stacked["observation_date"].map(available)
    stacked["unit"] = stacked["feature_key"].map(_unit_for_feature)
    stacked["source_series"] = source_series
    stacked["calculation_version"] = MARKET_FEATURE_VERSION
    stacked["computed_at"] = computed_at
    return stacked.loc[:, _record_columns()]
def _market_close_availability(levels: pd.Series[float]) -> pd.Series[datetime]:
    index = pd.to_datetime(levels.index, utc=True).normalize()
    return pd.Series(index + pd.to_timedelta("23:59:00"), index=index)
def _max_availability(*series: pd.Series[datetime]) -> pd.Series[datetime]:
    return pd.concat(series, axis=1).max(axis=1)
def _unit_for_feature(key: str) -> str:
    if key in {"vix", "vix3m", "vix9d", "vvix", "rsi_14d"}:
        return "points"
    if key.startswith(("sma_", "ema_")):
        return "index points"
    if key.endswith("_bps"):
        return "pb"
    if key.startswith(("estr_", "euro_curve_")) and key.endswith("_level"):
        return "% annuel"
    if "percentile" in key:
        return "%"
    if key.startswith(("zscore", "bollinger")):
        return "écarts-types"
    if key.startswith(("vix9d_to", "vix_to", "risk_adjusted", "efficiency_ratio_")):
        return "ratio"
    if "volatility_of_volatility" in key:
        return "points de volatilité"
    if any(token in key for token in ("return", "momentum", "volatility", "slope", "distance", "drawdown", "ma_cross", "acceleration")):
        return "%"
    return "points"
def _record_columns() -> list[str]:
    return ["feature_key", "observation_date", "available_at", "value", "unit", "source_series", "calculation_version", "computed_at"]
def _empty_records() -> pd.DataFrame:
    return pd.DataFrame(columns=_record_columns())
