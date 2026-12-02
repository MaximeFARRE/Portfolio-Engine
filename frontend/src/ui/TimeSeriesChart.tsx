import { useEffect, useRef, useState } from "react";
import {
  ColorType,
  LineSeries,
  LineStyle,
  PriceScaleMode,
  createChart,
  type ISeriesApi,
  type Time,
} from "lightweight-charts";
import { CHART_THEME, PALETTE, type TimeSeriesLine } from "./charts";
import { number } from "./data";

function normalizePoints(points: [string, number][]): { time: Time; value: number }[] {
  const map = new Map<string, number>();
  for (const [rawDate, val] of points) {
    const day = rawDate.slice(0, 10);
    if (/^\d{4}-\d{2}-\d{2}$/.test(day) && Number.isFinite(val)) {
      map.set(day, val);
    }
  }
  return [...map.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([time, value]) => ({ time: time as Time, value }));
}

export function TimeSeriesChart({
  series: lines,
  height = 310,
  percent = false,
  log = false,
  referenceLine,
  suffix,
}: {
  series: TimeSeriesLine[];
  height?: number;
  percent?: boolean;
  log?: boolean;
  referenceLine?: number;
  suffix?: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<{ date: string; values: Record<string, number> } | null>(null);

  const validLines = lines
    .map((line, idx) => ({
      ...line,
      color: line.color ?? PALETTE[idx % PALETTE.length],
      data: normalizePoints(line.points),
    }))
    .filter((line) => line.data.length > 0);

  useEffect(() => {
    const container = containerRef.current;
    if (!container || !validLines.length) return;

    const chart = createChart(container, {
      width: container.clientWidth || 600,
      height,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: CHART_THEME.text,
        fontFamily: "IBM Plex Mono, ui-monospace, monospace",
        fontSize: 11,
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: CHART_THEME.grid },
        horzLines: { color: CHART_THEME.grid },
      },
      rightPriceScale: {
        borderColor: CHART_THEME.border,
        mode: log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
      },
      timeScale: {
        borderColor: CHART_THEME.border,
        timeVisible: false,
      },
      crosshair: {
        vertLine: { color: CHART_THEME.crosshair, width: 1, style: LineStyle.Dashed },
        horzLine: { color: CHART_THEME.crosshair, width: 1, style: LineStyle.Dashed },
      },
    });

    const handles: { name: string; api: ISeriesApi<"Line"> }[] = [];
    for (const line of validLines) {
      const api = chart.addSeries(LineSeries, {
        color: line.color,
        lineWidth: 2,
        lineStyle: line.dashed ? LineStyle.Dotted : LineStyle.Solid,
        priceFormat: percent
          ? {
              type: "custom",
              formatter: (v: number) => `${(v * 100).toFixed(1)}%`,
            }
          : suffix
            ? {
                type: "custom",
                formatter: (v: number) => `${v.toFixed(suffix.includes("pb") || suffix.includes("/100") ? 0 : 2)}${suffix}`,
              }
            : { type: "price", precision: 2, minMove: 0.01 },
        lastValueVisible: validLines.length <= 4,
        priceLineVisible: false,
      });
      api.setData(line.data);
      if (referenceLine !== undefined && handles.length === 0) {
        api.createPriceLine({
          price: referenceLine,
          color: "rgba(255, 77, 79, 0.55)",
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
        });
      }
      handles.push({ name: line.name, api });
    }

    chart.timeScale().fitContent();

    chart.subscribeCrosshairMove((param) => {
      if (!param.time || !param.seriesData.size) {
        setHover(null);
        return;
      }
      const values: Record<string, number> = {};
      for (const h of handles) {
        const pt = param.seriesData.get(h.api);
        if (pt && "value" in pt && typeof pt.value === "number") {
          values[h.name] = pt.value;
        }
      }
      setHover({ date: String(param.time), values });
    });

    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width;
      if (width && width > 0) chart.applyOptions({ width });
    });
    observer.observe(container);

    return () => {
      observer.disconnect();
      chart.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lines, height, percent, log, referenceLine, suffix]);

  if (!validLines.length) return <p className="helper">Données indisponibles.</p>;

  return (
    <div className="chart-box" data-chart="timeseries">
      <div className="chart-legend">
        {hover && <span style={{ color: "var(--text)" }}>{hover.date}</span>}
        {validLines.map((line) => (
          <span className="legend-item" key={line.name}>
            <span className="legend-dot" style={{ background: line.color }} />
            <span>{line.name}</span>
            {hover && hover.values[line.name] !== undefined && (
              <strong style={{ color: "var(--text)" }}>
                {suffix
                  ? `${hover.values[line.name].toFixed(suffix.includes("pb") || suffix.includes("/100") ? 0 : 2)}${suffix}`
                  : number(hover.values[line.name], percent)}
              </strong>
            )}
          </span>
        ))}
      </div>
      <div
        ref={containerRef}
        className="chart-canvas"
        style={{ height }}
        role="img"
        aria-label={`Graphique : ${validLines.map((l) => l.name).join(", ")}`}
      />
    </div>
  );
}
