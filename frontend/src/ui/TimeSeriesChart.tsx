import { useEffect, useRef, useState } from "react";
import {
  AreaSeries,
  BaselineSeries,
  ColorType,
  HistogramSeries,
  LineSeries,
  LineStyle,
  PriceScaleMode,
  createChart,
  type ISeriesApi,
  type SeriesType,
  type Time,
} from "lightweight-charts";
import { CHART_THEME, PALETTE, type ReferenceBandItem, type TimeSeriesLine } from "./charts";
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

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return `rgba(255, 152, 0, ${alpha})`;
  const r = Number.parseInt(clean.slice(0, 2), 16);
  const g = Number.parseInt(clean.slice(2, 4), 16);
  const b = Number.parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function TimeSeriesChart({
  series: lines,
  height = 310,
  percent = false,
  log = false,
  referenceLine,
  referenceBands,
  recessionSpans,
  suffix,
}: {
  series: TimeSeriesLine[];
  height?: number;
  percent?: boolean;
  log?: boolean;
  referenceLine?: number;
  referenceBands?: ReferenceBandItem[];
  recessionSpans?: [string, string][];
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

    const priceFormat = percent
      ? {
          type: "custom" as const,
          formatter: (v: number) => `${(v * 100).toFixed(1)}%`,
        }
      : suffix
        ? {
            type: "custom" as const,
            formatter: (v: number) =>
              `${v.toFixed(suffix.includes("pb") || suffix.includes("/100") || suffix === "k" ? 0 : 2)}${suffix}`,
          }
        : { type: "price" as const, precision: 2, minMove: 0.01 };

    const handles: { name: string; api: ISeriesApi<SeriesType> }[] = [];

    // Optional NBER recession background shading on dedicated hidden 0-1 price scale
    if (recessionSpans && recessionSpans.length > 0 && validLines.length > 0) {
      const dates = validLines[0].data.map((d) => String(d.time));
      const inRec = (dt: string) => recessionSpans.some(([s, e]) => dt >= s && dt <= e);
      const hasAny = dates.some(inRec);
      if (hasAny) {
        const recSeries = chart.addSeries(HistogramSeries, {
          priceScaleId: "recession",
          lastValueVisible: false,
          priceLineVisible: false,
          base: 0,
        });
        chart.priceScale("recession").applyOptions({
          visible: false,
          scaleMargins: { top: 0, bottom: 0 },
        });
        recSeries.setData(
          dates.map((dt) => ({
            time: dt as Time,
            value: inRec(dt) ? 1 : 0,
            color: inRec(dt) ? "rgba(255, 92, 92, 0.14)" : "rgba(0, 0, 0, 0)",
          })),
        );
      }
    }

    for (const line of validLines) {
      const kind = line.kind ?? "line";
      let api: ISeriesApi<SeriesType>;

      if (kind === "histogram") {
        const hist = chart.addSeries(HistogramSeries, {
          priceFormat,
          lastValueVisible: false,
          priceLineVisible: false,
        });
        hist.setData(
          line.data.map((pt) => ({
            time: pt.time,
            value: pt.value,
            color: pt.value >= 0 ? "rgba(77, 163, 255, 0.55)" : "rgba(255, 92, 92, 0.55)",
          })),
        );
        api = hist;
      } else if (kind === "baseline") {
        const baseVal = line.baselineValue ?? referenceLine ?? 0;
        const inv = Boolean(line.invertColors);
        const base = chart.addSeries(BaselineSeries, {
          baseValue: { type: "price", price: baseVal },
          topLineColor: inv ? "#ff5c5c" : "#22c55e",
          topFillColor1: inv ? "rgba(255, 92, 92, 0.28)" : "rgba(34, 197, 94, 0.28)",
          topFillColor2: inv ? "rgba(255, 92, 92, 0.03)" : "rgba(34, 197, 94, 0.03)",
          bottomLineColor: inv ? "#22c55e" : "#ff5c5c",
          bottomFillColor1: inv ? "rgba(34, 197, 94, 0.03)" : "rgba(255, 92, 92, 0.03)",
          bottomFillColor2: inv ? "rgba(34, 197, 94, 0.28)" : "rgba(255, 92, 92, 0.28)",
          lineWidth: 2,
          priceFormat,
          lastValueVisible: validLines.length <= 4,
          priceLineVisible: false,
        });
        base.setData(line.data);
        api = base;
      } else if (kind === "area") {
        const area = chart.addSeries(AreaSeries, {
          lineColor: line.color,
          topColor: hexToRgba(line.color, 0.28),
          bottomColor: hexToRgba(line.color, 0.02),
          lineWidth: 2,
          priceFormat,
          lastValueVisible: validLines.length <= 4,
          priceLineVisible: false,
        });
        area.setData(line.data);
        api = area;
      } else {
        const ln = chart.addSeries(LineSeries, {
          color: line.color,
          lineWidth: 2,
          lineStyle: line.dashed ? LineStyle.Dotted : LineStyle.Solid,
          priceFormat,
          lastValueVisible: validLines.length <= 4,
          priceLineVisible: false,
        });
        ln.setData(line.data);
        api = ln;
      }

      if (handles.length === 0) {
        if (referenceLine !== undefined) {
          api.createPriceLine({
            price: referenceLine,
            color: "rgba(255, 77, 79, 0.55)",
            lineWidth: 1,
            lineStyle: LineStyle.Dashed,
            axisLabelVisible: true,
          });
        }
        for (const band of referenceBands ?? []) {
          const bandColor = band.color ?? "rgba(146, 154, 166, 0.45)";
          api.createPriceLine({
            price: band.low,
            color: bandColor,
            lineWidth: 1,
            lineStyle: LineStyle.SparseDotted,
            axisLabelVisible: false,
            title: band.label ? `${band.label} (bas)` : "",
          });
          api.createPriceLine({
            price: band.high,
            color: bandColor,
            lineWidth: 1,
            lineStyle: LineStyle.SparseDotted,
            axisLabelVisible: false,
            title: band.label ? `${band.label} (haut)` : "",
          });
        }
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
  }, [lines, height, percent, log, referenceLine, referenceBands, recessionSpans, suffix]);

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
                  ? `${hover.values[line.name].toFixed(suffix.includes("pb") || suffix.includes("/100") || suffix === "k" ? 0 : 2)}${suffix}`
                  : number(hover.values[line.name], percent)}
              </strong>
            )}
          </span>
        ))}
        {(referenceBands ?? []).map((band, i) => (
          <span className="term-meta" key={i}>
            · {band.label ?? "Bande"} [{band.low.toFixed(1)} ; {band.high.toFixed(1)}]
          </span>
        ))}
        {recessionSpans && recessionSpans.length > 0 && (
          <span className="term-meta" title="Zones rouges verticales = récessions officielles US NBER">
            · ■ Récessions NBER
          </span>
        )}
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
