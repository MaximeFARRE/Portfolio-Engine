"""Local REST access to financial data and recorded Strategy Lab calculations."""

from contextlib import contextmanager
from typing import Annotated, Literal
import sqlite3
from threading import BoundedSemaphore

from fastapi import APIRouter, FastAPI, HTTPException, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, JsonValue, TypeAdapter, ValidationError
import uvicorn

from portfolio_engine import data
from portfolio_engine.api_models import (
    Identifier, Input, IsoDate, Name, Optimizer, RunRequest, StrategyDraft, StrategySpec, check_workload,
)
from portfolio_engine.strategy_lab.analytics import recorded_comparison
from portfolio_engine.strategy_lab.optimization import METHODS
from portfolio_engine.strategy_lab.runs import KINDS, ExperimentStore, ProtocolConflict, json_ready
from portfolio_engine.strategy_lab.strategies import STRATEGIES, describe_strategy

Kind = Literal[*KINDS]
JsonObject = dict[str, JsonValue]
QueryText = Annotated[str, Query(max_length=120)]
Limit = Annotated[int, Query(ge=1, le=100)]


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


def create_app(store: ExperimentStore | None = None) -> FastAPI:
    app = FastAPI(title="Portfolio Engine V2", version="1.0.0")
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
    # Python 3.12 warning capture is process-global. Keep one engine run at a time.
    calculations = BoundedSemaphore(1)
    api = APIRouter(prefix="/api/v1")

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
                      offset: Annotated[int, Query(ge=0)] = 0) -> SeriesPage:
        matches = data.search(q)
        page = json_ready(matches.iloc[offset:offset + limit])
        return {"items": list(page.values()), "next_offset": offset + limit if offset + limit < len(matches) else None}

    @api.get("/series/{series_id}", tags=["Data"])
    def series_info(series_id: Name) -> SeriesInfo:
        return data.metadata(series_id)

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

    @api.post("/runs", status_code=201, response_model_exclude_unset=True, tags=["Calculations"])
    def run(request: RunRequest, details: bool = False) -> Experiment:
        check_workload(request.config)
        with calculation_slot():
            record = registry.run(request.kind, request.config.payload(), name=request.name)
        return _record_response(record, details)

    @api.get("/experiments", response_model_exclude_unset=True, tags=["Experiments"])
    def list_experiments(kind: Kind | None = None, q: QueryText | None = None,
                         since: IsoDate | None = None, limit: Limit = 50) -> list[Experiment]:
        return registry.list(kind=kind, query=q, since=since, limit=limit)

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
    return app


app = create_app()


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
