import { useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import {
  getStrategyRobustness,
  type Experiment,
  type StrategyRobustnessResponse,
  type WalkForwardWindow,
} from "../../api/client";
import { nonNull, PALETTE, toLine } from "../../ui/charts";
import { formatDate, number } from "../../ui/data";
import { DataTable } from "../../ui/DataTable";
import { KpiStrip } from "../../ui/KpiStrip";
import { Panel } from "../../ui/Panel";
import { HistogramChart, IndexedLineChart } from "../../ui/QuantCharts";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";

function downloadText(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function walkForwardCsv(windows: WalkForwardWindow[]): string {
  const header = [
    "fenetre",
    "train_debut",
    "train_fin",
    "test_debut",
    "test_fin",
    "seances",
    "cagr",
    "sharpe",
    "volatilite",
    "max_drawdown",
    "erreur",
  ];
  const rows = windows.map((w) => [
    w.index,
    w.train_period[0] ?? "",
    w.train_period[1] ?? "",
    w.test_period[0] ?? "",
    w.test_period[1] ?? "",
    w.sessions,
    w.metrics?.cagr ?? "",
    w.metrics?.sharpe ?? "",
    w.metrics?.volatility ?? "",
    w.metrics?.max_drawdown ?? "",
    w.error ? `"${w.error.replaceAll('"', '""')}"` : "",
  ]);
  return [header.join(","), ...rows.map((r) => r.join(","))].join("\n");
}

const FREQ_LABELS: Record<string, string> = {
  monthly: "Mensuel",
  quarterly: "Trimestriel",
  yearly: "Annuel",
};

export function RobustnessTab({ strategy }: { strategy: Experiment }) {
  const [data, setData] = useState<StrategyRobustnessResponse | null>(null);
  const [status, setStatus] = useState<"idle" | "loading" | "ok" | "error">("idle");
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setStatus("loading");
    setError("");
    getStrategyRobustness(strategy.id, {}, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setData(res);
          setStatus("ok");
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Diagnostic indisponible");
          setStatus("error");
        }
      });
    return () => controller.abort();
  }, [strategy.id, reload]);

  if (status === "loading" && !data) {
    return (
      <section className="panel empty">
        <p>Calcul du walk-forward et des diagnostics de robustesse…</p>
      </section>
    );
  }

  if (status === "error" || !data) {
    return (
      <section className="panel">
        <div className="alert error" role="alert">
          {error || "Diagnostic indisponible."}
        </div>
        <button type="button" className="btn" onClick={() => setReload((n) => n + 1)}>
          <RefreshCw size={14} /> Réessayer
        </button>
      </section>
    );
  }

  const summary = data.walk_forward_summary;
  const quantileEntries = Object.entries(data.bootstrap.wealth_quantiles ?? {}).sort(
    ([a], [b]) => Number(a) - Number(b),
  );
  const quantileSeries = (["p05", "p50", "p95"] as const).map((q, i) => ({
    name: q,
    color: PALETTE[i],
    values: quantileEntries.map(([, v]) => {
      const val = v[q];
      return typeof val === "number" && Number.isFinite(val) ? val : 1;
    }),
  }));
  const terminals = (data.bootstrap.terminal_returns ?? []).filter(
    (x) => typeof x === "number" && Number.isFinite(x),
  );
  const safeName = strategy.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || strategy.id;

  return (
    <div className="stack">
      <section className="panel">
        <div className="panel-head">
          <div>
            <span className="kicker">DIAGNOSTIC · LECTURE SEULE</span>
            <h2>Robustesse & Walk-Forward</h2>
            <p className="helper">
              Période commune : {formatDate(data.period.first)} – {formatDate(data.period.last)} ({data.period.sessions} séances).
              Affichage et export uniquement — jamais utilisé pour optimiser la stratégie.
            </p>
          </div>
          <div className="row">
            <button
              type="button"
              className="btn"
              onClick={() =>
                downloadText(
                  `${safeName}-walk-forward.csv`,
                  walkForwardCsv(data.walk_forward),
                  "text/csv;charset=utf-8",
                )
              }
            >
              <Download size={14} /> Export CSV
            </button>
            <button
              type="button"
              className="btn"
              onClick={() =>
                downloadText(
                  `${safeName}-robustness.json`,
                  JSON.stringify(data, null, 2),
                  "application/json;charset=utf-8",
                )
              }
            >
              <Download size={14} /> Export JSON
            </button>
            <button
              type="button"
              className="btn"
              disabled={status === "loading"}
              onClick={() => setReload((n) => n + 1)}
            >
              <RefreshCw size={14} /> Actualiser
            </button>
          </div>
        </div>

        <KpiStrip
          items={[
            {
              label: "Fenêtres positives",
              value: `${summary.positive_windows} / ${summary.completed_windows}`,
            },
            { label: "CAGR moyen (WF)", value: number(summary.mean_cagr, true) },
            { label: "CAGR médian (WF)", value: number(summary.median_cagr, true) },
            { label: "Sharpe moyen (WF)", value: number(summary.mean_sharpe) },
            { label: "Pire drawdown (WF)", value: number(summary.worst_drawdown, true) },
          ]}
        />
      </section>

      <Panel
        title="Walk-Forward · fenêtres hors échantillon"
        subtitle="Chaque fenêtre démarre avec un capital neuf (base 100) ; l’historique antérieur sert uniquement au préchauffage."
      >
        <TimeSeriesChart
          series={nonNull(
            data.walk_forward.map((w, i) =>
              w.base_100 ? toLine(`Fenêtre ${w.index} (${w.test_period[0]} → ${w.test_period[1]})`, w.base_100, i) : null,
            ),
          )}
          height={300}
        />
        <DataTable
          rows={data.walk_forward}
          rowKey={(w) => w.index}
          empty="Aucune fenêtre walk-forward calculée."
          columns={[
            { key: "idx", header: "Fenêtre", render: (w) => w.index },
            {
              key: "test",
              header: "Période hors échantillon",
              render: (w) => `${w.test_period[0]} → ${w.test_period[1]}`,
            },
            { key: "sessions", header: "Séances", render: (w) => w.sessions },
            { key: "cagr", header: "CAGR", render: (w) => number(w.metrics?.cagr, true) },
            { key: "sharpe", header: "Sharpe", render: (w) => number(w.metrics?.sharpe) },
            { key: "vol", header: "Volatilité", render: (w) => number(w.metrics?.volatility, true) },
            { key: "dd", header: "Drawdown max", render: (w) => number(w.metrics?.max_drawdown, true) },
            { key: "err", header: "Statut", render: (w) => w.error ?? "OK" },
          ]}
        />
      </Panel>

      <Panel
        title="Bootstrap · distribution des trajectoires"
        subtitle={
          data.bootstrap.reason ??
          `Blocs circulaires (${data.bootstrap.block_size ?? "—"} séances · ${data.bootstrap.simulations ?? "—"} simulations)`
        }
      >
        {data.bootstrap.reason ? (
          <p className="helper">{data.bootstrap.reason}</p>
        ) : (
          <div className="two-col">
            <div>
              <h3>Quantiles de richesse (p05 · p50 · p95)</h3>
              <IndexedLineChart series={quantileSeries} height={240} />
            </div>
            <div>
              <h3>Distribution des rendements terminaux</h3>
              <HistogramChart values={terminals} height={240} />
            </div>
          </div>
        )}
      </Panel>

      <Panel title="Sensibilité · frais et rééquilibrage">
        <DataTable
          rows={data.sensitivity}
          rowKey={(r, i) => `${r.fee_rate}-${r.frequency ?? "none"}-${i}`}
          empty="Aucune sensibilité calculée."
          columns={[
            { key: "fee", header: "Frais", render: (r) => number(r.fee_rate, true) },
            {
              key: "freq",
              header: "Rééquilibrage",
              render: (r) => (r.frequency ? (FREQ_LABELS[r.frequency] ?? r.frequency) : "Buy & Hold"),
            },
            { key: "cagr", header: "CAGR", render: (r) => number(r.metrics?.cagr, true) },
            { key: "sharpe", header: "Sharpe", render: (r) => number(r.metrics?.sharpe) },
            { key: "vol", header: "Volatilité", render: (r) => number(r.metrics?.volatility, true) },
            { key: "dd", header: "Drawdown max", render: (r) => number(r.metrics?.max_drawdown, true) },
          ]}
        />
      </Panel>

      {(data.warnings.length > 0 || data.limitations.length > 0) && (
        <section className="panel">
          {data.warnings.map((w, i) => (
            <p className="alert warn" key={`w-${i}`}>
              {w}
            </p>
          ))}
          <p className="helper">{data.limitations.join(" · ")}</p>
        </section>
      )}
    </div>
  );
}
