import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Briefcase,
  ChevronRight,
  Copy,
  Database,
  FlaskConical,
  Layers3,
  Play,
  RefreshCw,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import {
  getExperiment,
  listExperiments,
  promoteExperimentToLive,
  runSavedStrategy,
  type Experiment,
} from "../../api/client";
import type { ModuleProps } from "../../shell/registry";
import { navigate as go } from "../../shell/router";
import { formatDate, number, object } from "../../ui/data";
import { DownloadExperiment } from "../../ui/DownloadExperiment";
import { useAsync } from "../../ui/useAsync";
import { AnalyticsView } from "./AnalyticsView";
import { BenchmarkComparison } from "./BenchmarkComparison";
import { RobustnessTab } from "./RobustnessTab";

type StrategyTab = "performance" | "benchmark" | "robustness";

function strategySummary(item: Experiment) {
  const strategy = object(item.config);
  const backtest = object(object(item.result).backtest_config);
  const weights = object(backtest.initial_weights);
  const allocation = Object.entries(weights)
    .map(([asset, weight]) =>
      `${typeof weight === "number" ? `${(weight * 100).toLocaleString("fr-FR")} % ` : ""}${asset}`,
    )
    .join(" · ");
  const params = Object.entries(object(strategy.params))
    .map(([key, value]) => `${key} : ${String(value)}`)
    .join(" · ");
  const weightLabel = strategy.name === "fixed_allocation" ? "Allocation cible" : "Poids initiaux";
  return [
    typeof strategy.name === "string" ? strategy.name : "",
    allocation ? `${weightLabel} : ${allocation}` : "",
    params,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function LabModule({ id, navigate }: ModuleProps) {
  const [libraryOpen, setLibraryOpen] = useState(true);
  const [libraryKind, setLibraryKind] = useState<"backtest" | "strategy">(id ? "backtest" : "strategy");
  const [strategyTab, setStrategyTab] = useState<StrategyTab>("performance");
  const [strategyBacktests, setStrategyBacktests] = useState<Record<string, Experiment>>({});
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(id);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [refresh, setRefresh] = useState(0);
  const [detail, setDetail] = useState<Experiment | null>(null);
  const [detailStatus, setDetailStatus] = useState<"idle" | "loading" | "ok" | "error">("idle");
  const cache = useRef(new Map<string, Experiment>());

  useEffect(() => {
    if (id && id !== selected) setSelected(id);
  }, [id, selected]);

  const listState = useAsync(
    (signal) => listExperiments(libraryKind === "strategy" ? "" : query, libraryKind, signal),
    [query, libraryKind, refresh],
    { debounceMs: query ? 200 : 0 },
  );
  const items = (listState.data ?? []).filter(
    (item) =>
      libraryKind !== "strategy" ||
      `${item.name} ${strategySummary(item)}`.toLocaleLowerCase().includes(query.toLocaleLowerCase().trim()),
  );
  const firstId = items[0]?.id;

  useEffect(() => {
    if (!selected && firstId) setSelected(firstId);
  }, [firstId, selected]);

  useEffect(() => {
    if (!selected) {
      setDetail(null);
      setDetailStatus("idle");
      return;
    }
    const cached = cache.current.get(selected);
    if (cached) {
      setDetail(cached);
      setDetailStatus("ok");
      return;
    }
    const controller = new AbortController();
    setDetail(null);
    setDetailStatus("loading");
    getExperiment(selected, controller.signal)
      .then((rec) => {
        if (!controller.signal.aborted) {
          cache.current.set(rec.id, rec);
          setDetail(rec);
          setDetailStatus("ok");
          if (rec.kind === "strategy" || rec.kind === "backtest") {
            setLibraryKind(rec.kind);
          }
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setDetailStatus("error");
      });
    return () => controller.abort();
  }, [selected, refresh]);

  const metadata = object(object(detail?.result).metadata);
  const savedBacktestConfig = object(object(detail?.result).backtest_config);
  const savedWeights = Object.entries(object(savedBacktestConfig.initial_weights)).filter(
    ([, w]) => typeof w === "number",
  ) as [string, number][];
  const latestBacktest = detail ? strategyBacktests[detail.id] : undefined;

  const launchBacktest = () => {
    if (!detail) return;
    setRunning(true);
    setRunError("");
    void runSavedStrategy(detail.id)
      .then((record) => {
        cache.current.set(record.id, record);
        setStrategyBacktests((prev) => ({ ...prev, [detail.id]: record }));
        setStrategyTab("performance");
      })
      .catch((err: unknown) => setRunError(err instanceof Error ? err.message : "Erreur de backtest"))
      .finally(() => setRunning(false));
  };

  const promoteToLive = () => {
    if (!detail) return;
    setRunning(true);
    setRunError("");
    void promoteExperimentToLive({
      experiment_id: detail.id,
      name: detail.name || undefined,
      management_type: "classic",
      management_fee_bps: 0,
      transaction_fee_bps: 0,
    })
      .then((res) => navigate(`portefeuilles/${res.portfolio_id}`))
      .catch((err: unknown) =>
        setRunError(err instanceof Error ? err.message : "Promotion Live impossible"),
      )
      .finally(() => setRunning(false));
  };

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <span className="kicker">STRATEGY LAB · BIBLIOTHÈQUE</span>
          <h1>Strategy Lab</h1>
          <p>Consultez vos stratégies enregistrées, comparez-les à un benchmark et inspectez leur robustesse.</p>
        </div>
        <div className="row">
          <button type="button" className="btn" onClick={() => navigate("optimizer")}>
            <SlidersHorizontal size={15} /> Créer dans Strategy Optimizer
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => {
              cache.current.clear();
              setRefresh((n) => n + 1);
            }}
          >
            <RefreshCw size={15} /> Actualiser
          </button>
        </div>
      </div>

      <div className={`workspace ${libraryOpen ? "" : "collapsed"}`}>
        {libraryOpen ? (
          <section className="panel">
            <div className="panel-head">
              <div>
                <span className="kicker">BIBLIOTHÈQUE</span>
                <h2>
                  {libraryKind === "strategy" ? "Stratégies" : "Backtests"}{" "}
                  <span className="badge">{items.length}</span>
                </h2>
              </div>
              <button
                type="button"
                className="btn btn-ghost"
                aria-label="Replier la bibliothèque"
                onClick={() => setLibraryOpen(false)}
              >
                <Database size={16} />
              </button>
            </div>

            <label className="search-box">
              <span className="sr-only">Rechercher</span>
              <Search size={15} />
              <input
                placeholder="Rechercher une stratégie…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>

            <div className="tabs">
              <button
                type="button"
                className={libraryKind === "strategy" ? "active" : ""}
                onClick={() => {
                  setLibraryKind("strategy");
                  setSelected("");
                  go("experiences", true);
                }}
              >
                Stratégies
              </button>
              <button
                type="button"
                className={libraryKind === "backtest" ? "active" : ""}
                onClick={() => {
                  setLibraryKind("backtest");
                  setSelected("");
                  go("experiences", true);
                }}
              >
                Backtests
              </button>
            </div>

            <div className="exp-list">
              {items.map((item) => (
                <div className="exp-row" key={item.id}>
                  {libraryKind === "backtest" && (
                    <input
                      type="checkbox"
                      aria-label={`Comparer ${item.name}`}
                      checked={selected === item.id || compareIds.includes(item.id)}
                      disabled={
                        selected === item.id ||
                        (!compareIds.includes(item.id) &&
                          compareIds.filter((x) => x !== selected).length >= 11)
                      }
                      onChange={(e) =>
                        setCompareIds((prev) =>
                          e.target.checked ? [...prev, item.id] : prev.filter((x) => x !== item.id),
                        )
                      }
                    />
                  )}
                  <button
                    type="button"
                    className={`exp-item ${selected === item.id ? "selected" : ""}`}
                    onClick={() => {
                      if (selected === item.id) return;
                      setSelected(item.id);
                      setRunError("");
                      go(`experiences/${item.id}`, true);
                    }}
                  >
                    <span style={{ minWidth: 0 }}>
                      <strong>{item.name}</strong>
                      <small>
                        {libraryKind === "strategy" ? strategySummary(item) : formatDate(item.created_at)}
                      </small>
                    </span>
                    <ChevronRight size={14} />
                  </button>
                </div>
              ))}
              {listState.status === "ok" && !items.length && (
                <p className="helper">
                  {query ? "Aucun résultat pour cette recherche." : "Aucune stratégie enregistrée."}
                </p>
              )}
            </div>
            <p className="helper">
              Jusqu’à 100 résultats
              {libraryKind === "strategy" ? " · Lecture seule." : " · Cochez pour comparer."}
            </p>
          </section>
        ) : (
          <div>
            <button type="button" className="btn" onClick={() => setLibraryOpen(true)}>
              <Layers3 size={15} /> Bibliothèque
            </button>
          </div>
        )}

        <div className="stack">
          {listState.status === "error" ? (
            <section className="panel empty">
              <AlertTriangle size={24} />
              <h2>Connexion impossible</h2>
              <p>Vérifiez que l’API locale est démarrée sur le port 8000, puis actualisez.</p>
            </section>
          ) : listState.status === "loading" && !items.length ? (
            <section className="panel empty">
              <p>Chargement des stratégies…</p>
            </section>
          ) : !selected ? (
            <section className="panel empty">
              <FlaskConical size={24} />
              <h2>Bibliothèque Strategy Lab</h2>
              <p>Créez une stratégie dans Strategy Optimizer (optimisation auto ou poids cibles) pour l’analyser ici.</p>
              <button type="button" className="btn primary" onClick={() => navigate("optimizer")}>
                <SlidersHorizontal size={15} /> Ouvrir Strategy Optimizer
              </button>
            </section>
          ) : detailStatus === "error" ? (
            <section className="panel empty">
              <AlertTriangle size={24} />
              <h2>Résultat indisponible</h2>
              <p>Impossible de charger cette entrée. Actualisez pour réessayer.</p>
            </section>
          ) : !detail || detailStatus === "loading" ? (
            <section className="panel empty">
              <p>Chargement…</p>
            </section>
          ) : (
            <>
              <section className="panel">
                {runError && (
                  <div className="alert error" role="alert">
                    {runError}
                  </div>
                )}
                <div className="panel-head">
                  <div>
                    <span className="kicker">
                      {detail.kind === "strategy" ? "STRATÉGIE · LECTURE SEULE" : "BACKTEST"} · {detail.id}
                    </span>
                    <h2>{detail.name}</h2>
                    <div className="row" style={{ marginTop: 6 }}>
                      <span className="badge">{detail.kind}</span>
                      <span className="helper">Enregistrée le {formatDate(detail.created_at)}</span>
                      {typeof (metadata.currency ?? savedBacktestConfig.currency) === "string" && (
                        <span className="badge">{String(metadata.currency ?? savedBacktestConfig.currency)}</span>
                      )}
                    </div>
                  </div>
                  <div className="row">
                    {detail.kind === "strategy" && (
                      <button
                        type="button"
                        className="btn"
                        onClick={() => navigate(`optimizer/variant-${detail.id}`)}
                      >
                        <Copy size={14} /> Créer une variante
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn secondary"
                      disabled={running}
                      onClick={promoteToLive}
                    >
                      <Briefcase size={14} /> Promouvoir en Live
                    </button>
                    <DownloadExperiment id={detail.id} />
                  </div>
                </div>

                {detail.kind === "strategy" && (
                  <div className="tabs" role="tablist" aria-label="Analyse de la stratégie">
                    {(
                      [
                        ["performance", "Performance"],
                        ["benchmark", "Benchmark"],
                        ["robustness", "Robustesse & Walk-Forward"],
                      ] as const
                    ).map(([key, label]) => (
                      <button
                        key={key}
                        type="button"
                        role="tab"
                        aria-selected={strategyTab === key}
                        className={strategyTab === key ? "active" : ""}
                        onClick={() => setStrategyTab(key)}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                )}
              </section>

              {detail.kind === "backtest" ? (
                <AnalyticsView key={detail.id} primary={detail} compareIds={compareIds} />
              ) : strategyTab === "performance" ? (
                <div className="stack">
                  <section className="panel">
                    <div className="panel-head">
                      <div>
                        <h2>Composition et paramètres</h2>
                        <p>{strategySummary(detail) || "Composition non renseignée."}</p>
                      </div>
                      <button
                        type="button"
                        className="btn primary"
                        disabled={running}
                        onClick={launchBacktest}
                      >
                        <Play size={14} />{" "}
                        {running
                          ? "Backtest en cours…"
                          : latestBacktest
                            ? "Relancer le backtest"
                            : "Lancer le backtest"}
                      </button>
                    </div>
                    {savedWeights.length > 0 && (
                      <div className="table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>Actif</th>
                              <th>Poids cible</th>
                            </tr>
                          </thead>
                          <tbody>
                            {savedWeights.map(([asset, weight]) => (
                              <tr key={asset}>
                                <td>{asset}</td>
                                <td>{number(weight, true)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                    <p className="helper">
                      Le backtest utilise automatiquement la période commune disponible des actifs, avec les paramètres enregistrés.
                    </p>
                  </section>

                  {latestBacktest && <AnalyticsView key={latestBacktest.id} primary={latestBacktest} compareIds={[]} />}
                </div>
              ) : strategyTab === "benchmark" ? (
                <BenchmarkComparison key={detail.id} strategy={detail} />
              ) : (
                <RobustnessTab key={detail.id} strategy={detail} />
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
