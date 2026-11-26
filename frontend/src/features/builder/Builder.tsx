import { useEffect, useState } from "react";
import { ArrowLeft, Plus, Play, Save, Search, X } from "lucide-react";
import { Button } from "../../components/ui/button";
import {
  getFamilies,
  searchSeries,
  saveStrategy,
  runBacktest,
  type Backtest,
  type Experiment,
  type Family,
  type SeriesInfo,
  type Strategy,
} from "../../api/client";
import { object } from "../experiments/data";

type Props = {
  draft: Experiment | null;
  duplicate: boolean;
  onClose: () => void;
  onSaved: (result: Experiment, openResult: boolean) => void;
};
const defaults = (): Backtest => ({
  currency: "USD",
  allow_index_proxy: false,
  initial_weights: {},
  start: "",
  end: "",
  initial_cash: 1000000,
  fee_rate: 0,
  strategy: { name: "buy_hold", frequency: "monthly", availability_lag: 1 },
});
const labels: Record<string, string> = {
  window: "Fenêtre (séances)",
  threshold: "Seuil (fraction)",
  allocation: "Allocation (fraction)",
  absolute_window: "Fenêtre absolue (séances)",
  annualization: "Séances par an",
  target_volatility: "Volatilité cible (fraction)",
  max_allocation: "Allocation maximale (fraction)",
};
function restored(draft: Experiment | null): Backtest {
  const saved = object(object(draft?.result).backtest_config);
  if (typeof saved.start === "string" && typeof saved.end === "string")
    return saved as Backtest;
  const base = defaults();
  if (draft?.kind === "strategy")
    base.strategy = { ...base.strategy!, ...draft.config } as Strategy;
  return base;
}
export default function Builder({ draft, duplicate, onClose, onSaved }: Props) {
  const [name, setName] = useState(
    draft ? `${draft.name}${duplicate ? " — copie" : ""}` : "",
  );
  const [config, setConfig] = useState<Backtest>(() => restored(draft));
  const [families, setFamilies] = useState<Family[]>([]);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SeriesInfo[]>([]);
  const [offset, setOffset] = useState<number | null>(null);
  const [busy, setBusy] = useState<"save" | "run" | null>(null);
  const [error, setError] = useState("");
  const [searchError, setSearchError] = useState("");
  const [message, setMessage] = useState("");
  const [parent, setParent] = useState(!duplicate ? draft?.id : undefined);
  const strategy = config.strategy!;
  const family = families.find((f) => f.name === strategy.name);
  useEffect(() => {
    getFamilies()
      .then(setFamilies)
      .catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      searchSeries(query)
        .then((page) => {
          if (active) {
            setResults(page.items);
            setOffset(page.next_offset);
            setSearchError("");
          }
        })
        .catch((e) => {
          if (active) setSearchError(e.message);
        });
    }, 250);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [query]);
  const patch = (value: Partial<Backtest>) =>
    setConfig((c) => ({ ...c, ...value }));
  const spec = (value: Partial<Strategy>) =>
    setConfig((c) => ({ ...c, strategy: { ...c.strategy!, ...value } }));
  const asset = (id: string) =>
    patch({ initial_weights: { ...config.initial_weights, [id]: 0 } });
  const remove = (id: string) => {
    const weights = { ...config.initial_weights };
    delete weights[id];
    const max = { ...strategy.max_weights };
    delete max[id];
    const lev = { ...config.leverage };
    delete lev[id];
    setConfig((c) => ({
      ...c,
      initial_weights: weights,
      leverage: Object.keys(lev).length ? lev : null,
      strategy: {
        ...c.strategy!,
        max_weights: Object.keys(max).length ? max : null,
      },
    }));
  };
  const perform = async (action: "save" | "run") => {
    setError("");
    setMessage("");
    setBusy(action);
    try {
      if (!name.trim()) throw new Error("Donnez un nom à la stratégie.");
      const clean: Backtest = {
        ...config,
        benchmark: config.benchmark || null,
        warmup_start: config.warmup_start || null,
      };
      if (action === "save") {
        const record = await saveStrategy(
          { name: name.trim(), config: strategy, backtest: clean },
          parent,
        );
        setParent(record.id);
        setMessage(
          "Stratégie enregistrée. Les modifications créent une nouvelle version.",
        );
        onSaved(record, false);
      } else {
        const record = await runBacktest(name.trim(), clean);
        onSaved(record, true);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur inconnue");
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="builder">
      <div className="builder-top">
        <div>
          <button className="back-link" onClick={onClose}>
            <ArrowLeft size={15} /> Expériences
          </button>
          <div className="eyebrow">
            <span /> STRATEGY LAB{" "}
            <span className="eyebrow-muted"> / BUILDER</span>
          </div>
          <h1>
            {draft
              ? duplicate
                ? "Dupliquer la stratégie"
                : "Modifier la stratégie"
              : "Nouvelle stratégie"}
          </h1>
          <p>
            Composez votre portefeuille et définissez ses règles de simulation.
          </p>
        </div>
        <div className="builder-actions">
          <Button disabled={!!busy} onClick={() => void perform("save")}>
            <Save size={15} />
            {busy === "save" ? "Enregistrement…" : "Enregistrer"}
          </Button>
          <Button
            className="primary"
            disabled={!!busy}
            onClick={() => void perform("run")}
          >
            <Play size={15} />
            {busy === "run" ? "Backtest en cours…" : "Lancer le backtest"}
          </Button>
        </div>
      </div>
      {error && (
        <div role="alert" className="builder-alert error">
          <strong>Impossible de continuer</strong>
          <p>{error}</p>
        </div>
      )}
      {message && (
        <div role="status" className="builder-alert success">
          {message}
        </div>
      )}
      <div className="builder-grid">
        <div className="builder-main">
          <section className="panel builder-section">
            <div className="step">
              <span>01</span>
              <div>
                <h2>Stratégie</h2>
                <p>Choisissez une famille et ses paramètres.</p>
              </div>
            </div>
            <div className="form-grid">
              <label>
                Nom de la stratégie
                <input
                  value={name}
                  maxLength={120}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Ex. Allocation mondiale"
                />
              </label>
              <label>
                Famille
                <select
                  value={strategy.name}
                  onChange={(e) => {
                    const f = families.find((x) => x.name === e.target.value);
                    spec({
                      name: e.target.value as Strategy["name"],
                      params: (f?.parameters as Strategy["params"]) ?? {},
                    });
                  }}
                >
                  <option value="" disabled>
                    Choisir une famille
                  </option>
                  {families.map((f) => (
                    <option key={f.name} value={f.name}>
                      {f.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <p className="helper">{family?.description}</p>
            <div className="form-grid">
              {Object.entries(family?.parameters ?? {}).map(([key, value]) => (
                <label key={key}>
                  {labels[key] ?? key}
                  <input
                    type="number"
                    step={
                      key.includes("window") || key === "annualization"
                        ? "1"
                        : "any"
                    }
                    value={
                      strategy.params?.[key] ??
                      (value === null ? "" : (value as number))
                    }
                    placeholder={value === null ? "Par défaut" : undefined}
                    onChange={(e) =>
                      spec({
                        params: {
                          ...strategy.params,
                          [key]:
                            e.target.value === ""
                              ? null
                              : Number(e.target.value),
                        },
                      })
                    }
                  />
                </label>
              ))}
              <label>
                Fréquence des décisions
                <select
                  value={strategy.frequency}
                  onChange={(e) =>
                    spec({ frequency: e.target.value as Strategy["frequency"] })
                  }
                >
                  {family?.frequency.map((f) => (
                    <option key={f}>{f}</option>
                  ))}
                </select>
              </label>
            </div>
            <label className="check">
                <input
                  type="checkbox"
                  checked={config.availability === "assumed_next_session"}
                  onChange={(e) =>
                    patch({
                      availability: e.target.checked
                        ? "assumed_next_session"
                        : null,
                    })
                  }
                />{" "}
                J’accepte l’hypothèse exploratoire de disponibilité à la séance
                suivante (requise pour les stratégies actives).
              </label>
            <p className="helper">
              Les données actuelles ne prouvent pas leur disponibilité
              historique. Les signaux actifs utilisent les premières séries
              sélectionnées selon la famille.
            </p>
          </section>
          <section className="panel builder-section">
            <div className="step">
              <span>02</span>
              <div>
                <h2>Univers & pondérations</h2>
                <p>
                  Recherchez les séries locales et définissez les poids
                  initiaux.
                </p>
              </div>
            </div>
            <label className="search asset-search">
              <Search size={15} />
              <input
                aria-label="Rechercher un actif"
                value={query}
                placeholder="Rechercher un nom ou identifiant"
                onChange={(e) => {
                  setResults([]);
                  setOffset(null);
                  setQuery(e.target.value);
                }}
              />
            </label>
            {searchError && (
              <p role="alert" className="error-text">
                {searchError}
              </p>
            )}
            <div className="asset-results">
              {results.map((s) => (
                <button
                  key={s.series_id}
                  type="button"
                  onClick={() => asset(s.series_id)}
                  disabled={s.series_id in config.initial_weights}
                >
                  <span>
                    <strong>{s.series_id}</strong>
                    <small>
                      {s.name} · {s.currency ?? "devise inconnue"} ·{" "}
                      {s.frequency ?? "fréquence inconnue"}
                    </small>
                  </span>
                  <Plus size={16} />
                </button>
              ))}
              {offset !== null && (
                <button
                  onClick={() =>
                    void searchSeries(query, offset)
                      .then((p) => {
                        setResults([...results, ...p.items]);
                        setOffset(p.next_offset);
                      })
                      .catch((e) => setSearchError(e.message))
                  }
                >
                  Afficher plus
                </button>
              )}
            </div>
            <div className="asset-table">
              <div className="asset-head">
                <span>ACTIF / ORDRE DU SIGNAL</span>
                <span>POIDS INITIAL</span>
                <span></span>
              </div>
              {Object.entries(config.initial_weights).map(([id, w], i) => (
                <div className="asset-row" key={id}>
                  <span>
                    <b>{String(i + 1).padStart(2, "0")}</b> {id}
                  </span>
                  <label>
                    <span className="sr-only">Poids de {id}</span>
                    <input
                      type="number"
                      min="0"
                      max="1"
                      step="any"
                      value={w}
                      onChange={(e) =>
                        patch({
                          initial_weights: {
                            ...config.initial_weights,
                            [id]: Number(e.target.value),
                          },
                        })
                      }
                    />
                  </label>
                  <button
                    aria-label={`Retirer ${id}`}
                    onClick={() => remove(id)}
                  >
                    <X size={15} />
                  </button>
                </div>
              ))}
              {!Object.keys(config.initial_weights).length && (
                <p className="helper">Aucun actif sélectionné.</p>
              )}
            </div>
            <p className="helper">
              Les poids sont exprimés de 0 à 1 ; le reliquat reste en
              trésorerie. Les stratégies actives démarrent en trésorerie ;
              equal_weight ignore les poids initiaux. L’ordre des actifs compte
              pour certains signaux.
            </p>
          </section>
          <section className="panel builder-section">
            <div className="step">
              <span>03</span>
              <div>
                <h2>Période & exécution</h2>
                <p>Paramètres du backtest et référence de comparaison.</p>
              </div>
            </div>
            <div className="form-grid three">
              <label>
                Début
                <input
                  type="date"
                  value={config.start}
                  onChange={(e) => patch({ start: e.target.value })}
                />
              </label>
              <label>
                Fin
                <input
                  type="date"
                  value={config.end}
                  onChange={(e) => patch({ end: e.target.value })}
                />
              </label>
              <label>
                Devise
                <input
                  maxLength={3}
                  value={config.currency}
                  onChange={(e) =>
                    patch({ currency: e.target.value.toUpperCase() })
                  }
                />
              </label>
              <label>
                Benchmark (identifiant)
                <input
                  list="series-options"
                  value={config.benchmark ?? ""}
                  onChange={(e) => patch({ benchmark: e.target.value })}
                  placeholder="Optionnel"
                />
                <datalist id="series-options">
                  {results.map((s) => (
                    <option key={s.series_id} value={s.series_id} />
                  ))}
                </datalist>
              </label>
              <label>
                Frais par transaction (fraction)
                <input
                  type="number"
                  min="0"
                  max="0.999"
                  step="any"
                  value={config.fee_rate}
                  onChange={(e) => patch({ fee_rate: Number(e.target.value) })}
                />
              </label>
              <label>
                Capital initial
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={config.initial_cash}
                  onChange={(e) =>
                    patch({ initial_cash: Number(e.target.value) })
                  }
                />
              </label>
            </div>
            <label className="check">
              <input
                type="checkbox"
                checked={config.allow_index_proxy}
                onChange={(e) => patch({ allow_index_proxy: e.target.checked })}
              />{" "}
              Autoriser les indices comme proxies non négociables.
            </label>
          </section>
          <details className="panel advanced">
            <summary>
              Paramètres avancés{" "}
              <span>Contraintes, préchauffage et exposition</span>
            </summary>
            <div className="form-grid three">
              <label>
                Début du préchauffage
                <input
                  type="date"
                  value={config.warmup_start ?? ""}
                  onChange={(e) =>
                    patch({ warmup_start: e.target.value || null })
                  }
                />
              </label>
              <label>
                Décalage de disponibilité (séances)
                <input
                  type="number"
                  min="1"
                  step="1"
                  value={strategy.availability_lag}
                  onChange={(e) =>
                    spec({ availability_lag: Number(e.target.value) })
                  }
                />
              </label>
              {(["min_exposure", "max_exposure"] as const).map((k) => (
                <label key={k}>
                  {k === "min_exposure"
                    ? "Exposition minimale"
                    : "Exposition maximale"}
                  <input
                    type="number"
                    min="0"
                    step="any"
                    value={strategy[k] ?? ""}
                    onChange={(e) =>
                      spec({
                        [k]:
                          e.target.value === "" ? null : Number(e.target.value),
                      })
                    }
                  />
                </label>
              ))}
            </div>
            {Object.keys(config.initial_weights).map((id) => (
              <div className="form-grid" key={id}>
                <label>
                  Poids maximal · {id}
                  <input
                    type="number"
                    min="0"
                    max="1"
                    step="any"
                    value={strategy.max_weights?.[id] ?? ""}
                    onChange={(e) => {
                      const values = { ...strategy.max_weights };
                      if (e.target.value === "") delete values[id];
                      else values[id] = Number(e.target.value);
                      spec({
                        max_weights: Object.keys(values).length ? values : null,
                      });
                    }}
                  />
                </label>
                <label>
                  Facteur d’exposition · {id}
                  <input
                    type="number"
                    min="0"
                    step="any"
                    value={config.leverage?.[id] ?? ""}
                    onChange={(e) => {
                      const values = { ...config.leverage };
                      if (e.target.value === "") delete values[id];
                      else values[id] = Number(e.target.value);
                      patch({
                        leverage: Object.keys(values).length ? values : null,
                      });
                    }}
                  />
                </label>
              </div>
            ))}
            <p className="helper">
              Les limites d’exposition exigent un facteur pour chaque actif. La
              rotation à levier exige des ETF x1 et x2 qualifiés dans Financial
              Data Engine.
            </p>
          </details>
        </div>
        <aside className="builder-side">
          <div className="panel builder-summary">
            <span className="section-kicker">VOTRE CONFIGURATION</span>
            <h3>{name || "Stratégie sans nom"}</h3>
            <div>
              <span>Famille</span>
              <b>{strategy.name}</b>
            </div>
            <div>
              <span>Actifs</span>
              <b>{Object.keys(config.initial_weights).length}</b>
            </div>
            <div>
              <span>Période</span>
              <b>
                {config.start || "—"} → {config.end || "—"}
              </b>
            </div>
            <div>
              <span>Benchmark</span>
              <b>{config.benchmark || "Aucun"}</b>
            </div>
          </div>
          <div className="warning">
            <div>
              <strong>Recherche historique</strong>
              <p>
                Les données peuvent être révisées et leur calendrier incomplet.
                Les indices sont des proxies non négociables. Les performances
                passées ne garantissent pas les résultats futurs.
              </p>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
