import { useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  ChevronRight,
  CircleHelp,
  Database,
  FlaskConical,
  Layers3,
  RefreshCw,
  Search,
  Plus,
  Pencil,
  Copy,
  PieChart,
  SlidersHorizontal,
  ShieldCheck,
} from "lucide-react";
import {
  getExperiment,
  listExperiments,
  type Experiment,
} from "../../api/client";
import { Button } from "../../components/ui/button";
import DownloadExperiment from "../../components/DownloadExperiment";
import Builder from "../builder/Builder";
import Analytics from "./Analytics";
import Optimizer from "../optimizer/Optimizer";
import StrategySearch from "../strategy_search/StrategySearch";
import Robustness from "../robustness/Robustness";
import { object } from "./data";

const date = (value: string) =>
  new Date(value).toLocaleDateString("fr-FR", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
function App() {
  const [view, setView] = useState<
    "lab" | "optimizer" | "search" | "robustness"
  >(() =>
    window.location.hash.startsWith("#robustness")
      ? "robustness"
      : window.location.hash.startsWith("#optimizer")
        ? "optimizer"
        : window.location.hash.startsWith("#strategy-search")
          ? "search"
          : "lab",
  );
  useEffect(() => {
    const update = () =>
      setView(
        window.location.hash.startsWith("#robustness")
          ? "robustness"
          : window.location.hash.startsWith("#optimizer")
            ? "optimizer"
            : window.location.hash.startsWith("#strategy-search")
              ? "search"
              : "lab",
      );
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const [builder, setBuilder] = useState<{
    draft: Experiment | null;
    duplicate: boolean;
  } | null>(null);
  const [libraryOpen, setLibraryOpen] = useState(true);
  const [items, setItems] = useState<Experiment[]>([]);
  const initialId = window.location.hash.split("/")[1] ?? "";
  const [selected, setSelected] = useState(view === "lab" ? initialId : "");
  const [detail, setDetail] = useState<Experiment | null>(null);
  const loaded = useRef<Experiment | null>(null);
  const [query, setQuery] = useState("");
  const [libraryKind, setLibraryKind] = useState<"backtest" | "strategy">(
    "backtest",
  );
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [status, setStatus] = useState<"loading" | "ok" | "error">("loading");
  const [detailStatus, setDetailStatus] = useState<"loading" | "ok" | "error">(
    "loading",
  );
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const update = () => {
      const match = window.location.hash.match(/^#experiences\/([a-f0-9]{32})$/);
      if (match && match[1] !== selected) {
        const cached = loaded.current?.id === match[1] ? loaded.current : null;
        setDetail(cached);
        setDetailStatus(cached ? "ok" : "loading");
        setSelected(match[1]);
      }
    };
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, [selected]);
  useEffect(() => {
    if (view !== "lab") return;
    let active = true;
    const timer = setTimeout(() => listExperiments(query, libraryKind)
      .then((data) => {
        if (!active) return;
        setItems(data);
        setStatus("ok");
        setSelected((current) => current || data[0]?.id || "");
      })
      .catch(() => {
        if (active) setStatus("error");
      }), query ? 250 : 0);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [refresh, view, query, libraryKind]);
  useEffect(() => {
    if (view !== "lab" || !selected || loaded.current?.id === selected) return;
    let active = true;
    getExperiment(selected)
      .then((data) => {
        if (active) {
          setDetail(data);
          loaded.current = data;
          setDetailStatus("ok");
        }
      })
      .catch(() => {
        if (active) setDetailStatus("error");
      });
    return () => {
      active = false;
    };
  }, [selected, refresh, view]);
  const filtered = items;
  const metadata = object(object(detail?.result).metadata);
  const isBacktest = detail?.kind === "backtest";
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Activity size={20} />
          </div>
          <div>
            <strong>PORTFOLIO</strong>
            <span>
              ENGINE <em> / V2</em>
            </span>
          </div>
        </div>
        <div className="side-label">ESPACE DE TRAVAIL</div>
        <nav aria-label="Navigation principale">
          <a
            className={view === "lab" ? "nav-active" : ""}
            href="#experiences"
            onClick={() => {
              setView("lab");
              setBuilder(null);
            }}
          >
            <FlaskConical size={17} /> Strategy Lab{" "}
            <ChevronRight size={14} className="nav-arrow" />
          </a>
          <a
            className={view === "optimizer" ? "nav-active" : ""}
            href="#optimizer"
            onClick={() => setView("optimizer")}
          >
            <PieChart size={17} /> Portfolio Optimizer
          </a>
          <a
            className={view === "search" ? "nav-active" : ""}
            href="#strategy-search"
            onClick={() => setView("search")}
          >
            <SlidersHorizontal size={17} /> Strategy Optimizer
          </a>
          <a
            className={view === "robustness" ? "nav-active" : ""}
            href="#robustness"
          >
            <ShieldCheck size={17} /> Robustness Lab
          </a>
        </nav>
        <div className="side-bottom">
          <div className="side-label">ENVIRONNEMENT</div>
          <div className="connection">
            <span className={status === "ok" ? "dot" : "dot offline"} />
            {view !== "lab" ? "API locale" : status === "ok"
              ? "API locale connectée"
              : status === "loading"
                ? "Connexion à l’API…"
                : "API indisponible"}
          </div>
          <p>
            Portfolio Engine V2
            <br />
            Espace de recherche local
          </p>
        </div>
      </aside>
      <main id="experiences">
        <header className="topbar">
          <div>
            <span>WORKSPACE</span>
            <ChevronRight size={13} />
            <b>{{ lab: "Strategy Lab", optimizer: "Portfolio Optimizer", search: "Strategy Optimizer", robustness: "Robustness Lab" }[view]}</b>
          </div>
          <div className="top-right">
            <span className="live-dot" /> LOCAL WORKSPACE{" "}
            <CircleHelp size={17} />
          </div>
        </header>
        <div className="content">
          {view === "robustness" ? (
            <Robustness initialId={initialId} />
          ) : view === "search" ? (
            <StrategySearch
              initialId={initialId}
              onCreateStrategy={() => {
                window.location.hash = "experiences";
                setView("lab");
                setBuilder({ draft: null, duplicate: false });
              }}
            />
          ) : view === "optimizer" ? (
            <Optimizer
              initialId={initialId}
              onBacktest={(record) => {
                setSelected(record.id);
                setBuilder(null);
                window.location.hash = "experiences";
                loaded.current = record;
                setDetail(record);
                setDetailStatus("ok");
                setLibraryKind("backtest");
                setRefresh((x) => x + 1);
                setView("lab");
              }}
            />
          ) : builder ? (
            <Builder
              key={`${builder.draft?.id ?? "new"}-${builder.duplicate}`}
              draft={builder.draft}
              duplicate={builder.duplicate}
              onClose={() => setBuilder(null)}
              onSaved={(record, openResult) => {
                setRefresh((x) => x + 1);
                if (openResult) {
                  setSelected(record.id);
                  setLibraryKind("backtest");
                  loaded.current = record;
                  setDetail(record);
                  setDetailStatus("ok");
                  setBuilder(null);
                }
              }}
            />
          ) : (
            <>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">
                    <span /> STRATEGY LAB{" "}
                    <span className="eyebrow-muted"> / RECHERCHE</span>
                  </div>
                  <h1>Backtesting & Analytics</h1>
                  <p>
                    Explorez vos recherches et analysez les résultats de vos
                    backtests.
                  </p>
                </div>
                <div className="builder-actions">
                  <Button
                    onClick={() =>
                      setBuilder({ draft: null, duplicate: false })
                    }
                  >
                    <Plus size={15} /> Nouvelle stratégie
                  </Button>
                  <Button
                    onClick={() => {
                      loaded.current = null;
                      setStatus("loading");
                      setDetailStatus("loading");
                      setRefresh((x) => x + 1);
                    }}
                  >
                    <RefreshCw size={15} /> Actualiser
                  </Button>
                </div>
              </div>
              <div
                className={`workspace ${libraryOpen ? "" : "library-collapsed"}`}
              >
                {libraryOpen ? (
                  <section className="list-panel" id="experiences-list">
                    <div className="section-header">
                      <div>
                        <span className="section-kicker">BIBLIOTHÈQUE</span>
                        <h2>
                          Expériences{" "}
                          <span className="count">{items.length}</span>
                        </h2>
                      </div>
                      <button
                        className="icon-button"
                        aria-label="Replier la bibliothèque"
                        onClick={() => setLibraryOpen(false)}
                      >
                        <Database size={17} />
                      </button>
                    </div>
                    <label className="search">
                      <Search size={15} />
                      <input
                        placeholder="Rechercher une expérience"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                      />
                    </label>
                    <div className="library-tabs">
                      <button
                        className={libraryKind === "backtest" ? "active" : ""}
                        onClick={() => setLibraryKind("backtest")}
                      >
                        Backtests
                      </button>
                      <button
                        className={libraryKind === "strategy" ? "active" : ""}
                        onClick={() => setLibraryKind("strategy")}
                      >
                        Stratégies
                      </button>
                    </div>
                    <div className="list-caption">
                      <span>RÉSULTATS ENREGISTRÉS</span>
                      <span>{filtered.length}</span>
                    </div>
                    <div className="experiment-list">
                      {filtered.map((item) => (
                        <div className="library-item" key={item.id}>
                          {libraryKind === "backtest" && (
                            <label className="compare-check">
                              <input
                                type="checkbox"
                                aria-label={`Comparer ${item.name}`}
                                checked={
                                  selected === item.id ||
                                  compareIds.includes(item.id)
                                }
                                disabled={
                                  selected === item.id ||
                                  (!compareIds.includes(item.id) &&
                                    compareIds.filter((id) => id !== selected)
                                      .length >= 11)
                                }
                                onChange={(e) =>
                                  setCompareIds((ids) =>
                                    e.target.checked
                                      ? [...ids, item.id]
                                      : ids.filter((id) => id !== item.id),
                                  )
                                }
                              />
                            </label>
                          )}
                          <button
                            className={`experiment ${selected === item.id ? "selected" : ""}`}
                            onClick={() => {
                              if (selected === item.id) return;
                              setDetail(null);
                              setDetailStatus("loading");
                              setSelected(item.id);
                              window.history.replaceState(null, "", `#experiences/${item.id}`);
                            }}
                          >
                            <span className="experiment-icon">
                              <BarChart3 size={16} />
                            </span>
                            <span className="experiment-text">
                              <strong>{item.name}</strong>
                              <small>
                                {item.kind} · {date(item.created_at)}
                              </small>
                            </span>
                            <ChevronRight size={14} />
                          </button>
                        </div>
                      ))}
                      {status === "ok" && !filtered.length && (
                        <p className="list-empty">
                          {items.length
                            ? "Aucun résultat pour cette recherche."
                            : "Aucune expérience enregistrée."}
                        </p>
                      )}
                    </div>
                    <div className="list-footer">
                      Jusqu’à 100 résultats · La recherche porte sur tout le registre.
                    </div>
                  </section>
                ) : (
                  <Button onClick={() => setLibraryOpen(true)}>
                    <Layers3 size={15} /> Bibliothèque
                  </Button>
                )}
                <section className="detail">
                  {status === "error" ? (
                    <div className="empty">
                      <AlertTriangle />
                      <h2>Connexion impossible</h2>
                      <p>
                        Vérifiez que l’API locale est démarrée sur le port 8000,
                        puis actualisez.
                      </p>
                    </div>
                  ) : status === "loading" ? (
                    <div className="empty">
                      <p>Chargement des expériences…</p>
                    </div>
                  ) : !selected ? (
                    <div className="empty">
                      <div className="empty-icon">
                        <FlaskConical />
                      </div>
                      <h2>Votre espace de recherche</h2>
                      <p>
                        Les expériences enregistrées apparaîtront ici. Lancez un
                        backtest depuis l’API ou la CLI pour explorer ses
                        résultats.
                      </p>
                      <Button
                        onClick={() =>
                          setBuilder({ draft: null, duplicate: false })
                        }
                      >
                        <Plus size={15} /> Nouvelle stratégie
                      </Button>
                    </div>
                  ) : detailStatus === "error" ? (
                    <div className="empty">
                      <AlertTriangle />
                      <h2>Résultat indisponible</h2>
                      <p>
                        Impossible de charger cette expérience. Actualisez pour
                        réessayer.
                      </p>
                    </div>
                  ) : !detail || detailStatus === "loading" ? (
                    <div className="empty">
                      <p>Chargement du résultat…</p>
                    </div>
                  ) : (
                    <>
                      <div className="detail-title">
                        <div>
                          <div className="breadcrumb">
                            EXPÉRIENCE <ChevronRight size={12} />{" "}
                            <span>{detail.id}</span>
                          </div>
                          <h2>{detail.name}</h2>
                          <a href={`#experiences/${detail.id}`}>Lien vers cette expérience</a>
                          <DownloadExperiment id={detail.id} />
                          <div className="detail-meta">
                            <span className="badge">{detail.kind}</span>
                            <span>
                              Enregistrée le {date(detail.created_at)}
                            </span>
                            <span>{String(metadata.currency ?? "")}</span>
                          </div>
                        </div>
                        <div className="detail-tag">
                          <span className="dot" /> ENREGISTRÉE
                        </div>
                      </div>
                      {detail.kind === "strategy" && (
                        <div className="builder-actions draft-actions">
                          <Button
                            onClick={() =>
                              setBuilder({ draft: detail, duplicate: false })
                            }
                          >
                            <Pencil size={15} /> Modifier
                          </Button>
                          <Button
                            onClick={() =>
                              setBuilder({ draft: detail, duplicate: true })
                            }
                          >
                            <Copy size={15} /> Dupliquer
                          </Button>
                        </div>
                      )}
                      {!isBacktest ? (
                        <div className="empty compact">
                          <Layers3 />
                          <h2>Expérience enregistrée</h2>
                          <p>
                            La visualisation détaillée est disponible pour les
                            backtests. Cette expérience est de type «{" "}
                            {detail.kind} ».
                          </p>
                        </div>
                      ) : (
                        <Analytics
                          key={detail.id}
                          primary={detail}
                          compareIds={compareIds}
                        />
                      )}
                    </>
                  )}
                </section>
              </div>
            </>
          )}
          <footer>
            <span>
              PORTFOLIO ENGINE <b> / STRATEGY LAB</b>
            </span>
            <span>Données locales · Recherche uniquement</span>
          </footer>
        </div>
      </main>
    </div>
  );
}
export default App;
