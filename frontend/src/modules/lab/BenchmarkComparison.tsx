import { useState } from "react";
import { compareStrategyBenchmark, type Experiment, type StrategyBenchmarkComparison } from "../../api/client";
import { nonNull, toLine } from "../../ui/charts";
import { formatDate, number } from "../../ui/data";
import { Panel } from "../../ui/Panel";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";

const PRESETS = [100, 80, 50, 30, 0] as const;
const METRICS = [
  ["Rendement total", "total_return", true],
  ["Rendement annualisé", "cagr", true],
  ["Volatilité annualisée", "volatility", true],
  ["Drawdown maximal", "max_drawdown", true],
  ["Sharpe", "sharpe", false],
] as const;

export function BenchmarkComparison({ strategy }: { strategy: Experiment }) {
  const [preset, setPreset] = useState<(typeof PRESETS)[number]>(100);
  const [result, setResult] = useState<StrategyBenchmarkComparison | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  return (
    <Panel kicker="BENCHMARK" title="Comparer à un benchmark"
      subtitle="Exemples en USD : MSCI World Net Total Return et ETF iShares US Aggregate Bond (AGG).">
      <div className="row">
        <label>Allocation de référence
          <select value={preset} disabled={busy} onChange={(event) => {
            setPreset(Number(event.target.value) as typeof preset);
            setResult(null);
            setError("");
          }}>
            {PRESETS.map((percent) => <option key={percent} value={percent}>
              {percent} % MSCI World / {100 - percent} % obligations américaines
            </option>)}
          </select>
        </label>
        <button type="button" className="btn primary" disabled={busy} onClick={() => {
          setBusy(true);
          setError("");
          setResult(null);
          void compareStrategyBenchmark(strategy.id, preset).then(setResult)
            .catch((err: unknown) => setError(err instanceof Error ? err.message : "Comparaison indisponible"))
            .finally(() => setBusy(false));
        }}>{busy ? "Calcul en cours…" : "Comparer"}</button>
      </div>
      <p className="helper">Séances communes aux séries, rééquilibrage annuel des allocations mixtes et mêmes frais que la stratégie. L’indice est un proxy non négociable.</p>
      {error && <p className="alert error" role="alert">{error}</p>}
      {result && <div className="stack">
        <p className="helper">Période commune : {formatDate(result.first)} – {formatDate(result.last)} · {result.sessions} séances. Les frais initiaux sont inclus dans la base 100.</p>
        <h3>Performance cumulée · base 100</h3>
        <TimeSeriesChart height={360} series={nonNull([
          toLine(result.strategy.name, result.strategy.base_100, 0),
          toLine(result.benchmark.name, result.benchmark.base_100, 1),
        ])} />
        <div className="table-wrap"><table><thead><tr><th>Mesure</th><th>{result.strategy.name}</th><th>{result.benchmark.name}</th></tr></thead>
          <tbody>{METRICS.map(([label, key, percent]) => <tr key={key}><th>{label}</th>
            <td>{number(result.strategy.metrics[key], percent)}</td><td>{number(result.benchmark.metrics[key], percent)}</td></tr>)}</tbody>
        </table></div>
        {result.exclusions && Object.values(result.exclusions).some((dates) => dates.length > 0) &&
          <p className="alert warn">Certaines séances ont été exclues pour conserver les dates communes. Vérifiez les calendriers des séries.</p>}
        {result.warnings.map((warning, index) => <p className="helper" key={index}>{warning}</p>)}
      </div>}
    </Panel>
  );
}
