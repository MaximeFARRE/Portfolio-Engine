import { useState } from "react";
import type { TerminalPanel } from "../../api/client";
import { CHART_THEME, PALETTE } from "../../ui/charts";

type Curve = NonNullable<TerminalPanel["curves"]>[number];

const WIDTH = 680;
const HEIGHT = 260;
const PAD = { top: 20, right: 36, bottom: 42, left: 64 };

export function YieldCurveChart({
  curves,
  ySuffix = "%",
  xLabel,
}: {
  curves: Curve[];
  ySuffix?: string;
  xLabel?: string;
}) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (!curves.length) return <p className="helper">Courbe indisponible.</p>;

  // Union of tenors preserving the order of the primary curve.
  const tenors: string[] = [];
  for (const curve of curves) {
    for (const [tenor] of curve.points) {
      if (!tenors.includes(tenor)) tenors.push(tenor);
    }
  }
  const allValues = curves.flatMap((c) => c.points.map(([, v]) => v));
  if (!tenors.length || !allValues.length) return <p className="helper">Courbe indisponible.</p>;

  const rawMin = Math.min(...allValues);
  const rawMax = Math.max(...allValues);
  const rawSpan = Math.max(0.25, rawMax - rawMin);
  const margin = Math.max(0.25, rawSpan * 0.14);
  const step = rawSpan > 15 ? 1 : 0.25;
  const yMin = Math.floor((rawMin - margin) / step) * step;
  const yMax = Math.ceil((rawMax + margin) / step) * step;
  const ySpan = Math.max(0.25, yMax - yMin);
  const decimals = rawSpan > 15 ? 1 : 2;

  const plotW = WIDTH - PAD.left - PAD.right;
  const plotH = HEIGHT - PAD.top - PAD.bottom;
  const xAt = (idx: number) =>
    PAD.left + (tenors.length <= 1 ? plotW / 2 : (idx / (tenors.length - 1)) * plotW);
  const yAt = (v: number) => PAD.top + (1 - (v - yMin) / ySpan) * plotH;

  const yTicks = Array.from({ length: 5 }, (_, i) => yMin + (ySpan * i) / 4);
  const hoveredTenor = hoverIdx !== null ? tenors[hoverIdx] : null;

  return (
    <div className="chart-box" data-chart="yield-curve">
      <div className="chart-legend">
        {hoveredTenor && (
          <span className="term-badge term-badge-accent">{hoveredTenor}</span>
        )}
        {curves.map((curve, idx) => {
          const color = curve.color ?? PALETTE[idx % PALETTE.length];
          const val = hoveredTenor
            ? curve.points.find(([t]) => t === hoveredTenor)?.[1]
            : undefined;
          return (
            <span className="legend-item" key={curve.name}>
              <span
                className="legend-dot"
                style={{
                  background: curve.dashed ? "transparent" : color,
                  border: curve.dashed ? `2px dashed ${color}` : undefined,
                }}
              />
              <span>{curve.name}</span>
              <span className="term-meta">{curve.as_of}</span>
              {val !== undefined && (
                <strong style={{ color: "var(--text)" }}>
                  {val.toFixed(decimals)}{ySuffix}
                </strong>
              )}
            </span>
          );
        })}
      </div>

      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        className="svg-chart"
        role="img"
        aria-label="Courbe des taux souverains"
        onMouseLeave={() => setHoverIdx(null)}
      >
        {yTicks.map((tick) => {
          const y = yAt(tick);
          return (
            <g key={tick}>
              <line
                x1={PAD.left}
                x2={WIDTH - PAD.right}
                y1={y}
                y2={y}
                stroke={CHART_THEME.grid}
                strokeWidth={1}
              />
              <text
                x={PAD.left - 8}
                y={y + 4}
                textAnchor="end"
                fill={CHART_THEME.text}
                fontSize={10}
                fontFamily="IBM Plex Mono, monospace"
              >
                {tick.toFixed(decimals)}{ySuffix}
              </text>
            </g>
          );
        })}

        {yMin < 0 && yMax > 0 && (
          <line
            x1={PAD.left}
            x2={WIDTH - PAD.right}
            y1={yAt(0)}
            y2={yAt(0)}
            stroke="rgba(255, 77, 79, 0.5)"
            strokeDasharray="4 4"
          />
        )}

        {hoverIdx !== null && (
          <line
            x1={xAt(hoverIdx)}
            x2={xAt(hoverIdx)}
            y1={PAD.top}
            y2={HEIGHT - PAD.bottom}
            stroke={CHART_THEME.crosshair}
            strokeDasharray="3 3"
            strokeWidth={1}
          />
        )}

        {curves.map((curve, idx) => {
          const color = curve.color ?? PALETTE[idx % PALETTE.length];
          const coords = curve.points
            .map(([t, v]) => {
              const ti = tenors.indexOf(t);
              return ti >= 0 ? { x: xAt(ti), y: yAt(v), ti } : null;
            })
            .filter((p): p is { x: number; y: number; ti: number } => p !== null);
          if (coords.length < 2) return null;
          const d = coords.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
          return (
            <g key={curve.name}>
              <path
                d={d}
                fill="none"
                stroke={color}
                strokeWidth={curve.dashed ? 1.6 : 2.3}
                strokeDasharray={curve.dashed ? "5 4" : undefined}
              />
              {coords.map((p) => (
                <circle
                  key={`${curve.name}-${p.ti}`}
                  cx={p.x}
                  cy={p.y}
                  r={hoverIdx === p.ti ? 4.5 : curve.dashed ? 2.2 : 3}
                  fill={color}
                />
              ))}
            </g>
          );
        })}

        {tenors.map((tenor, idx) => {
          const x = xAt(idx);
          const colW = tenors.length > 1 ? plotW / (tenors.length - 1) : plotW;
          return (
            <g key={tenor}>
              <text
                x={x}
                y={xLabel ? HEIGHT - 18 : HEIGHT - 10}
                textAnchor="middle"
                fill={hoverIdx === idx ? "#f0f2f5" : CHART_THEME.text}
                fontWeight={hoverIdx === idx ? 600 : 400}
                fontSize={10}
                fontFamily="IBM Plex Mono, monospace"
              >
                {tenor}
              </text>
              <rect
                x={x - colW / 2}
                y={PAD.top}
                width={colW}
                height={plotH}
                fill="transparent"
                onMouseEnter={() => setHoverIdx(idx)}
              />
            </g>
          );
        })}
        {xLabel && (
          <text
            x={PAD.left + plotW / 2}
            y={HEIGHT - 3}
            textAnchor="middle"
            fill={CHART_THEME.text}
            fontSize={9}
            fontFamily="IBM Plex Mono, monospace"
          >
            {xLabel}
          </text>
        )}
      </svg>
    </div>
  );
}
