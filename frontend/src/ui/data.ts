export type JsonMap = Record<string, unknown>;

export const object = (value: unknown): JsonMap =>
  value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as JsonMap)
    : {};

export const series = (value: unknown): [string, number][] =>
  Object.entries(object(value))
    .filter((entry): entry is [string, number] => typeof entry[1] === "number" && Number.isFinite(entry[1]))
    .sort(([a], [b]) => a.localeCompare(b));

export const number = (value: unknown, percent = false) =>
  typeof value === "number" && Number.isFinite(value)
    ? `${(percent ? value * 100 : value).toLocaleString("fr-FR", { maximumFractionDigits: 2, minimumFractionDigits: 2 })}${percent ? " %" : ""}`
    : "—";

export const formatDate = (value: string) =>
  new Date(value).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });

const PERCENT_METRICS = new Set([
  "total_return",
  "cagr",
  "volatility",
  "max_drawdown",
  "benchmark_total_return",
  "excess_total_return",
  "tracking_error",
  "alpha",
  "turnover",
  "turnover_annualized",
  "return",
]);

export const isPercentMetric = (key: string) => PERCENT_METRICS.has(key);
