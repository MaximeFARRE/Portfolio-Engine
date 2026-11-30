import { useEffect, useRef, useState } from "react";

export const percent = (value: number) => Number((value * 100).toPrecision(12));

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
