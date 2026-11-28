import { useState } from "react";
import { Play } from "lucide-react";
import {
  getExperiment,
  listExperiments,
  runValidation,
  type Experiment,
  type ValidateConfig,
} from "../../api/client";
import { object } from "../../ui/data";
import { Panel } from "../../ui/Panel";
import { useAsync } from "../../ui/useAsync";
import { developmentConfig, studyFromExperiment } from "./model";

type Bounds = [string, string];

function parseScenarios(text: string): Record<string, Bounds> | undefined {
  if (!text.trim()) return undefined;
  const out: Record<string, Bounds> = {};
  for (const line of text.split("\n").filter(Boolean)) {
    const [name, start, end, ...extra] = line.split(",").map((x) => x.trim());
    if (!name || !start || !end || extra.length || out[name]) {
      throw new Error("Scénarios : une ligne « nom, début, fin » par période, sans doublon.");
    }
    out[name] = [start, end];
  }
  return out;
}

export function RobustnessForm({
  onError,
  onResult,
}: {
  onError: (msg: string) => void;
  onResult: (record: Experiment) => void;
}) {
  const [sourceQuery, setSourceQuery] = useState("");
  const [source, setSource] = useState("");
  const [config, setConfig] = useState<ValidateConfig | null>(null);
  const [busy, setBusy] = useState(false);
  const [opts, setOpts] = useState({
    name: "Validation de robustesse",
    walk: true,
    train: 126,
    valid: 42,
    test: 42,
    expand: false,
    purge: 0,
    embargo: 0,
    boot: true,
    blocks: 10,
    simulations: 100,
    selection: true,
    cohort: false,
    assumptions: false,
    fees: "0, 0.1",
    freqs: "monthly, quarterly",
    stress: "",
    subperiod: "",
  });

  const patch = (next: Partial<typeof opts>) => setOpts((prev) => ({ ...prev, ...next }));

  const sourcesState = useAsync(
    async (signal) => {
      const [strategies, searches] = await Promise.all([
        listExperiments(sourceQuery, "strategy", signal),
        listExperiments(sourceQuery, "strategy-search", signal),
      ]);
      return [...searches, ...strategies];
    },
    [sourceQuery],
    { debounceMs: sourceQuery ? 200 : 0 },
  );
  const sources = sourcesState.data ?? [];

  const chooseSource = async (value: string) => {
    setSource(value);
    setConfig(null);
    if (!value) return;
    try {
      const item = await getExperiment(value);
      setConfig(studyFromExperiment(item));
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erreur de chargement");
    }
  };

  const submit = async () => {
    if (!config) return;
    try {
      if (!config.protocol?.trim()) {
        throw new Error("Indiquez un protocole. Le test final lui sera associé.");
      }
      const fee_rates = opts.fees
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean)
        .map((x) => Number(x) / 100);
      if (fee_rates.some((x) => !Number.isFinite(x) || x < 0)) throw new Error("Frais invalides.");
      const frequencies = opts.freqs
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean) as NonNullable<NonNullable<ValidateConfig["sensitivity"]>["frequencies"]>;

      const spec = developmentConfig({
        ...config,
        walk_forward: opts.walk
          ? {
              train_size: opts.train,
              validation_size: opts.valid,
              test_size: opts.test,
              expanding: opts.expand,
            }
          : null,
        label_horizon: opts.purge,
        embargo: opts.embargo,
        bootstrap: opts.boot ? { block_size: opts.blocks, simulations: opts.simulations, seed: 0 } : null,
        selection_diagnostics: opts.selection
          ? { complete_cohort: opts.cohort, dsr_assumptions: opts.assumptions, n_blocks: 8 }
          : null,
        sensitivity: fee_rates.length && frequencies.length ? { fee_rates, frequencies } : null,
        stress_periods: parseScenarios(opts.stress),
        subperiods: parseScenarios(opts.subperiod),
      });

      setBusy(true);
      const created = await runValidation(opts.name, spec);
      onResult(created);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erreur de validation");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel
      kicker="01"
      title="Configurer la validation"
      subtitle="Choisissez une stratégie enregistrée ou reprenez une recherche."
    >
      <div className="form-grid">
        <label>
          Rechercher une source
          <input value={sourceQuery} onChange={(e) => setSourceQuery(e.target.value)} />
        </label>
        <label>
          Source
          <select value={source} onChange={(e) => void chooseSource(e.target.value)}>
            <option value="">Choisir une source</option>
            {sources.map((x) => (
              <option key={x.id} value={x.id}>
                {x.kind === "strategy" ? "Stratégie" : "Recherche"} · {x.name} · {x.id.slice(0, 8)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Nom
          <input value={opts.name} onChange={(e) => patch({ name: e.target.value })} />
        </label>
      </div>

      {config && (
        <div className="stack">
          <div className="alert">
            L’étude reprend les paramètres, objectifs et contraintes enregistrés. La période finale reste fermée pendant
            les diagnostics.
          </div>

          <div className="form-grid">
            <label>
              Protocole
              <input
                value={config.protocol ?? ""}
                onChange={(e) => setConfig({ ...config, protocol: e.target.value })}
              />
            </label>
            {(["research", "validation", "test"] as const).flatMap((key) =>
              ([0, 1] as const).map((i) => (
                <label key={`${key}-${i}`}>
                  {{ research: "Recherche", validation: "Validation", test: "Test final" }[key]} ·{" "}
                  {i ? "fin" : "début"}
                  <input
                    type="date"
                    value={config.periods[key][i]}
                    onChange={(e) => {
                      const bounds: Bounds = [config.periods[key][0], config.periods[key][1]];
                      bounds[i] = e.target.value;
                      setConfig({ ...config, periods: { ...config.periods, [key]: bounds } });
                    }}
                  />
                </label>
              )),
            )}
          </div>

          <p className="helper">
            Paramètres :{" "}
            {Object.entries(object(config.space))
              .map(([k, v]) => `${k} : ${Array.isArray(v) ? v.join(", ") : "—"}`)
              .join(" · ") || "Allocations fixes"}
          </p>

          <details open className="panel">
            <summary>Walk-forward et protection temporelle</summary>
            <label className="check">
              <input type="checkbox" checked={opts.walk} onChange={(e) => patch({ walk: e.target.checked })} />
              Activer le walk-forward
            </label>
            <div className="form-grid">
              {opts.walk && (
                <>
                  <label>
                    Recherche (séances)
                    <input type="number" min="2" value={opts.train} onChange={(e) => patch({ train: Number(e.target.value) })} />
                  </label>
                  <label>
                    Sélection (séances)
                    <input type="number" min="2" value={opts.valid} onChange={(e) => patch({ valid: Number(e.target.value) })} />
                  </label>
                  <label>
                    Hors échantillon (séances)
                    <input type="number" min="2" value={opts.test} onChange={(e) => patch({ test: Number(e.target.value) })} />
                  </label>
                </>
              )}
              <label>
                Purge / horizon (séances)
                <input type="number" min="0" value={opts.purge} onChange={(e) => patch({ purge: Number(e.target.value) })} />
              </label>
              <label>
                Embargo (séances)
                <input type="number" min="0" value={opts.embargo} onChange={(e) => patch({ embargo: Number(e.target.value) })} />
              </label>
            </div>
            {opts.walk && (
              <label className="check">
                <input type="checkbox" checked={opts.expand} onChange={(e) => patch({ expand: e.target.checked })} />
                Fenêtre croissante
              </label>
            )}
          </details>

          <details className="panel">
            <summary>Diagnostics et scénarios avancés</summary>
            <div className="form-grid">
              <label className="check">
                <input type="checkbox" checked={opts.boot} onChange={(e) => patch({ boot: e.target.checked })} />
                Bootstrap par blocs
              </label>
              {opts.boot && (
                <>
                  <label>
                    Taille des blocs
                    <input type="number" min="2" value={opts.blocks} onChange={(e) => patch({ blocks: Number(e.target.value) })} />
                  </label>
                  <label>
                    Simulations
                    <input type="number" min="2" max="1000" value={opts.simulations} onChange={(e) => patch({ simulations: Number(e.target.value) })} />
                  </label>
                </>
              )}
              <label className="check">
                <input type="checkbox" checked={opts.selection} onChange={(e) => patch({ selection: e.target.checked })} />
                Diagnostics de sélection
              </label>
              {opts.selection && (
                <>
                  <label className="check">
                    <input type="checkbox" checked={opts.cohort} onChange={(e) => patch({ cohort: e.target.checked })} />
                    Cohorte complète pré-déclarée
                  </label>
                  <label className="check">
                    <input type="checkbox" checked={opts.assumptions} onChange={(e) => patch({ assumptions: e.target.checked })} />
                    Hypothèses DSR justifiées
                  </label>
                </>
              )}
              <label>
                Frais à tester (%)
                <input value={opts.fees} onChange={(e) => patch({ fees: e.target.value })} placeholder="0, 0.1" />
              </label>
              <label>
                Fréquences à tester
                <input value={opts.freqs} onChange={(e) => patch({ freqs: e.target.value })} placeholder="monthly, quarterly" />
              </label>
              <label>
                Stress historiques
                <textarea rows={3} value={opts.stress} onChange={(e) => patch({ stress: e.target.value })} placeholder="Nom, AAAA-MM-JJ, AAAA-MM-JJ" />
              </label>
              <label>
                Sous-périodes
                <textarea rows={3} value={opts.subperiod} onChange={(e) => patch({ subperiod: e.target.value })} placeholder="Nom, AAAA-MM-JJ, AAAA-MM-JJ" />
              </label>
            </div>
          </details>

          <div>
            <button type="button" className="btn primary" disabled={busy} onClick={() => void submit()}>
              <Play size={14} /> {busy ? "Calcul en cours…" : "Lancer les diagnostics"}
            </button>
          </div>
        </div>
      )}
    </Panel>
  );
}
