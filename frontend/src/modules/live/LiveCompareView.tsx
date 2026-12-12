import { useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { compareLivePortfolios, type LiveCompareResponse } from "../../api/client";
import { Panel } from "../../ui/Panel";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";
import { PALETTE } from "../../ui/charts";
import { MANAGEMENT_TYPE_LABELS, fmtPct, fmtRatio } from "./model";

export function LiveCompareView({
  portfolioIds,
  onBack,
}: {
  portfolioIds: string[];
  onBack: () => void;
}) {
  const [data, setData] = useState<LiveCompareResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    compareLivePortfolios(portfolioIds, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setData(res);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Erreur de comparaison");
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [portfolioIds]);

  const entries = data?.entries ?? [];

  // Build union of underlying look-through funds for side-by-side allocation matrix.
  const fundMap = new Map<string, string>();
  for (const e of entries) {
    for (const h of e.lookthrough ?? []) {
      if (!fundMap.has(h.series_id)) {
        fundMap.set(h.series_id, h.label);
      }
    }
  }
  const allFundIds = [...fundMap.keys()].sort();

  const chartSeries = entries
    .map((e, idx) => ({
      name: e.portfolio.name,
      color: PALETTE[idx % PALETTE.length],
      points: (e.base_100_series ?? []).map(([d, v]): [string, number] => [d, v]),
    }))
    .filter((s) => s.points.length > 0);

  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="row" style={{ alignItems: "center", gap: 12 }}>
        <button type="button" className="btn ghost" onClick={onBack}>
          <ArrowLeft size={15} /> Gamme
        </button>
        <div>
          <h2 style={{ margin: 0 }}>Comparateur ({portfolioIds.length} stratégies)</h2>
          <div className="muted" style={{ fontSize: 12 }}>
            {data?.common_start && data?.common_end
              ? `Période commune normalisée base 100 : ${data.common_start} → ${data.common_end}`
              : "Courbes normalisées base 100 sur les historiques disponibles"}
          </div>
        </div>
      </div>

      {error && (
        <p role="alert" className="alert error">
          {error}
        </p>
      )}
      {loading && <p className="muted">Calcul de la comparaison…</p>}

      {!loading && entries.length > 0 && (
        <>
          <Panel title="Performance comparée (VL Nette, base 100)">
            {chartSeries.length > 0 ? (
              <TimeSeriesChart series={chartSeries} height={330} referenceLine={100} />
            ) : (
              <p className="muted">Aucune série valorisée disponible pour ces stratégies.</p>
            )}
          </Panel>

          <Panel title="Statistiques comparées (période commune)">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Stratégie</th>
                  <th>Type / Gamme</th>
                  <th className="num">Perf période</th>
                  <th className="num">CAGR</th>
                  <th className="num">Volatilité</th>
                  <th className="num">Sharpe</th>
                  <th className="num">Max DD</th>
                  <th className="num">TER fonds</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((e) => (
                  <tr key={e.portfolio.id}>
                    <td>
                      <strong>{e.portfolio.name}</strong>
                    </td>
                    <td>
                      {MANAGEMENT_TYPE_LABELS[e.portfolio.management_type]}
                      {e.portfolio.lineup ? ` · ${e.portfolio.lineup}` : ""}
                    </td>
                    <td className="num">{fmtPct(e.metrics.returns?.inception)}</td>
                    <td className="num">{fmtPct(e.metrics.cagr)}</td>
                    <td className="num">{fmtPct(e.metrics.volatility, 2, false)}</td>
                    <td className="num">{fmtRatio(e.metrics.sharpe)}</td>
                    <td className="num">{fmtPct(e.metrics.max_drawdown, 2, false)}</td>
                    <td className="num">
                      {e.weighted_ter_bps != null ? `${e.weighted_ter_bps.toFixed(0)} bps` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>

          <Panel title="Allocations comparées (Transparence Look-Through)">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Fonds sous-jacent</th>
                  {entries.map((e) => (
                    <th key={e.portfolio.id} className="num">
                      {e.portfolio.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {allFundIds.map((fid) => (
                  <tr key={fid}>
                    <td>
                      <strong>{fundMap.get(fid)}</strong>
                      <div className="muted" style={{ fontSize: 11 }}>
                        {fid}
                      </div>
                    </td>
                    {entries.map((e) => {
                      const match = (e.lookthrough ?? []).find((h) => h.series_id === fid);
                      return (
                        <td key={e.portfolio.id} className="num">
                          {match ? fmtPct(match.weight, 1, false) : "—"}
                        </td>
                      );
                    })}
                  </tr>
                ))}
                <tr>
                  <td>
                    <em>Trésorerie agrégée</em>
                  </td>
                  {entries.map((e) => (
                    <td key={e.portfolio.id} className="num">
                      {fmtPct(e.lookthrough_cash_weight, 1, false)}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </Panel>
        </>
      )}
    </div>
  );
}
