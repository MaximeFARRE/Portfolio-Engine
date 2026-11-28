import { useState, type MutableRefObject } from "react";
import { Play, RefreshCw } from "lucide-react";
import { getExperiment, runBacktest, type Backtest, type Experiment } from "../../api/client";
import { PALETTE } from "../../ui/charts";
import { number, object } from "../../ui/data";
import { DataTable } from "../../ui/DataTable";
import { DateRange } from "../../ui/DateRange";
import { DownloadExperiment } from "../../ui/DownloadExperiment";
import { Panel } from "../../ui/Panel";
import { PercentInput } from "../../ui/PercentInput";
import { BarChart, ScatterChart } from "../../ui/QuantCharts";
import { useAsync } from "../../ui/useAsync";
import { AnalyticsView } from "../lab/AnalyticsView";

export function OptimizerView({
  list,
  query,
  onQuery,
  primary,
  onPrimary,
  compare,
  onCompare,
  cache,
  reload,
  onRefresh,
  onFeedback,
  onBacktest,
}: {
  list: Experiment[];
  query: string;
  onQuery: (q: string) => void;
  primary: string;
  onPrimary: (id: string) => void;
  compare: string[];
  onCompare: (ids: string[]) => void;
  cache: MutableRefObject<Map<string, Experiment>>;
  reload: number;
  onRefresh: () => void;
  onFeedback: (kind: "ok" | "error", msg: string) => void;
  onBacktest: (record: Experiment) => void;
}) {
  const [backtestStart, setBacktestStart] = useState("");
  const [backtestEnd, setBacktestEnd] = useState("");
  const [backtestFees, setBacktestFees] = useState(0);
  const [backtestBusy, setBacktestBusy] = useState(false);

  const key = [primary, ...compare.filter((id) => id !== primary)].filter(Boolean).join(",");

  const loaded = useAsync(
    async (signal) => {
      if (!key) return [];
      return Promise.all(
        key.split(",").map(async (id) => {
          const cached = cache.current.get(id);
          if (cached) return cached;
          const rec = await getExperiment(id, signal);
          cache.current.set(id, rec);
          return rec;
        }),
      );
    },
    [key, reload],
    { enabled: Boolean(key) },
  );

  const records = loaded.data ?? [];
  const selected = records.find((r) => r.id === primary);
  const selectedConfig = object(selected?.config);
  const selectedResult = object(selected?.result);
  const isHistorical = selectedConfig.mode === "historical";

  const estimationRecords = records.filter((r) => object(r.config).mode !== "historical");
  const historyRecords = records.filter((r) => object(r.config).mode === "historical");
  const metaOf = (r: Experiment) => object(object(r.result).metadata);
  const firstMeta = estimationRecords[0] ? metaOf(estimationRecords[0]) : {};
  const comparable = estimationRecords.every((r) => {
    const m = metaOf(r);
    return (
      Boolean(m.input_hash_sha256) &&
      m.input_hash_sha256 === firstMeta.input_hash_sha256 &&
      m.currency === firstMeta.currency &&
      m.annualization === firstMeta.annualization &&
      m.training_start === firstMeta.training_start &&
      m.training_end === firstMeta.training_end
    );
  });

  const barCategories = [
    ...new Set(estimationRecords.flatMap((r) => Object.keys(object(object(r.result).weights)))),
  ];
  const barSeries = (field: "weights" | "risk_contributions") =>
    estimationRecords.map((r, i) => {
      const vals = object(object(r.result)[field]);
      return {
        name: r.name,
        color: PALETTE[i % PALETTE.length],
        values: barCategories.map((a) => (typeof vals[a] === "number" ? (vals[a] as number) : null)),
      };
    });

  const frontierRaw = Array.isArray(object(selectedResult.metadata).frontier)
    ? (object(selectedResult.metadata).frontier as unknown[])
    : [];
  const frontierPoints = frontierRaw
    .map((p) => {
      const o = object(p);
      const x = o.volatility;
      const y = o.expected_return;
      if (typeof x !== "number" || typeof y !== "number") return null;
      const label = Object.entries(object(o.weights))
        .map(([a, w]) => `${a}: ${number(w, true)}`)
        .join(" · ");
      return { x, y, label };
    })
    .filter((p): p is { x: number; y: number; label: string } => p !== null);

  const launchBacktest = async () => {
    if (!selected) return;
    if (!backtestStart || !backtestEnd) {
      onFeedback("error", "Indiquez la période du backtest.");
      return;
    }
    if (backtestStart <= String(selectedConfig.end ?? "")) {
      onFeedback("error", "Le backtest doit commencer après la fin de la période d’estimation.");
      return;
    }
    setBacktestBusy(true);
    try {
      const w = object(selectedResult.weights);
      if (!Object.keys(w).length || Object.values(w).some((v) => typeof v !== "number")) {
        throw new Error("Pondérations enregistrées indisponibles.");
      }
      const config: Backtest = {
        initial_weights: w as Record<string, number>,
        start: backtestStart,
        end: backtestEnd,
        currency: String(selectedConfig.currency),
        allow_index_proxy: selectedConfig.allow_index_proxy === true,
        calendar_policy: "strict",
        fee_rate: backtestFees,
        initial_cash: 1_000_000,
        strategy: { name: "buy_hold", frequency: "monthly", availability_lag: 1 },
        leverage: Object.keys(object(selectedConfig.exposure_factors)).length
          ? (object(selectedConfig.exposure_factors) as Record<string, number>)
          : null,
      };
      const record = await runBacktest(`${selected.name.slice(0, 70)} · ${selected.id} · backtest`, config);
      onBacktest(record);
    } catch (err) {
      onFeedback("error", err instanceof Error ? err.message : "Erreur de backtest");
    } finally {
      setBacktestBusy(false);
    }
  };

  return (
    <div className="stack">
      <Panel
        kicker="REGISTRE LOCAL"
        title="Optimisations enregistrées"
        subtitle="Sélectionnez un résultat et cochez éventuellement d’autres méthodes à comparer."
        actions={
          <button type="button" className="btn" aria-label="Actualiser les optimisations" onClick={onRefresh}>
            <RefreshCw size={14} /> Actualiser
          </button>
        }
      >
        <label>
          Rechercher une optimisation
          <input value={query} onChange={(e) => onQuery(e.target.value)} />
        </label>
        <div className="exp-list" style={{ maxHeight: 240 }}>
          {list.map((r) => (
            <div className="exp-row" key={r.id}>
              <input
                type="checkbox"
                aria-label={`Comparer ${r.name}`}
                checked={r.id === primary || compare.includes(r.id)}
                disabled={
                  r.id === primary ||
                  (!compare.includes(r.id) && compare.filter((x) => x !== primary).length >= 11)
                }
                onChange={(e) =>
                  onCompare(e.target.checked ? [...compare, r.id] : compare.filter((x) => x !== r.id))
                }
              />
              <button
                type="button"
                className={`exp-item ${primary === r.id ? "selected" : ""}`}
                onClick={() => onPrimary(r.id)}
              >
                <span style={{ minWidth: 0 }}>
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
          {!list.length && <p className="helper">Aucune optimisation enregistrée.</p>}
        </div>
      </Panel>

      {loaded.status === "loading" && !selected && <p className="helper">Chargement des résultats…</p>}

      {selected && (
        <>
          <Panel
            kicker={`RÉSULTAT · ${selected.id}`}
            title={selected.name}
            subtitle={`${String(selectedConfig.start)} → ${String(selectedConfig.end)} · ${String(selectedConfig.currency)}`}
            actions={
              <>
                <a href={`#optimizer/${selected.id}`}>Lien vers cette optimisation</a>
                <DownloadExperiment id={selected.id} />
              </>
            }
          >
            <div className="row">
              <span className="badge">
                {isHistorical ? "SIMULATION HISTORIQUE" : "ESTIMATION SUR ÉCHANTILLON"}
              </span>
              {historyRecords.length > 0 && estimationRecords.length > 0 && (
                <span className="helper">
                  Les estimations ponctuelles et simulations historiques sont affichées séparément.
                </span>
              )}
            </div>
          </Panel>

          {isHistorical ? (
            <AnalyticsView
              key={selected.id}
              primary={selected}
              compareIds={historyRecords.filter((r) => r.id !== selected.id).map((r) => r.id)}
            />
          ) : (
            <>
              <Panel
                kicker="ESTIMATIONS · SKFOLIO"
                title="Allocations comparées"
                subtitle="Rendement annualisé arithmétique et volatilité estimée sur échantillon, sans exécution."
              >
                {estimationRecords.length > 1 && !comparable && (
                  <p className="alert warn">
                    Les données ou paramètres de période diffèrent : graphiques comparatifs désactivés.
                  </p>
                )}
                <DataTable
                  rows={estimationRecords}
                  rowKey={(r) => r.id}
                  columns={[
                    { key: "name", header: "Méthode", render: (r) => <strong>{r.name}</strong> },
                    { key: "ret", header: "Rendement estimé", render: (r) => number(object(r.result).expected_return, true) },
                    { key: "vol", header: "Volatilité estimée", render: (r) => number(object(r.result).volatility, true) },
                    { key: "period", header: "Période", render: (r) => `${String(object(r.config).start)} → ${String(object(r.config).end)}` },
                  ]}
                />
              </Panel>

              {comparable && (
                <>
                  <Panel title="Pondérations optimales">
                    <BarChart categories={barCategories} series={barSeries("weights")} percent />
                  </Panel>
                  <Panel
                    title="Contributions au risque"
                    subtitle="Contribution absolue à la volatilité estimée (peut être négative)."
                  >
                    <BarChart categories={barCategories} series={barSeries("risk_contributions")} percent />
                  </Panel>
                </>
              )}

              {frontierPoints.length > 0 && (
                <Panel
                  title="Frontière efficiente"
                  subtitle="Estimation sur échantillon · Volatilité (X) vs Rendement (Y)"
                >
                  <ScatterChart
                    groups={[{ name: "Frontière efficiente", color: PALETTE[0], points: frontierPoints }]}
                    xLabel="Volatilité"
                    yLabel="Rendement"
                    xPercent
                    yPercent
                    connect
                  />
                </Panel>
              )}

              <details className="panel">
                <summary>
                  Simuler cette allocation <span>Backtest hors échantillon</span>
                </summary>
                <div className="form-grid">
                  <DateRange
                    start={backtestStart}
                    end={backtestEnd}
                    suffix=" du backtest"
                    onStart={setBacktestStart}
                    onEnd={setBacktestEnd}
                  />
                  <label>
                    Frais du backtest (%)
                    <PercentInput value={backtestFees} max={99.999} onChange={setBacktestFees} />
                  </label>
                </div>
                <div>
                  <button
                    type="button"
                    className="btn primary"
                    disabled={backtestBusy}
                    onClick={() => void launchBacktest()}
                  >
                    <Play size={14} /> {backtestBusy ? "Backtest en cours…" : "Lancer le backtest"}
                  </button>
                </div>
              </details>
            </>
          )}

          {selected.warnings.map((w, i) => (
            <p className="helper" key={i}>
              ⚠ {w}
            </p>
          ))}
        </>
      )}
    </div>
  );
}
