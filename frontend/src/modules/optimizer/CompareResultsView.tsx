import { useState } from "react";
import { ArrowUpRight, Check, Save, Sliders } from "lucide-react";
import {
  saveStrategy,
  type OptimizeCompareResponse,
  type OptimizeMethodResult,
} from "../../api/client";
import { nonNull, PALETTE, toLine } from "../../ui/charts";
import { formatDate, number } from "../../ui/data";
import { Panel } from "../../ui/Panel";
import { BarChart, ScatterChart } from "../../ui/QuantCharts";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";
import { buildStrategyDraft, METHOD_LABELS, type ManualSeed, type RebalanceChoice } from "./model";

type SortKey = "cagr" | "sharpe" | "volatility" | "max_drawdown";

export function CompareResultsView({
  comparison,
  onAdjustWeights,
  onOpenStrategy,
  onError,
}: {
  comparison: OptimizeCompareResponse;
  onAdjustWeights: (seed: ManualSeed) => void;
  onOpenStrategy: (id: string) => void;
  onError: (msg: string) => void;
}) {
  const [sortBy, setSortBy] = useState<SortKey>("sharpe");
  const [savingMethod, setSavingMethod] = useState<string | null>(null);
  const [savedIds, setSavedIds] = useState<Record<string, string>>({});

  const okResults = comparison.results.filter((r) => r.status === "ok" && r.weights);
  const sorted = [...comparison.results].sort((a, b) => {
    if (a.status !== b.status) return a.status === "ok" ? -1 : 1;
    const va = a.test_metrics?.[sortBy] ?? -Infinity;
    const vb = b.test_metrics?.[sortBy] ?? -Infinity;
    if (sortBy === "volatility") return va - vb;
    return vb - va;
  });

  const rebalanceChoice: RebalanceChoice =
    comparison.rebalance === "monthly" || comparison.rebalance === "quarterly"
      ? comparison.rebalance
      : "buy_hold";

  const handleSave = async (row: OptimizeMethodResult) => {
    if (!row.weights) return;
    setSavingMethod(row.method);
    onError("");
    try {
      const label = METHOD_LABELS[row.method] ?? row.method;
      const draft = buildStrategyDraft({
        name: `${label} (${comparison.assets.slice(0, 3).join("/")}${comparison.assets.length > 3 ? "…" : ""})`,
        weights: row.weights,
        currency: comparison.currency,
        start: comparison.periods.train[0],
        end: comparison.periods.test[1],
        rebalance: rebalanceChoice,
        feeRate: comparison.fee_rate,
        initialCash: comparison.initial_cash,
        allowIndexProxy: comparison.allow_index_proxy,
        calendarPolicy: comparison.calendar_policy,
      });
      const created = await saveStrategy(draft);
      setSavedIds((prev) => ({ ...prev, [row.method]: created.id }));
    } catch (err: unknown) {
      onError(err instanceof Error ? err.message : "Impossible d’enregistrer la stratégie");
    } finally {
      setSavingMethod(null);
    }
  };

  const handleAdjust = (row: OptimizeMethodResult) => {
    if (!row.weights) return;
    const label = METHOD_LABELS[row.method] ?? row.method;
    onAdjustWeights({
      name: `${label} — ajustée`,
      assets: [...comparison.assets],
      weights: { ...row.weights },
      currency: comparison.currency,
      rebalance: rebalanceChoice,
      feeRate: comparison.fee_rate,
      initialCash: comparison.initial_cash,
      allowIndexProxy: comparison.allow_index_proxy,
    });
  };

  const barSeries = (field: "weights" | "risk_contributions") =>
    okResults.map((r, i) => ({
      name: METHOD_LABELS[r.method] ?? r.method,
      color: PALETTE[i % PALETTE.length],
      values: comparison.assets.map((asset) => {
        const val = r[field]?.[asset];
        return typeof val === "number" ? val : null;
      }),
    }));

  const frontierPoints = (comparison.frontier ?? []).map((p) => ({
    x: p.volatility,
    y: p.expected_return,
    label: Object.entries(p.weights)
      .map(([a, w]) => `${a} ${number(w, true)}`)
      .join(" · "),
  }));

  const methodPoints = okResults
    .filter((r) => typeof r.volatility === "number" && typeof r.expected_return === "number")
    .map((r, i) => ({
      x: r.volatility as number,
      y: r.expected_return as number,
      label: METHOD_LABELS[r.method] ?? r.method,
      color: PALETTE[i % PALETTE.length],
    }));

  const scatterGroups = [
    ...(frontierPoints.length > 1
      ? [{ name: "Frontière efficiente", color: "#64748b", points: frontierPoints }]
      : []),
    ...methodPoints.map((pt) => ({
      name: pt.label,
      color: pt.color,
      points: [{ x: pt.x, y: pt.y, label: pt.label }],
    })),
  ];

  return (
    <div className="stack">
      <Panel
        kicker="COMPARAISON HORS ÉCHANTILLON"
        title={`Résultats des ${comparison.results.length} optimiseurs`}
        subtitle={`Train : ${formatDate(comparison.periods.train[0])} → ${formatDate(comparison.periods.train[1])} (${comparison.periods.train_sessions} séances) · Test : ${formatDate(comparison.periods.test[0])} → ${formatDate(comparison.periods.test[1])} (${comparison.periods.test_sessions} séances)`}
      >
        <div className="row" style={{ marginBottom: 8 }}>
          <span className="helper">Trier par (période Test) :</span>
          {(
            [
              ["sharpe", "Sharpe"],
              ["cagr", "CAGR"],
              ["volatility", "Volatilité min"],
              ["max_drawdown", "Drawdown max"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`btn ${sortBy === key ? "primary" : ""}`}
              onClick={() => setSortBy(key)}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Méthode</th>
                <th>CAGR (Test)</th>
                <th>Sharpe (Test)</th>
                <th>Volatilité (Test)</th>
                <th>Drawdown max (Test)</th>
                <th>Poids principaux</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((row) => {
                const savedId = savedIds[row.method];
                const topWeights = row.weights
                  ? Object.entries(row.weights)
                      .filter(([, w]) => w >= 0.005)
                      .sort((a, b) => b[1] - a[1])
                      .map(([a, w]) => `${a} ${number(w, true)}`)
                      .join(" · ")
                  : "—";
                return (
                  <tr key={row.method}>
                    <td>
                      <strong>{METHOD_LABELS[row.method] ?? row.method}</strong>
                    </td>
                    {row.status === "ok" ? (
                      <>
                        <td>{number(row.test_metrics?.cagr, true)}</td>
                        <td>{number(row.test_metrics?.sharpe)}</td>
                        <td>{number(row.test_metrics?.volatility, true)}</td>
                        <td>{number(row.test_metrics?.max_drawdown, true)}</td>
                        <td className="helper">{topWeights}</td>
                        <td>
                          <div className="row">
                            {savedId ? (
                              <button
                                type="button"
                                className="btn primary"
                                onClick={() => onOpenStrategy(savedId)}
                              >
                                <Check size={14} /> Ouvrir dans Lab <ArrowUpRight size={14} />
                              </button>
                            ) : (
                              <button
                                type="button"
                                className="btn primary"
                                disabled={savingMethod === row.method}
                                onClick={() => void handleSave(row)}
                              >
                                <Save size={14} />{" "}
                                {savingMethod === row.method ? "Enregistrement…" : "Enregistrer"}
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn"
                              onClick={() => handleAdjust(row)}
                            >
                              <Sliders size={14} /> Ajuster
                            </button>
                          </div>
                        </td>
                      </>
                    ) : (
                      <td colSpan={6} className="helper">
                        Indisponible : {row.error}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>

      {okResults.length > 0 && (
        <>
          <Panel
            title="Performance hors échantillon (Test · base 100)"
            subtitle="Poids calibrés uniquement sur Train, évalués sur la période Test disjointe."
          >
            <TimeSeriesChart
              height={340}
              series={nonNull(
                okResults.map((r, i) =>
                  r.test_base_100 ? toLine(METHOD_LABELS[r.method] ?? r.method, r.test_base_100, i) : null,
                ),
              )}
            />
          </Panel>

          <div className="two-col">
            <Panel title="Allocation par actif (%)">
              <BarChart categories={comparison.assets} series={barSeries("weights")} height={260} percent />
            </Panel>
            <Panel title="Contribution au risque (Train)">
              <BarChart
                categories={comparison.assets}
                series={barSeries("risk_contributions")}
                height={260}
                percent
              />
            </Panel>
          </div>

          {frontierPoints.length > 1 && (
            <Panel
              title="Frontière efficiente (estimation Train)"
              subtitle="Position de chaque méthode en volatilité vs rendement attendu annualisés."
            >
              <ScatterChart
                groups={scatterGroups}
                xLabel="Volatilité annualisée"
                yLabel="Rendement attendu annualisé"
                xPercent
                yPercent
                height={280}
              />
            </Panel>
          )}
        </>
      )}

      {comparison.warnings.length > 0 && (
        <section className="panel">
          {comparison.warnings.map((w, i) => (
            <p className="alert warn" key={i}>
              {w}
            </p>
          ))}
        </section>
      )}
    </div>
  );
}
