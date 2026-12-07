import { useRef, useState } from "react";
import { getExperiment, recordedAnalytics, type Experiment } from "../../api/client";
import { CHART_THEME, nonNull, PALETTE, toLine } from "../../ui/charts";
import { isPercentMetric, number, object, series } from "../../ui/data";
import { DataTable } from "../../ui/DataTable";
import { KpiStrip } from "../../ui/KpiStrip";
import { Panel } from "../../ui/Panel";
import { AreaStackChart, BarChart, Heatmap } from "../../ui/QuantCharts";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";
import { useAsync } from "../../ui/useAsync";

const TABS = ["Synthèse", "Performance", "Risque", "Allocation", "Transactions"] as const;
type Tab = (typeof TABS)[number];

const METRICS: [string, string][] = [
  ["Rendement total", "total_return"],
  ["Rendement annualisé", "cagr"],
  ["Volatilité annualisée", "volatility"],
  ["Drawdown maximal", "max_drawdown"],
  ["Sharpe", "sharpe"],
  ["Sortino", "sortino"],
  ["Calmar", "calmar"],
  ["Rendement benchmark", "benchmark_total_return"],
  ["Surperformance totale", "excess_total_return"],
  ["Tracking error", "tracking_error"],
  ["Bêta", "beta"],
  ["Alpha annualisé", "alpha"],
  ["Information ratio", "information_ratio"],
  ["Frais", "fees"],
  ["Ordres", "orders"],
  ["Ordres première date", "initial_orders"],
  ["Arbitrages (dates)", "rebalance_dates"],
  ["Arbitrages annualisés", "rebalance_dates_annualized"],
  ["Turnover cumulé", "turnover"],
  ["Turnover annualisé", "turnover_annualized"],
];

const MONTHS = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"];

const ROLLING_LABELS: Record<string, string> = {
  return: "Rendement",
  volatility: "Volatilité",
  sharpe: "Sharpe",
  beta: "Bêta",
  tracking_error: "Tracking error",
};

export function AnalyticsView({
  primary,
  compareIds,
}: {
  primary: Experiment;
  compareIds: string[];
}) {
  const [tab, setTab] = useState<Tab>("Synthèse");
  const [log, setLog] = useState(false);
  const [rollingMetric, setRollingMetric] = useState("return");
  const cache = useRef(new Map<string, Experiment>());

  const ids = [primary.id, ...compareIds.filter((id) => id !== primary.id)];
  const key = ids.join(",");

  const loaded = useAsync(
    async (signal) => {
      const requested = key.split(",");
      const [records, supplement] = await Promise.all([
        Promise.all(
          requested.map(async (id) => {
            if (id === primary.id) return primary;
            const cached = cache.current.get(id);
            if (cached) return cached;
            const rec = await getExperiment(id, signal);
            cache.current.set(id, rec);
            return rec;
          }),
        ),
        recordedAnalytics(requested, signal),
      ]);
      return { records, supplement };
    },
    [key, primary],
  );

  if (loaded.status === "loading" && !loaded.data) {
    return <p className="helper">Chargement des analyses enregistrées…</p>;
  }
  if (loaded.status === "error") {
    return (
      <div className="alert error" role="alert">
        Analyse indisponible : {loaded.error}
      </div>
    );
  }

  const records = loaded.data?.records ?? [primary];
  const supplement = loaded.data?.supplement ?? null;
  const selected = records.find((r) => r.id === primary.id) ?? primary;
  const result = object(selected.result);
  const analytics = object(result.analytics);
  const metricsObj = object(analytics.metrics);
  const others = supplement?.comparison_warning && records.length > 1 ? [selected] : records;

  // Performance series
  const perfLines = nonNull(
    others.flatMap((r, i) => {
      const a = object(object(r.result).analytics);
      const benchName = String(object(object(r.result).metadata).benchmark ?? "");
      return [
        toLine(r.name, a.base_100, i, false),
        toLine(`${r.name} · benchmark ${benchName}`, a.benchmark_base_100, i, true),
      ];
    }),
  );

  // Drawdown series
  const drawdownLines = nonNull(
    others.map((r, i) => toLine(r.name, object(object(r.result).analytics).drawdown, i)),
  );

  // Annual returns bar chart
  const annualYears = [
    ...new Set(others.flatMap((r) => series(object(object(r.result).analytics).annual_returns).map(([y]) => y))),
  ].sort();
  const annualSeries = others.map((r, i) => {
    const map = Object.fromEntries(series(object(object(r.result).analytics).annual_returns));
    return { name: r.name, values: annualYears.map((y) => map[y] ?? null), color: PALETTE[i % PALETTE.length] };
  });

  // Monthly heatmap
  const monthly = series(analytics.monthly_returns);
  const monthlyYears = [...new Set(monthly.map(([d]) => d.slice(0, 4)))];
  const monthlyLookup = Object.fromEntries(monthly);
  const monthlyMatrix = monthlyYears.map((y) =>
    MONTHS.map((_, i) => monthlyLookup[`${y}-${String(i + 1).padStart(2, "0")}`] ?? null),
  );

  // Correlation heatmap
  const corr = supplement?.correlation;
  const corrIds = corr ? Object.keys(corr) : [];
  const corrLabels = corrIds.map((id) => records.find((r) => r.id === id)?.name ?? id);
  const corrMatrix = corrIds.map((y) => corrIds.map((x) => corr?.[y]?.[x] ?? null));

  // Rolling stats
  const rollingRows = Object.entries(object(analytics.rolling)).sort(([a], [b]) => a.localeCompare(b));
  const rollingAvailable = Object.keys(ROLLING_LABELS).filter((k) =>
    rollingRows.some(([, row]) => typeof object(row)[k] === "number" && Number.isFinite(object(row)[k])),
  );
  const activeRolling = rollingAvailable.includes(rollingMetric) ? rollingMetric : (rollingAvailable[0] ?? "return");
  const rollingLine = toLine(
    ROLLING_LABELS[activeRolling] ?? activeRolling,
    Object.fromEntries(
      rollingRows.map(([d, row]) => [d, object(row)[activeRolling]]),
    ),
    1,
  );

  // Allocations
  const weightRows = Object.entries(object(result.weights)).sort(([a], [b]) => a.localeCompare(b));
  const weightDates = weightRows.map(([d]) => d);
  const assetNames = [...new Set(weightRows.flatMap(([, row]) => Object.keys(object(row))))];
  const cashObj = object(supplement?.cash_weights?.[selected.id]);
  const layers = assetNames.map((asset, i) => ({
    name: asset,
    color: PALETTE[i % PALETTE.length],
    values: weightRows.map(([, row]) => {
      const v = object(row)[asset];
      return typeof v === "number" && Number.isFinite(v) ? v : 0;
    }),
  }));
  if (series(cashObj).length && weightDates.every((d) => typeof cashObj[d] === "number")) {
    layers.push({
      name: "Trésorerie",
      color: CHART_THEME.cash,
      values: weightDates.map((d) => cashObj[d] as number),
    });
  }

  const tx = Array.isArray(result.transactions) ? result.transactions.map(object) : [];

  return (
    <div className="stack">
      <div className="tabs" role="tablist" aria-label="Analyses">
        {TABS.map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>

      {records.length > 1 && (
        <div className="alert">
          Comparaison descriptive · Vérifiez les dates, frais, devises, benchmarks et provenance.{" "}
          {supplement?.comparison_warning && <>Superposition désactivée : {supplement.comparison_warning}</>}
          {supplement?.provenance_warning && <> {supplement.provenance_warning}</>}
        </div>
      )}

      {tab === "Synthèse" && (
        <>
          <KpiStrip
            items={[
              { label: "Rendement total", value: number(metricsObj.total_return, true) },
              { label: "CAGR", value: number(metricsObj.cagr, true) },
              { label: "Volatilité", value: number(metricsObj.volatility, true) },
              { label: "Drawdown max", value: number(metricsObj.max_drawdown, true) },
              { label: "Sharpe", value: number(metricsObj.sharpe) },
              { label: "Turnover ann.", value: number(metricsObj.turnover_annualized, true) },
            ]}
          />

          <Panel
            kicker="PERFORMANCE ANALYTICS"
            title="Statistiques comparées"
            subtitle="Mesures calculées par le moteur · — = non disponible"
          >
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Mesure</th>
                    {records.map((r, i) => (
                      <th key={r.id}>
                        <span className="legend-item">
                          <span className="legend-dot" style={{ background: PALETTE[i % PALETTE.length] }} />
                          {r.name}
                        </span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {METRICS.map(([label, keyName]) => (
                    <tr key={keyName}>
                      <th>{label}</th>
                      {records.map((r) => (
                        <td key={r.id}>
                          {number(object(object(object(r.result).analytics).metrics)[keyName], isPercentMetric(keyName))}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel
            kicker="PERFORMANCE ANALYTICS"
            title="Rendements annuels"
            subtitle="Calculés par le moteur, frais initiaux inclus"
          >
            <BarChart categories={annualYears} series={annualSeries} percent />
          </Panel>
        </>
      )}

      {tab === "Performance" && (
        <>
          <Panel
            kicker="PERFORMANCE ANALYTICS"
            title="Performance cumulée · base 100"
            subtitle="Les benchmarks enregistrés sont en pointillés."
            actions={
              <div className="tabs" style={{ borderBottom: "none", paddingBottom: 0 }}>
                <button type="button" className={!log ? "active" : ""} onClick={() => setLog(false)}>
                  Linéaire
                </button>
                <button type="button" className={log ? "active" : ""} onClick={() => setLog(true)}>
                  Logarithmique
                </button>
              </div>
            }
          >
            <TimeSeriesChart series={perfLines} log={log} height={360} />
          </Panel>

          <Panel
            kicker="PERFORMANCE ANALYTICS"
            title={`Rendements mensuels · ${selected.name}`}
            subtitle="Cases manquantes : période ou donnée indisponible"
          >
            <Heatmap xLabels={MONTHS} yLabels={monthlyYears} matrix={monthlyMatrix} percent />
          </Panel>
        </>
      )}

      {tab === "Risque" && (
        <>
          <Panel
            kicker="PERFORMANCE ANALYTICS"
            title="Drawdowns comparés"
            subtitle="Repli depuis le plus haut, capital initial inclus"
          >
            <TimeSeriesChart series={drawdownLines} percent height={300} />
          </Panel>

          <Panel
            kicker="PERFORMANCE ANALYTICS"
            title="Corrélation des rendements par séance"
            subtitle="Même devise et mêmes séances requises · Pearson"
          >
            {corrIds.length ? (
              <Heatmap xLabels={corrLabels} yLabels={corrLabels} matrix={corrMatrix} />
            ) : (
              <p className="helper">{supplement?.comparison_warning ?? "Données indisponibles."}</p>
            )}
          </Panel>

          <Panel
            kicker="PERFORMANCE ANALYTICS"
            title="Statistiques glissantes"
            subtitle={`Fenêtre : ${String(object(analytics.metadata).rolling_window ?? "—")} séances · ${selected.name}`}
            actions={
              rollingAvailable.length > 0 && (
                <select value={activeRolling} onChange={(e) => setRollingMetric(e.target.value)} style={{ width: "auto" }}>
                  {rollingAvailable.map((k) => (
                    <option key={k} value={k}>
                      {ROLLING_LABELS[k] ?? k}
                    </option>
                  ))}
                </select>
              )
            }
          >
            {rollingLine ? (
              <TimeSeriesChart series={[rollingLine]} percent={isPercentMetric(activeRolling)} height={280} />
            ) : (
              <p className="helper">Données indisponibles.</p>
            )}
          </Panel>
        </>
      )}

      {tab === "Allocation" && (
        <>
          <Panel
            kicker="PERFORMANCE ANALYTICS"
            title={`Allocations historiques · ${selected.name}`}
            subtitle="Poids effectifs des actifs et part de trésorerie"
          >
            <AreaStackChart dates={weightDates} layers={layers} />
            {!series(cashObj).length && (
              <p className="helper">Trésorerie indisponible : historique de liquidités ou NAV absent.</p>
            )}
          </Panel>

          <Panel
            kicker="PERFORMANCE ANALYTICS"
            title="Exposition économique"
            subtitle="Levier pondéré déclaré ; différent des poids investis"
          >
            {Object.keys(object(object(result.metadata).leverage)).length > 0 && (
              <KpiStrip
                items={Object.entries(object(object(result.metadata).leverage)).map(([asset, factor]) => ({
                  label: asset,
                  value: `× ${number(factor)}`,
                }))}
              />
            )}
            {toLine("Exposition", result.exposure, 2) ? (
              <TimeSeriesChart series={nonNull([toLine("Exposition", result.exposure, 2)])} percent height={260} />
            ) : (
              <p className="helper">Aucun facteur de levier déclaré dans ce backtest.</p>
            )}
          </Panel>
        </>
      )}

      {tab === "Transactions" && (
        <Panel
          kicker="PERFORMANCE ANALYTICS"
          title={`Transactions · ${selected.name}`}
          subtitle="Quantités signées, prix et commissions enregistrés · turnover hors première date de transactions"
        >
          <KpiStrip
            items={[
              { label: "Frais", value: number(metricsObj.fees) },
              { label: "Ordres", value: number(metricsObj.orders) },
              { label: "Ordres initiaux", value: number(metricsObj.initial_orders) },
              { label: "Arbitrages", value: number(metricsObj.rebalance_dates) },
              { label: "Turnover cumulé", value: number(metricsObj.turnover, true) },
              { label: "Turnover ann.", value: number(metricsObj.turnover_annualized, true) },
            ]}
          />
          <DataTable
            rows={tx}
            rowKey={(_, i) => i}
            empty="Aucune transaction enregistrée."
            columns={[
              { key: "date", header: "Date", render: (t) => String(t.Date ?? "—").slice(0, 10) },
              { key: "asset", header: "Actif", render: (t) => String(t.Security ?? "—") },
              {
                key: "qty",
                header: "Quantité",
                render: (t) =>
                  typeof t.quantity === "number"
                    ? t.quantity.toLocaleString("fr-FR", { maximumFractionDigits: 6 })
                    : "—",
              },
              { key: "price", header: "Prix", render: (t) => number(t.price) },
              { key: "comm", header: "Commission", render: (t) => number(t.commission) },
            ]}
          />
        </Panel>
      )}

      <div className="alert warn">
        <strong>Limites de l’analyse</strong>
        <p style={{ marginTop: 4 }}>
          Simulation historique : les données peuvent être révisées et leur disponibilité historique ainsi que le
          calendrier ne sont pas nécessairement vérifiés. Les indices sont des proxies non négociables.
        </p>
        {records.flatMap((r) =>
          r.warnings.map((w, i) => (
            <p key={`${r.id}-${i}`} style={{ marginTop: 4 }}>
              • {r.name} : {w}
            </p>
          )),
        )}
      </div>
    </div>
  );
}
