import { useEffect, useRef, useState } from "react";
import type { SeriesInfo } from "../api/client";

export const percent = (value: number) => Number((value * 100).toPrecision(12));

export const isAsset = (item: SeriesInfo) =>
  item.value_kind === "index level" ||
  (item.kind === "market" && ["price", "fund NAV"].includes(item.value_kind ?? ""));

export function PercentInput({
  value,
  onChange,
  max = 100,
  min = 0,
}: {
  value: number;
  onChange: (value: number) => void;
  max?: number;
  min?: number;
}) {
  const [text, setText] = useState(String(percent(value)));
  const focused = useRef(false);
  useEffect(() => {
    if (!focused.current) setText(String(percent(value)));
  }, [value]);

  return (
    <input
      type="number"
      min={min}
      max={max}
      step="any"
      value={text}
      onFocus={() => {
        focused.current = true;
      }}
      onChange={(e) => {
        setText(e.target.value);
        if (e.target.value !== "") onChange(Number(e.target.value) / 100);
      }}
      onBlur={() => {
        focused.current = false;
        setText(String(percent(value)));
      }}
    />
  );
}
