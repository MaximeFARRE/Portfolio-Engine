import { Suspense, useEffect, useState } from "react";
import { Activity, ChevronRight, Search } from "lucide-react";
import {
  getTerminalCatalog,
  type CatalogIndicator,
  type TerminalCatalog,
} from "../api/client";
import { CommandPalette } from "../modules/terminal/CommandPalette";
import { MODULES, resolveModule } from "./registry";
import { navigate, useRoute } from "./router";

export function TerminalShell() {
  const route = useRoute();
  const active = resolveModule(route.section);
  const ActiveComponent = active.Component;
  const groups = [...new Set(MODULES.map((m) => m.group))];

  const [cmdOpen, setCmdOpen] = useState(false);
  const [catalog, setCatalog] = useState<TerminalCatalog | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getTerminalCatalog(controller.signal)
      .then(setCatalog)
      .catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const handleSelectIndicator = (ind: CatalogIndicator) => {
    const targetHash = ind.subtab ? `${ind.tab}/${ind.subtab}` : ind.tab;
    navigate(targetHash);
    setTimeout(() => {
      window.dispatchEvent(new CustomEvent("terminal:inspect", { detail: ind.id }));
    }, 60);
  };

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Activity size={18} />
          </div>
          <div>
            <strong>PORTFOLIO</strong>
            <span>ENGINE / V2</span>
          </div>
        </div>
        {groups.map((group) => (
          <div key={group} className="stack" style={{ gap: 6 }}>
            <div className="side-label">{group}</div>
            <nav aria-label="Navigation principale">
              {MODULES.filter((m) => m.group === group).map((mod) => {
                const Icon = mod.icon;
                return (
                  <a
                    key={mod.id}
                    href={`#${mod.hash}`}
                    className={mod.id === active.id ? "nav-active" : ""}
                  >
                    <Icon size={16} />
                    <span>{mod.label}</span>
                  </a>
                );
              })}
            </nav>
          </div>
        ))}
        <div className="side-bottom">
          <div className="status-pill">
            <span className="dot" /> API locale
          </div>
          <p style={{ marginTop: 6 }}>Financial Data Engine · Local</p>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar-crumb">
            <span>{active.group}</span>
            <ChevronRight size={13} />
            <b>{active.label}</b>
          </div>
          <div className="topbar-actions">
            <button
              type="button"
              className="term-search-trigger"
              onClick={() => setCmdOpen(true)}
            >
              <Search size={13} />
              <span>Rechercher un indicateur…</span>
              <kbd>⌘K</kbd>
            </button>
            <div className="status-pill">
              <span className="dot" /> LOCAL WORKSPACE
            </div>
          </div>
        </header>

        <main className="content">
          <Suspense fallback={<div className="page"><p className="muted">Chargement du module…</p></div>}>
            <ActiveComponent
              key={active.id}
              id={route.section === active.hash ? route.id : ""}
              navigate={navigate}
            />
          </Suspense>
        </main>

        <footer className="footer">
          <span>PORTFOLIO ENGINE / TERMINAL</span>
          <span>Données locales · Devises natives · Recherche uniquement</span>
        </footer>
      </div>

      <CommandPalette
        open={cmdOpen}
        catalog={catalog}
        onClose={() => setCmdOpen(false)}
        onSelectIndicator={handleSelectIndicator}
        onNavigateTab={(tab, subtab) => navigate(subtab ? `${tab}/${subtab}` : tab)}
      />
    </div>
  );
}
