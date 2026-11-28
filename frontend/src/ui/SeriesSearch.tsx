import { useEffect, useState } from "react";
import { Plus, Search } from "lucide-react";
import { searchSeries, type SeriesInfo } from "../api/client";
import { isAsset } from "./PercentInput";

export function SeriesSearch({
  selected,
  onSelect,
  label = "Rechercher un actif",
  placeholder = "Rechercher un nom ou identifiant",
  idleEmpty = false,
}: {
  selected: string[];
  onSelect: (id: string) => void;
  label?: string;
  placeholder?: string;
  idleEmpty?: boolean;
}) {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<SeriesInfo[]>([]);
  const [offset, setOffset] = useState<number | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (idleEmpty && !query.trim()) {
      setItems([]);
      setOffset(null);
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchSeries(query, 0, controller.signal)
        .then((page) => {
          if (!controller.signal.aborted) {
            setItems(page.items);
            setOffset(page.next_offset);
            setError("");
          }
        })
        .catch((err) => {
          if (!controller.signal.aborted) {
            setError(err instanceof Error ? err.message : "Erreur de recherche");
          }
        });
    }, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, idleEmpty]);

  return (
    <div className="stack" style={{ gap: 8 }}>
      <label className="search-box">
        <span className="sr-only">{label}</span>
        <Search size={15} />
        <input
          aria-label={label}
          value={query}
          placeholder={placeholder}
          onChange={(e) => {
            setQuery(e.target.value);
          }}
        />
      </label>
      {error && <p role="alert" className="alert error">{error}</p>}
      {items.length > 0 && (
        <div className="search-results">
          {items.map((s) => (
            <button
              key={s.series_id}
              type="button"
              disabled={!isAsset(s) || selected.includes(s.series_id)}
              onClick={() => {
                onSelect(s.series_id);
                if (idleEmpty) {
                  setQuery("");
                  setItems([]);
                }
              }}
            >
              <span>
                <strong>{s.series_id}</strong>
                <small>
                  {isAsset(s) ? "Actif / indice" : "Indicateur · non sélectionnable"} · {s.name} ·{" "}
                  {s.currency ?? "devise inconnue"} · {s.frequency ?? "fréquence inconnue"}
                </small>
              </span>
              <Plus size={15} />
            </button>
          ))}
          {offset !== null && (
            <button
              type="button"
              onClick={() =>
                void searchSeries(query, offset)
                  .then((page) => {
                    setItems((prev) => [...prev, ...page.items]);
                    setOffset(page.next_offset);
                  })
                  .catch((err) => setError(err instanceof Error ? err.message : "Erreur"))
              }
            >
              Afficher plus
            </button>
          )}
        </div>
      )}
    </div>
  );
}
