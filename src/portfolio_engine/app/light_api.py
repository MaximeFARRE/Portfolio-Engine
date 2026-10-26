"""Lightweight FastAPI application for Vercel Serverless and Cloud Live Operations.

Contains zero heavy scientific dependencies (no pyarrow, scipy, duckdb C-extensions).
Exclusively serves static SPA UI, market monitors, Supabase live portfolios, and protected runners.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from portfolio_engine.app.assets_data import (
    ASSET_DATABASE,
    PRESET_PORTFOLIOS,
)
from portfolio_engine.app.light_macro import (
    as_timeseries,
    calendar_change,
    fetch_fred_series,
    latest,
    period_points,
    simple_indicator,
)
from portfolio_engine.app.schemas import (
    AdjustCashRequest,
    CreateFundRequest,
    EconomicCalendarDay,
    EconomicEventItem,
    EconomicCalendarResponse,
    FearAndGreedComponent,
    FearAndGreedHistoricalPoint,
    ExecuteTradeRequest,
    FearAndGreedResponse,
    FundFixingRequest,
    MacroRegimeAnalysis,
    MonetaryPolicyHistoryResponse,
    RebalanceFundRequest,
    RunEodPipelineRequest,
    VixHistoryResponse,
    YieldCurveHistoryResponse,
)
from portfolio_engine.portfolio.managed import (
    MandateRules,
    UcitsMode,
    adjust_fund_cash,
    create_managed_portfolio,
    evaluate_strategy_rebalance_trigger,
    execute_fund_trade,
    execute_portfolio_rebalance,
    get_portfolio_live_status,
    list_managed_portfolios,
    record_daily_nav_fixing,
)
from portfolio_engine.portfolio.storage import (
    DuckDBPortfolioStore,
    PortfolioStorage,
    PostgresPortfolioStore,
)

logger = logging.getLogger(__name__)

# ============================================================================
# 1. Configuration & Initialisation
# ============================================================================

app = FastAPI(
    title="Portfolio Engine Studio Cloud API",
    description="Lightweight serverless runtime for live paper portfolios and reporting.",
    version="0.1.1",
)

# CORS hardening: Restrict origins based on environment
raw_origins = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:8000,http://127.0.0.1:8000,http://localhost:3000",
)
allowed_origins = [o.strip() for o in raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"^https:\/\/.*\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


def get_portfolio_store() -> PortfolioStorage:
    """Provide configured PortfolioStorage (PostgreSQL in cloud, DuckDB in local/fallback)."""
    db_url = os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    is_production = os.getenv("ENVIRONMENT", "").lower() == "production" or bool(
        os.getenv("VERCEL")
    )
    if db_url:
        try:
            return PostgresPortfolioStore(db_url)
        except Exception as exc:
            if is_production:
                logger.exception("Production portfolio database connection failed")
                raise HTTPException(
                    status_code=503,
                    detail="Portfolio storage is temporarily unavailable.",
                ) from exc
            logger.warning(
                "Failed to connect to PostgresPortfolioStore (%s), "
                "falling back to local DuckDB",
                exc,
            )
    elif is_production:
        raise HTTPException(
            status_code=503,
            detail="Portfolio storage is not configured.",
        )

    from portfolio_engine.data.store import get_default_datastore

    return DuckDBPortfolioStore(get_default_datastore())


def verify_live_write_access(
    authorization: str | None = Header(None),
    x_cron_secret: str | None = Header(None),
) -> str:
    """Security dependency: verify authorization for mutating live operations."""
    cron_secret = os.getenv("CRON_SECRET")
    if cron_secret and x_cron_secret and secrets.compare_digest(
        x_cron_secret, cron_secret
    ):
        return "cron_scheduler"

    # Allow local development mode when explicitly configured
    env = os.getenv("ENVIRONMENT", "").lower()
    if env in ("development", "local", "dev") or os.getenv("DEV_MODE") == "1":
        return "local_developer"

    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        if service_role_key and secrets.compare_digest(token, service_role_key):
            return "service_role"

        supabase_url = os.getenv("SUPABASE_URL", "").rstrip("/")
        supabase_anon_key = os.getenv("SUPABASE_ANON_KEY", "")
        if supabase_url and supabase_anon_key and token:
            try:
                response = httpx.get(
                    f"{supabase_url}/auth/v1/user",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "apikey": supabase_anon_key,
                    },
                    timeout=5.0,
                )
                if response.status_code == 200 and response.json().get("id"):
                    return "authenticated_user"
            except (httpx.HTTPError, ValueError):
                logger.warning("Supabase user-token verification failed")

    raise HTTPException(
        status_code=401,
        detail="Accès refusé : une session authentifiée ou un jeton d'autorisation est obligatoire pour modifier l'état live.",
    )


def verify_cron_secret(
    authorization: str | None = Header(None),
    x_cron_secret: str | None = Header(None),
) -> str:
    """Security dependency: authenticate cron trigger requests via CRON_SECRET."""
    configured_secret = os.getenv("CRON_SECRET")
    if not configured_secret:
        env = os.getenv("ENVIRONMENT", "").lower()
        if env in ("development", "local", "dev") or os.getenv("DEV_MODE") == "1":
            return "dev_cron"
        raise HTTPException(
            status_code=500,
            detail="Server configuration error: CRON_SECRET is not configured.",
        )

    # 1. Bearer token (standard Vercel Cron header)
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        if secrets.compare_digest(token, configured_secret):
            return "vercel_cron"

    # 2. Direct x-cron-secret header
    if x_cron_secret and secrets.compare_digest(
        x_cron_secret.strip(), configured_secret
    ):
        return "custom_cron"

    raise HTTPException(
        status_code=401,
        detail="Unauthorized: invalid or missing cron secret.",
    )


# ============================================================================
# 2. Endpoints Généraux & Catalogues
# ============================================================================

@app.get("/api/health")
def api_health() -> dict[str, Any]:
    """Cloud health check status."""
    storage_type = "PostgresPortfolioStore" if (os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")) else "DuckDBPortfolioStore"
    return {
        "status": "ok",
        "version": "0.1.1",
        "engine": "Portfolio-Engine-Cloud",
        "storage": storage_type,
        "cloud_mode": True,
    }


@app.get("/api/assets")
def api_list_assets() -> list[Any]:
    """Curated asset universe."""
    return ASSET_DATABASE


@app.get("/api/presets")
def api_list_presets() -> list[Any]:
    """Preconfigured benchmark and allocation templates."""
    return PRESET_PORTFOLIOS


_CLOUD_MACRO_SERIES = (
    ("T10Y2Y", "Écart 10Y - 2Y", "Taux & Courbe", "%", "Journalier"),
    ("T10Y3M", "Écart 10Y - 3M", "Taux & Courbe", "%", "Journalier"),
    ("DGS10", "Rendement du Trésor US 10 Ans", "Taux & Courbe", "%", "Journalier"),
    ("DGS2", "Rendement du Trésor US 2 Ans", "Taux & Courbe", "%", "Journalier"),
    ("DFII10", "Taux Réel US 10 Ans", "Taux & Courbe", "%", "Journalier"),
    ("FEDFUNDS", "Taux Directeur FED", "Politique Monétaire", "%", "Mensuel"),
    ("CPIAUCSL", "Indice des Prix à la Consommation", "Inflation", "Indice", "Mensuel"),
    ("T5YIE", "Anticipations d'Inflation à 5 Ans", "Inflation", "%", "Journalier"),
    ("INDPRO", "Production Industrielle US", "Croissance", "Indice", "Mensuel"),
    ("UNRATE", "Taux de Chômage US", "Croissance", "%", "Mensuel"),
    ("VIXCLS", "Volatilité CBOE (VIX)", "Volatilité", "Points", "Journalier"),
    ("BAMLH0A0HYM2", "Spread High Yield US", "Crédit & Liquidité", "%", "Journalier"),
)


def _latest_indicator_value(
    indicators: list[dict[str, Any]], series_id: str
) -> float | None:
    indicator = next(
        (item for item in indicators if item["series_id"] == series_id), None
    )
    return None if indicator is None else indicator.get("latest_value")


@app.get("/api/macro-regimes", response_model=MacroRegimeAnalysis)
def api_macro_regimes() -> dict[str, Any]:
    """Serve current FRED macro data without DuckDB or scientific dependencies."""
    indicators = [simple_indicator(*spec) for spec in _CLOUD_MACRO_SERIES]
    values = {
        series_id: _latest_indicator_value(indicators, series_id)
        for series_id, *_ in _CLOUD_MACRO_SERIES
    }
    required = ("T10Y2Y", "T10Y3M", "CPIAUCSL", "T5YIE", "INDPRO", "UNRATE")
    missing = [series_id for series_id in required if values[series_id] is None]
    if missing:
        return {
            "growth_status": "Indisponible",
            "inflation_status": "Indisponible",
            "active_quadrant": "unavailable",
            "quadrant_label": "Régime macro indisponible",
            "quadrant_description": "Séries FRED indisponibles : " + ", ".join(missing),
            "favorable_assets": [],
            "unfavorable_assets": [],
            "data_status": "partial",
            "unavailability_reason": (
                "Le fournisseur FRED n'a pas répondu pour toutes les séries requises."
            ),
            "indicators": indicators,
        }

    curve = float(values["T10Y2Y"])
    growth_score = (0.2 if curve > 0.3 else -0.3 if curve < 0 else 0.0)
    inflation_score = float(values["T5YIE"]) - 2.0
    expanding = growth_score >= 0.0
    reflating = inflation_score >= 0.0
    quadrant = (
        ("goldilocks", "Régime 1 : Goldilocks & Expansion")
        if expanding and not reflating
        else ("overheating", "Régime 2 : Surchauffe & Reflation")
        if expanding
        else ("stagflation", "Régime 3 : Stagflation")
        if reflating
        else ("deflation", "Régime 4 : Contraction / Déflation")
    )
    return {
        "growth_status": "Expansion" if expanding else "Ralentissement",
        "inflation_status": (
            "Inflation en hausse" if reflating else "Désinflation / modérée"
        ),
        "growth_score": growth_score,
        "inflation_score": inflation_score,
        "active_quadrant": quadrant[0],
        "quadrant_label": quadrant[1],
        "quadrant_description": (
            "Lecture courante fondée sur les séries FRED disponibles."
        ),
        "favorable_assets": (
            ["Actions mondiales", "Crédit IG"]
            if expanding
            else ["Obligations souveraines", "Monétaire"]
        ),
        "unfavorable_assets": ["Cash"] if expanding else ["Actions cycliques"],
        "yield_curve_spread_10y_2y": curve,
        "yield_curve_inverted": curve < 0.0,
        "fed_funds_rate": values["FEDFUNDS"],
        "vix_index": values["VIXCLS"],
        "credit_spread_hy": values["BAMLH0A0HYM2"],
        "real_yield_10y": values["DFII10"],
        "financial_stress_alert": bool(
            (values["VIXCLS"] or 0.0) > 25.0
            or (values["BAMLH0A0HYM2"] or 0.0) > 5.5
        ),
        "indicators": indicators,
    }


@app.post("/api/macro-regimes/refresh")
def api_refresh_macro_regimes(start_year: int = 1960) -> dict[str, Any]:
    """Preserve PIT safety: cloud data is current FRED, not ALFRED vintages."""
    return {
        "status": "REQUIRES_EXPLICIT_VINTAGES",
        "earliest_requested_year": start_year,
        "message": (
            "Le rafraîchissement PIT ALFRED reste réservé au moteur de recherche local."
        ),
    }


def _round_change(value: float | None) -> float | None:
    return round(value, 2) if value is not None else None


@app.get("/api/vix-history", response_model=VixHistoryResponse)
def api_vix_history(period: str = "1Y") -> VixHistoryResponse:
    """Return FRED VIX history in the same contract as the local engine."""
    normalized = period.strip().upper()
    try:
        all_points = fetch_fred_series("VIXCLS")
    except (httpx.HTTPError, RuntimeError) as exc:
        return VixHistoryResponse(
            period=normalized,
            regime_label="Données indisponibles",
            regime_color="#94A3B8",
            observations_count=0,
            timeseries=[],
            data_status="unavailable",
            unavailability_reason=str(exc),
        )
    points = period_points(all_points, normalized)
    current_date, current_value = latest(points)
    if current_value < 15:
        label, color = "Complaisance (<15)", "#10B981"
    elif current_value <= 20:
        label, color = "Volatilité normale (15-20)", "#3B82F6"
    elif current_value <= 30:
        label, color = "Tension / nervosité (20-30)", "#F59E0B"
    else:
        label, color = "Panique / stress extrême (>30)", "#EF4444"
    return VixHistoryResponse(
        current_value=round(current_value, 2),
        current_date=current_date.isoformat(),
        period=normalized,
        period_avg=round(sum(value for _, value in points) / len(points), 2),
        period_min=round(min(value for _, value in points), 2),
        period_max=round(max(value for _, value in points), 2),
        change_1m=_round_change(calendar_change(all_points, 1)),
        change_1y=_round_change(calendar_change(all_points, 12)),
        regime_label=label,
        regime_color=color,
        observations_count=len(points),
        timeseries=as_timeseries(points),
    )


@app.get("/api/yield-curve-history", response_model=YieldCurveHistoryResponse)
def api_yield_curve_history(period: str = "1Y") -> YieldCurveHistoryResponse:
    """Return FRED curve data without relying on the local DuckDB cache."""
    normalized = period.strip().upper()
    try:
        series = {
            sid: fetch_fred_series(sid)
            for sid in ("T10Y2Y", "T10Y3M", "DGS10", "DGS2")
        }
    except (httpx.HTTPError, RuntimeError) as exc:
        return YieldCurveHistoryResponse(
            period=normalized,
            status_label="Données indisponibles",
            status_color="#94A3B8",
            banking_impact_label="Indisponible",
            banking_impact_color="#94A3B8",
            observations_count=0,
            timeseries=[],
            data_status="unavailable",
            unavailability_reason=str(exc),
        )
    selected = {
        sid: dict(period_points(points, normalized))
        for sid, points in series.items()
    }
    dates = sorted(selected["T10Y2Y"])
    current_date = dates[-1]
    current = selected["T10Y2Y"][current_date]
    inverted = current < 0.0
    if inverted:
        label, color, banking = "Courbe inversée", "#EF4444", "Défavorable"
    elif current <= 0.40:
        label, color, banking = "Courbe plate", "#F59E0B", "Sous pression"
    else:
        label, color, banking = "Courbe pentifiée", "#10B981", "Favorable"
    rows = [
        {
            "date": observed.isoformat(),
            "t10y2y": selected["T10Y2Y"].get(observed),
            "t10y3m": selected["T10Y3M"].get(observed),
            "dgs10": selected["DGS10"].get(observed),
            "dgs2": selected["DGS2"].get(observed),
        }
        for observed in dates
    ]
    values = list(selected["T10Y2Y"].values())
    return YieldCurveHistoryResponse(
        period=normalized,
        current_date=current_date.isoformat(),
        current_t10y2y=round(current, 2),
        current_t10y3m=_round_change(latest(series["T10Y3M"])[1]),
        current_dgs10=_round_change(latest(series["DGS10"])[1]),
        current_dgs2=_round_change(latest(series["DGS2"])[1]),
        is_inverted=inverted,
        status_label=label,
        status_color=color,
        banking_impact_label=banking,
        banking_impact_color=color,
        period_avg_t10y2y=round(sum(values) / len(values), 2),
        period_min_t10y2y=round(min(values), 2),
        period_max_t10y2y=round(max(values), 2),
        change_1m=_round_change(calendar_change(series["T10Y2Y"], 1)),
        change_1y=_round_change(calendar_change(series["T10Y2Y"], 12)),
        observations_count=len(rows),
        timeseries=rows,
    )


@app.get("/api/monetary-policy-history", response_model=MonetaryPolicyHistoryResponse)
def api_monetary_policy_history(period: str = "1Y") -> MonetaryPolicyHistoryResponse:
    """Return policy, nominal and real rate history from FRED."""
    normalized = period.strip().upper()
    try:
        series = {
            sid: fetch_fred_series(sid)
            for sid in ("FEDFUNDS", "DFII10", "DGS10")
        }
    except (httpx.HTTPError, RuntimeError) as exc:
        return MonetaryPolicyHistoryResponse(
            period=normalized,
            policy_stance_label="Données indisponibles",
            policy_stance_color="#94A3B8",
            observations_count=0,
            timeseries=[],
            data_status="unavailable",
            unavailability_reason=str(exc),
        )
    selected = {
        sid: dict(period_points(points, normalized))
        for sid, points in series.items()
    }
    dates = sorted(selected["FEDFUNDS"])
    current_date = dates[-1]
    current_fed = selected["FEDFUNDS"][current_date]
    current_real = latest(series["DFII10"])[1]
    if current_real > 1.75:
        stance, color = "Fortement restrictive", "#EF4444"
    elif current_real >= 0.75:
        stance, color = "Modérément restrictive", "#F59E0B"
    elif current_real >= 0.0:
        stance, color = "Neutre", "#3B82F6"
    else:
        stance, color = "Accommodante", "#10B981"
    rows = [
        {
            "date": observed.isoformat(),
            "fedfunds": selected["FEDFUNDS"].get(observed),
            "real_rate_10y": selected["DFII10"].get(observed),
            "dgs10": selected["DGS10"].get(observed),
        }
        for observed in dates
    ]
    values = list(selected["FEDFUNDS"].values())
    return MonetaryPolicyHistoryResponse(
        period=normalized,
        current_date=current_date.isoformat(),
        current_fedfunds=round(current_fed, 2),
        current_real_rate_10y=round(current_real, 2),
        current_dgs10=_round_change(latest(series["DGS10"])[1]),
        policy_stance_label=stance,
        policy_stance_color=color,
        period_avg_fedfunds=round(sum(values) / len(values), 2),
        period_min_fedfunds=round(min(values), 2),
        period_max_fedfunds=round(max(values), 2),
        change_1m=_round_change(calendar_change(series["FEDFUNDS"], 1)),
        change_1y=_round_change(calendar_change(series["FEDFUNDS"], 12)),
        observations_count=len(rows),
        timeseries=rows,
    )


def _fear_rating(score: float) -> tuple[str, str]:
    if score <= 25:
        return "Extreme Fear", "#EF4444"
    if score <= 45:
        return "Fear", "#F97316"
    if score <= 55:
        return "Neutral", "#EAB308"
    if score <= 75:
        return "Greed", "#84CC16"
    return "Extreme Greed", "#10B981"


@app.get("/api/fear-and-greed", response_model=FearAndGreedResponse)
def api_fear_and_greed(period: str = "1Y") -> FearAndGreedResponse:
    """Serve the public CNN sentiment feed without local scientific dependencies."""
    normalized = period.strip().upper()
    try:
        import json
        from urllib.request import Request, urlopen

        request = Request(
            "https://production.dataviz.cnn.io/index/fearandgreed/graphdata/"
            f"{(date.today() - timedelta(days=366)).isoformat()}",
            headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": "https://www.cnn.com/markets/fear-and-greed",
            },
        )
        with urlopen(request, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
        summary = payload["fear_and_greed"]
        score = float(summary["score"])
        windows = {"1M": 31, "3M": 92, "6M": 184, "1Y": 366, "3Y": 1096}
        cutoff = datetime.now(UTC).timestamp() * 1000 - windows.get(normalized, 366) * 86400000
        history = [
            FearAndGreedHistoricalPoint(
                date=datetime.fromtimestamp(float(point["x"]) / 1000, UTC).date().isoformat(),
                score=round(float(point["y"]), 1),
                rating=str(point.get("rating", "neutral")).lower().replace(" ", "_"),
            )
            for point in payload.get("fear_and_greed_historical", {}).get("data", [])
            if float(point.get("x", 0)) >= cutoff
        ]
        label, color = _fear_rating(score)
        components = []
        for key, name in (
            ("market_momentum_sp500", "Momentum S&P 500"),
            ("stock_price_strength", "Force des prix"),
            ("stock_price_breadth", "Largeur du marché"),
            ("put_call_options", "Ratio Put / Call"),
            ("market_volatility_vix", "Volatilité (VIX)"),
            ("junk_bond_demand", "Demande High Yield"),
            ("safe_haven_demand", "Demande valeurs refuges"),
        ):
            item = payload.get(key) or {}
            if item.get("score") is not None:
                components.append(FearAndGreedComponent(name=name, score=round(float(item["score"]), 1), rating=str(item.get("rating", "neutral")).lower().replace(" ", "_"), description="Source CNN Fear & Greed."))
        scores = [point.score for point in history]
        return FearAndGreedResponse(
            current_score=round(score, 1), current_rating=str(summary.get("rating", "neutral")).lower().replace(" ", "_"), current_rating_label=label, rating_color=color,
            previous_close=float(summary.get("previous_close", score)), avg_7d=round(sum(scores[-5:]) / min(5, len(scores)), 1) if scores else None,
            avg_30d=round(sum(scores[-21:]) / min(21, len(scores)), 1) if scores else None,
            previous_1_year=summary.get("previous_1_year"), updated_at=str(summary.get("timestamp", "")) or None,
            period=normalized, observations_count=len(history), components=components, history=history,
        )
    except (OSError, httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        return FearAndGreedResponse(current_rating="unavailable", current_rating_label="Données indisponibles", rating_color="#94A3B8", period=normalized, observations_count=0, data_status="unavailable", unavailability_reason=str(exc))


_CALENDAR_COUNTRIES = {"US": ("États-Unis", "🇺🇸"), "EU": ("Zone euro", "🇪🇺"), "DE": ("Allemagne", "🇩🇪"), "FR": ("France", "🇫🇷"), "GB": ("Royaume-Uni", "🇬🇧"), "JP": ("Japon", "🇯🇵")}


@app.get("/api/economic-calendar", response_model=EconomicCalendarResponse)
def api_economic_calendar(force_refresh: bool = False) -> EconomicCalendarResponse:
    """Serve a key-event calendar from TradingView's public calendar feed."""
    del force_refresh
    today = date.today()
    start, end = today - timedelta(days=7), today + timedelta(days=7)
    url = "https://economic-calendar.tradingview.com/events"
    try:
        response = httpx.get(url, params={"from": f"{start}T00:00:00.000Z", "to": f"{end}T23:59:59.000Z", "countries": ",".join(_CALENDAR_COUNTRIES)}, headers={"Origin": "https://www.tradingview.com", "User-Agent": "Mozilla/5.0"}, timeout=10.0)
        response.raise_for_status()
        raw_events = response.json().get("result", [])
    except (httpx.HTTPError, ValueError) as exc:
        raw_events = []
        error = str(exc)
    else:
        error = None
    events: list[EconomicEventItem] = []
    for index, raw in enumerate(raw_events):
        country = str(raw.get("country", "US")).upper()
        if country not in _CALENDAR_COUNTRIES or int(raw.get("importance", 0) or 0) < 1:
            continue
        title = str(raw.get("title", "Publication économique")).strip()
        lowered = title.lower()
        category = "inflation" if any(word in lowered for word in ("cpi", "inflation")) else "employment" if any(word in lowered for word in ("employment", "payroll", "unemployment")) else "central_bank" if any(word in lowered for word in ("interest rate", "fed", "ecb", "bank of")) else "activity_pmi" if "pmi" in lowered else "growth"
        event_time = str(raw.get("date", ""))
        try:
            observed = datetime.fromisoformat(event_time.replace("Z", "+00:00"))
        except ValueError:
            continue
        actual, forecast = raw.get("actual"), raw.get("forecast")
        published = actual is not None
        impact = "pending" if not published else "neutral"
        events.append(EconomicEventItem(id=f"tv-{index}", date=observed.date().isoformat(), time=observed.strftime("%H:%M"), timestamp=observed.isoformat(), region=country, country_name=_CALENDAR_COUNTRIES[country][0], flag=_CALENDAR_COUNTRIES[country][1], event_name=title, raw_event=title, category=category, category_label=category.replace("_", " ").title(), importance=3 if int(raw.get("importance", 0) or 0) >= 1 else 2, actual=float(actual) if actual is not None else None, forecast=float(forecast) if forecast is not None else None, previous=float(raw["previous"]) if raw.get("previous") is not None else None, unit=str(raw.get("unit") or "%"), is_published=published, market_impact=impact, market_impact_label="En attente" if impact == "pending" else "Neutre", explanation="Calendrier TradingView : interprétation à compléter après publication."))
    events.sort(key=lambda item: item.timestamp)
    days = []
    for offset in range(15):
        current = start + timedelta(days=offset)
        day_events = [item for item in events if item.date == current.isoformat()]
        days.append(EconomicCalendarDay(date=current.isoformat(), day_name=current.strftime("%A"), day_label=current.strftime("%d/%m"), is_today=current == today, is_past=current < today, is_future=current > today, events_count=len(day_events), events=day_events))
    return EconomicCalendarResponse(start_date=start.isoformat(), end_date=end.isoformat(), today_date=today.isoformat(), total_events=len(events), published_count=sum(event.is_published for event in events), upcoming_count=sum(not event.is_published for event in events), positive_count=0, negative_count=0, neutral_count=sum(event.is_published for event in events), next_key_event=next((event for event in events if not event.is_published), None), days=days, all_events=events, data_status="available" if events else "unavailable", unavailability_reason=error or ("Aucun événement fourni par TradingView." if not events else None))


# ============================================================================
# 3. Portefeuilles Modèles Live (Supabase-backed)
# ============================================================================

@app.get("/api/funds")
def api_list_funds(store: PortfolioStorage = Depends(get_portfolio_store)) -> dict[str, Any]:
    """List all managed model funds."""
    ports = list_managed_portfolios(store)
    return {"status": "SUCCESS", "count": len(ports), "portfolios": [p.to_dict() for p in ports]}


@app.get("/api/funds/{portfolio_id}/status")
def api_fund_status(
    portfolio_id: str,
    as_of: str | None = None,
    store: PortfolioStorage = Depends(get_portfolio_store),
) -> dict[str, Any]:
    """Retrieve live valuation, positions, drift, and mandate compliance."""
    try:
        status = get_portfolio_live_status(store, portfolio_id, as_of_date=as_of)
        return {
            "status": "SUCCESS",
            "portfolio_id": status.portfolio_id,
            "name": status.name,
            "as_of_date": status.as_of_date,
            "nav": status.nav,
            "cash": status.cash,
            "invested_value": status.invested_value,
            "positions": [
                {
                    "symbol": p.symbol,
                    "quantity": p.quantity,
                    "average_cost": p.average_cost,
                    "current_price": p.current_price,
                    "market_value": p.market_value,
                    "current_weight": p.current_weight,
                }
                for p in status.positions
            ],
            "target_weights": status.target_weights,
            "current_weights": status.current_weights,
            "drifts": [
                {
                    "symbol": d.symbol,
                    "target_weight": d.target_weight,
                    "current_weight": d.current_weight,
                    "drift_pct": d.drift_pct,
                    "is_exceeded": d.is_exceeded,
                    "rebalance_direction": d.rebalance_direction,
                }
                for d in status.drifts
            ],
            "compliance": {
                "is_compliant": status.compliance.is_compliant,
                "has_warnings": status.compliance.has_warnings,
                "summary": status.compliance.summary,
            },
            "alerts": status.alerts,
        }
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to get fund status: {exc}") from exc


@app.get("/api/funds/{portfolio_id}/factsheet")
def api_fund_factsheet(
    portfolio_id: str,
    as_of: str | None = None,
    store: PortfolioStorage = Depends(get_portfolio_store),
) -> dict[str, Any]:
    """Retrieve full institutional monthly factsheet data."""
    try:
        try:
            from portfolio_engine.reporting.factsheet import generate_fund_factsheet
        except (ImportError, ModuleNotFoundError):
            raise HTTPException(
                status_code=501,
                detail="Factsheet generation requires local research dependencies (numpy/pandas).",
            )
        fs = generate_fund_factsheet(store, portfolio_id=portfolio_id, as_of_date=as_of)
        res = fs.to_dict()
        res["status"] = "SUCCESS"
        return res
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Factsheet generation failed: {exc}") from exc


@app.get("/api/funds/{portfolio_id}/factsheet/html", response_class=HTMLResponse)
def api_fund_factsheet_html(
    portfolio_id: str,
    as_of: str | None = None,
    store: PortfolioStorage = Depends(get_portfolio_store),
) -> HTMLResponse:
    """Render publication-grade printable HTML factsheet."""
    try:
        try:
            from portfolio_engine.reporting.factsheet import generate_fund_factsheet
        except (ImportError, ModuleNotFoundError):
            raise HTTPException(
                status_code=501,
                detail="Factsheet HTML generation requires local research dependencies (numpy/pandas).",
            )
        fs = generate_fund_factsheet(store, portfolio_id=portfolio_id, as_of_date=as_of)
        return HTMLResponse(content=fs.to_html(), media_type="text/html")
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Factsheet HTML generation failed: {exc}") from exc


@app.get("/api/funds/{portfolio_id}/triggers")
def api_fund_triggers(
    portfolio_id: str,
    store: PortfolioStorage = Depends(get_portfolio_store),
) -> dict[str, Any]:
    """Diagnose rebalancing triggers (drift, UCITS breach, regime shift)."""
    try:
        diag = evaluate_strategy_rebalance_trigger(store, portfolio_id=portfolio_id)
        return {"status": "SUCCESS", "portfolio_id": portfolio_id, **diag.to_dict()}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Trigger diagnosis failed: {exc}") from exc


@app.get("/api/funds/{portfolio_id}/decisions")
def api_fund_decisions(
    portfolio_id: str,
    limit: int = 50,
    store: PortfolioStorage = Depends(get_portfolio_store),
) -> dict[str, Any]:
    """Retrieve decision audit trail for a managed fund."""
    logs = store.get_decision_logs(portfolio_id=portfolio_id, limit=limit)
    return {
        "status": "SUCCESS",
        "portfolio_id": portfolio_id,
        "count": len(logs),
        "decision_logs": [
            {
                "log_id": l.log_id,
                "timestamp": l.timestamp.isoformat(),
                "event_type": l.event_type,
                "trigger_type": l.trigger_type,
                "summary": l.summary,
                "rationale": l.rationale,
                "macro_context": l.macro_context,
                "trigger_details": l.trigger_details,
                "author": l.author,
            }
            for l in logs
        ],
    }


@app.get("/api/funds/{portfolio_id}/runs")
def api_fund_runs(
    portfolio_id: str,
    limit: int = 50,
    store: PortfolioStorage = Depends(get_portfolio_store),
) -> dict[str, Any]:
    """Retrieve simulated live execution run audit trail for a managed fund."""
    runs = store.list_live_runs(portfolio_id=portfolio_id, limit=limit)
    errors = store.list_live_run_errors(portfolio_id=portfolio_id, limit=limit)
    return {
        "status": "SUCCESS",
        "portfolio_id": portfolio_id,
        "count": len(runs),
        "runs": [r.to_dict() for r in runs],
        "errors": [e.to_dict() for e in errors],
    }


@app.get("/api/funds/{portfolio_id}/export")
def api_export_fund_bundle(
    portfolio_id: str,
    store: PortfolioStorage = Depends(get_portfolio_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    """Export complete self-contained backup bundle for a portfolio."""
    from portfolio_engine.data.backup import export_portfolio_bundle

    try:
        bundle = export_portfolio_bundle(store, portfolio_id=portfolio_id)
        return bundle
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Backup export failed: {exc}") from exc


@app.post("/api/funds/restore")
def api_restore_fund_bundle(
    payload: dict[str, Any],
    store: PortfolioStorage = Depends(get_portfolio_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    """Restore a portfolio backup bundle atomically with SHA-256 integrity verification."""
    from portfolio_engine.data.backup import restore_portfolio_bundle

    try:
        counts = restore_portfolio_bundle(store, bundle=payload)
        return {"status": "SUCCESS", "counts": counts}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Backup restoration failed: {exc}") from exc


@app.get("/api/strategies")
def api_list_published_strategies(
    store: PortfolioStorage = Depends(get_portfolio_store),
) -> list[dict[str, Any]]:
    """List registered and published strategies."""
    return store.list_strategy_records()


# ============================================================================
# 4. Routes d'Écriture Protégées (Auth Required)
# ============================================================================

@app.post("/api/funds")
def api_create_fund(
    payload: CreateFundRequest,
    store: PortfolioStorage = Depends(get_portfolio_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    """Create a new managed model fund."""
    try:
        rules = MandateRules(
            ucits_mode=UcitsMode(payload.ucits_mode.lower()),
            max_cash_pct=payload.max_cash_pct,
            min_cash_pct=payload.min_cash_pct,
            max_equity_pct=payload.max_equity_pct,
            min_equity_pct=payload.min_equity_pct,
        )
        port = create_managed_portfolio(
            store=store,
            name=payload.name,
            strategy_type=payload.strategy_type,
            base_currency=payload.base_currency,
            initial_cash=payload.initial_cash,
            target_weights=payload.target_weights,
            benchmark=payload.benchmark,
            mandate_rules=rules,
            portfolio_id=payload.portfolio_id,
            execute_initial_allocation=payload.execute_initial_allocation,
        )
        return {"status": "SUCCESS", "portfolio": port.to_dict()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to create fund: {exc}") from exc


@app.post("/api/funds/bootstrap-demo")
def api_bootstrap_demo_funds(
    store: PortfolioStorage = Depends(get_portfolio_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    """Initialize standard demonstrator institutional portfolios if none exist."""
    existing_ids = {p.portfolio_id for p in list_managed_portfolios(store)}
    created: list[str] = []

    # Create Fund 1: Profil Équilibré International UCITS
    if "profil_equilibre_ucits" not in existing_ids:
        rules_eq = MandateRules(ucits_mode=UcitsMode.ETF_CIS, max_cash_pct=0.40, min_cash_pct=0.02)
        p1 = create_managed_portfolio(
            store=store,
            name="Profil Équilibré International (UCITS)",
            strategy_type="semi_active",
            initial_cash=100_000.0,
            target_weights={"SPY": 0.20, "QQQ": 0.15, "EZU": 0.20, "EWJ": 0.15, "GLD": 0.10, "CASH": 0.20},
            benchmark={"name": "Composite Monde & Or (60/25/15)", "components": {"SPY": 0.60, "EZU": 0.25, "GLD": 0.15}},
            mandate_rules=rules_eq,
            portfolio_id="profil_equilibre_ucits",
            execute_initial_allocation=True,
        )
        created.append(p1.portfolio_id)

    # Create Fund 2: Profil Offensif Actions Monde UCITS
    if "profil_offensif_ucits" not in existing_ids:
        rules_off = MandateRules(ucits_mode=UcitsMode.ETF_CIS, max_cash_pct=0.20, min_cash_pct=0.02)
        p2 = create_managed_portfolio(
            store=store,
            name="Profil Offensif Actions Monde (UCITS)",
            strategy_type="active",
            initial_cash=100_000.0,
            target_weights={"SPY": 0.20, "QQQ": 0.20, "EZU": 0.20, "EEM": 0.15, "EWJ": 0.15, "GLD": 0.05, "CASH": 0.05},
            benchmark={"name": "Composite Actions Monde (70/30)", "components": {"SPY": 0.70, "EZU": 0.30}},
            mandate_rules=rules_off,
            portfolio_id="profil_offensif_ucits",
            execute_initial_allocation=True,
        )
        created.append(p2.portfolio_id)

    return {"status": "SUCCESS", "message": f"{len(created)} demo fund(s) created", "created": created}


@app.post("/api/funds/{portfolio_id}/rebalance")
def api_rebalance_fund(
    portfolio_id: str,
    payload: RebalanceFundRequest,
    store: PortfolioStorage = Depends(get_portfolio_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    """Execute allocation rebalancing with audit rationale."""
    if not payload.rationale or len(payload.rationale.strip()) < 10:
        raise HTTPException(
            status_code=400,
            detail="Une justification managériale d'au moins 10 caractères est obligatoire.",
        )

    try:
        status_after, executed_orders = execute_portfolio_rebalance(
            store=store,
            portfolio_id=portfolio_id,
            new_target_weights=payload.target_weights,
            rationale=payload.rationale.strip(),
            author=payload.author or caller,
            trigger_type=payload.trigger_type,
            trigger_details=payload.trigger_details,
            macro_context=payload.macro_context,
        )
        return {
            "status": "SUCCESS",
            "portfolio_id": portfolio_id,
            "nav": status_after.nav,
            "trigger_type": payload.trigger_type,
            "orders_count": len(executed_orders),
            "orders": [
                {
                    "order_id": o.order_id,
                    "symbol": o.symbol,
                    "side": o.side,
                    "quantity": o.quantity,
                    "price": o.price,
                    "fees": o.fees,
                    "rationale": o.rationale,
                    "trigger_type": o.trigger_type,
                    "log_id": o.log_id,
                }
                for o in executed_orders
            ],
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Rebalance failed: {exc}") from exc


@app.post("/api/funds/{portfolio_id}/orders")
def api_execute_order(
    portfolio_id: str,
    payload: ExecuteTradeRequest,
    store: PortfolioStorage = Depends(get_portfolio_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    """Execute single order with pre-trade compliance and decision audit."""
    if not payload.rationale or len(payload.rationale.strip()) < 10:
        raise HTTPException(
            status_code=400,
            detail="Une justification managériale d'au moins 10 caractères est obligatoire.",
        )

    try:
        status_after, order, dec_log = execute_fund_trade(
            store=store,
            portfolio_id=portfolio_id,
            symbol=payload.symbol,
            side=payload.side,
            amount=payload.amount,
            quantity=payload.quantity,
            rationale=payload.rationale.strip(),
            trigger_type=payload.trigger_type,
            trigger_details=payload.trigger_details,
            author=payload.author or caller,
            fee_bps=payload.fee_bps,
        )
        return {
            "status": "SUCCESS",
            "portfolio_id": portfolio_id,
            "order": {
                "order_id": order.order_id,
                "symbol": order.symbol,
                "side": order.side,
                "quantity": order.quantity,
                "price": order.price,
                "fees": order.fees,
                "trigger_type": order.trigger_type,
                "log_id": order.log_id,
            },
            "nav": status_after.nav,
            "cash": status_after.cash,
            "log_id": dec_log.log_id,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Order execution failed: {exc}") from exc


@app.post("/api/funds/{portfolio_id}/cash")
def api_adjust_cash(
    portfolio_id: str,
    payload: AdjustCashRequest,
    store: PortfolioStorage = Depends(get_portfolio_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    """Deposit or withdraw portfolio cash balance."""
    if not payload.rationale or len(payload.rationale.strip()) < 10:
        raise HTTPException(
            status_code=400,
            detail="Une justification managériale d'au moins 10 caractères est obligatoire.",
        )

    try:
        status_after, dec_log = adjust_fund_cash(
            store=store,
            portfolio_id=portfolio_id,
            amount=payload.amount,
            rationale=payload.rationale.strip(),
            author=payload.author or caller,
        )
        return {
            "status": "SUCCESS",
            "portfolio_id": portfolio_id,
            "amount": payload.amount,
            "new_cash": status_after.cash,
            "nav": status_after.nav,
            "log_id": dec_log.log_id,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Cash adjustment failed: {exc}") from exc


@app.post("/api/funds/{portfolio_id}/fixing")
def api_record_fixing(
    portfolio_id: str,
    payload: FundFixingRequest | None = None,
    store: PortfolioStorage = Depends(get_portfolio_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    """Record official daily mark-to-market NAV fixing."""
    as_of = payload.as_of_date if payload else None
    try:
        fixing = record_daily_nav_fixing(store, portfolio_id=portfolio_id, as_of_date=as_of)
        return {"status": "SUCCESS", "fixing": fixing.to_dict()}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"NAV fixing failed: {exc}") from exc


@app.post("/api/funds/eod-pipeline")
def api_run_eod(
    payload: RunEodPipelineRequest | None = None,
    store: PortfolioStorage = Depends(get_portfolio_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    """Execute end-of-day mark-to-market fixing, drift audit, and reporting pipeline."""
    from portfolio_engine.portfolio.runner import run_daily_eod_pipeline

    req = payload or RunEodPipelineRequest()
    try:
        report = run_daily_eod_pipeline(
            store=store,
            as_of_date=req.as_of_date,
            auto_rebalance=req.auto_rebalance,
            update_market_data=req.update_market_data,
            provider=req.provider,
            archive_factsheets=req.archive_factsheets,
            reports_dir=req.reports_dir,
        )
        return {"status": "SUCCESS", "report": report.to_dict()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"EOD pipeline failed: {exc}") from exc


class DailyRunnerRequest(BaseModel):
    """Payload for scheduled or manual live simulated runner trigger."""

    portfolio_id: str | None = Field(default=None, description="Optional ID of a specific fund to run; if omitted, all active funds are processed.")
    market_date: str | None = Field(default=None, description="Market valuation date (YYYY-MM-DD); if omitted, current date UTC.")
    force_retry: bool = Field(default=False, description="Whether to retry execution if a previous run was FAILED. If previous run was COMPLETED, retry is refused.")
    auto_rebalance: bool = Field(default=True, description="Whether to execute systematic drift rebalancing if triggered.")


@app.get("/api/cron/daily-runner")
@app.post("/api/cron/daily-runner")
def api_cron_daily_runner(
    portfolio_id: str | None = None,
    market_date: str | None = None,
    force_retry: bool = False,
    auto_rebalance: bool = True,
    payload: DailyRunnerRequest | None = None,
    store: PortfolioStorage = Depends(get_portfolio_store),
    caller: str = Depends(verify_cron_secret),
) -> dict[str, Any]:
    """Execute scheduled simulated live EOD runner across model portfolios.

    Protected by CRON_SECRET. Supports idempotency, failure resumption, and selective force retry.
    Accepts both GET (native Vercel Cron invocation) and POST (manual/custom trigger).
    """
    from portfolio_engine.portfolio.runner import LiveRunnerConfig, execute_live_eod_run

    p_id = payload.portfolio_id if payload and payload.portfolio_id is not None else portfolio_id
    m_date = payload.market_date if payload and payload.market_date is not None else market_date
    f_retry = payload.force_retry if payload is not None else force_retry
    a_rebal = payload.auto_rebalance if payload is not None else auto_rebalance

    req = DailyRunnerRequest(
        portfolio_id=p_id,
        market_date=m_date,
        force_retry=f_retry,
        auto_rebalance=a_rebal,
    )
    cfg = LiveRunnerConfig(allow_weekend_run=False)

    if req.portfolio_id:
        port = store.get_portfolio(req.portfolio_id)
        if not port:
            raise HTTPException(status_code=404, detail=f"Portfolio '{req.portfolio_id}' not found.")

        if req.market_date:
            existing = store.get_live_run(req.portfolio_id, req.market_date[:10])
            if existing and existing.status == "COMPLETED" and req.force_retry:
                raise HTTPException(
                    status_code=409,
                    detail=f"Refusing to force retry run for '{req.portfolio_id}' on {req.market_date}: "
                    "already COMPLETED. Historical live track record cannot be modified.",
                )

        res = execute_live_eod_run(
            store=store,
            portfolio_id=req.portfolio_id,
            market_date=req.market_date,
            auto_rebalance=req.auto_rebalance,
            config=cfg,
        )
        return {
            "status": "SUCCESS",
            "caller": caller,
            "portfolios_processed": 1,
            "results": [res.to_dict()],
        }

    active_ports = [p for p in store.list_portfolios() if p.status == "ACTIVE"]
    results: list[dict[str, Any]] = []

    for p in active_ports:
        if req.market_date:
            existing = store.get_live_run(p.portfolio_id, req.market_date[:10])
            if existing and existing.status == "COMPLETED" and req.force_retry:
                results.append({
                    "portfolio_id": p.portfolio_id,
                    "status": "REFUSED_ALREADY_COMPLETED",
                    "message": "Immutable completed run cannot be overwritten.",
                })
                continue

        run_res = execute_live_eod_run(
            store=store,
            portfolio_id=p.portfolio_id,
            market_date=req.market_date,
            auto_rebalance=req.auto_rebalance,
            config=cfg,
        )
        results.append(run_res.to_dict())

    return {
        "status": "SUCCESS",
        "caller": caller,
        "portfolios_processed": len(active_ports),
        "results": results,
    }


@app.get("/api/cron/check-missing-runs")
def api_cron_check_missing_runs(
    market_date: str | None = None,
    store: PortfolioStorage = Depends(get_portfolio_store),
    caller: str = Depends(verify_cron_secret),
) -> dict[str, Any]:
    """Diagnose end-of-day operational health: detect missing, failed, or pending runs."""
    now_utc = datetime.now(UTC)
    if market_date:
        target_d = datetime.strptime(market_date[:10], "%Y-%m-%d").date()
    else:
        target_d = now_utc.date() if now_utc.hour >= 21 else (now_utc - timedelta(days=1)).date()

    date_str = target_d.strftime("%Y-%m-%d")
    is_weekend = target_d.weekday() in (5, 6)

    active_ports = [p for p in store.list_portfolios() if p.status == "ACTIVE"]
    completed: list[str] = []
    failed: list[dict[str, Any]] = []
    missing: list[str] = []
    skipped: list[str] = []

    for p in active_ports:
        run = store.get_live_run(p.portfolio_id, date_str)
        if not run:
            if is_weekend:
                skipped.append(p.portfolio_id)
            else:
                missing.append(p.portfolio_id)
        elif run.status == "COMPLETED":
            completed.append(p.portfolio_id)
        elif run.status == "SKIPPED_MARKET_CLOSED":
            skipped.append(p.portfolio_id)
        elif run.status == "FAILED":
            errors = store.list_live_run_errors(p.portfolio_id, run_id=run.run_id, limit=3)
            failed.append({
                "portfolio_id": p.portfolio_id,
                "run_id": run.run_id,
                "errors": [e.message for e in errors],
            })
        else:
            missing.append(p.portfolio_id)

    healthy = (len(missing) == 0 and len(failed) == 0)
    return {
        "status": "SUCCESS",
        "market_date": date_str,
        "is_weekend": is_weekend,
        "healthy": healthy,
        "active_count": len(active_ports),
        "completed_count": len(completed),
        "failed_count": len(failed),
        "missing_count": len(missing),
        "skipped_count": len(skipped),
        "completed": completed,
        "failed": failed,
        "missing": missing,
        "skipped": skipped,
    }


# ============================================================================
# 5. Sécurité : Restriction MCP et Fonctions de Recherche Lourde
# ============================================================================

@app.post("/api/mcp/invoke")
def api_mcp_invoke_blocked() -> dict[str, Any]:
    """MCP administration route strictly disabled on Vercel deployment."""
    raise HTTPException(
        status_code=403,
        detail="L'exécution d'outils d'administration MCP est strictement restreinte au serveur local Mac.",
    )


def _heavy_research_blocked() -> dict[str, Any]:
    raise HTTPException(
        status_code=501,
        detail="Les calculs intensifs (optimisation Markowitz, simulation Monte Carlo, tournois de stratégies) "
        "s'exécutent sur le moteur local Mac via DuckDB pour préserver les performances du serveur cloud.",
    )


@app.post("/api/optimize")
def api_optimize_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


@app.post("/api/optimization-lab")
def api_optlab_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


@app.post("/api/validation-simulation")
def api_valsim_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


@app.post("/api/analyze")
def api_analyze_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


@app.post("/api/backtest")
def api_backtest_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


@app.post("/api/tearsheet")
def api_tearsheet_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


@app.post("/api/research/tournament")
def api_tournament_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


@app.get("/api/research/experiments")
def api_experiments_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


@app.get("/api/research/experiments/{experiment_id}")
def api_experiment_detail_stub(experiment_id: str) -> dict[str, Any]:
    return _heavy_research_blocked()


@app.post("/api/research/reveal-holdout")
def api_reveal_holdout_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


@app.post("/api/research/promote")
def api_promote_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


@app.post("/api/hub/compare")
def api_compare_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


@app.post("/api/correlation")
def api_correlation_stub() -> dict[str, Any]:
    return _heavy_research_blocked()


# ============================================================================
# 6. Notifications, Alerting & Surveillance Routes
# ============================================================================

class CreateOrUpdateAlertRuleRequest(BaseModel):
    rule_id: str | None = None
    name: str
    indicator: str
    operator: str
    threshold: float
    rearm_threshold: float | None = None
    severity: str = "warning"
    cooldown_minutes: int = 1440
    max_staleness_hours: float = 48.0
    channel: str = "both"
    is_active: bool = True
    parameters: dict[str, Any] = Field(default_factory=dict)


class CreateOrUpdateRecipientRequest(BaseModel):
    recipient_id: str | None = None
    email: str
    name: str = ""
    is_active: bool = True
    preferences: dict[str, Any] = Field(default_factory=dict)


class ConfigureScheduleRequest(BaseModel):
    schedule_id: str
    report_type: str
    local_time: str
    timezone: str = "Europe/Paris"
    active_days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    is_active: bool = True


class SendTestNotificationRequest(BaseModel):
    target_email: str
    report_type: str = "morning_briefing"


class DispatchNotificationsRequest(BaseModel):
    force_schedule_id: str | None = None


def get_notification_store(
    store: PortfolioStorage = Depends(get_portfolio_store),
) -> Any:
    from portfolio_engine.notifications.storage import NotificationStore
    return NotificationStore(store)


@app.get("/api/notifications/rules")
def api_list_alert_rules(
    active_only: bool = False,
    n_store: Any = Depends(get_notification_store),
) -> dict[str, Any]:
    rules = n_store.list_rules(active_only=active_only)
    return {"status": "SUCCESS", "count": len(rules), "rules": [r.to_dict() for r in rules]}


@app.post("/api/notifications/rules")
def api_create_or_update_rule(
    req: CreateOrUpdateAlertRuleRequest,
    n_store: Any = Depends(get_notification_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    from portfolio_engine.notifications.models import (
        AlertChannel,
        AlertOperator,
        AlertRule,
        AlertSeverity,
    )
    import uuid
    rid = (req.rule_id or f"rule_{req.indicator}_{uuid.uuid4().hex[:6]}").strip()
    rule = AlertRule(
        rule_id=rid,
        name=req.name.strip(),
        indicator=req.indicator.strip().lower(),
        operator=AlertOperator(req.operator),
        threshold=float(req.threshold),
        rearm_threshold=float(req.rearm_threshold) if req.rearm_threshold is not None else None,
        severity=AlertSeverity(req.severity.lower()),
        cooldown_minutes=int(req.cooldown_minutes),
        max_staleness_hours=float(req.max_staleness_hours),
        channel=AlertChannel(req.channel.lower()),
        is_active=bool(req.is_active),
        parameters=req.parameters,
    )
    n_store.create_or_update_rule(rule)
    return {"status": "SUCCESS", "message": f"Règle '{rule.rule_id}' enregistrée.", "rule": rule.to_dict()}


@app.delete("/api/notifications/rules/{rule_id}")
def api_delete_rule(
    rule_id: str,
    n_store: Any = Depends(get_notification_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    deleted = n_store.delete_rule(rule_id)
    return {"status": "SUCCESS", "deleted": deleted, "rule_id": rule_id}


@app.post("/api/notifications/rules/seed-defaults")
def api_seed_default_rules(
    n_store: Any = Depends(get_notification_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    from portfolio_engine.notifications.rules_engine import seed_default_alert_rules
    created = seed_default_alert_rules(n_store)
    return {"status": "SUCCESS", "message": f"{len(created)} règles institutionnelles initialisées.", "rules": [r.to_dict() for r in created]}


@app.get("/api/notifications/recipients")
def api_list_recipients(
    active_only: bool = True,
    n_store: Any = Depends(get_notification_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    recs = n_store.list_recipients(active_only=active_only)
    return {"status": "SUCCESS", "count": len(recs), "recipients": [r.to_dict() for r in recs]}


@app.post("/api/notifications/recipients")
def api_add_or_update_recipient(
    req: CreateOrUpdateRecipientRequest,
    n_store: Any = Depends(get_notification_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    if "@" not in req.email or "." not in req.email:
        raise HTTPException(status_code=400, detail="Format email invalide.")
    import uuid
    from portfolio_engine.notifications.models import NotificationRecipient
    rec_id = (req.recipient_id or f"rec_{uuid.uuid4().hex[:8]}").strip()
    rec = NotificationRecipient(
        recipient_id=rec_id,
        email=req.email.strip().lower(),
        name=req.name.strip(),
        is_active=bool(req.is_active),
        preferences=req.preferences or {"reports": ["morning_briefing", "evening_eod"]},
    )
    n_store.create_or_update_recipient(rec)
    return {"status": "SUCCESS", "message": f"Destinataire '{rec.email}' enregistré.", "recipient": rec.to_dict()}


@app.delete("/api/notifications/recipients/{recipient_id}")
def api_delete_recipient(
    recipient_id: str,
    n_store: Any = Depends(get_notification_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    deleted = n_store.delete_recipient(recipient_id)
    return {"status": "SUCCESS", "deleted": deleted, "recipient_id": recipient_id}


@app.get("/api/notifications/schedules")
def api_list_schedules(
    active_only: bool = False,
    n_store: Any = Depends(get_notification_store),
) -> dict[str, Any]:
    scheds = n_store.list_schedules(active_only=active_only)
    return {"status": "SUCCESS", "count": len(scheds), "schedules": [s.to_dict() for s in scheds]}


@app.post("/api/notifications/schedules")
def api_configure_schedule(
    req: ConfigureScheduleRequest,
    n_store: Any = Depends(get_notification_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    from portfolio_engine.notifications.models import NotificationSchedule, ReportType
    sched = NotificationSchedule(
        schedule_id=req.schedule_id.strip(),
        report_type=ReportType(req.report_type.lower()),
        local_time=req.local_time.strip(),
        timezone=req.timezone.strip(),
        active_days=tuple(req.active_days),
        is_active=bool(req.is_active),
    )
    n_store.create_or_update_schedule(sched)
    return {"status": "SUCCESS", "message": f"Planning '{sched.schedule_id}' configuré.", "schedule": sched.to_dict()}


@app.post("/api/notifications/evaluate")
def api_evaluate_rules(
    p_store: PortfolioStorage = Depends(get_portfolio_store),
    n_store: Any = Depends(get_notification_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    from portfolio_engine.notifications.dispatcher import collect_latest_indicator_observations
    from portfolio_engine.notifications.rules_engine import evaluate_all_rules
    obs = collect_latest_indicator_observations(p_store)
    for o in obs.values():
        n_store.record_observation(o)
    events = evaluate_all_rules(n_store, obs)
    return {"status": "SUCCESS", "triggered_events_count": len(events), "events": [e.to_dict() for e in events]}


@app.post("/api/notifications/dispatch")
def api_dispatch_notifications(
    req: DispatchNotificationsRequest = DispatchNotificationsRequest(),
    p_store: PortfolioStorage = Depends(get_portfolio_store),
    n_store: Any = Depends(get_notification_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    from portfolio_engine.notifications.dispatcher import dispatch_scheduled_notifications
    deliveries = dispatch_scheduled_notifications(
        store=p_store,
        notification_store=n_store,
        force_schedule_id=req.force_schedule_id,
    )
    return {"status": "SUCCESS", "deliveries_count": len(deliveries), "deliveries": [d.to_dict() for d in deliveries]}


@app.post("/api/notifications/test")
def api_send_test_notification(
    req: SendTestNotificationRequest,
    p_store: PortfolioStorage = Depends(get_portfolio_store),
    n_store: Any = Depends(get_notification_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    if "@" not in req.target_email:
        raise HTTPException(status_code=400, detail="Email invalide.")
    from portfolio_engine.notifications.dispatcher import send_test_notification
    from portfolio_engine.notifications.models import ReportType
    deliv = send_test_notification(
        store=p_store,
        notification_store=n_store,
        target_email=req.target_email.strip(),
        report_type=ReportType(req.report_type.lower()),
    )
    return {"status": "SUCCESS" if deliv.status.value == "SENT" else "FAILED", "delivery": deliv.to_dict()}


@app.get("/api/notifications/events")
def api_list_alert_events(
    limit: int = 50,
    unresolved_only: bool = False,
    n_store: Any = Depends(get_notification_store),
) -> dict[str, Any]:
    events = n_store.list_alert_events(limit=int(limit), unresolved_only=unresolved_only)
    return {"status": "SUCCESS", "count": len(events), "events": [e.to_dict() for e in events]}


@app.get("/api/notifications/deliveries")
def api_list_deliveries(
    limit: int = 50,
    n_store: Any = Depends(get_notification_store),
    caller: str = Depends(verify_live_write_access),
) -> dict[str, Any]:
    deliveries = n_store.list_deliveries(limit=int(limit))
    return {"status": "SUCCESS", "count": len(deliveries), "deliveries": [d.to_dict() for d in deliveries]}


@app.get("/api/notifications/preview")
def api_preview_notification(
    report_type: str = "morning_briefing",
    p_store: PortfolioStorage = Depends(get_portfolio_store),
    n_store: Any = Depends(get_notification_store),
) -> dict[str, Any]:
    from portfolio_engine.notifications.dispatcher import collect_latest_indicator_observations
    from portfolio_engine.notifications.models import ReportType
    from portfolio_engine.notifications.reports import generate_evening_eod_recap, generate_morning_briefing

    try:
        rtype = ReportType(report_type.lower())
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Type de rapport invalide: {report_type}")

    events = n_store.list_alert_events(limit=5)
    if rtype == ReportType.EVENING_EOD:
        subj, html, text = generate_evening_eod_recap(store=p_store, alerts_today=events)
    else:
        obs = collect_latest_indicator_observations(p_store)
        subj, html, text = generate_morning_briefing(observations=obs, active_alerts=events)
    return {"status": "SUCCESS", "report_type": rtype.value, "subject": subj, "html": html, "text": text}
