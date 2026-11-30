import { CHART_THEME, PALETTE } from "./charts";
import { number } from "./data";

function heatColor(value: number | null, min: number, max: number, diverging: boolean): string {
  if (value === null || !Number.isFinite(value)) return CHART_THEME.heatEmpty;
  if (diverging) {
    const scale = Math.max(Math.abs(min), Math.abs(max), 1e-9);
    const t = Math.max(-1, Math.min(1, value / scale));
    if (t >= 0) return `rgba(77, 163, 255, ${(0.14 + 0.56 * t).toFixed(2)})`;
    return `rgba(255, 77, 79, ${(0.14 + 0.56 * -t).toFixed(2)})`;
  }
  const span = max - min || 1;
  const t = Math.max(0, Math.min(1, (value - min) / span));
  return `rgba(255, 152, 0, ${(0.12 + 0.58 * t).toFixed(2)})`;
}

export function Heatmap({
  xLabels,
  yLabels,
  matrix,
  percent = false,
  diverging = true,
}: {
  xLabels: string[];
  yLabels: string[];
  matrix: (number | null)[][];
  percent?: boolean;
  diverging?: boolean;
}) {
  const flat = matrix.flat().filter((v): v is number => v !== null && Number.isFinite(v));
  if (!xLabels.length || !yLabels.length || !flat.length) {
    return <p className="helper">Données indisponibles.</p>;
  }
  const min = Math.min(...flat);
  const max = Math.max(...flat);

  return (
    <div className="table-wrap" style={{ padding: 10 }} data-chart="heatmap">
      <div
        className="heatmap-grid"
        style={{ gridTemplateColumns: `auto repeat(${xLabels.length}, minmax(56px, 1fr))` }}
      >
        <div />
        {xLabels.map((x) => (
          <div className="heatmap-head" key={x}>{x}</div>
        ))}
        {yLabels.map((y, r) => (
          <div key={y} style={{ display: "contents" }}>
            <div className="heatmap-row-label">{y}</div>
            {xLabels.map((x, c) => {
              const val = matrix[r]?.[c] ?? null;
              return (
                <div
                  key={`${y}-${x}`}
                  className="heatmap-cell"
                  style={{ background: heatColor(val, min, max, diverging) }}
                  title={`${y} · ${x} : ${number(val, percent)}`}
                >
                  {val === null ? "—" : number(val, percent)}
                </div>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}

export function BarChart({
  categories,
  series,
  percent = false,
  height = 260,
}: {
  categories: string[];
  series: { name: string; values: (number | null)[]; color?: string }[];
  percent?: boolean;
  height?: number;
}) {
  const all = series.flatMap((s) => s.values).filter((v): v is number => v !== null && Number.isFinite(v));
  if (!categories.length || !all.length) return <p className="helper">Données indisponibles.</p>;

  const W = 760;
  const H = height;
  const pad = { l: 56, r: 16, t: 14, b: 36 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;
  const min = Math.min(0, ...all);
  const max = Math.max(0, ...all);
  const span = max - min || 1;
  const yOf = (v: number) => pad.t + plotH - ((v - min) / span) * plotH;
  const zeroY = yOf(0);
  const groupW = plotW / categories.length;
  const barW = Math.max(4, Math.min(32, (groupW * 0.72) / series.length));

  return (
    <div className="chart-box" data-chart="bar">
      {series.length > 1 && (
        <div className="chart-legend">
          {series.map((s, i) => (
            <span className="legend-item" key={s.name}>
              <span className="legend-dot" style={{ background: s.color ?? PALETTE[i % PALETTE.length] }} />
              {s.name}
            </span>
          ))}
        </div>
      )}
      <svg viewBox={`0 0 ${W} ${H}`} className="svg-chart" role="img" aria-label="Graphique en barres">
        {[min, (min + max) / 2, max].map((tick, i) => (
          <g key={i}>
            <line x1={pad.l} x2={W - pad.r} y1={yOf(tick)} y2={yOf(tick)} stroke={CHART_THEME.border} strokeWidth={1} />
            <text x={pad.l - 6} y={yOf(tick) + 4} textAnchor="end" fill={CHART_THEME.text} fontSize="10" fontFamily="monospace">
              {number(tick, percent)}
            </text>
          </g>
        ))}
        <line x1={pad.l} x2={W - pad.r} y1={zeroY} y2={zeroY} stroke={CHART_THEME.borderStrong} strokeWidth={1.2} />
        {categories.map((cat, ci) => {
          const cx = pad.l + groupW * ci + groupW / 2;
          const totalW = barW * series.length;
          return (
            <g key={cat}>
              {series.map((s, si) => {
                const v = s.values[ci];
                if (v === null || !Number.isFinite(v)) return null;
                const y = v >= 0 ? yOf(v) : zeroY;
                const h = Math.max(1, Math.abs(yOf(v) - zeroY));
                const x = cx - totalW / 2 + si * barW;
                return (
                  <rect
                    key={s.name}
                    x={x}
                    y={y}
                    width={Math.max(2, barW - 2)}
                    height={h}
                    rx={2}
                    fill={s.color ?? PALETTE[si % PALETTE.length]}
                  >
                    <title>{`${s.name} · ${cat} : ${number(v, percent)}`}</title>
                  </rect>
                );
              })}
              <text
                x={cx}
                y={H - 12}
                textAnchor="middle"
                fill={CHART_THEME.text}
                fontSize="10"
                fontFamily="monospace"
              >
                {cat.length > 12 ? `${cat.slice(0, 11)}…` : cat}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function ScatterChart({
  groups,
  xLabel,
  yLabel,
  xPercent = false,
  yPercent = false,
  connect = false,
  height = 280,
}: {
  groups: { name: string; color?: string; points: { x: number; y: number; label: string }[] }[];
  xLabel?: string;
  yLabel?: string;
  xPercent?: boolean;
  yPercent?: boolean;
  connect?: boolean;
  height?: number;
}) {
  const all = groups.flatMap((g) => g.points);
  if (!all.length) return <p className="helper">Données indisponibles.</p>;

  const W = 760;
  const H = height;
  const pad = { l: 64, r: 20, t: 16, b: 42 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;
  const xs = all.map((p) => p.x);
  const ys = all.map((p) => p.y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const spanX = maxX - minX || 1;
  const spanY = maxY - minY || 1;
  const xOf = (v: number) => pad.l + ((v - minX) / spanX) * plotW;
  const yOf = (v: number) => pad.t + plotH - ((v - minY) / spanY) * plotH;

  return (
    <div className="chart-box" data-chart="scatter">
      <div className="chart-legend">
        {groups.map((g, i) => (
          <span className="legend-item" key={g.name}>
            <span className="legend-dot" style={{ background: g.color ?? PALETTE[i % PALETTE.length] }} />
            {g.name}
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="svg-chart" role="img" aria-label="Nuage de points">
        {[minY, (minY + maxY) / 2, maxY].map((t, i) => (
          <g key={i}>
            <line x1={pad.l} x2={W - pad.r} y1={yOf(t)} y2={yOf(t)} stroke={CHART_THEME.border} />
            <text x={pad.l - 6} y={yOf(t) + 4} textAnchor="end" fill={CHART_THEME.text} fontSize="10" fontFamily="monospace">
              {number(t, yPercent)}
            </text>
          </g>
        ))}
        {[minX, (minX + maxX) / 2, maxX].map((t, i) => (
          <text key={i} x={xOf(t)} y={H - 20} textAnchor="middle" fill={CHART_THEME.text} fontSize="10" fontFamily="monospace">
            {number(t, xPercent)}
          </text>
        ))}
        {xLabel && (
          <text x={pad.l + plotW / 2} y={H - 4} textAnchor="middle" fill={CHART_THEME.text} fontSize="10">
            {xLabel}
          </text>
        )}
        {yLabel && (
          <text x={12} y={pad.t + plotH / 2} textAnchor="middle" fill={CHART_THEME.text} fontSize="10" transform={`rotate(-90 12 ${pad.t + plotH / 2})`}>
            {yLabel}
          </text>
        )}
        {groups.map((g, gi) => {
          const color = g.color ?? PALETTE[gi % PALETTE.length];
          const path = connect && g.points.length > 1
            ? g.points.map((p, i) => `${i === 0 ? "M" : "L"}${xOf(p.x).toFixed(1)},${yOf(p.y).toFixed(1)}`).join(" ")
            : "";
          return (
            <g key={g.name}>
              {path && <path d={path} fill="none" stroke={color} strokeWidth={2} />}
              {g.points.map((p, pi) => (
                <circle key={pi} cx={xOf(p.x)} cy={yOf(p.y)} r={4.5} fill={color}>
                  <title>{`${p.label}\n${xLabel ?? "X"}: ${number(p.x, xPercent)}\n${yLabel ?? "Y"}: ${number(p.y, yPercent)}`}</title>
                </circle>
              ))}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function AreaStackChart({
  dates,
  layers,
  height = 280,
}: {
  dates: string[];
  layers: { name: string; values: number[]; color?: string }[];
  height?: number;
}) {
  if (!dates.length || !layers.length) return <p className="helper">Données indisponibles.</p>;

  const W = 760;
  const H = height;
  const pad = { l: 48, r: 14, t: 12, b: 30 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;
  const step = Math.max(1, Math.ceil(dates.length / 260));
  const indices: number[] = [];
  for (let i = 0; i < dates.length; i += step) indices.push(i);
  if (indices[indices.length - 1] !== dates.length - 1) indices.push(dates.length - 1);

  const xOf = (idx: number) => pad.l + (indices.length > 1 ? (idx / (indices.length - 1)) * plotW : 0);
  const yOf = (v: number) => pad.t + plotH - Math.max(0, Math.min(1, v)) * plotH;

  const cumulative = indices.map(() => 0);
  const polygons = layers.map((layer, li) => {
    const bottom = [...cumulative];
    const top = indices.map((di, k) => {
      cumulative[k] += Math.max(0, layer.values[di] ?? 0);
      return cumulative[k];
    });
    const upper = top.map((v, k) => `${xOf(k).toFixed(1)},${yOf(v).toFixed(1)}`).join(" ");
    const lower = bottom
      .map((v, k) => `${xOf(k).toFixed(1)},${yOf(v).toFixed(1)}`)
      .reverse()
      .join(" ");
    return {
      name: layer.name,
      color: layer.color ?? PALETTE[li % PALETTE.length],
      points: `${upper} ${lower}`,
    };
  });

  const tickIdx = [0, Math.floor((indices.length - 1) / 2), indices.length - 1];

  return (
    <div className="chart-box" data-chart="area">
      <div className="chart-legend">
        {polygons.map((p) => (
          <span className="legend-item" key={p.name}>
            <span className="legend-dot" style={{ background: p.color }} />
            {p.name}
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="svg-chart" role="img" aria-label="Allocations empilées">
        {[0, 0.5, 1].map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={yOf(t)} y2={yOf(t)} stroke={CHART_THEME.border} />
            <text x={pad.l - 6} y={yOf(t) + 4} textAnchor="end" fill={CHART_THEME.text} fontSize="10" fontFamily="monospace">
              {Math.round(t * 100)}%
            </text>
          </g>
        ))}
        {polygons.map((p) => (
          <polygon key={p.name} points={p.points} fill={p.color} fillOpacity={0.78} stroke={p.color} strokeWidth={0.8}>
            <title>{p.name}</title>
          </polygon>
        ))}
        {tickIdx.map((k, i) => (
          <text key={i} x={xOf(k)} y={H - 8} textAnchor={i === 0 ? "start" : i === 2 ? "end" : "middle"} fill={CHART_THEME.text} fontSize="10" fontFamily="monospace">
            {dates[indices[k]]?.slice(0, 10)}
          </text>
        ))}
      </svg>
    </div>
  );
}

export function HistogramChart({
  values,
  percent = true,
  bins = 20,
  height = 240,
}: {
  values: number[];
  percent?: boolean;
  bins?: number;
  height?: number;
}) {
  const clean = values.filter((v) => Number.isFinite(v));
  if (clean.length < 2) return <p className="helper">Données indisponibles.</p>;

  const min = Math.min(...clean);
  const max = Math.max(...clean);
  const span = max - min || 1;
  const counts = Array.from({ length: bins }, () => 0);
  for (const v of clean) {
    const idx = Math.min(bins - 1, Math.floor(((v - min) / span) * bins));
    counts[idx] += 1;
  }
  const maxCount = Math.max(...counts, 1);

  const W = 760;
  const H = height;
  const pad = { l: 42, r: 16, t: 12, b: 30 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;
  const barW = plotW / bins;

  return (
    <div className="chart-box" data-chart="histogram">
      <svg viewBox={`0 0 ${W} ${H}`} className="svg-chart" role="img" aria-label="Histogramme des rendements terminaux">
        {[0, Math.round(maxCount / 2), maxCount].map((c, i) => {
          const y = pad.t + plotH - (c / maxCount) * plotH;
          return (
            <g key={i}>
              <line x1={pad.l} x2={W - pad.r} y1={y} y2={y} stroke={CHART_THEME.border} />
              <text x={pad.l - 6} y={y + 4} textAnchor="end" fill={CHART_THEME.text} fontSize="10" fontFamily="monospace">{c}</text>
            </g>
          );
        })}
        {counts.map((c, i) => {
          const h = (c / maxCount) * plotH;
          const x = pad.l + i * barW;
          const lo = min + (i / bins) * span;
          const hi = min + ((i + 1) / bins) * span;
          return (
            <rect key={i} x={x + 1} y={pad.t + plotH - h} width={Math.max(2, barW - 2)} height={h} rx={2} fill={PALETTE[0]}>
              <title>{`${number(lo, percent)} → ${number(hi, percent)} : ${c}`}</title>
            </rect>
          );
        })}
        {[min, (min + max) / 2, max].map((t, i) => (
          <text
            key={i}
            x={pad.l + (i / 2) * plotW}
            y={H - 8}
            textAnchor={i === 0 ? "start" : i === 2 ? "end" : "middle"}
            fill={CHART_THEME.text}
            fontSize="10"
            fontFamily="monospace"
          >
            {number(t, percent)}
          </text>
        ))}
      </svg>
    </div>
  );
}

export function IndexedLineChart({
  series,
  height = 240,
}: {
  series: { name: string; values: number[]; color?: string }[];
  height?: number;
}) {
  const all = series.flatMap((s) => s.values).filter((v) => Number.isFinite(v));
  const len = Math.max(0, ...series.map((s) => s.values.length));
  if (len < 2 || !all.length) return <p className="helper">Données indisponibles.</p>;

  const W = 760;
  const H = height;
  const pad = { l: 48, r: 16, t: 12, b: 28 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;
  const min = Math.min(...all);
  const max = Math.max(...all);
  const span = max - min || 1;
  const xOf = (i: number) => pad.l + (i / (len - 1)) * plotW;
  const yOf = (v: number) => pad.t + plotH - ((v - min) / span) * plotH;

  return (
    <div className="chart-box" data-chart="line">
      <div className="chart-legend">
        {series.map((s, i) => (
          <span className="legend-item" key={s.name}>
            <span className="legend-dot" style={{ background: s.color ?? PALETTE[i % PALETTE.length] }} />
            {s.name}
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="svg-chart" role="img" aria-label="Quantiles de richesse">
        {[min, (min + max) / 2, max].map((t, i) => (
          <g key={i}>
            <line x1={pad.l} x2={W - pad.r} y1={yOf(t)} y2={yOf(t)} stroke={CHART_THEME.border} />
            <text x={pad.l - 6} y={yOf(t) + 4} textAnchor="end" fill={CHART_THEME.text} fontSize="10" fontFamily="monospace">
              {number(t)}
            </text>
          </g>
        ))}
        {series.map((s, si) => {
          const d = s.values
            .map((v, i) => `${i === 0 ? "M" : "L"}${xOf(i).toFixed(1)},${yOf(v).toFixed(1)}`)
            .join(" ");
          return <path key={s.name} d={d} fill="none" stroke={s.color ?? PALETTE[si % PALETTE.length]} strokeWidth={2} />;
        })}
      </svg>
    </div>
  );
}
