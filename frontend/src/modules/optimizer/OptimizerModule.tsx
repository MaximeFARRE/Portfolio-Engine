import { useEffect, useRef, useState } from "react";
import { listExperiments, type Experiment } from "../../api/client";
import type { ModuleProps } from "../../shell/registry";
import { useAsync } from "../../ui/useAsync";
import { OptimizerForm } from "./OptimizerForm";
import { OptimizerView } from "./OptimizerView";

export function OptimizerModule({ id, navigate }: ModuleProps) {
  const [tab, setTab] = useState<"config" | "results">(id ? "results" : "config");
  const [query, setQuery] = useState("");
  const [primary, setPrimary] = useState(id);
  const [compare, setCompare] = useState<string[]>([]);
  const [reload, setReload] = useState(0);
  const [feedback, setFeedback] = useState<{ kind: "ok" | "error"; items: string[] }>({
    kind: "error",
    items: [],
  });
  const cache = useRef(new Map<string, Experiment>());

  useEffect(() => {
    if (id) {
      setPrimary(id);
      setTab("results");
    }
  }, [id]);

  const listState = useAsync(
    (signal) => listExperiments(query, "optimize", signal),
    [query, reload],
    { debounceMs: query ? 200 : 0 },
  );
  const list = listState.data ?? [];

  useEffect(() => {
    const first = listState.data?.[0]?.id;
    if (!primary && first) setPrimary(first);
  }, [listState.data, primary]);

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <span className="kicker">STRATEGY LAB / PORTFOLIO OPTIMIZER</span>
          <h1>Portfolio Optimizer</h1>
          <p>Construisez et comparez des allocations avec Skfolio.</p>
        </div>
      </div>

      {feedback.items.length > 0 && (
        <div role="status" className={`alert ${feedback.kind === "ok" ? "success" : "error"}`}>
          {feedback.items.map((msg, i) => (
            <p key={i}>{msg}</p>
          ))}
        </div>
      )}
      {listState.error && (
        <div role="alert" className="alert error">
          {listState.error}
        </div>
      )}

      <div className="tabs" role="tablist" aria-label="Portfolio Optimizer">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "config"}
          onClick={() => setTab("config")}
        >
          Configurer
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "results"}
          onClick={() => setTab("results")}
        >
          Résultats ({list.length})
        </button>
      </div>

      {tab === "config" ? (
        <OptimizerForm
          onComplete={(created, failures) => {
            for (const rec of created) cache.current.set(rec.id, rec);
            setCompare([]);
            if (created.length > 0) {
              setPrimary(created[0].id);
              setTab("results");
            }
            setFeedback(
              failures.length
                ? { kind: "error", items: failures }
                : { kind: "ok", items: ["Optimisation(s) enregistrée(s)."] },
            );
            setReload((n) => n + 1);
          }}
          onValidationError={(msg) => setFeedback({ kind: "error", items: [msg] })}
        />
      ) : (
        <OptimizerView
          list={list}
          query={query}
          onQuery={setQuery}
          primary={primary}
          onPrimary={setPrimary}
          compare={compare}
          onCompare={setCompare}
          cache={cache}
          reload={reload}
          onRefresh={() => {
            cache.current.clear();
            setReload((n) => n + 1);
          }}
          onFeedback={(kind, msg) => setFeedback({ kind, items: [msg] })}
          onBacktest={(record) => navigate(`experiences/${record.id}`)}
        />
      )}
    </div>
  );
}
