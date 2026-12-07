import { useEffect, useState } from "react";
import { getExperiment, type OptimizeCompareResponse } from "../../api/client";
import type { ModuleProps } from "../../shell/registry";
import { AutoOptimizeForm } from "./AutoOptimizeForm";
import { CompareResultsView } from "./CompareResultsView";
import { ManualWeightsForm } from "./ManualWeightsForm";
import { extractVariantDraft, type ManualSeed } from "./model";

type Mode = "auto" | "manual";

export function OptimizerModule({ id, navigate }: ModuleProps) {
  const [mode, setMode] = useState<Mode>(() => (id.startsWith("variant-") ? "manual" : "auto"));
  const [comparison, setComparison] = useState<OptimizeCompareResponse | null>(null);
  const [manualSeed, setManualSeed] = useState<ManualSeed | null>(null);
  const [seedKey, setSeedKey] = useState(0);
  const [error, setError] = useState("");
  const [loadingVariant, setLoadingVariant] = useState(false);

  useEffect(() => {
    if (!id.startsWith("variant-")) return;
    const sourceId = id.slice("variant-".length);
    if (!sourceId) return;
    const controller = new AbortController();
    setLoadingVariant(true);
    setError("");
    getExperiment(sourceId, controller.signal)
      .then((record) => {
        if (!controller.signal.aborted) {
          setManualSeed(extractVariantDraft(record));
          setSeedKey((n) => n + 1);
          setMode("manual");
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Impossible de charger la variante");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingVariant(false);
      });
    return () => controller.abort();
  }, [id]);

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <span className="kicker">STRATEGY OPTIMIZER · ATELIER</span>
          <h1>Strategy Optimizer</h1>
          <p>
            Comparez automatiquement les 8 optimiseurs ou saisissez directement vos poids cibles, puis enregistrez dans Strategy Lab.
          </p>
        </div>
      </div>

      {error && (
        <div role="alert" className="alert error">
          {error}
        </div>
      )}

      <div className="tabs" role="tablist" aria-label="Mode de création">
        <button
          type="button"
          role="tab"
          aria-selected={mode === "auto"}
          className={mode === "auto" ? "active" : ""}
          onClick={() => {
            setMode("auto");
            setError("");
          }}
        >
          Optimisation auto (8 méthodes)
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === "manual"}
          className={mode === "manual" ? "active" : ""}
          onClick={() => {
            setMode("manual");
            setError("");
          }}
        >
          Poids cibles (manuel)
        </button>
      </div>

      {mode === "auto" ? (
        <div className="stack">
          <AutoOptimizeForm onResult={setComparison} onError={setError} />
          {comparison && (
            <CompareResultsView
              comparison={comparison}
              onAdjustWeights={(seed) => {
                setManualSeed(seed);
                setSeedKey((n) => n + 1);
                setMode("manual");
                setError("");
              }}
              onOpenStrategy={(strategyId) => navigate(`experiences/${strategyId}`)}
              onError={setError}
            />
          )}
        </div>
      ) : loadingVariant ? (
        <section className="panel empty">
          <p>Chargement de la variante…</p>
        </section>
      ) : (
        <ManualWeightsForm
          key={seedKey}
          seed={manualSeed}
          onOpenStrategy={(strategyId) => navigate(`experiences/${strategyId}`)}
          onError={setError}
        />
      )}
    </div>
  );
}
