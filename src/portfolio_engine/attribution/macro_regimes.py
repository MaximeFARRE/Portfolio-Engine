"""Point-in-Time Macroeconomic Regime Classification and Portfolio Attribution Engine.

Strictly causal, zero look-ahead bias:
At each historical observation date t, only observations with publication_date <= t
are evaluated to classify the active macroeconomic quadrant (Goldilocks, Overheating,
Stagflation, Deflation) and compute performance metrics.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from portfolio_engine.analytics.returns import (
    annualized_volatility,
    cagr,
    drawdown_series,
    sharpe_ratio,
)

if TYPE_CHECKING:
    from portfolio_engine.data.providers import BaseDataProvider
    from portfolio_engine.data.store import DataStore


class MacroRegimePerformanceItem(BaseModel):
    """Historical portfolio and benchmark performance in a specific macro regime."""

    regime_id: str
    name: str
    description: str
    days_count: int
    pct_of_time: float
    portfolio_cagr: float
    portfolio_volatility: float
    portfolio_sharpe: float
    portfolio_max_drawdown: float
    benchmark_cagr: float | None = None
    benchmark_sharpe: float | None = None
    active_return: float | None = None
    top_asset: str | None = None
    worst_asset: str | None = None
    asset_breakdown: list[dict[str, Any]] = Field(default_factory=list)


class MacroRegimeAttributionSummary(BaseModel):
    """Complete Point-in-Time macroeconomic attribution summary."""

    regimes: list[MacroRegimePerformanceItem]
    methodology: str = "Point-in-Time (Strictement causal, sans biais de regard)"
    source: str = "FRED (Federal Reserve Bank of St. Louis)"


REGIME_METADATA = {
    "goldilocks": {
        "name": "Régime 1 : Goldilocks & Expansion",
        "desc": "Croissance en accélération et désinflation. Contexte favorable aux actions et au risque.",
    },
    "overheating": {
        "name": "Régime 2 : Surchauffe & Reflation",
        "desc": "Croissance forte et pressions inflationnistes. Favorable aux matières premières et TIPS.",
    },
    "stagflation": {
        "name": "Régime 3 : Stagflation",
        "desc": "Ralentissement économique et inflation persistante. Contexte exigeant, refuge or & cash.",
    },
    "deflation": {
        "name": "Régime 4 : Contraction & Déflation",
        "desc": "Chute de l'activité et désinflation. Recherche de duration souveraine et fuite vers la qualité.",
    },
}


def _safe_sharpe_ratio(returns: pd.Series[float], periods_per_year: int) -> float:
    """Return zero for a constant return path, whose Sharpe ratio is undefined."""
    try:
        return float(sharpe_ratio(returns, periods_per_year=periods_per_year))
    except ValueError:
        return 0.0


def classify_historical_macro_regimes(
    trading_dates: pd.DatetimeIndex,
    store: DataStore | None = None,
    provider: BaseDataProvider | None = None,
    fetch_if_missing: bool = True,
) -> pd.DataFrame:
    """Classify each trading date into one of the 4 Dalio macro quadrants Point-in-Time.

    Guarantees no look-ahead bias: for any date t, only observations published
    prior to or on date t are matched.

    Args:
        trading_dates: DatetimeIndex of evaluation trading sessions.
        store: Optional DuckDB analytical DataStore (defaults to get_default_datastore).
        provider: Optional data provider to fetch missing series from FRED/ALFRED.
        fetch_if_missing: If True, fetches missing observations from provider.

    Returns:
        DataFrame indexed by trading_dates with columns:
        ['regime', 'regime_label', 'growth_score', 'inflation_score', 'stress_alert'].
    """
    if len(trading_dates) == 0:
        return pd.DataFrame(
            columns=["regime", "regime_label", "growth_score", "inflation_score", "stress_alert"]
        )

    if store is None:
        from portfolio_engine.data.store import get_default_datastore

        store = get_default_datastore()

    # Standardize dates
    clean_dates = pd.DatetimeIndex(trading_dates).sort_values().drop_duplicates()
    if clean_dates.tz is not None:
        eval_dates = clean_dates.tz_convert("UTC").tz_localize(None)
    else:
        eval_dates = clean_dates

    df_eval = pd.DataFrame({"eval_date": eval_dates}, index=clean_dates)
    df_eval["merge_ts"] = pd.to_datetime(df_eval["eval_date"], utc=True).astype("datetime64[ns, UTC]")

    required_series = [
        "INDPRO",
        "UNRATE",
        "SAHMREALTIME",
        "T10Y2Y",
        "CPIAUCSL",
        "T5YIE",
        "BAMLH0A0HYM2",
        "VIXCLS",
    ]

    # Ensure cached in store if requested
    if fetch_if_missing:
        start_fetch = (eval_dates[0] - pd.DateOffset(years=2)).strftime("%Y-%m-%d")
        end_fetch = (eval_dates[-1] + pd.Timedelta(days=5)).strftime("%Y-%m-%d")

        try:
            store.ensure_macro_series(required_series, start=start_fetch, end=end_fetch, provider=provider)
        except Exception:
            pass  # Fall back to existing cached rows in store if network is offline

    # Fetch observations. Current FRED downloads contain revised history and only
    # estimated release timestamps; they must not be used for a strict
    # point-in-time attribution. A complete explicit ALFRED vintage schedule is
    # required before returning historical regimes.
    raw_df = store.get_macro_series(required_series)
    if raw_df.empty or "provider" not in raw_df.columns:
        return pd.DataFrame(
            columns=[
                "regime",
                "regime_label",
                "growth_score",
                "inflation_score",
                "stress_alert",
            ]
        )
    providers = raw_df["provider"].dropna().astype(str).str.casefold()
    if providers.empty or not providers.eq("alfred").all():
        return pd.DataFrame(
            columns=[
                "regime",
                "regime_label",
                "growth_score",
                "inflation_score",
                "stress_alert",
            ]
        )

    # Map each series causally
    merged_features: dict[str, pd.Series] = {}

    for s_id in required_series:
        s_data = raw_df[raw_df["series_id"] == s_id].copy() if not raw_df.empty else pd.DataFrame()
        if s_data.empty:
            merged_features[s_id] = pd.Series(np.nan, index=clean_dates)
            continue

        s_data["obs_dt"] = pd.to_datetime(s_data["observation_date"])
        s_data = s_data.sort_values("obs_dt").drop_duplicates(subset=["obs_dt"], keep="last")

        # Precompute observation-level growth / inflation momentum before publication asof join
        if s_id == "INDPRO":
            pct = s_data["value"].pct_change(12, fill_method=None)
            if pct.dropna().empty:
                pct = s_data["value"].pct_change(1, fill_method=None)
            s_data["indpro_yoy"] = pct.fillna(0.0)
        elif s_id == "UNRATE":
            diff = s_data["value"].diff(12)
            if diff.dropna().empty:
                diff = s_data["value"].diff(1)
            s_data["unrate_1y"] = diff.fillna(0.0)
        elif s_id == "CPIAUCSL":
            pct_12 = s_data["value"].pct_change(12, fill_method=None)
            if pct_12.dropna().empty:
                pct_12 = s_data["value"].pct_change(1, fill_method=None)
            pct_6 = s_data["value"].pct_change(6, fill_method=None).fillna(0.0)
            s_data["cpi_yoy"] = pct_12.fillna(0.025)
            s_data["cpi_accel"] = (pct_6 * 2.0) - s_data["cpi_yoy"]

        s_data["pub_ts"] = pd.to_datetime(s_data["publication_date"], utc=True).astype("datetime64[ns, UTC]")
        s_data = s_data.sort_values("pub_ts").drop_duplicates(subset=["pub_ts"], keep="last")

        # Causal asof merge: match most recent publication on or before eval date
        # Note: for daily market indicators (T10Y2Y, VIX, HY), lag by 1 day to ensure close of t-1
        cols_to_merge = ["pub_ts", "value"]
        if s_id == "INDPRO" and "indpro_yoy" in s_data.columns:
            cols_to_merge.append("indpro_yoy")
        elif s_id == "UNRATE" and "unrate_1y" in s_data.columns:
            cols_to_merge.append("unrate_1y")
        elif s_id == "CPIAUCSL" and "cpi_yoy" in s_data.columns:
            cols_to_merge.extend(["cpi_yoy", "cpi_accel"])

        if s_id in {"T10Y2Y", "VIXCLS", "BAMLH0A0HYM2"}:
            query_df = df_eval.copy()
            query_df["query_ts"] = (query_df["merge_ts"] - pd.Timedelta(days=1)).astype("datetime64[ns, UTC]")
            asof_res = pd.merge_asof(
                query_df.sort_values("query_ts"),
                s_data[cols_to_merge],
                left_on="query_ts",
                right_on="pub_ts",
                direction="backward",
            )
            asof_res.index = query_df.index
        else:
            asof_res = pd.merge_asof(
                df_eval.sort_values("merge_ts"),
                s_data[cols_to_merge],
                left_on="merge_ts",
                right_on="pub_ts",
                direction="backward",
            )
            asof_res.index = df_eval.index

        merged_features[s_id] = asof_res["value"]
        for extra_col in cols_to_merge:
            if extra_col not in {"pub_ts", "value"}:
                merged_features[f"{s_id}_{extra_col}"] = asof_res[extra_col]

    feat_df = pd.DataFrame(merged_features, index=clean_dates)
    required_features = [
        "INDPRO_indpro_yoy",
        "UNRATE_unrate_1y",
        "SAHMREALTIME",
        "T10Y2Y",
        "CPIAUCSL_cpi_yoy",
        "CPIAUCSL_cpi_accel",
        "T5YIE",
        "BAMLH0A0HYM2",
        "VIXCLS",
    ]
    if any(feature not in feat_df.columns for feature in required_features):
        return pd.DataFrame(
            columns=[
                "regime",
                "regime_label",
                "growth_score",
                "inflation_score",
                "stress_alert",
            ]
        )
    feat_df = feat_df.dropna(subset=required_features)
    if feat_df.empty:
        return pd.DataFrame(
            columns=[
                "regime",
                "regime_label",
                "growth_score",
                "inflation_score",
                "stress_alert",
            ]
        )
    clean_dates = pd.DatetimeIndex(feat_df.index)

    # Calculate Causal Composite Growth Score S_G(t)
    indpro_1y_pct = feat_df["INDPRO_indpro_yoy"]
    unrate_1y_chg = feat_df["UNRATE_unrate_1y"]
    sahm = feat_df["SAHMREALTIME"]
    t10y2y = feat_df["T10Y2Y"]

    growth_scores = (
        np.clip(indpro_1y_pct * 20.0, -0.6, 0.6)
        + np.clip(-unrate_1y_chg * 0.4, -0.4, 0.4)
        + np.where(sahm >= 0.50, -0.5, 0.0)
        + np.where(t10y2y < 0.0, -0.2, 0.1)
    )
    growth_scores = np.clip(growth_scores, -1.0, 1.0)

    # Calculate Causal Composite Inflation Score S_I(t)
    cpi_1y_pct = feat_df["CPIAUCSL_cpi_yoy"]
    cpi_accel = feat_df["CPIAUCSL_cpi_accel"]
    t5yie = feat_df["T5YIE"]

    inflation_scores = (
        np.clip((cpi_1y_pct - 0.025) * 20.0, -0.6, 0.6)
        + np.clip(cpi_accel * 15.0, -0.3, 0.3)
        + np.clip((t5yie - 2.2) * 0.3, -0.3, 0.3)
    )
    inflation_scores = np.clip(inflation_scores, -1.0, 1.0)

    # Determine Active Quadrant
    regimes: list[str] = []
    labels: list[str] = []
    for g, i in zip(growth_scores, inflation_scores, strict=False):
        if g >= 0.0 and i < 0.0:
            regimes.append("goldilocks")
            labels.append(REGIME_METADATA["goldilocks"]["name"])
        elif g >= 0.0 and i >= 0.0:
            regimes.append("overheating")
            labels.append(REGIME_METADATA["overheating"]["name"])
        elif g < 0.0 and i >= 0.0:
            regimes.append("stagflation")
            labels.append(REGIME_METADATA["stagflation"]["name"])
        else:
            regimes.append("deflation")
            labels.append(REGIME_METADATA["deflation"]["name"])

    # Financial Stress Alert Flag
    hy_spread = feat_df["BAMLH0A0HYM2"]
    vix = feat_df["VIXCLS"]
    stress_alert = (hy_spread > 5.5) | (vix > 25.0) | (sahm >= 0.50)

    res_df = pd.DataFrame(
        {
            "regime": regimes,
            "regime_label": labels,
            "growth_score": np.round(growth_scores, 3),
            "inflation_score": np.round(inflation_scores, 3),
            "stress_alert": stress_alert,
        },
        index=clean_dates,
    )
    return res_df


def compute_macro_regime_attribution(
    portfolio_returns: pd.Series[float],
    benchmark_returns: pd.Series[float] | None = None,
    asset_returns: pd.DataFrame | None = None,
    weights: dict[str, float] | None = None,
    regimes: pd.DataFrame | None = None,
    periods_per_year: int = 252,
) -> MacroRegimeAttributionSummary:
    """Compute empirical portfolio and asset performance attribution across macro regimes.

    Args:
        portfolio_returns: Daily simple returns of the backtested portfolio.
        benchmark_returns: Optional daily simple returns of the benchmark.
        asset_returns: Optional DataFrame of daily simple returns for each constituent.
        weights: Optional portfolio allocation weights mapping.
        regimes: Causal regime DataFrame produced by classify_historical_macro_regimes.
        periods_per_year: Annualization factor (default 252 trading days).
    """
    if regimes is None or regimes.empty or len(portfolio_returns) == 0:
        return MacroRegimeAttributionSummary(regimes=[])

    # Intersect dates
    common_idx = portfolio_returns.index.intersection(regimes.index)
    if len(common_idx) == 0:
        return MacroRegimeAttributionSummary(regimes=[])

    p_ret = portfolio_returns.loc[common_idx]
    reg_df = regimes.loc[common_idx]
    b_ret = benchmark_returns.loc[common_idx] if benchmark_returns is not None else None
    a_ret = asset_returns.loc[common_idx] if asset_returns is not None else None

    total_days = len(common_idx)
    items: list[MacroRegimePerformanceItem] = []

    target_regimes = [
        ("goldilocks", REGIME_METADATA["goldilocks"]["name"], REGIME_METADATA["goldilocks"]["desc"]),
        ("overheating", REGIME_METADATA["overheating"]["name"], REGIME_METADATA["overheating"]["desc"]),
        ("stagflation", REGIME_METADATA["stagflation"]["name"], REGIME_METADATA["stagflation"]["desc"]),
        ("deflation", REGIME_METADATA["deflation"]["name"], REGIME_METADATA["deflation"]["desc"]),
    ]

    for reg_id, reg_name, reg_desc in target_regimes:
        mask = reg_df["regime"] == reg_id
        days_count = int(mask.sum())
        pct_time = round(days_count / total_days, 4) if total_days > 0 else 0.0

        if days_count < 2:
            items.append(
                MacroRegimePerformanceItem(
                    regime_id=reg_id,
                    name=reg_name,
                    description=reg_desc,
                    days_count=days_count,
                    pct_of_time=pct_time,
                    portfolio_cagr=0.0,
                    portfolio_volatility=0.0,
                    portfolio_sharpe=0.0,
                    portfolio_max_drawdown=0.0,
                )
            )
            continue

        reg_p_ret = p_ret[mask]
        wealth = (1.0 + reg_p_ret).cumprod()

        # Compounded CAGR during regime episodes
        reg_cagr = float(wealth.iloc[-1] ** (periods_per_year / days_count) - 1.0)
        reg_vol = float(annualized_volatility(reg_p_ret, periods_per_year=periods_per_year))
        reg_sharpe = _safe_sharpe_ratio(reg_p_ret, periods_per_year)
        episode_ids = mask.ne(mask.shift()).cumsum()[mask]
        reg_dd = min(
            float(drawdown_series((1.0 + episode_returns).cumprod()).min())
            for _, episode_returns in reg_p_ret.groupby(episode_ids)
        )

        b_cagr_val: float | None = None
        b_sharpe_val: float | None = None
        act_ret_val: float | None = None
        if b_ret is not None and not b_ret.empty:
            reg_b_ret = b_ret[mask]
            b_wealth = (1.0 + reg_b_ret).cumprod()
            b_cagr_val = float(b_wealth.iloc[-1] ** (periods_per_year / days_count) - 1.0)
            b_vol = float(annualized_volatility(reg_b_ret, periods_per_year=periods_per_year))
            b_sharpe_val = _safe_sharpe_ratio(reg_b_ret, periods_per_year)
            act_ret_val = round(reg_cagr - b_cagr_val, 4)

        # Asset Breakdown
        asset_breakdown: list[dict[str, Any]] = []
        top_asset_sym: str | None = None
        worst_asset_sym: str | None = None

        if a_ret is not None and not a_ret.empty:
            reg_a_ret = a_ret[mask]
            asset_cagrs: dict[str, float] = {}
            for col in reg_a_ret.columns:
                col_wealth = (1.0 + reg_a_ret[col]).cumprod()
                a_cagr = float(col_wealth.iloc[-1] ** (periods_per_year / days_count) - 1.0)
                asset_cagrs[col] = a_cagr
                w_val = weights.get(col, 1.0 / len(reg_a_ret.columns)) if weights else 0.0
                asset_breakdown.append(
                    {
                        "ticker": col,
                        "weight": round(w_val, 4),
                        "cagr": round(a_cagr, 4),
                        "contribution": round(w_val * a_cagr, 4),
                    }
                )

            if asset_cagrs:
                top_asset_sym = max(asset_cagrs, key=asset_cagrs.get)  # type: ignore[arg-type]
                worst_asset_sym = min(asset_cagrs, key=asset_cagrs.get)  # type: ignore[arg-type]

        items.append(
            MacroRegimePerformanceItem(
                regime_id=reg_id,
                name=reg_name,
                description=reg_desc,
                days_count=days_count,
                pct_of_time=pct_time,
                portfolio_cagr=round(reg_cagr, 4),
                portfolio_volatility=round(reg_vol, 4),
                portfolio_sharpe=round(reg_sharpe, 2),
                portfolio_max_drawdown=round(reg_dd, 4),
                benchmark_cagr=round(b_cagr_val, 4) if b_cagr_val is not None else None,
                benchmark_sharpe=round(b_sharpe_val, 2) if b_sharpe_val is not None else None,
                active_return=act_ret_val,
                top_asset=top_asset_sym,
                worst_asset=worst_asset_sym,
                asset_breakdown=asset_breakdown,
            )
        )

    return MacroRegimeAttributionSummary(regimes=items)
