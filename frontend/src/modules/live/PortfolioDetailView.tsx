import { useState } from "react";
import { ArrowLeft, FileDown, RefreshCw, Settings, Trash2 } from "lucide-react";
import {
  deleteLivePortfolio,
  refreshLivePortfolios,
  type LivePortfolioDetail,
  type LivePortfolioSummary,
} from "../../api/client";
import { KpiStrip } from "../../ui/KpiStrip";
import { Panel } from "../../ui/Panel";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";
import { CompositionTab } from "./CompositionTab";
import { PortfolioSettingsModal } from "./PortfolioSettingsModal";
import { RebalanceTab } from "./RebalanceTab";
import { SignalsTab } from "./SignalsTab";
import {
  MANAGEMENT_TYPE_LABELS,
  STATUS_BADGE_META,
  fmtNav,
  fmtPct,
  fmtRatio,
} from "./model";

type SubTab = "factsheet" | "composition" | "signals" | "rebalances";

export function PortfolioDetailView({
  detail,
  allPortfolios,
  onBack,
  onReload,
  onDeleted,
}: {
  detail: LivePortfolioDetail;
  allPortfolios: LivePortfolioSummary[];
  onBack: () => void;
  onReload: () => Promise<void>;
  onDeleted: () => void;
}) {
  const { portfolio, metrics } = detail;
  const valuations = detail.valuations ?? [];
  const rebalances = detail.rebalances ?? [];
  const benchmarkSeries = detail.benchmark_series ?? [];
  const drawdownSeries = detail.drawdown_series ?? [];
  const currentPositions = detail.current_positions ?? [];
  const calendarReturns = detail.calendar_returns ?? [];

  const [tab, setTab] = useState<SubTab>("factsheet");
  const [editingSettings, setEditingSettings] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const badge = STATUS_BADGE_META[portfolio.status_badge ?? "unvalued"];

  const navSeries = [
    {
      name: "VL Nette",
      color: "#38bdf8",
      points: valuations.map((v): [string, number] => [v.date, v.nav_net]),
    },
    ...(portfolio.management_fee_bps > 0
      ? [
          {
            name: "VL Brute",
            color: "#94a3b8",
            dashed: true,
            points: valuations.map((v): [string, number] => [v.date, v.nav_gross]),
          },
        ]
      : []),
    ...(benchmarkSeries.length > 0
      ? [
          {
            name: portfolio.benchmark_id ?? "Benchmark",
            color: "#f59e0b",
            dashed: true,
            points: benchmarkSeries.map(([d, v]): [string, number] => [d, v]),
          },
        ]
      : []),
  ];

  const handleRefresh = async () => {
    setBusy(true);
    setError("");
    try {
      await refreshLivePortfolios([portfolio.id]);
      await onReload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de valorisation");
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm(`Supprimer définitivement la stratégie « ${portfolio.name} » ?`)) return;
    setBusy(true);
    setError("");
    try {
      await deleteLivePortfolio(portfolio.id);
      onDeleted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Suppression impossible");
      setBusy(false);
    }
  };

  const kpis = [
    { label: `VL Nette (${portfolio.last_val_date ?? "—"})`, value: fmtNav(portfolio.nav_net) },
    { label: "Perf 1J", value: fmtPct(metrics.returns?.d1) },
    { label: "MTD", value: fmtPct(metrics.returns?.mtd) },
    { label: "YTD", value: fmtPct(metrics.returns?.ytd) },
    { label: "Inception (Nette)", value: fmtPct(metrics.returns?.inception) },
    { label: "Volatilité ann.", value: fmtPct(metrics.volatility, 2, false) },
    { label: "Sharpe", value: fmtRatio(metrics.sharpe) },
    { label: "Max Drawdown", value: fmtPct(metrics.max_drawdown, 2, false) },
    ...(portfolio.benchmark_id
      ? [
          { label: "Excès vs Bench", value: fmtPct(metrics.excess_return) },
          { label: "Tracking Error", value: fmtPct(metrics.tracking_error, 2, false) },
          { label: "Info Ratio", value: fmtRatio(metrics.information_ratio) },
          { label: "Up / Down Capture", value: `${fmtPct(metrics.up_capture, 0, false)} / ${fmtPct(metrics.down_capture, 0, false)}` },
        ]
      : []),
  ];

  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="row" style={{ justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div className="row" style={{ alignItems: "center", gap: 10 }}>
          <button type="button" className="btn ghost" onClick={onBack}>
            <ArrowLeft size={15} /> Gamme
          </button>
          <div>
            <h2 style={{ margin: 0 }}>{portfolio.name}</h2>
            <div className="muted" style={{ fontSize: 12 }}>
              {MANAGEMENT_TYPE_LABELS[portfolio.management_type]}
              {portfolio.lineup ? ` · ${portfolio.lineup}` : ""}
              {portfolio.profile_label ? ` · ${portfolio.profile_label}` : ""}
              {` · Lancement ${portfolio.inception_date} · ${portfolio.currency}`}
              {portfolio.management_fee_bps > 0 ? ` · Frais ${portfolio.management_fee_bps} bps/an` : ""}
              {portfolio.source_experiment_id ? (
                <>
                  {" · "}
                  <a href={`#experiences/${portfolio.source_experiment_id}`}>
                    Lab {portfolio.source_experiment_id}
                  </a>
                </>
              ) : null}
            </div>
          </div>
          <span className={badge.className}>{badge.label}</span>
        </div>

        <div className="row" style={{ gap: 8 }}>
          <a
            className="btn ghost"
            href={`/api/v1/live/portfolios/${encodeURIComponent(portfolio.id)}/factsheet.pdf`}
            target="_blank"
            rel="noopener noreferrer"
          >
            <FileDown size={14} /> PDF
          </a>
          <button
            type="button"
            className="btn ghost"
            disabled={busy}
            onClick={() => setEditingSettings((v) => !v)}
          >
            <Settings size={14} /> Paramètres
          </button>
          <button type="button" className="btn secondary" disabled={busy} onClick={handleRefresh}>
            <RefreshCw size={14} /> {busy ? "Calcul…" : "Rafraîchir VL"}
          </button>
          <button type="button" className="btn ghost" disabled={busy} onClick={handleDelete}>
            <Trash2 size={14} /> Supprimer
          </button>
        </div>
      </div>

      {editingSettings && (
        <PortfolioSettingsModal
          detail={detail}
          onSaved={onReload}
          onClose={() => setEditingSettings(false)}
        />
      )}

      {error && (
        <p role="alert" className="alert error">
          {error}
        </p>
      )}

      <div className="tabs">
        <button
          type="button"
          className={`tab ${tab === "factsheet" ? "active" : ""}`}
          onClick={() => setTab("factsheet")}
        >
          Factsheet &amp; Risque
        </button>
        <button
          type="button"
          className={`tab ${tab === "composition" ? "active" : ""}`}
          onClick={() => setTab("composition")}
        >
          Composition &amp; Fonds
        </button>
        <button
          type="button"
          className={`tab ${tab === "signals" ? "active" : ""}`}
          onClick={() => setTab("signals")}
        >
          Signaux &amp; Indicateurs
        </button>
        <button
          type="button"
          className={`tab ${tab === "rebalances" ? "active" : ""}`}
          onClick={() => setTab("rebalances")}
        >
          Arbitrages &amp; Journal ({rebalances.length})
        </button>
      </div>

      {tab === "composition" && <CompositionTab portfolioId={portfolio.id} />}
      {tab === "signals" && (
        <SignalsTab portfolioId={portfolio.id} onPortfolioChanged={onReload} />
      )}

      {tab === "factsheet" && (
        <div className="stack" style={{ gap: 16 }}>
          <KpiStrip items={kpis} />

          <Panel title="Évolution de la VL">
            {navSeries[0].points.length > 0 ? (
              <TimeSeriesChart series={navSeries} height={320} />
            ) : (
              <p className="muted">Aucune valorisation disponible pour cette période.</p>
            )}
          </Panel>

          {drawdownSeries.length > 1 && (
            <Panel title="Drawdown (VL Nette)">
              <TimeSeriesChart
                series={[
                  {
                    name: "Drawdown",
                    color: "#f87171",
                    points: drawdownSeries.map(([d, v]): [string, number] => [d, v * 100]),
                  },
                ]}
                height={180}
                suffix=" %"
              />
            </Panel>
          )}

          <Panel
            title={`Positions actuelles (${portfolio.last_val_date ?? "—"}) — Cash : ${fmtPct(detail.cash_weight, 2, false)}`}
          >
            {currentPositions.length > 0 ? (
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Ligne</th>
                    <th>Type</th>
                    <th className="num">Poids réel</th>
                    <th className="num">Cible</th>
                    <th className="num">Drift</th>
                    <th className="num">Cours / VL</th>
                    <th>Date cours (as_of)</th>
                  </tr>
                </thead>
                <tbody>
                  {currentPositions.map((pos) => (
                    <tr key={`${pos.kind}:${pos.id}`}>
                      <td>
                        <strong>{pos.label}</strong>
                        <div className="muted" style={{ fontSize: 11 }}>
                          {pos.id}
                        </div>
                      </td>
                      <td>{pos.kind === "sleeve" ? "Poche interne" : "Fonds FDE"}</td>
                      <td className="num">{fmtPct(pos.weight, 2, false)}</td>
                      <td className="num">{fmtPct(pos.target_weight, 2, false)}</td>
                      <td className="num">{fmtPct(pos.drift, 2, true)}</td>
                      <td className="num">{pos.price.toFixed(4)}</td>
                      <td>
                        {pos.price_date}
                        {pos.staleness_days > 0 && (
                          <span className="muted"> (J-{pos.staleness_days})</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="muted">Aucune position valorisée.</p>
            )}
          </Panel>

          {calendarReturns.length > 0 && (
            <Panel title="Performances calendaires">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Année</th>
                    <th className="num">VL Nette</th>
                    <th className="num">VL Brute</th>
                    {portfolio.benchmark_id && <th className="num">Benchmark</th>}
                  </tr>
                </thead>
                <tbody>
                  {calendarReturns.map((row) => (
                    <tr key={row.year}>
                      <td>{row.year}</td>
                      <td className="num">{fmtPct(row.net_return)}</td>
                      <td className="num">{fmtPct(row.gross_return)}</td>
                      {portfolio.benchmark_id && <td className="num">{fmtPct(row.benchmark_return)}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>
          )}
        </div>
      )}

      {tab === "rebalances" && (
        <RebalanceTab
          portfolioId={portfolio.id}
          rebalances={rebalances}
          allPortfolios={allPortfolios}
          onReload={onReload}
        />
      )}
    </div>
  );
}
