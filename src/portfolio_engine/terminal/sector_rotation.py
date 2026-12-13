"""Production GICS Sector Rotation engine (validated across Research Lots 0–11).

Single source of truth shared by:
  - Terminal Markets -> Sectors view (US & EU)
  - FastAPI endpoint GET /api/v1/terminal/sectors/rotation
  - CLI command `pe sectors-rotation`
  - Live portfolio signal rules (`sector_rotation_us`, `sector_rotation_eu`)

Model specification (frozen in Lot 11 `final_model_manifest.json`):
  - Universe: 11 GICS sectors in US (USD, MSCI USA parent) and EU (EUR, MSCI Europe parent).
  - Strictly causal: every estimation at `cutoff` uses ONLY observations `<= cutoff`
    (both local and transatlantic series, plus zero-revision daily market macro series).
  - Danger score (`M3_Rmom_Intl_Macro`):
      cross_z(0.35 * z(rmom_mkt_12_1m) + 0.30 * z(intl_other_rmom_12_1m)
              + 0.20 * z(macro_beta_credit_baa) + 0.15 * z(macro_fixed_6m))
  - Attractiveness score (`Score_Attractiveness`):
      cross_z(0.30 * z(rmom_mkt_12_1m) + 0.20 * z(rmom_mkt_style_6m)
              + 0.25 * z(intl_other_rmom_12_1m)
              + 0.15 * z(macro_beta_credit_baa) + 0.10 * z(macro_fixed_6m))
  - Weighting rules (strictly unbounded simplex: `w_i >= 0`, `sum(w_i) = 1`, zero caps/floors):
      * `dual` (default, F_Dual_Cond_lam0.5): exclude if `danger_z <= -0.5`;
        tilt eligible sectors by `b_i * exp(0.5 * attract_z)`; normalize to 1.
      * `conditional` (B_Cond_th-0.5): exclude if `danger_z <= -0.5`;
        redistribute proportionally to base weights `b_i`.
      * `bottom3` (A_Bot3): exclude 3 lowest `danger_z`;
        redistribute proportionally to base weights `b_i`.
"""

from __future__ import annotations

import hashlib
import json
import math
from threading import RLock
import time
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from portfolio_engine.terminal import store
from portfolio_engine.terminal.contracts import (
    KpiItem,
    SectorDecision,
    SectorRotationBase,
    SectorRotationMethod,
    SectorRotationRegion,
    SectorRotationResponse,
    SectorRotationRow,
    SectorRotationSummary,
    TableColumn,
    TableRow,
    TerminalPanel,
)

MODEL_VERSION = "lot11_m3_dual_v1"
DANGER_THRESHOLD = -0.5
DUAL_LAMBDA = 0.5
BOTTOM_K = 3
Z_CLIP = 2.5
_CACHE_TTL_SECONDS = 300.0
_ROT_LOCK = RLock()
_ROT_CACHE: dict[tuple[int, str, str, str, str | None], tuple[float, SectorRotationResponse]] = {}

# Canonical 11 GICS sector display labels (French, matching Section 1.1 of the research plan)
SECTOR_LABELS_FR: dict[str, str] = {
    "TECHNOLOGY": "Technologie",
    "FINANCIALS": "Finance",
    "INDUSTRIALS": "Industrie",
    "COMMUNICATION": "Services de communication",
    "CONSUMER_DISCRETIONARY": "Consommation discrétionnaire",
    "HEALTH_CARE": "Santé",
    "CONSUMER_STAPLES": "Consommation de base",
    "ENERGY": "Énergie",
    "MATERIALS": "Matériaux",
    "UTILITIES": "Services aux collectivités",
    "REAL_ESTATE": "Immobilier",
}

SECTOR_ORDER: tuple[str, ...] = tuple(SECTOR_LABELS_FR.keys())

REGION_CONFIG: dict[SectorRotationRegion, dict[str, Any]] = {
    "US": {
        "label": "États-Unis (MSCI USA)",
        "currency": "USD",
        "benchmark_id": "MSCI_USA_NET_USD",
        "value_id": "MSCI_USA_VALUE_NET_USD",
        "growth_id": "MSCI_USA_GROWTH_NET_USD",
        "other_region": "EU",
        "rate_10y": "UST_NOMINAL_10Y",
        "rate_2y": "UST_NOMINAL_2Y",
        "vol_stress": "CBOE_VIX",
        "sectors": {
            "TECHNOLOGY": "MSCI_USA_TECHNOLOGY_NET_USD",
            "FINANCIALS": "MSCI_USA_FINANCIALS_NET_USD",
            "INDUSTRIALS": "MSCI_USA_INDUSTRIALS_NET_USD",
            "COMMUNICATION": "MSCI_USA_COMMUNICATION_NET_USD",
            "CONSUMER_DISCRETIONARY": "MSCI_USA_CONSUMER_DISCRETIONARY_NET_USD",
            "HEALTH_CARE": "MSCI_USA_HEALTH_CARE_NET_USD",
            "CONSUMER_STAPLES": "MSCI_USA_CONSUMER_STAPLES_NET_USD",
            "ENERGY": "MSCI_USA_ENERGY_NET_USD",
            "MATERIALS": "MSCI_USA_MATERIALS_NET_USD",
            "UTILITIES": "MSCI_USA_UTILITIES_NET_USD",
            "REAL_ESTATE": "MSCI_USA_IMI_REAL_ESTATE_2525_NET_USD",
        },
    },
    "EU": {
        "label": "Europe (MSCI Europe)",
        "currency": "EUR",
        "benchmark_id": "MSCI_EUROPE_NET_EUR",
        "value_id": "MSCI_EUROPE_VALUE_NET_EUR",
        "growth_id": "MSCI_EUROPE_GROWTH_NET_EUR",
        "other_region": "US",
        "rate_10y": "BBK_BUND_10Y",
        "rate_2y": "BBK_BUND_2Y",
        "vol_stress": "STOXX_VSTOXX",
        "sectors": {
            "TECHNOLOGY": "MSCI_EUROPE_TECHNOLOGY_NET_EUR",
            "FINANCIALS": "MSCI_EUROPE_FINANCIALS_NET_EUR",
            "INDUSTRIALS": "MSCI_EUROPE_INDUSTRIALS_NET_EUR",
            "COMMUNICATION": "MSCI_EUROPE_COMMUNICATION_NET_EUR",
            "CONSUMER_DISCRETIONARY": "MSCI_EUROPE_CONSUMER_DISCRETIONARY_NET_EUR",
            "HEALTH_CARE": "MSCI_EUROPE_HEALTH_CARE_NET_EUR",
            "CONSUMER_STAPLES": "MSCI_EUROPE_CONSUMER_STAPLES_NET_EUR",
            "ENERGY": "MSCI_EUROPE_ENERGY_NET_EUR",
            "MATERIALS": "MSCI_EUROPE_MATERIALS_NET_EUR",
            "UTILITIES": "MSCI_EUROPE_UTILITIES_NET_EUR",
            "REAL_ESTATE": "MSCI_EUROPE_REAL_ESTATE_NET_EUR",
        },
    },
}

# Exact theoretical macro sensitivity matrix from Section 5 (Indicateur 4A) & Lot 5
# Columns: [Growth, Inflation, Rising Rates, Credit/Vol Stress]
THEORETICAL_MACRO_MATRIX: dict[str, tuple[float, float, float, float]] = {
    "TECHNOLOGY": (1.0, -1.0, -2.0, -1.0),
    "FINANCIALS": (2.0, 0.0, 0.0, -2.0),
    "INDUSTRIALS": (2.0, 0.0, -1.0, -2.0),
    "ENERGY": (1.0, 2.0, 0.0, -1.0),
    "MATERIALS": (2.0, 1.0, -1.0, -2.0),
    "HEALTH_CARE": (0.0, 0.0, -1.0, 1.0),
    "CONSUMER_STAPLES": (-1.0, 0.0, -1.0, 1.0),
    "CONSUMER_DISCRETIONARY": (2.0, -2.0, -2.0, -2.0),
    "REAL_ESTATE": (1.0, 0.0, -2.0, -2.0),
    "UTILITIES": (-1.0, 0.0, -2.0, 1.0),
    "COMMUNICATION": (1.0, 0.0, -1.0, -1.0),
}

MACRO_BETA_COLS: tuple[str, ...] = (
    "rate_10y",
    "curve_10y2y",
    "credit_baa",
    "log_brent",
    "log_cu_au",
    "vol_stress",
    "log_eurusd",
)

METHOD_LABELS: dict[SectorRotationMethod, str] = {
    "dual": "Double décision (F_Dual_Cond_lam0.5)",
    "conditional": "Exclusion conditionnelle (B_Cond_th-0.5)",
    "bottom3": "Exclusion Bottom 3 (A_Bot3)",
}

BASE_QUALITY_NOTES: dict[SectorRotationBase, str] = {
    "capw": "Qualité C — Poids de base estimés par régression causale RBSA 126J (poids MSCI officiels absents de FDE)",
    "ew": "Qualité A — Base équipondérée exacte (1/N par secteur)",
}


def _load_values(series_id: str) -> pd.Series:
    loaded = store.load_series(series_id)
    if loaded is None or loaded.values.empty:
        raise ValueError(f"Série FDE introuvable ou vide : {series_id}")
    return loaded.values.astype(float)


def _cross_z(values: pd.Series) -> pd.Series:
    """Cross-sectional z-score (ddof=0) clipped to [-2.5, +2.5], matching Lot 8 `cross_z_df`."""
    valid = values.dropna()
    if len(valid) < 5:
        return pd.Series(np.nan, index=values.index, dtype=float)
    sd = float(valid.std(ddof=0))
    if sd <= 1e-12:
        return pd.Series(0.0, index=values.index, dtype=float)
    return ((values - float(valid.mean())) / sd).clip(-Z_CLIP, Z_CLIP)


def _z_to_score100(z: float) -> float:
    if not np.isfinite(z):
        return 0.0
    return round(float(np.clip((z / Z_CLIP) * 100.0, -100.0, 100.0)), 1)


def _load_region_panel(
    region: SectorRotationRegion,
    *,
    as_of_ts: pd.Timestamp | None,
) -> tuple[pd.DataFrame, pd.Series, pd.Series, list[str]]:
    """Load strictly causal sector levels, parent benchmark, and Value-Growth spread."""
    cfg = REGION_CONFIG[region]
    warnings: list[str] = []

    sec_map: dict[str, pd.Series] = {}
    for key in SECTOR_ORDER:
        sid = cfg["sectors"][key]
        s = _load_values(sid)
        if as_of_ts is not None:
            s = s.loc[s.index <= as_of_ts]
        if s.empty:
            raise ValueError(f"Aucune observation disponible <= {as_of_ts.date().isoformat()} pour {sid}")
        sec_map[key] = s

    parent = _load_values(cfg["benchmark_id"])
    val_s = _load_values(cfg["value_id"])
    gro_s = _load_values(cfg["growth_id"])
    if as_of_ts is not None:
        parent = parent.loc[parent.index <= as_of_ts]
        val_s = val_s.loc[val_s.index <= as_of_ts]
        gro_s = gro_s.loc[gro_s.index <= as_of_ts]

    # Align on strictly common trading dates across all 11 sectors + parent
    panel = pd.DataFrame(sec_map)
    panel["__PARENT__"] = parent
    panel = panel.sort_index().dropna(how="any")
    if len(panel) < 560:
        raise ValueError(
            f"Historique commun insuffisant pour {region} ({len(panel)} séances communes ; minimum 560 requis)."
        )

    idx = panel.index
    val_ret = val_s.reindex(idx).pct_change(fill_method=None)
    gro_ret = gro_s.reindex(idx).pct_change(fill_method=None)
    style_vg = val_ret - gro_ret

    if region == "US":
        warnings.append(
            "Immobilier US suivi via MSCI USA IMI Real Estate 25/25 (MSCI USA Real Estate 132087 absent de FDE)."
        )
    return panel[list(SECTOR_ORDER)], panel["__PARENT__"], style_vg, warnings


def _load_macro_panel(
    region: SectorRotationRegion,
    target_index: pd.DatetimeIndex,
    *,
    as_of_ts: pd.Timestamp | None,
) -> pd.DataFrame:
    """Load the 8 zero-revision daily market macro series aligned strictly causally (ffill only)."""
    cfg = REGION_CONFIG[region]
    raw_cols = {
        "rate_10y": _load_values(cfg["rate_10y"]),
        "rate_2y": _load_values(cfg["rate_2y"]),
        "credit_baa": _load_values("FRED_PUBLIC_BAA10Y"),
        "vol_stress": _load_values(cfg["vol_stress"]),
        "brent": _load_values("FRED_PUBLIC_DCOILBRENTEU"),
        "copper": _load_values("YAHOO_HG_F"),
        "gold": _load_values("GOLDPRICE_GOLD_USD"),
        "eurusd": _load_values("ECB_EXR_D_USD_EUR_SP00_A"),
    }
    if as_of_ts is not None:
        raw_cols = {k: s.loc[s.index <= as_of_ts] for k, s in raw_cols.items()}

    raw = pd.DataFrame(raw_cols).sort_index().ffill()
    aligned = raw.reindex(target_index, method="ffill")
    return pd.DataFrame(
        {
            "rate_10y": aligned["rate_10y"],
            "rate_2y": aligned["rate_2y"],
            "curve_10y2y": aligned["rate_10y"] - aligned["rate_2y"],
            "credit_baa": aligned["credit_baa"],
            "vol_stress": np.log(aligned["vol_stress"].clip(lower=1.0)),
            "log_brent": np.log(aligned["brent"].clip(lower=1.0)),
            "log_cu_au": np.log((aligned["copper"] / aligned["gold"]).clip(lower=1e-6)),
            "log_eurusd": np.log(aligned["eurusd"].clip(lower=0.1)),
        },
        index=target_index,
    )


def _residual_momentum_at_pos(
    sec_rets: pd.DataFrame,
    factors: pd.DataFrame,
    pos: int,
    *,
    accum_days: int,
    skip_days: int = 0,
    est_days: int = 252,
) -> pd.Series:
    """Strictly out-of-sample OLS residual momentum at integer index `pos` (inclusive)."""
    acc_end = pos - skip_days
    acc_start = pos - accum_days + 1
    est_end = acc_start - 1
    est_start = est_end - est_days + 1
    if est_start < 1 or acc_end <= acc_start:
        return pd.Series(np.nan, index=sec_rets.columns, dtype=float)

    x_est = factors.iloc[est_start : est_end + 1].to_numpy(dtype=float)
    y_est = sec_rets.iloc[est_start : est_end + 1].to_numpy(dtype=float)
    x_acc = factors.iloc[acc_start : acc_end + 1].to_numpy(dtype=float)
    y_acc = sec_rets.iloc[acc_start : acc_end + 1].to_numpy(dtype=float)

    valid_est = np.isfinite(x_est).all(axis=1) & np.isfinite(y_est).all(axis=1)
    valid_acc = np.isfinite(x_acc).all(axis=1) & np.isfinite(y_acc).all(axis=1)
    if int(valid_est.sum()) < max(60, est_days // 2) or int(valid_acc.sum()) < max(15, (acc_end - acc_start + 1) // 2):
        return pd.Series(np.nan, index=sec_rets.columns, dtype=float)

    xe = np.column_stack([np.ones(int(valid_est.sum())), x_est[valid_est]])
    ye = y_est[valid_est]
    betas, *_ = np.linalg.lstsq(xe, ye, rcond=None)

    xa = np.column_stack([np.ones(int(valid_acc.sum())), x_acc[valid_acc]])
    ya = y_acc[valid_acc]
    resid_acc = ya - xa @ betas
    resid_est = ye - xe @ betas
    sigma = resid_est.std(axis=0, ddof=1)
    n_acc = resid_acc.shape[0]
    with np.errstate(divide="ignore", invalid="ignore"):
        score = resid_acc.sum(axis=0) / (sigma * math.sqrt(n_acc))
    score = np.where(np.isfinite(score), score, np.nan)
    return pd.Series(score, index=sec_rets.columns, dtype=float)


def _causal_z_scalar(series: pd.Series, pos: int, window: int = 756, min_obs: int = 126) -> float:
    start = max(0, pos - window + 1)
    hist = series.iloc[start : pos + 1].dropna()
    if len(hist) < min_obs:
        return float("nan")
    std = float(hist.std(ddof=1))
    if std <= 1e-12:
        return 0.0
    val = float(series.iloc[pos])
    if not np.isfinite(val):
        return float("nan")
    return float(np.clip((val - float(hist.mean())) / std, -Z_CLIP, Z_CLIP))


def _macro_fixed_6m_at_pos(macro_daily: pd.DataFrame, sectors: list[str], pos: int) -> pd.Series:
    """Lot 5 `macro_fixed_6m` strictly at index `pos`."""
    if pos < 252:
        return pd.Series(np.nan, index=sectors, dtype=float)
    d6_cuau = macro_daily["log_cu_au"].diff(126)
    d6_curve = macro_daily["curve_10y2y"].diff(126)
    d6_brent = macro_daily["log_brent"].diff(126)
    d6_r10 = macro_daily["rate_10y"].diff(126)
    d6_cred = macro_daily["credit_baa"].diff(126)
    d6_vol = macro_daily["vol_stress"].diff(126)

    vec = np.array(
        [
            0.5 * (_causal_z_scalar(d6_cuau, pos) + _causal_z_scalar(d6_curve, pos)),
            _causal_z_scalar(d6_brent, pos),
            _causal_z_scalar(d6_r10, pos),
            0.5 * (_causal_z_scalar(d6_cred, pos) + _causal_z_scalar(d6_vol, pos)),
        ],
        dtype=float,
    )
    if not np.isfinite(vec).all():
        return pd.Series(np.nan, index=sectors, dtype=float)
    mat = np.asarray([THEORETICAL_MACRO_MATRIX[s] for s in sectors], dtype=float)
    return pd.Series(mat @ vec, index=sectors, dtype=float)


def _macro_beta_credit_baa_at_pos(
    sec_levels: pd.DataFrame,
    parent_level: pd.Series,
    macro_daily: pd.DataFrame,
    pos: int,
    *,
    win_days: int = 756,
) -> pd.Series:
    """Lot 5 `macro_beta_credit_baa`: 3Y 5-day Ridge beta to BAA credit spread x 63d BAA change."""
    sectors = list(sec_levels.columns)
    if pos < win_days:
        return pd.Series(np.nan, index=sectors, dtype=float)

    log_rs = np.log(sec_levels.div(parent_level, axis=0))
    rel_5d = log_rs.diff(5)
    fac_5d = macro_daily[list(MACRO_BETA_COLS)].diff(5)

    sample_idx = np.arange(pos, pos - win_days, -5)[::-1]
    x_raw = fac_5d.iloc[sample_idx].to_numpy(dtype=float)
    y_raw = rel_5d.iloc[sample_idx].to_numpy(dtype=float)
    mask = np.isfinite(x_raw).all(axis=1) & np.isfinite(y_raw).all(axis=1)
    if int(mask.sum()) < 45:
        return pd.Series(np.nan, index=sectors, dtype=float)

    xm = x_raw[mask]
    ym = y_raw[mask]
    mu_x = xm.mean(axis=0)
    sd_x = xm.std(axis=0, ddof=1)
    sd_x = np.where(sd_x > 1e-12, sd_x, 1.0)
    xs = (xm - mu_x) / sd_x
    xc = np.column_stack([np.ones(len(xs)), xs])
    pen = np.diag([0.0] + [5.0] * xs.shape[1])
    betas = np.linalg.solve(xc.T @ xc + pen, xc.T @ ym)[1:, :] / sd_x[:, None]

    cred_idx = MACRO_BETA_COLS.index("credit_baa")
    d3_cred = float(macro_daily["credit_baa"].diff(63).iloc[pos])
    if not np.isfinite(d3_cred):
        return pd.Series(np.nan, index=sectors, dtype=float)
    return pd.Series(d3_cred * betas[cred_idx, :], index=sectors, dtype=float)


def _estimate_rbsa_base_weights(
    sec_rets: pd.DataFrame,
    parent_rets: pd.Series,
    pos: int,
    *,
    window: int = 126,
) -> np.ndarray:
    """Exploratory Quality-C causal Sharpe RBSA cap-weights (`w >= 0`, `sum(w) = 1`, strictly <= pos)."""
    n = sec_rets.shape[1]
    w0 = np.full(n, 1.0 / n, dtype=float)
    start_i = max(1, pos - window + 1)
    x_mat = sec_rets.iloc[start_i : pos + 1].to_numpy(dtype=float)
    y_vec = parent_rets.iloc[start_i : pos + 1].to_numpy(dtype=float)
    mask = np.isfinite(x_mat).all(axis=1) & np.isfinite(y_vec)
    x_mat, y_vec = x_mat[mask], y_vec[mask]
    if len(y_vec) < 40:
        return w0

    def obj(w: np.ndarray) -> float:
        diff = x_mat @ w - y_vec
        return float(diff @ diff) + 1e-6 * float(np.sum((w - w0) ** 2))

    def grad(w: np.ndarray) -> np.ndarray:
        diff = x_mat @ w - y_vec
        return 2.0 * (x_mat.T @ diff) + 2e-6 * (w - w0)

    res = minimize(
        obj,
        w0,
        jac=grad,
        method="SLSQP",
        bounds=[(0.0, 1.0)] * n,
        constraints={"type": "eq", "fun": lambda w: float(np.sum(w)) - 1.0},
        options={"ftol": 1e-12},
    )
    w_est = np.clip(res.x, 0.0, 1.0)
    total = float(w_est.sum())
    return (w_est / total) if total > 1e-12 else w0


def _normalize_or_fallback(raw: np.ndarray, base: np.ndarray) -> tuple[np.ndarray, bool]:
    clean = np.where(np.isfinite(raw) & (raw > 0.0), raw, 0.0)
    total = float(clean.sum())
    if total <= 1e-12:
        b = np.where(np.isfinite(base) & (base > 0.0), base, 0.0)
        bsum = float(b.sum())
        if bsum <= 1e-12:
            return np.full(len(base), 1.0 / len(base), dtype=float), True
        return b / bsum, True
    return clean / total, False


def _apply_unbounded_weighting(
    base: np.ndarray,
    danger_z: np.ndarray,
    attract_z: np.ndarray,
    method: SectorRotationMethod,
) -> tuple[np.ndarray, bool]:
    """Apply validated unbounded weighting rule (`w_i >= 0`, `sum(w_i) = 1`, zero artificial caps/floors)."""
    n = len(base)
    if method == "bottom3":
        order = np.argsort(danger_z, kind="mergesort")
        mask = np.ones(n, dtype=float)
        mask[order[:BOTTOM_K]] = 0.0
        return _normalize_or_fallback(base * mask, base)

    eligible = danger_z > DANGER_THRESHOLD
    if method == "conditional":
        return _normalize_or_fallback(base * eligible.astype(float), base)

    if method == "dual":
        if not eligible.any():
            return _normalize_or_fallback(np.zeros_like(base), base)
        max_a = float(np.max(attract_z[eligible]))
        shifted = np.where(eligible, np.clip(DUAL_LAMBDA * (attract_z - max_a), -50.0, 0.0), -50.0)
        raw = np.where(eligible, base * np.exp(shifted), 0.0)
        return _normalize_or_fallback(raw, base)

    raise ValueError(f"Méthode de pondération non supportée : {method}")


def _evaluate_at_pos(
    *,
    sec_levels: pd.DataFrame,
    parent_level: pd.Series,
    style_vg: pd.Series,
    other_sec_rets: pd.DataFrame,
    other_parent_rets: pd.Series,
    macro_daily: pd.DataFrame,
    pos: int,
    method: SectorRotationMethod,
    base: SectorRotationBase,
) -> dict[str, Any]:
    sectors = list(sec_levels.columns)
    cutoff_ts = sec_levels.index[pos]

    sec_rets = sec_levels.pct_change(fill_method=None)
    par_rets = parent_level.pct_change(fill_method=None)

    # 1. Local Residual Momentum (12-1M on mkt, 6M on mkt + style_vg)
    rmom_12_1 = _residual_momentum_at_pos(
        sec_rets,
        pd.DataFrame({"mkt": par_rets}, index=sec_levels.index),
        pos,
        accum_days=252,
        skip_days=21,
        est_days=252,
    )
    rmom_style_6m = _residual_momentum_at_pos(
        sec_rets,
        pd.DataFrame({"mkt": par_rets, "style_vg": style_vg}, index=sec_levels.index),
        pos,
        accum_days=126,
        skip_days=0,
        est_days=252,
    )

    # 2. Transatlantic Confirmation (strictly <= cutoff_ts on the other continent)
    other_pos = int(other_sec_rets.index.searchsorted(cutoff_ts, side="right")) - 1
    if other_pos < 530:
        raise ValueError(f"Historique transatlantique insuffisant au {cutoff_ts.date().isoformat()}")
    intl_other_rmom = _residual_momentum_at_pos(
        other_sec_rets,
        pd.DataFrame({"mkt": other_parent_rets}, index=other_sec_rets.index),
        other_pos,
        accum_days=252,
        skip_days=21,
        est_days=252,
    ).reindex(sectors)

    # 3. Zero-Revision Daily Market Macro (BAA credit rolling beta + Fixed 6M matrix)
    macro_cred = _macro_beta_credit_baa_at_pos(sec_levels, parent_level, macro_daily, pos)
    macro_fix = _macro_fixed_6m_at_pos(macro_daily, sectors, pos)

    # Cross-sectional z-scores
    z_rmom = _cross_z(rmom_12_1)
    z_rmom_style = _cross_z(rmom_style_6m)
    z_intl = _cross_z(intl_other_rmom)
    z_mcred = _cross_z(macro_cred)
    z_mfix = _cross_z(macro_fix)

    # Check completeness
    for label, ser in (
        ("rmom_mkt_12_1m", z_rmom),
        ("rmom_mkt_style_6m", z_rmom_style),
        ("intl_other_rmom_12_1m", z_intl),
        ("macro_beta_credit_baa", z_mcred),
        ("macro_fixed_6m", z_mfix),
    ):
        if ser.isna().any():
            raise ValueError(f"Signal incomplet ({label}) au {cutoff_ts.date().isoformat()}")

    # Frozen Lot 8–11 Composite Formulas
    danger_raw = 0.35 * z_rmom + 0.30 * z_intl + 0.20 * z_mcred + 0.15 * z_mfix
    attract_raw = 0.30 * z_rmom + 0.20 * z_rmom_style + 0.25 * z_intl + 0.15 * z_mcred + 0.10 * z_mfix
    macro_blend_z = _cross_z((0.20 / 0.35) * z_mcred + (0.15 / 0.35) * z_mfix)

    danger_z = _cross_z(danger_raw)
    attract_z = _cross_z(attract_raw)

    # Base weights
    if base == "ew":
        base_w = np.full(len(sectors), 1.0 / len(sectors), dtype=float)
    else:
        base_w = _estimate_rbsa_base_weights(sec_rets, par_rets, pos, window=126)

    target_w, fallback = _apply_unbounded_weighting(
        base_w,
        danger_z.to_numpy(dtype=float),
        attract_z.to_numpy(dtype=float),
        method,
    )

    return {
        "cutoff": cutoff_ts.date().isoformat(),
        "z_rmom": z_rmom,
        "z_intl": z_intl,
        "z_macro": macro_blend_z,
        "danger_z": danger_z,
        "attract_z": attract_z,
        "base_w": pd.Series(base_w, index=sectors, dtype=float),
        "target_w": pd.Series(target_w, index=sectors, dtype=float),
        "fallback": fallback,
    }


def _classify_decision(target_pct: float, active_pts: float) -> tuple[SectorDecision, str]:
    if target_pct <= 1e-6:
        return "exclude", "🔴 Exclure"
    if active_pts >= 0.5:
        return "overweight", "🟢 Surpondérer"
    if active_pts <= -0.5:
        return "underweight", "🟠 Sous-pondérer"
    return "neutral", "⚪ Neutre"


def _build_changes_summary(
    curr_w: pd.Series,
    prev_w: pd.Series | None,
    prev_cutoff: str | None,
) -> str:
    if prev_w is None or prev_cutoff is None:
        return "Premier point d'observation (pas de mois précédent comparable)."
    curr_excl = {k for k, v in curr_w.items() if float(v) <= 1e-8}
    prev_excl = {k for k, v in prev_w.items() if float(v) <= 1e-8}
    newly_excl = [SECTOR_LABELS_FR[k] for k in SECTOR_ORDER if k in (curr_excl - prev_excl)]
    reentered = [SECTOR_LABELS_FR[k] for k in SECTOR_ORDER if k in (prev_excl - curr_excl)]

    parts: list[str] = []
    if newly_excl:
        parts.append(f"Nouvelles exclusions : {', '.join(newly_excl)}")
    if reentered:
        parts.append(f"Réintégrations : {', '.join(reentered)}")

    deltas = (curr_w - prev_w) * 100.0
    max_key = str(deltas.abs().idxmax())
    max_delta = float(deltas.loc[max_key])
    if abs(max_delta) >= 0.5:
        parts.append(f"Plus fort mouvement : {SECTOR_LABELS_FR[max_key]} ({max_delta:+.1f} pts)")
    if not parts:
        return f"Allocation stable vs {prev_cutoff} (aucune variation ≥ 0,5 pt)."
    return f"Vs {prev_cutoff} — " + " · ".join(parts) + "."


def _compute_data_hash(
    *,
    region: SectorRotationRegion,
    method: SectorRotationMethod,
    base: SectorRotationBase,
    cutoff: str,
    sec_levels: pd.DataFrame,
    parent_level: pd.Series,
    macro_daily: pd.DataFrame,
    pos: int,
) -> str:
    payload = {
        "model_version": MODEL_VERSION,
        "region": region,
        "method": method,
        "base": base,
        "cutoff": cutoff,
        "sectors": {k: round(float(sec_levels.iloc[pos][k]), 6) for k in sec_levels.columns},
        "parent": round(float(parent_level.iloc[pos]), 6),
        "macro": {
            k: (round(float(macro_daily.iloc[pos][k]), 6) if np.isfinite(macro_daily.iloc[pos][k]) else None)
            for k in macro_daily.columns
        },
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _round_pct_exact_100(weights: pd.Series) -> dict[str, float]:
    """Round non-negative weights (sum = 1.0) to 2-decimal percentages summing to exactly 100.00."""
    raw = {k: max(0.0, float(v)) * 100.0 for k, v in weights.items()}
    rounded = {k: round(v, 2) for k, v in raw.items()}
    total = round(sum(rounded.values()), 2)
    diff = round(100.0 - total, 2)
    if abs(diff) >= 0.01:
        positive_keys = [k for k, v in raw.items() if v > 0.0]
        if positive_keys:
            anchor = max(positive_keys, key=lambda k: raw[k])
            rounded[anchor] = round(rounded[anchor] + diff, 2)
    return rounded


def compute_sector_rotation(
    region: SectorRotationRegion = "US",
    *,
    method: SectorRotationMethod = "dual",
    base: SectorRotationBase = "capw",
    as_of: str | None = None,
) -> SectorRotationResponse:
    """Compute the validated Lot 11 GICS Sector Rotation allocation for `US` or `EU`."""
    if region not in REGION_CONFIG:
        raise ValueError(f"Région non supportée : {region} (attendu : US ou EU)")
    if method not in METHOD_LABELS:
        raise ValueError(f"Méthode non supportée : {method}")
    if base not in BASE_QUALITY_NOTES:
        raise ValueError(f"Base de pondération non supportée : {base}")

    cache_key = (store.cache_generation(), region, method, base, as_of)
    now = time.monotonic()
    with _ROT_LOCK:
        cached = _ROT_CACHE.get(cache_key)
        if cached is not None and now - cached[0] < _CACHE_TTL_SECONDS:
            return cached[1]

    as_of_ts = pd.Timestamp(as_of) if as_of else None
    cfg = REGION_CONFIG[region]
    other_region: SectorRotationRegion = cfg["other_region"]

    sec_levels, parent_level, style_vg, warnings = _load_region_panel(region, as_of_ts=as_of_ts)
    other_sec_levels, other_parent_level, _, _ = _load_region_panel(other_region, as_of_ts=as_of_ts)
    macro_daily = _load_macro_panel(region, sec_levels.index, as_of_ts=as_of_ts)

    other_sec_rets = other_sec_levels.pct_change(fill_method=None)
    other_parent_rets = other_parent_level.pct_change(fill_method=None)

    pos = len(sec_levels) - 1
    if pos < 760:
        raise ValueError(
            f"Historique insuffisant pour le préchauffage 3 ans ({pos} séances <= {sec_levels.index[pos].date().isoformat()})."
        )

    curr = _evaluate_at_pos(
        sec_levels=sec_levels,
        parent_level=parent_level,
        style_vg=style_vg,
        other_sec_rets=other_sec_rets,
        other_parent_rets=other_parent_rets,
        macro_daily=macro_daily,
        pos=pos,
        method=method,
        base=base,
    )

    # Previous calendar month-end snapshot for delta & change explanation
    curr_ts = sec_levels.index[pos]
    month_start = pd.Timestamp(year=curr_ts.year, month=curr_ts.month, day=1)
    prev_candidates = np.where(sec_levels.index < month_start)[0]
    prev_eval: dict[str, Any] | None = None
    if len(prev_candidates) > 0:
        prev_pos = int(prev_candidates[-1])
        if prev_pos >= 760:
            try:
                prev_eval = _evaluate_at_pos(
                    sec_levels=sec_levels,
                    parent_level=parent_level,
                    style_vg=style_vg,
                    other_sec_rets=other_sec_rets,
                    other_parent_rets=other_parent_rets,
                    macro_daily=macro_daily,
                    pos=prev_pos,
                    method=method,
                    base=base,
                )
            except ValueError:
                prev_eval = None

    base_pcts = _round_pct_exact_100(curr["base_w"])
    target_pcts = _round_pct_exact_100(curr["target_w"])
    prev_pcts = _round_pct_exact_100(prev_eval["target_w"]) if prev_eval is not None else None

    rows: list[SectorRotationRow] = []
    for key in SECTOR_ORDER:
        bw_pct = base_pcts[key]
        tw_pct = target_pcts[key]
        active_pts = round(tw_pct - bw_pct, 2)
        prev_pct = prev_pcts[key] if prev_pcts is not None else None
        chg_pts = round(tw_pct - prev_pct, 2) if prev_pct is not None else None
        dec_code, dec_label = _classify_decision(tw_pct, active_pts)

        rows.append(
            SectorRotationRow(
                sector_key=key,
                sector_label=SECTOR_LABELS_FR[key],
                series_id=cfg["sectors"][key],
                momentum_score=_z_to_score100(float(curr["z_rmom"][key])),
                intl_score=_z_to_score100(float(curr["z_intl"][key])),
                macro_score=_z_to_score100(float(curr["z_macro"][key])),
                danger_score=_z_to_score100(float(curr["danger_z"][key])),
                attractiveness_score=_z_to_score100(float(curr["attract_z"][key])),
                danger_z=round(float(curr["danger_z"][key]), 4),
                attractiveness_z=round(float(curr["attract_z"][key]), 4),
                base_weight_pct=bw_pct,
                target_weight_pct=tw_pct,
                active_weight_pts=active_pts,
                prev_target_weight_pct=prev_pct,
                weight_change_pts=chg_pts,
                decision=dec_code,
                decision_label=dec_label,
            )
        )

    # Sort cleanly: active holdings by target weight desc, then excluded by danger score desc
    rows.sort(key=lambda r: (r.target_weight_pct > 0.0, r.target_weight_pct, r.danger_z), reverse=True)

    tw_arr = curr["target_w"].to_numpy(dtype=float)
    bw_arr = curr["base_w"].to_numpy(dtype=float)
    hhi = float(np.sum(tw_arr**2))
    eff_n = (1.0 / hhi) if hhi > 1e-12 else 0.0
    active_share = 0.5 * float(np.sum(np.abs(tw_arr - bw_arr))) * 100.0
    excluded_labels = [r.sector_label for r in rows if r.decision == "exclude"]
    n_excluded = len(excluded_labels)

    if curr["fallback"]:
        warnings.append(
            "Fallback activé : tous les secteurs dépassaient le seuil de danger ; retour temporaire aux poids de base."
        )

    data_hash = _compute_data_hash(
        region=region,
        method=method,
        base=base,
        cutoff=curr["cutoff"],
        sec_levels=sec_levels,
        parent_level=parent_level,
        macro_daily=macro_daily,
        pos=pos,
    )

    summary = SectorRotationSummary(
        region=region,
        region_label=cfg["label"],
        currency=cfg["currency"],
        benchmark_id=cfg["benchmark_id"],
        method=method,
        method_label=METHOD_LABELS[method],
        base=base,
        base_quality_note=BASE_QUALITY_NOTES[base],
        as_of_cutoff=curr["cutoff"],
        prev_cutoff=prev_eval["cutoff"] if prev_eval is not None else None,
        n_sectors=len(rows),
        n_held=len(rows) - n_excluded,
        n_excluded=n_excluded,
        excluded_sectors=excluded_labels,
        max_weight_pct=round(float(np.max(tw_arr)) * 100.0, 2),
        max_active_gap_pts=round(float(np.max(np.abs(tw_arr - bw_arr))) * 100.0, 2),
        active_share_pct=round(active_share, 2),
        hhi=round(hhi, 4),
        effective_n=round(eff_n, 2),
        fallback_triggered=bool(curr["fallback"]),
        changes_summary=_build_changes_summary(
            curr["target_w"],
            prev_eval["target_w"] if prev_eval is not None else None,
            prev_eval["cutoff"] if prev_eval is not None else None,
        ),
        model_version=MODEL_VERSION,
        data_hash=data_hash,
    )
    response = SectorRotationResponse(summary=summary, rows=rows, warnings=warnings)
    with _ROT_LOCK:
        _ROT_CACHE[cache_key] = (now, response)
    return response


def _fmt_signed_score(val: float) -> str:
    return f"{val:+.0f}"


def build_sector_rotation_panels(
    region: SectorRotationRegion,
    *,
    method: SectorRotationMethod = "dual",
    base: SectorRotationBase = "capw",
    as_of: str | None = None,
) -> list[TerminalPanel]:
    """Build standard TerminalPanel widgets (KPI strip + 11-sector allocation table) for Markets -> Sectors."""
    res = compute_sector_rotation(region=region, method=method, base=base, as_of=as_of)
    s = res.summary

    excl_text = ", ".join(s.excluded_sectors) if s.excluded_sectors else "Aucun"
    top_row = res.rows[0] if res.rows else None

    kpis = [
        KpiItem(
            id="rot_excluded",
            label="Secteurs exclus (0 %)",
            value=float(s.n_excluded),
            formatted=f"{s.n_excluded} / {s.n_sectors}",
            delta_formatted=excl_text,
            delta_tone="negative" if s.n_excluded > 0 else "positive",
            date=s.as_of_cutoff,
            frequency="J",
            custom=True,
        ),
        KpiItem(
            id="rot_top_weight",
            label="Poids max (sans borne)",
            value=s.max_weight_pct,
            formatted=f"{s.max_weight_pct:.1f} %",
            delta_formatted=top_row.sector_label if top_row else None,
            delta_tone="neutral",
            currency=s.currency,
            date=s.as_of_cutoff,
            frequency="J",
            custom=True,
        ),
        KpiItem(
            id="rot_active_share",
            label="Active Share",
            value=s.active_share_pct,
            formatted=f"{s.active_share_pct:.1f} %",
            delta_formatted=f"Écart max {s.max_active_gap_pts:.1f} pts",
            delta_tone="neutral",
            date=s.as_of_cutoff,
            frequency="J",
            custom=True,
        ),
        KpiItem(
            id="rot_eff_n",
            label="Nb effectif (1/HHI)",
            value=s.effective_n,
            formatted=f"{s.effective_n:.2f}",
            delta_formatted=f"{s.n_held} détenus · HHI {s.hhi:.3f}",
            delta_tone="neutral",
            date=s.as_of_cutoff,
            frequency="J",
            custom=True,
        ),
        KpiItem(
            id="rot_model",
            label="Modèle validé (Lot 11)",
            value=None,
            formatted="M3 Dual" if method == "dual" else ("Cond. −0,5" if method == "conditional" else "Bottom 3"),
            delta_formatted=f"Base {'RBSA (Qual. C)' if base == 'capw' else 'EW (Qual. A)'}",
            delta_tone="positive",
            currency=s.currency,
            date=s.as_of_cutoff,
            frequency="J",
            custom=True,
        ),
    ]

    table_rows: list[TableRow] = []
    for r in res.rows:
        table_rows.append(
            TableRow(
                id=r.sector_key,
                cells={
                    "sector": r.sector_label,
                    "momentum": _fmt_signed_score(r.momentum_score),
                    "intl": _fmt_signed_score(r.intl_score),
                    "macro": _fmt_signed_score(r.macro_score),
                    "danger": _fmt_signed_score(r.danger_score),
                    "attract": _fmt_signed_score(r.attractiveness_score),
                    "base_w": r.base_weight_pct,
                    "target_w": r.target_weight_pct,
                    "active_w": r.active_weight_pts,
                    "chg_1m": r.weight_change_pts,
                    "decision": r.decision_label,
                },
            )
        )

    kpi_panel = TerminalPanel(
        id="sec_rotation_kpis",
        title=f"Modèle d'Allocation Sectorielle GICS — {s.region_label}",
        subtitle=f"{s.method_label} · Sans bornage (w ≥ 0, ∑w = 1) · {s.changes_summary}",
        kind="kpi_strip",
        span=12,
        custom=True,
        currency=s.currency,
        kpis=kpis,
    )

    table_panel = TerminalPanel(
        id="sec_rotation_table",
        title=f"Tableau d'Allocation Sectorielle ({s.region_label})",
        subtitle=(
            f"Cutoff {s.as_of_cutoff} · Scores −100 à +100 · {s.base_quality_note} · "
            f"Empreinte {s.data_hash[:10]}"
        ),
        kind="table",
        span=12,
        custom=True,
        currency=s.currency,
        table_columns=[
            TableColumn(key="sector", label="Secteur GICS", align="left", kind="text"),
            TableColumn(key="momentum", label="Mom. Rés.", align="right", kind="text"),
            TableColumn(key="intl", label="Intl", align="right", kind="text"),
            TableColumn(key="macro", label="Macro", align="right", kind="text"),
            TableColumn(key="danger", label="Danger (M3)", align="right", kind="text"),
            TableColumn(key="attract", label="Attract.", align="right", kind="text"),
            TableColumn(key="base_w", label="Poids Base", align="right", kind="percent"),
            TableColumn(key="target_w", label="Poids Cible", align="right", kind="percent"),
            TableColumn(key="active_w", label="Écart Actif", align="right", kind="delta_percent"),
            TableColumn(key="chg_1m", label="Δ 1M", align="right", kind="delta_percent"),
            TableColumn(key="decision", label="Décision", align="left", kind="badge"),
        ],
        table_rows=table_rows,
    )
    return [kpi_panel, table_panel]
