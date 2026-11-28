import { useEffect, useRef, useState } from "react";
import { getExperiment, listExperiments, type Experiment } from "../../api/client";
import type { ModuleProps } from "../../shell/registry";
import { useAsync } from "../../ui/useAsync";
import { SearchForm } from "./SearchForm";
import { SearchView } from "./SearchView";

export function SearchModule({ id, navigate }: ModuleProps) {
  const [tab, setTab] = useState<"config" | "results">(id ? "results" : "config");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedId, setSelectedId] = useState(id);
  const [detail, setDetail] = useState<Experiment | null>(null);
  const [reload, setReload] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const cache = useRef(new Map<string, Experiment>());

  useEffect(() => {
    if (id) {
      setSelectedId(id);
      setTab("results");
    }
  }, [id]);

  const searchesState = useAsync(
    (signal) => listExperiments(searchQuery, "strategy-search", signal),
    [searchQuery, reload],
    { debounceMs: searchQuery ? 200 : 0 },
  );
  const searches = searchesState.data ?? [];

  useEffect(() => {
    const first = searchesState.data?.[0]?.id;
    if (!selectedId && first) setSelectedId(first);
  }, [searchesState.data, selectedId]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    const cached = cache.current.get(selectedId);
    if (cached) {
      setDetail(cached);
      return;
    }
    const controller = new AbortController();
    setDetail(null);
    getExperiment(selectedId, controller.signal)
      .then((rec) => {
        if (!controller.signal.aborted) {
          cache.current.set(rec.id, rec);
          setDetail(rec);
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Erreur de chargement");
        }
      });
    return () => controller.abort();
  }, [selectedId, reload]);

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <span className="kicker">STRATEGY LAB / STRATEGY OPTIMIZER</span>
          <h1>Strategy Optimizer</h1>
          <p>Explorez les paramètres ou allocations fixes sur des périodes chronologiques séparées.</p>
        </div>
      </div>

      {(error || searchesState.error) && (
        <div className="alert error" role="alert">
          {error || searchesState.error}
        </div>
      )}
      {notice && (
        <div className="alert success" role="status">
          {notice}
        </div>
      )}

      <div className="tabs" role="tablist" aria-label="Strategy Optimizer">
        <button type="button" role="tab" aria-selected={tab === "config"} onClick={() => setTab("config")}>
          Configurer
        </button>
        <button type="button" role="tab" aria-selected={tab === "results"} onClick={() => setTab("results")}>
          Résultats ({searches.length})
        </button>
      </div>

      {tab === "config" ? (
        <SearchForm
          reload={reload}
          onCreateStrategy={() => navigate("experiences")}
          onNotice={(msg) => {
            setError("");
            setNotice(msg);
          }}
          onError={(msg) => {
            setNotice("");
            setError(msg);
          }}
          onResult={(record) => {
            cache.current.set(record.id, record);
            setSelectedId(record.id);
            setDetail(record);
            setReload((n) => n + 1);
            setTab("results");
            setError("");
            setNotice("Recherche enregistrée. Le test final est resté fermé.");
          }}
        />
      ) : (
        <SearchView
          searches={searches}
          searchQuery={searchQuery}
          onSearchQuery={setSearchQuery}
          selectedId={selectedId}
          onSelectId={(next) => {
            setSelectedId(next);
            setDetail(next ? (cache.current.get(next) ?? null) : null);
          }}
          detail={detail}
          onNotice={(msg) => {
            setError("");
            setNotice(msg);
            setReload((n) => n + 1);
          }}
          onError={(msg) => {
            setNotice("");
            setError(msg);
          }}
        />
      )}
    </div>
  );
}
