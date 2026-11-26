import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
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
} from "lucide-react";
import type { Data } from "plotly.js";
import {
  getExperiment,
  listExperiments,
  type Experiment,
} from "../../api/client";
import { Button } from "../../components/ui/button";
import Builder from "../builder/Builder";
const Chart = lazy(() => import("./Chart"));
import { number, object, series } from "./data";

const colors = [
  "#63d7ad",
  "#82a7ff",
  "#e3ba75",
  "#c496e7",
  "#ec8791",
  "#77c8d0",
];
const line = (
  name: string,
  value: unknown,
  color: string,
  fill = false,
): Partial<Data> => {
  const points = series(value);
  return {
    type: "scatter",
    mode: "lines",
    name,
    x: points.map((p) => p[0]),
    y: points.map((p) => p[1]),
    line: { color, width: 2 },
    ...(fill ? { fill: "tozeroy", fillcolor: "rgba(232,127,139,.10)" } : {}),
  };
};
const date = (value: string) =>
  new Date(value).toLocaleDateString("fr-FR", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
function App() {
  const [builder, setBuilder] = useState<{
    draft: Experiment | null;
    duplicate: boolean;
  } | null>(null);
  const [libraryOpen, setLibraryOpen] = useState(true);
  const [items, setItems] = useState<Experiment[]>([]);
  const [selected, setSelected] = useState("");
  const [detail, setDetail] = useState<Experiment | null>(null);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<"loading" | "ok" | "error">("loading");
  const [detailStatus, setDetailStatus] = useState<"loading" | "ok" | "error">(
    "loading",
  );
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let active = true;
    listExperiments()
      .then((data) => {
        if (!active) return;
        setItems(data);
        setStatus("ok");
        setSelected((current) =>
          data.some((x) => x.id === current)
            ? current
            : (data.find((x) => x.kind === "backtest")?.id ??
              data[0]?.id ??
              ""),
        );
      })
      .catch(() => {
        if (active) setStatus("error");
      });
    return () => {
      active = false;
    };
  }, [refresh]);
  useEffect(() => {
    if (!selected) return;
    let active = true;
    getExperiment(selected)
      .then((data) => {
        if (active) {
          setDetail(data);
          setDetailStatus("ok");
        }
      })
      .catch(() => {
        if (active) setDetailStatus("error");
      });
    return () => {
      active = false;
    };
  }, [selected, refresh]);
  const filtered = items.filter((x) =>
    `${x.name} ${x.id} ${x.kind}`.toLowerCase().includes(query.toLowerCase()),
  );
  const result = object(detail?.result),
    analytics = object(result.analytics),
    metrics = object(analytics.metrics),
    metadata = object(result.metadata);
  const base = analytics.base_100,
    benchmark = analytics.benchmark_base_100,
    drawdownSeries = analytics.drawdown,
    weights = result.weights;
  const performance = useMemo(() => {
    const out = [line("Portefeuille", base, colors[0])];
    if (series(benchmark).length)
      out.push(line("Benchmark", benchmark, colors[1]));
    return out;
  }, [base, benchmark]);
  const drawdown = useMemo(
    () => [line("Drawdown", drawdownSeries, "#eb8791", true)],
    [drawdownSeries],
  );
  const allocations = useMemo(() => {
    const rows = Object.entries(object(weights)).sort(([a], [b]) =>
      a.localeCompare(b),
    );
    const assets = [
      ...new Set(rows.flatMap(([, row]) => Object.keys(object(row)))),
    ];
    return assets.map((asset, i): Partial<Data> => ({
      type: "scatter",
      mode: "lines",
      stackgroup: "allocations",
      name: asset,
      x: rows.map(([d]) => d),
      y: rows.map(([, row]) =>
        typeof object(row)[asset] === "number"
          ? (object(row)[asset] as number)
          : null,
      ),
      line: { color: colors[i % colors.length], width: 1 },
      fillcolor: colors[i % colors.length],
    }));
  }, [weights]);
  const cards = [
    ["Rendement total", "total_return", true],
    ["Rendement annualisé", "cagr", true],
    ["Volatilité annualisée", "volatility", true],
    ["Drawdown maximal", "max_drawdown", true],
    ["Ratio de Sharpe", "sharpe", false],
  ] as const;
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
          <a className="nav-active" href="#experiences">
            <FlaskConical size={17} /> Strategy Lab{" "}
            <ChevronRight size={14} className="nav-arrow" />
          </a>
        </nav>
        <div className="side-bottom">
          <div className="side-label">ENVIRONNEMENT</div>
          <div className="connection">
            <span className={status === "ok" ? "dot" : "dot offline"} />
            {status === "ok"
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
            <b>Strategy Lab</b>
          </div>
          <div className="top-right">
            <span className="live-dot" /> LOCAL WORKSPACE{" "}
            <CircleHelp size={17} />
          </div>
        </header>
        <div className="content">
          {builder ? (
            <Builder
              key={`${builder.draft?.id ?? "new"}-${builder.duplicate}`}
              draft={builder.draft}
              duplicate={builder.duplicate}
              onClose={() => setBuilder(null)}
              onSaved={(record, openResult) => {
                setRefresh((x) => x + 1);
                if (openResult) {
                  setSelected(record.id);
                  setDetail(null);
                  setDetailStatus("loading");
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
                  <h1>Expériences</h1>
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
                    <div className="list-caption">
                      <span>RÉSULTATS ENREGISTRÉS</span>
                      <span>{filtered.length}</span>
                    </div>
                    <div className="experiment-list">
                      {filtered.map((item) => (
                        <button
                          key={item.id}
                          className={`experiment ${selected === item.id ? "selected" : ""}`}
                          onClick={() => {
                            if (selected === item.id) return;
                            setDetail(null);
                            setDetailStatus("loading");
                            setSelected(item.id);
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
                      Les 100 expériences les plus récentes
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
                        <>
                          <div className="metrics">
                            {cards.map(([label, key, percent]) => (
                              <div className="metric" key={key}>
                                <span>{label}</span>
                                <strong>{number(metrics[key], percent)}</strong>
                                <small>
                                  {key === "max_drawdown"
                                    ? "Sur la période"
                                    : key === "sharpe"
                                      ? "Risque / rendement"
                                      : "Backtest"}
                                </small>
                              </div>
                            ))}
                          </div>
                          <div className="panel performance">
                            <div className="panel-heading">
                              <div>
                                <span className="section-kicker">
                                  ÉVOLUTION DU PORTEFEUILLE
                                </span>
                                <h3>Performance cumulée</h3>
                                <p>
                                  Base 100 ·{" "}
                                  {metadata.start
                                    ? String(metadata.start)
                                    : "—"}{" "}
                                  → {metadata.end ? String(metadata.end) : "—"}
                                </p>
                              </div>
                              <span className="chart-tag">BASE 100</span>
                            </div>
                            {series(analytics.base_100).length ? (
                              <Suspense
                                fallback={<p>Chargement du graphique…</p>}
                              >
                                <Chart data={performance} height={300} />
                              </Suspense>
                            ) : (
                              <p className="no-data">
                                Série de performance indisponible.
                              </p>
                            )}
                            {!series(analytics.benchmark_base_100).length && (
                              <p className="chart-note">
                                Aucun benchmark enregistré pour ce backtest.
                              </p>
                            )}
                          </div>
                          <div className="chart-grid">
                            <div className="panel">
                              <div className="panel-heading">
                                <div>
                                  <span className="section-kicker">RISQUE</span>
                                  <h3>Drawdown</h3>
                                  <p>Repli depuis le plus haut</p>
                                </div>
                                <ArrowDownRight
                                  size={18}
                                  className="muted-icon"
                                />
                              </div>
                              {series(analytics.drawdown).length ? (
                                <Suspense
                                  fallback={<p>Chargement du graphique…</p>}
                                >
                                  <Chart data={drawdown} percent height={215} />
                                </Suspense>
                              ) : (
                                <p className="no-data">Série indisponible.</p>
                              )}
                            </div>
                            <div className="panel">
                              <div className="panel-heading">
                                <div>
                                  <span className="section-kicker">
                                    COMPOSITION
                                  </span>
                                  <h3>Allocations</h3>
                                  <p>Poids des actifs au fil du temps</p>
                                </div>
                                <Layers3 size={18} className="muted-icon" />
                              </div>
                              {allocations.length ? (
                                <Suspense
                                  fallback={<p>Chargement du graphique…</p>}
                                >
                                  <Chart
                                    data={allocations}
                                    percent
                                    height={215}
                                  />
                                </Suspense>
                              ) : (
                                <p className="no-data">
                                  Allocations indisponibles.
                                </p>
                              )}
                              <p className="chart-note">
                                Les liquidités ne figurent pas dans les poids
                                des actifs.
                              </p>
                            </div>
                          </div>
                          <div className="warning">
                            <AlertTriangle size={18} />
                            <div>
                              <strong>
                                À lire avant d’interpréter ces résultats
                              </strong>
                              <p>
                                Simulation historique, sans garantie de
                                performance future. Les données peuvent être
                                révisées ; leur disponibilité à la date de
                                décision et la couverture du calendrier ne sont
                                pas nécessairement vérifiées.
                              </p>
                              {detail.warnings.map((w, i) => (
                                <p key={i}>• {w}</p>
                              ))}
                            </div>
                          </div>
                        </>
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
