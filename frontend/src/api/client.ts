import type { components } from "./schema";

export type Experiment = components["schemas"]["Experiment"];
export type Family = components["schemas"]["StrategyFamily"];
export type SeriesInfo = components["schemas"]["SeriesInfo"];
export type SeriesPage = components["schemas"]["SeriesPage"];
export type DataRefreshStatus = components["schemas"]["DataRefreshStatus"];
export type Backtest = components["schemas"]["BacktestConfig"];
export type Strategy = components["schemas"]["StrategySpec"];
export type Draft = components["schemas"]["StrategyDraft"];
export type RecordedAnalytics = components["schemas"]["RecordedAnalytics"];
export type StrategyBenchmarkComparison = components["schemas"]["StrategyBenchmarkComparison"];
export type Optimizer = components["schemas"]["SingleOptimization"]["method"];
export type SingleOptimization = components["schemas"]["SingleOptimization"];
export type HistoricalOptimization = components["schemas"]["HistoricalOptimization"];
export type SearchConfig = components["schemas"]["SearchConfig"];
export type StudyBase = components["schemas"]["StudyBase"];
export type MetricConstraint = components["schemas"]["MetricConstraint"];
export type ValidateConfig = components["schemas"]["ValidateConfig"];
export type CoverageRequest = components["schemas"]["CoverageRequest"];
export type CoverageResponse = components["schemas"]["CoverageResponse"];
export type OptimizeCompareRequest = components["schemas"]["OptimizeCompareRequest"];
export type OptimizeCompareResponse = components["schemas"]["OptimizeCompareResponse"];
export type OptimizeMethodResult = components["schemas"]["OptimizeMethodResult"];
export type StrategyRobustnessRequest = components["schemas"]["StrategyRobustnessRequest"];
export type StrategyRobustnessResponse = components["schemas"]["StrategyRobustnessResponse"];
export type WalkForwardWindow = components["schemas"]["WalkForwardWindow"];
export type WalkForwardSummary = components["schemas"]["WalkForwardSummary"];
export type TerminalCatalog = components["schemas"]["TerminalCatalogResponse"];
export type TerminalView = components["schemas"]["TerminalViewResponse"];
export type TerminalPanel = components["schemas"]["TerminalPanel"];
export type IndicatorDetail = components["schemas"]["IndicatorDetailResponse"];
export type CatalogIndicator = components["schemas"]["CatalogIndicator"];
export type TerminalPeriod = TerminalPanel["effective_period"];
export type TerminalGeoMode = TerminalView["geo_mode"];
export type SectorRotationResponse = components["schemas"]["SectorRotationResponse"];
export type SectorRotationRow = components["schemas"]["SectorRotationRow"];
export type SectorRotationSummary = components["schemas"]["SectorRotationSummary"];
export type ProspectiveLedgerResponse = components["schemas"]["ProspectiveLedgerResponse"];
export type ProspectiveDecisionRecord = components["schemas"]["ProspectiveDecisionRecord"];
export type LivePortfolioSummary = components["schemas"]["PortfolioSummary"];
export type LivePortfolioDetail = components["schemas"]["PortfolioDetailResponse"];
export type LiveCreatePortfolioRequest = components["schemas"]["CreatePortfolioRequest"];
export type LiveUpdatePortfolioRequest = components["schemas"]["UpdatePortfolioRequest"];
export type LiveRebalanceRequest = components["schemas"]["RebalanceRequest"];
export type LiveRebalanceEvent = components["schemas"]["RebalanceEventResponse"];
export type LiveRefreshResponse = components["schemas"]["RefreshResponse"];
export type LiveHoldingTarget = components["schemas"]["HoldingTarget"];
export type LiveCompositionResponse = components["schemas"]["CompositionResponse"];
export type LiveCompareResponse = components["schemas"]["ComparePortfoliosResponse"];
export type LiveFundMetadata = components["schemas"]["FundMetadataResponse"];
export type LiveFundMetadataRequest = components["schemas"]["FundMetadataRequest"];
export type LiveSignalRuleInfo = components["schemas"]["SignalRuleInfo"];
export type LivePortfolioSignals = components["schemas"]["PortfolioSignalsResponse"];
export type LiveProposalDecisionRequest = components["schemas"]["ProposalDecisionRequest"];
export type LivePromoteRequest = components["schemas"]["PromoteExperimentRequest"];
export type LivePromoteResponse = components["schemas"]["PromoteExperimentResponse"];
export type JobRecord = components["schemas"]["JobRecord"];

async function request<T>(
  path: string,
  options?: { method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE"; body?: unknown; signal?: AbortSignal },
): Promise<T> {
  const method = options?.method ?? (options?.body === undefined ? "GET" : "POST");
  const response = await fetch(path, {
    method,
    headers: options?.body === undefined ? undefined : { "Content-Type": "application/json" },
    body: options?.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options?.signal,
  });
  if (!response.ok) {
    let message = `API : erreur ${response.status}`;
    try {
      const error = await response.json();
      message =
        typeof error.detail === "string"
          ? error.detail
          : error.detail
              .map((x: { loc: (string | number)[]; msg: string }) => `${x.loc.join(" › ")} : ${x.msg}`)
              .join(" ; ");
    } catch {
      /* Preserve HTTP status. */
    }
    throw new Error(message);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export const listExperiments = (query = "", kind = "", signal?: AbortSignal) =>
  request<Experiment[]>(
    `/api/v1/experiments?limit=100&q=${encodeURIComponent(query)}${kind ? `&kind=${encodeURIComponent(kind)}` : ""}`,
    { signal },
  );

export const getExperiment = (id: string, signal?: AbortSignal) =>
  request<Experiment>(`/api/v1/experiments/${encodeURIComponent(id)}?details=true`, { signal });

export const getFamilies = (signal?: AbortSignal) =>
  request<Family[]>("/api/v1/strategy-families", { signal });

export const getOptimizers = (signal?: AbortSignal) =>
  request<Optimizer[]>("/api/v1/optimizers", { signal });

export const searchSeries = (
  query: string,
  offset = 0,
  signal?: AbortSignal,
  assetsOnly = true,
  allowIndexProxy = false,
) =>
  request<SeriesPage>(
    `/api/v1/series?q=${encodeURIComponent(query)}&limit=50&offset=${offset}${assetsOnly ? "&assets_only=true" : ""}${allowIndexProxy ? "&allow_index_proxy=true" : ""}`,
    { signal },
  );

export const saveStrategy = (draft: Draft, parent?: string) =>
  request<Experiment>(
    parent ? `/api/v1/strategies/${encodeURIComponent(parent)}/versions` : "/api/v1/strategies",
    { body: draft },
  );

export const runBacktest = (name: string, config: Backtest) =>
  request<Experiment>("/api/v1/runs?details=true", { body: { kind: "backtest", name, config } });

export const runSavedStrategy = (id: string) =>
  request<Experiment>(`/api/v1/strategies/${encodeURIComponent(id)}/backtest`, { body: {} });

export const compareStrategyBenchmark = (id: string, equityPercent: 0 | 30 | 50 | 80 | 100) =>
  request<StrategyBenchmarkComparison>(`/api/v1/strategies/${encodeURIComponent(id)}/benchmark`, {
    body: { equity_percent: equityPercent },
  });

export const recordedAnalytics = (ids: string[], signal?: AbortSignal) =>
  request<RecordedAnalytics>("/api/v1/experiments/analytics", { body: { ids }, signal });

export const runOptimization = (name: string, config: SingleOptimization | HistoricalOptimization) =>
  request<Experiment>("/api/v1/runs?details=true", { body: { kind: "optimize", name, config } });

export const runSearch = (name: string, config: SearchConfig) =>
  request<Experiment>("/api/v1/runs?details=true", { body: { kind: "strategy-search", name, config } });

export const runValidation = (name: string, config: ValidateConfig) =>
  request<Experiment>("/api/v1/runs?details=true", { body: { kind: "validate", name, config } });

export const openFinal = (id: string) =>
  request<Experiment>(`/api/v1/experiments/${encodeURIComponent(id)}/final`, { body: {} });

export const freezeProfiles = (id: string, selections: Record<string, number>) =>
  request<Experiment>(`/api/v1/experiments/${encodeURIComponent(id)}/profiles`, {
    body: { selections },
  });

export const getSeriesCoverage = (
  payload: Partial<CoverageRequest> & { assets: string[] },
  signal?: AbortSignal,
) =>
  request<CoverageResponse>("/api/v1/series/coverage", { body: payload, signal });

export const compareOptimizations = (
  payload: Partial<OptimizeCompareRequest> & { assets: string[] },
  signal?: AbortSignal,
) =>
  request<OptimizeCompareResponse>("/api/v1/optimize/compare", { body: payload, signal });

export const getStrategyRobustness = (
  id: string,
  payload: Partial<StrategyRobustnessRequest> = {},
  signal?: AbortSignal,
) =>
  request<StrategyRobustnessResponse>(`/api/v1/strategies/${encodeURIComponent(id)}/robustness`, {
    body: payload,
    signal,
  });

export const getTerminalCatalog = (signal?: AbortSignal) =>
  request<TerminalCatalog>("/api/v1/terminal/catalog", { signal });

export const getTerminalView = (
  params: {
    tab: "overview" | "markets" | "economics";
    subtab?: string;
    period?: TerminalPeriod;
    geoMode?: TerminalGeoMode;
    regions?: string[];
    panelPeriods?: Record<string, TerminalPeriod>;
  },
  signal?: AbortSignal,
) => {
  const qs = new URLSearchParams({ tab: params.tab });
  if (params.subtab) qs.set("subtab", params.subtab);
  if (params.period) qs.set("period", params.period);
  if (params.geoMode) qs.set("geo_mode", params.geoMode);
  if (params.regions?.length) qs.set("regions", params.regions.join(","));
  const overrides = Object.entries(params.panelPeriods ?? {});
  if (overrides.length) {
    qs.set("panel_periods", overrides.map(([id, p]) => `${id}:${p}`).join(","));
  }
  return request<TerminalView>(`/api/v1/terminal/view?${qs.toString()}`, { signal });
};

export const getTerminalIndicator = (
  indicatorId: string,
  period: TerminalPeriod = "MAX",
  signal?: AbortSignal,
) =>
  request<IndicatorDetail>(
    `/api/v1/terminal/indicators/${encodeURIComponent(indicatorId)}?period=${encodeURIComponent(period)}`,
    { signal },
  );

export const getSectorRotation = (
  params: {
    region?: "US" | "EU";
    method?: "dual" | "conditional" | "bottom3";
    base?: "capw" | "ew";
    asOf?: string;
  } = {},
  signal?: AbortSignal,
) => {
  const qs = new URLSearchParams();
  if (params.region) qs.set("region", params.region);
  if (params.method) qs.set("method", params.method);
  if (params.base) qs.set("base", params.base);
  if (params.asOf) qs.set("as_of", params.asOf);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return request<SectorRotationResponse>(`/api/v1/terminal/sectors/rotation${suffix}`, { signal });
};

export const getSectorProspective = (signal?: AbortSignal) =>
  request<ProspectiveLedgerResponse>("/api/v1/terminal/sectors/prospective", { signal });

export const getDataRefreshStatus = (signal?: AbortSignal) =>
  request<DataRefreshStatus>("/api/v1/data/refresh", { signal });

export const startDataRefresh = (dueOnly = true) =>
  request<DataRefreshStatus>("/api/v1/data/refresh", { body: { due_only: dueOnly } });

export const listLivePortfolios = (
  filters?: { management_type?: string; lineup?: string; status?: string },
  signal?: AbortSignal,
) => {
  const qs = new URLSearchParams();
  if (filters?.management_type) qs.set("management_type", filters.management_type);
  if (filters?.lineup) qs.set("lineup", filters.lineup);
  if (filters?.status) qs.set("status", filters.status);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return request<LivePortfolioSummary[]>(`/api/v1/live/portfolios${suffix}`, { signal });
};

export const getLivePortfolio = (id: string, signal?: AbortSignal) =>
  request<LivePortfolioDetail>(`/api/v1/live/portfolios/${encodeURIComponent(id)}`, { signal });

export const createLivePortfolio = (payload: LiveCreatePortfolioRequest) =>
  request<LivePortfolioDetail>("/api/v1/live/portfolios", { method: "POST", body: payload });

export const updateLivePortfolio = (id: string, payload: LiveUpdatePortfolioRequest) =>
  request<LivePortfolioDetail>(`/api/v1/live/portfolios/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: payload,
  });

export const deleteLivePortfolio = (id: string) =>
  request<void>(`/api/v1/live/portfolios/${encodeURIComponent(id)}`, { method: "DELETE" });

export const rebalanceLivePortfolio = (id: string, payload: LiveRebalanceRequest) =>
  request<LiveRebalanceEvent>(`/api/v1/live/portfolios/${encodeURIComponent(id)}/rebalances`, {
    method: "POST",
    body: payload,
  });

export const refreshLivePortfolios = (portfolioIds?: string[], asOf?: string) =>
  request<LiveRefreshResponse>("/api/v1/live/refresh", {
    method: "POST",
    body: {
      ...(portfolioIds?.length ? { portfolio_ids: portfolioIds } : {}),
      ...(asOf ? { as_of: asOf } : {}),
    },
  });

export const getLivePortfolioComposition = (id: string, signal?: AbortSignal) =>
  request<LiveCompositionResponse>(
    `/api/v1/live/portfolios/${encodeURIComponent(id)}/composition`,
    { signal },
  );

export const compareLivePortfolios = (portfolioIds: string[], signal?: AbortSignal) =>
  request<LiveCompareResponse>("/api/v1/live/compare", {
    method: "POST",
    body: { portfolio_ids: portfolioIds },
    signal,
  });

export const getLiveFundMetadata = (seriesId: string, signal?: AbortSignal) =>
  request<LiveFundMetadata>(`/api/v1/live/funds/${encodeURIComponent(seriesId)}`, { signal });

export const putLiveFundMetadata = (seriesId: string, payload: LiveFundMetadataRequest) =>
  request<LiveFundMetadata>(`/api/v1/live/funds/${encodeURIComponent(seriesId)}`, {
    method: "PUT",
    body: payload,
  });

export const getLiveSignalRules = (signal?: AbortSignal) =>
  request<LiveSignalRuleInfo[]>("/api/v1/live/signal-rules", { signal });

export const getLivePortfolioSignals = (
  id: string,
  period: TerminalPeriod = "1Y",
  signal?: AbortSignal,
) =>
  request<LivePortfolioSignals>(
    `/api/v1/live/portfolios/${encodeURIComponent(id)}/signals?period=${encodeURIComponent(period)}`,
    { signal },
  );

export const evaluateLivePortfolioSignals = (
  id: string,
  options?: { create_proposal?: boolean; trade_date?: string; period?: TerminalPeriod },
) =>
  request<LivePortfolioSignals>(
    `/api/v1/live/portfolios/${encodeURIComponent(id)}/signals/evaluate`,
    { method: "POST", body: options ?? { create_proposal: true } },
  );

export const decideLiveProposal = (
  portfolioId: string,
  eventId: string,
  payload: LiveProposalDecisionRequest,
) =>
  request<LiveRebalanceEvent>(
    `/api/v1/live/portfolios/${encodeURIComponent(portfolioId)}/rebalances/${encodeURIComponent(eventId)}/decide`,
    { method: "POST", body: payload },
  );

export const promoteExperimentToLive = (payload: LivePromoteRequest) =>
  request<LivePromoteResponse>("/api/v1/live/promote", { method: "POST", body: payload });

export const submitJob = (payload: { kind: string; config: Record<string, unknown>; name?: string }) =>
  request<JobRecord>("/api/v1/jobs", { method: "POST", body: payload });

export const listJobs = (signal?: AbortSignal) =>
  request<JobRecord[]>("/api/v1/jobs", { signal });

export const getJob = (id: string, signal?: AbortSignal) =>
  request<JobRecord>(`/api/v1/jobs/${encodeURIComponent(id)}`, { signal });

export const cancelJob = (id: string) =>
  request<JobRecord>(`/api/v1/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST" });
