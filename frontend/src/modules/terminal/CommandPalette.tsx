import { useEffect, useMemo, useRef, useState } from "react";
import { Search, Sparkles, X } from "lucide-react";
import type { CatalogIndicator, TerminalCatalog } from "../../api/client";

export function CommandPalette({
  open,
  catalog,
  onClose,
  onSelectIndicator,
  onNavigateTab,
}: {
  open: boolean;
  catalog: TerminalCatalog | null;
  onClose: () => void;
  onSelectIndicator: (ind: CatalogIndicator) => void;
  onNavigateTab: (tab: string, subtab?: string) => void;
}) {
  const [query, setQuery] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      setQuery("");
      setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const matches = useMemo(() => {
    if (!catalog) return [];
    const q = query.trim().toLowerCase();
    const list = catalog.indicators;
    if (!q) return list.slice(0, 14);
    return list
      .filter((ind) => {
        const hay = `${ind.name} ${ind.category} ${ind.tab} ${ind.subtab ?? ""} ${(ind.keywords ?? []).join(" ")}`.toLowerCase();
        return hay.includes(q);
      })
      .slice(0, 18);
  }, [catalog, query]);

  if (!open) return null;

  return (
    <div className="term-overlay term-overlay-center" onClick={onClose} role="dialog" aria-modal="true" aria-label="Recherche globale">
      <div className="term-cmdk" onClick={(e) => e.stopPropagation()}>
        <div className="term-cmdk-head">
          <Search size={16} />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Rechercher un indicateur (ex. Inflation, 10Y, HY, VIX, Stress, Régime…)"
          />
          <button type="button" className="term-icon-btn" onClick={onClose} aria-label="Fermer">
            <X size={15} />
          </button>
        </div>

        {!query.trim() && catalog && (
          <div className="term-cmdk-quick">
            <div className="term-info-label">ACCÈS RAPIDE</div>
            <div className="term-cmdk-chips">
              <button type="button" className="term-pill" onClick={() => { onNavigateTab("overview"); onClose(); }}>
                Overview
              </button>
              <button type="button" className="term-pill" onClick={() => { onNavigateTab("markets", "fixed_income"); onClose(); }}>
                Markets / Fixed Income
              </button>
              <button type="button" className="term-pill" onClick={() => { onNavigateTab("economics"); onClose(); }}>
                Economics
              </button>
            </div>
          </div>
        )}

        <div className="term-cmdk-list">
          {matches.map((ind) => (
            <button
              key={ind.id}
              type="button"
              className="term-cmdk-item"
              onClick={() => {
                onSelectIndicator(ind);
                onClose();
              }}
            >
              <div>
                <div className="term-cmdk-name">
                  <span>{ind.name}</span>
                  {ind.custom && (
                    <span className="term-badge term-badge-custom">
                      <Sparkles size={10} /> MAISON
                    </span>
                  )}
                  {ind.currency && <span className="term-badge">{ind.currency}</span>}
                </div>
                <div className="term-meta">
                  {ind.tab.toUpperCase()}
                  {ind.subtab ? ` / ${ind.subtab.replace("_", " ")}` : ""} · {ind.category}
                </div>
              </div>
              <span className="term-meta">{ind.unit ?? ""}</span>
            </button>
          ))}
          {!matches.length && <p className="helper" style={{ padding: 14 }}>Aucun indicateur trouvé pour « {query} ».</p>}
        </div>
      </div>
    </div>
  );
}
