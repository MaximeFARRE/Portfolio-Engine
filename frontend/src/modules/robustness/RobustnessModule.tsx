import { useEffect, useRef, useState } from "react";
import { getExperiment, listExperiments, type Experiment } from "../../api/client";
import type { ModuleProps } from "../../shell/registry";
import { useAsync } from "../../ui/useAsync";
import { DiagnosticsView } from "./DiagnosticsView";
import { FinalView } from "./FinalView";
import { RobustnessForm } from "./RobustnessForm";

export function RobustnessModule({ id }: ModuleProps) {
  const [tab, setTab] = useState<"configuration" | "diagnostics" | "final">(
    id ? "diagnostics" : "configuration",
  );
  const [validationQuery, setValidationQuery] = useState("");
  const [selectedId, setSelectedId] = useState(id);
  const [compareId, setCompareId] = useState("");
  const [record, setRecord] = useState<Experiment | null>(null);
  const [compare, setCompare] = useState<Experiment | null>(null);
  const [reload, setReload] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const cache = useRef(new Map<string, Experiment>());

  useEffect(() => {
    if (id) {
      setSelectedId(id);
      setTab("diagnostics");
    }
  }, [id]);

  const listState = useAsync(
    (signal) => listExperiments(validationQuery, "validate", signal),
    [validationQuery, reload],
    { debounceMs: validationQuery ? 200 : 0 },
  );
  const records = listState.data ?? [];

  useEffect(() => {
    if (!selectedId) {
      setRecord(null);
      return;
    }
    const cached = cache.current.get(selectedId);
    if (cached) {
      setRecord(cached);
      return;
    }
    const controller = new AbortController();
    setRecord(null);
    getExperiment(selectedId, controller.signal)
      .then((rec) => {
        if (!controller.signal.aborted) {
          cache.current.set(rec.id, rec);
          setRecord(rec);
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Erreur de chargement");
        }
      });
    return () => controller.abort();
  }, [selectedId]);

  useEffect(() => {
    if (!compareId) {
      setCompare(null);
      return;
    }
    const cached = cache.current.get(compareId);
    if (cached) {
      setCompare(cached);
      return;
    }
    const controller = new AbortController();
    getExperiment(compareId, controller.signal)
      .then((rec) => {
        if (!controller.signal.aborted) {
          cache.current.set(rec.id, rec);
          setCompare(rec);
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Erreur de chargement");
        }
      });
    return () => controller.abort();
  }, [compareId]);

  const available = record && !records.some((r) => r.id === record.id) ? [record, ...records] : records;

  return (
    <div className="stack">
      <div className="page-header">
        <div>
          <span className="kicker">STRATEGY LAB / ROBUSTNESS LAB</span>
          <h1>Robustness Lab</h1>
          <p>Diagnostics de stabilité, walk-forward et ouverture contrôlée du test final.</p>
        </div>
      </div>

      {(error || listState.error) && (
        <div className="alert error" role="alert">
          {error || listState.error}
        </div>
      )}
      {notice && (
        <div className="alert success" role="status">
          {notice}
        </div>
      )}

      <div className="tabs" role="tablist" aria-label="Robustesse">
        {(
          [
            ["configuration", "Configuration"],
            ["diagnostics", "Diagnostics"],
            ["final", "Test final"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            role="tab"
            aria-selected={tab === value}
            onClick={() => setTab(value)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "configuration" ? (
        <RobustnessForm
          onError={(msg) => {
            setNotice("");
            setError(msg);
          }}
          onResult={(created) => {
            cache.current.set(created.id, created);
            setSelectedId(created.id);
            setRecord(created);
            setReload((n) => n + 1);
            setTab("diagnostics");
            setError("");
            setNotice("Validation enregistrée. Le test final reste fermé.");
          }}
        />
      ) : (
        <>
          <section className="panel">
            <h2>Validations enregistrées</h2>
            <div className="form-grid">
              <label>
                Rechercher une validation
                <input value={validationQuery} onChange={(e) => setValidationQuery(e.target.value)} />
              </label>
              <label>
                Validation
                <select
                  value={selectedId}
                  onChange={(e) => {
                    const next = e.target.value;
                    setError("");
                    setSelectedId(next);
                    setRecord(next ? (cache.current.get(next) ?? null) : null);
                  }}
                >
                  <option value="">Choisir une validation</option>
                  {available.map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.name} · {x.id.slice(0, 8)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Comparer avec
                <select
                  value={compareId}
                  onChange={(e) => {
                    setCompare(null);
                    setCompareId(e.target.value);
                  }}
                >
                  <option value="">Aucune</option>
                  {available
                    .filter((x) => x.id !== selectedId)
                    .map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.name} · {x.id.slice(0, 8)}
                      </option>
                    ))}
                </select>
              </label>
            </div>
          </section>

          {selectedId && !record && !error && <p className="helper">Chargement de la validation…</p>}

          {record && tab === "diagnostics" && <DiagnosticsView record={record} compare={compare} />}
          {record && tab === "final" && (
            <FinalView
              record={record}
              onError={(msg) => {
                setNotice("");
                setError(msg);
              }}
              onOpened={(opened, msg) => {
                cache.current.set(opened.id, opened);
                setSelectedId(opened.id);
                setRecord(opened);
                setReload((n) => n + 1);
                setError("");
                setNotice(msg);
              }}
            />
          )}
        </>
      )}
    </div>
  );
}
