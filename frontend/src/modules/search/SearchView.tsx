import { useMemo, useState } from "react";
import { Save } from "lucide-react";
import { saveStrategy, type Backtest, type Experiment, type StudyBase } from "../../api/client";
import { nonNull, PALETTE, toLine } from "../../ui/charts";
import { isPercentMetric, number, object } from "../../ui/data";
import { DataTable } from "../../ui/DataTable";
import { DownloadExperiment } from "../../ui/DownloadExperiment";
import { Panel } from "../../ui/Panel";
import { AreaStackChart, Heatmap, ScatterChart } from "../../ui/QuantCharts";
import { TimeSeriesChart } from "../../ui/TimeSeriesChart";

type Trial = {
  id: number;
  status: string;
  parameters: Record<string, unknown>;
  research?: Record<string, unknown> | null;
  validation?: Record<string, unknown> | null;
  error?: string | null;
  worst_rank?: number;
  charts?: Record<string, unknown>;
  effective_config?: StudyBase;
};

function asTrials(value: unknown): Trial[] {
  return Array.isArray(value)
    ? (value.filter((x) => typeof x?.id === "number" && typeof x?.status === "string") as Trial[])
    : [];
}

export function SearchView({
  searches,
  searchQuery,
  onSearchQuery,
  selectedId,
  onSelectId,
  detail,
  onNotice,
  onError,
}: {
  searches: Experiment[];
  searchQuery: string;
  onSearchQuery: (q: string) => void;
  selectedId: string;
  onSelectId: (id: string) => void;
  detail: Experiment | null;
  onNotice: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [trialId, setTrialId] = useState<number | null>(null);
  const [statusFilter, setStatusFilter] = useState("all");
  const [sort, setSort] = useState("rank");
  const [phase, setPhase] = useState<"research" | "validation">("validation");
  const [metric, setMetric] = useState("");
  const [heatParam, setHeatParam] = useState("");
  const [heatSecond, setHeatSecond] = useState("");
  const [paretoX, setParetoX] = useState("");
  const [paretoY, setParetoY] = useState("");
  const [compared, setCompared] = useState<number[]>([]);

  const data = object(detail?.result);
  const trialList = useMemo(() => asTrials(data.trials), [data.trials]);
  const selected =
    trialList.find((t) => t.id === trialId) ??
    trialList.find((t) => t.id === data.selected) ??
    trialList[0];
  const pareto = Array.isArray(data.pareto) ? (data.pareto as number[]) : [];
  const objectiveNames = Object.keys(object(data.objectives));
  const chosenMetric = objectiveNames.includes(metric) ? metric : (objectiveNames[0] ?? "cagr");

  const filtered = useMemo(
    () =>
      trialList
        .filter((t) => statusFilter === "all" || t.status === statusFilter)
        .sort((a, b) =>
          sort === "rank"
            ? (a.worst_rank ?? Infinity) - (b.worst_rank ?? Infinity) || a.id - b.id
            : sort === "id"
              ? a.id - b.id
              : (typeof b.validation?.[sort] === "number" ? (b.validation[sort] as number) : -Infinity) -
                  (typeof a.validation?.[sort] === "number" ? (a.validation[sort] as number) : -Infinity) ||
                a.id - b.id,
        ),
    [trialList, statusFilter, sort],
  );

  // Sensitivity 1D / 2D
  const parameterNames = Object.keys(object(data.space));
  const hp = parameterNames.includes(heatParam) ? heatParam : (parameterNames[0] ?? "");
  const second = parameterNames.includes(heatSecond) && heatSecond !== hp ? heatSecond : "";
  const sensitivityRows = (Array.isArray(data.sensitivity) ? data.sensitivity : []).map(object);
  const heatEntries = sensitivityRows.filter((x) => x.parameter === hp);

  const cells = (Array.isArray(data.heatmap_cells) ? data.heatmap_cells : []).map(object);
  const rawXs = object(data.space)[hp];
  const rawYs = second ? object(data.space)[second] : undefined;
  const xs = Array.isArray(rawXs) ? rawXs : [...new Set(cells.map((c) => object(c.parameters)[hp]))];
  const ys = second
    ? Array.isArray(rawYs)
      ? rawYs
      : [...new Set(cells.map((c) => object(c.parameters)[second]))]
    : [];
  const matchCell = (x: unknown, y: unknown) =>
    cells.filter((c) => object(c.parameters)[hp] === x && object(c.parameters)[second] === y);
  const ambiguous = Boolean(second) && xs.some((x) => ys.some((y) => matchCell(x, y).length > 1));

  const heatX = second ? xs.map(String) : heatEntries.map((x) => String(x.value));
  const heatY = second ? ys.map(String) : heatEntries.length ? [chosenMetric] : [];
  const heatMatrix: (number | null)[][] = second
    ? ambiguous
      ? []
      : ys.map((y) =>
          xs.map((x) => {
            const val = object(matchCell(x, y)[0]?.validation)[chosenMetric];
            return typeof val === "number" ? val : null;
          }),
        )
    : heatEntries.length
      ? [
          heatEntries.map((x) => {
            const val = object(x.validation_median)[chosenMetric];
            return typeof val === "number" ? val : null;
          }),
        ]
      : [];

  // Pareto
  const complete = trialList.filter((t) => t.status === "complete");
  const ox = objectiveNames.includes(paretoX) ? paretoX : objectiveNames[0];
  const oy = objectiveNames.includes(paretoY) && paretoY !== ox ? paretoY : objectiveNames.find((x) => x !== ox);
  const paretoGroups =
    ox && oy
      ? (["Pareto", "Autres"] as const).map((group, gi) => ({
          name: group,
          color: gi === 0 ? PALETTE[0] : PALETTE[1],
          points: complete
            .filter(
              (t) =>
                pareto.includes(t.id) === (group === "Pareto") &&
                typeof t.validation?.[ox] === "number" &&
                typeof t.validation?.[oy] === "number",
            )
            .map((t) => ({
              x: t.validation![ox] as number,
              y: t.validation![oy] as number,
              label: `Essai #${t.id}`,
            })),
        }))
      : [];

  // Selected & compared curves
  const compareLines = nonNull(
    [
      selected,
      ...compared
        .map((id) => trialList.find((t) => t.id === id))
        .filter((t) => t && t.id !== selected?.id),
    ].map((t, i) =>
      t ? toLine(`Essai ${t.id}`, object(object(t.charts)[phase]).base_100, i) : null,
    ),
  );

  // Selected allocations
  const charts = object(object(selected?.charts)[phase]);
  const allocRows = Object.entries(object(charts.allocations)).sort(([a], [b]) => a.localeCompare(b));
  const allocDates = allocRows.map(([d]) => d);
  const allocAssets = [...new Set(allocRows.flatMap(([, row]) => Object.keys(object(row))))];
  const allocLayers = allocAssets.map((a, i) => ({
    name: a,
    color: PALETTE[i % PALETTE.length],
    values: allocRows.map(([, row]) => {
      const v = object(row)[a];
      return typeof v === "number" && Number.isFinite(v) ? v : 0;
    }),
  }));

  const saveCandidate = async () => {
    try {
      if (!detail || !selected) throw new Error("Sélectionnez un candidat.");
      const config = selected.effective_config;
      if (!config) {
        throw new Error("Configuration effective indisponible pour cette ancienne recherche.");
      }
      if (config.allocation_optimizer || !config.strategy) {
        throw new Error("Ce candidat ne contient pas de stratégie sauvegardable dans le Strategy Builder.");
      }
      const { allocation_optimizer, ...rest } = config;
      void allocation_optimizer;
      const bounds = object(data.periods).validation;
      if (!Array.isArray(bounds) || bounds.length !== 2) {
        throw new Error("Période de validation indisponible.");
      }
      const saved = await saveStrategy({
        name: `${detail.name.slice(0, 65)} · essai ${selected.id}`,
        config: config.strategy,
        backtest: { ...rest, start: String(bounds[0]), end: String(bounds[1]), strategy: config.strategy } as Backtest,
      });
      onNotice(`Stratégie enregistrée (${saved.id}). La période de validation est préremplie ; le test final reste fermé.`);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Erreur de sauvegarde");
    }
  };

  return (
    <div className="stack">
      <Panel kicker="REGISTRE LOCAL" title="Recherches enregistrées" subtitle="Ouvrez une recherche existante sans la relancer.">
        <div className="form-grid">
          <label>
            Rechercher une recherche
            <input value={searchQuery} onChange={(e) => onSearchQuery(e.target.value)} />
          </label>
          <label>
            Recherche enregistrée
            <select
              aria-label="Recherche enregistrée"
              value={selectedId}
              onChange={(e) => {
                setTrialId(null);
                setCompared([]);
                onSelectId(e.target.value);
              }}
            >
              <option value="">Choisir une recherche</option>
              {searches.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name} · {r.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
        </div>
      </Panel>

      {selectedId && !detail && <p className="helper">Chargement…</p>}

      {detail && (
        <>
          <Panel
            kicker={`RECHERCHE · ${detail.id}`}
            title={detail.name}
            actions={
              <>
                <a href={`#strategy-search/${detail.id}`}>Lien vers cette recherche</a>
                <DownloadExperiment id={detail.id} />
              </>
            }
          >
            <div className="row">
              <span className="badge">{String(data.method ?? "—")}</span>
              <span className="helper">
                Protocole : {String(object(data.protocol).name ?? object(detail.config).protocol ?? "—")}
              </span>
              <span className="helper">
                Test final : {data.final_test ? "résultat enregistré" : "fermé / non évalué"}
              </span>
            </div>
            {data.coverage === "best_found" && (
              <p className="helper">
                Meilleur résultat trouvé · {String(data.screened_candidates ?? data.distinct_candidates ?? 0)}{" "}
                allocations explorées · {String(data.distinct_candidates ?? 0)} confirmées par BT
              </p>
            )}
          </Panel>

          <Panel title="Classement des candidats" subtitle="★ candidat retenu · ◇ front de Pareto">
            <div className="form-grid">
              <label>
                Statut
                <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                  <option value="all">Tous</option>
                  <option value="complete">Terminés</option>
                  <option value="rejected">Rejetés</option>
                  <option value="failed">Échoués</option>
                </select>
              </label>
              <label>
                Trier
                <select value={sort} onChange={(e) => setSort(e.target.value)}>
                  <option value="rank">Rang du moteur</option>
                  <option value="id">Identifiant</option>
                  {objectiveNames.map((m) => (
                    <option key={m} value={m}>
                      {m} · décroissant
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <DataTable
              rows={filtered}
              rowKey={(t) => t.id}
              selectedKey={selected?.id}
              onRowClick={(t) => setTrialId(t.id)}
              columns={[
                {
                  key: "cmp",
                  header: "Comparer",
                  render: (t) => (
                    <input
                      type="checkbox"
                      aria-label={`Comparer l’essai ${t.id}`}
                      checked={compared.includes(t.id)}
                      disabled={t.status !== "complete"}
                      onClick={(e) => e.stopPropagation()}
                      onChange={(e) =>
                        setCompared((old) =>
                          e.target.checked ? [...old, t.id] : old.filter((id) => id !== t.id),
                        )
                      }
                    />
                  ),
                },
                {
                  key: "id",
                  header: "Essai",
                  render: (t) => (
                    <strong>
                      #{t.id}
                      {t.id === data.selected ? " ★" : ""}
                      {pareto.includes(t.id) ? " ◇" : ""}
                    </strong>
                  ),
                },
                { key: "status", header: "Statut", render: (t) => t.status },
                {
                  key: "params",
                  header: "Paramètres",
                  render: (t) =>
                    Object.entries(object(t.parameters))
                      .map(([k, v]) => `${k}=${String(v)}`)
                      .join(" · "),
                },
                { key: "rank", header: "Rang", render: (t) => number(t.worst_rank) },
                ...objectiveNames.map((m) => ({
                  key: m,
                  header: `${m} · validation`,
                  render: (t: Trial) => number(t.validation?.[m], isPercentMetric(m)),
                })),
                { key: "err", header: "Motif", render: (t) => t.error ?? "—" },
              ]}
            />
          </Panel>

          <Panel
            title="Sensibilité des paramètres"
            subtitle="Médiane de validation calculée par le moteur pour chaque valeur."
          >
            <div className="form-grid">
              <label>
                Paramètre
                <select value={hp} onChange={(e) => setHeatParam(e.target.value)}>
                  {parameterNames.map((p) => (
                    <option key={p} value={p}>
                      {p}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Objectif
                <select value={chosenMetric} onChange={(e) => setMetric(e.target.value)}>
                  {objectiveNames.map((o) => (
                    <option key={o} value={o}>
                      {o}
                    </option>
                  ))}
                </select>
              </label>
              {parameterNames.length > 1 && (
                <label>
                  Deuxième paramètre
                  <select value={second} onChange={(e) => setHeatSecond(e.target.value)}>
                    <option value="">Médiane par valeur</option>
                    {parameterNames
                      .filter((p) => p !== hp)
                      .map((p) => (
                        <option key={p} value={p}>
                          {p}
                        </option>
                      ))}
                  </select>
                </label>
              )}
            </div>
            {ambiguous ? (
              <p className="helper">Plusieurs essais par cellule : choisissez la médiane à un paramètre.</p>
            ) : (
              <Heatmap
                xLabels={heatX}
                yLabels={heatY}
                matrix={heatMatrix}
                percent={isPercentMetric(chosenMetric)}
                diverging={false}
              />
            )}
          </Panel>

          {ox && oy && (
            <Panel title="Front de Pareto" subtitle={`Objectifs de validation : ${ox} / ${oy}`}>
              <div className="form-grid">
                <label>
                  Axe horizontal
                  <select value={ox} onChange={(e) => setParetoX(e.target.value)}>
                    {objectiveNames
                      .filter((o) => o !== oy)
                      .map((o) => (
                        <option key={o} value={o}>
                          {o}
                        </option>
                      ))}
                  </select>
                </label>
                <label>
                  Axe vertical
                  <select value={oy} onChange={(e) => setParetoY(e.target.value)}>
                    {objectiveNames
                      .filter((o) => o !== ox)
                      .map((o) => (
                        <option key={o} value={o}>
                          {o}
                        </option>
                      ))}
                  </select>
                </label>
              </div>
              <ScatterChart
                groups={paretoGroups}
                xLabel={ox}
                yLabel={oy}
                xPercent={isPercentMetric(ox)}
                yPercent={isPercentMetric(oy)}
              />
            </Panel>
          )}

          <Panel
            title={`Candidat ${selected ? `#${selected.id}` : "—"}`}
            subtitle="Courbes enregistrées pendant la recherche · pas de calcul sur le test final"
            actions={
              <>
                <select
                  aria-label="Période"
                  value={phase}
                  onChange={(e) => setPhase(e.target.value as typeof phase)}
                  style={{ width: "auto" }}
                >
                  <option value="research">Recherche</option>
                  <option value="validation">Validation</option>
                </select>
                <button
                  type="button"
                  className="btn"
                  disabled={!selected || selected.status !== "complete"}
                  onClick={() => void saveCandidate()}
                >
                  <Save size={14} /> Sauvegarder comme stratégie
                </button>
              </>
            }
          >
            <TimeSeriesChart series={compareLines} height={300} />
            <h4 style={{ marginTop: 8 }}>Allocations historiques</h4>
            <AreaStackChart dates={allocDates} layers={allocLayers} />
          </Panel>
        </>
      )}
    </div>
  );
}
