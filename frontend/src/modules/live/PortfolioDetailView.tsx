import { useState } from "react";
import { ArrowLeft, Plus, RefreshCw, Trash2 } from "lucide-react";
import {
  deleteLivePortfolio,
  rebalanceLivePortfolio,
  refreshLivePortfolios,
  type LiveHoldingTarget,
  type LivePortfolioDetail,
  type LivePortfolioSummary,
} from "../../api/client";
import { KpiStrip } from "../../ui/KpiStrip";
import { Panel } from "../../ui/Panel";
import { SeriesSearch } from "../../ui/SeriesSearch";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";
import { CompositionTab } from "./CompositionTab";
import { SignalsTab } from "./SignalsTab";
import {
  MANAGEMENT_TYPE_LABELS,
  STATUS_BADGE_META,
  fmtNav,
  fmtPct,
  fmtRatio,
  todayIso,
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
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  // Manual live rebalance form state (seeded from current targets)
  const initialTargets: LiveHoldingTarget[] =
    rebalances.length > 0
      ? rebalances[rebalances.length - 1].holdings.map((h) => ({ ...h }))
      : [];
  const [tradeDate, setTradeDate] = useState(todayIso());
  const [rationale, setRationale] = useState("");
  const [holdings, setHoldings] = useState<LiveHoldingTarget[]>(initialTargets);
  const [sleevePick, setSleevePick] = useState("");

  const badge = STATUS_BADGE_META[portfolio.status_badge ?? "unvalued"];
  const totalWeight = holdings.reduce((acc, h) => acc + h.weight, 0);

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

  const addHolding = (id: string, kind: "fund" | "sleeve") => {
    if (!id || holdings.some((h) => h.id === id && h.kind === kind)) return;
    const rem = Math.max(0.05, Math.round(Math.max(0, 1 - totalWeight) * 100) / 100);
    setHoldings((prev) => [...prev, { id, kind, weight: Math.min(1, rem) }]);
  };

  const handleRebalanceSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (tradeDate < todayIso()) {
      setError("Aucun arbitrage rétroactif autorisé : la date doit être >= aujourd'hui.");
      return;
    }
    if (totalWeight > 1.0001) {
      setError("La somme des poids ne peut pas dépasser 100 %.");
      return;
    }
    setBusy(true);
    try {
      await rebalanceLivePortfolio(portfolio.id, {
        trade_date: tradeDate,
        holdings: holdings.filter((h) => h.weight > 0),
        rationale: rationale.trim() || null,
      });
      setRationale("");
      await onReload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors de l'arbitrage");
    } finally {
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
            </div>
          </div>
          <span className={badge.className}>{badge.label}</span>
        </div>

        <div className="row" style={{ gap: 8 }}>
          <button type="button" className="btn secondary" disabled={busy} onClick={handleRefresh}>
            <RefreshCw size={14} /> {busy ? "Calcul…" : "Rafraîchir VL"}
          </button>
          <button type="button" className="btn ghost" disabled={busy} onClick={handleDelete}>
            <Trash2 size={14} /> Supprimer
          </button>
        </div>
      </div>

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
        <div className="stack" style={{ gap: 16 }}>
          <Panel title="Enregistrer un arbitrage live (non rétroactif)">
            <form className="stack" onSubmit={handleRebalanceSubmit} style={{ gap: 12 }}>
              <div className="form-grid">
                <label className="field">
                  <span>Date d&apos;exécution (&gt;= aujourd&apos;hui)</span>
                  <input
                    type="date"
                    min={todayIso()}
                    value={tradeDate}
                    onChange={(e) => setTradeDate(e.target.value)}
                    required
                  />
                </label>
                <label className="field">
                  <span>Motif / Commentaire</span>
                  <input
                    value={rationale}
                    onChange={(e) => setRationale(e.target.value)}
                    placeholder="Ex. Rééquilibrage trimestriel, prise de profits…"
                  />
                </label>
              </div>

              <SeriesSearch
                selected={holdings.filter((h) => h.kind === "fund").map((h) => h.id)}
                onSelect={(id) => addHolding(id, "fund")}
                allowIndexProxy
                idleEmpty
                label="Ajouter un fonds FDE"
                placeholder="Rechercher un fonds FDE à ajouter…"
              />

              {allPortfolios.filter((p) => p.id !== portfolio.id && p.status === "active").length > 0 && (
                <div className="row" style={{ gap: 8 }}>
                  <select
                    value={sleevePick}
                    onChange={(e) => setSleevePick(e.target.value)}
                    style={{ flex: 1 }}
                  >
                    <option value="">Ajouter une poche existante…</option>
                    {allPortfolios
                      .filter((p) => p.id !== portfolio.id && p.status === "active")
                      .map((p) => (
                        <option key={p.id} value={p.id}>
                          [Poche] {p.name}
                        </option>
                      ))}
                  </select>
                  <button
                    type="button"
                    className="btn secondary"
                    disabled={!sleevePick}
                    onClick={() => {
                      addHolding(sleevePick, "sleeve");
                      setSleevePick("");
                    }}
                  >
                    <Plus size={14} /> Ajouter poche
                  </button>
                </div>
              )}

              <table className="data-table">
                <thead>
                  <tr>
                    <th>Ligne</th>
                    <th>Type</th>
                    <th style={{ width: 140 }}>Nouveau poids (%)</th>
                    <th style={{ width: 48 }} />
                  </tr>
                </thead>
                <tbody>
                  {holdings.map((h, i) => (
                    <tr key={`${h.kind}:${h.id}`}>
                      <td>{h.id}</td>
                      <td>{h.kind === "sleeve" ? "Poche interne" : "Fonds FDE"}</td>
                      <td>
                        <input
                          type="number"
                          min={0}
                          max={100}
                          step={0.5}
                          value={Number((h.weight * 100).toFixed(2))}
                          onChange={(e) => {
                            const pct = Number(e.target.value);
                            if (!Number.isFinite(pct)) return;
                            setHoldings((prev) =>
                              prev.map((row, idx) =>
                                idx === i
                                  ? { ...row, weight: Math.max(0, Math.min(1, pct / 100)) }
                                  : row,
                              ),
                            );
                          }}
                        />
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn ghost"
                          onClick={() => setHoldings((prev) => prev.filter((_, idx) => idx !== i))}
                        >
                          <Trash2 size={14} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <div className="row" style={{ justifyContent: "space-between", alignItems: "center" }}>
                <span className="muted" style={{ fontSize: 12 }}>
                  Total investi : <strong>{(totalWeight * 100).toFixed(2)} %</strong> — Cash :{" "}
                  <strong>{(Math.max(0, 1 - totalWeight) * 100).toFixed(2)} %</strong>
                </span>
                <button type="submit" className="btn primary" disabled={busy}>
                  {busy ? "Enregistrement…" : "Valider l'arbitrage live"}
                </button>
              </div>
            </form>
          </Panel>

          <Panel title="Historique des décisions">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Source</th>
                  <th>Statut</th>
                  <th>Composition</th>
                  <th>Motif</th>
                </tr>
              </thead>
              <tbody>
                {[...rebalances].reverse().map((ev) => (
                  <tr key={ev.id}>
                    <td>{ev.trade_date}</td>
                    <td>{ev.source}</td>
                    <td>{ev.status}</td>
                    <td>
                      {ev.holdings
                        .map((h) => `${h.id} (${(h.weight * 100).toFixed(1)}%)`)
                        .join(", ")}
                    </td>
                    <td>{ev.rationale ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        </div>
      )}
    </div>
  );
}
