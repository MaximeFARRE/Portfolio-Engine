"""Pure financial and macro calculation helpers for the Terminal module."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from portfolio_engine.terminal.contracts import DeltaTone, Period

PERIOD_ORDER: tuple[Period, ...] = (
    "1W", "1M", "3M", "6M", "YTD", "1Y", "3Y", "5Y", "10Y", "20Y", "MAX",
)

PERIOD_LABELS: dict[Period, str] = {
    "1W": "1S",
    "1M": "1M",
    "3M": "3M",
    "6M": "6M",
    "YTD": "YTD",
    "1Y": "1A",
    "3Y": "3A",
    "5Y": "5A",
    "10Y": "10A",
    "20Y": "20A",
    "MAX": "MAX",
}

_OFFSETS: dict[str, pd.DateOffset] = {
    "1W": pd.DateOffset(weeks=1),
    "1M": pd.DateOffset(months=1),
    "3M": pd.DateOffset(months=3),
    "6M": pd.DateOffset(months=6),
    "1Y": pd.DateOffset(years=1),
    "3Y": pd.DateOffset(years=3),
    "5Y": pd.DateOffset(years=5),
    "10Y": pd.DateOffset(years=10),
    "20Y": pd.DateOffset(years=20),
}


def cutoff_for_period(last_ts: pd.Timestamp, period: Period) -> pd.Timestamp | None:
    """Return inclusive start cutoff anchored to the series' own last observation."""
    if period == "MAX":
        return None
    if period == "YTD":
        return pd.Timestamp(year=last_ts.year, month=1, day=1)
    return last_ts - _OFFSETS[period]


def slice_period(series: pd.Series, period: Period) -> pd.Series:
    """Slice a sorted series to the requested preset period."""
    clean = series.dropna()
    if clean.empty or period == "MAX":
        return clean
    cutoff = cutoff_for_period(clean.index[-1], period)
    if cutoff is None:
        return clean
    window = clean.loc[clean.index >= cutoff]
    return window if len(window) >= 2 else clean.tail(2)


def value_on_or_before(series: pd.Series, target: pd.Timestamp) -> float | None:
    """Return the last observed value on or before target timestamp."""
    clean = series.dropna()
    if clean.empty:
        return None
    prior = clean.loc[clean.index <= target]
    if prior.empty:
        return None
    return float(prior.iloc[-1])


def period_return(series: pd.Series, period: Period) -> float | None:
    """Percentage return over a preset horizon using the last observation on/before cutoff."""
    clean = series.dropna()
    if len(clean) < 2:
        return None
    last_ts = clean.index[-1]
    last_val = float(clean.iloc[-1])
    if period == "MAX":
        base_val = float(clean.iloc[0])
    else:
        cutoff = cutoff_for_period(last_ts, period)
        if cutoff is None:
            return None
        if period == "YTD":
            # Prior year's final observation is standard YTD base.
            base_val = value_on_or_before(clean, pd.Timestamp(year=last_ts.year - 1, month=12, day=31))
            if base_val is None:
                ytd = clean.loc[clean.index >= cutoff]
                base_val = float(ytd.iloc[0]) if len(ytd) >= 2 else None
        else:
            base_val = value_on_or_before(clean, cutoff)
    if base_val is None or base_val <= 0:
        return None
    return (last_val / base_val - 1.0) * 100.0


def latest_delta(series: pd.Series, steps: int = 1) -> float | None:
    """Absolute change versus `steps` observations earlier."""
    clean = series.dropna()
    if len(clean) <= steps:
        return None
    return float(clean.iloc[-1] - clean.iloc[-1 - steps])


def latest_pct_delta(series: pd.Series, steps: int = 1) -> float | None:
    """Percentage change versus `steps` observations earlier."""
    clean = series.dropna()
    if len(clean) <= steps:
        return None
    prev = float(clean.iloc[-1 - steps])
    if prev == 0:
        return None
    return (float(clean.iloc[-1]) / prev - 1.0) * 100.0


def current_drawdown(series: pd.Series) -> float | None:
    """Current percentage drawdown from historical peak (<= 0)."""
    clean = series.dropna()
    if clean.empty:
        return None
    peak = float(clean.max())
    if peak <= 0:
        return None
    return (float(clean.iloc[-1]) / peak - 1.0) * 100.0


def yoy_change(series: pd.Series, periods: int = 12) -> pd.Series:
    """Year-over-year percentage change for level series (e.g. CPI, INDPRO)."""
    clean = series.dropna()
    if len(clean) <= periods:
        return pd.Series(dtype=float)
    return ((clean / clean.shift(periods)) - 1.0) * 100.0


def annualized_change(series: pd.Series, months: int = 6) -> pd.Series:
    """Annualized percentage change over `months` monthly observations."""
    clean = series.dropna()
    if len(clean) <= months:
        return pd.Series(dtype=float)
    ratio = clean / clean.shift(months)
    valid = ratio.where(ratio > 0)
    return (valid.pow(12.0 / months) - 1.0) * 100.0


def base_100(series: pd.Series) -> pd.Series:
    """Rebase a positive series to 100 at its first available point."""
    clean = series.dropna()
    if clean.empty or clean.iloc[0] <= 0:
        return pd.Series(dtype=float)
    return (clean / float(clean.iloc[0])) * 100.0


def historical_percentile(series: pd.Series) -> float | None:
    """Percentile rank (0-100) of the latest observation within the full series."""
    clean = series.dropna()
    if len(clean) < 5:
        return None
    last = float(clean.iloc[-1])
    return float((clean <= last).mean() * 100.0)


def expanding_percentile(series: pd.Series, min_periods: int = 120) -> pd.Series:
    """Strictly causal expanding percentile rank (0-100) using only past observations."""
    clean = series.dropna()
    if len(clean) < min_periods:
        min_periods = max(20, len(clean) // 4) if len(clean) >= 20 else len(clean)
    if clean.empty or min_periods <= 1:
        return pd.Series(dtype=float)
    return clean.expanding(min_periods=min_periods).rank(pct=True) * 100.0


def summary_stats(series: pd.Series) -> dict[str, float | None]:
    """Basic descriptive statistics for the Inspector drawer."""
    clean = series.dropna()
    if clean.empty:
        return {"min": None, "median": None, "max": None, "mean": None, "percentile": None, "zscore": None}
    std = float(clean.std(ddof=0))
    mean = float(clean.mean())
    last = float(clean.iloc[-1])
    z = (last - mean) / std if std > 0 else None
    return {
        "min": round(float(clean.min()), 4),
        "median": round(float(clean.median()), 4),
        "max": round(float(clean.max()), 4),
        "mean": round(mean, 4),
        "percentile": round(historical_percentile(clean), 1) if historical_percentile(clean) is not None else None,
        "zscore": round(z, 2) if z is not None else None,
    }


def downsample_points(series: pd.Series, max_points: int = 550) -> list[tuple[str, float]]:
    """Convert a pandas Series to compact JSON-safe [date, value] tuples preserving endpoints."""
    clean = series.dropna()
    if clean.empty:
        return []
    n = len(clean)
    if n > max_points:
        idx = np.linspace(0, n - 1, max_points, dtype=int)
        idx = np.unique(idx)
        clean = clean.iloc[idx]
    points: list[tuple[str, float]] = []
    for ts, val in clean.items():
        fval = float(val)
        if math.isfinite(fval):
            points.append((ts.date().isoformat(), round(fval, 4)))
    return points


def format_value(value: float | None, kind: str = "number") -> str:
    """Format a scalar value cleanly for terminal display."""
    if value is None or not math.isfinite(value):
        return "—"
    if kind == "percent":
        v = 0.0 if abs(value) < 0.005 else value
        return f"{v:.2f} %"
    if kind == "signed_percent":
        v = 0.0 if abs(value) < 0.005 else value
        sign = "+" if v > 0 else ""
        return f"{sign}{v:.2f} %"
    if kind == "signed_pp":
        v = 0.0 if abs(value) < 0.005 else value
        sign = "+" if v > 0 else ""
        return f"{sign}{v:.2f} pp"
    if kind == "bps":
        v = 0.0 if abs(value) < 0.5 else value
        return f"{v:.0f} pb"
    if kind == "signed_bps":
        v = 0.0 if abs(value) < 0.5 else value
        sign = "+" if v > 0 else ""
        return f"{sign}{v:.0f} pb"
    if kind == "score":
        return f"{value:.0f} / 100"
    if kind == "fx":
        return f"{value:.4f}"
    if kind == "multiple":
        return f"{value:.1f}x"
    if kind == "price":
        return f"{value:,.0f}".replace(",", " ") if abs(value) >= 1000 else f"{value:.2f}"
    return f"{value:.2f}"


def tone_for_delta(value: float | None, *, invert: bool = False) -> DeltaTone:
    """Map numeric change to financial color tone (optionally inverted for stress/risk)."""
    if value is None or abs(value) < 1e-9:
        return "neutral"
    is_up = value > 0
    if invert:
        return "negative" if is_up else "positive"
    return "positive" if is_up else "negative"


# ---------------------------------------------------------------------------
# House composite indicators (causal, historical, transparent)
# ---------------------------------------------------------------------------


def compute_composite_score(
    components: list[tuple[str, pd.Series, float]],
    *,
    min_periods: int = 120,
) -> tuple[pd.Series, dict[str, pd.Series]]:
    """Compute a 0-100 equal/weighted causal composite score from oriented series.

    Each item is (key, oriented_series, weight) where higher values of `oriented_series`
    indicate a higher score (e.g. negate yield slope if inversion means stress).
    Returns (composite_series, component_percentiles_map).
    """
    pct_map: dict[str, pd.Series] = {}
    weights: dict[str, float] = {}
    for key, ser, weight in components:
        clean = ser.dropna()
        if len(clean) < 20:
            continue
        pct = expanding_percentile(clean, min_periods=min_periods).dropna()
        if not pct.empty:
            pct_map[key] = pct
            weights[key] = weight
    if not pct_map:
        return pd.Series(dtype=float), {}

    df = pd.concat(pct_map, axis=1, sort=True).ffill().dropna()
    if df.empty:
        return pd.Series(dtype=float), pct_map
    total_w = sum(weights[col] for col in df.columns)
    score = sum(df[col] * (weights[col] / total_w) for col in df.columns)
    return score.dropna(), pct_map


def compute_real_policy_rate(policy_rate: pd.Series, inflation_yoy: pd.Series) -> pd.Series:
    """Policy rate minus YoY inflation aligned at monthly end-of-period frequency."""
    pol_m = policy_rate.dropna().resample("ME").last().dropna()
    inf_m = inflation_yoy.dropna().resample("ME").last().dropna()
    df = pd.concat({"pol": pol_m, "inf": inf_m}, axis=1, sort=True).dropna()
    if df.empty:
        return pd.Series(dtype=float)
    return (df["pol"] - df["inf"]).dropna()


def classify_macro_quadrant(growth_val: float, inflation_delta: float) -> tuple[str, str, str]:
    """Classify (growth momentum, inflation acceleration) into one of four regimes."""
    if growth_val >= 0 and inflation_delta <= 0:
        return (
            "expansion",
            "Expansion (Goldilocks)",
            "Croissance en accélération avec inflation en reflux — environnement historiquement porteur pour les actions et le crédit.",
        )
    if growth_val >= 0 and inflation_delta > 0:
        return (
            "reflation",
            "Surchauffe / Reflation",
            "Croissance solide accompagnée de pressions inflationnistes — favorable aux actifs réels et cycliques, pression sur la duration.",
        )
    if growth_val < 0 and inflation_delta > 0:
        return (
            "stagflation",
            "Stagflation",
            "Ralentissement de l'activité combiné à une inflation persistante — régime exigeant pour le mix actions/obligations classique.",
        )
    return (
        "slowdown",
        "Ralentissement / Désinflation",
        "Décélération de la croissance et modération de l'inflation — historiquement favorable aux obligations souveraines de qualité.",
    )


def compute_macro_regime_series(
    indpro: pd.Series,
    cpi_index: pd.Series,
) -> pd.DataFrame:
    """Monthly growth-momentum vs inflation-acceleration dataframe for the 4-quadrant regime.

    - growth: Industrial Production YoY (%) minus its 6-month lagged value (pp)
    - inflation: CPI 6M annualized (%) minus CPI YoY (%) (pp)
    """
    ip_m = indpro.dropna().resample("ME").last()
    cpi_m = cpi_index.dropna().resample("ME").last()
    ip_yoy = yoy_change(ip_m, 12)
    growth_mom = ip_yoy - ip_yoy.shift(6)
    cpi_yoy = yoy_change(cpi_m, 12)
    cpi_6m = annualized_change(cpi_m, 6)
    inf_acc = cpi_6m - cpi_yoy

    df = pd.concat(
        {
            "growth": growth_mom,
            "inflation": inf_acc,
            "ip_yoy": ip_yoy,
            "cpi_yoy": cpi_yoy,
            "cpi_6m": cpi_6m,
        },
        axis=1,
        sort=True,
    ).dropna()
    return df


# ---------------------------------------------------------------------------
# Equities, Sectors & Factors helpers (Wave 1)
# ---------------------------------------------------------------------------


def annualized_volatility(series: pd.Series, window: int = 63) -> float | None:
    """Annualized volatility (%) from the latest `window` daily returns."""
    clean = series.dropna()
    rets = clean.pct_change().dropna().tail(window)
    if len(rets) < max(15, window // 3):
        return None
    vol = float(rets.std(ddof=1) * math.sqrt(252.0) * 100.0)
    return vol if math.isfinite(vol) else None


def sma_series(series: pd.Series, window: int = 200) -> pd.Series:
    """Simple moving average series."""
    clean = series.dropna()
    if len(clean) < window:
        return pd.Series(dtype=float)
    return clean.rolling(window).mean().dropna()


def sma_distance(series: pd.Series, window: int = 200) -> float | None:
    """Percentage distance of latest price from its `window`-day SMA."""
    clean = series.dropna()
    if len(clean) < window:
        return None
    ma = float(clean.tail(window).mean())
    if ma <= 0:
        return None
    return (float(clean.iloc[-1]) / ma - 1.0) * 100.0


def rolling_beta(asset: pd.Series, benchmark: pd.Series, window: int = 252) -> float | None:
    """Realized beta of asset vs benchmark over the latest `window` common daily returns."""
    df = pd.concat({"a": asset.dropna(), "b": benchmark.dropna()}, axis=1, sort=True).dropna()
    rets = df.pct_change().dropna().tail(window)
    if len(rets) < 40:
        return None
    var_b = float(rets["b"].var(ddof=1))
    if var_b <= 0:
        return None
    cov = float(rets["a"].cov(rets["b"]))
    beta = cov / var_b
    return beta if math.isfinite(beta) else None


def relative_strength(asset: pd.Series, benchmark: pd.Series, period: Period) -> pd.Series:
    """Relative price ratio (asset / benchmark) rebased to 100 over `period`."""
    df = pd.concat({"a": asset.dropna(), "b": benchmark.dropna()}, axis=1, sort=True).dropna()
    if len(df) < 2:
        return pd.Series(dtype=float)
    ratio = (df["a"] / df["b"]).replace([float("inf"), float("-inf")], pd.NA).dropna()
    return base_100(slice_period(ratio, period))


def cumulate_daily_pct_returns(pct_returns: pd.Series, period: Period | None = None) -> pd.Series:
    """Compound daily percentage returns (e.g. Ken French factors) into a base-100 wealth index."""
    clean = pct_returns.dropna()
    if clean.empty:
        return pd.Series(dtype=float)
    if period is not None:
        clean = slice_period(clean, period)
    if clean.empty:
        return pd.Series(dtype=float)
    wealth = (1.0 + clean / 100.0).cumprod() * 100.0
    return wealth.dropna()


def return_correlation_matrix(
    series_map: dict[str, pd.Series],
    *,
    window: int = 252,
) -> dict[str, dict[str, float | None]]:
    """Pairwise correlation matrix of daily returns over the latest `window` common sessions."""
    cleaned = {k: v.dropna() for k, v in series_map.items() if len(v.dropna()) >= 30}
    if len(cleaned) < 2:
        return {}
    df = pd.concat(cleaned, axis=1, sort=True).ffill().dropna()
    rets = df.pct_change().dropna().tail(window)
    if len(rets) < 30:
        return {}
    corr = rets.corr()
    out: dict[str, dict[str, float | None]] = {}
    for row_key in cleaned:
        out[row_key] = {}
        for col_key in cleaned:
            val = corr.loc[row_key, col_key] if (row_key in corr.index and col_key in corr.columns) else float("nan")
            out[row_key][col_key] = round(float(val), 2) if math.isfinite(val) else None
    return out


def compute_sahm_indicator(unemployment_rate: pd.Series) -> pd.Series:
    """Sahm Rule recession indicator (pp): 3M avg unemployment minus prior 12M min of 3M avg."""
    u = unemployment_rate.dropna().resample("ME").last().dropna()
    if len(u) < 15:
        return pd.Series(dtype=float)
    ma3 = u.rolling(3).mean()
    min12 = ma3.rolling(12).min()
    return (ma3 - min12).dropna()
