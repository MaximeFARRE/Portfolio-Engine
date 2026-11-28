import { series } from "./data";

export const PALETTE = [
  "#4fd6a0",
  "#7ca8ff",
  "#e6b86a",
  "#c496e7",
  "#ef7c87",
  "#73ccd4",
  "#b6d776",
  "#d493b3",
  "#8ea8a4",
  "#e0cb94",
  "#b5a4df",
  "#db9b79",
];

export type TimeSeriesLine = {
  name: string;
  points: [string, number][];
  color?: string;
  dashed?: boolean;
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
