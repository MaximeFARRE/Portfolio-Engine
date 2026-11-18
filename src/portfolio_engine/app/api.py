"""FastAPI application for Portfolio Engine Studio."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from portfolio_engine.app.schemas import (
    AddHubAssetRequest,
    AssetComparisonRequest,
    AssetComparisonResponse,
    AssetInfo,
    AssetLookupResponse,
    BacktestRequest,
    BacktestResponse,
    DeleteHubAssetResponse,
    FearAndGreedResponse,
    HubAssetItem,
    MacroRegimeAnalysis,
    McpInvokeRequest,
    OptimizationLabRequest,
    OptimizationLabResponse,
    OptimizationRequest,
    OptimizationResponse,
    PresetPortfolio,
    PromoteCandidateRequest,
    PromoteCandidateResponse,
    RefreshHubAssetRequest,
    RevealHoldoutRequest,
    TearsheetRequest,
    TournamentRequest,
    TournamentResponse,
    ValidationSimulationRequest,
    ValidationSimulationResponse,
    VixHistoryResponse,
    MonetaryPolicyHistoryResponse,
    YieldCurveHistoryResponse,
    EconomicCalendarResponse,
    RegionalEquityMonitorResponse,
    CommodityMarketMonitorResponse,
    FixedIncomeMonitorResponse,
    PortfolioCorrelationRequest,
    PortfolioCorrelationResponse,
    CreateFundRequest,
    RebalanceFundRequest,
    ExecuteTradeRequest,
    AdjustCashRequest,
    RunEodPipelineRequest,
    FundFixingRequest,
)
from portfolio_engine.app.services import (
    ASSET_DATABASE,
    PRESET_PORTFOLIOS,
    add_hub_asset_service,
    compare_hub_assets_service,
    compute_macro_regimes,
    compute_optimization_lab,
    compute_validation_simulation,
    delete_hub_asset_service,
    generate_app_tearsheet,
    get_correlation_service,
    get_economic_calendar_service,
    get_experiment_service,
    get_fear_and_greed_service,
    get_monetary_policy_history_service,
    get_vix_history_service,
    get_yield_curve_history_service,
    get_regional_equity_monitor_service,
    get_commodity_market_monitor_service,
    get_fixed_income_monitor_service,
    get_market_indicators_service,
    materialize_market_features_service,
    list_experiments_service,
    list_hub_assets_service,
    lookup_hub_asset_service,
    optimize_portfolio,
    refresh_hub_asset_service,
    reveal_holdout_service,
    run_studio_analysis,
    run_tournament_service,
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Portfolio Engine Studio API",
    description="Quantitative Research, Risk & Optimization API.",
    version="0.1.1",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Healthcheck endpoint."""
    return {"status": "ok", "version": "0.1.1", "engine": "Portfolio-Engine"}


@app.get("/api/assets", response_model=list[AssetInfo])
def list_assets() -> list[AssetInfo]:
    """List curated assets catalogue with tickers, names, and asset classes."""
    return ASSET_DATABASE


@app.get("/api/presets", response_model=list[PresetPortfolio])
def list_presets() -> list[PresetPortfolio]:
    """List preconfigured portfolio templates."""
    return PRESET_PORTFOLIOS


@app.get("/api/macro-regimes", response_model=MacroRegimeAnalysis)
def api_macro_regimes() -> MacroRegimeAnalysis:
    """Analyze macroeconomic indicators, yield curves and Dalio 4-regime quadrant."""
    try:
        return compute_macro_regimes()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/market-indicators")
def api_market_indicators() -> dict[str, Any]:
    """Return read-only quantitative market indicators and data-quality labels."""
    try:
        result = get_market_indicators_service()
        try:
            materialize_market_features_service(refresh_inputs=False)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not materialize market features: %s", exc)
        return result
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/macro-regimes/refresh")
def api_refresh_macro_regimes(start_year: int = 1960) -> dict[str, Any]:
    """Force backfill and refresh all 18 macro series with maximum historical Point-in-Time depth."""
    try:
        from portfolio_engine.app.services import refresh_macro_history_service

        return refresh_macro_history_service(start_year=start_year)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/vix-history", response_model=VixHistoryResponse)
def api_vix_history(period: str = "1Y") -> VixHistoryResponse:
    """Retrieve historical VIX daily curve and volatility regime statistics for a given period."""
    try:
        return get_vix_history_service(period=period)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/fear-and-greed", response_model=FearAndGreedResponse)
def api_fear_and_greed(period: str = "1Y") -> FearAndGreedResponse:
    """Retrieve authentic CNN Fear and Greed index, historical evolution and sub-components."""
    try:
        return get_fear_and_greed_service(period=period)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/yield-curve-history", response_model=YieldCurveHistoryResponse)
def api_yield_curve_history(period: str = "1Y") -> YieldCurveHistoryResponse:
    """Retrieve historical yield curve spreads (10Y-2Y, 10Y-3M) and inversion metrics."""
    try:
        return get_yield_curve_history_service(period=period)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/monetary-policy-history", response_model=MonetaryPolicyHistoryResponse)
def api_monetary_policy_history(period: str = "1Y") -> MonetaryPolicyHistoryResponse:
    """Retrieve historical Fed Funds rate, real interest rate, and monetary policy stance."""
    try:
        return get_monetary_policy_history_service(period=period)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/optimize", response_model=OptimizationResponse)
def api_optimize(request: OptimizationRequest) -> OptimizationResponse:
    """Optimize portfolio weights according to chosen mathematical algorithm."""
    try:
        return optimize_portfolio(request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/optimization-lab", response_model=OptimizationLabResponse)
def api_optimization_lab(
    request: OptimizationLabRequest,
) -> OptimizationLabResponse:
    """Compute Markowitz Efficient Frontier and strategic portfolio allocations."""
    try:
        return compute_optimization_lab(request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/validation-simulation", response_model=ValidationSimulationResponse)
def api_validation_simulation(
    request: ValidationSimulationRequest,
) -> ValidationSimulationResponse:
    """Run forward Monte Carlo fan chart and transaction cost sensitivity analysis."""
    try:
        return compute_validation_simulation(request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/analyze", response_model=BacktestResponse)
def api_analyze(request: BacktestRequest) -> BacktestResponse:
    """Run the current in-sample analysis, risk decomposition and diagnostics."""
    try:
        return run_studio_analysis(request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/backtest", response_model=BacktestResponse, deprecated=True)
def api_backtest(request: BacktestRequest) -> BacktestResponse:
    """Deprecated alias for the in-sample analysis endpoint.

    This compatibility route must not be interpreted as an execution backtest.
    """
    return api_analyze(request)


@app.post("/api/tearsheet")
def api_tearsheet(request: TearsheetRequest) -> Response:
    """Generate and return comprehensive tearsheet report."""
    try:
        result = generate_app_tearsheet(request)
        if request.format == "html":
            return HTMLResponse(content=result["content"], media_type="text/html")
        return Response(content=result["content"], media_type=result["media_type"])
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/research/tournament", response_model=TournamentResponse)
def api_run_tournament(request: TournamentRequest) -> TournamentResponse:
    """Run candidate tournament across Train, Val, and Walk-Forward OOS windows."""
    try:
        return run_tournament_service(request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/research/experiments", response_model=list[TournamentResponse])
def api_list_experiments() -> list[TournamentResponse]:
    """List recent research experiments from DuckDB registry."""
    try:
        return list_experiments_service()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/research/experiments/{experiment_id}", response_model=TournamentResponse)
def api_get_experiment(experiment_id: str) -> TournamentResponse:
    """Retrieve full details and candidates of an experiment."""
    try:
        return get_experiment_service(experiment_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/research/reveal-holdout", response_model=TournamentResponse)
def api_reveal_holdout(request: RevealHoldoutRequest) -> TournamentResponse:
    """Explicitly reveal and evaluate quarantined holdout performance."""
    try:
        return reveal_holdout_service(request)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/research/promote", response_model=PromoteCandidateResponse)
def api_promote_candidate(
    request: PromoteCandidateRequest,
) -> PromoteCandidateResponse:
    """Promote a research tournament candidate into the production strategy registry."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.mcp.research_runner import save_candidate_as_strategy

    try:
        store = get_default_datastore()
        res = save_candidate_as_strategy(
            experiment_id=request.experiment_id,
            candidate_id=request.candidate_id,
            strategy_name=request.strategy_name,
            description=request.description,
            data_store=store,
        )
        return PromoteCandidateResponse(**res)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/strategies")
def api_list_strategies() -> list[dict[str, Any]]:
    """List all registered production strategies from StrategyRegistry."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.strategies.registry import StrategyRegistry

    try:
        store = get_default_datastore()
        reg = StrategyRegistry(store)
        return reg.list_strategies()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/mcp/invoke")
async def api_mcp_invoke(request: McpInvokeRequest) -> dict[str, Any]:
    """Execute an MCP tool call in-process, sharing FastAPI's DuckDB connection."""
    from mcp.types import CallToolResult

    from portfolio_engine.mcp.server import create_mcp_server

    try:
        server = create_mcp_server(role=request.role, api_url="disabled")
        res = await server.call_tool(request.tool_name, request.arguments)

        if isinstance(res, CallToolResult):
            if res.structured_content is not None:
                return cast(dict[str, Any], res.structured_content)
            if res.content:
                for item in res.content:
                    text = getattr(item, "text", None)
                    if text:
                        try:
                            parsed = json.loads(text)
                            if isinstance(parsed, dict):
                                return parsed
                        except Exception:
                            pass
                return {"content": [getattr(c, "text", str(c)) for c in res.content]}
        return {"status": "ok"}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/hub/assets/lookup", response_model=AssetLookupResponse)
def api_lookup_hub_asset(query: str) -> AssetLookupResponse:
    """Preview instrument metadata (name, ISIN, exchange, source) by ticker or ISIN."""
    try:
        return lookup_hub_asset_service(query)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/hub/assets", response_model=list[HubAssetItem])
def api_list_hub_assets() -> list[HubAssetItem]:
    """List instruments with their latest prices and one-year performance."""
    try:
        return list_hub_assets_service()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/hub/assets", response_model=HubAssetItem)
def api_add_hub_asset(request: AddHubAssetRequest) -> HubAssetItem:
    """Add a new instrument to database by ticker or ISIN and fetch market history."""
    try:
        return add_hub_asset_service(request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/hub/assets/refresh")
def api_refresh_hub_assets(
    request: RefreshHubAssetRequest | None = None,
) -> dict[str, Any]:
    """Refresh recent market bars for cached instruments."""
    try:
        return refresh_hub_asset_service(request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/hub/assets/{symbol}", response_model=DeleteHubAssetResponse)
def api_delete_hub_asset(symbol: str) -> DeleteHubAssetResponse:
    """Delete an instrument and its historical bars from database."""
    try:
        return delete_hub_asset_service(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/hub/compare", response_model=AssetComparisonResponse)
def api_compare_hub_assets(
    request: AssetComparisonRequest,
) -> AssetComparisonResponse:
    """Compare multiple financial assets across returns, drawdown, volatility, and correlation."""
    try:
        return compare_hub_assets_service(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Comparison failed: {exc}") from exc


@app.post("/api/correlation", response_model=PortfolioCorrelationResponse)
def api_get_portfolio_correlation(
    request: PortfolioCorrelationRequest,
) -> PortfolioCorrelationResponse:
    """Compute pairwise correlation matrix and institutional diversification diagnostics for assets."""
    try:
        return get_correlation_service(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Correlation analysis failed: {exc}"
        ) from exc


@app.get("/api/economic-calendar", response_model=EconomicCalendarResponse)
def api_get_economic_calendar(force_refresh: bool = False) -> EconomicCalendarResponse:
    """Retrieve 15-day major economic calendar window (J-7 to J+7) with market impact evaluation."""
    try:
        return get_economic_calendar_service(force_refresh=force_refresh)
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Economic calendar retrieval failed: {exc}"
        ) from exc


@app.get("/api/equity-monitor", response_model=RegionalEquityMonitorResponse)
def api_get_regional_equity_monitor(
    as_of: str | None = None,
    force_refresh: bool = False,
) -> RegionalEquityMonitorResponse:
    """Retrieve multi-regional Equity Market Monitor across US, Europe, Japan, and Emerging Markets."""
    try:
        return get_regional_equity_monitor_service(as_of=as_of, force_refresh=force_refresh)
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Regional equity monitor failed: {exc}"
        ) from exc


@app.get("/api/commodity-monitor", response_model=CommodityMarketMonitorResponse)
def api_get_commodity_market_monitor(
    as_of: str | None = None,
    force_refresh: bool = False,
) -> CommodityMarketMonitorResponse:
    """Retrieve institutional Commodity Market Monitor across Gold, Crude Oil, and Copper."""
    try:
        return get_commodity_market_monitor_service(as_of=as_of, force_refresh=force_refresh)
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Commodity market monitor failed: {exc}"
        ) from exc


@app.get("/api/fixed-income-monitor", response_model=FixedIncomeMonitorResponse)
def api_get_fixed_income_monitor(
    as_of: str | None = None,
    force_refresh: bool = False,
) -> FixedIncomeMonitorResponse:
    """Retrieve institutional Fixed Income, Credit & Inflation Market Monitor."""
    try:
        return get_fixed_income_monitor_service(as_of=as_of, force_refresh=force_refresh)
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Fixed income monitor failed: {exc}"
        ) from exc



@app.get("/api/funds")
def api_list_managed_funds() -> dict[str, Any]:
    """List all managed funds and risk-profile portfolios."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.portfolio.managed import list_managed_portfolios

    store = get_default_datastore()
    ports = list_managed_portfolios(store)
    return {"status": "SUCCESS", "count": len(ports), "portfolios": [p.to_dict() for p in ports]}


@app.get("/api/funds/{portfolio_id}/status")
def api_get_managed_fund_status(portfolio_id: str, as_of: str | None = None) -> dict[str, Any]:
    """Get live point-in-time valuation, positions, drift, and compliance status for a fund."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.portfolio.managed import get_portfolio_live_status
    from portfolio_engine.portfolio.storage import as_portfolio_storage

    store = get_default_datastore()
    try:
        status = get_portfolio_live_status(store, portfolio_id, as_of_date=as_of)
        storage = as_portfolio_storage(store)
        portfolio = storage.get_portfolio(portfolio_id)
        price_dates = [
            storage.get_latest_market_bar_date(p.symbol, as_of=as_of)
            for p in status.positions
        ]
        return {
            "status": "SUCCESS",
            "portfolio_id": status.portfolio_id,
            "name": status.name,
            "base_currency": portfolio.base_currency,
            "ucits_mode": portfolio.mandate_rules.ucits_mode,
            "oldest_price_date": min(price_dates).isoformat()
            if price_dates and all(price_dates) else None,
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
                    "currency": p.currency,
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


@app.get("/api/funds/{portfolio_id}/history")
def api_get_fund_history(portfolio_id: str) -> dict[str, Any]:
    """Return recorded paper valuations and simulated orders."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.portfolio.storage import as_portfolio_storage
    from dataclasses import asdict

    storage = as_portfolio_storage(get_default_datastore())
    if storage.get_portfolio(portfolio_id) is None:
        raise HTTPException(status_code=404, detail="Portefeuille introuvable")
    return {
        "valuations": list(reversed(storage.get_nav_history(portfolio_id, limit=10000))),
        "orders": [asdict(order) for order in storage.get_orders(portfolio_id, limit=100)],
    }


@app.get("/api/funds/{portfolio_id}/factsheet")
def api_get_fund_factsheet(portfolio_id: str, as_of: str | None = None) -> dict[str, Any]:
    """Retrieve full institutional monthly factsheet data in JSON format."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.reporting.factsheet import generate_fund_factsheet

    store = get_default_datastore()
    try:
        fs = generate_fund_factsheet(store, portfolio_id=portfolio_id, as_of_date=as_of)
        res = fs.to_dict()
        res["status"] = "SUCCESS"
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Factsheet generation failed: {exc}") from exc


@app.get("/api/funds/{portfolio_id}/factsheet/html", response_class=HTMLResponse)
def api_get_fund_factsheet_html(portfolio_id: str, as_of: str | None = None) -> HTMLResponse:
    """Render publication-grade, printable HTML/CSS factsheet for a managed fund."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.reporting.factsheet import generate_fund_factsheet

    store = get_default_datastore()
    try:
        fs = generate_fund_factsheet(store, portfolio_id=portfolio_id, as_of_date=as_of)
        return HTMLResponse(content=fs.to_html(), media_type="text/html")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Factsheet HTML generation failed: {exc}") from exc


@app.post("/api/funds")
def api_create_managed_fund(payload: CreateFundRequest) -> dict[str, Any]:
    """Create a new institutional managed fund / risk profile."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
    from portfolio_engine.portfolio.managed import create_managed_portfolio

    store = get_default_datastore()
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


@app.post("/api/funds/{portfolio_id}/rebalance")
def api_rebalance_managed_fund(portfolio_id: str, payload: RebalanceFundRequest) -> dict[str, Any]:
    """Execute allocation rebalancing with audit rationale."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.portfolio.managed import execute_portfolio_rebalance

    store = get_default_datastore()
    if not payload.rationale or len(payload.rationale.strip()) < 10:
        raise HTTPException(status_code=400, detail="Une justification managériale d'au moins 10 caractères est obligatoire.")

    try:
        status_after, executed_orders = execute_portfolio_rebalance(
            store=store,
            portfolio_id=portfolio_id,
            new_target_weights=payload.target_weights,
            rationale=payload.rationale.strip(),
            author=payload.author,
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
def api_execute_fund_trade(portfolio_id: str, payload: ExecuteTradeRequest) -> dict[str, Any]:
    """Execute a single BUY or SELL order with pre-trade UCITS check and mandatory decision log."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.portfolio.managed import execute_fund_trade

    store = get_default_datastore()
    if not payload.rationale or len(payload.rationale.strip()) < 10:
        raise HTTPException(status_code=400, detail="Une justification managériale d'au moins 10 caractères est obligatoire.")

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
            author=payload.author,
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
def api_adjust_fund_cash(portfolio_id: str, payload: AdjustCashRequest) -> dict[str, Any]:
    """Execute capital deposit or withdrawal with decision logging."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.portfolio.managed import adjust_fund_cash

    store = get_default_datastore()
    if not payload.rationale or len(payload.rationale.strip()) < 10:
        raise HTTPException(status_code=400, detail="Une justification managériale d'au moins 10 caractères est obligatoire.")

    try:
        status_after, dec_log = adjust_fund_cash(
            store=store,
            portfolio_id=portfolio_id,
            amount=payload.amount,
            rationale=payload.rationale.strip(),
            author=payload.author,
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


@app.get("/api/funds/{portfolio_id}/triggers")
def api_evaluate_fund_triggers(portfolio_id: str) -> dict[str, Any]:
    """Diagnose whether rebalancing is triggered by drift, mandate breach, or regime shift."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.portfolio.managed import evaluate_strategy_rebalance_trigger

    store = get_default_datastore()
    try:
        diag = evaluate_strategy_rebalance_trigger(store, portfolio_id=portfolio_id)
        return {"status": "SUCCESS", "portfolio_id": portfolio_id, **diag.to_dict()}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Trigger diagnosis failed: {exc}") from exc


@app.get("/api/funds/{portfolio_id}/decisions")
def api_get_fund_decision_logs(portfolio_id: str, limit: int = 50) -> dict[str, Any]:
    """Retrieve decision audit trail for a managed fund."""
    from portfolio_engine.data.store import get_default_datastore

    store = get_default_datastore()
    rows = store._conn.execute(
        """
        SELECT log_id, timestamp, event_type, trigger_type, summary, rationale, macro_context, trigger_details, author
        FROM managed_portfolio_decision_logs
        WHERE portfolio_id = ?
        ORDER BY timestamp DESC
        LIMIT ?
        """,
        [portfolio_id, limit],
    ).fetchall()

    logs = []
    for r in rows:
        macro_ctx = json.loads(r[6]) if r[6] else None
        trig_det = json.loads(r[7]) if r[7] else None
        logs.append({
            "log_id": r[0],
            "timestamp": r[1].isoformat() if hasattr(r[1], "isoformat") else str(r[1]),
            "event_type": r[2],
            "trigger_type": r[3] or "ai_discretionary",
            "summary": r[4],
            "rationale": r[5],
            "macro_context": macro_ctx,
            "trigger_details": trig_det,
            "author": r[8],
        })
    return {"status": "SUCCESS", "portfolio_id": portfolio_id, "count": len(logs), "decision_logs": logs}


@app.post("/api/funds/bootstrap-demo")
def api_bootstrap_demo_funds() -> dict[str, Any]:
    """Initialize standard demonstrator institutional portfolios if none exist."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
    from portfolio_engine.portfolio.managed import create_managed_portfolio, list_managed_portfolios

    store = get_default_datastore()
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


@app.post("/api/funds/eod-pipeline")
def api_run_eod_pipeline(payload: RunEodPipelineRequest | None = None) -> dict[str, Any]:
    """Execute automated daily end-of-day mark-to-market fixing, triggers, and reporting."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.portfolio.runner import run_daily_eod_pipeline

    req = payload or RunEodPipelineRequest()
    store = get_default_datastore()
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


@app.post("/api/funds/{portfolio_id}/fixing")
def api_record_fund_fixing(portfolio_id: str, payload: FundFixingRequest | None = None) -> dict[str, Any]:
    """Record official daily mark-to-market NAV fixing for a specific managed fund."""
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.portfolio.managed import record_daily_nav_fixing

    as_of = payload.as_of_date if payload else None
    store = get_default_datastore()
    try:
        fixing = record_daily_nav_fixing(store, portfolio_id=portfolio_id, as_of_date=as_of)
        return {"status": "SUCCESS", "fixing": fixing.to_dict()}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"NAV fixing failed: {exc}") from exc


# ============================================================================
# Notifications & Alerting Routes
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


def _get_api_notification_store() -> Any:
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.notifications.storage import NotificationStore
    return NotificationStore(get_default_datastore())


@app.get("/api/notifications/rules")
def api_list_alert_rules(active_only: bool = False) -> dict[str, Any]:
    n_store = _get_api_notification_store()
    rules = n_store.list_rules(active_only=active_only)
    return {"status": "SUCCESS", "count": len(rules), "rules": [r.to_dict() for r in rules]}


@app.post("/api/notifications/rules")
def api_create_or_update_rule(req: CreateOrUpdateAlertRuleRequest) -> dict[str, Any]:
    import uuid
    from portfolio_engine.notifications.models import AlertChannel, AlertOperator, AlertRule, AlertSeverity
    n_store = _get_api_notification_store()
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
def api_delete_rule(rule_id: str) -> dict[str, Any]:
    n_store = _get_api_notification_store()
    deleted = n_store.delete_rule(rule_id)
    return {"status": "SUCCESS", "deleted": deleted, "rule_id": rule_id}


@app.post("/api/notifications/rules/seed-defaults")
def api_seed_default_rules() -> dict[str, Any]:
    from portfolio_engine.notifications.rules_engine import seed_default_alert_rules
    n_store = _get_api_notification_store()
    created = seed_default_alert_rules(n_store)
    return {"status": "SUCCESS", "message": f"{len(created)} règles institutionnelles initialisées.", "rules": [r.to_dict() for r in created]}


@app.get("/api/notifications/recipients")
def api_list_recipients(active_only: bool = True) -> dict[str, Any]:
    n_store = _get_api_notification_store()
    recs = n_store.list_recipients(active_only=active_only)
    return {"status": "SUCCESS", "count": len(recs), "recipients": [r.to_dict() for r in recs]}


@app.post("/api/notifications/recipients")
def api_add_or_update_recipient(req: CreateOrUpdateRecipientRequest) -> dict[str, Any]:
    if "@" not in req.email or "." not in req.email:
        raise HTTPException(status_code=400, detail="Format email invalide.")
    import uuid
    from portfolio_engine.notifications.models import NotificationRecipient
    n_store = _get_api_notification_store()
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
def api_delete_recipient(recipient_id: str) -> dict[str, Any]:
    n_store = _get_api_notification_store()
    deleted = n_store.delete_recipient(recipient_id)
    return {"status": "SUCCESS", "deleted": deleted, "recipient_id": recipient_id}


@app.get("/api/notifications/schedules")
def api_list_schedules(active_only: bool = False) -> dict[str, Any]:
    n_store = _get_api_notification_store()
    scheds = n_store.list_schedules(active_only=active_only)
    return {"status": "SUCCESS", "count": len(scheds), "schedules": [s.to_dict() for s in scheds]}


@app.post("/api/notifications/schedules")
def api_configure_schedule(req: ConfigureScheduleRequest) -> dict[str, Any]:
    from portfolio_engine.notifications.models import NotificationSchedule, ReportType
    n_store = _get_api_notification_store()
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
def api_evaluate_rules() -> dict[str, Any]:
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.notifications.dispatcher import collect_latest_indicator_observations
    from portfolio_engine.notifications.rules_engine import evaluate_all_rules
    store = get_default_datastore()
    n_store = _get_api_notification_store()
    obs = collect_latest_indicator_observations(store)
    for o in obs.values():
        n_store.record_observation(o)
    events = evaluate_all_rules(n_store, obs)
    return {"status": "SUCCESS", "triggered_events_count": len(events), "events": [e.to_dict() for e in events]}


@app.post("/api/notifications/dispatch")
def api_dispatch_notifications(req: DispatchNotificationsRequest = DispatchNotificationsRequest()) -> dict[str, Any]:
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.notifications.dispatcher import dispatch_scheduled_notifications
    store = get_default_datastore()
    n_store = _get_api_notification_store()
    deliveries = dispatch_scheduled_notifications(
        store=store,
        notification_store=n_store,
        force_schedule_id=req.force_schedule_id,
    )
    return {"status": "SUCCESS", "deliveries_count": len(deliveries), "deliveries": [d.to_dict() for d in deliveries]}


@app.post("/api/notifications/test")
def api_send_test_notification(req: SendTestNotificationRequest) -> dict[str, Any]:
    if "@" not in req.target_email:
        raise HTTPException(status_code=400, detail="Email invalide.")
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.notifications.dispatcher import send_test_notification
    from portfolio_engine.notifications.models import ReportType
    store = get_default_datastore()
    n_store = _get_api_notification_store()
    deliv = send_test_notification(
        store=store,
        notification_store=n_store,
        target_email=req.target_email.strip(),
        report_type=ReportType(req.report_type.lower()),
    )
    return {"status": "SUCCESS" if deliv.status.value == "SENT" else "FAILED", "delivery": deliv.to_dict()}


@app.get("/api/notifications/events")
def api_list_alert_events(limit: int = 50, unresolved_only: bool = False) -> dict[str, Any]:
    n_store = _get_api_notification_store()
    events = n_store.list_alert_events(limit=int(limit), unresolved_only=unresolved_only)
    return {"status": "SUCCESS", "count": len(events), "events": [e.to_dict() for e in events]}


@app.get("/api/notifications/deliveries")
def api_list_deliveries(limit: int = 50) -> dict[str, Any]:
    n_store = _get_api_notification_store()
    deliveries = n_store.list_deliveries(limit=int(limit))
    return {"status": "SUCCESS", "count": len(deliveries), "deliveries": [d.to_dict() for d in deliveries]}


@app.get("/api/notifications/preview")
def api_preview_notification(report_type: str = "morning_briefing") -> dict[str, Any]:
    from portfolio_engine.data.store import get_default_datastore
    from portfolio_engine.notifications.dispatcher import collect_latest_indicator_observations
    from portfolio_engine.notifications.models import ReportType
    from portfolio_engine.notifications.reports import generate_evening_eod_recap, generate_morning_briefing

    store = get_default_datastore()
    n_store = _get_api_notification_store()
    try:
        rtype = ReportType(report_type.lower())
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Type de rapport invalide: {report_type}")

    events = n_store.list_alert_events(limit=5)
    if rtype == ReportType.EVENING_EOD:
        subj, html, text = generate_evening_eod_recap(store=store, alerts_today=events)
    else:
        obs = collect_latest_indicator_observations(store)
        subj, html, text = generate_morning_briefing(observations=obs, active_alerts=events)
    return {"status": "SUCCESS", "report_type": rtype.value, "subject": subj, "html": html, "text": text}


if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
