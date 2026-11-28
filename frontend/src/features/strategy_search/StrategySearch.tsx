import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Play, Plus, Save, X } from "lucide-react";
import type { Data } from "plotly.js";
import {
  getExperiment,
  getFamilies,
  listSearches,
  listStrategies,
  runSearch,
  saveStrategy,
  type Backtest,
  type Experiment,
  type Family,
  type MetricConstraint,
  type SearchConfig,
  type Strategy,
  type StudyBase,
} from "../../api/client";
import { Button } from "../../components/ui/button";
import { PercentInput } from "../../components/PercentInput";
import SeriesSearch from "../../components/SeriesSearch";
import { number, object, series } from "../experiments/data";
import DownloadExperiment from "../../components/DownloadExperiment";
const Chart = lazy(() => import("../experiments/Chart"));
type Objective = NonNullable<SearchConfig["objectives"]>[number];
const objectiveLabels: Record<Objective, string> = {
  cagr: "CAGR",
  sharpe: "Sharpe",
  sortino: "Sortino",
  calmar: "Calmar",
  max_drawdown: "Drawdown maximal",
  volatility: "Volatilité",
  turnover: "Turnover",
  turnover_annualized: "Turnover annualisé",
  rebalance_dates: "Dates d’arbitrage",
  rebalance_dates_annualized: "Arbitrages annualisés",
};
const choices = Object.keys(objectiveLabels) as Objective[];
const baseDefault = (): StudyBase => ({
  currency: "USD",
  allow_index_proxy: false,
  calendar_policy: "strict",
  fee_rate: 0,
  initial_cash: 1000000,
  initial_weights: {},
  strategy: { name: "sma", frequency: "monthly", availability_lag: 1 },
});
type Period = "research" | "validation" | "test";
type Trial = {
  id: number;
  status: string;
  parameters: Record<string, unknown>;
  research?: Record<string, unknown> | null;
  validation?: Record<string, unknown> | null;
  error?: string | null;
  worst_rank?: number;
  charts?: Record<string, unknown>;
  effective_config?: StudyBase;
};
function asTrials(value: unknown): Trial[] {
  return Array.isArray(value)
    ? (value.filter(
        (x) => typeof x?.id === "number" && typeof x?.status === "string",
      ) as Trial[])
    : [];
}
function parseValues(path: string, text: string): (string | number | null)[] {
  return text
    .split(",")
    .map((v) => v.trim())
    .filter(Boolean)
    .map((v) => {
      if (path === "strategy.frequency" || path === "strategy.name") return v;
      if (v === "null" && path === "strategy.params.absolute_window")
        return null;
      const n = Number(v);
      if (!Number.isFinite(n))
        throw new Error(`Valeur numérique invalide : ${v}`);
      return n;
    });
}
const plot = (data: Partial<Data>[], heatmap = false, percent = false) =>
  data.length ? (
    <Suspense fallback={<p className="no-data">Chargement du graphique…</p>}>
      <Chart data={data} heatmap={heatmap} percent={percent} height={300} />
    </Suspense>
  ) : (
    <p className="no-data">Données indisponibles pour cette sélection.</p>
  );
export default function StrategySearch({
  onCreateStrategy,
  initialId = "",
}: {
  onCreateStrategy: () => void;
  initialId?: string;
}) {
  const loaded = useRef<Experiment | null>(null);
  const [draftQuery, setDraftQuery] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [families, setFamilies] = useState<Family[]>([]),
    [drafts, setDrafts] = useState<Experiment[]>([]),
    [searches, setSearches] = useState<Experiment[]>([]);
  const [reload, setReload] = useState(0),
    [base, setBase] = useState<StudyBase>(baseDefault),
    [draftId, setDraftId] = useState("");
  const [name, setName] = useState("Recherche stratégie"),
    [protocol, setProtocol] = useState(""),
    [method, setMethod] = useState<"grid" | "optuna">("grid"),
    [nTrials, setNTrials] = useState(8),
    [seed, setSeed] = useState(0);
  const [allocationMode, setAllocationMode] = useState(false);
  const [allocationStep, setAllocationStep] = useState(.05);
  const [maxAssets, setMaxAssets] = useState(10);
  const [weightBounds, setWeightBounds] = useState<Record<string, {min: number; max: number}>>({});
  const [classesJson, setClassesJson] = useState('{}');
  const [profilesJson, setProfilesJson] = useState('{}');
  const [rebalance, setRebalance] = useState<'monthly' | 'quarterly' | 'yearly'>('quarterly');
  const [riskFree, setRiskFree] = useState(0);
  const [objectives, setObjectives] = useState<Objective[]>(["cagr"]);
  const [periods, setPeriods] = useState<Record<Period, [string, string]>>({
    research: ["", ""],
    validation: ["", ""],
    test: ["", ""],
  });
  const [rows, setRows] = useState<{ path: string; values: string }[]>([
    { path: "strategy.params.window", values: "20, 50" },
  ]);
  const [rules, setRules] = useState<
    {
      metric: MetricConstraint["metric"];
      op: MetricConstraint["op"];
      value: string;
    }[]
  >([]);
  const [selectedId, setSelectedId] = useState(initialId),
    [detail, setDetail] = useState<Experiment | null>(null),
    [trialId, setTrialId] = useState<number | null>(null),
    [statusFilter, setStatusFilter] = useState("all"),
    [sort, setSort] = useState("rank"),
    [phase, setPhase] = useState<"research" | "validation">("validation");
  const [metric, setMetric] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  useEffect(() => {
    let active = true;
    getFamilies()
      .then((f) => {
        if (active) {
          setFamilies(f);
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      listSearches(searchQuery).then((items) => {
        if (!active) return;
        setSearches(items);
        setSelectedId((id) => id || items[0]?.id || "");
      }).catch((e) => { if (active) setError(e.message); });
    }, searchQuery ? 250 : 0);
    return () => { active = false; clearTimeout(timer); };
  }, [searchQuery, reload]);
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      listStrategies(draftQuery).then((items) => {
        if (active) setDrafts(items);
      }).catch((e) => { if (active) setError(e.message); });
    }, draftQuery ? 250 : 0);
    return () => { active = false; clearTimeout(timer); };
  }, [draftQuery, reload]);
  useEffect(() => {
    if (!selectedId || loaded.current?.id === selectedId) return;
    let active = true;
    getExperiment(selectedId)
      .then((r) => {
        if (active) {
          setDetail(r);
          loaded.current = r;
          setTrialId(null);
          setCompared([]);
          setMetric("");
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [selectedId, reload]);
  const strategy = base.strategy!,
    family = families.find((f) => f.name === strategy?.name);
  const paths = [
    "strategy.frequency",
    ...(family
      ? Object.keys(family.parameters).map((k) => `strategy.params.${k}`)
      : []),
    ...Object.keys(base.initial_weights).map((id) => `initial_weights.${id}`),
  ];
  const addAsset = (id: string) =>
    setBase((b) => ({
      ...b,
      initial_weights: { ...b.initial_weights, [id]: 0 },
    }));
  const loadDraft = async (id: string) => {
    setDraftId(id);
    if (!id) {
      setBase(baseDefault());
      setRows([]);
      return;
    }
    try {
      const rec = await getExperiment(id);
      const saved = object(object(rec.result).backtest_config);
      const st = { ...base.strategy, ...rec.config } as Strategy;
      if (Object.keys(saved).length) {
        const { start, end, decisions, ...rest } = saved;
        void start;
        void end;
        void decisions;
        setBase({ ...baseDefault(), ...rest, strategy: st } as StudyBase);
      } else setBase((b) => ({ ...b, strategy: st }));
      setRows([]);
      setNotice(
        "Stratégie chargée. Vérifiez ses actifs et les paramètres de recherche.",
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur de chargement");
    }
  };
  const run = async () => {
    setError("");
    setNotice("");
    try {
      if (!name.trim() || !protocol.trim())
        throw new Error("Indiquez un nom et un protocole.");
      if ((!allocationMode && !base.strategy) || !Object.keys(base.initial_weights).length)
        throw new Error("Choisissez une stratégie et au moins un actif.");
      if (!objectives.length)
        throw new Error("Choisissez au moins un objectif.");
      const space: SearchConfig["space"] = {};
      for (const row of allocationMode ? [] : rows) {
        if (!row.path || row.path in space)
          throw new Error("Les paramètres doivent être distincts.");
        const values = parseValues(row.path, row.values);
        if (!values.length)
          throw new Error("Chaque paramètre doit avoir des valeurs.");
        space[row.path] = values;
      }
      if (!allocationMode && !Object.keys(space).length)
        throw new Error("Ajoutez au moins un paramètre à optimiser.");
      const constraints = rules.map((r) => {
        if (!r.value.trim() || !Number.isFinite(Number(r.value)))
          throw new Error("Chaque contrainte nécessite une valeur numérique.");
        return { metric: r.metric, op: r.op, value: Number(r.value) };
      });
      const config: SearchConfig = {
        base_config: allocationMode ? { ...base, strategy: null, rebalance } : base,
        ...(allocationMode ? { allocation: {step: allocationStep, max_assets: Math.min(maxAssets, Object.keys(base.initial_weights).length), assets: weightBounds, classes: JSON.parse(classesJson)}, profiles: JSON.parse(profilesJson) } : {}),
        space,
        periods,
        protocol: protocol.trim(),
        method: allocationMode ? "auto" : method,
        n_trials: !allocationMode && method === "optuna" ? nTrials : null,
        seed,
        objectives,
        constraints,
        annualization: 252,
        risk_free: riskFree,
        evaluate_test: false,
      };
      setBusy(true);
      const result = await runSearch(name.trim(), config);
      loaded.current = result;
      setSelectedId(result.id);
      setDetail(result);
      setTrialId(null);
      setReload((v) => v + 1);
      setNotice("Recherche enregistrée. Le test final est resté fermé.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur de recherche");
    } finally {
      setBusy(false);
    }
  };
  const data = object(detail?.result),
    trialList = asTrials(data.trials),
    selected =
      trialList.find((t) => t.id === trialId) ??
      trialList.find((t) => t.id === data.selected) ??
      trialList[0];
  const pareto = Array.isArray(data.pareto) ? (data.pareto as number[]) : [];
  const objectiveNames = Object.keys(object(data.objectives));
  const chosenMetric = objectiveNames.includes(metric)
    ? metric
    : (objectiveNames[0] ?? "cagr");
  const filtered = useMemo(
    () =>
      trialList
        .filter((t) => statusFilter === "all" || t.status === statusFilter)
        .sort((a, b) =>
          sort === "rank"
            ? (a.worst_rank ?? Infinity) - (b.worst_rank ?? Infinity) ||
              a.id - b.id
            : sort === "id"
              ? a.id - b.id
              : (typeof b.validation?.[sort] === "number"
                  ? (b.validation[sort] as number)
                  : -Infinity) -
                  (typeof a.validation?.[sort] === "number"
                    ? (a.validation[sort] as number)
                    : -Infinity) || a.id - b.id,
        ),
    [trialList, statusFilter, sort],
  );
  const [heatParam, setHeatParam] = useState("");
  const [heatSecond, setHeatSecond] = useState("");
  const [paretoX, setParetoX] = useState("");
  const [paretoY, setParetoY] = useState("");
  const [compared, setCompared] = useState<number[]>([]);
  const sensitivityRows = (
    Array.isArray(data.sensitivity) ? data.sensitivity : []
  ).map(object);
  const parameterNames = Object.keys(object(data.space));
  const hp = parameterNames.includes(heatParam) ? heatParam : parameterNames[0];
  const heatEntries = sensitivityRows.filter((x) => x.parameter === hp);
  const heat1d: Partial<Data>[] = heatEntries.length
    ? [
        {
          type: "heatmap",
          x: heatEntries.map((x) => String(x.value)),
          y: [chosenMetric],
          z: [
            heatEntries.map((x) => {
              const v = object(x.validation_median)[chosenMetric];
              return typeof v === "number" ? v : null;
            }),
          ],
          colorscale: "Viridis",
          hovertemplate: "%{x}<br>médiane : %{z:.4f}<extra></extra>",
        },
      ]
    : [];
  const second =
    parameterNames.includes(heatSecond) && heatSecond !== hp ? heatSecond : "";
  const cells = (
    Array.isArray(data.heatmap_cells) ? data.heatmap_cells : []
  ).map(object);
  const xs = (object(data.space)[hp] as unknown[] | undefined) ?? [];
  const ys = second
    ? ((object(data.space)[second] as unknown[] | undefined) ?? [])
    : [];
  const matches = (x: unknown, y: unknown) =>
    cells.filter(
      (c) =>
        object(c.parameters)[hp] === x && object(c.parameters)[second] === y,
    );
  const ambiguous =
    !!second && xs.some((x) => ys.some((y) => matches(x, y).length > 1));
  const heat: Partial<Data>[] =
    second && !ambiguous
      ? [
          {
            type: "heatmap",
            x: xs.map(String),
            y: ys.map(String),
            z: ys.map((y) =>
              xs.map((x) => {
                const value = object(matches(x, y)[0]?.validation)[
                  chosenMetric
                ];
                return typeof value === "number" ? value : null;
              }),
            ),
            colorscale: "Viridis",
            hovertemplate:
              "%{x} / %{y}<br>validation : %{z:.4f}<extra></extra>",
          },
        ]
      : second
        ? []
        : heat1d;
  const complete = trialList.filter((t) => t.status === "complete");
  const ox = objectiveNames.includes(paretoX) ? paretoX : objectiveNames[0],
    oy =
      objectiveNames.includes(paretoY) && paretoY !== ox
        ? paretoY
        : objectiveNames.find((x) => x !== ox);
  const paretoData: Partial<Data>[] =
    ox && oy
      ? ["Pareto", "Autres"].map((group): Partial<Data> => {
          const ts = complete.filter(
            (t) =>
              pareto.includes(t.id) === (group === "Pareto") &&
              typeof t.validation?.[ox] === "number" &&
              typeof t.validation?.[oy] === "number",
          );
          return {
            type: "scatter",
            mode: "markers",
            name: group,
            x: ts.map((t) => t.validation![ox] as number),
            y: ts.map((t) => t.validation![oy] as number),
            text: ts.map((t) => `Essai ${t.id}`),
            marker: {
              size: 10,
              color: group === "Pareto" ? "#6ed5a9" : "#7e9cde",
            },
            hovertemplate: `%{text}<br>${ox}: %{x:.4f}<br>${oy}: %{y:.4f}<extra></extra>`,
          };
        })
      : [];
  const charts = object(object(selected?.charts)[phase]),
    allocRows = Object.entries(object(charts.allocations)).sort(([a], [b]) =>
      a.localeCompare(b),
    );
  const assets = [
    ...new Set(allocRows.flatMap(([, r]) => Object.keys(object(r)))),
  ];
  const palette = ["#63d7ad", "#82a7ff", "#e3ba75", "#c496e7", "#ec8791"];
  const compareCurves: Partial<Data>[] = [
    selected,
    ...compared
      .map((id) => trialList.find((t) => t.id === id))
      .filter((t) => t && t.id !== selected?.id),
  ].flatMap((t, i) => {
    if (!t) return [];
    const points = series(object(object(t.charts)[phase]).base_100);
    return points.length
      ? [
          {
            type: "scatter" as const,
            mode: "lines" as const,
            name: `Essai ${t.id}`,
            x: points.map((x) => x[0]),
            y: points.map((x) => x[1]),
            line: { color: palette[i % palette.length] },
          },
        ]
      : [];
  });
  const allocations: Partial<Data>[] = assets.map((a, i) => ({
    type: "scatter",
    mode: "lines",
    stackgroup: "alloc",
    name: a,
    x: allocRows.map(([d]) => d),
    y: allocRows.map(([, r]) => object(r)[a] as number | null),
    line: { color: palette[i % palette.length] },
    fillcolor: palette[i % palette.length],
  }));
  const save = async () => {
    setError("");
    setNotice("");
    try {
      if (!detail || !selected) throw new Error("Sélectionnez un candidat.");
      const config = selected.effective_config;
      if (!config) throw new Error("Configuration effective indisponible pour cette ancienne recherche. Relancez-la avant de sauvegarder un candidat.");
      if (config.allocation_optimizer)
        throw new Error(
          "La sauvegarde des règles d’optimisation d’allocation n’est pas disponible dans le Strategy Builder.",
        );
      if (!config.strategy)
        throw new Error(
          "Ce candidat ne contient pas de stratégie sauvegardable.",
        );
      const { allocation_optimizer, ...rest } = config;
      void allocation_optimizer;
      const bounds = object(data.periods).validation;
      if (!Array.isArray(bounds) || bounds.length !== 2)
        throw new Error("Période de validation indisponible.");
      const backtest = {
        ...rest,
        start: String(bounds[0]),
        end: String(bounds[1]),
        strategy: config.strategy,
      } as Backtest;
      const saved = await saveStrategy({
        name: `${detail.name.slice(0, 65)} · essai ${selected.id}`,
        config: config.strategy,
        backtest,
      });
      setNotice(
        `Stratégie enregistrée (${saved.id}). La période de validation est préremplie ; le test final reste fermé.`,
      );
      setReload((x) => x + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur de sauvegarde");
    }
  };
  return (
    <div>
      <div className="builder-top">
        <div>
          <div className="eyebrow">
            <span /> STRATEGY LAB{" "}
            <span className="eyebrow-muted"> / STRATEGY OPTIMIZER</span>
          </div>
          <h1>Strategy Optimizer</h1>
          <p>
            Explorez les paramètres sur des périodes chronologiques séparées.
          </p>
        </div>
        <Button className="primary" disabled={busy} onClick={() => void run()}>
          <Play size={15} />
          {busy ? "Recherche en cours…" : "Lancer la recherche"}
        </Button>
      </div>
      {error && (
        <div className="builder-alert error" role="alert">
          {error}
        </div>
      )}
      {notice && (
        <div className="builder-alert success" role="status">
          {notice}
        </div>
      )}
      <div className="optimizer-layout">
        <div className="optimizer-form">
          <section className="panel builder-section">
            <div className="step">
              <span>01</span>
              <div>
                <h2>Stratégie & univers</h2>
                <p>Chargez un brouillon ou configurez une nouvelle règle.</p>
              </div>
            </div>
            <label className="check"><input type="checkbox" checked={allocationMode} onChange={(e) => setAllocationMode(e.target.checked)} /> Rechercher des allocations fixes</label>
            <div className="form-grid">
              <label>
                Nom de la recherche
                <input
                  value={name}
                  maxLength={100}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              {!allocationMode && <><label>
                Rechercher une stratégie
                <input value={draftQuery} onChange={(e) => setDraftQuery(e.target.value)} />
              </label>
              <label>
                Stratégie enregistrée
                <select
                  value={draftId}
                  onChange={(e) => void loadDraft(e.target.value)}
                >
                  <option value="">Nouvelle configuration</option>
                  {drafts.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Famille
                <select
                  value={strategy?.name ?? ""}
                  onChange={(e) => {
                    const f = families.find((x) => x.name === e.target.value);
                    setBase((b) => ({
                      ...b,
                      strategy: {
                        name: e.target.value as Strategy["name"],
                        frequency: "monthly",
                        availability_lag: 1,
                        params: f?.parameters as Strategy["params"],
                      },
                    }));
                    setRows([]);
                    setDraftId("");
                  }}
                >
                  {families.map((f) => (
                    <option key={f.name} value={f.name}>
                      {f.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Fréquence
                <select
                  value={strategy?.frequency ?? "monthly"}
                  onChange={(e) =>
                    setBase((b) => ({
                      ...b,
                      strategy: {
                        ...b.strategy!,
                        frequency: e.target.value as Strategy["frequency"],
                      },
                    }))
                  }
                >
                  {family?.frequency.map((f) => (
                    <option key={f}>{f}</option>
                  ))}
                </select>
              </label></>}
            </div>
            {!allocationMode && <><p className="helper">
              {family?.description} Les paramètres non recherchés utilisent
              leurs valeurs par défaut ou celles du brouillon chargé.
            </p>
            <details className="advanced">
              <summary>Paramètres fixes de la stratégie</summary>
              <div className="form-grid">
                {Object.entries(family?.parameters ?? {}).map(
                  ([key, value]) => (
                    <label key={key}>
                      {key}
                      {key === "allocation" || key === "max_allocation" ? (
                        <PercentInput
                          value={strategy.params?.[key] ?? (value as number)}
                          onChange={(v) =>
                            setBase((b) => ({
                              ...b,
                              strategy: {
                                ...b.strategy!,
                                params: { ...b.strategy!.params, [key]: v },
                              },
                            }))
                          }
                        />
                      ) : (
                        <input
                          type="number"
                          step={
                            key.includes("window") || key === "annualization"
                              ? "1"
                              : "any"
                          }
                          value={
                            strategy.params?.[key] ??
                            (value === null ? "" : (value as number))
                          }
                          onChange={(e) =>
                            setBase((b) => ({
                              ...b,
                              strategy: {
                                ...b.strategy!,
                                params: {
                                  ...b.strategy!.params,
                                  [key]:
                                    e.target.value === ""
                                      ? null
                                      : Number(e.target.value),
                                },
                              },
                            }))
                          }
                        />
                      )}
                    </label>
                  ),
                )}
              </div>
            </details>
            </> }
            <SeriesSearch
              selected={Object.keys(base.initial_weights)}
              onSelect={addAsset}
            />
            <div className="asset-table">
              {Object.entries(base.initial_weights).map(([id, w]) => (
                <div className="asset-row" key={id}>
                  <span>{id}</span>
                  {allocationMode ? <><label>Min (%)<PercentInput value={weightBounds[id]?.min ?? 0} onChange={(v) => setWeightBounds(b => ({...b, [id]: {min: v, max: b[id]?.max ?? 1}}))} /></label><label>Max (%)<PercentInput value={weightBounds[id]?.max ?? 1} onChange={(v) => setWeightBounds(b => ({...b, [id]: {min: b[id]?.min ?? 0, max: v}}))} /></label></> : <label>
                    <span className="sr-only">Poids de {id} (%)</span>
                    <PercentInput
                      value={w}
                      onChange={(v) =>
                        setBase((b) => ({
                          ...b,
                          initial_weights: { ...b.initial_weights, [id]: v },
                        }))
                      }
                    />
                  </label>}
                  <button
                    aria-label={`Retirer ${id}`}
                    onClick={() => {
                      setBase((b) => {
                        const weights = { ...b.initial_weights };
                        delete weights[id];
                        return { ...b, initial_weights: weights };
                      });
                      setWeightBounds((old) => {
                        const next = { ...old };
                        delete next[id];
                        return next;
                      });
                    }}
                  >
                    <X size={15} />
                  </button>
                </div>
              ))}
            </div>
            <div className="form-grid">
              <label>
                Devise
                <input
                  value={base.currency}
                  maxLength={3}
                  onChange={(e) =>
                    setBase((b) => ({
                      ...b,
                      currency: e.target.value.toUpperCase(),
                    }))
                  }
                />
              </label>
              <label>
                Frais (%)
                <PercentInput
                  value={base.fee_rate}
                  max={99.999}
                  onChange={(fee_rate) => setBase((b) => ({ ...b, fee_rate }))}
                />
              </label>
            </div>
            <label className="check">
              <input
                type="checkbox"
                checked={base.allow_index_proxy}
                onChange={(e) =>
                  setBase((b) => ({
                    ...b,
                    allow_index_proxy: e.target.checked,
                  }))
                }
              />{" "}
              Autoriser les indices comme proxies non négociables.
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={base.availability === "assumed_next_session"}
                onChange={(e) =>
                  setBase((b) => ({
                    ...b,
                    availability: e.target.checked
                      ? "assumed_next_session"
                      : null,
                  }))
                }
              />{" "}
              Accepter l’hypothèse de disponibilité (requise pour les règles
              actives).
            </label>
            <button className="back-link" onClick={onCreateStrategy}>
              Ouvrir le Strategy Builder pour configurer une nouvelle stratégie
            </button>
          </section>
          <section className="panel builder-section">
            <div className="step">
              <span>02</span>
              <div>
                <h2>Paramètres & objectifs</h2>
                <p>
                  Valeurs discrètes séparées par des virgules ; les fractions
                  utilisent 1 pour 100 %.
                </p>
              </div>
            </div>
            {allocationMode ? <div className="form-grid">
              <label>Pas (%)<PercentInput value={allocationStep} onChange={setAllocationStep} /></label>
              <label>Nombre maximum de lignes<input type="number" min="1" value={maxAssets} onChange={(e) => setMaxAssets(Number(e.target.value))} /></label>
              <label>Rééquilibrage<select value={rebalance} onChange={(e) => setRebalance(e.target.value as typeof rebalance)}><option value="monthly">Mensuel</option><option value="quarterly">Trimestriel</option><option value="yearly">Annuel</option></select></label>
              <label>Taux sans risque annuel (%)<PercentInput value={riskFree} onChange={setRiskFree} /></label>
              <label>Contraintes de classes (JSON)<textarea value={classesJson} onChange={(e) => setClassesJson(e.target.value)} /></label>
              <label>Profils de risque (JSON)<textarea value={profilesJson} onChange={(e) => setProfilesJson(e.target.value)} /></label>
            </div> : <>{rows.map((r, i) => (
              <div className="search-space-row" key={i}>
                <select
                  aria-label={`Paramètre ${i + 1}`}
                  value={r.path}
                  onChange={(e) =>
                    setRows((v) =>
                      v.map((x, j) =>
                        j === i ? { ...x, path: e.target.value } : x,
                      ),
                    )
                  }
                >
                  <option value="">Choisir</option>
                  {paths.map((p) => (
                    <option key={p}>{p}</option>
                  ))}
                </select>
                <input
                  aria-label={`Valeurs ${i + 1}`}
                  value={r.values}
                  placeholder="20, 50, 100"
                  onChange={(e) =>
                    setRows((v) =>
                      v.map((x, j) =>
                        j === i ? { ...x, values: e.target.value } : x,
                      ),
                    )
                  }
                />
                <button
                  aria-label={`Retirer paramètre ${i + 1}`}
                  onClick={() => setRows((v) => v.filter((_, j) => j !== i))}
                >
                  <X size={15} />
                </button>
              </div>
            ))}
            <Button
              onClick={() => setRows((v) => [...v, { path: "", values: "" }])}
            >
              <Plus size={14} /> Ajouter un paramètre
            </Button>
            </>}
            {!allocationMode && <div className="form-grid">
              <label>
                Méthode
                <select
                  value={method}
                  onChange={(e) => setMethod(e.target.value as typeof method)}
                >
                  <option value="grid">Grille exhaustive</option>
                  <option value="optuna">Optuna · TPE</option>
                </select>
              </label>
              {method === "optuna" && (
                <>
                  <label>
                    Nombre d’essais
                    <input
                      type="number"
                      min="1"
                      max="64"
                      value={nTrials}
                      onChange={(e) => setNTrials(Number(e.target.value))}
                    />
                  </label>
                  <label>
                    Graine
                    <input
                      type="number"
                      min="0"
                      value={seed}
                      onChange={(e) => setSeed(Number(e.target.value))}
                    />
                  </label>
                </>
              )}
            </div>
            }
            <div className="method-grid">
              {choices.map((o) => (
                <label key={o}>
                  <input
                    type="checkbox"
                    checked={objectives.includes(o)}
                    onChange={(e) =>
                      setObjectives((x) =>
                        e.target.checked ? [...x, o] : x.filter((v) => v !== o),
                      )
                    }
                  />
                  {objectiveLabels[o]}
                </label>
              ))}
            </div>
            <details className="advanced-search">
              <summary>Contraintes financières</summary>
              <p className="helper">
                Les seuils sont exprimés dans les unités du moteur : fractions
                pour les rendements et le turnover, nombres pour les ratios et
                dates.
              </p>
              {rules.map((r, i) => (
                <div className="search-space-row" key={i}>
                  <select
                    aria-label={`Métrique contrainte ${i + 1}`}
                    value={r.metric}
                    onChange={(e) =>
                      setRules((v) =>
                        v.map((x, j) =>
                          j === i
                            ? {
                                ...x,
                                metric: e.target
                                  .value as MetricConstraint["metric"],
                              }
                            : x,
                        ),
                      )
                    }
                  >
                    {[
                      ...choices,
                      "total_return",
                      "fees",
                      "max_exposure",
                      "min_exposure",
                    ].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                  <span className="constraint-input">
                    <select
                      aria-label={`Opérateur ${i + 1}`}
                      value={r.op}
                      onChange={(e) =>
                        setRules((v) =>
                          v.map((x, j) =>
                            j === i
                              ? {
                                  ...x,
                                  op: e.target.value as MetricConstraint["op"],
                                }
                              : x,
                          ),
                        )
                      }
                    >
                      <option value=">=">≥</option>
                      <option value="<=">≤</option>
                    </select>
                    <input
                      aria-label={`Seuil ${i + 1}`}
                      type="number"
                      step="any"
                      value={r.value}
                      onChange={(e) =>
                        setRules((v) =>
                          v.map((x, j) =>
                            j === i ? { ...x, value: e.target.value } : x,
                          ),
                        )
                      }
                    />
                  </span>
                  <button
                    aria-label={`Retirer contrainte ${i + 1}`}
                    onClick={() => setRules((v) => v.filter((_, j) => j !== i))}
                  >
                    <X size={15} />
                  </button>
                </div>
              ))}
              <Button
                onClick={() =>
                  setRules((v) => [
                    ...v,
                    { metric: "cagr", op: ">=", value: "" },
                  ])
                }
              >
                <Plus size={14} /> Ajouter une contrainte
              </Button>
            </details>
          </section>
          <section className="panel builder-section">
            <div className="step">
              <span>03</span>
              <div>
                <h2>Périodes & protocole</h2>
                <p>Trois périodes disjointes, dans l’ordre chronologique.</p>
              </div>
            </div>
            <div className="form-grid">
              <label>
                Protocole
                <input
                  value={protocol}
                  maxLength={120}
                  onChange={(e) => setProtocol(e.target.value)}
                  placeholder="Nom stable de l’étude"
                />
              </label>
              <label>
                Préchauffage (facultatif)
                <input
                  type="date"
                  value={base.warmup_start ?? ""}
                  onChange={(e) =>
                    setBase((b) => ({
                      ...b,
                      warmup_start: e.target.value || null,
                    }))
                  }
                />
              </label>
              {(["research", "validation", "test"] as Period[]).flatMap((p) =>
                ([0, 1] as const).map((i) => (
                  <label key={`${p}${i}`}>
                    {
                      {
                        research: "Recherche",
                        validation: "Validation",
                        test: "Test final",
                      }[p]
                    }{" "}
                    · {i ? "fin" : "début"}
                    <input
                      type="date"
                      value={periods[p][i]}
                      onChange={(e) =>
                        setPeriods((v) => ({
                          ...v,
                          [p]: i
                            ? [v[p][0], e.target.value]
                            : [e.target.value, v[p][1]],
                        }))
                      }
                    />
                  </label>
                )),
              )}
            </div>
            <div className="warning">
              <div>
                <strong>Test final fermé</strong>
                <p>
                  La recherche ne lit que recherche et validation. Le protocole
                  scelle la période finale ; cette interface ne l’ouvre pas. Les
                  données peuvent être révisées et ne sont pas garanties
                  disponibles à la date historique.
                </p>
              </div>
            </div>
          </section>
        </div>
        <div className="optimizer-results">
          <section className="panel builder-section">
            <div className="step">
              <span>04</span>
              <div>
                <h2>Recherches enregistrées</h2>
                <p>Ouvrez une recherche existante sans la relancer.</p>
              </div>
            </div>
            <label>Rechercher une recherche
              <input value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} />
            </label>
            <select
              aria-label="Recherche enregistrée"
              value={selectedId}
              onChange={(e) => {
                const id = e.target.value;
                setDetail(loaded.current?.id === id ? loaded.current : null);
                setSelectedId(id);
              }}
            >
              <option value="">Choisir une recherche</option>
              {searches.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name} · {r.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </section>
          {selectedId && !detail && <p className="no-data">Chargement…</p>}
          {detail && (
            <>
              <div className="detail-title optimizer-title">
                <div>
                  <div className="breadcrumb">RECHERCHE / {detail.id}</div>
                  <h2>{detail.name}</h2>
                  <a href={`#strategy-search/${detail.id}`}>Lien vers cette recherche</a>
                  <DownloadExperiment id={detail.id} />
                  <div className="detail-meta">
                    <span className="badge">{String(data.method ?? "—")}</span>
                    {data.coverage === "best_found" && <span>Meilleur résultat trouvé · {String(data.screened_candidates ?? data.distinct_candidates ?? 0)} allocations explorées · {String(data.distinct_candidates ?? 0)} confirmées par BT</span>}
                    <span>
                      Protocole :{" "}
                      {String(
                        object(data.protocol).name ??
                          object(detail.config).protocol ??
                          "—",
                      )}
                    </span>
                    <span>
                      Test final :{" "}
                      {data.final_test
                        ? "résultat enregistré"
                        : "fermé / non évalué"}
                    </span>
                  </div>
                </div>
              </div>
              <div className="comparison-note">
                La sélection proposée par le moteur utilise le front de Pareto
                en validation et les rangs en recherche et validation. Les
                résultats sont descriptifs, sans garantie de disponibilité
                historique.
              </div>
              <section className="panel analytics-panel">
                <h3>Classement des candidats</h3>
                <div className="search-filters">
                  <label>
                    Statut
                    <select
                      value={statusFilter}
                      onChange={(e) => setStatusFilter(e.target.value)}
                    >
                      <option value="all">Tous</option>
                      <option value="complete">Terminés</option>
                      <option value="rejected">Rejetés</option>
                      <option value="failed">Échoués</option>
                    </select>
                  </label>
                  <label>
                    Trier
                    <select
                      value={sort}
                      onChange={(e) => setSort(e.target.value)}
                    >
                      <option value="rank">Rang du moteur</option>
                      <option value="id">Identifiant</option>
                      {objectiveNames.map((m) => (
                        <option key={m} value={m}>
                          {m} · décroissant
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="table-scroll candidate-table">
                  <table>
                    <thead>
                      <tr>
                        <th>Comparer</th>
                        <th>Essai</th>
                        <th>Statut</th>
                        <th>Paramètres</th>
                        <th>Rang</th>
                        {objectiveNames.map((m) => (
                          <th key={m}>{m} · validation</th>
                        ))}
                        <th>Motif</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filtered.map((t) => (
                        <tr
                          key={t.id}
                          className={
                            selected?.id === t.id ? "trial-selected" : ""
                          }
                          onClick={() => setTrialId(t.id)}
                        >
                          <td>
                            <input
                              type="checkbox"
                              aria-label={`Comparer l’essai ${t.id}`}
                              checked={compared.includes(t.id)}
                              disabled={t.status !== "complete"}
                              onClick={(e) => e.stopPropagation()}
                              onChange={(e) =>
                                setCompared((old) =>
                                  e.target.checked
                                    ? [...old, t.id]
                                    : old.filter((id) => id !== t.id),
                                )
                              }
                            />
                          </td>
                          <td>
                            <button onClick={() => setTrialId(t.id)}>
                              #{t.id}
                              {t.id === data.selected ? " ★" : ""}
                              {pareto.includes(t.id) ? " ◇" : ""}
                            </button>
                          </td>
                          <td>{t.status}</td>
                          <td>
                            {Object.entries(object(t.parameters))
                              .map(([k, v]) => `${k}=${String(v)}`)
                              .join(" · ")}
                          </td>
                          <td>{number(t.worst_rank)}</td>
                          {objectiveNames.map((m) => (
                            <td key={m}>
                              {number(
                                t.validation?.[m],
                                [
                                  "cagr",
                                  "volatility",
                                  "max_drawdown",
                                  "turnover",
                                  "turnover_annualized",
                                ].includes(m),
                              )}
                            </td>
                          ))}
                          <td>{t.error ?? "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="helper">
                  ★ candidat retenu · ◇ front de Pareto · les échecs et rejets
                  sont conservés. Le tri par métrique est descriptif.
                </p>
              </section>
              <section className="panel analytics-panel">
                <h3>Sensibilité des paramètres</h3>
                <p className="helper">
                  Médiane de validation calculée par le moteur pour chaque
                  valeur ; cases absentes si aucun candidat admissible.
                </p>
                <div className="search-filters">
                  <label>
                    Paramètre
                    <select
                      value={hp ?? ""}
                      onChange={(e) => setHeatParam(e.target.value)}
                    >
                      {parameterNames.map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Objectif
                    <select
                      value={chosenMetric}
                      onChange={(e) => setMetric(e.target.value)}
                    >
                      {objectiveNames.map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                  </label>
                </div>
                {parameterNames.length > 1 && (
                  <label>
                    Deuxième paramètre
                    <select
                      value={second}
                      onChange={(e) => setHeatSecond(e.target.value)}
                    >
                      <option value="">Médiane par valeur</option>
                      {parameterNames
                        .filter((x) => x !== hp)
                        .map((x) => (
                          <option key={x}>{x}</option>
                        ))}
                    </select>
                  </label>
                )}
                {second && (
                  <p className="helper">
                    Cellules de validation enregistrées par le moteur : {hp} ×{" "}
                    {second}.{" "}
                    {ambiguous &&
                      "Plusieurs essais par cellule : choisissez la médiane à un paramètre."}
                  </p>
                )}
                {plot(heat, true)}
              </section>
              <section className="panel analytics-panel">
                <h3>Front de Pareto</h3>
                <p className="helper">
                  Objectifs de validation enregistrés par le moteur :{" "}
                  {ox ?? "—"} / {oy ?? "—"}. La sélection ne modifie pas le
                  protocole.
                </p>
                {ox && oy && (
                  <div className="search-filters">
                    <label>
                      Axe horizontal
                      <select
                        value={ox}
                        onChange={(e) => setParetoX(e.target.value)}
                      >
                        {objectiveNames
                          .filter((x) => x !== oy)
                          .map((x) => (
                            <option key={x}>{x}</option>
                          ))}
                      </select>
                    </label>
                    <label>
                      Axe vertical
                      <select
                        value={oy}
                        onChange={(e) => setParetoY(e.target.value)}
                      >
                        {objectiveNames
                          .filter((x) => x !== ox)
                          .map((x) => (
                            <option key={x}>{x}</option>
                          ))}
                      </select>
                    </label>
                  </div>
                )}
                {ox && oy ? (
                  plot(paretoData)
                ) : (
                  <p className="no-data">
                    Choisissez au moins deux objectifs lors de la recherche pour
                    afficher le front.
                  </p>
                )}
              </section>
              <section className="panel analytics-panel">
                <div className="panel-heading">
                  <div>
                    <h3>Candidat {selected ? `#${selected.id}` : "—"}</h3>
                    <p>
                      Courbes enregistrées pendant la recherche · pas de calcul
                      sur le test final
                    </p>
                  </div>
                  <Button
                    disabled={!selected || selected.status !== "complete"}
                    onClick={() => void save()}
                  >
                    <Save size={15} /> Sauvegarder comme stratégie
                  </Button>
                </div>
                <div className="search-filters">
                  <label>
                    Période
                    <select
                      value={phase}
                      onChange={(e) => setPhase(e.target.value as typeof phase)}
                    >
                      <option value="research">Recherche</option>
                      <option value="validation">Validation</option>
                    </select>
                  </label>
                </div>
                {compareCurves.length ? (
                  plot(compareCurves)
                ) : (
                  <p className="no-data">
                    Courbe non enregistrée pour cet essai. Les anciennes
                    recherches restent consultables sans relance.
                  </p>
                )}
                {compared.length > 0 && (
                  <p className="helper">
                    Seuls les candidats dont les courbes ont été enregistrées
                    sont affichés. Les allocations ci-dessous correspondent au
                    candidat sélectionné.
                  </p>
                )}
                <h3>Allocations historiques</h3>
                {allocations.length ? (
                  plot(allocations, false, true)
                ) : (
                  <p className="no-data">
                    Allocations non enregistrées pour cet essai.
                  </p>
                )}
                <p className="chart-note">
                  Poids des actifs ; la trésorerie n’est pas représentée.
                </p>
              </section>
              {Array.isArray(data.limitations) && (
                <div className="warning">
                  <div>
                    <strong>Limites</strong>
                    {data.limitations.map((x, i) => (
                      <p key={i}>{String(x)}</p>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
