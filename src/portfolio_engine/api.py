"""Local REST access to financial data and recorded Strategy Lab calculations."""

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal
import sqlite3
from threading import BoundedSemaphore, Lock, Thread

from fastapi import APIRouter, FastAPI, HTTPException, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, JsonValue, StringConstraints, TypeAdapter, ValidationError
import uvicorn

from portfolio_engine import data
from portfolio_engine.jobs import JobManager, JobRecord
from portfolio_engine.api_models import (
    BacktestConfig, CoverageRequest, Identifier, Input, IsoDate, Name, OptimizeCompareRequest,
    Optimizer, RunRequest, StrategyDraft, StrategyRobustnessRequest, StrategySpec, check_workload,
)
from portfolio_engine.strategy_lab.analytics import analyze, recorded_comparison
from portfolio_engine.strategy_lab.backtest import run_backtest
from portfolio_engine.strategy_lab.optimization import METHODS, compare_optimizations
from portfolio_engine.strategy_lab.periods import auto_train_test_split, common_coverage
from portfolio_engine.strategy_lab.runs import KINDS, ExperimentStore, ProtocolConflict, json_ready
from portfolio_engine.strategy_lab.strategies import STRATEGIES, describe_strategy
from portfolio_engine.strategy_lab.validation import strategy_robustness
from portfolio_engine.live import (
    ComparePortfoliosRequest,
    ComparePortfoliosResponse,
    CompositionResponse,
    CreatePortfolioRequest,
    EvaluateSignalsRequest,
    FundMetadataRequest,
    FundMetadataResponse,
    LiveStore,
    PortfolioDetailResponse,
    PortfolioSignalsResponse,
    PortfolioSummary,
    PromoteExperimentRequest,
    PromoteExperimentResponse,
    ProposalDecisionRequest,
    RebalanceEventResponse,
    RebalanceRequest,
    RefreshRequest,
    RefreshResponse,
    SignalRuleInfo,
    UpdatePortfolioRequest,
    build_portfolio_composition,
    build_portfolio_detail,
    build_portfolio_summary,
    compare_portfolios,
    evaluate_and_propose,
    get_portfolio_signals,
    list_signal_rules,
    promote_experiment_to_live,
    refresh_portfolios,
    render_factsheet_pdf,
)
from portfolio_engine.terminal import get_catalog, get_indicator_detail, get_view
from portfolio_engine.terminal import store as terminal_store
from portfolio_engine.terminal.calc import PERIOD_ORDER
from portfolio_engine.terminal.contracts import (
    GeoMode,
    IndicatorDetailResponse,
    Period,
    ProspectiveLedgerResponse,
    SectorRotationBase,
    SectorRotationMethod,
    SectorRotationRegion,
    SectorRotationResponse,
    TerminalCatalogResponse,
    TerminalViewResponse,
)
from portfolio_engine.terminal.prospective import evaluate_prospective_ledger
from portfolio_engine.terminal.sector_rotation import compute_sector_rotation

Kind = Literal[*KINDS]
JsonObject = dict[str, JsonValue]
QueryText = Annotated[str, Query(max_length=120)]
Limit = Annotated[int, Query(ge=1, le=100)]
LiveId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{12,32}$")]


class SeriesInfo(BaseModel):
    series_id: str
    name: str
    kind: str
    provider: str
    provider_code: str | None = None
    frequency: str | None = None
    unit: str | None = None
    currency: str | None = None
    calendar: str | None = None
    timezone: str | None = None
    value_kind: str | None = None
    adjustment: str | None = None
    metadata: JsonObject | None = None


class SeriesPage(BaseModel):
    items: list[SeriesInfo]
    next_offset: int | None


class DataRefreshRequest(Input):
    due_only: bool = True


class DataRefreshError(BaseModel):
    series_id: str
    error: str


class DataRefreshStatus(BaseModel):
    status: Literal["idle", "running", "completed", "failed"]
    due_only: bool = False
    started_at: str | None = None
    finished_at: str | None = None
    total: int = 0
    succeeded: int = 0
    failed: int = 0
    rows_new: int = 0
    errors: list[DataRefreshError] = Field(default_factory=list)
    message: str | None = None


class StrategyFamily(BaseModel):
    name: str
    description: str
    parameters: JsonObject
    frequency: list[str]
    availability_lag: int
    constraints: list[str]


class Experiment(BaseModel):
    id: str
    kind: Kind
    name: str
    created_at: str
    parent_id: str | None
    config: JsonObject
    summary: JsonObject
    warnings: list[str]
    versions: JsonObject
    data_fingerprints: dict[str, str]
    result_sha256: str
    result: JsonObject | None = None


class ComparisonRequest(Input):
    ids: Annotated[list[Identifier], Field(min_length=2, max_length=12)]


class ProfileSelection(Input):
    selections: Annotated[dict[Name, Annotated[int, Field(ge=0)]], Field(min_length=1, max_length=8)]


class AnalyticsSelection(Input):
    ids: Annotated[list[Identifier], Field(min_length=1, max_length=12)]


class RecordedAnalytics(BaseModel):
    cash_weights: dict[str, dict[str, float]]
    correlation: dict[str, dict[str, float | None]] | None
    comparison_warning: str | None
    provenance_warning: str | None


class BenchmarkSelection(Input):
    equity_percent: Literal[0, 30, 50, 80, 100]


class BenchmarkLine(BaseModel):
    name: str
    base_100: dict[str, float]
    metrics: dict[str, float | None]


class StrategyBenchmarkComparison(BaseModel):
    strategy: BenchmarkLine
    benchmark: BenchmarkLine
    first: str
    last: str
    sessions: int
    exclusions: dict[str, list[str]] | None
    warnings: list[str]


class CoverageResponse(BaseModel):
    assets: list[str]
    currency: str
    first: str
    last: str
    train: list[str]
    test: list[str]
    train_ratio: float


class FrontierPoint(BaseModel):
    weights: dict[str, float]
    expected_return: float
    volatility: float


class OptimizePeriods(BaseModel):
    train: list[str]
    test: list[str]
    train_sessions: int
    test_sessions: int


class OptimizeMethodResult(BaseModel):
    method: Optimizer
    status: Literal["ok", "error"]
    error: str | None = None
    weights: dict[str, float] | None = None
    expected_return: float | None = None
    volatility: float | None = None
    risk_contributions: dict[str, float] | None = None
    test_metrics: dict[str, float | None] | None = None
    test_base_100: dict[str, float] | None = None
    test_drawdown: dict[str, float] | None = None
    strategy_spec: JsonObject


class OptimizeCompareResponse(BaseModel):
    assets: list[str]
    currency: str
    rebalance: Literal["monthly", "quarterly", "yearly"] | None
    fee_rate: float
    initial_cash: float
    allow_index_proxy: bool
    calendar_policy: Literal["strict", "intersection"]
    periods: OptimizePeriods
    results: list[OptimizeMethodResult]
    frontier: list[FrontierPoint] | None = None
    warnings: list[str]


class RobustnessPeriod(BaseModel):
    first: str
    last: str
    sessions: int


class WalkForwardWindow(BaseModel):
    index: int
    train_period: list[str]
    test_period: list[str]
    sessions: int
    metrics: dict[str, float | None] | None = None
    base_100: dict[str, float] | None = None
    drawdown: dict[str, float] | None = None
    error: str | None = None


class WalkForwardSummary(BaseModel):
    window_count: int
    completed_windows: int
    positive_windows: int
    positive_ratio: float | None = None
    mean_cagr: float | None = None
    median_cagr: float | None = None
    min_cagr: float | None = None
    max_cagr: float | None = None
    mean_sharpe: float | None = None
    median_sharpe: float | None = None
    min_sharpe: float | None = None
    max_sharpe: float | None = None
    worst_drawdown: float | None = None


class BootstrapResult(BaseModel):
    reason: str | None = None
    wealth_quantiles: dict[str, dict[str, float]] | None = None
    terminal_returns: list[float] | None = None
    block_size: int | None = None
    simulations: int | None = None
    seed: int | None = None
    assumption: str | None = None


class SensitivityRow(BaseModel):
    fee_rate: float
    frequency: str | None = None
    metrics: dict[str, float | None] | None = None
    error: str | None = None


class StrategyRobustnessResponse(BaseModel):
    period: RobustnessPeriod
    full_metrics: dict[str, float | None]
    walk_forward: list[WalkForwardWindow]
    walk_forward_summary: WalkForwardSummary
    bootstrap: BootstrapResult
    sensitivity: list[SensitivityRow]
    warnings: list[str]
    limitations: list[str]


class Comparison(BaseModel):
    experiments: list[Experiment]
    note: str


class ReplayCheck(BaseModel):
    data_inputs: Literal["match", "changed", "unknown"]
    versions_match: bool
    recorded_result_matches: bool


class Replay(BaseModel):
    experiment: Experiment
    replay: ReplayCheck


class ValidationIssue(BaseModel):
    loc: list[str | int]
    msg: str
    type: str


class ErrorResponse(BaseModel):
    detail: str | list[ValidationIssue]


_RUN_REQUEST = TypeAdapter(RunRequest)


def _validate_saved_config(kind, config):
    if kind == "strategy":
        StrategySpec.model_validate(config)
    else:
        request = _RUN_REQUEST.validate_python({"kind": kind, "config": config})
        check_workload(request.config)


def _record_response(record, details):
    if not details:
        record.pop("result", None)
    return record


def _error(status, message, *, headers=None):
    return JSONResponse(status_code=status, content={"detail": message}, headers=headers)


def _validation_error(_request, exc):
    detail = [{key: issue[key] for key in ("loc", "msg", "type")} for issue in exc.errors()]
    return _error(422, detail)


def _sqlite_error(_request, exc):
    if (getattr(exc, "sqlite_errorcode", 0) & 0xff) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
        return _error(503, "Experiment registry is busy", headers={"Retry-After": "1"})
    return _error(500, "Experiment registry unavailable")


def create_app(
    store: ExperimentStore | None = None,
    live_store: LiveStore | None = None,
    job_manager: JobManager | None = None,
) -> FastAPI:
    app = FastAPI(title="Portfolio Engine V2", version="2.1.0")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(ValidationError, _validation_error)
    app.add_exception_handler(ProtocolConflict, lambda _, exc: _error(409, str(exc)))
    app.add_exception_handler(KeyError, lambda _, exc: _error(404, str(exc.args[0])))
    app.add_exception_handler(FileNotFoundError, lambda _, exc: _error(503, "Local financial data unavailable"))
    app.add_exception_handler(ValueError, lambda _, exc: _error(422, str(exc)))
    app.add_exception_handler(ArithmeticError, lambda _, exc: _error(422, str(exc)))
    app.add_exception_handler(sqlite3.Error, _sqlite_error)

    registry = store if store is not None else ExperimentStore()
    live_registry = live_store if live_store is not None else LiveStore()
    jobs = job_manager if job_manager is not None else JobManager(registry)
    # Python 3.12 warning capture is process-global. Keep one engine run at a time.
    calculations = BoundedSemaphore(1)
    refresh_lock = Lock()
    refresh_state: dict = DataRefreshStatus(status="idle").model_dump()
    api = APIRouter(prefix="/api/v1")

    def _run_refresh(due_only: bool) -> None:
        try:
            summary = data.refresh_all(due_only=due_only)
        except Exception as exc:
            with refresh_lock:
                refresh_state.update({
                    "status": "failed",
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "message": str(exc) or type(exc).__name__,
                })
        else:
            with refresh_lock:
                refresh_state.update({
                    "status": "completed",
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "total": summary["total"],
                    "succeeded": summary["succeeded"],
                    "failed": summary["failed"],
                    "rows_new": summary["rows_new"],
                    "errors": summary["errors"][:50],
                    "message": None,
                })
        finally:
            terminal_store.clear_cache()

    @contextmanager
    def calculation_slot():
        if not calculations.acquire(blocking=False):
            raise HTTPException(429, "A local calculation is already running", headers={"Retry-After": "1"})
        try:
            yield
        finally:
            calculations.release()

    @api.get("/series", tags=["Data"])
    def search_series(q: QueryText = "", limit: Limit = 50,
                      offset: Annotated[int, Query(ge=0)] = 0,
                      assets_only: bool = False,
                      allow_index_proxy: bool = False) -> SeriesPage:
        matches = data.search_series(q, assets_only=assets_only, allow_index_proxy=allow_index_proxy)
        page = json_ready(matches.iloc[offset:offset + limit])
        return {"items": list(page.values()), "next_offset": offset + limit if offset + limit < len(matches) else None}

    @api.get("/series/{series_id}", tags=["Data"])
    def series_info(series_id: Name) -> SeriesInfo:
        return data.metadata(series_id)

    @api.get("/data/refresh", tags=["Data"])
    def data_refresh_status() -> DataRefreshStatus:
        with refresh_lock:
            return DataRefreshStatus.model_validate(refresh_state)

    @api.post("/data/refresh", status_code=202, tags=["Data"])
    def start_data_refresh(request: DataRefreshRequest | None = None) -> DataRefreshStatus:
        due_only = request.due_only if request is not None else True
        with refresh_lock:
            if refresh_state["status"] == "running":
                return DataRefreshStatus.model_validate(refresh_state)
            refresh_state.clear()
            refresh_state.update(DataRefreshStatus(
                status="running",
                due_only=due_only,
                started_at=datetime.now(timezone.utc).isoformat(),
            ).model_dump())
            snapshot = DataRefreshStatus.model_validate(refresh_state)
        Thread(target=_run_refresh, args=(due_only,), daemon=True, name="fde-refresh").start()
        return snapshot

    @api.get("/strategy-families", tags=["Discovery"])
    def strategy_families() -> list[StrategyFamily]:
        return [describe_strategy(name) for name in STRATEGIES]

    @api.get("/optimizers", tags=["Discovery"])
    def optimizers() -> list[Optimizer]:
        return list(METHODS)

    def save_draft(draft, *, name=None, parent_id=None):
        config = draft.config.payload()
        result = {"strategy_config": config}
        if draft.backtest is not None:
            result["backtest_config"] = draft.backtest.payload()
        return registry.save("strategy", config, result, name=name, parent_id=parent_id)

    @api.post("/strategies", status_code=201, response_model_exclude_unset=True, tags=["Strategies"])
    def create_strategy(draft: StrategyDraft) -> Experiment:
        return _record_response(save_draft(draft, name=draft.name), False)

    @api.post("/strategies/{identifier}/versions", status_code=201,
              response_model_exclude_unset=True, tags=["Strategies"])
    def configure_strategy(identifier: Identifier, draft: StrategyDraft) -> Experiment:
        parent = registry.get(identifier, details=False)
        if parent["kind"] != "strategy":
            raise HTTPException(404, "Strategy draft not found")
        version = save_draft(draft, name=draft.name or parent["name"], parent_id=identifier)
        return _record_response(version, False)

    @api.post("/strategies/{identifier}/backtest", status_code=201,
              response_model_exclude_unset=True, tags=["Strategies"])
    def backtest_strategy(identifier: Identifier) -> Experiment:
        with calculation_slot():
            strategy = registry.get(identifier)
            if strategy["kind"] != "strategy":
                raise HTTPException(404, "Strategy draft not found")
            saved = strategy.get("result", {}).get("backtest_config")
            if not saved:
                raise ValueError("Cette stratégie ne contient pas de configuration de backtest ; modifiez-la pour sélectionner ses actifs.")
            assets = list(saved["initial_weights"])
            if saved.get("benchmark") and saved["benchmark"] not in assets:
                assets.append(saved["benchmark"])
            inspection = data.inspect_market(assets, saved["currency"], allow_index_proxy=saved.get("allow_index_proxy", False))
            for item in inspection["items"]:
                coverage = item.get("coverage") or {}
                if not item["metadata_compatible"] or not coverage.get("first_data_date") or not coverage.get("last_data_date"):
                    raise ValueError(f"Données indisponibles pour {item['series_id']}: {item.get('reason') or 'couverture inconnue'}")
            start = max(item["coverage"]["first_data_date"][:10] for item in inspection["items"])
            end = min(item["coverage"]["last_data_date"][:10] for item in inspection["items"])
            config = BacktestConfig.model_validate({**saved, "start": start, "end": end, "warmup_start": None})
            check_workload(config)
            record = registry.run("backtest", config.payload(), name=strategy["name"], parent_id=identifier)
        return record

    @api.post("/strategies/{identifier}/benchmark", tags=["Strategies"])
    def compare_strategy_benchmark(identifier: Identifier, choice: BenchmarkSelection) -> StrategyBenchmarkComparison:
        with calculation_slot():
            record = registry.get(identifier)
            if record["kind"] != "strategy":
                raise HTTPException(404, "Strategy draft not found")
            saved = record.get("result", {}).get("backtest_config")
            if not saved:
                raise ValueError("Cette stratégie ne contient pas de configuration de backtest.")
            if saved["currency"] != "USD":
                raise ValueError("Ces exemples utilisent des séries en USD ; la stratégie doit être en USD.")
            equity = choice.equity_percent / 100
            weights = {key: value for key, value in {
                "MSCI_WORLD_NET_USD": equity, "YAHOO_AGG": 1 - equity,
            }.items() if value > 0}
            original_assets = list(saved["initial_weights"])
            if saved.get("benchmark") and saved["benchmark"] not in original_assets:
                original_assets.append(saved["benchmark"])
            # The example explicitly opts into the MSCI index proxy. It does not
            # override the strategy's own opt-in for any of its original assets.
            checks = [data.inspect_market(original_assets, saved["currency"],
                                          allow_index_proxy=saved.get("allow_index_proxy", False)),
                      data.inspect_market(list(weights), "USD", allow_index_proxy=True)]
            items = [item for report in checks for item in report["items"]]
            for item in items:
                coverage = item.get("coverage") or {}
                if not item["metadata_compatible"] or not coverage.get("first_data_date") or not coverage.get("last_data_date"):
                    raise ValueError(f"Données indisponibles pour {item['series_id']}: {item.get('reason') or 'couverture inconnue'}")
            start = max(item["coverage"]["first_data_date"][:10] for item in items)
            end = min(item["coverage"]["last_data_date"][:10] for item in items)
            strategy_config = BacktestConfig.model_validate({**saved, "start": start, "end": end,
                                                              "warmup_start": None, "calendar_policy": "intersection"})
            benchmark_config = BacktestConfig.model_validate({
                "initial_weights": weights, "currency": "USD", "start": start, "end": end,
                "initial_cash": saved.get("initial_cash", 1_000_000), "fee_rate": saved.get("fee_rate", 0),
                "allow_index_proxy": True, "calendar_policy": "intersection",
                "rebalance": "yearly" if len(weights) > 1 else None,
            })
            for config in (strategy_config, benchmark_config):
                check_workload(config, max_backtest_days=50 * 366)
            ids = list(dict.fromkeys([*original_assets, *weights]))
            inputs = data.load_market_inputs(ids, start, end, "USD", allow_index_proxy=True,
                                             expected_sessions=saved.get("expected_sessions"),
                                             calendar_policy="intersection")
            strategy = run_backtest(**strategy_config.payload(), _inputs=inputs)
            benchmark = run_backtest(**benchmark_config.payload(), _inputs=inputs)
            first, last = strategy.nav.index[[0, -1]]
            reports = [analyze(strategy), analyze(benchmark)]
            warning = [info["data_quality"]["warning"] for info in inputs.series.values()
                       if info.get("data_quality", {}).get("warning")]
            return json_ready({"strategy": {"name": record["name"], "base_100": reports[0].base_100, "metrics": reports[0].metrics},
                               "benchmark": {"name": f"{choice.equity_percent} % MSCI World / {100 - choice.equity_percent} % obligations US", "base_100": reports[1].base_100, "metrics": reports[1].metrics},
                               "first": first.date().isoformat(), "last": last.date().isoformat(),
                               "sessions": len(strategy.nav), "exclusions": inputs.calendar_exclusions,
                               "warnings": warning})

    @api.post("/series/coverage", tags=["Data"])
    def series_coverage(request: CoverageRequest) -> CoverageResponse:
        cov = common_coverage(
            request.assets,
            currency=request.currency,
            allow_index_proxy=request.allow_index_proxy,
        )
        split = auto_train_test_split(cov["first"], cov["last"], train_ratio=float(request.train_ratio))
        return {**cov, **split}

    @api.post("/optimize/compare", tags=["Calculations"])
    def optimize_compare(request: OptimizeCompareRequest) -> OptimizeCompareResponse:
        with calculation_slot():
            payload = request.payload()
            if payload.get("methods") is None:
                payload.pop("methods", None)
            result = compare_optimizations(**payload)
        return json_ready(result)

    @api.post("/strategies/{identifier}/robustness", tags=["Strategies"])
    def strategy_robustness_diagnostic(
        identifier: Identifier,
        options: StrategyRobustnessRequest | None = None,
    ) -> StrategyRobustnessResponse:
        with calculation_slot():
            record = registry.get(identifier)
            if record["kind"] != "strategy":
                raise HTTPException(404, "Strategy draft not found")
            saved = record.get("result", {}).get("backtest_config")
            if not saved:
                raise ValueError("Cette stratégie ne contient pas de configuration de backtest.")
            params = options.payload() if options is not None else {}
            result = strategy_robustness(saved, **params)
        return json_ready(result)

    @api.post("/runs", status_code=201, response_model_exclude_unset=True, tags=["Calculations"])
    def run(request: RunRequest, details: bool = False) -> Experiment:
        check_workload(request.config)
        with calculation_slot():
            record = registry.run(request.kind, request.config.payload(), name=request.name)
        return _record_response(record, details)

    @api.post("/jobs", status_code=202, tags=["Calculations"])
    def submit_job(request: RunRequest) -> JobRecord:
        check_workload(request.config)
        return jobs.submit(request.kind, request.config.payload(), name=request.name)

    @api.get("/jobs", tags=["Calculations"])
    def list_jobs(limit: Limit = 50) -> list[JobRecord]:
        return jobs.list(limit=limit)

    @api.get("/jobs/{job_id}", tags=["Calculations"])
    def get_job(job_id: LiveId) -> JobRecord:
        return jobs.get(job_id)

    @api.post("/jobs/{job_id}/cancel", tags=["Calculations"])
    def cancel_job(job_id: LiveId) -> JobRecord:
        return jobs.cancel(job_id)

    @api.get("/jobs/{job_id}/events", tags=["Calculations"])
    def stream_job_events(job_id: LiveId) -> StreamingResponse:
        jobs.get(job_id)
        return StreamingResponse(
            jobs.stream_events(job_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )

    @api.get("/experiments", response_model_exclude_unset=True, tags=["Experiments"])
    def list_experiments(kind: Kind | None = None, q: QueryText | None = None,
                         since: IsoDate | None = None, limit: Limit = 50) -> list[Experiment]:
        records = registry.list(kind=kind, query=q, since=since, limit=limit)
        if kind == "strategy":
            for record in records:
                record["result"] = registry.get(record["id"])["result"]
        return records

    @api.post("/experiments/compare", response_model_exclude_unset=True, tags=["Experiments"])
    def compare_experiments(request: ComparisonRequest) -> Comparison:
        return registry.compare(*request.ids)

    @api.post("/experiments/analytics", tags=["Experiments"])
    def recorded_analytics(request: AnalyticsSelection) -> RecordedAnalytics:
        if len(set(request.ids)) != len(request.ids):
            raise ValueError("Each backtest must be selected only once")
        records = {identifier: registry.get(identifier) for identifier in request.ids}
        if any(record["kind"] != "backtest" and not (record["kind"] == "optimize"
               and record.get("config", {}).get("mode") == "historical"
               and isinstance(record.get("result", {}).get("analytics"), dict))
               for record in records.values()):
            raise ValueError("Only backtests and historical optimizations can be analyzed")
        return json_ready(recorded_comparison(records))

    @api.get("/experiments/{identifier}", response_model_exclude_unset=True, tags=["Experiments"])
    def get_experiment(identifier: Identifier, details: bool = False) -> Experiment:
        return registry.get(identifier, details=details)

    @api.post("/experiments/{identifier}/rerun", status_code=201,
              response_model_exclude_unset=True, tags=["Experiments"])
    def rerun_experiment(identifier: Identifier, details: bool = False) -> Replay:
        with calculation_slot():
            response = registry.rerun(identifier, validate_config=_validate_saved_config)
        _record_response(response["experiment"], details)
        return response

    @api.post("/experiments/{identifier}/final", status_code=201,
              response_model_exclude_unset=True, tags=["Experiments"])
    def open_final(identifier: Identifier) -> Experiment:
        with calculation_slot():
            return registry.open_final(identifier)

    @api.post("/experiments/{identifier}/profiles", status_code=201,
              response_model_exclude_unset=True, tags=["Experiments"])
    def freeze_profiles(identifier: Identifier, request: ProfileSelection) -> Experiment:
        with calculation_slot():
            return registry.freeze_profiles(identifier, request.selections)

    @api.delete("/experiments/{identifier}", status_code=204, tags=["Experiments"])
    def delete_experiment(identifier: Identifier) -> Response:
        registry.delete(identifier)
        return Response(status_code=204)

    @api.get("/terminal/catalog", tags=["Terminal"])
    def terminal_catalog() -> TerminalCatalogResponse:
        return get_catalog()

    @api.get("/terminal/view", tags=["Terminal"])
    def terminal_view(
        tab: Literal["overview", "markets", "economics"],
        subtab: str | None = None,
        period: Period | None = None,
        geo_mode: GeoMode = "focus",
        regions: str | None = None,
        panel_periods: str | None = None,
    ) -> TerminalViewResponse:
        region_list = [r.strip() for r in regions.split(",") if r.strip()] if regions else None
        overrides: dict[str, Period] = {}
        if panel_periods:
            for item in panel_periods.split(","):
                if ":" not in item:
                    continue
                pid, raw_p = item.split(":", 1)
                pid, raw_p = pid.strip(), raw_p.strip()
                if pid and raw_p in PERIOD_ORDER:
                    overrides[pid] = raw_p  # type: ignore[assignment]
                elif pid and raw_p:
                    raise ValueError(f"Invalid panel period {raw_p!r}")
        return get_view(
            tab,
            subtab=subtab,
            period=period,
            geo_mode=geo_mode,
            regions=region_list,
            panel_periods=overrides or None,
        )

    @api.get("/terminal/indicators/{indicator_id}", tags=["Terminal"])
    def terminal_indicator(indicator_id: Name, period: Period = "MAX") -> IndicatorDetailResponse:
        return get_indicator_detail(indicator_id, period=period)

    @api.get("/terminal/sectors/rotation", tags=["Terminal"])
    def terminal_sector_rotation(
        region: SectorRotationRegion = "US",
        method: SectorRotationMethod = "dual",
        base: SectorRotationBase = "capw",
        as_of: IsoDate | None = None,
    ) -> SectorRotationResponse:
        return compute_sector_rotation(region=region, method=method, base=base, as_of=as_of)

    @api.get("/terminal/sectors/prospective", tags=["Terminal"])
    def terminal_sector_prospective() -> ProspectiveLedgerResponse:
        return evaluate_prospective_ledger()

    @api.get("/live/portfolios", tags=["Live"])
    def list_live_portfolios(
        management_type: Literal["classic", "benchmarked", "profiled"] | None = None,
        lineup: str | None = None,
        status: Literal["active", "archived"] | None = None,
    ) -> list[PortfolioSummary]:
        items = live_registry.list_portfolios(
            management_type=management_type, lineup=lineup, status=status
        )
        return [build_portfolio_summary(live_registry, p) for p in items]

    @api.post("/live/portfolios", status_code=201, tags=["Live"])
    def create_live_portfolio(request: CreatePortfolioRequest) -> PortfolioDetailResponse:
        created = live_registry.create_portfolio(request)
        refresh_portfolios(live_registry, portfolio_ids=[created["id"]])
        return build_portfolio_detail(live_registry, created["id"])

    @api.get("/live/portfolios/{portfolio_id}", tags=["Live"])
    def get_live_portfolio(portfolio_id: LiveId) -> PortfolioDetailResponse:
        return build_portfolio_detail(live_registry, portfolio_id)

    @api.get("/live/portfolios/{portfolio_id}/composition", tags=["Live"])
    def get_live_portfolio_composition(portfolio_id: LiveId) -> CompositionResponse:
        return build_portfolio_composition(live_registry, portfolio_id)

    @api.get("/live/portfolios/{portfolio_id}/factsheet.pdf", tags=["Live"])
    def get_live_portfolio_factsheet_pdf(portfolio_id: LiveId) -> Response:
        pdf_bytes = render_factsheet_pdf(live_registry, portfolio_id)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'inline; filename="factsheet-{portfolio_id}.pdf"'
            },
        )

    @api.post("/live/compare", tags=["Live"])
    def compare_live_portfolios(request: ComparePortfoliosRequest) -> ComparePortfoliosResponse:
        return compare_portfolios(live_registry, request.portfolio_ids)

    @api.post("/live/promote", status_code=201, tags=["Live"])
    def promote_lab_experiment(request: PromoteExperimentRequest) -> PromoteExperimentResponse:
        return promote_experiment_to_live(registry, live_registry, request)

    @api.get("/live/signal-rules", tags=["Live"])
    def get_live_signal_rules() -> list[SignalRuleInfo]:
        return list_signal_rules()

    @api.get("/live/portfolios/{portfolio_id}/signals", tags=["Live"])
    def get_live_portfolio_signals(
        portfolio_id: LiveId, period: Period = "1Y"
    ) -> PortfolioSignalsResponse:
        return get_portfolio_signals(live_registry, portfolio_id, period=period)

    @api.post("/live/portfolios/{portfolio_id}/signals/evaluate", tags=["Live"])
    def evaluate_live_portfolio_signals(
        portfolio_id: LiveId, request: EvaluateSignalsRequest | None = None
    ) -> PortfolioSignalsResponse:
        req = request or EvaluateSignalsRequest()
        return evaluate_and_propose(
            live_registry,
            portfolio_id,
            create_proposal=req.create_proposal,
            trade_date=req.trade_date,
            period=req.period,
        )

    @api.post("/live/portfolios/{portfolio_id}/rebalances/{event_id}/decide", tags=["Live"])
    def decide_live_proposal(
        portfolio_id: LiveId, event_id: LiveId, request: ProposalDecisionRequest
    ) -> RebalanceEventResponse:
        ev = live_registry.decide_proposal(
            portfolio_id,
            event_id,
            action=request.action,
            trade_date=request.trade_date,
            holdings=request.holdings,
            rationale=request.rationale,
        )
        if request.action == "approve":
            refresh_portfolios(live_registry, portfolio_ids=[portfolio_id])
        return RebalanceEventResponse(**ev)

    @api.patch("/live/portfolios/{portfolio_id}", tags=["Live"])
    def update_live_portfolio(
        portfolio_id: LiveId, request: UpdatePortfolioRequest
    ) -> PortfolioDetailResponse:
        live_registry.update_portfolio(portfolio_id, request)
        return build_portfolio_detail(live_registry, portfolio_id)

    @api.delete("/live/portfolios/{portfolio_id}", status_code=204, tags=["Live"])
    def delete_live_portfolio(portfolio_id: LiveId) -> Response:
        live_registry.delete_portfolio(portfolio_id)
        return Response(status_code=204)

    @api.post("/live/portfolios/{portfolio_id}/rebalances", status_code=201, tags=["Live"])
    def rebalance_live_portfolio(
        portfolio_id: LiveId, request: RebalanceRequest
    ) -> RebalanceEventResponse:
        event = live_registry.record_rebalance(portfolio_id, request)
        refresh_portfolios(live_registry, portfolio_ids=[portfolio_id])
        return RebalanceEventResponse(**event)

    @api.post("/live/refresh", tags=["Live"])
    def refresh_live_portfolios(request: RefreshRequest | None = None) -> RefreshResponse:
        req = request or RefreshRequest()
        return refresh_portfolios(
            live_registry, portfolio_ids=req.portfolio_ids, as_of=req.as_of
        )

    @api.get("/live/funds/{series_id}", tags=["Live"])
    def get_live_fund_metadata(series_id: Name) -> FundMetadataResponse:
        local = live_registry.get_fund_metadata(series_id) or {}
        try:
            fde_meta = data.metadata(series_id)
        except Exception:
            fde_meta = {}
        return FundMetadataResponse(
            series_id=series_id,
            name=fde_meta.get("name"),
            currency=fde_meta.get("currency"),
            provider=fde_meta.get("provider"),
            frequency=fde_meta.get("frequency"),
            isin=local.get("isin"),
            asset_class=local.get("asset_class"),
            region=local.get("region"),
            category=local.get("category"),
            ter_bps=local.get("ter_bps"),
            srri=local.get("srri"),
            manager=local.get("manager"),
            notes=local.get("notes"),
        )

    @api.put("/live/funds/{series_id}", tags=["Live"])
    def put_live_fund_metadata(
        series_id: Name, request: FundMetadataRequest
    ) -> FundMetadataResponse:
        live_registry.upsert_fund_metadata(series_id, request)
        return get_live_fund_metadata(series_id)

    app.include_router(api, responses={
        code: {"description": description, "model": ErrorResponse}
        for code, description in {
            404: "Unknown series or experiment",
            409: "Final test protocol conflict",
            422: "Invalid input or local workload limit",
            429: "Local calculation already running",
            503: "Local storage unavailable or busy",
        }.items()
    })

    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    index_html = frontend_dist / "index.html"
    if index_html.is_file():
        assets_dir = frontend_dist / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")

        @app.get("/", include_in_schema=False)
        def serve_frontend_root() -> FileResponse:
            return FileResponse(index_html)

    return app


app = create_app()


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
