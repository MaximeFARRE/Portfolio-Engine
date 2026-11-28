import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Play, Plus, X, RefreshCw } from "lucide-react";
import type { Data } from "plotly.js";
import {
  getExperiment,
  getOptimizers,
  listOptimizations,
  runOptimization,
  runBacktest,
  type Backtest,
  type Experiment,
  type HistoricalOptimization,
  type Optimizer as Method,
  type SingleOptimization,
} from "../../api/client";
import SeriesSearch from "../../components/SeriesSearch";
import DateRange from "../../components/DateRange";
import { PercentInput } from "../../components/PercentInput";
import { Button } from "../../components/ui/button";
import { number, object } from "../experiments/data";
import DownloadExperiment from "../../components/DownloadExperiment";
import Analytics from "../experiments/Analytics";
const Chart = lazy(() => import("../experiments/Chart"));
const labels: Record<Method, string> = {
  equal_weight: "Equal Weight",
  min_variance: "Minimum Variance",
  markowitz: "Markowitz",
  max_sharpe: "Maximum Sharpe",
  risk_parity: "Risk Parity",
  hrp: "HRP",
  max_diversification: "Maximum Diversification",
  min_cvar: "Minimum CVaR",
};
const turnoverMethods: Method[] = ["min_variance", "markowitz", "min_cvar"];
const colors = [
  "#63d7ad",
  "#82a7ff",
  "#e3ba75",
  "#c496e7",
  "#ec8791",
  "#77c8d0",
  "#b6d776",
  "#cf91af",
];
type Props = { onBacktest: (record: Experiment) => void; initialId?: string };
const plot = (data: Partial<Data>[], xPercent = false) => (
  <Suspense fallback={<p className="no-data">Chargement du graphique…</p>}>
    <Chart data={data} height={300} percent xPercent={xPercent} />
  </Suspense>
);
export default function Optimizer({ onBacktest, initialId = "" }: Props) {
  const cache = useRef(new Map<string, Experiment>());
  const [methods, setMethods] = useState<Method[]>([]);
  const [chosen, setChosen] = useState<Method[]>(["min_variance"]);
  const [mode, setMode] = useState<"single" | "historical">("single");
  const [name, setName] = useState("Allocation");
  const [assets, setAssets] = useState<string[]>([]);
  const [currency, setCurrency] = useState("USD");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [proxy, setProxy] = useState(false);
  const [min, setMin] = useState<Record<string, number>>({});
  const [max, setMax] = useState<Record<string, number>>({});
  const [factors, setFactors] = useState<Record<string, number>>({});
  const [previous, setPrevious] = useState<Record<string, number>>({});
  const [useFactors, setUseFactors] = useState(false);
  const [minExposure, setMinExposure] = useState("");
  const [maxExposure, setMaxExposure] = useState("");
  const [turnover, setTurnover] = useState("");
  const [frontier, setFrontier] = useState(false);
  const [riskFree, setRiskFree] = useState(0);
  const [riskAversion, setRiskAversion] = useState(1);
  const [cvar, setCvar] = useState(0.95);
  const [annualization, setAnnualization] = useState(252);
  const [lookback, setLookback] = useState(252);
  const [frequency, setFrequency] =
    useState<HistoricalOptimization["frequency"]>("monthly");
  const [warmup, setWarmup] = useState("");
  const [available, setAvailable] = useState(false);
  const [fees, setFees] = useState(0);
  const [benchmark, setBenchmark] = useState("");
  const [list, setList] = useState<Experiment[]>([]);
  const [query, setQuery] = useState("");
  const [primary, setPrimary] = useState(initialId);
  const [compare, setCompare] = useState<string[]>([]);
  const [records, setRecords] = useState<Experiment[]>([]);
  const [loadError, setLoadError] = useState("");
  const [requestKey, setRequestKey] = useState("");
  const [reload, setReload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState("");
  const [messages, setMessages] = useState<string[]>([]);
  const [messageKind, setMessageKind] = useState<"ok" | "error">("error");
  const [backtestStart, setBacktestStart] = useState("");
  const [backtestEnd, setBacktestEnd] = useState("");
  const [backtestFees, setBacktestFees] = useState(0);
  const [backtestBusy, setBacktestBusy] = useState(false);
  useEffect(() => {
    getOptimizers()
      .then(setMethods)
      .catch((e) => setLoadError(e.message));
  }, []);
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => listOptimizations(query)
      .then((r) => {
        if (active) {
          setList(r);
          setPrimary((id) =>
            id || r[0]?.id || "",
          );
        }
      })
      .catch((e) => {
        if (active) setLoadError(e.message);
      }), query ? 250 : 0);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [reload, query]);
  const key = [primary, ...compare.filter((id) => id !== primary)]
    .filter(Boolean)
    .join(",");
  useEffect(() => {
    if (!key) return;
    let active = true;
    Promise.all(key.split(",").map(async (id) => {
      const cached = cache.current.get(id);
      if (cached) return cached;
      const record = await getExperiment(id);
      cache.current.set(id, record);
      return record;
    }))
      .then((r) => {
        if (active) {
          setRecords(r);
          setRequestKey(key);
          setLoadError("");
        }
      })
      .catch((e) => {
        if (active) {
          setLoadError(e.message);
          setRequestKey(key);
        }
      });
    return () => {
      active = false;
    };
  }, [key, reload]);
  const add = (id: string) => {
    setAssets((a) => [...a, id]);
    setMin((v) => ({ ...v, [id]: 0 }));
    setMax((v) => ({ ...v, [id]: 1 }));
    setFactors((v) => ({ ...v, [id]: 1 }));
    setPrevious((v) => ({ ...v, [id]: 0 }));
  };
  const remove = (id: string) => {
    setAssets((a) => a.filter((x) => x !== id));
    for (const setter of [setMin, setMax, setFactors, setPrevious])
      setter((v) => {
        const out = { ...v };
        delete out[id];
        return out;
      });
  };
  const selected = records.find((r) => r.id === primary);
  const selectedConfig = object(selected?.config);
  const selectedResult = object(selected?.result);
  const isHistorical = selectedConfig.mode === "historical";
  const saveRuns = async () => {
    setMessages([]);
    setMessageKind("error");
    if (!name.trim() || !start || !end || assets.length < 2 || !chosen.length) {
      setMessages([
        "Indiquez un nom, deux actifs, les dates et au moins une méthode.",
      ]);
      return;
    }
    if (mode === "historical" && !available) {
      setMessages([
        "La réoptimisation historique nécessite l’acceptation de l’hypothèse de disponibilité.",
      ]);
      return;
    }
    if (
      mode === "single" &&
      turnover &&
      chosen.some((m) => !turnoverMethods.includes(m))
    ) {
      setMessages([
        "La limite de turnover est disponible uniquement en optimisation ponctuelle pour Minimum Variance, Markowitz et Minimum CVaR.",
      ]);
      return;
    }
    if (mode === "single" && frontier && !chosen.includes("min_variance")) {
      setMessages(["La frontière exige la sélection de Minimum Variance."]);
      return;
    }
    if (mode === "single" && frontier && turnover) {
      setMessages([
        "La frontière efficiente et la limite de turnover ne peuvent pas être combinées.",
      ]);
      return;
    }
    setBusy(true);
    const failures: string[] = [];
    let first = "";
    for (const [i, method] of chosen.entries()) {
      setProgress(`${labels[method]} · ${i + 1} / ${chosen.length}`);
      try {
        const common = {
          assets,
          start,
          end,
          currency,
          allow_index_proxy: proxy,
          calendar_policy: "strict" as const,
          method,
          min_weights: min,
          max_weights: max,
          exposure_factors: useFactors ? factors : null,
          min_exposure: minExposure === "" ? null : Number(minExposure),
          max_exposure: maxExposure === "" ? null : Number(maxExposure),
          risk_free: riskFree,
          risk_aversion: riskAversion,
          annualization,
          cvar_confidence: cvar,
        };
        const config: SingleOptimization | HistoricalOptimization =
          mode === "single"
            ? {
                ...common,
                mode: "single",
                previous_weights: turnover ? previous : null,
                max_turnover: turnover ? Number(turnover) / 100 : null,
                frontier_size:
                  frontier && method === "min_variance" ? 15 : null,
              }
            : {
                ...common,
                mode: "historical",
                lookback,
                frequency,
                warmup_start: warmup || null,
                availability: available ? "assumed_next_session" : null,
                fee_rate: fees,
                initial_cash: 1000000,
                benchmark: benchmark || null,
                leverage: useFactors ? factors : null,
              };
        const record = await runOptimization(
          `${name.trim()} · ${labels[method]}`,
          config,
        );
        cache.current.set(record.id, record);
        if (!first) first = record.id;
      } catch (e) {
        failures.push(
          `${labels[method]} : ${e instanceof Error ? e.message : "erreur inconnue"}`,
        );
      }
    }
    setBusy(false);
    setProgress("");
    setMessageKind(failures.length ? "error" : "ok");
    setMessages(
      failures.length ? failures : ["Optimisation(s) enregistrée(s)."],
    );
    setCompare([]);
    if (first) setPrimary(first);
    setReload((x) => x + 1);
  };
  const backtest = async () => {
    if (!selected) return;
    setMessages([]);
    setMessageKind("error");
    if (!backtestStart || !backtestEnd) {
      setMessages(["Indiquez la période du backtest."]);
      return;
    }
    if (backtestStart <= String(selectedConfig.end ?? "")) {
      setMessages([
        "Le backtest doit commencer après la fin de la période d’estimation afin de ne pas utiliser une allocation future.",
      ]);
      return;
    }
    setBacktestBusy(true);
    try {
      const w = object(selectedResult.weights);
      if (
        !Object.keys(w).length ||
        Object.values(w).some((v) => typeof v !== "number")
      )
        throw new Error("Pondérations enregistrées indisponibles.");
      const config: Backtest = {
        initial_weights: w as Record<string, number>,
        start: backtestStart,
        end: backtestEnd,
        currency: String(selectedConfig.currency),
        allow_index_proxy: selectedConfig.allow_index_proxy === true,
        calendar_policy: "strict",
        fee_rate: backtestFees,
        initial_cash: 1000000,
        strategy: {
          name: "buy_hold",
          frequency: "monthly",
          availability_lag: 1,
        },
        leverage: Object.keys(object(selectedConfig.exposure_factors)).length
          ? (object(selectedConfig.exposure_factors) as Record<string, number>)
          : null,
      };
      const record = await runBacktest(
        `${selected.name.slice(0, 70)} · ${selected.id} · backtest`,
        config,
      );
      onBacktest(record);
    } catch (e) {
      setMessages([e instanceof Error ? e.message : "Erreur de backtest"]);
    } finally {
      setBacktestBusy(false);
    }
  };
  const estimationRecords = records.filter(
    (r) => object(r.config).mode !== "historical",
  );
  const historyRecords = records.filter(
    (r) => object(r.config).mode === "historical",
  );
  const fields = (r: Experiment) => object(object(r.result).metadata);
  const firstMeta = fields(estimationRecords[0] ?? ({} as Experiment));
  const comparable = estimationRecords.every((r) => {
    const m = fields(r);
    return (
      Boolean(m.input_hash_sha256) &&
      m.input_hash_sha256 === firstMeta.input_hash_sha256 &&
      m.currency === firstMeta.currency &&
      m.annualization === firstMeta.annualization &&
      m.training_start === firstMeta.training_start &&
      m.training_end === firstMeta.training_end
    );
  });
  const frontierPoints = Array.isArray(object(selectedResult.metadata).frontier)
    ? (object(selectedResult.metadata).frontier as unknown[])
    : [];
  const frontierData: Partial<Data>[] = frontierPoints.length
    ? [
        {
          type: "scatter",
          mode: "lines+markers",
          name: "Frontière efficiente",
          x: frontierPoints.map((p) => object(p).volatility as number),
          y: frontierPoints.map((p) => object(p).expected_return as number),
          text: frontierPoints.map((p) =>
            Object.entries(object(object(p).weights))
              .map(([a, w]) => `${a}: ${number(w, true)}`)
              .join("<br>"),
          ),
          hovertemplate:
            "Volatilité %{x:.2%}<br>Rendement %{y:.2%}<br>%{text}<extra></extra>",
          line: { color: colors[0] },
          marker: { size: 7 },
        },
      ]
    : [];
  const bars = (key: "weights" | "risk_contributions") =>
    estimationRecords.map((r, i): Partial<Data> => {
      const values = object(object(r.result)[key]);
      return {
        type: "bar",
        name: r.name,
        x: Object.keys(values),
        y: Object.values(values) as number[],
        marker: { color: colors[i % colors.length] },
      };
    });
  return (
    <div className="optimizer">
      <div className="builder-top">
        <div>
          <div className="eyebrow">
            <span /> STRATEGY LAB{" "}
            <span className="eyebrow-muted"> / PORTFOLIO OPTIMIZER</span>
          </div>
          <h1>Portfolio Optimizer</h1>
          <p>Construisez et comparez des allocations avec Skfolio.</p>
        </div>
        <Button
          disabled={busy}
          className="primary"
          onClick={() => void saveRuns()}
        >
          <Play size={15} />
          {busy ? `Calcul · ${progress}` : "Lancer les optimisations"}
        </Button>
      </div>
      {messages.length > 0 && (
        <div
          role="status"
          className={`builder-alert ${messageKind === "ok" ? "success" : "error"}`}
        >
          {messages.map((m, i) => (
            <p key={i}>{m}</p>
          ))}
        </div>
      )}
      {loadError && (
        <div role="alert" className="builder-alert error">
          {loadError}
        </div>
      )}
      <div className="optimizer-layout">
        <div className="optimizer-form">
          <section className="panel builder-section">
            <div className="step">
              <span>01</span>
              <div>
                <h2>Univers & méthodes</h2>
                <p>
                  Deux actifs minimum · plusieurs méthodes peuvent être lancées
                  successivement.
                </p>
              </div>
            </div>
            <div className="form-grid">
              <label>
                Nom
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  maxLength={90}
                />
              </label>
              <label>
                Mode
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value as typeof mode)}
                >
                  <option value="single">
                    Optimisation ponctuelle · estimation
                  </option>
                  <option value="historical">
                    Réoptimisation historique · simulation
                  </option>
                </select>
              </label>
            </div>
            <SeriesSearch selected={assets} onSelect={add} />
            <div className="asset-table">
              {assets.map((id) => (
                <div className="optimizer-asset" key={id}>
                  <span>{id}</span>
                  <button
                    aria-label={`Retirer ${id}`}
                    onClick={() => remove(id)}
                  >
                    <X size={15} />
                  </button>
                </div>
              ))}
              {!assets.length && (
                <p className="helper">Aucun actif sélectionné.</p>
              )}
            </div>
            <div className="method-grid">
              {methods.map((m) => (
                <label key={m}>
                  <input
                    type="checkbox"
                    checked={chosen.includes(m)}
                    onChange={(e) =>
                      setChosen((x) =>
                        e.target.checked ? [...x, m] : x.filter((v) => v !== m),
                      )
                    }
                  />
                  {labels[m]}
                </label>
              ))}
            </div>
          </section>
          <section className="panel builder-section">
            <div className="step">
              <span>02</span>
              <div>
                <h2>Période & exécution</h2>
                <p>
                  {mode === "single"
                    ? "Période d’estimation des rendements."
                    : "Période de simulation et données antérieures pour l’estimation."}
                </p>
              </div>
            </div>
            <div className="form-grid three">
              <DateRange start={start} end={end} onStart={setStart} onEnd={setEnd} />
              <label>
                Devise
                <input
                  maxLength={3}
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                />
              </label>
              {mode === "historical" && (
                <>
                  <label>
                    Préchauffage
                    <input
                      type="date"
                      value={warmup}
                      onChange={(e) => setWarmup(e.target.value)}
                    />
                  </label>
                  <label>
                    Fenêtre d’estimation (séances)
                    <input
                      type="number"
                      min="3"
                      value={lookback}
                      onChange={(e) => setLookback(Number(e.target.value))}
                    />
                  </label>
                  <label>
                    Fréquence
                    <select
                      value={frequency}
                      onChange={(e) =>
                        setFrequency(e.target.value as typeof frequency)
                      }
                    >
                      <option value="monthly">Mensuelle</option>
                      <option value="quarterly">Trimestrielle</option>
                      <option value="yearly">Annuelle</option>
                    </select>
                  </label>
                  <label>
                    Frais (%)
                    <PercentInput
                      value={fees}
                      max={99.999}
                      onChange={setFees}
                    />
                  </label>
                  <label>
                    Benchmark (identifiant)
                    <input
                      value={benchmark}
                      onChange={(e) => setBenchmark(e.target.value)}
                      placeholder="Optionnel"
                    />
                  </label>
                </>
              )}
            </div>
            <label className="check">
              <input
                type="checkbox"
                checked={proxy}
                onChange={(e) => setProxy(e.target.checked)}
              />{" "}
              Autoriser les indices comme proxies non négociables.
            </label>
            {mode === "historical" && (
              <label className="check">
                <input
                  type="checkbox"
                  checked={available}
                  onChange={(e) => setAvailable(e.target.checked)}
                />{" "}
                Accepter l’hypothèse exploratoire de disponibilité à la séance
                suivante.
              </label>
            )}
            {mode === "single" && (
              <label className="check">
                <input
                  type="checkbox"
                  checked={frontier}
                  onChange={(e) => setFrontier(e.target.checked)}
                />{" "}
                Calculer la frontière efficiente (Minimum Variance seulement ;
                sans limite de turnover).
              </label>
            )}
          </section>
          <details className="panel advanced">
            <summary>
              Contraintes & paramètres avancés{" "}
              <span>Poids, exposition et turnover</span>
            </summary>
            <p className="helper">
              Poids long-only et portefeuille entièrement investi. Equal Weight
              et HRP ne cherchent pas à satisfaire les limites d’exposition : le
              résultat est vérifié après calcul. Le turnover n’est pas
              disponible en historique.
            </p>
            <div className="constraints-table">
              <div className="constraints-row constraints-head">
                <span>Actif</span>
                <span>Min (%)</span>
                <span>Max (%)</span>
                <span>Facteur</span>
                <span>Précédent (%)</span>
              </div>
              {assets.map((a) => (
                <div className="constraints-row" key={a}>
                  <span>{a}</span>
                  <label>
                    <span className="sr-only">Minimum {a}</span>
                    <PercentInput
                      value={min[a] ?? 0}
                      onChange={(v) => setMin({ ...min, [a]: v })}
                    />
                  </label>
                  <label>
                    <span className="sr-only">Maximum {a}</span>
                    <PercentInput
                      value={max[a] ?? 1}
                      onChange={(v) => setMax({ ...max, [a]: v })}
                    />
                  </label>
                  <label>
                    <span className="sr-only">Facteur {a}</span>
                    <input
                      type="number"
                      min="0"
                      step="any"
                      value={factors[a] ?? 1}
                      onChange={(e) =>
                        setFactors({ ...factors, [a]: Number(e.target.value) })
                      }
                    />
                  </label>
                  <label>
                    <span className="sr-only">Précédent {a}</span>
                    <PercentInput
                      value={previous[a] ?? 0}
                      onChange={(v) => setPrevious({ ...previous, [a]: v })}
                    />
                  </label>
                </div>
              ))}
            </div>
            <label className="check">
              <input
                type="checkbox"
                checked={useFactors}
                onChange={(e) => setUseFactors(e.target.checked)}
              />{" "}
              Utiliser les facteurs d’exposition déclarés.
            </label>
            <div className="form-grid three">
              <label>
                Exposition minimale
                <input
                  type="number"
                  step="any"
                  min="0"
                  value={minExposure}
                  onChange={(e) => setMinExposure(e.target.value)}
                />
              </label>
              <label>
                Exposition maximale
                <input
                  type="number"
                  step="any"
                  min="0"
                  value={maxExposure}
                  onChange={(e) => setMaxExposure(e.target.value)}
                />
              </label>
              {mode === "single" && (
                <label>
                  Turnover maximal (%)
                  <input
                    type="number"
                    min="0"
                    max="100"
                    step="any"
                    value={turnover}
                    onChange={(e) => setTurnover(e.target.value)}
                  />
                </label>
              )}
              <label>
                Taux sans risque annuel (%)
                <PercentInput
                  value={riskFree}
                  min={-99.999}
                  onChange={setRiskFree}
                />
              </label>
              <label>
                Aversion au risque
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={riskAversion}
                  onChange={(e) => setRiskAversion(Number(e.target.value))}
                />
              </label>
              <label>
                Confiance CVaR (%)
                <PercentInput value={cvar} onChange={setCvar} />
              </label>
              <label>
                Séances par an
                <input
                  type="number"
                  min="1"
                  max="366"
                  value={annualization}
                  onChange={(e) => setAnnualization(Number(e.target.value))}
                />
              </label>
            </div>
          </details>
          <div className="warning">
            <div>
              <strong>Estimations et simulations</strong>
              <p>
                Les estimations ponctuelles décrivent l’échantillon utilisé ;
                elles ne sont pas une performance réalisée. Les simulations
                historiques supposent la disponibilité des données et exécutent
                les ordres à la séance suivante. Les données peuvent être
                révisées et les indices ne sont pas négociables.
              </p>
            </div>
          </div>
        </div>
        <div className="optimizer-results">
          <div className="panel builder-section">
            <div className="panel-heading">
              <div>
                <span className="section-kicker">REGISTRE LOCAL</span>
                <h2>Optimisations enregistrées</h2>
                <p>
                  Choisissez un résultat, puis cochez les autres méthodes à
                  comparer.
                </p>
              </div>
              <button
                className="icon-button"
                aria-label="Actualiser les optimisations"
                onClick={() => { cache.current.clear(); setReload((x) => x + 1); }}
              >
                <RefreshCw size={16} />
              </button>
            </div>
            <label>Rechercher une optimisation
              <input value={query} onChange={(e) => setQuery(e.target.value)} />
            </label>
            <div className="optimization-list">
              {list.map((r) => (
                <div className="library-item" key={r.id}>
                  <label className="compare-check">
                    <input
                      type="checkbox"
                      aria-label={`Comparer ${r.name}`}
                      checked={r.id === primary || compare.includes(r.id)}
                      disabled={
                        r.id === primary ||
                        (!compare.includes(r.id) &&
                          compare.filter((x) => x !== primary).length >= 11)
                      }
                      onChange={(e) =>
                        setCompare((x) =>
                          e.target.checked
                            ? [...x, r.id]
                            : x.filter((v) => v !== r.id),
                        )
                      }
                    />
                  </label>
                  <button
                    className={`experiment ${primary === r.id ? "selected" : ""}`}
                    onClick={() => setPrimary(r.id)}
                  >
                    <span className="experiment-icon">
                      <Plus size={15} />
                    </span>
                    <span className="experiment-text">
                      <strong>{r.name}</strong>
                      <small>
                        {object(r.config).mode === "historical"
                          ? "Historique · simulation"
                          : "Ponctuel · estimation"}
                      </small>
                    </span>
                  </button>
                </div>
              ))}
              {!list.length && (
                <p className="helper">Aucune optimisation enregistrée.</p>
              )}
            </div>
          </div>
          {primary && requestKey !== key ? (
            <p className="no-data">Chargement des résultats…</p>
          ) : (
            selected && (
              <>
                <div className="detail-title optimizer-title">
                  <div>
                    <div className="breadcrumb">RÉSULTAT / {selected.id}</div>
                    <h2>{selected.name}</h2>
                    <a href={`#optimizer/${selected.id}`}>Lien vers cette optimisation</a>
                    <DownloadExperiment id={selected.id} />
                    <div className="detail-meta">
                      <span className="badge">
                        {isHistorical
                          ? "SIMULATION HISTORIQUE"
                          : "ESTIMATION SUR ÉCHANTILLON"}
                      </span>
                      <span>
                        {String(selectedConfig.start)} →{" "}
                        {String(selectedConfig.end)} ·{" "}
                        {String(selectedConfig.currency)}
                      </span>
                    </div>
                  </div>
                </div>
                {historyRecords.length > 0 && estimationRecords.length > 0 && (
                  <p className="comparison-note">
                    Les estimations ponctuelles et les simulations historiques
                    sont affichées séparément.
                  </p>
                )}
                {isHistorical ? (
                  <Analytics
                    key={selected.id}
                    primary={selected}
                    compareIds={historyRecords
                      .filter((r) => r.id !== selected.id)
                      .map((r) => r.id)}
                  />
                ) : (
                  <>
                    <div className="comparison-note">
                      Estimations calculées sur l’échantillon d’apprentissage :
                      rendement annualisé arithmétique et volatilité estimée,
                      sans exécution.{" "}
                      {estimationRecords.length > 1 &&
                        !comparable &&
                        "Les données ou paramètres de période diffèrent : graphiques comparatifs désactivés."}
                    </div>
                    <section className="panel analytics-panel">
                      <div className="panel-heading">
                        <div>
                          <span className="section-kicker">
                            ESTIMATIONS · SKFOLIO
                          </span>
                          <h3>Allocations comparées</h3>
                          <p>
                            Contributions absolues à la volatilité annualisée.
                          </p>
                        </div>
                      </div>
                      <div className="table-scroll">
                        <table>
                          <thead>
                            <tr>
                              <th>Méthode</th>
                              <th>Rendement estimé</th>
                              <th>Volatilité estimée</th>
                              <th>Période d’estimation</th>
                            </tr>
                          </thead>
                          <tbody>
                            {estimationRecords.map((r) => (
                              <tr key={r.id}>
                                <th>{r.name}</th>
                                <td>
                                  {number(
                                    object(r.result).expected_return,
                                    true,
                                  )}
                                </td>
                                <td>
                                  {number(object(r.result).volatility, true)}
                                </td>
                                <td>
                                  {String(object(r.config).start)} →{" "}
                                  {String(object(r.config).end)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </section>
                    {comparable && (
                      <>
                        <section className="panel analytics-panel">
                          <h3>Pondérations optimales</h3>
                          {plot(bars("weights"))}
                        </section>
                        <section className="panel analytics-panel">
                          <h3>Contributions au risque</h3>
                          <p className="helper">
                            Contribution absolue à la volatilité estimée ; elle
                            peut être négative.
                          </p>
                          {plot(bars("risk_contributions"))}
                        </section>
                      </>
                    )}
                    {frontierData.length > 0 && (
                      <section className="panel analytics-panel">
                        <h3>Frontière efficiente</h3>
                        <p className="helper">
                          Estimation sur échantillon · axe horizontal :
                          volatilité · axe vertical : rendement.
                        </p>
                        {plot(frontierData, true)}
                      </section>
                    )}
                    <details className="panel advanced">
                      <summary>
                        Simuler cette allocation{" "}
                        <span>Backtest hors échantillon</span>
                      </summary>
                      <p className="helper">
                        L’allocation figée est simulée en buy & hold. Choisissez
                        une période commençant après la fin de l’estimation. Le
                        résultat sera enregistré comme backtest.
                      </p>
                      <div className="form-grid three">
                        <DateRange start={backtestStart} end={backtestEnd} suffix=" du backtest"
                          onStart={setBacktestStart} onEnd={setBacktestEnd} />
                        <label>
                          Frais du backtest (%)
                          <PercentInput
                            value={backtestFees}
                            max={99.999}
                            onChange={setBacktestFees}
                          />
                        </label>
                      </div>
                      <Button
                        disabled={backtestBusy}
                        onClick={() => void backtest()}
                      >
                        <Play size={15} />
                        {backtestBusy
                          ? "Backtest en cours…"
                          : "Lancer le backtest"}
                      </Button>
                    </details>
                  </>
                )}
                {selected.warnings.map((w, i) => (
                  <p className="helper" key={i}>
                    ⚠ {w}
                  </p>
                ))}
              </>
            )
          )}
        </div>
      </div>
    </div>
  );
}
