import { useEffect, useState } from "react";
import { Play, X } from "lucide-react";
import {
  compareOptimizations,
  getSeriesCoverage,
  type CoverageResponse,
  type OptimizeCompareResponse,
} from "../../api/client";
import { formatDate } from "../../ui/data";
import { Panel } from "../../ui/Panel";
import { PercentInput } from "../../ui/PercentInput";
import { SeriesSearch } from "../../ui/SeriesSearch";
import { REBALANCE_LABELS, type RebalanceChoice } from "./model";

type FormState = {
  assets: string[];
  rebalance: RebalanceChoice;
  feeRate: number;
  minWeights: Record<string, number>;
  maxWeights: Record<string, number>;
  useCustomDates: boolean;
  trainStart: string;
  trainEnd: string;
  testStart: string;
  testEnd: string;
  trainRatio: number;
  currency: string;
  allowIndexProxy: boolean;
  initialCash: number;
  riskFree: number;
  riskAversion: number;
  cvarConfidence: number;
};

const initialState = (): FormState => ({
  assets: [],
  rebalance: "quarterly",
  feeRate: 0,
  minWeights: {},
  maxWeights: {},
  useCustomDates: false,
  trainStart: "",
  trainEnd: "",
  testStart: "",
  testEnd: "",
  trainRatio: 0.7,
  currency: "",
  allowIndexProxy: false,
  initialCash: 1_000_000,
  riskFree: 0,
  riskAversion: 1,
  cvarConfidence: 0.95,
});

export function AutoOptimizeForm({
  onResult,
  onError,
}: {
  onResult: (result: OptimizeCompareResponse) => void;
  onError: (msg: string) => void;
}) {
  const [form, setForm] = useState<FormState>(initialState);
  const [coverage, setCoverage] = useState<CoverageResponse | null>(null);
  const [coverageError, setCoverageError] = useState("");
  const [busy, setBusy] = useState(false);

  const patch = (next: Partial<FormState>) => setForm((prev) => ({ ...prev, ...next }));

  useEffect(() => {
    if (form.assets.length < 2) {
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
        train_ratio: form.trainRatio,
      },
      controller.signal,
    )
      .then((cov) => {
        if (!controller.signal.aborted) {
          setCoverage(cov);
          setForm((prev) =>
            prev.useCustomDates
              ? prev
              : {
                  ...prev,
                  trainStart: cov.train[0] ?? "",
                  trainEnd: cov.train[1] ?? "",
                  testStart: cov.test[0] ?? "",
                  testEnd: cov.test[1] ?? "",
                },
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
  }, [form.assets, form.currency, form.allowIndexProxy, form.trainRatio]);

  const addAsset = (id: string) =>
    setForm((prev) =>
      prev.assets.includes(id)
        ? prev
        : {
            ...prev,
            assets: [...prev.assets, id],
            minWeights: { ...prev.minWeights, [id]: 0 },
            maxWeights: { ...prev.maxWeights, [id]: 1 },
          },
    );

  const removeAsset = (id: string) =>
    setForm((prev) => {
      const minWeights = { ...prev.minWeights };
      const maxWeights = { ...prev.maxWeights };
      delete minWeights[id];
      delete maxWeights[id];
      return {
        ...prev,
        assets: prev.assets.filter((a) => a !== id),
        minWeights,
        maxWeights,
      };
    });

  const submit = async () => {
    if (form.assets.length < 2) {
      onError("Sélectionnez au moins deux actifs.");
      return;
    }
    setBusy(true);
    onError("");
    try {
      const hasMin = Object.values(form.minWeights).some((v) => v > 0);
      const hasMax = Object.values(form.maxWeights).some((v) => v < 1);
      const result = await compareOptimizations({
        assets: form.assets,
        currency: form.currency || null,
        rebalance: form.rebalance === "buy_hold" ? null : form.rebalance,
        fee_rate: form.feeRate,
        initial_cash: form.initialCash,
        allow_index_proxy: form.allowIndexProxy,
        calendar_policy: "intersection",
        train_ratio: form.trainRatio,
        ...(form.useCustomDates
          ? {
              train_start: form.trainStart,
              train_end: form.trainEnd,
              test_start: form.testStart,
              test_end: form.testEnd,
            }
          : {}),
        ...(hasMin ? { min_weights: form.minWeights } : {}),
        ...(hasMax ? { max_weights: form.maxWeights } : {}),
        risk_free: form.riskFree,
        risk_aversion: form.riskAversion,
        cvar_confidence: form.cvarConfidence,
      });
      onResult(result);
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Erreur d’optimisation");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel
      kicker="OPTIMISATION AUTO"
      title="Comparer les 8 moteurs d’optimisation"
      subtitle="Sélectionnez vos actifs : les 8 méthodes sont calculées sur la période Train et évaluées hors échantillon sur la période Test."
    >
      <div className="stack">
        <SeriesSearch
          label="Ajouter un actif"
          selected={form.assets}
          allowIndexProxy={form.allowIndexProxy}
          onSelect={(id) => addAsset(id)}
        />

        {form.assets.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Actif</th>
                  <th>Poids min (%)</th>
                  <th>Poids max (%)</th>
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
                        value={form.minWeights[asset] ?? 0}
                        onChange={(v) =>
                          patch({ minWeights: { ...form.minWeights, [asset]: v } })
                        }
                      />
                    </td>
                    <td>
                      <PercentInput
                        value={form.maxWeights[asset] ?? 1}
                        onChange={(v) =>
                          patch({ maxWeights: { ...form.maxWeights, [asset]: v } })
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
        )}

        {coverage && (
          <p className="helper">
            Couverture commune ({coverage.currency}) :{" "}
            <strong>
              {formatDate(coverage.first)} → {formatDate(coverage.last)}
            </strong>{" "}
            · Train auto : {formatDate(coverage.train[0])} → {formatDate(coverage.train[1])} · Test auto :{" "}
            {formatDate(coverage.test[0])} → {formatDate(coverage.test[1])}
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
            Options avancées (périodes, devise, paramètres d’optimisation)
          </summary>
          <div className="stack" style={{ marginTop: 12 }}>
            <div className="form-grid">
              <label>
                Proportion Train (%)
                <PercentInput
                  value={form.trainRatio}
                  min={10}
                  max={90}
                  onChange={(v) => patch({ trainRatio: v })}
                />
              </label>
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
              <label>
                Taux sans risque (%)
                <PercentInput value={form.riskFree} onChange={(v) => patch({ riskFree: v })} />
              </label>
              <label>
                Aversion au risque (Markowitz)
                <input
                  type="number"
                  min={0.01}
                  step={0.5}
                  value={form.riskAversion}
                  onChange={(e) => patch({ riskAversion: Number(e.target.value) || 1 })}
                />
              </label>
              <label>
                Confiance CVaR (%)
                <PercentInput
                  value={form.cvarConfidence}
                  min={50}
                  max={99.9}
                  onChange={(v) => patch({ cvarConfidence: v })}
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
              Personnaliser les dates Train / Test
            </label>

            {form.useCustomDates && (
              <div className="form-grid">
                <label>
                  Début Train
                  <input
                    type="date"
                    value={form.trainStart}
                    onChange={(e) => patch({ trainStart: e.target.value })}
                  />
                </label>
                <label>
                  Fin Train
                  <input
                    type="date"
                    value={form.trainEnd}
                    onChange={(e) => patch({ trainEnd: e.target.value })}
                  />
                </label>
                <label>
                  Début Test
                  <input
                    type="date"
                    value={form.testStart}
                    onChange={(e) => patch({ testStart: e.target.value })}
                  />
                </label>
                <label>
                  Fin Test
                  <input
                    type="date"
                    value={form.testEnd}
                    onChange={(e) => patch({ testEnd: e.target.value })}
                  />
                </label>
              </div>
            )}
          </div>
        </details>

        <div className="row">
          <button
            type="button"
            className="btn primary"
            disabled={busy || form.assets.length < 2}
            onClick={() => void submit()}
          >
            <Play size={15} /> {busy ? "Optimisation en cours…" : "Optimiser & Comparer (8 méthodes)"}
          </button>
        </div>
      </div>
    </Panel>
  );
}
