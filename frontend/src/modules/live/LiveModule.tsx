import { useCallback, useEffect, useMemo, useState } from "react";
import { GitCompareArrows, Plus, RefreshCw } from "lucide-react";
import {
  getLivePortfolio,
  listLivePortfolios,
  refreshLivePortfolios,
  type LivePortfolioDetail,
  type LivePortfolioSummary,
} from "../../api/client";
import type { ModuleProps } from "../../shell/registry";
import { Panel } from "../../ui/Panel";
import { CreatePortfolioModal } from "./CreatePortfolioModal";
import { LiveCompareView } from "./LiveCompareView";
import { PortfolioDetailView } from "./PortfolioDetailView";
import { MANAGEMENT_TYPE_LABELS, STATUS_BADGE_META, fmtNav, fmtPct } from "./model";

export function LiveModule({ id, navigate }: ModuleProps) {
  const selectedId = id || null;
  const [portfolios, setPortfolios] = useState<LivePortfolioSummary[]>([]);
  const [detail, setDetail] = useState<LivePortfolioDetail | null>(null);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [comparing, setComparing] = useState(false);
  const [creating, setCreating] = useState(false);
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [lineupFilter, setLineupFilter] = useState<string>("all");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [refreshNote, setRefreshNote] = useState("");

  const loadList = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const items = await listLivePortfolios();
      setPortfolios(items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de chargement des portefeuilles");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadDetail = useCallback(async (id: string) => {
    setError("");
    try {
      const d = await getLivePortfolio(id);
      setDetail(d);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur de chargement de la fiche");
    }
  }, []);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  useEffect(() => {
    if (selectedId) {
      void loadDetail(selectedId);
    } else {
      setDetail(null);
    }
  }, [selectedId, loadDetail]);

  const lineups = useMemo(() => {
    const set = new Set<string>();
    for (const p of portfolios) {
      if (p.lineup) set.add(p.lineup);
    }
    return [...set].sort();
  }, [portfolios]);

  const filtered = useMemo(
    () =>
      portfolios.filter((p) => {
        if (typeFilter !== "all" && p.management_type !== typeFilter) return false;
        if (lineupFilter !== "all" && (p.lineup ?? "") !== lineupFilter) return false;
        return true;
      }),
    [portfolios, typeFilter, lineupFilter],
  );

  const handleRefreshAll = async () => {
    setRefreshing(true);
    setError("");
    setRefreshNote("");
    try {
      const res = await refreshLivePortfolios();
      const results = res.results ?? [];
      const errs = results.filter((r) => r.error);
      const computed = results.reduce((acc, r) => acc + r.days_computed, 0);
      setRefreshNote(
        errs.length
          ? `${results.length - errs.length}/${results.length} portefeuilles valorisés (${errs[0].name} : ${errs[0].error})`
          : `${results.length} portefeuille(s) à jour (${computed} séance(s) calculée(s)).`,
      );
      await loadList();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors du rafraîchissement des VL");
    } finally {
      setRefreshing(false);
    }
  };

  const toggleCompare = (id: string) => {
    setCompareIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  if (comparing && compareIds.length >= 2) {
    return (
      <div className="page">
        <LiveCompareView portfolioIds={compareIds} onBack={() => setComparing(false)} />
      </div>
    );
  }

  if (selectedId) {
    if (!detail || detail.portfolio.id !== selectedId) {
      return (
        <div className="page stack" style={{ gap: 12 }}>
          {error ? (
            <>
              <p role="alert" className="alert error">
                {error}
              </p>
              <div>
                <button type="button" className="btn secondary" onClick={() => navigate("portefeuilles")}>
                  Retour à la gamme
                </button>
              </div>
            </>
          ) : (
            <p className="muted">Chargement du portefeuille…</p>
          )}
        </div>
      );
    }
    return (
      <div className="page">
        <PortfolioDetailView
          detail={detail}
          allPortfolios={portfolios}
          onBack={() => {
            navigate("portefeuilles");
            void loadList();
          }}
          onReload={async () => {
            await loadDetail(selectedId);
            await loadList();
          }}
          onDeleted={() => {
            setDetail(null);
            navigate("portefeuilles");
            void loadList();
          }}
        />
      </div>
    );
  }

  return (
    <div className="page stack" style={{ gap: 16 }}>
      <div className="row" style={{ justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div>
          <h1 style={{ margin: 0 }}>Portefeuilles Live</h1>
          <p className="muted" style={{ margin: "4px 0 0" }}>
            Suivi quotidien J-1 / J-2, gestion classique, benchmarkée et gammes profilées indépendantes.
          </p>
        </div>
        <div className="row" style={{ gap: 8 }}>
          {compareIds.length >= 2 && (
            <button type="button" className="btn secondary" onClick={() => setComparing(true)}>
              <GitCompareArrows size={14} /> Comparer ({compareIds.length})
            </button>
          )}
          <button
            type="button"
            className="btn secondary"
            disabled={refreshing || !portfolios.length}
            onClick={handleRefreshAll}
          >
            <RefreshCw size={14} /> {refreshing ? "Valorisation…" : "Rafraîchir les VL"}
          </button>
          <button type="button" className="btn primary" onClick={() => setCreating((v) => !v)}>
            <Plus size={14} /> Nouvelle stratégie
          </button>
        </div>
      </div>

      {error && (
        <p role="alert" className="alert error">
          {error}
        </p>
      )}
      {refreshNote && <p className="alert">{refreshNote}</p>}

      {creating && (
        <CreatePortfolioModal
          existingPortfolios={portfolios}
          onCreated={(created) => {
            setCreating(false);
            void loadList();
            setDetail(created);
            navigate(`portefeuilles/${created.portfolio.id}`);
          }}
          onCancel={() => setCreating(false)}
        />
      )}

      <Panel
        title={`Gamme (${filtered.length})`}
        actions={
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
              <option value="all">Tous types</option>
              <option value="classic">Classique</option>
              <option value="benchmarked">Benchmarkée</option>
              <option value="profiled">Profilée</option>
            </select>
            {lineups.length > 0 && (
              <select value={lineupFilter} onChange={(e) => setLineupFilter(e.target.value)}>
                <option value="all">Toutes gammes</option>
                {lineups.map((l) => (
                  <option key={l} value={l}>
                    {l}
                  </option>
                ))}
              </select>
            )}
          </div>
        }
      >
        {loading ? (
          <p className="muted">Chargement des portefeuilles…</p>
        ) : filtered.length === 0 ? (
          <p className="muted">
            Aucune stratégie live enregistrée. Cliquez sur « Nouvelle stratégie » pour lancer votre
            premier portefeuille ou poche.
          </p>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th style={{ width: 32 }} />
                <th>Stratégie</th>
                <th>Type / Gamme</th>
                <th className="num">VL Nette</th>
                <th className="num">1J</th>
                <th className="num">YTD</th>
                <th className="num">Inception</th>
                <th className="num">Vol</th>
                <th className="num">Max DD</th>
                <th>Statut</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((p) => {
                const badge = STATUS_BADGE_META[p.status_badge ?? "unvalued"];
                return (
                  <tr
                    key={p.id}
                    onClick={() => navigate(`portefeuilles/${p.id}`)}
                    style={{ cursor: "pointer" }}
                  >
                    <td onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        aria-label={`Sélectionner ${p.name} pour comparaison`}
                        checked={compareIds.includes(p.id)}
                        onChange={() => toggleCompare(p.id)}
                      />
                    </td>
                    <td>
                      <strong>{p.name}</strong>
                      <div className="muted" style={{ fontSize: 11 }}>
                        {p.holding_count} ligne(s)
                        {p.sleeve_count > 0 ? ` dont ${p.sleeve_count} poche(s)` : ""}
                        {p.last_val_date ? ` · as_of ${p.last_val_date}` : ""}
                      </div>
                    </td>
                    <td>
                      {MANAGEMENT_TYPE_LABELS[p.management_type]}
                      {p.lineup && <div className="muted" style={{ fontSize: 11 }}>{p.lineup}</div>}
                    </td>
                    <td className="num">{fmtNav(p.nav_net)}</td>
                    <td className="num">{fmtPct(p.returns?.d1)}</td>
                    <td className="num">{fmtPct(p.returns?.ytd)}</td>
                    <td className="num">{fmtPct(p.returns?.inception)}</td>
                    <td className="num">{fmtPct(p.volatility, 2, false)}</td>
                    <td className="num">{fmtPct(p.max_drawdown, 2, false)}</td>
                    <td>
                      <span className={badge.className}>{badge.label}</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Panel>
    </div>
  );
}
