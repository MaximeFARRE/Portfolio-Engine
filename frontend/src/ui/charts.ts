import { series } from "./data";

export const CHART_THEME = {
  text: "#929aa6",
  grid: "rgba(38, 43, 51, 0.75)",
  border: "#262b33",
  borderStrong: "#373e4a",
  crosshair: "#ff9800",
  cash: "#6c7582",
  heatEmpty: "rgba(24, 27, 33, 0.65)",
} as const;

export const PALETTE = [
  "#ff9800",
  "#4da3ff",
  "#ffd54f",
  "#ff5c5c",
  "#b388ff",
  "#26c6da",
  "#ff8a65",
  "#90a4ae",
  "#f48fb1",
  "#dce775",
  "#80cbc4",
  "#bcaaa4",
];

export type TimeSeriesLine = {
  name: string;
  points: [string, number][];
  color?: string;
  dashed?: boolean;
  kind?: "line" | "area" | "baseline" | "histogram";
  baselineValue?: number;
  invertColors?: boolean;
};

export type ReferenceBandItem = {
  low: number;
  high: number;
  label?: string | null;
  color?: string | null;
};

export function toLine(
  name: string,
  value: unknown,
  index = 0,
  dashed = false,
): TimeSeriesLine | null {
  const points = series(value);
  return points.length
    ? { name, points, color: PALETTE[index % PALETTE.length], dashed }
    : null;
}

export function nonNull<T>(items: (T | null | undefined)[]): T[] {
  return items.filter((item): item is T => item != null);
}
