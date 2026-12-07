import { useCallback, useEffect, useState } from "react";
import { Check, Play, Plus, X } from "lucide-react";
import {
  decideLiveProposal,
  evaluateLivePortfolioSignals,
  getLivePortfolioSignals,
  getTerminalCatalog,
  updateLivePortfolio,
  type CatalogIndicator,
  type LivePortfolioSignals,
  type TerminalPeriod,
} from "../../api/client";
import { Panel } from "../../ui/Panel";
import { InspectorDrawer } from "../terminal/InspectorDrawer";
import { PanelRenderer } from "../terminal/PanelRenderer";
import { todayIso } from "./model";

export function SignalsTab({
  portfolioId,
  onPortfolioChanged,
}: {
  portfolioId: string;
  onPortfolioChanged: () => Promise<void>;
}) {
  const [data, setData] = useState<LivePortfolioSignals | null>(null);
  const [catalog, setCatalog] = useState<CatalogIndicator[]>([]);
  const [period, setPeriod] = useState<TerminalPeriod>("1Y");
  const [indicatorPick, setIndicatorPick] = useState("");
  const [inspectId, setInspectId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await getLivePortfolioSignals(portfolioId, period);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de chargement des signaux");
    } finally {
      setLoading(false);
    }
  }, [portfolioId, period]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const controller = new AbortController();
    getTerminalCatalog(controller.signal)
      .then((c) => {
        if (!controller.signal.aborted) setCatalog(c.indicators ?? []);
      })
      .catch(() => {
        /* Catalog is advisory for picking indicators. */
      });
    return () => controller.abort();
  }, []);

  const handleRuleChange = async (ruleId: string) => {
    setBusy(true);
    setError("");
    try {
      await updateLivePortfolio(portfolioId, { signal_rule_id: ruleId || null });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de mise à jour de la règle");
    } finally {
      setBusy(false);
    }
  };

  const handleAddIndicator = async () => {
    if (!indicatorPick || !data) return;
    const current = data.indicator_ids ?? [];
    if (current.includes(indicatorPick)) return;
    setBusy(true);
    setError("");
    try {
      await updateLivePortfolio(portfolioId, { indicator_ids: [...current, indicatorPick] });
      setIndicatorPick("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossible d'ajouter l'indicateur");
    } finally {
      setBusy(false);
    }
  };

  const handleRemoveIndicator = async (indId: string) => {
    if (!data) return;
    const next = (data.indicator_ids ?? []).filter((id) => id !== indId);
    setBusy(true);
    setError("");
    try {
      await updateLivePortfolio(portfolioId, { indicator_ids: next });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossible de retirer l'indicateur");
    } finally {
      setBusy(false);
    }
  };

  const handleEvaluate = async () => {
    setBusy(true);
    setError("");
    try {
      const res = await evaluateLivePortfolioSignals(portfolioId, {
        create_proposal: true,
        trade_date: todayIso(),
        period,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur d'évaluation du signal");
    } finally {
      setBusy(false);
    }
  };

  const handleDecision = async (eventId: string, action: "approve" | "reject") => {
    setBusy(true);
    setError("");
    try {
      await decideLiveProposal(portfolioId, eventId, {
        action,
        trade_date: action === "approve" ? todayIso() : undefined,
      });
      await load();
      if (action === "approve") {
        await onPortfolioChanged();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors de la validation");
    } finally {
      setBusy(false);
    }
  };

  if (loading && !data) {
    return <p className="muted">Chargement des signaux et indicateurs…</p>;
  }
  if (!data) {
    return error ? (
      <p role="alert" className="alert error">
        {error}
      </p>
    ) : null;
  }

  const rules = data.available_rules ?? [];
  const linkedIds = data.indicator_ids ?? [];
  const proposals = data.pending_proposals ?? [];
  const panels = data.panels ?? [];

  return (
    <div className="stack" style={{ gap: 16 }}>
      {error && (
        <p role="alert" className="alert error">
          {error}
        </p>
      )}

      <Panel
        title="Pilotage & Indicateurs rattachés"
        actions={
          <div className="row" style={{ gap: 8 }}>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value as TerminalPeriod)}
              aria-label="Période des indicateurs"
            >
              <option value="3M">3M</option>
              <option value="6M">6M</option>
              <option value="1Y">1A</option>
              <option value="3Y">3A</option>
              <option value="5Y">5A</option>
              <option value="MAX">MAX</option>
            </select>
            {data.signal_rule_id && (
              <button
                type="button"
                className="btn primary"
                disabled={busy}
                onClick={() => void handleEvaluate()}
              >
                <Play size={14} /> Évaluer &amp; Proposer
              </button>
            )}
          </div>
        }
      >
        <div className="stack" style={{ gap: 12 }}>
          <div className="form-grid">
            <label className="field">
              <span>Règle de signal Python</span>
              <select
                value={data.signal_rule_id ?? ""}
                disabled={busy}
                onChange={(e) => void handleRuleChange(e.target.value)}
              >
                <option value="">Aucune règle (suivi manuel / indicateurs seuls)</option>
                {rules.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
            </label>

            <div className="field">
              <span>Rattacher un indicateur du Terminal</span>
              <div className="row" style={{ gap: 6 }}>
                <select
                  value={indicatorPick}
                  onChange={(e) => setIndicatorPick(e.target.value)}
                  style={{ flex: 1 }}
                >
                  <option value="">Choisir un indicateur…</option>
                  {catalog
                    .filter((ind) => !linkedIds.includes(ind.id))
                    .map((ind) => (
                      <option key={ind.id} value={ind.id}>
                        {ind.name} ({ind.category})
                      </option>
                    ))}
                </select>
                <button
                  type="button"
                  className="btn secondary"
                  disabled={!indicatorPick || busy}
                  onClick={() => void handleAddIndicator()}
                >
                  <Plus size={14} /> Lier
                </button>
              </div>
            </div>
          </div>

          {linkedIds.length > 0 && (
            <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
              {linkedIds.map((id) => {
                const name = catalog.find((c) => c.id === id)?.name ?? id;
                return (
                  <span key={id} className="badge" style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                    {name}
                    <button
                      type="button"
                      className="btn ghost"
                      style={{ padding: 0, minHeight: 0 }}
                      onClick={() => void handleRemoveIndicator(id)}
                      aria-label={`Retirer ${name}`}
                    >
                      <X size={12} />
                    </button>
                  </span>
                );
              })}
            </div>
          )}

          {data.evaluation && (
            <div className="alert">
              <strong>{data.evaluation.status_badge}</strong> — {data.evaluation.summary}
            </div>
          )}
        </div>
      </Panel>

      {proposals.length > 0 && (
        <Panel title={`Propositions de rebalancement en attente (${proposals.length})`}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Date cible</th>
                <th>Poids proposés</th>
                <th>Motif</th>
                <th style={{ width: 210 }}>Décision live</th>
              </tr>
            </thead>
            <tbody>
              {proposals.map((prop) => (
                <tr key={prop.id}>
                  <td>{prop.trade_date}</td>
                  <td>
                    {prop.holdings
                      .map((h) => `${h.id} (${(h.weight * 100).toFixed(1)}%)`)
                      .join(", ")}
                  </td>
                  <td>{prop.rationale ?? "—"}</td>
                  <td>
                    <div className="row" style={{ gap: 6 }}>
                      <button
                        type="button"
                        className="btn primary"
                        disabled={busy}
                        onClick={() => void handleDecision(prop.id, "approve")}
                      >
                        <Check size={13} /> Approuver
                      </button>
                      <button
                        type="button"
                        className="btn ghost"
                        disabled={busy}
                        onClick={() => void handleDecision(prop.id, "reject")}
                      >
                        <X size={13} /> Rejeter
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}

      {panels.length > 0 ? (
        <div className="term-grid">
          {panels.map((panel) => (
            <PanelRenderer
              key={panel.id}
              panel={panel}
              onSetLocalPeriod={(_pid, next) => {
                if (next) setPeriod(next);
              }}
              onInspect={(id) => setInspectId(id)}
            />
          ))}
        </div>
      ) : (
        <Panel title="Panneaux de signaux & indicateurs">
          <p className="muted">
            Aucun panneau actif. Rattachez des indicateurs du Terminal ou une règle Python ci-dessus
            pour suivre les signaux propres à cette stratégie.
          </p>
        </Panel>
      )}

      {inspectId && (
        <InspectorDrawer indicatorId={inspectId} onClose={() => setInspectId(null)} />
      )}
    </div>
  );
}
