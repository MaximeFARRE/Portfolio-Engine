import { useState } from "react";
import { Play, Plus, X } from "lucide-react";
import {
  getExperiment,
  getFamilies,
  listExperiments,
  runSearch,
  type Experiment,
  type MetricConstraint,
  type SearchConfig,
  type Strategy,
  type StudyBase,
} from "../../api/client";
import { isPercentMetric, object } from "../../ui/data";
import { Panel } from "../../ui/Panel";
import { PercentInput } from "../../ui/PercentInput";
import { SeriesSearch } from "../../ui/SeriesSearch";
import { useAsync } from "../../ui/useAsync";

type Objective = NonNullable<SearchConfig["objectives"]>[number];
type Period = "research" | "validation" | "test";

const OBJECTIVE_LABELS: Record<Objective, string> = {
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

const OBJECTIVES = Object.keys(OBJECTIVE_LABELS) as Objective[];
const CONSTRAINT_METRICS: MetricConstraint["metric"][] = [
  ...OBJECTIVES,
  "total_return",
  "fees",
  "max_exposure",
  "min_exposure",
];

const defaultBase = (): StudyBase => ({
  currency: "USD",
  allow_index_proxy: false,
  calendar_policy: "strict",
  fee_rate: 0,
  initial_cash: 1_000_000,
  initial_weights: {},
  strategy: { name: "sma", frequency: "monthly", availability_lag: 1 },
});

type RangeSpec = { min: number; max: number; step?: number };

function parseValues(path: string, text: string): (string | number | null)[] | RangeSpec {
  const trimmed = text.trim();
  const rangeMatch = trimmed.match(/^(-?\d+(?:\.\d+)?)\.\.(-?\d+(?:\.\d+)?)(?::(\d+(?:\.\d+)?))?$/);
  if (rangeMatch && path !== "strategy.frequency" && path !== "strategy.name") {
    const min = Number(rangeMatch[1]);
    const max = Number(rangeMatch[2]);
    const step = rangeMatch[3] !== undefined ? Number(rangeMatch[3]) : undefined;
    if (!Number.isFinite(min) || !Number.isFinite(max) || min >= max) {
      throw new Error(`Plage invalide : ${trimmed}`);
    }
    return step === undefined ? { min, max } : { min, max, step };
  }
  return trimmed
    .split(",")
    .map((v) => v.trim())
    .filter(Boolean)
    .map((v) => {
      if (path === "strategy.frequency" || path === "strategy.name") return v;
      if (v === "null" && path === "strategy.params.absolute_window") return null;
      const n = Number(v);
      if (!Number.isFinite(n)) throw new Error(`Valeur numérique invalide : ${v}`);
      return n;
    });
}

type ConstraintRow = { metric: MetricConstraint["metric"]; op: MetricConstraint["op"]; value: string };
type ClassRow = { name: string; assets: string[]; min: number; max: number };
type ProfileRow = { name: string; objective: Objective; constraints: ConstraintRow[] };

function parseConstraintRow(r: ConstraintRow): MetricConstraint {
  if (!r.value.trim() || !Number.isFinite(Number(r.value))) {
    throw new Error("Chaque contrainte nécessite une valeur numérique.");
  }
  const raw = Number(r.value);
  return { metric: r.metric, op: r.op, value: isPercentMetric(r.metric) ? raw / 100 : raw };
}

type FormState = {
  name: string;
  protocol: string;
  draftQuery: string;
  draftId: string;
  base: StudyBase;
  allocationMode: boolean;
  allocationStep: number;
  maxAssets: number;
  weightBounds: Record<string, { min: number; max: number }>;
  classRules: ClassRow[];
  profileRules: ProfileRow[];
  rebalance: "monthly" | "quarterly" | "yearly";
  method: "grid" | "optuna";
  nTrials: number;
  seed: number;
  riskFree: number;
  objectives: Objective[];
  periods: Record<Period, [string, string]>;
  rows: { path: string; values: string }[];
  rules: ConstraintRow[];
};

const initialForm = (): FormState => ({
  name: "Recherche stratégie",
  protocol: "",
  draftQuery: "",
  draftId: "",
  base: defaultBase(),
  allocationMode: false,
  allocationStep: 0.05,
  maxAssets: 10,
  weightBounds: {},
  classRules: [],
  profileRules: [],
  rebalance: "quarterly",
  method: "grid",
  nTrials: 8,
  seed: 0,
  riskFree: 0,
  objectives: ["cagr"],
  periods: { research: ["", ""], validation: ["", ""], test: ["", ""] },
  rows: [{ path: "strategy.params.window", values: "20, 50" }],
  rules: [],
});

export function SearchForm({
  reload,
  onCreateStrategy,
  onNotice,
  onError,
  onResult,
}: {
  reload: number;
  onCreateStrategy: () => void;
  onNotice: (msg: string) => void;
  onError: (msg: string) => void;
  onResult: (record: Experiment) => void;
}) {
  const [form, setForm] = useState<FormState>(initialForm);
  const [busy, setBusy] = useState(false);

  const familiesState = useAsync((signal) => getFamilies(signal), []);
  const draftsState = useAsync(
    (signal) => listExperiments(form.draftQuery, "strategy", signal),
    [form.draftQuery, reload],
    { debounceMs: form.draftQuery ? 200 : 0 },
  );

  const families = familiesState.data ?? [];
  const drafts = draftsState.data ?? [];
  const strategy = form.base.strategy!;
  const family = families.find((f) => f.name === strategy?.name);

  const patch = (next: Partial<FormState>) => setForm((prev) => ({ ...prev, ...next }));
  const patchBase = (next: Partial<StudyBase>) =>
    setForm((prev) => ({ ...prev, base: { ...prev.base, ...next } }));

  const paths = [
    "strategy.frequency",
    ...(family ? Object.keys(family.parameters).map((k) => `strategy.params.${k}`) : []),
    ...Object.keys(form.base.initial_weights).map((id) => `initial_weights.${id}`),
  ];

  const loadDraft = async (id: string) => {
    patch({ draftId: id });
    if (!id) {
      patch({ base: defaultBase(), rows: [] });
      return;
    }
    try {
      const rec = await getExperiment(id);
      const saved = object(object(rec.result).backtest_config);
      const st = { ...form.base.strategy, ...(rec.config as Partial<Strategy>) } as Strategy;
      if (Object.keys(saved).length) {
        const { start, end, decisions, ...rest } = saved;
        void start;
        void end;
        void decisions;
        patch({ base: { ...defaultBase(), ...rest, strategy: st } as StudyBase, rows: [] });
      } else {
        patch({ base: { ...form.base, strategy: st }, rows: [] });
      }
      onNotice("Stratégie chargée. Vérifiez ses actifs et les paramètres de recherche.");
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erreur de chargement");
    }
  };

  const submit = async () => {
    try {
      if (!form.name.trim() || !form.protocol.trim()) {
        throw new Error("Indiquez un nom et un protocole.");
      }
      if ((!form.allocationMode && !form.base.strategy) || !Object.keys(form.base.initial_weights).length) {
        throw new Error("Choisissez une stratégie et au moins un actif.");
      }
      if (!form.objectives.length) throw new Error("Choisissez au moins un objectif.");

      const space: SearchConfig["space"] = {};
      if (!form.allocationMode) {
        for (const row of form.rows) {
          if (!row.path || row.path in space) throw new Error("Les paramètres doivent être distincts.");
          const values = parseValues(row.path, row.values);
          if (Array.isArray(values) && !values.length) throw new Error("Chaque paramètre doit avoir des valeurs.");
          space[row.path] = values;
        }
        if (!Object.keys(space).length) throw new Error("Ajoutez au moins un paramètre à optimiser.");
      }

      const constraints = form.rules.map(parseConstraintRow);

      const classes: Record<string, { assets: string[]; min: number; max: number }> = {};
      const profiles: Record<string, { objective: Objective; constraints: MetricConstraint[] }> = {};
      if (form.allocationMode) {
        for (const cls of form.classRules) {
          const key = cls.name.trim();
          if (!key || !cls.assets.length) throw new Error("Chaque classe exige un nom et au moins un actif.");
          classes[key] = { assets: cls.assets, min: cls.min, max: cls.max };
        }
        for (const prof of form.profileRules) {
          const key = prof.name.trim();
          if (!key) throw new Error("Chaque profil exige un nom.");
          profiles[key] = { objective: prof.objective, constraints: prof.constraints.map(parseConstraintRow) };
        }
      }

      const config: SearchConfig = {
        base_config: form.allocationMode
          ? { ...form.base, strategy: null, rebalance: form.rebalance }
          : form.base,
        ...(form.allocationMode
          ? {
              allocation: {
                step: form.allocationStep,
                max_assets: Math.min(form.maxAssets, Object.keys(form.base.initial_weights).length),
                assets: form.weightBounds,
                classes,
              },
              profiles,
            }
          : {}),
        space,
        periods: form.periods,
        protocol: form.protocol.trim(),
        method: form.allocationMode ? "auto" : form.method,
        n_trials: !form.allocationMode && form.method === "optuna" ? form.nTrials : null,
        seed: form.seed,
        objectives: form.objectives,
        constraints,
        annualization: 252,
        risk_free: form.riskFree,
        evaluate_test: false,
      };

      setBusy(true);
      const record = await runSearch(form.name.trim(), config);
      onResult(record);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erreur de recherche");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="stack">
      <Panel
        kicker="01"
        title="Stratégie & univers"
        subtitle="Chargez un brouillon, configurez une règle ou basculez en recherche d’allocations fixes."
        actions={
          <button type="button" className="btn primary" disabled={busy} onClick={() => void submit()}>
            <Play size={15} /> {busy ? "Recherche en cours…" : "Lancer la recherche"}
          </button>
        }
      >
        <label className="check">
          <input
            type="checkbox"
            checked={form.allocationMode}
            onChange={(e) => patch({ allocationMode: e.target.checked })}
          />
          Rechercher des allocations fixes
        </label>

        <div className="form-grid">
          <label>
            Nom de la recherche
            <input value={form.name} maxLength={100} onChange={(e) => patch({ name: e.target.value })} />
          </label>
          {!form.allocationMode && (
            <>
              <label>
                Rechercher une stratégie
                <input value={form.draftQuery} onChange={(e) => patch({ draftQuery: e.target.value })} />
              </label>
              <label>
                Stratégie enregistrée
                <select value={form.draftId} onChange={(e) => void loadDraft(e.target.value)}>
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
                    const next = families.find((f) => f.name === e.target.value);
                    patch({
                      draftId: "",
                      rows: [],
                      base: {
                        ...form.base,
                        strategy: {
                          name: e.target.value as Strategy["name"],
                          frequency: "monthly",
                          availability_lag: 1,
                          params: next?.parameters as Strategy["params"],
                        },
                      },
                    });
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
                    patchBase({
                      strategy: { ...strategy, frequency: e.target.value as Strategy["frequency"] },
                    })
                  }
                >
                  {(family?.frequency ?? ["monthly"]).map((f) => (
                    <option key={f} value={f}>
                      {f}
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}
        </div>

        <SeriesSearch
          selected={Object.keys(form.base.initial_weights)}
          onSelect={(id) =>
            patchBase({ initial_weights: { ...form.base.initial_weights, [id]: 0 } })
          }
        />

        <div className="asset-list">
          {Object.entries(form.base.initial_weights).map(([id, w]) => (
            <div className="asset-row" key={id}>
              <strong>{id}</strong>
              {form.allocationMode ? (
                <>
                  <label>
                    Min (%)
                    <PercentInput
                      value={form.weightBounds[id]?.min ?? 0}
                      onChange={(v) =>
                        patch({
                          weightBounds: {
                            ...form.weightBounds,
                            [id]: { min: v, max: form.weightBounds[id]?.max ?? 1 },
                          },
                        })
                      }
                    />
                  </label>
                  <label>
                    Max (%)
                    <PercentInput
                      value={form.weightBounds[id]?.max ?? 1}
                      onChange={(v) =>
                        patch({
                          weightBounds: {
                            ...form.weightBounds,
                            [id]: { min: form.weightBounds[id]?.min ?? 0, max: v },
                          },
                        })
                      }
                    />
                  </label>
                </>
              ) : (
                <label>
                  <span className="sr-only">Poids de {id} (%)</span>
                  <PercentInput
                    value={w}
                    onChange={(v) => patchBase({ initial_weights: { ...form.base.initial_weights, [id]: v } })}
                  />
                </label>
              )}
              <button
                type="button"
                className="btn btn-ghost"
                aria-label={`Retirer ${id}`}
                onClick={() => {
                  const weights = { ...form.base.initial_weights };
                  delete weights[id];
                  const bounds = { ...form.weightBounds };
                  delete bounds[id];
                  patch({ base: { ...form.base, initial_weights: weights }, weightBounds: bounds });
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
              maxLength={3}
              value={form.base.currency}
              onChange={(e) => patchBase({ currency: e.target.value.toUpperCase() })}
            />
          </label>
          <label>
            Calendrier
            <select
              value={form.base.calendar_policy}
              onChange={(e) =>
                patchBase({ calendar_policy: e.target.value as StudyBase["calendar_policy"] })
              }
            >
              <option value="strict">Strict (séances identiques)</option>
              <option value="intersection">Intersection (séances communes)</option>
            </select>
          </label>
          <label>
            Frais (%)
            <PercentInput value={form.base.fee_rate} max={99.999} onChange={(fee_rate) => patchBase({ fee_rate })} />
          </label>
        </div>

        <label className="check">
          <input
            type="checkbox"
            checked={form.base.allow_index_proxy}
            onChange={(e) => patchBase({ allow_index_proxy: e.target.checked })}
          />
          Autoriser les indices comme proxies non négociables.
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={form.base.availability === "assumed_next_session"}
            onChange={(e) =>
              patchBase({ availability: e.target.checked ? "assumed_next_session" : null })
            }
          />
          Accepter l’hypothèse de disponibilité (requise pour les règles actives).
        </label>
        <div>
          <button type="button" className="link-btn" onClick={onCreateStrategy}>
            Ouvrir le Strategy Builder pour configurer une nouvelle stratégie
          </button>
        </div>
      </Panel>

      <Panel
        kicker="02"
        title="Paramètres & objectifs"
        subtitle={
          form.allocationMode
            ? "Définissez le pas, les bornes par classe et vos profils de risque."
            : "Listes discrètes (ex. 20, 50, 100) ou plages (ex. 10..100:5 pour grille/Optuna)."
        }
      >
        {form.allocationMode ? (
          <div className="stack">
            <div className="form-grid">
              <label>
                Pas (%)
                <PercentInput value={form.allocationStep} onChange={(allocationStep) => patch({ allocationStep })} />
              </label>
              <label>
                Nombre maximum de lignes
                <input
                  type="number"
                  min="1"
                  value={form.maxAssets}
                  onChange={(e) => patch({ maxAssets: Number(e.target.value) })}
                />
              </label>
              <label>
                Rééquilibrage
                <select
                  value={form.rebalance}
                  onChange={(e) => patch({ rebalance: e.target.value as FormState["rebalance"] })}
                >
                  <option value="monthly">Mensuel</option>
                  <option value="quarterly">Trimestriel</option>
                  <option value="yearly">Annuel</option>
                </select>
              </label>
              <label>
                Taux sans risque annuel (%)
                <PercentInput value={form.riskFree} onChange={(riskFree) => patch({ riskFree })} />
              </label>
            </div>

            <details>
              <summary style={{ cursor: "pointer", fontWeight: 500 }}>
                Contraintes de classes ({form.classRules.length})
              </summary>
              <div className="stack" style={{ gap: 10, marginTop: 10 }}>
                {form.classRules.map((cls, ci) => (
                  <div className="panel" key={ci} style={{ padding: 12 }}>
                    <div className="form-grid">
                      <label>
                        Nom de la classe
                        <input
                          value={cls.name}
                          placeholder="Ex. Actions"
                          onChange={(e) =>
                            patch({
                              classRules: form.classRules.map((x, j) =>
                                j === ci ? { ...x, name: e.target.value } : x,
                              ),
                            })
                          }
                        />
                      </label>
                      <label>
                        Min (%)
                        <PercentInput
                          value={cls.min}
                          onChange={(min) =>
                            patch({
                              classRules: form.classRules.map((x, j) => (j === ci ? { ...x, min } : x)),
                            })
                          }
                        />
                      </label>
                      <label>
                        Max (%)
                        <PercentInput
                          value={cls.max}
                          onChange={(max) =>
                            patch({
                              classRules: form.classRules.map((x, j) => (j === ci ? { ...x, max } : x)),
                            })
                          }
                        />
                      </label>
                    </div>
                    <div className="row">
                      {Object.keys(form.base.initial_weights).map((asset) => (
                        <label className="check" key={asset}>
                          <input
                            type="checkbox"
                            checked={cls.assets.includes(asset)}
                            onChange={(e) =>
                              patch({
                                classRules: form.classRules.map((x, j) =>
                                  j === ci
                                    ? {
                                        ...x,
                                        assets: e.target.checked
                                          ? [...x.assets, asset]
                                          : x.assets.filter((a) => a !== asset),
                                      }
                                    : x,
                                ),
                              })
                            }
                          />
                          {asset}
                        </label>
                      ))}
                      <button
                        type="button"
                        className="btn btn-ghost"
                        onClick={() => patch({ classRules: form.classRules.filter((_, j) => j !== ci) })}
                      >
                        <X size={14} /> Retirer
                      </button>
                    </div>
                  </div>
                ))}
                <div>
                  <button
                    type="button"
                    className="btn"
                    onClick={() =>
                      patch({
                        classRules: [
                          ...form.classRules,
                          { name: `Classe ${form.classRules.length + 1}`, assets: [], min: 0, max: 1 },
                        ],
                      })
                    }
                  >
                    <Plus size={14} /> Ajouter une classe
                  </button>
                </div>
              </div>
            </details>

            <details>
              <summary style={{ cursor: "pointer", fontWeight: 500 }}>
                Profils de risque ({form.profileRules.length})
              </summary>
              <div className="stack" style={{ gap: 10, marginTop: 10 }}>
                {form.profileRules.map((prof, pi) => (
                  <div className="panel" key={pi} style={{ padding: 12 }}>
                    <div className="form-grid">
                      <label>
                        Nom du profil
                        <input
                          value={prof.name}
                          placeholder="Ex. Prudent"
                          onChange={(e) =>
                            patch({
                              profileRules: form.profileRules.map((x, j) =>
                                j === pi ? { ...x, name: e.target.value } : x,
                              ),
                            })
                          }
                        />
                      </label>
                      <label>
                        Objectif
                        <select
                          value={prof.objective}
                          onChange={(e) =>
                            patch({
                              profileRules: form.profileRules.map((x, j) =>
                                j === pi ? { ...x, objective: e.target.value as Objective } : x,
                              ),
                            })
                          }
                        >
                          {OBJECTIVES.map((o) => (
                            <option key={o} value={o}>
                              {OBJECTIVE_LABELS[o]}
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>
                    {prof.constraints.map((rule, ri) => (
                      <div className="asset-row" key={ri}>
                        <select
                          value={rule.metric}
                          onChange={(e) =>
                            patch({
                              profileRules: form.profileRules.map((x, j) =>
                                j === pi
                                  ? {
                                      ...x,
                                      constraints: x.constraints.map((c, k) =>
                                        k === ri ? { ...c, metric: e.target.value as MetricConstraint["metric"] } : c,
                                      ),
                                    }
                                  : x,
                              ),
                            })
                          }
                        >
                          {CONSTRAINT_METRICS.map((m) => (
                            <option key={m} value={m}>
                              {m}
                            </option>
                          ))}
                        </select>
                        <select
                          value={rule.op}
                          onChange={(e) =>
                            patch({
                              profileRules: form.profileRules.map((x, j) =>
                                j === pi
                                  ? {
                                      ...x,
                                      constraints: x.constraints.map((c, k) =>
                                        k === ri ? { ...c, op: e.target.value as MetricConstraint["op"] } : c,
                                      ),
                                    }
                                  : x,
                              ),
                            })
                          }
                        >
                          <option value="<=">≤</option>
                          <option value=">=">≥</option>
                        </select>
                        <input
                          type="number"
                          step="any"
                          placeholder={isPercentMetric(rule.metric) ? "en % (ex. 10 ou -20)" : "seuil"}
                          value={rule.value}
                          onChange={(e) =>
                            patch({
                              profileRules: form.profileRules.map((x, j) =>
                                j === pi
                                  ? {
                                      ...x,
                                      constraints: x.constraints.map((c, k) =>
                                        k === ri ? { ...c, value: e.target.value } : c,
                                      ),
                                    }
                                  : x,
                              ),
                            })
                          }
                        />
                        <button
                          type="button"
                          className="btn btn-ghost"
                          onClick={() =>
                            patch({
                              profileRules: form.profileRules.map((x, j) =>
                                j === pi ? { ...x, constraints: x.constraints.filter((_, k) => k !== ri) } : x,
                              ),
                            })
                          }
                        >
                          <X size={14} />
                        </button>
                      </div>
                    ))}
                    <div className="row">
                      <button
                        type="button"
                        className="btn"
                        onClick={() =>
                          patch({
                            profileRules: form.profileRules.map((x, j) =>
                              j === pi
                                ? {
                                    ...x,
                                    constraints: [...x.constraints, { metric: "volatility", op: "<=", value: "10" }],
                                  }
                                : x,
                            ),
                          })
                        }
                      >
                        <Plus size={14} /> Ajouter une contrainte
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost"
                        onClick={() => patch({ profileRules: form.profileRules.filter((_, j) => j !== pi) })}
                      >
                        <X size={14} /> Retirer le profil
                      </button>
                    </div>
                  </div>
                ))}
                <div>
                  <button
                    type="button"
                    className="btn"
                    onClick={() =>
                      patch({
                        profileRules: [
                          ...form.profileRules,
                          {
                            name: `Profil ${form.profileRules.length + 1}`,
                            objective: "cagr",
                            constraints: [{ metric: "volatility", op: "<=", value: "10" }],
                          },
                        ],
                      })
                    }
                  >
                    <Plus size={14} /> Ajouter un profil
                  </button>
                </div>
              </div>
            </details>
          </div>
        ) : (
          <div className="stack" style={{ gap: 10 }}>
            {form.rows.map((r, i) => (
              <div className="asset-row" key={i}>
                <select
                  aria-label={`Paramètre ${i + 1}`}
                  value={r.path}
                  onChange={(e) =>
                    patch({ rows: form.rows.map((x, j) => (j === i ? { ...x, path: e.target.value } : x)) })
                  }
                >
                  <option value="">Choisir</option>
                  {paths.map((p) => (
                    <option key={p} value={p}>
                      {p}
                    </option>
                  ))}
                </select>
                <input
                  aria-label={`Valeurs ${i + 1}`}
                  placeholder="20, 50, 100"
                  value={r.values}
                  onChange={(e) =>
                    patch({ rows: form.rows.map((x, j) => (j === i ? { ...x, values: e.target.value } : x)) })
                  }
                />
                <button
                  type="button"
                  className="btn btn-ghost"
                  aria-label={`Retirer paramètre ${i + 1}`}
                  onClick={() => patch({ rows: form.rows.filter((_, j) => j !== i) })}
                >
                  <X size={15} />
                </button>
              </div>
            ))}
            <div>
              <button
                type="button"
                className="btn"
                onClick={() => patch({ rows: [...form.rows, { path: "", values: "" }] })}
              >
                <Plus size={14} /> Ajouter un paramètre
              </button>
            </div>
            <div className="form-grid">
              <label>
                Méthode
                <select value={form.method} onChange={(e) => patch({ method: e.target.value as FormState["method"] })}>
                  <option value="grid">Grille exhaustive</option>
                  <option value="optuna">Optuna · TPE</option>
                </select>
              </label>
              {form.method === "optuna" && (
                <>
                  <label>
                    Nombre d’essais
                    <input
                      type="number"
                      min="1"
                      max="64"
                      value={form.nTrials}
                      onChange={(e) => patch({ nTrials: Number(e.target.value) })}
                    />
                  </label>
                  <label>
                    Graine
                    <input
                      type="number"
                      min="0"
                      value={form.seed}
                      onChange={(e) => patch({ seed: Number(e.target.value) })}
                    />
                  </label>
                </>
              )}
            </div>
          </div>
        )}

        <div className="method-grid">
          {OBJECTIVES.map((o) => (
            <label className="check" key={o}>
              <input
                type="checkbox"
                checked={form.objectives.includes(o)}
                onChange={(e) =>
                  patch({
                    objectives: e.target.checked
                      ? [...form.objectives, o]
                      : form.objectives.filter((x) => x !== o),
                  })
                }
              />
              {OBJECTIVE_LABELS[o]}
            </label>
          ))}
        </div>

        <details>
          <summary style={{ cursor: "pointer", fontWeight: 500 }}>Contraintes financières</summary>
          <div className="stack" style={{ gap: 8, marginTop: 10 }}>
            {form.rules.map((r, i) => (
              <div className="asset-row" key={i}>
                <select
                  aria-label={`Métrique contrainte ${i + 1}`}
                  value={r.metric}
                  onChange={(e) =>
                    patch({
                      rules: form.rules.map((x, j) =>
                        j === i ? { ...x, metric: e.target.value as MetricConstraint["metric"] } : x,
                      ),
                    })
                  }
                >
                  {CONSTRAINT_METRICS.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
                <select
                  aria-label={`Opérateur ${i + 1}`}
                  value={r.op}
                  onChange={(e) =>
                    patch({
                      rules: form.rules.map((x, j) =>
                        j === i ? { ...x, op: e.target.value as MetricConstraint["op"] } : x,
                      ),
                    })
                  }
                >
                  <option value=">=">≥</option>
                  <option value="<=">≤</option>
                </select>
                <input
                  aria-label={`Seuil ${i + 1}`}
                  type="number"
                  step="any"
                  placeholder={isPercentMetric(r.metric) ? "en % (ex. 10 ou -20)" : "seuil"}
                  value={r.value}
                  onChange={(e) =>
                    patch({ rules: form.rules.map((x, j) => (j === i ? { ...x, value: e.target.value } : x)) })
                  }
                />
                <button
                  type="button"
                  className="btn btn-ghost"
                  aria-label={`Retirer contrainte ${i + 1}`}
                  onClick={() => patch({ rules: form.rules.filter((_, j) => j !== i) })}
                >
                  <X size={15} />
                </button>
              </div>
            ))}
            <div>
              <button
                type="button"
                className="btn"
                onClick={() => patch({ rules: [...form.rules, { metric: "cagr", op: ">=", value: "" }] })}
              >
                <Plus size={14} /> Ajouter une contrainte
              </button>
            </div>
          </div>
        </details>
      </Panel>

      <Panel kicker="03" title="Périodes & protocole" subtitle="Trois périodes disjointes dans l’ordre chronologique.">
        <div className="form-grid">
          <label>
            Protocole
            <input
              value={form.protocol}
              maxLength={120}
              placeholder="Nom stable de l’étude"
              onChange={(e) => patch({ protocol: e.target.value })}
            />
          </label>
          <label>
            Préchauffage (facultatif)
            <input
              type="date"
              value={form.base.warmup_start ?? ""}
              onChange={(e) => patchBase({ warmup_start: e.target.value || null })}
            />
          </label>
          {(["research", "validation", "test"] as Period[]).flatMap((p) =>
            ([0, 1] as const).map((i) => (
              <label key={`${p}-${i}`}>
                {{ research: "Recherche", validation: "Validation", test: "Test final" }[p]} ·{" "}
                {i ? "fin" : "début"}
                <input
                  type="date"
                  value={form.periods[p][i]}
                  onChange={(e) =>
                    patch({
                      periods: {
                        ...form.periods,
                        [p]: i
                          ? [form.periods[p][0], e.target.value]
                          : [e.target.value, form.periods[p][1]],
                      },
                    })
                  }
                />
              </label>
            )),
          )}
        </div>
        <div className="alert warn">
          <strong>Test final fermé</strong> : la recherche ne lit que recherche et validation.
        </div>
      </Panel>
    </div>
  );
}
