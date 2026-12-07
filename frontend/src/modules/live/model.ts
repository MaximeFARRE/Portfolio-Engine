import type { LivePortfolioSummary } from "../../api/client";

export const MANAGEMENT_TYPE_LABELS: Record<LivePortfolioSummary["management_type"], string> = {
  classic: "Classique",
  benchmarked: "Benchmarkée",
  profiled: "Profilée",
};

export const STATUS_BADGE_META: Record<
  NonNullable<LivePortfolioSummary["status_badge"]>,
  { label: string; className: string }
> = {
  ok: { label: "À jour", className: "badge positive" },
  provisional: { label: "Provisoire (J-1/J-2)", className: "badge warning" },
  drift: { label: "Drift > seuil", className: "badge danger" },
  unvalued: { label: "Non valorisé", className: "badge" },
};

export function fmtPct(value: number | null | undefined, digits = 2, signed = true): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const pct = value * 100;
  const sign = signed && pct > 0 ? "+" : "";
  return `${sign}${pct.toFixed(digits)} %`;
}

export function fmtNav(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return value.toFixed(2);
}

export function fmtRatio(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return value.toFixed(2);
}

export function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}
