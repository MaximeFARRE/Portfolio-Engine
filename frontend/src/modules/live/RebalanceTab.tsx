import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import {
  rebalanceLivePortfolio,
  type LiveHoldingTarget,
  type LivePortfolioDetail,
  type LivePortfolioSummary,
} from "../../api/client";
import { Panel } from "../../ui/Panel";
import { SeriesSearch } from "../../ui/SeriesSearch";
import { todayIso } from "./model";

export function RebalanceTab({
  portfolioId,
  rebalances,
  allPortfolios,
  onReload,
}: {
  portfolioId: string;
  rebalances: NonNullable<LivePortfolioDetail["rebalances"]>;
  allPortfolios: LivePortfolioSummary[];
  onReload: () => Promise<void>;
}) {
  const initialTargets: LiveHoldingTarget[] =
    rebalances.length > 0
      ? rebalances[rebalances.length - 1].holdings.map((h) => ({ ...h }))
      : [];

  const [tradeDate, setTradeDate] = useState(todayIso());
  const [rationale, setRationale] = useState("");
  const [holdings, setHoldings] = useState<LiveHoldingTarget[]>(initialTargets);
  const [sleevePick, setSleevePick] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const totalWeight = holdings.reduce((acc, h) => acc + h.weight, 0);
  const availableSleeves = allPortfolios.filter(
    (p) => p.id !== portfolioId && p.status === "active",
  );

  const addHolding = (id: string, kind: "fund" | "sleeve") => {
    if (!id || holdings.some((h) => h.id === id && h.kind === kind)) return;
    const rem = Math.max(0.05, Math.round(Math.max(0, 1 - totalWeight) * 100) / 100);
    setHoldings((prev) => [...prev, { id, kind, weight: Math.min(1, rem) }]);
  };

  const handleSubmit = async (e: React.FormEvent) => {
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
      await rebalanceLivePortfolio(portfolioId, {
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

  return (
    <div className="stack" style={{ gap: 16 }}>
      {error && (
        <p role="alert" className="alert error">
          {error}
        </p>
      )}

      <Panel title="Enregistrer un arbitrage live (non rétroactif)">
        <form className="stack" onSubmit={handleSubmit} style={{ gap: 12 }}>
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

          {availableSleeves.length > 0 && (
            <div className="row" style={{ gap: 8 }}>
              <select
                value={sleevePick}
                onChange={(e) => setSleevePick(e.target.value)}
                style={{ flex: 1 }}
              >
                <option value="">Ajouter une poche existante…</option>
                {availableSleeves.map((p) => (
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
  );
}
