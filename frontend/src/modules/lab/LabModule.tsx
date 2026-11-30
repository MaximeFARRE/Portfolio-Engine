import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ChevronRight,
  Copy,
  Database,
  FlaskConical,
  Layers3,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  Search,
} from "lucide-react";
import { getExperiment, listExperiments, runSavedStrategy, type Experiment } from "../../api/client";
import type { ModuleProps } from "../../shell/registry";
import { navigate as go } from "../../shell/router";
import { formatDate, object } from "../../ui/data";
import { DownloadExperiment } from "../../ui/DownloadExperiment";
import { useAsync } from "../../ui/useAsync";
import { AnalyticsView } from "./AnalyticsView";
import { BuilderForm } from "./BuilderForm";
import { BenchmarkComparison } from "./BenchmarkComparison";

function strategySummary(item: Experiment) {
  const strategy = object(item.config);
  const backtest = object(object(item.result).backtest_config);
  const weights = object(backtest.initial_weights);
  const allocation = Object.entries(weights).map(([asset, weight]) =>
    `${typeof weight === "number" ? `${(weight * 100).toLocaleString("fr-FR")} % ` : ""}${asset}`,
  ).join(" · ");
  const params = Object.entries(object(strategy.params)).map(([key, value]) => `${key} : ${String(value)}`).join(" · ");
  const weightLabel = strategy.name === "fixed_allocation" ? "Allocation cible" : "Poids initiaux";
  return [typeof strategy.name === "string" ? strategy.name : "", allocation ? `${weightLabel} : ${allocation}` : "", params].filter(Boolean).join(" · ");
}

export function LabModule({ id }: ModuleProps) {
  const [builder, setBuilder] = useState<{ draft: Experiment | null; duplicate: boolean } | null>(null);
  const [libraryOpen, setLibraryOpen] = useState(true);
  const [libraryKind, setLibraryKind] = useState<"backtest" | "strategy">(id ? "backtest" : "strategy");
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
  const items = (listState.data ?? []).filter((item) => libraryKind !== "strategy" ||
    `${item.name} ${strategySummary(item)}`.toLocaleLowerCase().includes(query.toLocaleLowerCase().trim()));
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
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setDetailStatus("error");
      });
    return () => controller.abort();
  }, [selected, refresh]);

  if (builder) {
    return (
      <BuilderForm
        key={`${builder.draft?.id ?? "new"}-${builder.duplicate}`}
        draft={builder.draft}
        duplicate={builder.duplicate}
        onClose={() => setBuilder(null)}
        onSaved={(record, openResult) => {
          if (openResult) cache.current.set(record.id, record);
          else cache.current.delete(record.id);
          setRefresh((n) => n + 1);
          if (openResult) {
            setLibraryKind("backtest");
            setSelected(record.id);
            setDetail(record);
            setDetailStatus("ok");
            setBuilder(null);
            go(`experiences/${record.id}`, true);
          }
        }}
      />
    );
  }

  const metadata = object(object(detail?.result).metadata);

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <span className="kicker">STRATEGY LAB / RECHERCHE</span>
          <h1>Backtesting & Analytics</h1>
          <p>Explorez vos expériences enregistrées et analysez leurs performances.</p>
        </div>
        <div className="row">
          <button
            type="button"
            className="btn primary"
            onClick={() => setBuilder({ draft: null, duplicate: false })}
          >
            <Plus size={15} /> Nouvelle stratégie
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
                  Bibliothèque <span className="badge">{items.length}</span>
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
              <span className="sr-only">Rechercher une expérience</span>
              <Search size={15} />
              <input
                placeholder="Rechercher une expérience"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>

            <div className="tabs">
              <button
                type="button"
                className={libraryKind === "backtest" ? "active" : ""}
                onClick={() => { setLibraryKind("backtest"); setSelected(""); go("experiences", true); }}
              >
                Backtests
              </button>
              <button
                type="button"
                className={libraryKind === "strategy" ? "active" : ""}
                onClick={() => { setLibraryKind("strategy"); setSelected(""); go("experiences", true); }}
              >
                Stratégies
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
                  {query ? "Aucun résultat pour cette recherche." : "Aucune expérience enregistrée."}
                </p>
              )}
            </div>
            <p className="helper">Jusqu’à 100 résultats{libraryKind === "strategy" ? " · Recherche parmi les stratégies affichées." : " · Recherche sur tout le registre."}</p>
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
              <p>Chargement des expériences…</p>
            </section>
          ) : !selected ? (
            <section className="panel empty">
              <FlaskConical size={24} />
              <h2>Votre espace de recherche</h2>
              <p>Créez une stratégie ou lancez un backtest pour analyser ses résultats ici.</p>
              <button
                type="button"
                className="btn primary"
                onClick={() => setBuilder({ draft: null, duplicate: false })}
              >
                <Plus size={15} /> Nouvelle stratégie
              </button>
            </section>
          ) : detailStatus === "error" ? (
            <section className="panel empty">
              <AlertTriangle size={24} />
              <h2>Résultat indisponible</h2>
              <p>Impossible de charger cette expérience. Actualisez pour réessayer.</p>
            </section>
          ) : !detail || detailStatus === "loading" ? (
            <section className="panel empty">
              <p>Chargement du résultat…</p>
            </section>
          ) : (
            <>
              <section className="panel">
                {runError && <div className="alert error" role="alert">{runError}</div>}
                <div className="panel-head">
                  <div>
                    <span className="kicker">EXPÉRIENCE · {detail.id}</span>
                    <h2>{detail.name}</h2>
                    <div className="row" style={{ marginTop: 6 }}>
                      <span className="badge">{detail.kind}</span>
                      <span className="helper">Enregistrée le {formatDate(detail.created_at)}</span>
                      {typeof metadata.currency === "string" && (
                        <span className="badge">{metadata.currency}</span>
                      )}
                    </div>
                  </div>
                  <div className="row">
                    <a href={`#experiences/${detail.id}`}>Lien vers cette expérience</a>
                    <DownloadExperiment id={detail.id} />
                  </div>
                </div>

                {detail.kind === "strategy" && (
                  <div className="row">
                    <button type="button" className="btn primary" disabled={running} onClick={() => {
                      setRunning(true);
                      setRunError("");
                      void runSavedStrategy(detail.id).then((record) => {
                        cache.current.set(record.id, record);
                        setLibraryKind("backtest");
                        setSelected(record.id);
                        setRefresh((n) => n + 1);
                        go(`experiences/${record.id}`, true);
                      }).catch((err: unknown) => setRunError(err instanceof Error ? err.message : "Erreur de backtest"))
                        .finally(() => setRunning(false));
                    }}><Play size={14} /> {running ? "Backtest en cours…" : "Lancer le backtest"}</button>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => setBuilder({ draft: detail, duplicate: false })}
                    >
                      <Pencil size={14} /> Modifier
                    </button>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => setBuilder({ draft: detail, duplicate: true })}
                    >
                      <Copy size={14} /> Dupliquer
                    </button>
                  </div>
                )}
              </section>

              {detail.kind === "backtest" ? (
                <AnalyticsView key={detail.id} primary={detail} compareIds={compareIds} />
              ) : (
                <div className="stack"><section className="panel">
                  <h2>Composition et paramètres</h2>
                  <p>{strategySummary(detail) || "Composition non renseignée."}</p>
                  <p className="helper">Le backtest utilise la période commune disponible des actifs et du benchmark, avec les paramètres enregistrés.</p>
                </section><BenchmarkComparison key={detail.id} strategy={detail} /></div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
