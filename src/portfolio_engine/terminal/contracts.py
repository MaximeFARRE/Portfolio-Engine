"""Typed Pydantic contracts for the Terminal API (Overview, Markets, Economics)."""

from typing import Literal

from pydantic import BaseModel, Field

Period = Literal["1W", "1M", "3M", "6M", "YTD", "1Y", "3Y", "5Y", "10Y", "20Y", "MAX"]
GeoMode = Literal["focus", "compare"]
PanelKind = Literal["kpi_strip", "timeseries", "yield_curve", "heatmap", "table", "regime", "bar", "phase"]
DeltaTone = Literal["positive", "negative", "neutral"]
SeriesKind = Literal["line", "area", "baseline", "histogram"]


class RegionOption(BaseModel):
    code: str
    label: str
    currency: str


class SubtabSpec(BaseModel):
    id: str
    label: str
    implemented: bool = False
    supports_geo: bool = False
    regions: list[RegionOption] = Field(default_factory=list)


class TabSpec(BaseModel):
    id: Literal["overview", "markets", "economics"]
    label: str
    description: str
    subtabs: list[SubtabSpec] = Field(default_factory=list)


class PeriodOption(BaseModel):
    id: Period
    label: str


class CatalogIndicator(BaseModel):
    id: str
    name: str
    tab: Literal["overview", "markets", "economics"]
    subtab: str | None = None
    category: str
    currency: str | None = None
    unit: str | None = None
    custom: bool = False
    keywords: list[str] = Field(default_factory=list)


class TerminalCatalogResponse(BaseModel):
    tabs: list[TabSpec]
    periods: list[PeriodOption]
    indicators: list[CatalogIndicator]


class KpiItem(BaseModel):
    id: str
    label: str
    value: float | None = None
    formatted: str
    delta: float | None = None
    delta_formatted: str | None = None
    delta_tone: DeltaTone = "neutral"
    delta_label: str | None = None
    currency: str | None = None
    unit: str | None = None
    date: str | None = None
    frequency: str | None = None
    custom: bool = False
    indicator_id: str | None = None
    percentile: float | None = None


class SeriesLine(BaseModel):
    name: str
    points: list[tuple[str, float]]
    color: str | None = None
    dashed: bool = False
    kind: SeriesKind = "line"
    baseline_value: float | None = None
    invert_colors: bool = False
    currency: str | None = None
    unit: str | None = None
    indicator_id: str | None = None


class ReferenceBand(BaseModel):
    low: float
    high: float
    label: str | None = None
    color: str | None = None


class BarItem(BaseModel):
    id: str
    label: str
    value: float
    secondary_value: float | None = None
    secondary_label: str | None = None
    color: str | None = None
    tone: DeltaTone | None = None
    indicator_id: str | None = None
    sublabel: str | None = None


class BarChartData(BaseModel):
    orientation: Literal["vertical", "horizontal", "bullet"] = "vertical"
    items: list[BarItem] = Field(default_factory=list)
    reference_line: float | None = None
    reference_label: str | None = None
    min_value: float | None = None
    max_value: float | None = None
    suffix: str = ""
    primary_legend: str | None = None
    secondary_legend: str | None = None


class PhaseTrajectoryPoint(BaseModel):
    date: str
    x: float
    y: float


class PhaseSeries(BaseModel):
    id: str
    label: str
    color: str | None = None
    indicator_id: str | None = None
    current_x: float
    current_y: float
    quadrant: str | None = None
    points: list[PhaseTrajectoryPoint] = Field(default_factory=list)


class PhaseQuadrantLabels(BaseModel):
    top_left: str
    top_right: str
    bottom_left: str
    bottom_right: str


class PhaseData(BaseModel):
    mode: Literal["quadrant", "trajectory", "scatter"] = "quadrant"
    x_label: str
    y_label: str
    x_suffix: str = ""
    y_suffix: str = ""
    x_center: float = 0.0
    y_center: float = 0.0
    quadrants: PhaseQuadrantLabels | None = None
    series: list[PhaseSeries] = Field(default_factory=list)
    summary_label: str | None = None
    summary_description: str | None = None
    as_of: str | None = None
    footnote: str | None = None


class YieldCurveLine(BaseModel):
    name: str
    as_of: str
    points: list[tuple[str, float]]
    color: str | None = None
    dashed: bool = False
    currency: str | None = None


class HeatmapColumn(BaseModel):
    key: str
    label: str


class HeatmapRow(BaseModel):
    id: str
    label: str
    currency: str | None = None
    indicator_id: str | None = None
    cells: dict[str, float | None]


class TableColumn(BaseModel):
    key: str
    label: str
    align: Literal["left", "right"] = "right"
    kind: Literal[
        "text", "number", "percent", "bps", "delta_percent", "delta_bps", "percentile", "badge",
    ] = "number"


class TableRow(BaseModel):
    id: str
    indicator_id: str | None = None
    cells: dict[str, str | float | None]


class RegimePoint(BaseModel):
    date: str
    growth: float
    inflation: float
    quadrant: str


class RegimeData(BaseModel):
    current_quadrant: str
    label: str
    description: str
    growth_label: str
    inflation_label: str
    growth_value: float
    inflation_value: float
    as_of: str
    trajectory: list[RegimePoint] = Field(default_factory=list)
    indicator_id: str | None = None


class TerminalPanel(BaseModel):
    id: str
    title: str
    subtitle: str | None = None
    kind: PanelKind
    span: Literal[4, 6, 8, 12] = 12
    default_period: Period = "1Y"
    effective_period: Period = "1Y"
    currency: str | None = None
    unit: str | None = None
    custom: bool = False
    indicator_id: str | None = None
    reference_line: float | None = None
    reference_bands: list[ReferenceBand] = Field(default_factory=list)
    recession_spans: list[tuple[str, str]] = Field(default_factory=list)
    y_suffix: str | None = None
    y_label: str | None = None
    x_label: str | None = None
    kpis: list[KpiItem] = Field(default_factory=list)
    series: list[SeriesLine] = Field(default_factory=list)
    curves: list[YieldCurveLine] = Field(default_factory=list)
    heatmap_scale: Literal["return", "correlation"] = "return"
    heatmap_columns: list[HeatmapColumn] = Field(default_factory=list)
    heatmap_rows: list[HeatmapRow] = Field(default_factory=list)
    table_columns: list[TableColumn] = Field(default_factory=list)
    table_rows: list[TableRow] = Field(default_factory=list)
    regime: RegimeData | None = None
    bar_chart: BarChartData | None = None
    phase: PhaseData | None = None


class TerminalViewResponse(BaseModel):
    tab: Literal["overview", "markets", "economics"]
    subtab: str | None = None
    title: str
    subtitle: str
    period: Period | None = None
    geo_mode: GeoMode = "focus"
    regions: list[str] = Field(default_factory=list)
    available_regions: list[RegionOption] = Field(default_factory=list)
    implemented: bool = True
    panels: list[TerminalPanel] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class IndicatorComponent(BaseModel):
    id: str
    label: str
    series_id: str
    value: float | None = None
    formatted: str
    percentile: float | None = None
    weight: float | None = None
    date: str | None = None
    currency: str | None = None


class IndicatorDetailResponse(BaseModel):
    id: str
    name: str
    tab: Literal["overview", "markets", "economics"]
    subtab: str | None = None
    category: str
    custom: bool = False
    definition: str
    interpretation: str
    currency: str | None = None
    unit: str | None = None
    frequency: str | None = None
    provider: str | None = None
    source_series: list[str] = Field(default_factory=list)
    last_date: str | None = None
    last_value: float | None = None
    last_formatted: str
    period: Period = "MAX"
    y_suffix: str | None = None
    stats: dict[str, float | None] = Field(default_factory=dict)
    points: list[tuple[str, float]] = Field(default_factory=list)
    components: list[IndicatorComponent] = Field(default_factory=list)
    health_warnings: list[str] = Field(default_factory=list)


SectorRotationRegion = Literal["US", "EU"]
SectorRotationMethod = Literal["dual", "conditional", "bottom3"]
SectorRotationBase = Literal["capw", "ew"]
SectorDecision = Literal["exclude", "underweight", "neutral", "overweight"]


class SectorRotationRow(BaseModel):
    sector_key: str
    sector_label: str
    series_id: str
    momentum_score: float
    intl_score: float
    macro_score: float
    danger_score: float
    attractiveness_score: float
    danger_z: float
    attractiveness_z: float
    base_weight_pct: float
    target_weight_pct: float
    active_weight_pts: float
    prev_target_weight_pct: float | None = None
    weight_change_pts: float | None = None
    decision: SectorDecision
    decision_label: str


class SectorRotationSummary(BaseModel):
    region: SectorRotationRegion
    region_label: str
    currency: str
    benchmark_id: str
    method: SectorRotationMethod
    method_label: str
    base: SectorRotationBase
    base_quality_note: str
    as_of_cutoff: str
    prev_cutoff: str | None = None
    n_sectors: int
    n_held: int
    n_excluded: int
    excluded_sectors: list[str] = Field(default_factory=list)
    max_weight_pct: float
    max_active_gap_pts: float
    active_share_pct: float
    hhi: float
    effective_n: float
    fallback_triggered: bool = False
    changes_summary: str
    model_version: str = "lot11_m3_dual_v1"
    data_hash: str


class SectorRotationResponse(BaseModel):
    summary: SectorRotationSummary
    rows: list[SectorRotationRow] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ProspectiveAllocationItem(BaseModel):
    sector_key: str
    sector_label: str
    series_id: str
    danger_score: float
    attractiveness_score: float
    base_weight_pct: float
    target_weight_pct: float
    active_weight_pts: float
    decision: SectorDecision


class ProspectiveDecisionRecord(BaseModel):
    decision_id: str
    recorded_at_utc: str
    protocol_version: str
    model_version: str
    region: SectorRotationRegion
    currency: str
    benchmark_id: str
    method: SectorRotationMethod
    base: SectorRotationBase
    as_of_cutoff: str
    prev_cutoff: str | None = None
    data_hash: str
    prev_record_hash: str
    record_hash: str
    n_held: int
    n_excluded: int
    excluded_sectors: list[str] = Field(default_factory=list)
    max_weight_pct: float
    active_share_pct: float
    effective_n: float
    hhi: float
    fallback_triggered: bool = False
    changes_summary: str
    allocations: list[ProspectiveAllocationItem] = Field(default_factory=list)


class ProspectiveEvaluationItem(BaseModel):
    decision_id: str
    region: SectorRotationRegion
    method: SectorRotationMethod
    base: SectorRotationBase
    as_of_cutoff: str
    eval_date: str | None = None
    trading_days_elapsed: int = 0
    status: Literal["pending_forward_data", "active_tracking"]
    portfolio_return_pct: float | None = None
    benchmark_return_pct: float | None = None
    active_return_pct: float | None = None
    excluded_return_pct: float | None = None


class ProspectiveLedgerResponse(BaseModel):
    ledger_path: str
    protocol_version: str
    model_version: str
    chain_valid: bool
    chain_errors: list[str] = Field(default_factory=list)
    n_records: int
    records: list[ProspectiveDecisionRecord] = Field(default_factory=list)
    evaluations: list[ProspectiveEvaluationItem] = Field(default_factory=list)
