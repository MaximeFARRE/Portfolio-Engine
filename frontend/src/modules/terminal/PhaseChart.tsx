import { useState } from "react";
import type { TerminalPanel } from "../../api/client";
import { CHART_THEME, PALETTE } from "../../ui/charts";

type Phase = NonNullable<TerminalPanel["phase"]>;

export function PhaseChart({
  phase,
  onInspect,
}: {
  phase: Phase;
  onInspect: (indicatorId: string) => void;
}) {
  const [activeId, setActiveId] = useState<string | null>(null);
  const series = phase.series ?? [];
  if (!series.length) return <p className="helper">Données indisponibles.</p>;

  const W = 540;
  const H = 265;
  const PAD = { t: 22, r: 24, b: 38, l: 48 };
  const plotW = W - PAD.l - PAD.r;
  const plotH = H - PAD.t - PAD.b;

  const allX = series.flatMap((s) => [s.current_x, ...(s.points ?? []).map((p) => p.x)]);
  const allY = series.flatMap((s) => [s.current_y, ...(s.points ?? []).map((p) => p.y)]);
  const xc = phase.x_center ?? 0;
  const yc = phase.y_center ?? 0;

  let minX: number;
  let maxX: number;
  let minY: number;
  let maxY: number;

  if (phase.mode === "quadrant") {
    const maxDx = Math.max(0.8, ...allX.map((v) => Math.abs(v - xc))) * 1.18;
    const maxDy = Math.max(0.8, ...allY.map((v) => Math.abs(v - yc))) * 1.18;
    minX = xc - maxDx;
    maxX = xc + maxDx;
    minY = yc - maxDy;
    maxY = yc + maxDy;
  } else {
    const rawMinX = Math.min(...allX);
    const rawMaxX = Math.max(...allX);
    const rawMinY = Math.min(...allY);
    const rawMaxY = Math.max(...allY);
    const padX = Math.max(0.4, (rawMaxX - rawMinX) * 0.14);
    const padY = Math.max(0.4, (rawMaxY - rawMinY) * 0.14);
    minX = rawMinX - padX;
    maxX = rawMaxX + padX;
    minY = rawMinY >= 0 ? Math.max(0, rawMinY - padY) : rawMinY - padY;
    maxY = rawMaxY + padY;
  }

  const xOf = (v: number) => PAD.l + ((v - minX) / Math.max(1e-6, maxX - minX)) * plotW;
  const yOf = (v: number) => PAD.t + (1 - (v - minY) / Math.max(1e-6, maxY - minY)) * plotH;
  const cx = Math.max(PAD.l, Math.min(W - PAD.r, xOf(xc)));
  const cy = Math.max(PAD.t, Math.min(H - PAD.b, yOf(yc)));

  // Greedy 2D label placement to avoid text collisions on dense RRG / scatter plots
  const showSeriesLabels = series.length > 1 || phase.mode === "scatter";
  const labelPos = new Map<string, { x: number; y: number; anchor: "start" | "end" | "middle"; leader: boolean }>();
  if (showSeriesLabels) {
    const boxes: { x1: number; y1: number; x2: number; y2: number }[] = [];
    const offsets: [number, number, "start" | "end" | "middle"][] = [
      [8, 3, "start"],
      [-8, 3, "end"],
      [8, -9, "start"],
      [-8, -9, "end"],
      [8, 13, "start"],
      [-8, 13, "end"],
      [0, -11, "middle"],
      [0, 15, "middle"],
      [10, -20, "start"],
      [-10, -20, "end"],
      [10, 23, "start"],
      [-10, 23, "end"],
    ];
    for (const s of series) {
      const hx = xOf(s.current_x);
      const hy = yOf(s.current_y);
      const txt = s.label.length > 13 ? `${s.label.slice(0, 12)}…` : s.label;
      const tw = txt.length * 5.6 + 4;
      const th = 11;
      let best = { x: hx + 8, y: hy + 3, anchor: "start" as "start" | "end" | "middle", score: 1e9, box: { x1: 0, y1: 0, x2: 0, y2: 0 } };
      for (const [dx, dy, anchor] of offsets) {
        const lx = hx + dx;
        const ly = hy + dy;
        const x1 = anchor === "start" ? lx : anchor === "end" ? lx - tw : lx - tw / 2;
        const x2 = x1 + tw;
        const y1 = ly - th + 2;
        const y2 = ly + 2;
        const outOfBounds = x1 < PAD.l + 2 || x2 > W - PAD.r - 2 || y1 < PAD.t + 2 || y2 > H - PAD.b - 2;
        let overlaps = outOfBounds ? 100 : 0;
        for (const b of boxes) {
          if (x1 < b.x2 && x2 > b.x1 && y1 < b.y2 && y2 > b.y1) overlaps += 10;
        }
        const score = overlaps + Math.hypot(dx, dy) * 0.05;
        if (score < best.score) {
          best = { x: lx, y: ly, anchor, score, box: { x1, y1, x2, y2 } };
          if (overlaps === 0) break;
        }
      }
      boxes.push(best.box);
      labelPos.set(s.id, {
        x: best.x,
        y: best.y,
        anchor: best.anchor,
        leader: Math.abs(best.y - (hy + 3)) >= 9,
      });
    }
  }

  const activeSeries = activeId ? series.find((s) => s.id === activeId) : null;
  const xSuf = phase.x_suffix ?? "";
  const ySuf = phase.y_suffix ?? "";

  return (
    <div className="term-regime" data-chart="phase">
      {(phase.summary_label || phase.summary_description || activeSeries) && (
        <div className="term-regime-summary">
          <div>
            {phase.summary_label && (
              <span className="term-regime-pill" style={{ borderColor: "var(--accent)", color: "var(--accent)" }}>
                {phase.summary_label}
              </span>
            )}
            {phase.summary_description && <p className="term-regime-desc">{phase.summary_description}</p>}
          </div>
          {activeSeries && (
            <div className="term-regime-coords">
              <div>
                <span className="term-meta">{activeSeries.label}</span>
                <strong>
                  {activeSeries.current_x.toFixed(1)}{xSuf} / {activeSeries.current_y.toFixed(1)}{ySuf}
                </strong>
              </div>
            </div>
          )}
        </div>
      )}

      {series.length > 1 && series.length <= 12 && (
        <div className="chart-legend">
          {series.map((s, idx) => {
            const col = s.color ?? PALETTE[idx % PALETTE.length];
            const isDim = activeId !== null && activeId !== s.id;
            return (
              <span
                key={s.id}
                className="legend-item"
                style={{ opacity: isDim ? 0.35 : 1, cursor: "pointer" }}
                onMouseEnter={() => setActiveId(s.id)}
                onMouseLeave={() => setActiveId(null)}
                onClick={() => s.indicator_id && onInspect(s.indicator_id)}
              >
                <span className="legend-dot" style={{ background: col }} />
                <span>{s.label}</span>
              </span>
            );
          })}
        </div>
      )}

      <svg viewBox={`0 0 ${W} ${H}`} className="svg-chart" role="img" aria-label={phase.x_label}>
        {phase.mode === "quadrant" && phase.quadrants && (
          <g>
            <rect x={PAD.l} y={PAD.t} width={cx - PAD.l} height={cy - PAD.t} fill="rgba(77, 163, 255, 0.07)" />
            <rect x={cx} y={PAD.t} width={W - PAD.r - cx} height={cy - PAD.t} fill="rgba(34, 197, 94, 0.08)" />
            <rect x={PAD.l} y={cy} width={cx - PAD.l} height={H - PAD.b - cy} fill="rgba(255, 77, 79, 0.08)" />
            <rect x={cx} y={cy} width={W - PAD.r - cx} height={H - PAD.b - cy} fill="rgba(255, 213, 79, 0.07)" />

            <text x={PAD.l + 6} y={PAD.t + 13} fill="#4da3ff" fontSize={9.5} fontFamily="IBM Plex Mono, monospace">
              {phase.quadrants.top_left}
            </text>
            <text x={W - PAD.r - 6} y={PAD.t + 13} textAnchor="end" fill="#22c55e" fontSize={9.5} fontFamily="IBM Plex Mono, monospace">
              {phase.quadrants.top_right}
            </text>
            <text x={PAD.l + 6} y={H - PAD.b - 6} fill="#ff7875" fontSize={9.5} fontFamily="IBM Plex Mono, monospace">
              {phase.quadrants.bottom_left}
            </text>
            <text x={W - PAD.r - 6} y={H - PAD.b - 6} textAnchor="end" fill="#ffd54f" fontSize={9.5} fontFamily="IBM Plex Mono, monospace">
              {phase.quadrants.bottom_right}
            </text>
          </g>
        )}

        {/* Grid & center reference lines */}
        {[minY, (minY + maxY) / 2, maxY].map((t, i) => (
          <g key={`y-${i}`}>
            <line x1={PAD.l} x2={W - PAD.r} y1={yOf(t)} y2={yOf(t)} stroke={CHART_THEME.grid} />
            <text x={PAD.l - 6} y={yOf(t) + 3} textAnchor="end" fill={CHART_THEME.text} fontSize={9.5} fontFamily="IBM Plex Mono, monospace">
              {t.toFixed(1)}
            </text>
          </g>
        ))}
        {[minX, (minX + maxX) / 2, maxX].map((t, i) => (
          <text key={`x-${i}`} x={xOf(t)} y={H - 22} textAnchor="middle" fill={CHART_THEME.text} fontSize={9.5} fontFamily="IBM Plex Mono, monospace">
            {t.toFixed(1)}
          </text>
        ))}

        {xc >= minX && xc <= maxX && (
          <line x1={cx} x2={cx} y1={PAD.t} y2={H - PAD.b} stroke="#4a5363" strokeDasharray="3 3" />
        )}
        {yc >= minY && yc <= maxY && (
          <line x1={PAD.l} x2={W - PAD.r} y1={cy} y2={cy} stroke="#4a5363" strokeDasharray="3 3" />
        )}

        {/* Axis labels */}
        <text x={PAD.l + plotW / 2} y={H - 6} textAnchor="middle" fill={CHART_THEME.text} fontSize={9.5} fontFamily="IBM Plex Mono, monospace">
          {phase.x_label}
        </text>
        <text
          x={11}
          y={PAD.t + plotH / 2}
          textAnchor="middle"
          fill={CHART_THEME.text}
          fontSize={9.5}
          fontFamily="IBM Plex Mono, monospace"
          transform={`rotate(-90 11 ${PAD.t + plotH / 2})`}
        >
          {phase.y_label}
        </text>

        {/* Series trails & current markers */}
        {series.map((s, idx) => {
          const color = s.color ?? PALETTE[idx % PALETTE.length];
          const pts = s.points ?? [];
          const isActive = activeId === s.id;
          const isDim = activeId !== null && !isActive;
          const headX = xOf(s.current_x);
          const headY = yOf(s.current_y);
          const path = pts.length > 1
            ? pts.map((p, i) => `${i === 0 ? "M" : "L"}${xOf(p.x).toFixed(1)},${yOf(p.y).toFixed(1)}`).join(" ")
            : "";

          return (
            <g
              key={s.id}
              opacity={isDim ? 0.2 : 1}
              style={{ cursor: s.indicator_id ? "pointer" : "default" }}
              onMouseEnter={() => setActiveId(s.id)}
              onMouseLeave={() => setActiveId(null)}
              onClick={() => s.indicator_id && onInspect(s.indicator_id)}
            >
              {path && (
                <path
                  d={path}
                  fill="none"
                  stroke={color}
                  strokeWidth={isActive ? 2.6 : 1.7}
                  strokeOpacity={0.85}
                />
              )}
              {pts.map((p, pi) => {
                if (pi === pts.length - 1) return null;
                return (
                  <circle
                    key={`${s.id}-${p.date}`}
                    cx={xOf(p.x)}
                    cy={yOf(p.y)}
                    r={pi === 0 ? 2.6 : 1.9}
                    fill={color}
                    fillOpacity={0.35 + (pi / Math.max(1, pts.length)) * 0.5}
                  >
                    <title>{`${s.label} (${p.date}) : ${p.x}${xSuf} / ${p.y}${ySuf}`}</title>
                  </circle>
                );
              })}
              <circle
                cx={headX}
                cy={headY}
                r={isActive ? 6.5 : 5}
                fill={color}
                stroke="#0a0b0d"
                strokeWidth={1.6}
              >
                <title>{`${s.label} (Actuel) : ${s.current_x}${xSuf} / ${s.current_y}${ySuf}`}</title>
              </circle>
              {showSeriesLabels && (() => {
                const pos = labelPos.get(s.id);
                if (!pos) return null;
                return (
                  <g>
                    {pos.leader && (
                      <line
                        x1={headX}
                        y1={headY}
                        x2={pos.x}
                        y2={pos.y - 3}
                        stroke={color}
                        strokeOpacity={0.45}
                        strokeWidth={0.8}
                      />
                    )}
                    <text
                      x={pos.x}
                      y={pos.y}
                      textAnchor={pos.anchor}
                      fill={isActive ? "#ffffff" : "#d8dee9"}
                      fontSize={isActive ? 10.5 : 9}
                      fontWeight={isActive ? 700 : 500}
                      fontFamily="IBM Plex Mono, monospace"
                    >
                      {s.label.length > 13 ? `${s.label.slice(0, 12)}…` : s.label}
                    </text>
                  </g>
                );
              })()}
              {pts.length >= 2 && series.length === 1 && (
                <text
                  x={xOf(pts[0].x)}
                  y={yOf(pts[0].y) - 6}
                  textAnchor="middle"
                  fill={CHART_THEME.text}
                  fontSize={8.5}
                  fontFamily="IBM Plex Mono, monospace"
                >
                  {pts[0].date.slice(0, 7)}
                </text>
              )}
            </g>
          );
        })}
      </svg>

      {phase.footnote && (
        <div className="term-meta" style={{ textAlign: "right" }}>
          {phase.footnote}
        </div>
      )}
    </div>
  );
}
