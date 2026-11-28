import type { Experiment } from "../../api/client";
import { nonNull, PALETTE, toLine } from "../../ui/charts";
import { isPercentMetric, number, object } from "../../ui/data";
import { DataTable } from "../../ui/DataTable";
import { DownloadExperiment } from "../../ui/DownloadExperiment";
import { KpiStrip } from "../../ui/KpiStrip";
import { Panel } from "../../ui/Panel";
import { HistogramChart, IndexedLineChart } from "../../ui/QuantCharts";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";
import { diagnostic } from "./model";

const COMPARE_METRICS = ["cagr", "sharpe", "sortino", "calmar", "max_drawdown", "turnover_annualized"];

export function DiagnosticsView({
  record,
  compare,
}: {
  record: Experiment;
  compare: Experiment | null;
}) {
  const result = object(record.result);
  const bias = object(result.selection_bias);
  const folds = Array.isArray(result.walk_forward) ? result.walk_forward.map(object) : [];
  const neighbors = Array.isArray(result.parameter_neighbors) ? result.parameter_neighbors.map(object) : [];
  const sensitivity = Array.isArray(result.sensitivity) ? result.sensitivity.map(object) : [];
  const bootstrap = object(object(result.validation_bootstrap).bootstrap);
  const quantileEntries = Object.entries(object(bootstrap.wealth_quantiles)).sort(
    ([a], [b]) => Number(a) - Number(b),
  );
  const terminals = Array.isArray(bootstrap.terminal_returns)
    ? bootstrap.terminal_returns.filter((x): x is number => typeof x === "number" && Number.isFinite(x))
    : [];

  const scenarios = [...Object.entries(object(result.subperiods)), ...Object.entries(object(result.stress))];
  const comparisons = [record, compare].filter((x): x is Experiment => Boolean(x));

  const quantileSeries = (["p05", "p50", "p95"] as const).map((q, i) => ({
    name: q,
    color: PALETTE[i],
    values: quantileEntries.map(([, v]) => {
      const val = object(v)[q];
      return typeof val === "number" && Number.isFinite(val) ? val : 1;
    }),
  }));

  return (
    <div className="stack">
      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>{record.name}</h2>
            <p>
              Protocole : {String(object(result.protocol).name ?? object(record.config).protocol ?? "—")} ·{" "}
              {result.final_test ? "test final ouvert" : "test final non évalué dans cette validation"}
            </p>
          </div>
          <div className="row">
            <a href={`#robustness/${record.id}`}>Lien vers cette validation</a>
            <DownloadExperiment id={record.id} />
          </div>
        </div>

        <KpiStrip
          items={[
            {
              label: "Deflated Sharpe Ratio",
              value: diagnostic(bias.dsr ?? (bias.reason ? { reason: bias.reason } : null)),
            },
            {
              label: "PBO",
              value: diagnostic(bias.pbo ?? (bias.reason ? { reason: bias.reason } : null)),
            },
          ]}
        />

        {Array.isArray(result.limitations) && (
          <p className="helper">{result.limitations.map(String).join(" · ")}</p>
        )}
      </section>

      <Panel
        title="Walk-forward · fenêtres hors échantillon"
        subtitle="Chaque fenêtre démarre avec un capital neuf ; la sélection utilise uniquement les fenêtres antérieures."
      >
        <TimeSeriesChart
          series={nonNull(folds.map((f, i) => toLine(`Fenêtre ${i + 1}`, object(f.evaluation).base_100, i)))}
          height={280}
        />
        <DataTable
          rows={folds}
          rowKey={(_, i) => i}
          empty="Aucune fenêtre walk-forward enregistrée."
          columns={[
            { key: "idx", header: "Fenêtre", render: (_, i) => i + 1 },
            {
              key: "period",
              header: "Période hors échantillon",
              render: (f) => {
                const p = object(f.evaluation).period;
                return Array.isArray(p) ? p.join(" → ") : "—";
              },
            },
            { key: "sel", header: "Candidat", render: (f) => String(f.selected ?? "—") },
            { key: "cagr", header: "CAGR", render: (f) => number(object(object(f.evaluation).metrics).cagr, true) },
            { key: "sharpe", header: "Sharpe", render: (f) => number(object(object(f.evaluation).metrics).sharpe) },
            { key: "err", header: "Erreur", render: (f) => String(object(f.evaluation).error ?? "—") },
          ]}
        />
      </Panel>

      <Panel title="Sous-périodes et stress · exploratoire">
        <TimeSeriesChart
          series={nonNull(scenarios.map(([k, v], i) => toLine(k, object(v).base_100, i)))}
          height={260}
        />
        <DataTable
          rows={scenarios}
          rowKey={([k]) => k}
          empty="Aucun scénario enregistré."
          columns={[
            { key: "name", header: "Scénario", render: ([k]) => k },
            {
              key: "period",
              header: "Période",
              render: ([, v]) => {
                const p = object(v).period;
                return Array.isArray(p) ? p.join(" → ") : "—";
              },
            },
            { key: "cagr", header: "CAGR", render: ([, v]) => number(object(object(v).metrics).cagr, true) },
            { key: "dd", header: "Drawdown", render: ([, v]) => number(object(object(v).metrics).max_drawdown, true) },
            { key: "err", header: "Erreur", render: ([, v]) => String(object(v).error ?? "—") },
          ]}
        />
      </Panel>

      <Panel title="Stabilité des paramètres" subtitle="Voisins différant d’un seul paramètre du candidat retenu.">
        <DataTable
          rows={neighbors}
          rowKey={(_, i) => i}
          empty="Aucun voisin disponible."
          columns={[
            { key: "id", header: "Essai", render: (x) => String(x.id) },
            {
              key: "params",
              header: "Paramètres",
              render: (x) =>
                Object.entries(object(x.parameters))
                  .map(([k, v]) => `${k}=${String(v)}`)
                  .join(" · "),
            },
            { key: "status", header: "Statut", render: (x) => String(x.status) },
            { key: "cagr", header: "CAGR validation", render: (x) => number(object(x.validation).cagr, true) },
            { key: "sharpe", header: "Sharpe validation", render: (x) => number(object(x.validation).sharpe) },
          ]}
        />
      </Panel>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Bootstrap · exploratoire</h2>
            <p>Quantiles des trajectoires rééchantillonnées par blocs et distribution terminale.</p>
          </div>
        </div>
        {typeof bootstrap.reason === "string" ? (
          <p className="helper">Non applicable : {bootstrap.reason}</p>
        ) : (
          <>
            <IndexedLineChart series={quantileSeries} />
            <HistogramChart values={terminals} percent />
            <p className="helper">
              {String(bootstrap.assumption ?? "")}{" "}
              {bootstrap.simulations ? `${String(bootstrap.simulations)} simulations` : ""}
            </p>
          </>
        )}
      </section>

      <Panel title="Frais et fréquence · exploratoire">
        <DataTable
          rows={sensitivity}
          rowKey={(_, i) => i}
          empty="Aucune analyse enregistrée."
          columns={[
            { key: "fee", header: "Frais", render: (x) => number(x.fee_rate, true) },
            { key: "freq", header: "Fréquence", render: (x) => String(x.frequency ?? "—") },
            { key: "cagr", header: "CAGR", render: (x) => number(object(x.metrics).cagr, true) },
            { key: "sharpe", header: "Sharpe", render: (x) => number(object(x.metrics).sharpe) },
            { key: "dd", header: "Drawdown", render: (x) => number(object(x.metrics).max_drawdown, true) },
            { key: "err", header: "Erreur", render: (x) => String(x.error ?? "—") },
          ]}
        />
      </Panel>

      <Panel title="Comparer les validations">
        <DataTable
          rows={comparisons}
          rowKey={(x) => x.id}
          columns={[
            { key: "name", header: "Validation", render: (x) => x.name },
            {
              key: "period",
              header: "Période de sélection",
              render: (x) => {
                const p = object(object(object(x.result).study).periods).validation;
                return Array.isArray(p) ? p.join(" → ") : "—";
              },
            },
            {
              key: "metrics",
              header: COMPARE_METRICS.join(" · "),
              render: (x) => {
                const st = object(object(x.result).study);
                const trials = Array.isArray(st.trials) ? st.trials.map(object) : [];
                const winner = trials.find((t) => t.id === st.selected);
                const m = object(winner?.validation);
                return COMPARE_METRICS.map((k) => `${k}: ${number(m[k], isPercentMetric(k))}`).join(" · ");
              },
            },
            {
              key: "final",
              header: "Test final",
              render: (x) => (object(x.result).final_test ? "ouvert" : "non évalué"),
            },
          ]}
        />
      </Panel>
    </div>
  );
}
