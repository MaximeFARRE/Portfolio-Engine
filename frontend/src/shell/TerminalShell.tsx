import { Activity, ChevronRight } from "lucide-react";
import { MODULES, resolveModule } from "./registry";
import { navigate, useRoute } from "./router";

export function TerminalShell() {
  const route = useRoute();
  const active = resolveModule(route.section);
  const ActiveComponent = active.Component;
  const groups = [...new Set(MODULES.map((m) => m.group))];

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
          <p style={{ marginTop: 6 }}>Espace de recherche local</p>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar-crumb">
            <span>WORKSPACE</span>
            <ChevronRight size={13} />
            <b>{active.label}</b>
          </div>
          <div className="status-pill">
            <span className="dot" /> LOCAL WORKSPACE
          </div>
        </header>

        <main className="content">
          <ActiveComponent
            key={active.id}
            id={route.section === active.hash ? route.id : ""}
            navigate={navigate}
          />
        </main>

        <footer className="footer">
          <span>PORTFOLIO ENGINE / TERMINAL</span>
          <span>Données locales · Recherche uniquement</span>
        </footer>
      </div>
    </div>
  );
}
