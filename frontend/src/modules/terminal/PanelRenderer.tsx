import { Sparkles } from "lucide-react";
import type { TerminalPanel, TerminalPeriod } from "../../api/client";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";
import { PhaseChart } from "./PhaseChart";
import { TerminalBarChart } from "./TerminalBarChart";
import { YieldCurveChart } from "./YieldCurveChart";

const LOCAL_PERIODS: { id: TerminalPeriod; label: string }[] = [
  { id: "3M", label: "3M" },
  { id: "1Y", label: "1A" },
  { id: "3Y", label: "3A" },
  { id: "5Y", label: "5A" },
  { id: "10Y", label: "10A" },
  { id: "MAX", label: "MAX" },
];

function shortDate(iso?: string | null): string {
  if (!iso) return "";
  const [y, m, d] = iso.split("-");
  if (!y || !m) return iso;
  const months = ["jan", "fév", "mar", "avr", "mai", "jun", "jul", "aoû", "sep", "oct", "nov", "déc"];
  const mLabel = months[Number(m) - 1] ?? m;
  return d ? `${Number(d)} ${mLabel} ${y.slice(2)}` : `${mLabel} ${y.slice(2)}`;
}

function heatColor(value: number | null | undefined, scale: "return" | "correlation" = "return"): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "rgba(24, 27, 33, 0.7)";
  if (scale === "correlation") {
    const clamped = Math.max(-1, Math.min(1, value));
    const intensity = Math.min(0.65, 0.08 + Math.abs(clamped) * 0.52);
    return clamped >= 0
      ? `rgba(255, 152, 0, ${intensity.toFixed(2)})`
      : `rgba(77, 163, 255, ${intensity.toFixed(2)})`;
  }
  const clamped = Math.max(-25, Math.min(25, value));
  const intensity = Math.min(0.62, 0.1 + (Math.abs(clamped) / 25) * 0.52);
  return clamped >= 0
    ? `rgba(34, 197, 94, ${intensity.toFixed(2)})`
    : `rgba(255, 77, 79, ${intensity.toFixed(2)})`;
}

function PercentileBar({ value }: { value: number }) {
  const pct = Math.max(0, Math.min(100, value));
  const color = pct >= 75 ? "var(--danger)" : pct <= 25 ? "var(--positive)" : "var(--accent)";
  return (
    <div className="term-pct-wrap" title={`${pct.toFixed(0)}e percentile historique`}>
      <div className="term-pct-track">
        <div className="term-pct-fill" style={{ width: `${pct}%`, background: color }} />
      </div>
      <span className="term-pct-num">{pct.toFixed(0)}e</span>
    </div>
  );
}

function RegimeQuadrant({
  regime,
  onInspect,
}: {
  regime: NonNullable<TerminalPanel["regime"]>;
  onInspect: (id: string) => void;
}) {
  const W = 420;
  const H = 225;
  const PAD = 28;
  const traj = regime.trajectory ?? [];
  const maxAbsX = Math.max(2.5, ...traj.map((p) => Math.abs(p.growth)), Math.abs(regime.growth_value)) * 1.15;
  const maxAbsY = Math.max(2.0, ...traj.map((p) => Math.abs(p.inflation)), Math.abs(regime.inflation_value)) * 1.15;

  const xAt = (v: number) => PAD + ((v + maxAbsX) / (2 * maxAbsX)) * (W - PAD * 2);
  const yAt = (v: number) => PAD + (1 - (v + maxAbsY) / (2 * maxAbsY)) * (H - PAD * 2);
  const cx = xAt(0);
  const cy = yAt(0);

  const quadTone: Record<string, string> = {
    expansion: "var(--positive)",
    reflation: "var(--amber)",
    stagflation: "var(--danger)",
    slowdown: "var(--blue)",
  };

  return (
    <div className="term-regime">
      <div className="term-regime-summary">
        <div>
          <span
            className="term-regime-pill"
            style={{
              borderColor: quadTone[regime.current_quadrant] ?? "var(--accent)",
              color: quadTone[regime.current_quadrant] ?? "var(--accent)",
            }}
          >
            {regime.label}
          </span>
          <p className="term-regime-desc">{regime.description}</p>
        </div>
        <div className="term-regime-coords">
          <div>
            <span className="term-meta">Croissance</span>
            <strong>{regime.growth_value >= 0 ? "+" : ""}{regime.growth_value.toFixed(2)} pp</strong>
          </div>
          <div>
            <span className="term-meta">Inflation</span>
            <strong>{regime.inflation_value >= 0 ? "+" : ""}{regime.inflation_value.toFixed(2)} pp</strong>
          </div>
          {regime.indicator_id && (
            <button type="button" className="term-pill" onClick={() => onInspect(regime.indicator_id!)}>
              Décomposer
            </button>
          )}
        </div>
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="svg-chart" role="img" aria-label="Quadrant régime macroéconomique">
        <rect x={PAD} y={PAD} width={cx - PAD} height={cy - PAD} fill="rgba(255, 77, 79, 0.08)" />
        <rect x={cx} y={PAD} width={W - PAD - cx} height={cy - PAD} fill="rgba(255, 213, 79, 0.08)" />
        <rect x={PAD} y={cy} width={cx - PAD} height={H - PAD - cy} fill="rgba(77, 163, 255, 0.08)" />
        <rect x={cx} y={cy} width={W - PAD - cx} height={H - PAD - cy} fill="rgba(34, 197, 94, 0.08)" />

        <line x1={PAD} x2={W - PAD} y1={cy} y2={cy} stroke="#373e4a" strokeDasharray="3 3" />
        <line x1={cx} x2={cx} y1={PAD} y2={H - PAD} stroke="#373e4a" strokeDasharray="3 3" />

        <text x={PAD + 6} y={PAD + 14} fill="#ff7875" fontSize={10} fontFamily="IBM Plex Mono, monospace">STAGFLATION</text>
        <text x={W - PAD - 6} y={PAD + 14} textAnchor="end" fill="#ffd54f" fontSize={10} fontFamily="IBM Plex Mono, monospace">SURCHAUFFE</text>
        <text x={PAD + 6} y={H - PAD - 6} fill="#4da3ff" fontSize={10} fontFamily="IBM Plex Mono, monospace">RALENTISSEMENT</text>
        <text x={W - PAD - 6} y={H - PAD - 6} textAnchor="end" fill="#22c55e" fontSize={10} fontFamily="IBM Plex Mono, monospace">EXPANSION</text>

        {traj.length > 1 && (
          <path
            d={traj.map((pt, i) => `${i === 0 ? "M" : "L"}${xAt(pt.growth).toFixed(1)},${yAt(pt.inflation).toFixed(1)}`).join(" ")}
            fill="none"
            stroke="#b388ff"
            strokeWidth={1.8}
            strokeOpacity={0.85}
          />
        )}
        {traj.map((pt, i) => {
          const isLast = i === traj.length - 1;
          return (
            <circle
              key={pt.date}
              cx={xAt(pt.growth)}
              cy={yAt(pt.inflation)}
              r={isLast ? 5.5 : 2.3}
              fill={isLast ? "#ff9800" : "#b388ff"}
              stroke={isLast ? "#0a0b0d" : "none"}
              strokeWidth={isLast ? 1.8 : 0}
            />
          );
        })}
      </svg>
      <div className="term-meta" style={{ textAlign: "right" }}>
        Point orange : {shortDate(regime.as_of)} · Trajectoire {traj.length} derniers mois
      </div>
    </div>
  );
}

export function PanelRenderer({
  panel,
  localOverride,
  onSetLocalPeriod,
  onInspect,
}: {
  panel: TerminalPanel;
  localOverride?: TerminalPeriod;
  onSetLocalPeriod: (panelId: string, period: TerminalPeriod | null) => void;
  onInspect: (indicatorId: string) => void;
}) {
  const spanClass = `term-span-${panel.span ?? 12}`;
  const isTimeseries = panel.kind === "timeseries";

  return (
    <section className={`term-card ${spanClass}`} data-panel={panel.id}>
      <header className="term-card-head">
        <div className="term-card-title-wrap">
          <div className="term-meta-row">
            <h3 className="term-card-title">{panel.title}</h3>
            {panel.custom && (
              <span className="term-badge term-badge-custom">
                <Sparkles size={10} /> MAISON
              </span>
            )}
            {panel.currency && <span className="term-badge">{panel.currency}</span>}
          </div>
          {panel.subtitle && <p className="term-card-sub">{panel.subtitle}</p>}
        </div>

        <div className="term-card-actions">
          {isTimeseries && (
            <div className="term-local-periods">
              {LOCAL_PERIODS.map((p) => {
                const active = panel.effective_period === p.id;
                return (
                  <button
                    key={p.id}
                    type="button"
                    className={`term-mini-pill${active ? " is-active" : ""}${localOverride === p.id ? " is-overridden" : ""}`}
                    onClick={() => onSetLocalPeriod(panel.id, localOverride === p.id ? null : p.id)}
                    title={`Période locale ${p.label}`}
                  >
                    {p.label}
                  </button>
                );
              })}
            </div>
          )}
          {panel.indicator_id && (
            <button
              type="button"
              className="term-mini-pill"
              onClick={() => onInspect(panel.indicator_id!)}
            >
              Détails
            </button>
          )}
        </div>
      </header>

      {panel.kind === "kpi_strip" && (
        <div className={`term-kpi-grid${(panel.span ?? 12) <= 6 ? " is-compact" : ""}`}>
          {(panel.kpis ?? []).map((kpi) => {
            const clickable = Boolean(kpi.indicator_id);
            return (
              <button
                key={kpi.id}
                type="button"
                className={`term-kpi${clickable ? " is-clickable" : ""}`}
                onClick={() => kpi.indicator_id && onInspect(kpi.indicator_id)}
                disabled={!clickable}
              >
                <div className="term-kpi-top">
                  <span className="term-kpi-label">{kpi.label}</span>
                  <div className="term-kpi-tags">
                    {kpi.custom && <span className="term-dot-custom" title="Indicateur maison" />}
                    {kpi.currency && <span className="term-ccy">{kpi.currency}</span>}
                  </div>
                </div>
                <div className="term-kpi-val">{kpi.formatted}</div>
                <div className="term-kpi-foot">
                  {kpi.delta_formatted ? (
                    <span className={`term-delta tone-${kpi.delta_tone ?? "neutral"}`}>
                      {kpi.delta_formatted}
                      {kpi.delta_label ? <small> {kpi.delta_label}</small> : null}
                    </span>
                  ) : (
                    <span className="term-meta">—</span>
                  )}
                  <span className="term-meta">
                    {shortDate(kpi.date)}
                    {kpi.frequency ? ` · ${kpi.frequency}` : ""}
                  </span>
                </div>
                {kpi.percentile !== null && kpi.percentile !== undefined && (
                  <PercentileBar value={kpi.percentile} />
                )}
              </button>
            );
          })}
        </div>
      )}

      {panel.kind === "timeseries" && (
        <TimeSeriesChart
          height={250}
          referenceLine={panel.reference_line ?? undefined}
          referenceBands={panel.reference_bands ?? undefined}
          recessionSpans={(panel.recession_spans ?? []).map(([s, e]) => [s, e] as [string, string])}
          suffix={panel.y_suffix ?? undefined}
          series={(panel.series ?? []).map((s) => ({
            name: s.name,
            points: s.points.map(([d, v]) => [d, v] as [string, number]),
            color: s.color ?? undefined,
            dashed: Boolean(s.dashed),
            kind: s.kind ?? "line",
            baselineValue: s.baseline_value ?? undefined,
            invertColors: Boolean(s.invert_colors),
          }))}
        />
      )}

      {panel.kind === "yield_curve" && (
        <YieldCurveChart
          curves={panel.curves ?? []}
          ySuffix={panel.y_suffix ?? "%"}
          xLabel={panel.x_label ?? undefined}
        />
      )}

      {panel.kind === "bar" && panel.bar_chart && (
        <TerminalBarChart data={panel.bar_chart} onInspect={onInspect} />
      )}

      {panel.kind === "phase" && panel.phase && (
        <PhaseChart phase={panel.phase} onInspect={onInspect} />
      )}

      {panel.kind === "table" && (
        <div className="table-wrap">
          <table className="term-table">
            <thead>
              <tr>
                {(panel.table_columns ?? []).map((col) => (
                  <th key={col.key} style={{ textAlign: col.align ?? "right" }}>
                    {col.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(panel.table_rows ?? []).map((row) => (
                <tr
                  key={row.id}
                  className={row.indicator_id ? "is-clickable" : ""}
                  onClick={() => row.indicator_id && onInspect(row.indicator_id)}
                >
                  {(panel.table_columns ?? []).map((col) => {
                    const raw = row.cells[col.key];
                    if (col.kind === "badge") {
                      return (
                        <td key={col.key} style={{ textAlign: col.align ?? "left" }}>
                          {raw ? <span className="term-badge">{String(raw)}</span> : "—"}
                        </td>
                      );
                    }
                    if (col.kind === "percentile" && typeof raw === "number") {
                      return (
                        <td key={col.key} style={{ textAlign: "right" }}>
                          <PercentileBar value={raw} />
                        </td>
                      );
                    }
                    if (col.kind === "delta_percent" && typeof raw === "number") {
                      const tone = raw > 0 ? "positive" : raw < 0 ? "negative" : "neutral";
                      return (
                        <td key={col.key} className={`tone-${tone}`} style={{ textAlign: "right" }}>
                          {raw > 0 ? "+" : ""}
                          {raw.toFixed(2)} %
                        </td>
                      );
                    }
                    if (col.kind === "delta_bps" && typeof raw === "number") {
                      // For spreads, widening (+) is risk-off (red) and tightening (-) is positive (green)
                      const tone = raw > 0 ? "negative" : raw < 0 ? "positive" : "neutral";
                      return (
                        <td key={col.key} className={`tone-${tone}`} style={{ textAlign: "right" }}>
                          {raw > 0 ? "+" : ""}
                          {raw.toFixed(0)} pb
                        </td>
                      );
                    }
                    if (col.kind === "bps" && typeof raw === "number") {
                      return (
                        <td key={col.key} style={{ textAlign: "right" }}>
                          {raw.toFixed(0)} pb
                        </td>
                      );
                    }
                    if (col.kind === "percent" && typeof raw === "number") {
                      return (
                        <td key={col.key} style={{ textAlign: "right" }}>
                          {raw.toFixed(2)} %
                        </td>
                      );
                    }
                    return (
                      <td key={col.key} style={{ textAlign: col.align ?? "right" }}>
                        {raw === null || raw === undefined ? "—" : String(raw)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {panel.kind === "heatmap" && (
        <div className="table-wrap">
          <div
            className="term-heatmap"
            style={{
              gridTemplateColumns:
                panel.heatmap_scale === "correlation"
                  ? `minmax(125px, 1.2fr) repeat(${(panel.heatmap_columns ?? []).length}, minmax(46px, 1fr))`
                  : `minmax(150px, 1.3fr) repeat(${(panel.heatmap_columns ?? []).length}, minmax(74px, 1fr))`,
            }}
          >
            <div className="term-heat-head" style={{ textAlign: "left" }}>
              {panel.heatmap_scale === "correlation" ? "Actif" : "Élément"}
            </div>
            {(panel.heatmap_columns ?? []).map((col) => (
              <div key={col.key} className="term-heat-head">{col.label}</div>
            ))}
            {(panel.heatmap_rows ?? []).map((row) => (
              <div key={row.id} className="term-heat-row">
                <div className="term-heat-label">
                  <span>{row.label}</span>
                  {row.currency && <span className="term-ccy">{row.currency}</span>}
                </div>
                {(panel.heatmap_columns ?? []).map((col) => {
                  const val = row.cells[col.key];
                  const scale = panel.heatmap_scale ?? "return";
                  return (
                    <div
                      key={`${row.id}-${col.key}`}
                      className="term-heat-cell"
                      style={{ background: heatColor(val, scale) }}
                    >
                      {val === null || val === undefined
                        ? "—"
                        : scale === "correlation"
                          ? val.toFixed(2)
                          : `${val > 0 ? "+" : ""}${val.toFixed(1)} %`}
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        </div>
      )}

      {panel.kind === "regime" && panel.regime && (
        <RegimeQuadrant regime={panel.regime} onInspect={onInspect} />
      )}
    </section>
  );
}
