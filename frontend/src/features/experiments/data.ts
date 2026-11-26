// The API deliberately exposes detailed results as generic JSON. Narrow it at the boundary.
export type JsonMap = Record<string, unknown>;
export const object = (value: unknown): JsonMap =>
  value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as JsonMap)
    : {};
export const series = (value: unknown): [string, number][] =>
  Object.entries(object(value))
    .filter(
      (entry): entry is [string, number] =>
        typeof entry[1] === "number" && Number.isFinite(entry[1]),
    )
    .sort(([a], [b]) => a.localeCompare(b));
export const number = (value: unknown, percent = false) =>
  typeof value === "number" && Number.isFinite(value)
    ? `${(percent ? value * 100 : value).toLocaleString("fr-FR", { maximumFractionDigits: 2, minimumFractionDigits: 2 })}${percent ? " %" : ""}`
    : "—";
