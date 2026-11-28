import { lazy, Suspense, useEffect, useRef, useState } from "react";
import type { Data } from "plotly.js";
import {
  getExperiment,
  listSearches,
  listStrategies,
  listValidations,
  runValidation,
  openFinal as openSavedFinal,
  type Experiment,
  type ValidateConfig,
} from "../../api/client";
import { Button } from "../../components/ui/button";
import { number, object, series } from "../experiments/data";
import DownloadExperiment from "../../components/DownloadExperiment";
import {
  developmentConfig,
  diagnostic,
  confirmFinal,
  finalNotice,
  studyFromExperiment,
} from "./model";

const Chart = lazy(() => import("../experiments/Chart"));
const colors = ["#63d7ad", "#82a7ff", "#e3ba75", "#c496e7", "#ec8791"];
const entries = (x: unknown) => Object.entries(object(x));
const plot = (data: Partial<Data>[], percent = false, xPercent = false) =>
  data.length ? (
    <Suspense fallback={<p className="no-data">Chargement du graphique…</p>}>
      <Chart data={data} percent={percent} xPercent={xPercent} height={280} />
    </Suspense>
  ) : (
    <p className="no-data">Données indisponibles.</p>
  );
const curve = (
  value: unknown,
  name: string,
  index = 0,
): Partial<Data> | null => {
  const points = series(value);
  return points.length
    ? {
        type: "scatter",
        mode: "lines",
        name,
        x: points.map((p) => p[0]),
        y: points.map((p) => p[1]),
        line: { color: colors[index % colors.length] },
      }
    : null;
};
const curves = (values: (Partial<Data> | null)[]) =>
  values.filter((v): v is Partial<Data> => v !== null);
type Bounds = [string, string];
function scenarios(text: string): Record<string, Bounds> | undefined {
  if (!text.trim()) return undefined;
  const out: Record<string, Bounds> = {};
  for (const line of text.split("\n").filter(Boolean)) {
    const [name, start, end, ...extra] = line.split(",").map((x) => x.trim());
    if (!name || !start || !end || extra.length || out[name])
      throw new Error(
        "Scénarios : une ligne « nom, début, fin » par période, sans doublon.",
      );
    out[name] = [start, end];
  }
  return out;
}
export default function Robustness({ initialId = "" }: { initialId?: string }) {
  const [tab, setTab] = useState<"configuration" | "diagnostics" | "final">(initialId ? "diagnostics" : "configuration");
  const [sources, setSources] = useState<Experiment[]>([]),
    [records, setRecords] = useState<Experiment[]>([]);
  const [sourceQuery, setSourceQuery] = useState("");
  const [validationQuery, setValidationQuery] = useState("");
  const [source, setSource] = useState(""),
    [config, setConfig] = useState<ValidateConfig | null>(null);
  const [name, setName] = useState("Validation de robustesse"),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const [id, setId] = useState(initialId),
    [record, setRecord] = useState<Experiment | null>(null),
    [compare, setCompare] = useState<Experiment | null>(null),
    [compareId, setCompareId] = useState("");
  const loaded = useRef<Experiment | null>(null);
  const [walk, setWalk] = useState(true),
    [train, setTrain] = useState(126),
    [valid, setValid] = useState(42),
    [test, setTest] = useState(42),
    [expand, setExpand] = useState(false);
  const [purge, setPurge] = useState(0),
    [embargo, setEmbargo] = useState(0);
  const [boot, setBoot] = useState(true),
    [blocks, setBlocks] = useState(10),
    [simulations, setSimulations] = useState(100);
  const [selection, setSelection] = useState(true),
    [cohort, setCohort] = useState(false),
    [assumptions, setAssumptions] = useState(false);
  const [fees, setFees] = useState("0, 0.1"),
    [freqs, setFreqs] = useState("monthly, quarterly");
  const [stress, setStress] = useState(""),
    [subperiod, setSubperiod] = useState(""),
    [confirmation, setConfirmation] = useState("");
  const refresh = async () => setRecords(await listValidations(validationQuery));
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      Promise.all([listStrategies(sourceQuery), listSearches(sourceQuery)])
        .then(([strategies, searches]) => { if (active) setSources([...searches, ...strategies]); })
        .catch((e) => { if (active) setError(e.message); });
    }, sourceQuery ? 250 : 0);
    return () => { active = false; clearTimeout(timer); };
  }, [sourceQuery]);
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      listValidations(validationQuery).then((items) => { if (active) setRecords(items); })
        .catch((e) => { if (active) setError(e.message); });
    }, validationQuery ? 250 : 0);
    return () => { active = false; clearTimeout(timer); };
  }, [validationQuery]);
  useEffect(() => {
    if (!id) {
      setRecord(null);
      return;
    }
    if (loaded.current?.id === id) return;
    let active = true;
    getExperiment(id)
      .then((r) => {
        if (active) {
          setRecord(r);
          loaded.current = r;
          setConfirmation("");
        }
      })
      .catch((e) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [id]);
  useEffect(() => {
    if (!compareId) {
      setCompare(null);
      return;
    }
    let active = true;
    getExperiment(compareId)
      .then((r) => {
        if (active) setCompare(r);
      })
      .catch((e) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [compareId]);
  const chooseSource = async (value: string) => {
    setSource(value);
    setConfig(null);
    setError("");
    if (!value) return;
    try {
      const item = await getExperiment(value);
      setConfig(studyFromExperiment(item));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur de chargement");
    }
  };
  const run = async () => {
    if (!config) return;
    setError("");
    setNotice("");
    try {
      if (!config.protocol?.trim())
        throw new Error(
          "Indiquez un protocole. Le test final lui sera associé.",
        );
      const fee_rates = fees
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean)
        .map((x) => Number(x) / 100);
      if (fee_rates.some((x) => !Number.isFinite(x) || x < 0))
        throw new Error("Frais invalides.");
      const frequencies = freqs
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean) as NonNullable<
        ValidateConfig["sensitivity"]
      >["frequencies"] &
        string[];
      const spec: ValidateConfig = developmentConfig({
        ...config,
        walk_forward: walk
          ? {
              train_size: train,
              validation_size: valid,
              test_size: test,
              expanding: expand,
            }
          : null,
        label_horizon: purge,
        embargo,
        bootstrap: boot ? { block_size: blocks, simulations, seed: 0 } : null,
        selection_diagnostics: selection
          ? {
              complete_cohort: cohort,
              dsr_assumptions: assumptions,
              n_blocks: 8,
            }
          : null,
        sensitivity:
          fee_rates.length && frequencies.length
            ? { fee_rates, frequencies }
            : null,
        stress_periods: scenarios(stress),
        subperiods: scenarios(subperiod),
      });
      setBusy(true);
      const result = await runValidation(name, spec);
      loaded.current = result;
      await refresh();
      setId(result.id);
      setRecord(result);
      setTab("diagnostics");
      setNotice("Validation enregistrée. Le test final reste fermé.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur de validation");
    } finally {
      setBusy(false);
    }
  };
  const openFinal = async () => {
    if (!record) return;
    setError("");
    setNotice("");
    try {
      confirmFinal(record, confirmation);
      setBusy(true);
      const result = await openSavedFinal(record.id);
      loaded.current = result;
      await refresh();
      setId(result.id);
      setRecord(result);
      setTab("final");
      setNotice(finalNotice(result));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur lors de l’ouverture");
    } finally {
      setBusy(false);
    }
  };
  const result = object(record?.result),
    bias = object(result.selection_bias);
  const folds = Array.isArray(result.walk_forward)
    ? result.walk_forward.map(object)
    : [];
  const neighbor = Array.isArray(result.parameter_neighbors)
    ? result.parameter_neighbors.map(object)
    : [];
  const sensitivity = Array.isArray(result.sensitivity)
    ? result.sensitivity.map(object)
    : [];
  const bootstrap = object(object(result.validation_bootstrap).bootstrap);
  const quantiles = entries(bootstrap.wealth_quantiles).sort(
    ([a], [b]) => Number(a) - Number(b),
  );
  const terminals = Array.isArray(bootstrap.terminal_returns)
    ? bootstrap.terminal_returns.filter(
        (x): x is number => typeof x === "number" && Number.isFinite(x),
      )
    : [];
  const final = object(result.final_test);
  const comparisons = [record, compare].filter((x): x is Experiment => !!x);
  const availableRecords = record && !records.some((item) => item.id === record.id)
    ? [record, ...records] : records;
  const metrics = [
    "cagr",
    "sharpe",
    "sortino",
    "calmar",
    "max_drawdown",
    "turnover_annualized",
  ];
  return (
    <div className="optimizer-page">
      <div className="page-intro">
        <div>
          <div className="breadcrumb">STRATEGY LAB / ROBUSTNESS LAB</div>
          <h1>Robustness Lab</h1>
          <p>Diagnostics de stabilité et évaluations chronologiques.</p>
        </div>
      </div>
      {error && (
        <div className="warning" role="alert">
          <strong>Erreur</strong>
          <p>{error}</p>
        </div>
      )}
      {notice && (
        <div className="comparison-note" role="status">
          {notice}
        </div>
      )}
      <div className="analytics-tabs" role="tablist" aria-label="Robustesse">
        {([['configuration', 'Configuration'], ['diagnostics', 'Diagnostics'], ['final', 'Test final']] as const).map(([value, label]) => (
          <button key={value} role="tab" aria-selected={tab === value} onClick={() => setTab(value)}>{label}</button>
        ))}
      </div>
      {tab === "configuration" && (
      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>01 · Configurer la validation</h2>
            <p>
              Choisissez une stratégie enregistrée ou reprenez une recherche.
            </p>
          </div>
        </div>
        <div className="form-grid">
          <label>
            Rechercher une source
            <input value={sourceQuery} onChange={(e) => setSourceQuery(e.target.value)} />
          </label>
          <label>
            Source
            <select
              value={source}
              onChange={(e) => void chooseSource(e.target.value)}
            >
              <option value="">Choisir une source</option>
              {sources.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.kind === "strategy" ? "Stratégie" : "Recherche"} · {x.name}{" "}
                  · {x.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Nom
            <input value={name} onChange={(e) => setName(e.target.value)} />
          </label>
        </div>
        {config && (
          <>
            <div className="comparison-note">
              L’étude reprend les paramètres, objectifs et contraintes
              enregistrés. La période finale est scellée par le protocole et
              reste fermée pendant les diagnostics.
            </div>
            <div className="form-grid">
              <label>
                Protocole
                <input
                  value={config.protocol ?? ""}
                  onChange={(e) =>
                    setConfig({ ...config, protocol: e.target.value })
                  }
                />
              </label>
              {(["research", "validation", "test"] as const).map((key) => (
                <div key={key} className="form-grid">
                  {([0, 1] as const).map((i) => (
                    <label key={i}>
                      {key === "research"
                        ? "Recherche"
                        : key === "validation"
                          ? "Validation"
                          : "Test final"}{" "}
                      · {i ? "fin" : "début"}
                      <input
                        type="date"
                        value={config.periods[key][i]}
                        onChange={(e) => {
                          const bounds: Bounds = [
                            config.periods[key][0],
                            config.periods[key][1],
                          ];
                          bounds[i] = e.target.value;
                          setConfig({
                            ...config,
                            periods: { ...config.periods, [key]: bounds },
                          });
                        }}
                      />
                    </label>
                  ))}
                </div>
              ))}
            </div>
            <p className="helper">
              Paramètres de recherche :{" "}
              {entries(config.space)
                .map(
                  ([k, v]) => `${k} : ${Array.isArray(v) ? v.join(", ") : "—"}`,
                )
                .join(" · ")}
            </p>
            <details open>
              <summary>Walk-forward et protection temporelle</summary>
              <div className="form-grid">
                <label>
                  <input
                    type="checkbox"
                    checked={walk}
                    onChange={(e) => setWalk(e.target.checked)}
                  />{" "}
                  Activer le walk-forward
                </label>
                {walk && (
                  <>
                    <label>
                      Recherche (séances)
                      <input
                        type="number"
                        min="2"
                        value={train}
                        onChange={(e) => setTrain(Number(e.target.value))}
                      />
                    </label>
                    <label>
                      Sélection (séances)
                      <input
                        type="number"
                        min="2"
                        value={valid}
                        onChange={(e) => setValid(Number(e.target.value))}
                      />
                    </label>
                    <label>
                      Hors échantillon (séances)
                      <input
                        type="number"
                        min="2"
                        value={test}
                        onChange={(e) => setTest(Number(e.target.value))}
                      />
                    </label>
                    <label>
                      <input
                        type="checkbox"
                        checked={expand}
                        onChange={(e) => setExpand(e.target.checked)}
                      />{" "}
                      Fenêtre croissante
                    </label>
                  </>
                )}
                <label>
                  Purge / horizon (séances)
                  <input
                    type="number"
                    min="0"
                    value={purge}
                    onChange={(e) => setPurge(Number(e.target.value))}
                  />
                </label>
                <label>
                  Embargo (séances)
                  <input
                    type="number"
                    min="0"
                    value={embargo}
                    onChange={(e) => setEmbargo(Number(e.target.value))}
                  />
                </label>
              </div>
            </details>
            <details>
              <summary>Diagnostics et scénarios avancés</summary>
              <div className="form-grid">
                <label>
                  <input
                    type="checkbox"
                    checked={boot}
                    onChange={(e) => setBoot(e.target.checked)}
                  />{" "}
                  Bootstrap par blocs
                </label>
                {boot && (
                  <>
                    <label>
                      Taille des blocs
                      <input
                        type="number"
                        min="2"
                        value={blocks}
                        onChange={(e) => setBlocks(Number(e.target.value))}
                      />
                    </label>
                    <label>
                      Simulations
                      <input
                        type="number"
                        min="2"
                        max="1000"
                        value={simulations}
                        onChange={(e) => setSimulations(Number(e.target.value))}
                      />
                    </label>
                  </>
                )}
                <label>
                  <input
                    type="checkbox"
                    checked={selection}
                    onChange={(e) => setSelection(e.target.checked)}
                  />{" "}
                  Diagnostics de sélection
                </label>
                {selection && (
                  <>
                    <label>
                      <input
                        type="checkbox"
                        checked={cohort}
                        onChange={(e) => setCohort(e.target.checked)}
                      />{" "}
                      Cohorte complète pré-déclarée
                    </label>
                    <label>
                      <input
                        type="checkbox"
                        checked={assumptions}
                        onChange={(e) => setAssumptions(e.target.checked)}
                      />{" "}
                      Hypothèses DSR justifiées
                    </label>
                  </>
                )}
                <label>
                  Frais à tester (%)
                  <input
                    value={fees}
                    onChange={(e) => setFees(e.target.value)}
                    placeholder="0, 0.1"
                  />
                </label>
                <label>
                  Fréquences à tester
                  <input
                    value={freqs}
                    onChange={(e) => setFreqs(e.target.value)}
                    placeholder="monthly, quarterly"
                  />
                </label>
                <label>
                  Stress historiques
                  <textarea
                    rows={3}
                    value={stress}
                    onChange={(e) => setStress(e.target.value)}
                    placeholder="Nom, AAAA-MM-JJ, AAAA-MM-JJ"
                  />
                </label>
                <label>
                  Sous-périodes
                  <textarea
                    rows={3}
                    value={subperiod}
                    onChange={(e) => setSubperiod(e.target.value)}
                    placeholder="Nom, AAAA-MM-JJ, AAAA-MM-JJ"
                  />
                </label>
              </div>
              <p className="helper">
                Une période par ligne ; stress et sous-périodes doivent rester
                dans les données de développement. Vider les frais ou fréquences
                désactive leur sensibilité.
              </p>
            </details>
            <Button disabled={busy} onClick={() => void run()}>
              {busy ? "Calcul en cours…" : "Lancer les diagnostics"}
            </Button>
          </>
        )}
      </section>
      )}
      {tab !== "configuration" && (
      <section className="panel">
        <h2>02 · Validations enregistrées</h2>
        <div className="form-grid">
          <label>
            Rechercher une validation
            <input value={validationQuery} onChange={(e) => setValidationQuery(e.target.value)} />
          </label>
          <label>
            Validation
            <select
              value={id}
              onChange={(e) => {
                const nextId = e.target.value;
                setRecord(loaded.current?.id === nextId ? loaded.current : null);
                setError("");
                setConfirmation("");
                setId(nextId);
              }}
            >
              <option value="">Choisir une validation</option>
              {availableRecords.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.name} · {x.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Comparer avec
            <select
              value={compareId}
              onChange={(e) => {
                setCompare(null);
                setCompareId(e.target.value);
              }}
            >
              <option value="">Aucune</option>
              {availableRecords
                .filter((x) => x.id !== id)
                .map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name} · {x.id.slice(0, 8)}
                  </option>
                ))}
            </select>
          </label>
        </div>
        <p className="helper">
          La consultation ne relance aucun calcul. Les métriques sont présentées
          séparément avec leurs périodes ; elles ne sont comparables que si les
          conventions et données le sont.
        </p>
      </section>
      )}
      {tab !== "configuration" && id && !record && !error && <p className="no-data">Chargement de la validation…</p>}
      {record && (
        <>
          {tab === "diagnostics" && <>
          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>{record.name}</h2>
                <a href={`#robustness/${record.id}`}>Lien vers cette validation</a>
                <DownloadExperiment id={record.id} />
                <p>
                  Protocole :{" "}
                  {String(
                    object(result.protocol).name ??
                      object(record.config).protocol ??
                      "—",
                  )}{" "}
                  ·{" "}
                  {result.final_test
                    ? "test final ouvert"
                    : "test final non évalué dans cette validation"}
                </p>
              </div>
            </div>
            <div className="warning">
              <div>
                <strong>Diagnostic exploratoire</strong>
                <p>
                  La validation sélectionne des paramètres sur les données de
                  développement. Le walk-forward est hors échantillon au sein de
                  ces données, pas un test final indépendant. Les données
                  historiques peuvent être révisées et leur disponibilité à la
                  date n’est pas garantie.
                </p>
              </div>
            </div>
            <div className="form-grid">
              {["dsr", "pbo"].map((k) => (
                <div className="panel" key={k}>
                  <h3>{k === "dsr" ? "Deflated Sharpe Ratio" : "PBO"}</h3>
                  <strong>
                    {diagnostic(
                      bias[k] ?? (bias.reason ? { reason: bias.reason } : null),
                    )}
                  </strong>
                  <p className="helper">
                    {k === "dsr"
                      ? "Cohorte complète, essais distincts et hypothèses d’indépendance justifiées."
                      : "Grille exhaustive, essais alignés et blocs suffisants ; ne remplace pas le walk-forward."}
                  </p>
                </div>
              ))}
            </div>
            {Array.isArray(result.limitations) && (
              <p className="helper">
                {result.limitations.map(String).join(" · ")}
              </p>
            )}
          </section>
          <section className="panel analytics-panel">
            <h2>Walk-forward · fenêtres hors échantillon</h2>
            <p className="helper">
              Chaque fenêtre démarre avec un capital neuf ; la sélection utilise
              uniquement les fenêtres antérieures.
            </p>
            {plot(
              curves(
                folds.map((f, i) =>
                  curve(object(f.evaluation).base_100, `Fenêtre ${i + 1}`, i),
                ),
              ),
            )}
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Fenêtre</th>
                    <th>Période hors échantillon</th>
                    <th>Candidat</th>
                    <th>CAGR</th>
                    <th>Sharpe</th>
                    <th>Erreur</th>
                  </tr>
                </thead>
                <tbody>
                  {folds.map((f, i) => {
                    const ev = object(f.evaluation),
                      m = object(ev.metrics);
                    return (
                      <tr key={i}>
                        <td>{i + 1}</td>
                        <td>
                          {Array.isArray(ev.period)
                            ? ev.period.join(" → ")
                            : "—"}
                        </td>
                        <td>{String(f.selected ?? "—")}</td>
                        <td>{number(m.cagr, true)}</td>
                        <td>{number(m.sharpe)}</td>
                        <td>{String(ev.error ?? "—")}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
          <section className="panel analytics-panel">
            <h2>Sous-périodes et stress · exploratoire</h2>
            {plot(
              curves(
                [...entries(result.subperiods), ...entries(result.stress)].map(
                  ([k, v], i) => curve(object(v).base_100, k, i),
                ),
              ),
            )}
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Scénario</th>
                    <th>Période</th>
                    <th>CAGR</th>
                    <th>Drawdown</th>
                    <th>Erreur</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ...entries(result.subperiods),
                    ...entries(result.stress),
                  ].map(([k, v]) => {
                    const x = object(v),
                      m = object(x.metrics);
                    return (
                      <tr key={k}>
                        <td>{k}</td>
                        <td>
                          {Array.isArray(x.period) ? x.period.join(" → ") : "—"}
                        </td>
                        <td>{number(m.cagr, true)}</td>
                        <td>{number(m.max_drawdown, true)}</td>
                        <td>{String(x.error ?? "—")}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
          <section className="panel analytics-panel">
            <h2>Stabilité des paramètres</h2>
            <p className="helper">
              Voisins différant d’un seul paramètre du candidat sélectionné ;
              mesures de validation calculées par le moteur.
            </p>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Essai</th>
                    <th>Paramètres</th>
                    <th>Statut</th>
                    <th>CAGR validation</th>
                    <th>Sharpe validation</th>
                  </tr>
                </thead>
                <tbody>
                  {neighbor.map((x, i) => (
                    <tr key={i}>
                      <td>{String(x.id)}</td>
                      <td>
                        {entries(x.parameters)
                          .map(([k, v]) => `${k}=${String(v)}`)
                          .join(" · ")}
                      </td>
                      <td>{String(x.status)}</td>
                      <td>{number(object(x.validation).cagr, true)}</td>
                      <td>{number(object(x.validation).sharpe)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!neighbor.length && (
              <p className="no-data">Aucun voisin disponible.</p>
            )}
          </section>
          <section className="panel analytics-panel">
            <h2>Bootstrap · exploratoire</h2>
            <p className="helper">
              Quantiles des trajectoires rééchantillonnées par blocs. Hypothèse
              : les blocs historiques représentent le régime futur.
            </p>
            {typeof bootstrap.reason === "string" ? (
              <p className="no-data">Non applicable : {bootstrap.reason}</p>
            ) : (
              <>
                {plot(
                  ["p05", "p50", "p95"]
                    .map((q, i): Partial<Data> => ({
                      type: "scatter",
                      mode: "lines",
                      name: q,
                      x: quantiles.map(([k]) => k),
                      y: quantiles.map(([, v]) => object(v)[q] as number),
                      line: { color: colors[i] },
                    }))
                    .filter(() => quantiles.length > 0),
                )}
                {terminals.length > 0 &&
                  plot([
                    {
                      type: "histogram",
                      name: "Rendements terminaux",
                      x: terminals,
                      marker: { color: colors[0] },
                    },
                  ], false, true)}
                <p className="helper">
                  {String(bootstrap.assumption ?? "")}{" "}
                  {bootstrap.simulations
                    ? `${String(bootstrap.simulations)} simulations`
                    : ""}
                </p>
              </>
            )}
          </section>
          <section className="panel">
            <h2>Frais et fréquence · exploratoire</h2>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Frais</th>
                    <th>Fréquence</th>
                    <th>CAGR</th>
                    <th>Sharpe</th>
                    <th>Drawdown</th>
                    <th>Erreur</th>
                  </tr>
                </thead>
                <tbody>
                  {sensitivity.map((x, i) => {
                    const m = object(x.metrics);
                    return (
                      <tr key={i}>
                        <td>{number(x.fee_rate, true)}</td>
                        <td>{String(x.frequency ?? "—")}</td>
                        <td>{number(m.cagr, true)}</td>
                        <td>{number(m.sharpe)}</td>
                        <td>{number(m.max_drawdown, true)}</td>
                        <td>{String(x.error ?? "—")}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {!sensitivity.length && (
              <p className="no-data">Aucune analyse enregistrée.</p>
            )}
          </section>
          <section className="panel">
            <h2>Comparer les validations</h2>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Validation</th>
                    <th>Période de sélection</th>
                    <th>{metrics.join(" · ")}</th>
                    <th>Test final</th>
                  </tr>
                </thead>
                <tbody>
                  {comparisons.map((x) => {
                    const r = object(x.result),
                      st = object(r.study),
                      trials = Array.isArray(st.trials)
                        ? st.trials.map(object)
                        : [],
                      winner = trials.find((t) => t.id === st.selected),
                      m = object(winner?.validation),
                      periods = object(st.periods);
                    return (
                      <tr key={x.id}>
                        <td>{x.name}</td>
                        <td>
                          {Array.isArray(periods.validation)
                            ? periods.validation.join(" → ")
                            : "—"}
                        </td>
                        <td>
                          {metrics
                            .map(
                              (k) =>
                                `${k}: ${number(m[k], ["cagr", "max_drawdown", "turnover_annualized"].includes(k))}`,
                            )
                            .join(" · ")}
                        </td>
                        <td>{r.final_test ? "ouvert" : "non évalué"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
          </>}
          {tab === "final" && <section className="panel">
            <h2>Test final · accès explicite</h2>
            {result.final_test ? (
              <>
                <p>
                  Cette validation a consommé le test final. Résultat enregistré
                  :
                </p>
                {Object.keys(object(final.profiles)).length ? (
                  <>
                    {entries(final.profiles).map(([name, value]) => {
                      const profile = object(value), metrics = object(profile.metrics);
                      return <p key={name}><strong>{name}</strong> · CAGR : {number(metrics.cagr, true)} · Sharpe : {number(metrics.sharpe)} · Drawdown : {number(metrics.max_drawdown, true)} {Boolean(profile.error) && <span className="warning">{String(profile.error)}</span>}</p>;
                    })}
                    {plot(curves(entries(final.profiles).map(([name, value], i) => curve(object(value).base_100, name, i))))}
                  </>
                ) : (
                  <>
                    <p>CAGR : {number(object(final.metrics).cagr, true)} · Sharpe : {number(object(final.metrics).sharpe)} · Drawdown : {number(object(final.metrics).max_drawdown, true)}</p>
                    {final.error && <p className="warning">{String(final.error)}</p>}
                    {plot(curves([curve(final.base_100, "Test final")]))}
                  </>
                )}
              </>
            ) : (
              <>
                <div className="warning">
                  <div>
                    <strong>Action définitive pour ce protocole</strong>
                    <p>
                      L’ouverture vérifie les données de développement et évalue
                      les candidats enregistrés. Le test est consommé avant sa lecture,
                      même en cas d’échec ultérieur.
                    </p>
                    {entries(result.selected_configs).map(([name, config]) => (
                      <p key={name}>{name} : {entries(object(config).initial_weights).map(([asset, weight]) => `${asset} ${number(weight, true)}`).join(" · ")}</p>
                    ))}
                  </div>
                </div>
                <label>
                  Pour confirmer, saisir OUVRIR
                  <input
                    value={confirmation}
                    onChange={(e) => setConfirmation(e.target.value)}
                    autoComplete="off"
                  />
                </label>
                <Button
                  disabled={busy || confirmation !== "OUVRIR"}
                  onClick={() => void openFinal()}
                >
                  Ouvrir et consommer le test final
                </Button>
              </>
            )}
          </section>}
        </>
      )}
    </div>
  );
}
