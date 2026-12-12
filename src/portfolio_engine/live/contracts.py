"""Typed Pydantic contracts for the Live Portfolio Management module."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from portfolio_engine.terminal.contracts import Period, TerminalPanel

ManagementType = Literal["classic", "benchmarked", "profiled"]
PortfolioStatus = Literal["active", "archived"]
HoldingKind = Literal["fund", "sleeve"]
RebalanceSource = Literal["inception", "rule_proposal", "manual"]
RebalanceStatus = Literal["proposed", "executed", "rejected"]
ValuationStatusBadge = Literal["ok", "provisional", "drift", "unvalued"]


class _StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HoldingTarget(_StrictInput):
    """One target line in a portfolio allocation (FDE fund or child sleeve)."""

    id: str = Field(min_length=1, max_length=120)
    kind: HoldingKind = "fund"
    weight: float = Field(gt=0.0, le=1.0)


class CreatePortfolioRequest(_StrictInput):
    """Create a new live strategy portfolio with its initial allocation."""

    name: str = Field(min_length=1, max_length=120)
    management_type: ManagementType
    lineup: str | None = Field(default=None, max_length=80)
    profile_label: str | None = Field(default=None, max_length=60)
    currency: str = Field(default="EUR", min_length=3, max_length=6)
    inception_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    initial_nav: float = Field(default=100.0, gt=0.0, le=1_000_000.0)
    management_fee_bps: float = Field(default=0.0, ge=0.0, le=500.0)
    transaction_fee_bps: float = Field(default=0.0, ge=0.0, le=500.0)
    benchmark_id: str | None = Field(default=None, max_length=120)
    signal_rule_id: str | None = Field(default=None, max_length=120)
    indicator_ids: list[str] = Field(default_factory=list, max_length=30)
    drift_threshold_bps: float | None = Field(default=None, ge=10.0, le=5000.0)
    source_experiment_id: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=2000)
    initial_holdings: list[HoldingTarget] = Field(min_length=1, max_length=60)

    @model_validator(mode="after")
    def _validate_portfolio(self) -> "CreatePortfolioRequest":
        if self.management_type == "benchmarked" and not (self.benchmark_id and self.benchmark_id.strip()):
            raise ValueError("benchmark_id is required for benchmarked portfolios")
        _validate_holdings(self.initial_holdings)
        return self


class UpdatePortfolioRequest(_StrictInput):
    """Update mutable metadata on an existing live portfolio."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    lineup: str | None = Field(default=None, max_length=80)
    profile_label: str | None = Field(default=None, max_length=60)
    management_fee_bps: float | None = Field(default=None, ge=0.0, le=500.0)
    transaction_fee_bps: float | None = Field(default=None, ge=0.0, le=500.0)
    benchmark_id: str | None = Field(default=None, max_length=120)
    signal_rule_id: str | None = Field(default=None, max_length=120)
    indicator_ids: list[str] | None = Field(default=None, max_length=30)
    drift_threshold_bps: float | None = Field(default=None, ge=10.0, le=5000.0)
    status: PortfolioStatus | None = None
    notes: str | None = Field(default=None, max_length=2000)


class RebalanceRequest(_StrictInput):
    """Record a manual live rebalance (strictly non-retroactive)."""

    trade_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    holdings: list[HoldingTarget] = Field(min_length=1, max_length=60)
    rationale: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _validate(self) -> "RebalanceRequest":
        _validate_holdings(self.holdings)
        return self


class RefreshRequest(_StrictInput):
    """Trigger DAG valuation catch-up up to the latest available prices."""

    portfolio_ids: list[str] | None = Field(default=None, max_length=100)
    as_of: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class FundMetadataRequest(_StrictInput):
    """Optional local enrichment metadata for a Financial Data Engine fund."""

    isin: str | None = Field(default=None, max_length=20)
    asset_class: str | None = Field(default=None, max_length=60)
    region: str | None = Field(default=None, max_length=60)
    category: str | None = Field(default=None, max_length=80)
    ter_bps: float | None = Field(default=None, ge=0.0, le=500.0)
    srri: int | None = Field(default=None, ge=1, le=7)
    manager: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)


class PositionSnapshot(BaseModel):
    """Current or historical holding line inside a daily valuation."""

    id: str
    kind: HoldingKind
    label: str
    shares: float
    price: float
    price_date: str
    staleness_days: int
    fx_rate: float = 1.0
    value: float
    weight: float
    target_weight: float | None = None
    drift: float | None = None


class ValuationPoint(BaseModel):
    """One daily NAV observation."""

    date: str
    nav_gross: float
    nav_net: float
    cash_weight: float
    is_provisional: bool
    max_staleness_days: int


class RebalanceEventResponse(BaseModel):
    """One recorded rebalance or initial allocation event."""

    id: str
    portfolio_id: str
    trade_date: str
    source: RebalanceSource
    status: RebalanceStatus
    holdings: list[HoldingTarget]
    cash_weight: float
    rationale: str | None = None
    source_experiment_id: str | None = None
    created_at: str
    executed_at: str | None = None


class PeriodReturns(BaseModel):
    """Trailing returns on net NAV."""

    d1: float | None = None
    w1: float | None = None
    mtd: float | None = None
    ytd: float | None = None
    y1: float | None = None
    y3: float | None = None
    inception: float | None = None


class LiveMetrics(BaseModel):
    """Performance and risk statistics computed on net NAV (with gross return reference)."""

    returns: PeriodReturns = Field(default_factory=PeriodReturns)
    gross_inception_return: float | None = None
    cagr: float | None = None
    volatility: float | None = None
    sharpe: float | None = None
    sortino: float | None = None
    max_drawdown: float | None = None
    current_drawdown: float | None = None
    calmar: float | None = None
    observations: int = 0
    benchmark_return: float | None = None
    excess_return: float | None = None
    tracking_error: float | None = None
    information_ratio: float | None = None
    beta: float | None = None
    alpha: float | None = None
    up_capture: float | None = None
    down_capture: float | None = None


class PortfolioSummary(BaseModel):
    """Compact row for the Live Portfolio catalog view."""

    id: str
    name: str
    management_type: ManagementType
    lineup: str | None = None
    profile_label: str | None = None
    currency: str
    inception_date: str
    management_fee_bps: float
    transaction_fee_bps: float
    benchmark_id: str | None = None
    source_experiment_id: str | None = None
    status: PortfolioStatus
    last_val_date: str | None = None
    nav_net: float | None = None
    nav_gross: float | None = None
    is_provisional: bool = False
    max_staleness_days: int = 0
    max_abs_drift: float | None = None
    status_badge: ValuationStatusBadge = "unvalued"
    returns: PeriodReturns = Field(default_factory=PeriodReturns)
    volatility: float | None = None
    max_drawdown: float | None = None
    excess_return: float | None = None
    sleeve_count: int = 0
    holding_count: int = 0


class CalendarReturnRow(BaseModel):
    """Annual return row for factsheet display."""

    year: int
    net_return: float
    gross_return: float
    benchmark_return: float | None = None


class PortfolioDetailResponse(BaseModel):
    """Full factsheet payload for one live strategy portfolio."""

    portfolio: PortfolioSummary
    notes: str | None = None
    signal_rule_id: str | None = None
    indicator_ids: list[str] = Field(default_factory=list)
    drift_threshold_bps: float | None = None
    metrics: LiveMetrics
    valuations: list[ValuationPoint] = Field(default_factory=list)
    benchmark_series: list[tuple[str, float]] = Field(default_factory=list)
    drawdown_series: list[tuple[str, float]] = Field(default_factory=list)
    calendar_returns: list[CalendarReturnRow] = Field(default_factory=list)
    current_positions: list[PositionSnapshot] = Field(default_factory=list)
    cash_weight: float = 0.0
    rebalances: list[RebalanceEventResponse] = Field(default_factory=list)


class RefreshPortfolioResult(BaseModel):
    """Per-portfolio status from a DAG refresh run."""

    portfolio_id: str
    name: str
    days_computed: int
    last_val_date: str | None = None
    nav_net: float | None = None
    is_provisional: bool = False
    error: str | None = None


class RefreshResponse(BaseModel):
    """Summary of a live DAG valuation refresh."""

    refreshed_at: str
    as_of: str | None = None
    results: list[RefreshPortfolioResult] = Field(default_factory=list)


class FundMetadataResponse(BaseModel):
    """Merged FDE + local enrichment metadata for one fund."""

    series_id: str
    name: str | None = None
    currency: str | None = None
    provider: str | None = None
    frequency: str | None = None
    isin: str | None = None
    asset_class: str | None = None
    region: str | None = None
    category: str | None = None
    ter_bps: float | None = None
    srri: int | None = None
    manager: str | None = None
    notes: str | None = None


class LookThroughHolding(BaseModel):
    """One aggregated underlying fund line after recursive sleeve look-through."""

    series_id: str
    label: str
    weight: float
    sources: list[str] = Field(default_factory=list)
    currency: str | None = None
    isin: str | None = None
    asset_class: str | None = None
    region: str | None = None
    category: str | None = None
    ter_bps: float | None = None
    srri: int | None = None
    manager: str | None = None
    price_date: str | None = None
    staleness_days: int = 0


class BreakdownSlice(BaseModel):
    """One slice of a portfolio breakdown (asset class, region, currency, category)."""

    label: str
    weight: float


class ContributionRow(BaseModel):
    """Approximate period return contribution for one direct holding."""

    id: str
    kind: HoldingKind
    label: str
    weight: float
    return_pct: float | None = None
    contribution: float | None = None


class CompositionResponse(BaseModel):
    """Direct positions, recursive look-through, breakdowns and weighted TER."""

    portfolio_id: str
    as_of: str | None = None
    direct_positions: list[PositionSnapshot] = Field(default_factory=list)
    direct_cash_weight: float = 0.0
    lookthrough_holdings: list[LookThroughHolding] = Field(default_factory=list)
    lookthrough_cash_weight: float = 0.0
    weighted_ter_bps: float | None = None
    by_asset_class: list[BreakdownSlice] = Field(default_factory=list)
    by_region: list[BreakdownSlice] = Field(default_factory=list)
    by_currency: list[BreakdownSlice] = Field(default_factory=list)
    by_category: list[BreakdownSlice] = Field(default_factory=list)
    contributions: list[ContributionRow] = Field(default_factory=list)


class ComparePortfoliosRequest(_StrictInput):
    """Compare 2 to 12 live portfolios side by side."""

    portfolio_ids: list[str] = Field(min_length=2, max_length=12)


class ComparePortfolioEntry(BaseModel):
    """One portfolio's summary, metrics, normalized base-100 curve and look-through."""

    portfolio: PortfolioSummary
    metrics: LiveMetrics
    base_100_series: list[tuple[str, float]] = Field(default_factory=list)
    lookthrough: list[LookThroughHolding] = Field(default_factory=list)
    lookthrough_cash_weight: float = 0.0
    weighted_ter_bps: float | None = None


class ComparePortfoliosResponse(BaseModel):
    """Side-by-side comparison payload for multiple live strategies/profiles."""

    common_start: str | None = None
    common_end: str | None = None
    entries: list[ComparePortfolioEntry] = Field(default_factory=list)


class SignalRuleInfo(BaseModel):
    """Metadata describing one registered Python signal rule."""

    id: str
    name: str
    description: str


class SignalEvaluationResponse(BaseModel):
    """Output of evaluating a portfolio's attached signal rule."""

    rule_id: str
    status_badge: str
    summary: str
    needs_rebalance: bool = False
    proposed_holdings: list[HoldingTarget] = Field(default_factory=list)
    evaluated_at: str


class PortfolioSignalsResponse(BaseModel):
    """Linked Terminal indicators, rule evaluation and pending rebalance proposals."""

    portfolio_id: str
    signal_rule_id: str | None = None
    indicator_ids: list[str] = Field(default_factory=list)
    available_rules: list[SignalRuleInfo] = Field(default_factory=list)
    evaluation: SignalEvaluationResponse | None = None
    panels: list[TerminalPanel] = Field(default_factory=list)
    pending_proposals: list[RebalanceEventResponse] = Field(default_factory=list)


class ProposalDecisionRequest(_StrictInput):
    """Approve (optionally adjusting weights/date) or reject a proposed rebalance."""

    action: Literal["approve", "reject"]
    trade_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    holdings: list[HoldingTarget] | None = Field(default=None, min_length=1, max_length=60)
    rationale: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _validate(self) -> "ProposalDecisionRequest":
        if self.holdings is not None:
            _validate_holdings(self.holdings)
        return self


class EvaluateSignalsRequest(_StrictInput):
    """Run a portfolio's signal rule and optionally persist a pending proposal."""

    create_proposal: bool = True
    trade_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    period: Period = "1Y"


class PromoteExperimentRequest(_StrictInput):
    """Promote a saved Strategy Lab experiment into a new Live portfolio or a rebalance proposal."""

    experiment_id: str = Field(min_length=1, max_length=64)
    target_portfolio_id: str | None = Field(default=None, max_length=64)
    profile: str | None = Field(default=None, max_length=80)
    name: str | None = Field(default=None, max_length=120)
    management_type: ManagementType = "classic"
    lineup: str | None = Field(default=None, max_length=80)
    profile_label: str | None = Field(default=None, max_length=60)
    currency: str | None = Field(default=None, min_length=3, max_length=6)
    inception_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    trade_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    management_fee_bps: float = Field(default=0.0, ge=0.0, le=500.0)
    transaction_fee_bps: float = Field(default=0.0, ge=0.0, le=500.0)
    benchmark_id: str | None = Field(default=None, max_length=120)
    rationale: str | None = Field(default=None, max_length=1000)


class PromoteExperimentResponse(BaseModel):
    """Result of promoting a Strategy Lab experiment to Live."""

    mode: Literal["created_portfolio", "proposed_rebalance"]
    source_experiment_id: str
    portfolio_id: str
    portfolio_name: str
    holdings: list[HoldingTarget]
    proposal: RebalanceEventResponse | None = None


def _validate_holdings(holdings: list[HoldingTarget]) -> None:
    seen: set[tuple[str, str]] = set()
    total = 0.0
    for item in holdings:
        key = (item.kind, item.id)
        if key in seen:
            raise ValueError(f"Duplicate holding {item.kind}:{item.id}")
        seen.add(key)
        total += item.weight
    if total > 1.0 + 1e-6:
        raise ValueError(f"Total target weight ({total:.6f}) cannot exceed 1.0")
