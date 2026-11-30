import { useEffect, useState } from "react";
import { ArrowUpRight, Check, Play, Save, Scale, X } from "lucide-react";
import {
  getSeriesCoverage,
  runBacktest,
  saveStrategy,
  type CoverageResponse,
  type Experiment,
} from "../../api/client";
import { formatDate, number } from "../../ui/data";
import { Panel } from "../../ui/Panel";
import { PercentInput } from "../../ui/PercentInput";
import { SeriesSearch } from "../../ui/SeriesSearch";
import { AnalyticsView } from "../lab/AnalyticsView";
import {
  buildStrategyDraft,
  equalWeights,
  normalizeWeights,
  REBALANCE_LABELS,
  weightSum,
  type ManualSeed,
  type RebalanceChoice,
} from "./model";

type FormState = {
  name: string;
  assets: string[];
  weights: Record<string, number>;
  rebalance: RebalanceChoice;
  feeRate: number;
  currency: string;
  initialCash: number;
  allowIndexProxy: boolean;
  useCustomDates: boolean;
  start: string;
  end: string;
};

function makeInitial(seed: ManualSeed | null): FormState {
  if (!seed) {
    return {
      name: "",
      assets: [],
      weights: {},
      rebalance: "quarterly",
      feeRate: 0,
      currency: "",
      initialCash: 1_000_000,
      allowIndexProxy: false,
      useCustomDates: false,
      start: "",
      end: "",
    };
  }
  return {
    name: seed.name,
    assets: [...seed.assets],
    weights: { ...seed.weights },
    rebalance: seed.rebalance,
    feeRate: seed.feeRate,
    currency: seed.currency,
    initialCash: seed.initialCash,
    allowIndexProxy: seed.allowIndexProxy,
    useCustomDates: false,
    start: "",
    end: "",
  };
}

export function ManualWeightsForm({
  seed,
  onOpenStrategy,
  onError,
}: {
  seed: ManualSeed | null;
  onOpenStrategy: (id: string) => void;
  onError: (msg: string) => void;
}) {
  const [form, setForm] = useState<FormState>(() => makeInitial(seed));
  const [coverage, setCoverage] = useState<CoverageResponse | null>(null);
  const [coverageError, setCoverageError] = useState("");
  const [busy, setBusy] = useState<"preview" | "save" | null>(null);
  const [preview, setPreview] = useState<Experiment | null>(null);
  const [savedStrategy, setSavedStrategy] = useState<Experiment | null>(null);

  const patch = (next: Partial<FormState>) => {
    setForm((prev) => ({ ...prev, ...next }));
    setSavedStrategy(null);
  };

  useEffect(() => {
    if (form.assets.length < 1) {
      setCoverage(null);
      setCoverageError("");
      return;
    }
    const controller = new AbortController();
    setCoverageError("");
    getSeriesCoverage(
      {
        assets: form.assets,
        currency: form.currency || null,
        allow_index_proxy: form.allowIndexProxy,
      },
      controller.signal,
    )
      .then((cov) => {
        if (!controller.signal.aborted) {
          setCoverage(cov);
          setForm((prev) =>
            prev.useCustomDates ? prev : { ...prev, start: cov.first, end: cov.last },
          );
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setCoverage(null);
          setCoverageError(err instanceof Error ? err.message : "Couverture indisponible");
        }
      });
    return () => controller.abort();
  }, [form.assets, form.currency, form.allowIndexProxy]);

  const addAsset = (id: string) => {
    setForm((prev) => {
      if (prev.assets.includes(id)) return prev;
      const assets = [...prev.assets, id];
      const weights = prev.assets.length === 0 ? { [id]: 1 } : { ...prev.weights, [id]: 0 };
      return { ...prev, assets, weights };
    });
    setSavedStrategy(null);
  };

  const removeAsset = (id: string) => {
    setForm((prev) => {
      const weights = { ...prev.weights };
      delete weights[id];
      return { ...prev, assets: prev.assets.filter((a) => a !== id), weights };
    });
    setSavedStrategy(null);
  };

  const total = weightSum(form.weights);
  const totalValid = form.assets.length > 0 && total > 0 && total <= 1.0001;
  const resolvedStart = form.useCustomDates ? form.start : (coverage?.first ?? form.start);
  const resolvedEnd = form.useCustomDates ? form.end : (coverage?.last ?? form.end);
  const resolvedCurrency = form.currency || coverage?.currency || "USD";

  const perform = async (action: "preview" | "save") => {
    onError("");
    if (form.assets.length === 0) {
      onError("Ajoutez au moins un actif.");
      return;
    }
    if (!totalValid) {
      onError("La somme des poids doit être comprise entre 0 % et 100 %. Cliquez sur « Normaliser à 100 % ».");
      return;
    }
    if (!resolvedStart || !resolvedEnd) {
      onError("Couverture de dates indisponible pour ces actifs.");
      return;
    }
    const strategyName =
      form.name.trim() ||
      `Allocation ${form.assets.slice(0, 3).join("/")}${form.assets.length > 3 ? "…" : ""}`;

    setBusy(action);
    try {
      const draft = buildStrategyDraft({
        name: strategyName,
        weights: form.weights,
        currency: resolvedCurrency,
        start: resolvedStart,
        end: resolvedEnd,
        rebalance: form.rebalance,
        feeRate: form.feeRate,
        initialCash: form.initialCash,
        allowIndexProxy: form.allowIndexProxy,
        calendarPolicy: "intersection",
      });
      if (action === "preview") {
        const record = await runBacktest(`${strategyName} · aperçu`, draft.backtest!);
        setPreview(record);
      } else {
        const created = await saveStrategy(draft);
        setSavedStrategy(created);
      }
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Erreur lors de l’opération");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="stack">
      <Panel
        kicker="ALLOCATION MANUELLE"
        title="Créer une stratégie à poids cibles"
        subtitle="Renseignez vos actifs et leurs poids cibles, testez l’aperçu puis enregistrez directement dans Strategy Lab."
      >
        <div className="stack">
          <label>
            Nom de la stratégie
            <input
              placeholder="Ex. 60/40 Monde · Obligations"
              value={form.name}
              onChange={(e) => patch({ name: e.target.value })}
            />
          </label>

          <SeriesSearch
            label="Ajouter un actif"
            selected={form.assets}
            allowIndexProxy={form.allowIndexProxy}
            onSelect={(id) => addAsset(id)}
          />

          {form.assets.length > 0 && (
            <>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Actif</th>
                      <th>Poids cible (%)</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {form.assets.map((asset) => (
                      <tr key={asset}>
                        <td>
                          <strong>{asset}</strong>
                        </td>
                        <td>
                          <PercentInput
                            value={form.weights[asset] ?? 0}
                            onChange={(v) =>
                              patch({ weights: { ...form.weights, [asset]: v } })
                            }
                          />
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn btn-ghost"
                            aria-label={`Retirer ${asset}`}
                            onClick={() => removeAsset(asset)}
                          >
                            <X size={14} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="row" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
                <span className={`badge ${Math.abs(total - 1) <= 0.001 ? "" : "warn"}`}>
                  Total des poids : {number(total, true)}
                  {total < 0.999 && total > 0 ? ` · Trésorerie : ${number(1 - total, true)}` : ""}
                </span>
                <div className="row">
                  <button
                    type="button"
                    className="btn"
                    onClick={() => patch({ weights: equalWeights(form.assets) })}
                  >
                    <Scale size={14} /> Équipondérer
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => patch({ weights: normalizeWeights(form.weights) })}
                  >
                    Normaliser à 100 %
                  </button>
                </div>
              </div>
            </>
          )}

          {coverage && (
            <p className="helper">
              Couverture commune ({coverage.currency}) :{" "}
              <strong>
                {formatDate(coverage.first)} → {formatDate(coverage.last)}
              </strong>
            </p>
          )}
          {coverageError && <p className="alert warn">{coverageError}</p>}

          <div className="form-grid">
            <label>
              Rééquilibrage
              <select
                value={form.rebalance}
                onChange={(e) => patch({ rebalance: e.target.value as RebalanceChoice })}
              >
                {(Object.entries(REBALANCE_LABELS) as [RebalanceChoice, string][]).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Frais de transaction (%)
              <PercentInput value={form.feeRate} max={99.999} onChange={(v) => patch({ feeRate: v })} />
            </label>
          </div>

          <details>
            <summary className="helper" style={{ cursor: "pointer" }}>
              Options avancées (période, devise, capital initial)
            </summary>
            <div className="stack" style={{ marginTop: 12 }}>
              <div className="form-grid">
                <label>
                  Devise (auto si vide)
                  <input
                    placeholder="USD, EUR…"
                    maxLength={3}
                    value={form.currency}
                    onChange={(e) => patch({ currency: e.target.value.toUpperCase() })}
                  />
                </label>
                <label>
                  Capital initial
                  <input
                    type="number"
                    min={100}
                    value={form.initialCash}
                    onChange={(e) => patch({ initialCash: Number(e.target.value) || 1_000_000 })}
                  />
                </label>
              </div>
              <label className="check">
                <input
                  type="checkbox"
                  checked={form.allowIndexProxy}
                  onChange={(e) => patch({ allowIndexProxy: e.target.checked })}
                />
                Autoriser les indices de référence (proxy non négociable)
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={form.useCustomDates}
                  onChange={(e) => patch({ useCustomDates: e.target.checked })}
                />
                Personnaliser les dates du backtest
              </label>
              {form.useCustomDates && (
                <div className="form-grid">
                  <label>
                    Début
                    <input
                      type="date"
                      value={form.start}
                      onChange={(e) => patch({ start: e.target.value })}
                    />
                  </label>
                  <label>
                    Fin
                    <input
                      type="date"
                      value={form.end}
                      onChange={(e) => patch({ end: e.target.value })}
                    />
                  </label>
                </div>
              )}
            </div>
          </details>

          <div className="row">
            <button
              type="button"
              className="btn"
              disabled={busy !== null || !totalValid}
              onClick={() => void perform("preview")}
            >
              <Play size={14} /> {busy === "preview" ? "Calcul en cours…" : "Tester (aperçu)"}
            </button>
            <button
              type="button"
              className="btn primary"
              disabled={busy !== null || !totalValid}
              onClick={() => void perform("save")}
            >
              <Save size={14} />{" "}
              {busy === "save" ? "Enregistrement…" : "Enregistrer dans Strategy Lab"}
            </button>
          </div>

          {savedStrategy && (
            <div className="alert success" role="status">
              <div className="row" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
                <span>
                  <Check size={14} /> Stratégie « {savedStrategy.name} » enregistrée dans Strategy Lab.
                </span>
                <button
                  type="button"
                  className="btn primary"
                  onClick={() => onOpenStrategy(savedStrategy.id)}
                >
                  Ouvrir dans Strategy Lab <ArrowUpRight size={14} />
                </button>
              </div>
            </div>
          )}
        </div>
      </Panel>

      {preview && <AnalyticsView key={preview.id} primary={preview} compareIds={[]} />}
    </div>
  );
}
