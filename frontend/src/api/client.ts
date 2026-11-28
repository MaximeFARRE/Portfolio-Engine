import type { components } from "./schema";
export type Experiment = components["schemas"]["Experiment"];
export type Family = components["schemas"]["StrategyFamily"];
export type SeriesInfo = components["schemas"]["SeriesInfo"];
export type Backtest = components["schemas"]["BacktestConfig"];
export type Strategy = components["schemas"]["StrategySpec"];
export type Draft = components["schemas"]["StrategyDraft"];
async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(
    path,
    body === undefined
      ? undefined
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  if (!response.ok) {
    let message = `API : erreur ${response.status}`;
    try {
      const error = await response.json();
      message =
        typeof error.detail === "string"
          ? error.detail
          : error.detail
              .map(
                (x: { loc: (string | number)[]; msg: string }) =>
                  `${x.loc.join(" › ")} : ${x.msg}`,
              )
              .join(" ; ");
    } catch {
      /* Preserve HTTP status. */
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}
export const listExperiments = (query = "", kind = "") =>
  request<Experiment[]>(`/api/v1/experiments?limit=100&q=${encodeURIComponent(query)}${kind ? `&kind=${encodeURIComponent(kind)}` : ""}`);
export const getExperiment = (id: string) =>
  request<Experiment>(
    `/api/v1/experiments/${encodeURIComponent(id)}?details=true`,
  );
export const getFamilies = () => request<Family[]>("/api/v1/strategy-families");
export const searchSeries = (query: string, offset = 0) =>
  request<components["schemas"]["SeriesPage"]>(
    `/api/v1/series?q=${encodeURIComponent(query)}&limit=50&offset=${offset}`,
  );
export const saveStrategy = (draft: Draft, parent?: string) =>
  request<Experiment>(
    parent
      ? `/api/v1/strategies/${encodeURIComponent(parent)}/versions`
      : "/api/v1/strategies",
    draft,
  );
export const runBacktest = (name: string, config: Backtest) =>
  request<Experiment>("/api/v1/runs?details=true", { kind: "backtest", name, config });
export type RecordedAnalytics = components["schemas"]["RecordedAnalytics"];
export const recordedAnalytics = (ids: string[]) =>
  request<RecordedAnalytics>("/api/v1/experiments/analytics", { ids });
export type Optimizer = components["schemas"]["SingleOptimization"]["method"];
export type SingleOptimization = components["schemas"]["SingleOptimization"];
export type HistoricalOptimization =
  components["schemas"]["HistoricalOptimization"];
export const getOptimizers = () => request<Optimizer[]>("/api/v1/optimizers");
export const runOptimization = (
  name: string,
  config: SingleOptimization | HistoricalOptimization,
) =>
  request<Experiment>("/api/v1/runs?details=true", {
    kind: "optimize",
    name,
    config,
  });
export const listOptimizations = (query = "") =>
  request<Experiment[]>(`/api/v1/experiments?kind=optimize&limit=100&q=${encodeURIComponent(query)}`);
export type SearchConfig = components["schemas"]["SearchConfig"];
export type StudyBase = components["schemas"]["StudyBase"];
export type MetricConstraint = components["schemas"]["MetricConstraint"];
export const listSearches = (query = "") =>
  request<Experiment[]>(`/api/v1/experiments?kind=strategy-search&limit=100&q=${encodeURIComponent(query)}`);
export const listStrategies = (query = "") =>
  request<Experiment[]>(`/api/v1/experiments?kind=strategy&limit=100&q=${encodeURIComponent(query)}`);
export const runSearch = (name: string, config: SearchConfig) =>
  request<Experiment>("/api/v1/runs?details=true", {
    kind: "strategy-search",
    name,
    config,
  });

export type ValidateConfig = components["schemas"]["ValidateConfig"];
export const listValidations = (query = "") =>
  request<Experiment[]>(`/api/v1/experiments?kind=validate&limit=100&q=${encodeURIComponent(query)}`);
export const runValidation = (name: string, config: ValidateConfig) =>
  request<Experiment>("/api/v1/runs?details=true", {
    kind: "validate",
    name,
    config,
  });
export const openFinal = (id: string) =>
  request<Experiment>(`/api/v1/experiments/${encodeURIComponent(id)}/final`, {});
