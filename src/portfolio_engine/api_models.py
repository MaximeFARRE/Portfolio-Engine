"""HTTP schemas and workload limits around the existing engine configurations."""

from datetime import date
from math import prod
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from portfolio_engine.strategy_lab.optimization import METHODS
from portfolio_engine.strategy_lab.strategies import FREQUENCIES, PARAMETERS, STRATEGIES, strategy_parameters
from portfolio_engine.strategy_lab.strategy_optimization import (
    CONSTRAINT_METRICS, DIRECTIONS, _expand_range, _parameters, _periods, allocation_grid,
)

MAX_ASSETS = 20
MAX_DAYS = 25 * 366
MAX_TRIALS = 64
MAX_SIMULATIONS = 160


def _iso(value: str) -> str:
    date.fromisoformat(value)
    return value


IsoDate = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$"), AfterValidator(_iso)]
Name = Annotated[str, StringConstraints(min_length=1, max_length=120)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Number = int | float
Scalar = Number | Name | bool | None
Fraction = Annotated[Number, Field(ge=0, le=1)]
Nonnegative = Annotated[Number, Field(ge=0)]
Fee = Annotated[Number, Field(ge=0, lt=1)]
RiskFree = Annotated[Number, Field(gt=-1)]
Positive = Annotated[Number, Field(gt=0)]
Annualization = Annotated[int, Field(ge=1, le=366)]
Weights = Annotated[dict[Name, Fraction], Field(max_length=MAX_ASSETS)]
UniverseWeights = Annotated[dict[Name, Fraction], Field(min_length=1, max_length=MAX_ASSETS)]
Factors = Annotated[dict[Name, Nonnegative], Field(max_length=MAX_ASSETS)]
Assets = Annotated[list[Name], Field(min_length=2, max_length=MAX_ASSETS)]
Bounds = Annotated[list[IsoDate], Field(min_length=2, max_length=2)]
Optimizer = Literal[*METHODS]
Frequency = Literal[*FREQUENCIES]
Rebalance = Literal["monthly", "quarterly", "yearly"]
Availability = Literal["assumed_next_session"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    def payload(self):
        return self.model_dump(mode="json", exclude_unset=True)


class StrategySpec(Input):
    name: Literal[*STRATEGIES]
    params: Annotated[dict[Name, Number | None], Field(max_length=8)] | None = None
    frequency: Frequency = "monthly"
    availability_lag: Annotated[int, Field(ge=1, le=MAX_DAYS)] = 1
    max_weights: Weights | None = None
    min_exposure: Nonnegative | None = None
    max_exposure: Nonnegative | None = None

    @model_validator(mode="after")
    def check_family(self):
        if self.params:
            if any(value is None and key != "absolute_window" for key, value in self.params.items()):
                raise ValueError("Only absolute_window may be null")
        strategy_parameters(self.name, self.params)
        return self


class Universe(Input):
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
    allow_index_proxy: bool = False
    expected_sessions: Annotated[list[IsoDate], Field(min_length=1, max_length=MAX_DAYS)] | None = None
    calendar_policy: Literal["strict", "intersection"] = "strict"


class Trading(Universe):
    benchmark: Name | None = None
    fee_rate: Fee = 0.0
    initial_cash: Positive = 1_000_000.0
    leverage: Factors | None = None
    availability: Availability | None = None
    warmup_start: IsoDate | None = None


class StrategyTrading(Trading):
    initial_weights: UniverseWeights
    strategy: StrategySpec | None = None
    rebalance: Rebalance | None = None


class BacktestConfig(StrategyTrading):
    start: IsoDate
    end: IsoDate
    decisions: Annotated[dict[IsoDate, Weights], Field(max_length=MAX_DAYS)] | None = None


class StrategyDraft(Input):
    config: StrategySpec
    name: Name | None = None
    backtest: BacktestConfig | None = None

    @model_validator(mode="after")
    def consistent_strategy(self):
        if self.backtest is not None:
            if self.backtest.strategy != self.config:
                raise ValueError("Backtest strategy must match the draft strategy")
            if self.backtest.decisions is not None or self.backtest.rebalance is not None:
                raise ValueError("A strategy cannot be combined with manual decisions or rebalance")
            check_workload(self.backtest)
        return self


class AnalyticsConfig(Input):
    runs: Annotated[dict[Name, BacktestConfig], Field(min_length=1, max_length=8)]
    benchmarks: Annotated[dict[Name, BacktestConfig], Field(max_length=4)] = Field(default_factory=dict)
    risk_free: RiskFree = 0.0
    annualization: Annualization = 252
    rolling_window: Annotated[int, Field(ge=2, le=MAX_DAYS)] = 63


class Allocation(Input):
    method: Optimizer
    min_weights: Fraction | Weights = 0.0
    max_weights: Fraction | Weights = 1.0
    exposure_factors: Factors | None = None
    min_exposure: Nonnegative | None = None
    max_exposure: Nonnegative | None = None
    risk_aversion: Positive = 1.0
    risk_free: RiskFree = 0.0
    annualization: Annualization = 252
    cvar_confidence: Annotated[Number, Field(gt=0, lt=1)] = 0.95
    views: Annotated[list[Annotated[str, StringConstraints(min_length=1, max_length=200)]], Field(min_length=1, max_length=20)] | None = None
    view_confidences: Annotated[list[Annotated[Number, Field(gt=0, le=1)]], Field(min_length=1, max_length=20)] | None = None
    bl_tau: Positive = 0.05


class RollingAllocation(Allocation):
    lookback: Annotated[int, Field(ge=3, le=MAX_DAYS)] = 252
    frequency: Rebalance = "monthly"


class SingleOptimization(Universe, Allocation):
    mode: Literal["single"] = "single"
    assets: Assets
    start: IsoDate
    end: IsoDate
    previous_weights: Weights | None = None
    max_turnover: Fraction | None = None
    frontier_size: Annotated[int, Field(ge=2, le=32)] | None = None


class HistoricalOptimization(Trading, RollingAllocation):
    mode: Literal["historical"]
    assets: Assets
    start: IsoDate
    end: IsoDate


class StudyBase(StrategyTrading):
    allocation_optimizer: RollingAllocation | None = None

    @model_validator(mode="after")
    def check_rule(self):
        if self.allocation_optimizer and (self.strategy or self.rebalance):
            raise ValueError("Choose the rolling allocator or a backtest strategy")
        return self


class Periods(Input):
    research: Bounds
    validation: Bounds
    test: Bounds


class MetricConstraint(Input):
    metric: Literal[*sorted(CONSTRAINT_METRICS)]
    op: Literal["<=", ">="]
    value: Number


class WeightBounds(Input):
    min: Fraction = 0
    max: Fraction = 1


class ClassBounds(WeightBounds):
    assets: Annotated[list[Name], Field(min_length=1, max_length=MAX_ASSETS)]


class AllocationGrid(Input):
    step: Annotated[Number, Field(gt=0, le=1)]
    max_assets: Annotated[int, Field(ge=1, le=MAX_ASSETS)] | None = None
    assets: dict[Name, WeightBounds] = Field(default_factory=dict)
    classes: dict[Name, ClassBounds] = Field(default_factory=dict)


class RiskProfile(Input):
    objective: Literal[*DIRECTIONS]
    constraints: Annotated[list[MetricConstraint], Field(max_length=16)] = Field(default_factory=list)


class SearchOptions(Input):
    objectives: Annotated[list[Literal[*DIRECTIONS]], Field(min_length=1, max_length=len(DIRECTIONS))] | None = None
    constraints: Annotated[list[MetricConstraint], Field(max_length=16)] | None = None
    method: Literal["grid", "optuna", "auto"] = "grid"
    n_trials: Annotated[int, Field(ge=1, le=100000)] | None = None
    seed: Annotated[int, Field(ge=0, lt=2**32)] = 0
    risk_free: RiskFree = 0.0
    annualization: Annualization = 252


class RangeSpec(Input):
    min: Number
    max: Number
    step: Positive | None = None

    @model_validator(mode="after")
    def ordered_bounds(self):
        if self.min >= self.max:
            raise ValueError("Range requires min < max")
        if self.step is not None and self.step > self.max - self.min:
            raise ValueError("Range step cannot exceed max - min")
        return self


SpaceValue = Annotated[list[Scalar], Field(min_length=1, max_length=MAX_TRIALS)] | RangeSpec


class Study(Input):
    base_config: StudyBase
    periods: Periods
    space: Annotated[dict[Name, SpaceValue], Field(max_length=12)] = Field(default_factory=dict)
    protocol: Name = "default"
    allocation: AllocationGrid | None = None
    profiles: Annotated[dict[Name, RiskProfile], Field(max_length=8)] | None = None


class SearchConfig(Study, SearchOptions):
    evaluate_test: bool = False


class WalkForward(Input):
    train_size: Annotated[int, Field(ge=2, le=MAX_DAYS)]
    validation_size: Annotated[int, Field(ge=2, le=MAX_DAYS)]
    test_size: Annotated[int, Field(ge=2, le=MAX_DAYS)]
    expanding: bool = False


class Sensitivity(Input):
    fee_rates: Annotated[list[Fee], Field(min_length=1, max_length=8)] = Field(default_factory=list)
    frequencies: Annotated[list[Frequency | Literal["yearly"] | None], Field(min_length=1, max_length=8)] = Field(default_factory=list)


class Bootstrap(Input):
    block_size: Annotated[int, Field(ge=2, le=MAX_DAYS)] = 10
    simulations: Annotated[int, Field(ge=2, le=1000)] = 500
    seed: Annotated[int, Field(ge=0, lt=2**32)] = 0


class SelectionDiagnostics(Input):
    complete_cohort: bool = False
    dsr_assumptions: bool = False
    n_blocks: Literal[4, 6, 8, 10, 12] = 8


class ValidateConfig(Study):
    search: SearchOptions | None = None
    walk_forward: WalkForward | None = None
    label_horizon: Annotated[int, Field(ge=0, le=MAX_DAYS)] = 0
    embargo: Annotated[int, Field(ge=0, le=MAX_DAYS)] = 0
    stress_periods: Annotated[dict[Name, Bounds], Field(max_length=12)] | None = None
    subperiods: Annotated[dict[Name, Bounds], Field(max_length=12)] | None = None
    sensitivity: Sensitivity | None = None
    bootstrap: Bootstrap | None = None
    selection_diagnostics: SelectionDiagnostics | None = None
    evaluate_final: bool = False


class Calculation(Input):
    name: Name | None = None


class BacktestRequest(Calculation):
    kind: Literal["backtest"]
    config: BacktestConfig


class AnalyticsRequest(Calculation):
    kind: Literal["analytics"]
    config: AnalyticsConfig


class OptimizationRequest(Calculation):
    kind: Literal["optimize"]
    config: SingleOptimization | HistoricalOptimization


class SearchRequest(Calculation):
    kind: Literal["strategy-search"]
    config: SearchConfig


class ValidationRequest(Calculation):
    kind: Literal["validate"]
    config: ValidateConfig


RunRequest = Annotated[BacktestRequest | AnalyticsRequest | OptimizationRequest | SearchRequest | ValidationRequest,
                       Field(discriminator="kind")]


def _days(start, end, warmup=None, *, max_days=MAX_DAYS):
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    before = date.fromisoformat(warmup) if warmup else first
    if not before <= first <= last:
        raise ValueError("Dates must be ordered: warmup, start and end")
    days = (last - before).days + 1
    if days > max_days:
        raise ValueError(f"Date range exceeds {max_days} calendar days")
    return days


_CHOICES = {
    "strategy.name": STRATEGIES,
    "strategy.frequency": FREQUENCIES,
    "rebalance": {None, "monthly", "quarterly", "yearly"},
    "allocation_optimizer.method": METHODS,
    "allocation_optimizer.frequency": {"monthly", "quarterly", "yearly"},
}
_PARAMETER_DEFAULTS = {key: value for family in PARAMETERS.values() for key, value in family.items()}


def _check_choice_types(space):
    for path, spec in space.items():
        if isinstance(spec, RangeSpec):
            if path in _CHOICES:
                raise ValueError(f"Range is not supported for {path}")
            bounds = [spec.min, spec.max, *([spec.step] if spec.step is not None else [])]
            if path.startswith("strategy.params."):
                key = path.rsplit(".", 1)[-1]
                if key not in _PARAMETER_DEFAULTS:
                    raise ValueError(f"Unknown strategy parameter: {key}")
                default = _PARAMETER_DEFAULTS[key]
                if default is None or type(default) is int:
                    valid = all(type(v) is int for v in bounds)
                else:
                    valid = all(type(v) in (int, float) for v in bounds)
            elif path == "allocation_optimizer.lookback":
                valid = all(type(v) is int for v in bounds) and 3 <= spec.min and spec.max <= MAX_DAYS
            else:
                valid = all(type(v) in (int, float) for v in bounds) and 0 <= spec.min and spec.max <= 1
            if not valid:
                raise ValueError(f"Invalid range for {path}")
            continue
        choices = spec
        if path in _CHOICES:
            valid = all(choice in _CHOICES[path] for choice in choices)
        elif path.startswith("strategy.params."):
            key = path.rsplit(".", 1)[-1]
            if key not in _PARAMETER_DEFAULTS:
                raise ValueError(f"Unknown strategy parameter: {key}")
            default = _PARAMETER_DEFAULTS[key]
            if default is None:
                valid = all(value is None or type(value) is int for value in choices)
            elif type(default) is int:
                valid = all(type(value) is int for value in choices)
            else:
                valid = all(type(value) in (int, float) for value in choices)
        elif path == "allocation_optimizer.lookback":
            valid = all(type(value) is int and 3 <= value <= MAX_DAYS for value in choices)
        else:
            valid = all(type(value) in (int, float) and 0 <= value <= 1 for value in choices)
        if not valid:
            raise ValueError(f"Invalid choices for {path}")


def _check_study(config: SearchConfig | ValidateConfig):
    validating = isinstance(config, ValidateConfig)
    options = (config.search or SearchOptions()) if validating else config
    if options.method == "optuna" and options.n_trials is None:
        raise ValueError("Provide n_trials when using Optuna")
    if options.method == "grid" and options.n_trials is not None:
        raise ValueError("Grid evaluates the complete space; omit n_trials")
    if config.allocation:
        base = config.base_config
        if config.space or base.strategy or base.allocation_optimizer or base.rebalance not in {"monthly", "quarterly", "yearly"}:
            raise ValueError("Allocation search requires fixed weights, periodic rebalancing and an empty space")
        count = (32 * (len(options.objectives or ["sharpe"]) + len(config.profiles or {}) + (len(options.objectives or []) > 1)) if options.method == "auto" else
                 len(allocation_grid(list(base.initial_weights), config.allocation.model_dump(exclude_none=True), node_limit=200_000)))
        trials = count if options.method == "auto" else (options.n_trials or count)
        max_trials = 10000
    else:
        if config.profiles:
            raise ValueError("Profiles require an allocation search")
        if options.n_trials is not None:
            trials = options.n_trials
        else:
            counts = [
                len(_expand_range(spec.payload(), limit=MAX_TRIALS)) if isinstance(spec, RangeSpec) else len(spec)
                for spec in config.space.values()
            ]
            trials = prod(counts)
        max_trials = MAX_TRIALS
    if trials > max_trials:
        raise ValueError(f"Study exceeds {max_trials} trials")
    periods = config.periods
    _periods(periods.payload())
    if not config.allocation:
        space_payload = {k: (v.payload() if isinstance(v, RangeSpec) else v) for k, v in config.space.items()}
        _parameters(config.base_config.payload(), space_payload)
    _check_choice_types(config.space)
    days = _days(periods.research[0], periods.test[1], config.base_config.warmup_start)
    if options.method == "auto":
        screen_budget = options.n_trials or 3000
        folds = 1
        if validating and config.walk_forward:
            folds += _days(*periods.validation) // config.walk_forward.test_size
        if screen_budget * days * folds > 500_000_000:
            raise ValueError("Study exceeds the local vector screening budget")
    evaluations = 2 * trials + 1
    if validating:
        validation_days = _days(*periods.validation)
        if config.walk_forward:
            folds = validation_days // config.walk_forward.test_size
            evaluations += folds * (2 * trials + 1)
        evaluations += len(config.stress_periods or {}) + len(config.subperiods or {})
        if config.sensitivity:
            evaluations += max(1, len(config.sensitivity.fee_rates)) * max(1, len(config.sensitivity.frequencies))
        if config.bootstrap:
            evaluations += 1
            if config.bootstrap.simulations * validation_days > 2_000_000:
                raise ValueError("Bootstrap exceeds 2,000,000 simulated observations")
    if (evaluations > (20001 if config.allocation else MAX_SIMULATIONS)
            or evaluations * days > (30_000_000 if config.allocation else 250_000)):
        raise ValueError("Study exceeds the local simulation budget")
    if config.base_config.allocation_optimizer and evaluations * (days // 28 + 2) > 480:
        raise ValueError("Study exceeds the local rolling optimization budget")


class StrategyRobustnessRequest(Input):
    risk_free: RiskFree = 0.0
    annualization: Annualization = 252
    bootstrap_blocks: Annotated[int, Field(ge=2, le=126)] = 10
    bootstrap_simulations: Annotated[int, Field(ge=2, le=500)] = 200
    bootstrap_seed: Annotated[int, Field(ge=0, le=2**31 - 1)] = 0


class CoverageRequest(Input):
    assets: Annotated[list[Name], Field(min_length=1, max_length=MAX_ASSETS)]
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] | None = None
    allow_index_proxy: bool = False
    train_ratio: Annotated[Number, Field(ge=0.1, le=0.9)] = 0.70


class OptimizeCompareRequest(Input):
    assets: Assets
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] | None = None
    methods: Annotated[list[Optimizer], Field(min_length=1, max_length=len(METHODS))] | None = None
    train_start: IsoDate | None = None
    train_end: IsoDate | None = None
    test_start: IsoDate | None = None
    test_end: IsoDate | None = None
    train_ratio: Annotated[Number, Field(ge=0.1, le=0.9)] = 0.70
    rebalance: Rebalance | None = "quarterly"
    fee_rate: Fee = 0.0
    initial_cash: Positive = 1_000_000.0
    allow_index_proxy: bool = False
    calendar_policy: Literal["strict", "intersection"] = "intersection"
    min_weights: Fraction | Weights = 0.0
    max_weights: Fraction | Weights = 1.0
    exposure_factors: Factors | None = None
    min_exposure: Nonnegative | None = None
    max_exposure: Nonnegative | None = None
    risk_aversion: Positive = 1.0
    risk_free: RiskFree = 0.0
    annualization: Annualization = 252
    cvar_confidence: Annotated[Number, Field(gt=0, lt=1)] = 0.95
    views: Annotated[list[Annotated[str, StringConstraints(min_length=1, max_length=200)]], Field(min_length=1, max_length=20)] | None = None
    view_confidences: Annotated[list[Annotated[Number, Field(gt=0, le=1)]], Field(min_length=1, max_length=20)] | None = None
    bl_tau: Positive = 0.05
    frontier_size: Annotated[int, Field(ge=2, le=32)] | None = 15

    @model_validator(mode="after")
    def check_dates(self):
        explicit = (self.train_start, self.train_end, self.test_start, self.test_end)
        if any(explicit) and not all(explicit):
            raise ValueError("Provide all four train/test dates or omit all of them")
        if all(explicit):
            if self.train_start >= self.train_end:
                raise ValueError("train_start must be before train_end")
            if self.train_end >= self.test_start:
                raise ValueError("test_start must be strictly after train_end")
            if self.test_start >= self.test_end:
                raise ValueError("test_start must be before test_end")
            _days(self.train_start, self.test_end, max_days=50 * 366)
        return self


def check_workload(config, *, max_backtest_days=MAX_DAYS):
    if isinstance(config, Study):
        _check_study(config)
    elif isinstance(config, AnalyticsConfig):
        runs = [*config.runs.values(), *(config.benchmarks or {}).values()]
        if sum(_days(run.start, run.end, run.warmup_start) for run in runs) > 40_000:
            raise ValueError("Comparison exceeds the local simulation budget")
    else:
        _days(config.start, config.end, getattr(config, "warmup_start", None),
              max_days=max_backtest_days if isinstance(config, BacktestConfig) else MAX_DAYS)
