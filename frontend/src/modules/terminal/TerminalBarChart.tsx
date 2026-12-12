import type { TerminalPanel } from "../../api/client";
import { CHART_THEME, PALETTE } from "../../ui/charts";

type BarData = NonNullable<TerminalPanel["bar_chart"]>;

function fmtVal(val: number, suffix: string): string {
  const digits = suffix.includes("pb") || suffix.includes("pct") || suffix.includes("/100") ? 0 : 2;
  return `${val.toFixed(digits)}${suffix}`;
}

export function TerminalBarChart({
  data,
  onInspect,
}: {
  data: BarData;
  onInspect: (indicatorId: string) => void;
}) {
  const items = data.items ?? [];
  if (!items.length) return <p className="helper">Données indisponibles.</p>;
  const suffix = data.suffix ?? "";

  if (data.orientation === "bullet") {
    const minV = data.min_value ?? 0;
    const maxV = data.max_value ?? 100;
    const span = Math.max(1e-6, maxV - minV);
    const refPct = data.reference_line !== null && data.reference_line !== undefined
      ? ((data.reference_line - minV) / span) * 100
      : null;

    return (
      <div className="term-bullet-list" data-chart="terminal-bullet">
        {items.map((item) => {
          const pct = Math.max(0, Math.min(100, ((item.value - minV) / span) * 100));
          const clickable = Boolean(item.indicator_id);
          return (
            <button
              key={item.id}
              type="button"
              className={`term-bullet-row${clickable ? " is-clickable" : ""}`}
              onClick={() => item.indicator_id && onInspect(item.indicator_id)}
              disabled={!clickable}
            >
              <div className="term-bullet-head">
                <span className="term-bullet-label">{item.label}</span>
                <span className="term-bullet-vals">
                  {item.sublabel && <span className="term-meta">{item.sublabel} · </span>}
                  <strong>{fmtVal(item.value, suffix)}</strong>
                </span>
              </div>
              <div className="term-bullet-track">
                <div className="term-bullet-zone" style={{ left: "25%", width: "50%" }} />
                {refPct !== null && (
                  <div className="term-bullet-ref" style={{ left: `${refPct}%` }} />
                )}
                <div
                  className="term-bullet-fill"
                  style={{ width: `${pct}%`, background: item.color ?? PALETTE[0] }}
                />
              </div>
            </button>
          );
        })}
      </div>
    );
  }

  if (data.orientation === "horizontal") {
    const vals = items.map((i) => i.value);
    const ref = data.reference_line ?? 0;
    const maxAbs = Math.max(0.5, ...vals.map((v) => Math.abs(v - ref))) * 1.38;
    const minV = ref - maxAbs;
    const maxV = ref + maxAbs;
    const span = maxV - minV;

    const W = 620;
    const rowH = 30;
    const pad = { l: 162, r: 58, t: 12, b: 24 };
    const H = pad.t + pad.b + items.length * rowH;
    const plotW = W - pad.l - pad.r;
    const xOf = (v: number) => pad.l + ((v - minV) / span) * plotW;
    const refX = xOf(ref);

    return (
      <div className="chart-box" data-chart="terminal-bar-h">
        <svg viewBox={`0 0 ${W} ${H}`} className="svg-chart" role="img" aria-label="Graphique en barres horizontales">
          {[minV, ref, maxV].map((tick, i) => (
            <g key={i}>
              <line
                x1={xOf(tick)}
                x2={xOf(tick)}
                y1={pad.t}
                y2={H - pad.b}
                stroke={tick === ref ? CHART_THEME.borderStrong : CHART_THEME.grid}
                strokeWidth={tick === ref ? 1.4 : 1}
              />
              <text
                x={xOf(tick)}
                y={H - 6}
                textAnchor="middle"
                fill={CHART_THEME.text}
                fontSize={10}
                fontFamily="IBM Plex Mono, monospace"
              >
                {tick > 0 ? "+" : ""}{tick.toFixed(1)}{suffix}
              </text>
            </g>
          ))}
          {items.map((item, idx) => {
            const cy = pad.t + idx * rowH + rowH / 2;
            const x1 = Math.min(refX, xOf(item.value));
            const bw = Math.max(2, Math.abs(xOf(item.value) - refX));
            const fill = item.color ?? (item.value >= ref ? "#22c55e" : "#ff5c5c");
            return (
              <g key={item.id}>
                <text
                  x={pad.l - 8}
                  y={cy + 4}
                  textAnchor="end"
                  fill="#d8dee9"
                  fontSize={11}
                  fontFamily="IBM Plex Mono, monospace"
                >
                  {item.label}
                </text>
                <rect x={x1} y={cy - 8} width={bw} height={16} rx={2} fill={fill} fillOpacity={0.85}>
                  <title>{`${item.label}: ${item.value >= 0 ? "+" : ""}${fmtVal(item.value, suffix)}`}</title>
                </rect>
                <text
                  x={item.value >= ref ? x1 + bw + 6 : x1 - 6}
                  y={cy + 4}
                  textAnchor={item.value >= ref ? "start" : "end"}
                  fill={fill}
                  fontSize={10}
                  fontWeight={600}
                  fontFamily="IBM Plex Mono, monospace"
                >
                  {item.value >= 0 ? "+" : ""}{fmtVal(item.value, suffix)}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    );
  }

  // Vertical bars with optional secondary marker (e.g., Carry vs Carry+Roll-Down, Buffett vs Median)
  const allVals = items.flatMap((i) =>
    i.secondary_value !== null && i.secondary_value !== undefined ? [i.value, i.secondary_value] : [i.value],
  );
  if (data.reference_line !== null && data.reference_line !== undefined) {
    allVals.push(data.reference_line);
  }
  const minV = Math.min(0, ...allVals);
  const maxV = Math.max(0, ...allVals) * 1.12 || 1;
  const span = Math.max(1e-6, maxV - minV);

  const W = 640;
  const H = 250;
  const pad = { l: 50, r: 16, t: 24, b: 42 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;
  const yOf = (v: number) => pad.t + plotH - ((v - minV) / span) * plotH;
  const zeroY = yOf(0);
  const colW = plotW / items.length;
  const barW = Math.max(12, Math.min(44, colW * 0.58));

  return (
    <div className="chart-box" data-chart="terminal-bar-v">
      {(data.primary_legend || data.secondary_legend) && (
        <div className="chart-legend">
          {data.primary_legend && (
            <span className="legend-item">
              <span className="legend-dot" style={{ background: "#4da3ff" }} />
              <span>{data.primary_legend}</span>
            </span>
          )}
          {data.secondary_legend && (
            <span className="legend-item">
              <span className="legend-dot" style={{ background: "#f0f2f5" }} />
              <span>{data.secondary_legend}</span>
            </span>
          )}
        </div>
      )}
      <svg viewBox={`0 0 ${W} ${H}`} className="svg-chart" role="img" aria-label="Graphique en barres verticales">
        {[minV, (minV + maxV) / 2, maxV].map((tick, i) => (
          <g key={i}>
            <line x1={pad.l} x2={W - pad.r} y1={yOf(tick)} y2={yOf(tick)} stroke={CHART_THEME.grid} />
            <text
              x={pad.l - 6}
              y={yOf(tick) + 4}
              textAnchor="end"
              fill={CHART_THEME.text}
              fontSize={10}
              fontFamily="IBM Plex Mono, monospace"
            >
              {fmtVal(tick, suffix)}
            </text>
          </g>
        ))}
        <line x1={pad.l} x2={W - pad.r} y1={zeroY} y2={zeroY} stroke={CHART_THEME.borderStrong} strokeWidth={1.2} />
        {data.reference_line !== null && data.reference_line !== undefined && data.reference_line !== 0 && (
          <g>
            <line
              x1={pad.l}
              x2={W - pad.r}
              y1={yOf(data.reference_line)}
              y2={yOf(data.reference_line)}
              stroke="rgba(255, 77, 79, 0.55)"
              strokeDasharray="4 4"
            />
            {data.reference_label && (
              <text
                x={W - pad.r - 4}
                y={yOf(data.reference_line) - 4}
                textAnchor="end"
                fill="#ff7875"
                fontSize={9}
                fontFamily="IBM Plex Mono, monospace"
              >
                {data.reference_label}
              </text>
            )}
          </g>
        )}
        {items.map((item, idx) => {
          const cx = pad.l + idx * colW + colW / 2;
          const y = item.value >= 0 ? yOf(item.value) : zeroY;
          const h = Math.max(2, Math.abs(yOf(item.value) - zeroY));
          const fill = item.color ?? PALETTE[idx % PALETTE.length];
          const secY = item.secondary_value !== null && item.secondary_value !== undefined ? yOf(item.secondary_value) : null;
          return (
            <g
              key={item.id}
              style={{ cursor: item.indicator_id ? "pointer" : "default" }}
              onClick={() => item.indicator_id && onInspect(item.indicator_id)}
            >
              <rect
                x={cx - barW / 2}
                y={y}
                width={barW}
                height={h}
                rx={3}
                fill={fill}
                fillOpacity={0.82}
              >
                <title>
                  {`${item.label}: ${fmtVal(item.value, suffix)}${
                    item.secondary_value !== null && item.secondary_value !== undefined
                      ? `\n${item.secondary_label ?? "Repère"}: ${fmtVal(item.secondary_value, suffix)}`
                      : ""
                  }${item.sublabel ? `\n${item.sublabel}` : ""}`}
                </title>
              </rect>
              <text
                x={cx}
                y={Math.max(12, Math.min(y, secY ?? y) - 7)}
                textAnchor="middle"
                fill="#e5e9f0"
                fontSize={9.5}
                fontWeight={600}
                fontFamily="IBM Plex Mono, monospace"
              >
                {fmtVal(item.value, suffix)}
              </text>
              {secY !== null && (
                <g>
                  <line
                    x1={cx - barW / 2 - 2}
                    x2={cx + barW / 2 + 2}
                    y1={secY}
                    y2={secY}
                    stroke="#f0f2f5"
                    strokeWidth={2}
                  />
                  <circle cx={cx} cy={secY} r={3} fill="#f0f2f5" stroke="#0a0b0d" strokeWidth={1} />
                </g>
              )}
              <text
                x={cx}
                y={H - 22}
                textAnchor="middle"
                fill={CHART_THEME.text}
                fontSize={10}
                fontFamily="IBM Plex Mono, monospace"
              >
                {item.label}
              </text>
              {item.sublabel && (
                <text
                  x={cx}
                  y={H - 8}
                  textAnchor="middle"
                  fill="#788292"
                  fontSize={8.5}
                  fontFamily="IBM Plex Mono, monospace"
                >
                  {item.sublabel}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
