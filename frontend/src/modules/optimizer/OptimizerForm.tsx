import { useState } from "react";
import { Play, X } from "lucide-react";
import {
  getOptimizers,
  runOptimization,
  type Experiment,
  type HistoricalOptimization,
  type Optimizer as Method,
  type SingleOptimization,
} from "../../api/client";
import { DateRange } from "../../ui/DateRange";
import { Panel } from "../../ui/Panel";
import { PercentInput } from "../../ui/PercentInput";
import { SeriesSearch } from "../../ui/SeriesSearch";
import { useAsync } from "../../ui/useAsync";

export const METHOD_LABELS: Record<Method, string> = {
  equal_weight: "Equal Weight",
  min_variance: "Minimum Variance",
  markowitz: "Markowitz",
  max_sharpe: "Maximum Sharpe",
  risk_parity: "Risk Parity",
  hrp: "HRP",
  max_diversification: "Maximum Diversification",
  min_cvar: "Minimum CVaR",
};

const TURNOVER_METHODS: Method[] = ["min_variance", "markowitz", "min_cvar"];

type FormState = {
  name: string;
  mode: "single" | "historical";
  chosen: Method[];
  assets: string[];
  currency: string;
  calendarPolicy: "strict" | "intersection";
  start: string;
  end: string;
  proxy: boolean;
  min: Record<string, number>;
  max: Record<string, number>;
  factors: Record<string, number>;
  previous: Record<string, number>;
  useFactors: boolean;
  minExposure: string;
  maxExposure: string;
  turnover: string;
  frontier: boolean;
  riskFree: number;
  riskAversion: number;
  cvar: number;
  annualization: number;
  lookback: number;
  frequency: HistoricalOptimization["frequency"];
  warmup: string;
  available: boolean;
  fees: number;
  benchmark: string;
};

const initialForm = (): FormState => ({
  name: "Allocation",
  mode: "single",
  chosen: ["min_variance"],
  assets: [],
  currency: "USD",
  calendarPolicy: "strict",
  start: "",
  end: "",
  proxy: false,
  min: {},
  max: {},
  factors: {},
  previous: {},
  useFactors: false,
  minExposure: "",
  maxExposure: "",
  turnover: "",
  frontier: false,
  riskFree: 0,
  riskAversion: 1,
  cvar: 0.95,
  annualization: 252,
  lookback: 252,
  frequency: "monthly",
  warmup: "",
  available: false,
  fees: 0,
  benchmark: "",
});

export function OptimizerForm({
  onComplete,
  onValidationError,
}: {
  onComplete: (created: Experiment[], failures: string[]) => void;
  onValidationError: (message: string) => void;
}) {
  const [form, setForm] = useState<FormState>(initialForm);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState("");
  const methodsState = useAsync((signal) => getOptimizers(signal), []);
  const methods = methodsState.data ?? [];

  const patch = (next: Partial<FormState>) => setForm((prev) => ({ ...prev, ...next }));

  const addAsset = (id: string) =>
    setForm((prev) => ({
      ...prev,
      assets: [...prev.assets, id],
      min: { ...prev.min, [id]: 0 },
      max: { ...prev.max, [id]: 1 },
      factors: { ...prev.factors, [id]: 1 },
      previous: { ...prev.previous, [id]: 0 },
    }));

  const removeAsset = (id: string) =>
    setForm((prev) => {
      const omit = (obj: Record<string, number>) => {
        const out = { ...obj };
        delete out[id];
        return out;
      };
      return {
        ...prev,
        assets: prev.assets.filter((a) => a !== id),
        min: omit(prev.min),
        max: omit(prev.max),
        factors: omit(prev.factors),
        previous: omit(prev.previous),
      };
    });

  const submit = async () => {
    if (!form.name.trim() || !form.start || !form.end || form.assets.length < 2 || !form.chosen.length) {
      onValidationError("Indiquez un nom, deux actifs, les dates et au moins une méthode.");
      return;
    }
    if (form.mode === "historical" && !form.available) {
      onValidationError("La réoptimisation historique nécessite l’acceptation de l’hypothèse de disponibilité.");
      return;
    }
    if (form.mode === "single" && form.turnover && form.chosen.some((m) => !TURNOVER_METHODS.includes(m))) {
      onValidationError(
        "La limite de turnover est disponible uniquement en optimisation ponctuelle pour Minimum Variance, Markowitz et Minimum CVaR.",
      );
      return;
    }
    if (form.mode === "single" && form.frontier && !form.chosen.includes("min_variance")) {
      onValidationError("La frontière exige la sélection de Minimum Variance.");
      return;
    }
    if (form.mode === "single" && form.frontier && form.turnover) {
      onValidationError("La frontière efficiente et la limite de turnover ne peuvent pas être combinées.");
      return;
    }

    setBusy(true);
    const created: Experiment[] = [];
    const failures: string[] = [];
    for (const [i, method] of form.chosen.entries()) {
      setProgress(`${METHOD_LABELS[method]} · ${i + 1} / ${form.chosen.length}`);
      try {
        const common = {
          assets: form.assets,
          start: form.start,
          end: form.end,
          currency: form.currency,
          allow_index_proxy: form.proxy,
          calendar_policy: form.calendarPolicy,
          method,
          min_weights: form.min,
          max_weights: form.max,
          exposure_factors: form.useFactors ? form.factors : null,
          min_exposure: form.minExposure === "" ? null : Number(form.minExposure),
          max_exposure: form.maxExposure === "" ? null : Number(form.maxExposure),
          risk_free: form.riskFree,
          risk_aversion: form.riskAversion,
          annualization: form.annualization,
          cvar_confidence: form.cvar,
        };
        const config: SingleOptimization | HistoricalOptimization =
          form.mode === "single"
            ? {
                ...common,
                mode: "single",
                previous_weights: form.turnover ? form.previous : null,
                max_turnover: form.turnover ? Number(form.turnover) / 100 : null,
                frontier_size: form.frontier && method === "min_variance" ? 15 : null,
              }
            : {
                ...common,
                mode: "historical",
                lookback: form.lookback,
                frequency: form.frequency,
                warmup_start: form.warmup || null,
                availability: form.available ? "assumed_next_session" : null,
                fee_rate: form.fees,
                initial_cash: 1_000_000,
                benchmark: form.benchmark || null,
                leverage: form.useFactors ? form.factors : null,
              };
        const record = await runOptimization(`${form.name.trim()} · ${METHOD_LABELS[method]}`, config);
        created.push(record);
      } catch (err) {
        failures.push(`${METHOD_LABELS[method]} : ${err instanceof Error ? err.message : "erreur inconnue"}`);
      }
    }
    setBusy(false);
    setProgress("");
    onComplete(created, failures);
  };

  return (
    <div className="stack">
      <Panel
        kicker="01"
        title="Univers & méthodes"
        subtitle="Deux actifs minimum · plusieurs méthodes peuvent être lancées successivement."
        actions={
          <button type="button" className="btn primary" disabled={busy} onClick={() => void submit()}>
            <Play size={15} /> {busy ? `Calcul · ${progress}` : "Lancer les optimisations"}
          </button>
        }
      >
        <div className="form-grid">
          <label>
            Nom
            <input value={form.name} maxLength={90} onChange={(e) => patch({ name: e.target.value })} />
          </label>
          <label>
            Mode
            <select value={form.mode} onChange={(e) => patch({ mode: e.target.value as FormState["mode"] })}>
              <option value="single">Optimisation ponctuelle · estimation</option>
              <option value="historical">Réoptimisation historique · simulation</option>
            </select>
          </label>
        </div>

        <SeriesSearch selected={form.assets} onSelect={addAsset} />
        <div className="row">
          {form.assets.map((id) => (
            <span className="badge" key={id} style={{ gap: 6 }}>
              {id}
              <button
                type="button"
                className="btn-ghost"
                style={{ padding: 0 }}
                aria-label={`Retirer ${id}`}
                onClick={() => removeAsset(id)}
              >
                <X size={13} />
              </button>
            </span>
          ))}
          {!form.assets.length && <p className="helper">Aucun actif sélectionné.</p>}
        </div>

        <div className="method-grid">
          {methods.map((m) => (
            <label className="check" key={m}>
              <input
                type="checkbox"
                checked={form.chosen.includes(m)}
                onChange={(e) =>
                  patch({
                    chosen: e.target.checked ? [...form.chosen, m] : form.chosen.filter((x) => x !== m),
                  })
                }
              />
              {METHOD_LABELS[m]}
            </label>
          ))}
        </div>
      </Panel>

      <Panel kicker="02" title="Période & exécution">
        <div className="form-grid">
          <DateRange
            start={form.start}
            end={form.end}
            onStart={(start) => patch({ start })}
            onEnd={(end) => patch({ end })}
          />
          <label>
            Devise
            <input
              maxLength={3}
              value={form.currency}
              onChange={(e) => patch({ currency: e.target.value.toUpperCase() })}
            />
          </label>
          <label>
            Calendrier
            <select
              value={form.calendarPolicy}
              onChange={(e) => patch({ calendarPolicy: e.target.value as FormState["calendarPolicy"] })}
            >
              <option value="strict">Strict (séances identiques)</option>
              <option value="intersection">Intersection (séances communes)</option>
            </select>
          </label>
          {form.mode === "historical" && (
            <>
              <label>
                Préchauffage
                <input type="date" value={form.warmup} onChange={(e) => patch({ warmup: e.target.value })} />
              </label>
              <label>
                Fenêtre d’estimation (séances)
                <input
                  type="number"
                  min="3"
                  value={form.lookback}
                  onChange={(e) => patch({ lookback: Number(e.target.value) })}
                />
              </label>
              <label>
                Fréquence
                <select
                  value={form.frequency}
                  onChange={(e) => patch({ frequency: e.target.value as FormState["frequency"] })}
                >
                  <option value="monthly">Mensuelle</option>
                  <option value="quarterly">Trimestrielle</option>
                  <option value="yearly">Annuelle</option>
                </select>
              </label>
              <label>
                Frais (%)
                <PercentInput value={form.fees} max={99.999} onChange={(fees) => patch({ fees })} />
              </label>
              <label>
                Benchmark (identifiant)
                <input
                  value={form.benchmark}
                  placeholder="Optionnel"
                  onChange={(e) => patch({ benchmark: e.target.value })}
                />
              </label>
            </>
          )}
        </div>

        <label className="check">
          <input type="checkbox" checked={form.proxy} onChange={(e) => patch({ proxy: e.target.checked })} />
          Autoriser les indices comme proxies non négociables.
        </label>
        {form.mode === "historical" && (
          <label className="check">
            <input
              type="checkbox"
              checked={form.available}
              onChange={(e) => patch({ available: e.target.checked })}
            />
            Accepter l’hypothèse exploratoire de disponibilité à la séance suivante.
          </label>
        )}
        {form.mode === "single" && (
          <label className="check">
            <input
              type="checkbox"
              checked={form.frontier}
              onChange={(e) => patch({ frontier: e.target.checked })}
            />
            Calculer la frontière efficiente (Minimum Variance seulement ; sans limite de turnover).
          </label>
        )}
      </Panel>

      <details className="panel">
        <summary>
          Contraintes & paramètres avancés <span>Poids, exposition et turnover</span>
        </summary>
        {form.assets.length > 0 && (
          <div className="asset-list">
            {form.assets.map((a) => (
              <div className="asset-row" key={a}>
                <strong>{a}</strong>
                <label>
                  Min (%)
                  <PercentInput
                    value={form.min[a] ?? 0}
                    onChange={(v) => patch({ min: { ...form.min, [a]: v } })}
                  />
                </label>
                <label>
                  Max (%)
                  <PercentInput
                    value={form.max[a] ?? 1}
                    onChange={(v) => patch({ max: { ...form.max, [a]: v } })}
                  />
                </label>
                <label>
                  Facteur
                  <input
                    type="number"
                    min="0"
                    step="any"
                    value={form.factors[a] ?? 1}
                    onChange={(e) => patch({ factors: { ...form.factors, [a]: Number(e.target.value) } })}
                  />
                </label>
                <label>
                  Précédent (%)
                  <PercentInput
                    value={form.previous[a] ?? 0}
                    onChange={(v) => patch({ previous: { ...form.previous, [a]: v } })}
                  />
                </label>
              </div>
            ))}
          </div>
        )}
        <label className="check">
          <input
            type="checkbox"
            checked={form.useFactors}
            onChange={(e) => patch({ useFactors: e.target.checked })}
          />
          Utiliser les facteurs d’exposition déclarés.
        </label>
        <div className="form-grid">
          <label>
            Exposition minimale
            <input type="number" step="any" min="0" value={form.minExposure} onChange={(e) => patch({ minExposure: e.target.value })} />
          </label>
          <label>
            Exposition maximale
            <input type="number" step="any" min="0" value={form.maxExposure} onChange={(e) => patch({ maxExposure: e.target.value })} />
          </label>
          {form.mode === "single" && (
            <label>
              Turnover maximal (%)
              <input type="number" min="0" max="100" step="any" value={form.turnover} onChange={(e) => patch({ turnover: e.target.value })} />
            </label>
          )}
          <label>
            Taux sans risque annuel (%)
            <PercentInput value={form.riskFree} min={-99.999} onChange={(riskFree) => patch({ riskFree })} />
          </label>
          <label>
            Aversion au risque
            <input type="number" min="0" step="any" value={form.riskAversion} onChange={(e) => patch({ riskAversion: Number(e.target.value) })} />
          </label>
          <label>
            Confiance CVaR (%)
            <PercentInput value={form.cvar} onChange={(cvar) => patch({ cvar })} />
          </label>
          <label>
            Séances par an
            <input type="number" min="1" max="366" value={form.annualization} onChange={(e) => patch({ annualization: Number(e.target.value) })} />
          </label>
        </div>
      </details>
    </div>
  );
}
