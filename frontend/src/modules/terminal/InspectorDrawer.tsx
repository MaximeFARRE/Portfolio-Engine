import { useEffect, useState } from "react";
import { AlertTriangle, Sparkles, X } from "lucide-react";
import {
  getTerminalIndicator,
  type IndicatorDetail,
  type TerminalPeriod,
} from "../../api/client";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";

const DETAIL_PERIODS: { id: TerminalPeriod; label: string }[] = [
  { id: "1Y", label: "1A" },
  { id: "3Y", label: "3A" },
  { id: "5Y", label: "5A" },
  { id: "10Y", label: "10A" },
  { id: "20Y", label: "20A" },
  { id: "MAX", label: "MAX" },
];

export function InspectorDrawer({
  indicatorId,
  onClose,
}: {
  indicatorId: string | null;
  onClose: () => void;
}) {
  const [period, setPeriod] = useState<TerminalPeriod>("MAX");
  const [detail, setDetail] = useState<IndicatorDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPeriod("MAX");
  }, [indicatorId]);

  useEffect(() => {
    if (!indicatorId) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    getTerminalIndicator(indicatorId, period, controller.signal)
      .then((res) => {
        setDetail(res);
        setLoading(false);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : "Erreur de chargement");
        setLoading(false);
      });
    return () => controller.abort();
  }, [indicatorId, period]);

  useEffect(() => {
    if (!indicatorId) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [indicatorId, onClose]);

  if (!indicatorId) return null;

  const stats = detail?.stats ?? {};
  const pct = typeof stats.percentile === "number" ? stats.percentile : null;

  return (
    <div className="term-overlay" onClick={onClose} role="dialog" aria-modal="true" aria-label="Inspecteur d'indicateur">
      <aside className="term-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="term-drawer-head">
          <div>
            <div className="term-meta-row">
              <span className="term-cat">{detail?.category ?? "Indicateur"}</span>
              {detail?.custom && (
                <span className="term-badge term-badge-custom">
                  <Sparkles size={10} /> MAISON
                </span>
              )}
              {detail?.currency && <span className="term-badge">{detail.currency}</span>}
              {detail?.frequency && <span className="term-badge">{detail.frequency}</span>}
            </div>
            <h3>{detail?.name ?? indicatorId}</h3>
          </div>
          <button type="button" className="term-icon-btn" onClick={onClose} aria-label="Fermer l'inspecteur">
            <X size={16} />
          </button>
        </div>

        {loading && !detail && <p className="helper">Chargement de l'historique complet…</p>}
        {error && <div className="error-box">{error}</div>}

        {detail && (
          <div className="term-drawer-body">
            <div className="term-drawer-hero">
              <div>
                <div className="term-drawer-val">{detail.last_formatted}</div>
                <div className="term-meta">
                  Dernière obs. {detail.last_date ?? "—"} · {detail.provider ?? "FDE"}
                </div>
              </div>
              <div className="term-period-pills">
                {DETAIL_PERIODS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    className={`term-pill${period === p.id ? " is-active" : ""}`}
                    onClick={() => setPeriod(p.id)}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            <TimeSeriesChart
              height={240}
              suffix={detail.y_suffix ?? undefined}
              series={[
                {
                  name: detail.name,
                  points: (detail.points ?? []).map(([d, v]) => [d, v] as [string, number]),
                  color: detail.custom ? "#b388ff" : "#ff9800",
                },
              ]}
            />

            <div className="term-stat-grid">
              <div className="term-stat">
                <span>Min</span>
                <strong>{stats.min !== null && stats.min !== undefined ? stats.min.toFixed(2) : "—"}</strong>
              </div>
              <div className="term-stat">
                <span>Médiane</span>
                <strong>{stats.median !== null && stats.median !== undefined ? stats.median.toFixed(2) : "—"}</strong>
              </div>
              <div className="term-stat">
                <span>Max</span>
                <strong>{stats.max !== null && stats.max !== undefined ? stats.max.toFixed(2) : "—"}</strong>
              </div>
              <div className="term-stat">
                <span>Percentile</span>
                <strong>{pct !== null ? `${pct.toFixed(0)}e` : "—"}</strong>
              </div>
              <div className="term-stat">
                <span>Z-Score</span>
                <strong>{stats.zscore !== null && stats.zscore !== undefined ? `${stats.zscore >= 0 ? "+" : ""}${stats.zscore.toFixed(2)}σ` : "—"}</strong>
              </div>
            </div>

            <div className="term-info-grid">
              <div className="term-info-box">
                <div className="term-info-label">DÉFINITION</div>
                <p>{detail.definition}</p>
              </div>
              <div className="term-info-box">
                <div className="term-info-label">INTERPRÉTATION</div>
                <p>{detail.interpretation}</p>
              </div>
            </div>

            {detail.components && detail.components.length > 0 && (
              <div className="term-info-box">
                <div className="term-info-label">COMPOSITION TRANSPARENTE ({detail.components.length} SOUS-INDICATEURS)</div>
                <table className="term-table">
                  <thead>
                    <tr>
                      <th style={{ textAlign: "left" }}>Composant</th>
                      <th>Valeur</th>
                      <th>Percentile</th>
                      <th>Poids</th>
                      <th>Date</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.components.map((c) => (
                      <tr key={c.id}>
                        <td style={{ textAlign: "left" }}>
                          <div>{c.label}</div>
                          <div className="term-meta">{c.series_id}</div>
                        </td>
                        <td>{c.formatted}</td>
                        <td>{c.percentile !== null && c.percentile !== undefined ? `${c.percentile.toFixed(0)}e` : "—"}</td>
                        <td>{c.weight !== null && c.weight !== undefined ? `${c.weight.toFixed(0)} %` : "—"}</td>
                        <td className="term-meta">{c.date ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <div className="term-info-box">
              <div className="term-info-label">PROVENANCE FINANCIAL DATA ENGINE</div>
              <div className="term-meta">
                Séries sources : {(detail.source_series ?? []).join(", ") || "—"}
              </div>
              {detail.health_warnings && detail.health_warnings.length > 0 && (
                <div className="term-health-warn">
                  <AlertTriangle size={13} />
                  <span>{detail.health_warnings.join(" · ")}</span>
                </div>
              )}
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}
