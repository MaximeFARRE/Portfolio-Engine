import { useState } from "react";
import { ArrowLeft, Play, Save, X } from "lucide-react";
import {
  getFamilies,
  runBacktest,
  saveStrategy,
  type Backtest,
  type Experiment,
  type Strategy,
} from "../../api/client";
import { object } from "../../ui/data";
import { DateRange } from "../../ui/DateRange";
import { Panel } from "../../ui/Panel";
import { percent, PercentInput } from "../../ui/PercentInput";
import { SeriesSearch } from "../../ui/SeriesSearch";
import { useAsync } from "../../ui/useAsync";

const PARAM_LABELS: Record<string, string> = {
  window: "Fenêtre (séances)",
  threshold: "Seuil (fraction)",
  allocation: "Allocation (%)",
  absolute_window: "Fenêtre absolue (séances)",
  annualization: "Séances par an",
  target_volatility: "Volatilité cible (fraction)",
  max_allocation: "Allocation maximale (%)",
};

const defaultBacktest = (): Backtest => ({
  currency: "USD",
  allow_index_proxy: false,
  calendar_policy: "strict",
  initial_weights: {},
  start: "",
  end: "",
  initial_cash: 1_000_000,
  fee_rate: 0,
  strategy: { name: "buy_hold", frequency: "monthly", availability_lag: 1 },
});

function restoreDraft(draft: Experiment | null): Backtest {
  const saved = object(object(draft?.result).backtest_config);
  if (typeof saved.start === "string" && typeof saved.end === "string") {
    return { ...defaultBacktest(), ...(saved as Backtest) };
  }
  const base = defaultBacktest();
  if (draft?.kind === "strategy") {
    base.strategy = { ...base.strategy!, ...(draft.config as Partial<Strategy>) } as Strategy;
  }
  return base;
}

export function BuilderForm({
  draft,
  duplicate,
  onClose,
  onSaved,
}: {
  draft: Experiment | null;
  duplicate: boolean;
  onClose: () => void;
  onSaved: (record: Experiment, openResult: boolean) => void;
}) {
  const [form, setForm] = useState(() => ({
    name: draft ? `${draft.name}${duplicate ? " — copie" : ""}` : "",
    parent: !duplicate ? draft?.id : undefined,
    config: restoreDraft(draft),
  }));
  const [busy, setBusy] = useState<"save" | "run" | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const familiesState = useAsync((signal) => getFamilies(signal), []);
  const families = familiesState.data ?? [];
  const strategy = form.config.strategy!;
  const family = families.find((f) => f.name === strategy.name);

  const patchConfig = (patch: Partial<Backtest>) =>
    setForm((prev) => ({ ...prev, config: { ...prev.config, ...patch } }));

  const patchStrategy = (patch: Partial<Strategy>) =>
    setForm((prev) => ({
      ...prev,
      config: { ...prev.config, strategy: { ...prev.config.strategy!, ...patch } },
    }));

  const removeAsset = (id: string) => {
    setForm((prev) => {
      const weights = { ...prev.config.initial_weights };
      delete weights[id];
      const max = { ...prev.config.strategy?.max_weights };
      delete max[id];
      const lev = { ...prev.config.leverage };
      delete lev[id];
      return {
        ...prev,
        config: {
          ...prev.config,
          initial_weights: weights,
          leverage: Object.keys(lev).length ? lev : null,
          strategy: {
            ...prev.config.strategy!,
            max_weights: Object.keys(max).length ? max : null,
          },
        },
      };
    });
  };

  const perform = async (action: "save" | "run") => {
    setError("");
    setNotice("");
    setBusy(action);
    try {
      if (!form.name.trim()) throw new Error("Donnez un nom à la stratégie.");
      const clean: Backtest = {
        ...form.config,
        benchmark: form.config.benchmark || null,
        warmup_start: form.config.warmup_start || null,
      };
      if (action === "save") {
        const record = await saveStrategy(
          { name: form.name.trim(), config: strategy, backtest: clean },
          form.parent,
        );
        setForm((prev) => ({ ...prev, parent: record.id }));
        setNotice("Stratégie enregistrée. Les modifications créent une nouvelle version.");
        onSaved(record, false);
      } else {
        const record = await runBacktest(form.name.trim(), clean);
        onSaved(record, true);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur inconnue");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <button type="button" className="link-btn" onClick={onClose}>
            <ArrowLeft size={14} /> Expériences
          </button>
          <span className="kicker" style={{ marginTop: 8 }}>STRATEGY LAB / BUILDER</span>
          <h1>
            {draft ? (duplicate ? "Dupliquer la stratégie" : "Modifier la stratégie") : "Nouvelle stratégie"}
          </h1>
        </div>
        <div className="row">
          <button type="button" className="btn" disabled={!!busy} onClick={() => void perform("save")}>
            <Save size={15} /> {busy === "save" ? "Enregistrement…" : "Enregistrer"}
          </button>
          <button type="button" className="btn primary" disabled={!!busy} onClick={() => void perform("run")}>
            <Play size={15} /> {busy === "run" ? "Backtest en cours…" : "Lancer le backtest"}
          </button>
        </div>
      </div>

      {(error || familiesState.error) && (
        <div role="alert" className="alert error">
          {error || familiesState.error}
        </div>
      )}
      {notice && (
        <div role="status" className="alert success">
          {notice}
        </div>
      )}

      <Panel kicker="01" title="Stratégie" subtitle="Choisissez une famille et ses paramètres.">
        <div className="form-grid">
          <label>
            Nom de la stratégie
            <input
              value={form.name}
              maxLength={120}
              placeholder="Ex. Allocation mondiale"
              onChange={(e) => setForm((prev) => ({ ...prev, name: e.target.value }))}
            />
          </label>
          <label>
            Famille
            <select
              value={strategy.name}
              onChange={(e) => {
                const next = families.find((f) => f.name === e.target.value);
                patchStrategy({
                  name: e.target.value as Strategy["name"],
                  params: (next?.parameters as Strategy["params"]) ?? {},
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
            Fréquence des décisions
            <select
              value={strategy.frequency}
              onChange={(e) => patchStrategy({ frequency: e.target.value as Strategy["frequency"] })}
            >
              {(family?.frequency ?? ["monthly"]).map((freq) => (
                <option key={freq} value={freq}>
                  {freq}
                </option>
              ))}
            </select>
          </label>
        </div>

        {family?.description && <p className="helper">{family.description}</p>}

        {Object.keys(family?.parameters ?? {}).length > 0 && (
          <div className="form-grid">
            {Object.entries(family?.parameters ?? {}).map(([key, def]) => (
              <label key={key}>
                {PARAM_LABELS[key] ?? key}
                {key === "allocation" || key === "max_allocation" ? (
                  <PercentInput
                    value={strategy.params?.[key] ?? (def as number)}
                    onChange={(next) => patchStrategy({ params: { ...strategy.params, [key]: next } })}
                  />
                ) : (
                  <input
                    type="number"
                    step={key.includes("window") || key === "annualization" ? "1" : "any"}
                    value={strategy.params?.[key] ?? (def === null ? "" : (def as number))}
                    placeholder={def === null ? "Par défaut" : undefined}
                    onChange={(e) =>
                      patchStrategy({
                        params: {
                          ...strategy.params,
                          [key]: e.target.value === "" ? null : Number(e.target.value),
                        },
                      })
                    }
                  />
                )}
              </label>
            ))}
          </div>
        )}

        <label className="check">
          <input
            type="checkbox"
            checked={form.config.availability === "assumed_next_session"}
            onChange={(e) =>
              patchConfig({ availability: e.target.checked ? "assumed_next_session" : null })
            }
          />
          J’accepte l’hypothèse exploratoire de disponibilité à la séance suivante (requise pour les stratégies actives).
        </label>
      </Panel>

      <Panel kicker="02" title="Univers & pondérations" subtitle="Sélectionnez les séries locales et les poids initiaux (%).">
        <SeriesSearch
          selected={Object.keys(form.config.initial_weights)}
          onSelect={(id) =>
            patchConfig({ initial_weights: { ...form.config.initial_weights, [id]: 0 } })
          }
        />
        <div className="asset-list">
          {Object.entries(form.config.initial_weights).map(([id, weight], idx) => (
            <div className="asset-row" key={id}>
              <span>
                <strong style={{ fontFamily: "var(--font-mono)" }}>{String(idx + 1).padStart(2, "0")}</strong> {id}
              </span>
              <label>
                <span className="sr-only">Poids de {id}</span>
                <PercentInput
                  value={weight}
                  onChange={(value) =>
                    patchConfig({ initial_weights: { ...form.config.initial_weights, [id]: value } })
                  }
                />
              </label>
              <button type="button" className="btn btn-ghost" aria-label={`Retirer ${id}`} onClick={() => removeAsset(id)}>
                <X size={15} />
              </button>
            </div>
          ))}
          {!Object.keys(form.config.initial_weights).length && (
            <p className="helper">Aucun actif sélectionné.</p>
          )}
        </div>
      </Panel>

      <Panel kicker="03" title="Période & exécution">
        <div className="form-grid">
          <DateRange
            start={form.config.start}
            end={form.config.end}
            onStart={(start) => patchConfig({ start })}
            onEnd={(end) => patchConfig({ end })}
          />
          <label>
            Devise
            <input
              maxLength={3}
              value={form.config.currency}
              onChange={(e) => patchConfig({ currency: e.target.value.toUpperCase() })}
            />
          </label>
          <label>
            Calendrier
            <select
              value={form.config.calendar_policy}
              onChange={(e) =>
                patchConfig({ calendar_policy: e.target.value as Backtest["calendar_policy"] })
              }
            >
              <option value="strict">Strict (séances identiques)</option>
              <option value="intersection">Intersection (séances communes)</option>
            </select>
          </label>
          <label>
            Frais par transaction (%)
            <PercentInput
              value={form.config.fee_rate}
              max={99.999}
              onChange={(fee_rate) => patchConfig({ fee_rate })}
            />
          </label>
          <label>
            Capital initial
            <input
              type="number"
              min="0"
              step="any"
              value={form.config.initial_cash}
              onChange={(e) => patchConfig({ initial_cash: Number(e.target.value) })}
            />
          </label>
        </div>

        <div className="stack" style={{ gap: 8 }}>
          <span className="helper">Benchmark (optionnel)</span>
          <SeriesSearch
            selected={form.config.benchmark ? [form.config.benchmark] : []}
            onSelect={(benchmark) => patchConfig({ benchmark })}
            label="Rechercher un benchmark"
            placeholder="Nom ou identifiant du benchmark"
            idleEmpty
          />
          {form.config.benchmark && (
            <div className="row">
              <span className="badge">Benchmark : {form.config.benchmark}</span>
              <button type="button" className="link-btn" onClick={() => patchConfig({ benchmark: null })}>
                Retirer
              </button>
            </div>
          )}
        </div>

        <label className="check">
          <input
            type="checkbox"
            checked={form.config.allow_index_proxy}
            onChange={(e) => patchConfig({ allow_index_proxy: e.target.checked })}
          />
          Autoriser les indices comme proxies non négociables.
        </label>
      </Panel>

      <details className="panel">
        <summary>
          Paramètres avancés <span>Préchauffage, contraintes et exposition</span>
        </summary>
        <div className="form-grid">
          <label>
            Début du préchauffage
            <input
              type="date"
              value={form.config.warmup_start ?? ""}
              onChange={(e) => patchConfig({ warmup_start: e.target.value || null })}
            />
          </label>
          <label>
            Décalage de disponibilité (séances)
            <input
              type="number"
              min="1"
              step="1"
              value={strategy.availability_lag}
              onChange={(e) => patchStrategy({ availability_lag: Number(e.target.value) })}
            />
          </label>
          {(["min_exposure", "max_exposure"] as const).map((field) => (
            <label key={field}>
              {field === "min_exposure" ? "Exposition minimale" : "Exposition maximale"}
              <input
                type="number"
                min="0"
                step="any"
                value={strategy[field] ?? ""}
                onChange={(e) =>
                  patchStrategy({ [field]: e.target.value === "" ? null : Number(e.target.value) })
                }
              />
            </label>
          ))}
        </div>
        {Object.keys(form.config.initial_weights).map((id) => (
          <div className="form-grid" key={id}>
            <label>
              Poids maximal (%) · {id}
              <input
                type="number"
                min="0"
                max="100"
                step="any"
                value={strategy.max_weights?.[id] == null ? "" : percent(strategy.max_weights[id])}
                onChange={(e) => {
                  const next = { ...strategy.max_weights };
                  if (e.target.value === "") delete next[id];
                  else next[id] = Number(e.target.value) / 100;
                  patchStrategy({ max_weights: Object.keys(next).length ? next : null });
                }}
              />
            </label>
            <label>
              Facteur d’exposition · {id}
              <input
                type="number"
                min="0"
                step="any"
                value={form.config.leverage?.[id] ?? ""}
                onChange={(e) => {
                  const next = { ...form.config.leverage };
                  if (e.target.value === "") delete next[id];
                  else next[id] = Number(e.target.value);
                  patchConfig({ leverage: Object.keys(next).length ? next : null });
                }}
              />
            </label>
          </div>
        ))}
      </details>
    </div>
  );
}
