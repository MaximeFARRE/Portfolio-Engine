import { useEffect, useState } from "react";
import { Plus, Search } from "lucide-react";
import { searchSeries, type SeriesInfo } from "../api/client";
import { isAsset } from "./PercentInput";
export default function SeriesSearch({
  selected,
  onSelect,
}: {
  selected: string[];
  onSelect: (id: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<SeriesInfo[]>([]);
  const [offset, setOffset] = useState<number | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      searchSeries(query)
        .then((p) => {
          if (active) {
            setItems(p.items);
            setOffset(p.next_offset);
            setError("");
          }
        })
        .catch((e) => {
          if (active) setError(e.message);
        });
    }, 250);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [query]);
  return (
    <>
      <label className="search asset-search">
        <Search size={15} />
        <input
          aria-label="Rechercher un actif"
          value={query}
          placeholder="Rechercher un nom ou identifiant"
          onChange={(e) => {
            setItems([]);
            setOffset(null);
            setQuery(e.target.value);
          }}
        />
      </label>
      {error && (
        <p role="alert" className="error-text">
          {error}
        </p>
      )}
      <div className="asset-results">
        {items.map((s) => (
          <button
            key={s.series_id}
            type="button"
            disabled={!isAsset(s) || selected.includes(s.series_id)}
            onClick={() => onSelect(s.series_id)}
          >
            <span>
              <strong>{s.series_id}</strong>
              <small>
                {isAsset(s)
                  ? "Actif / indice"
                  : "Indicateur · non sélectionnable"}{" "}
                · {s.name} · {s.currency ?? "devise inconnue"} ·{" "}
                {s.frequency ?? "fréquence inconnue"}
              </small>
            </span>
            <Plus size={16} />
          </button>
        ))}
        {offset !== null && (
          <button
            type="button"
            onClick={() =>
              void searchSeries(query, offset)
                .then((p) => {
                  setItems([...items, ...p.items]);
                  setOffset(p.next_offset);
                })
                .catch((e) => setError(e.message))
            }
          >
            Afficher plus
          </button>
        )}
      </div>
    </>
  );
}
