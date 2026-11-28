import { lazy, Suspense, useEffect, useRef, useState } from "react";
import type { Data } from "plotly.js";
import {
  getExperiment,
  recordedAnalytics,
  type Experiment,
  type RecordedAnalytics,
} from "../../api/client";
import { object, number, series } from "./data";
const Chart = lazy(() => import("./Chart"));
const colors = [
  "#63d7ad",
  "#82a7ff",
  "#e3ba75",
  "#c496e7",
  "#ec8791",
  "#77c8d0",
  "#b6d776",
  "#cf91af",
  "#8ba8a4",
  "#e0cb94",
  "#b5a4df",
  "#db9b79",
];
const tabs = [
  "Synthèse",
  "Performance",
  "Risque",
  "Allocation",
  "Transactions",
] as const;
type Tab = (typeof tabs)[number];
const line = (
  name: string,
  value: unknown,
  color: string,
  dash = false,
): Partial<Data> => {
  const points = Object.entries(object(value))
    .sort(([a], [b]) => a.localeCompare(b))
    .map(
      ([date, item]) =>
        [
          date,
          typeof item === "number" && Number.isFinite(item) ? item : null,
        ] as const,
    );
  return {
    type: "scatter",
    mode: "lines",
    name,
    x: points.map((p) => p[0]),
    y: points.map((p) => p[1]),
    line: { color, width: 2, ...(dash ? { dash: "dot" as const } : {}) },
  };
};
const plot = (
  data: Partial<Data>[],
  opts: {
    percent?: boolean;
    log?: boolean;
    heatmap?: boolean;
    xCategory?: boolean;
    height?: number;
  } = {},
) =>
  data.length ? (
    <Suspense fallback={<p className="no-data">Chargement du graphique…</p>}>
      <Chart
        data={data}
        height={opts.height ?? 290}
        percent={opts.percent}
        log={opts.log}
        heatmap={opts.heatmap}
        xCategory={opts.xCategory}
      />
    </Suspense>
  ) : (
    <p className="no-data">Données indisponibles.</p>
  );
const metrics: [string, string, boolean][] = [
  ["Rendement total", "total_return", true],
  ["Rendement annualisé", "cagr", true],
  ["Volatilité annualisée", "volatility", true],
  ["Drawdown maximal", "max_drawdown", true],
  ["Sharpe", "sharpe", false],
  ["Sortino", "sortino", false],
  ["Calmar", "calmar", false],
  ["Rendement benchmark", "benchmark_total_return", true],
  ["Surperformance totale", "excess_total_return", true],
  ["Tracking error", "tracking_error", true],
  ["Bêta", "beta", false],
  ["Alpha annualisé", "alpha", true],
  ["Information ratio", "information_ratio", false],
  ["Frais", "fees", false],
  ["Ordres", "orders", false],
  ["Ordres première date", "initial_orders", false],
  ["Arbitrages (dates)", "rebalance_dates", false],
  ["Arbitrages annualisés", "rebalance_dates_annualized", false],
  ["Turnover cumulé", "turnover", true],
  ["Turnover annualisé", "turnover_annualized", true],
];
function Panel({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="panel analytics-panel">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">PERFORMANCE ANALYTICS</span>
          <h3>{title}</h3>
          {subtitle && <p>{subtitle}</p>}
        </div>
      </div>
      {children}
    </div>
  );
}
export default function Analytics({
  primary,
  compareIds,
}: {
  primary: Experiment;
  compareIds: string[];
}) {
  const [tab, setTab] = useState<Tab>("Synthèse");
  const [log, setLog] = useState(false);
  const [rollingMetric, setRollingMetric] = useState("return");
  const [records, setRecords] = useState<Experiment[]>([primary]);
  const [supplement, setSupplement] = useState<RecordedAnalytics | null>(null);
  const [loadedKey, setLoadedKey] = useState("");
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [error, setError] = useState("");
  const cache = useRef(new Map<string, Experiment>());
  const ids = [primary.id, ...compareIds.filter((id) => id !== primary.id)];
  const key = ids.join(",");
  useEffect(() => {
    let active = true;
    const requested = key.split(",");
    Promise.all([
      Promise.all(
        requested.map(async (id) => {
          if (id === primary.id) return primary;
          const cached = cache.current.get(id);
          if (cached) return cached;
          const record = await getExperiment(id);
          cache.current.set(id, record);
          return record;
        }),
      ),
      recordedAnalytics(requested),
    ])
      .then(([r, extra]) => {
        if (active) {
          setRecords(r);
          setSupplement(extra);
          setLoadedKey(key);
          setState("ok");
        }
      })
      .catch((e) => {
        if (active) {
          setLoadedKey(key);
          setState("error");
          setError(e.message);
        }
      });
    return () => {
      active = false;
    };
  }, [key, primary]);
  const selected = records.find((r) => r.id === primary.id) ?? primary;
  const result = object(selected.result),
    analytics = object(result.analytics);
  const others =
    supplement?.comparison_warning && records.length > 1 ? [selected] : records;
  const perf: Partial<Data>[] = [];
  for (const [i, r] of others.entries()) {
    const a = object(object(r.result).analytics);
    if (series(a.base_100).length)
      perf.push(line(r.name, a.base_100, colors[i % colors.length]));
    if (series(a.benchmark_base_100).length)
      perf.push(
        line(
          `${r.name} · benchmark ${String(object(object(r.result).metadata).benchmark ?? "")}`,
          a.benchmark_base_100,
          colors[i % colors.length],
          true,
        ),
      );
  }
  const draws = others.flatMap((r, i) => {
    const value = object(object(r.result).analytics).drawdown;
    return series(value).length
      ? [line(r.name, value, colors[i % colors.length])]
      : [];
  });
  const annual = others.flatMap((r, i) => {
    const p = series(object(object(r.result).analytics).annual_returns);
    return p.length
      ? [
          {
            type: "bar",
            name: r.name,
            x: p.map((x) => x[0]),
            y: p.map((x) => x[1]),
            marker: { color: colors[i % colors.length] },
          } as Partial<Data>,
        ]
      : [];
  });
  const monthly = series(analytics.monthly_returns);
  const years = [...new Set(monthly.map(([d]) => d.slice(0, 4)))];
  const months = [
    "Jan",
    "Fév",
    "Mar",
    "Avr",
    "Mai",
    "Juin",
    "Juil",
    "Août",
    "Sep",
    "Oct",
    "Nov",
    "Déc",
  ];
  const monthlyLookup = Object.fromEntries(monthly);
  const heat: Partial<Data>[] = years.length
    ? [
        {
          type: "heatmap",
          x: months,
          y: years,
          z: years.map((y) =>
            months.map(
              (_, i) =>
                monthlyLookup[`${y}-${String(i + 1).padStart(2, "0")}`] ?? null,
            ),
          ),
          colorscale: [
            [0, "#aa5961"],
            [0.5, "#1b2929"],
            [1, "#65c99f"],
          ],
          ...({ zmid: 0 } as object),
          hovertemplate: "%{y} %{x}: %{z:.2%}<extra></extra>",
          colorbar: { tickformat: ".0%" },
        },
      ]
    : [];
  const rollingRows = Object.entries(object(analytics.rolling)).sort(
    ([a], [b]) => a.localeCompare(b),
  );
  const rolling = [
    "return",
    "volatility",
    "sharpe",
    "beta",
    "tracking_error",
  ].flatMap((k, i) => {
    const points = rollingRows.map(([d, row]) => {
      const v = object(row)[k];
      return [
        d,
        typeof v === "number" && Number.isFinite(v) ? v : null,
      ] as const;
    });
    return points.some(([, value]) => value !== null)
      ? [
          {
            key: k,
            data: [line(k, Object.fromEntries(points), colors[i])],
            percent: k !== "sharpe" && k !== "beta",
          },
        ]
      : [];
  });
  const weightRows = Object.entries(object(result.weights)).sort(([a], [b]) =>
    a.localeCompare(b),
  );
  const assetNames = [
    ...new Set(weightRows.flatMap(([, r]) => Object.keys(object(r)))),
  ];
  const cash = object(supplement?.cash_weights?.[selected.id]);
  const stacks: Partial<Data>[] = assetNames.map((asset, i) => ({
    type: "scatter",
    mode: "lines",
    stackgroup: "allocation",
    name: asset,
    x: weightRows.map(([d]) => d),
    y: weightRows.map(([, r]) =>
      typeof object(r)[asset] === "number"
        ? (object(r)[asset] as number)
        : null,
    ),
    line: { color: colors[i % colors.length], width: 1 },
    fillcolor: colors[i % colors.length],
  }));
  if (
    series(cash).length &&
    weightRows.every(([d]) => typeof cash[d] === "number")
  )
    stacks.push({
      type: "scatter",
      mode: "lines",
      stackgroup: "allocation",
      name: "Trésorerie",
      x: weightRows.map(([d]) => d),
      y: weightRows.map(([d]) => cash[d] as number),
      line: { color: "#657a73", width: 1 },
      fillcolor: "#657a73",
    });
  const tx = Array.isArray(result.transactions)
    ? result.transactions.map(object)
    : [];
  const corr = supplement?.correlation;
  const corrIds = corr ? Object.keys(corr) : [];
  const correlation: Partial<Data>[] = corrIds.length
    ? [
        {
          type: "heatmap",
          x: corrIds.map((id) => records.find((r) => r.id === id)?.name ?? id),
          y: corrIds.map((id) => records.find((r) => r.id === id)?.name ?? id),
          z: corrIds.map((y) => corrIds.map((x) => corr?.[y]?.[x] ?? null)),
          zmin: -1,
          zmax: 1,
          colorscale: [
            [0, "#ba6b72"],
            [0.5, "#1b2929"],
            [1, "#63d7ad"],
          ],
          hovertemplate: "%{y} / %{x}: %{z:.2f}<extra></extra>",
        },
      ]
    : [];
  return (
    <div className="analytics">
      <div className="analytics-tabs" role="tablist" aria-label="Analyses">
        {tabs.map((t) => (
          <button
            key={t}
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>
      {state === "loading" || loadedKey !== key ? (
        <p className="no-data">Chargement des analyses enregistrées…</p>
      ) : state === "error" ? (
        <div className="builder-alert error" role="alert">
          Analyse indisponible : {error}
        </div>
      ) : (
        <>
          {records.length > 1 && (
            <p className="comparison-note">
              Comparaison descriptive · Vérifiez les dates, frais, devises,
              benchmarks et provenance.{" "}
              {supplement?.comparison_warning && (
                <>Superposition désactivée : {supplement.comparison_warning}</>
              )}
              {supplement?.provenance_warning && <> {supplement.provenance_warning}</>}
            </p>
          )}
          {tab === "Synthèse" && (
            <>
              <Panel
                title="Statistiques comparées"
                subtitle="Mesures calculées par le moteur · — = non disponible"
              >
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Mesure</th>
                        {records.map((r, i) => (
                          <th key={r.id}>
                            <span
                              className="legend-dot"
                              style={{ background: colors[i % colors.length] }}
                            />
                            {r.name}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {metrics.map(([label, k, pct]) => (
                        <tr key={k}>
                          <th>{label}</th>
                          {records.map((r) => (
                            <td key={r.id}>
                              {number(
                                object(
                                  object(object(r.result).analytics).metrics,
                                )[k],
                                pct,
                              )}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
              <Panel
                title="Rendements annuels"
                subtitle="Calculés par le moteur, frais initiaux inclus"
              >
                {plot(annual, { percent: true, xCategory: true })}
              </Panel>
            </>
          )}
          {tab === "Performance" && (
            <>
              <Panel
                title="Performance cumulée · base 100"
                subtitle="Les benchmarks enregistrés sont en pointillés."
              >
                <div className="chart-controls">
                  <button
                    className={!log ? "active" : ""}
                    onClick={() => setLog(false)}
                  >
                    Linéaire
                  </button>
                  <button
                    className={log ? "active" : ""}
                    onClick={() => setLog(true)}
                  >
                    Logarithmique
                  </button>
                </div>
                {plot(perf, { log, height: 370 })}
              </Panel>
              <Panel
                title={`Rendements mensuels · ${selected.name}`}
                subtitle="Cases manquantes : période ou donnée indisponible"
              >
                {plot(heat, {
                  heatmap: true,
                  height: Math.max(240, years.length * 35 + 100),
                })}
              </Panel>
            </>
          )}
          {tab === "Risque" && (
            <>
              <Panel
                title="Drawdowns comparés"
                subtitle="Repli depuis le plus haut, capital initial inclus"
              >
                {plot(draws, { percent: true, height: 330 })}
              </Panel>
              <Panel
                title="Corrélation des rendements par séance"
                subtitle="Même devise et mêmes séances requises · Pearson"
              >
                {correlation.length ? (
                  plot(correlation, { heatmap: true, height: 340 })
                ) : (
                  <p className="no-data">
                    {supplement?.comparison_warning ?? "Données indisponibles."}
                  </p>
                )}
              </Panel>
              <Panel
                title="Statistiques glissantes"
                subtitle={`Fenêtre : ${String(object(analytics.metadata).rolling_window ?? "—")} séances · ${selected.name}`}
              >
                <label className="rolling-select">
                  Mesure{" "}
                  <select
                    value={rollingMetric}
                    onChange={(e) => setRollingMetric(e.target.value)}
                  >
                    {rolling.map((r) => (
                      <option key={r.key} value={r.key}>
                        {
                          (
                            {
                              return: "Rendement",
                              volatility: "Volatilité",
                              sharpe: "Sharpe",
                              beta: "Bêta",
                              tracking_error: "Tracking error",
                            } as Record<string, string>
                          )[r.key]
                        }
                      </option>
                    ))}
                  </select>
                </label>
                {rolling.find((r) => r.key === rollingMetric) ? (
                  plot(rolling.find((r) => r.key === rollingMetric)!.data, {
                    percent: rolling.find((r) => r.key === rollingMetric)!
                      .percent,
                  })
                ) : (
                  <p className="no-data">Données indisponibles.</p>
                )}
              </Panel>
            </>
          )}
          {tab === "Allocation" && (
            <>
              <Panel
                title={`Allocations historiques · ${selected.name}`}
                subtitle="Poids effectifs des actifs et part de trésorerie"
              >
                {plot(stacks, { percent: true, height: 340 })}
                {!series(cash).length && (
                  <p className="chart-note">
                    Trésorerie indisponible : historique de liquidités ou NAV
                    absent.
                  </p>
                )}
              </Panel>
              <Panel
                title="Exposition économique"
                subtitle="Levier pondéré déclaré ; différent des poids investis"
              >
                {Object.keys(object(object(result.metadata).leverage)).length >
                  0 && (
                  <div className="transaction-summary">
                    {Object.entries(
                      object(object(result.metadata).leverage),
                    ).map(([asset, factor]) => (
                      <div key={asset}>
                        <span>{asset}</span>
                        <strong>× {number(factor)}</strong>
                      </div>
                    ))}
                  </div>
                )}
                {series(result.exposure).length ? (
                  plot([line("Exposition", result.exposure, colors[2])], {
                    percent: true,
                  })
                ) : (
                  <p className="no-data">
                    Exposition indisponible : aucun facteur de levier déclaré
                    dans ce backtest.
                  </p>
                )}
              </Panel>
            </>
          )}
          {tab === "Transactions" && (
            <Panel
              title={`Transactions · ${selected.name}`}
              subtitle="Quantités signées, prix et commissions enregistrés · turnover hors première date de transactions"
            >
              <div className="transaction-summary">
                {[
                  "fees",
                  "orders",
                  "initial_orders",
                  "rebalance_dates",
                  "turnover",
                  "turnover_annualized",
                ].map((k) => (
                  <div key={k}>
                    <span>{metrics.find((x) => x[1] === k)?.[0] ?? k}</span>
                    <strong>
                      {number(
                        object(analytics.metrics)[k],
                        k.startsWith("turnover"),
                      )}
                    </strong>
                  </div>
                ))}
              </div>
              {tx.length ? (
                <div className="table-scroll transaction-table">
                  <table>
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Actif</th>
                        <th>Quantité</th>
                        <th>Prix</th>
                        <th>Commission</th>
                      </tr>
                    </thead>
                    <tbody>
                      {tx.map((t, i) => (
                        <tr key={i}>
                          <td>{String(t.Date ?? "—").slice(0, 10)}</td>
                          <td>{String(t.Security ?? "—")}</td>
                          <td>
                            {typeof t.quantity === "number"
                              ? t.quantity.toLocaleString("fr-FR", {
                                  maximumFractionDigits: 6,
                                })
                              : "—"}
                          </td>
                          <td>{number(t.price)}</td>
                          <td>{number(t.commission)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="no-data">Aucune transaction enregistrée.</p>
              )}
            </Panel>
          )}
          <div className="warning">
            <div>
              <strong>Limites de l’analyse</strong>
              <p>
                Simulation historique : les données peuvent être révisées et
                leur disponibilité historique ainsi que le calendrier ne sont
                pas nécessairement vérifiés. Les indices sont des proxies non
                négociables. Les performances passées ne garantissent pas les
                résultats futurs.
              </p>
              {records.flatMap((r) =>
                r.warnings.map((w, i) => (
                  <p key={`${r.id}-${i}`}>
                    • {r.name} : {w}
                  </p>
                )),
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
