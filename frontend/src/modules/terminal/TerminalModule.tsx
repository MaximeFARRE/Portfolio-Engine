import { useEffect, useRef, useState } from "react";
import { RefreshCw, RotateCcw } from "lucide-react";
import {
  getDataRefreshStatus,
  getTerminalCatalog,
  getTerminalView,
  startDataRefresh,
  type DataRefreshStatus,
  type TerminalCatalog,
  type TerminalGeoMode,
  type TerminalPeriod,
  type TerminalView,
} from "../../api/client";
import type { ModuleProps } from "../../shell/registry";
import { InspectorDrawer } from "./InspectorDrawer";
import { PanelRenderer } from "./PanelRenderer";

type TabId = "overview" | "markets" | "economics";

type ViewControls = {
  subtab: string;
  period: TerminalPeriod | undefined;
  geoMode: TerminalGeoMode;
  regions: string[];
  panelPeriods: Record<string, TerminalPeriod>;
};

const INITIAL_SUBTAB: Record<TabId, string> = {
  overview: "",
  markets: "equities",
  economics: "growth",
};

export function TerminalModule({
  tab,
  id,
  navigate,
}: ModuleProps & { tab: TabId }) {
  const [catalog, setCatalog] = useState<TerminalCatalog | null>(null);
  const [view, setView] = useState<TerminalView | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [inspectId, setInspectId] = useState<string | null>(null);
  const [refreshStatus, setRefreshStatus] = useState<DataRefreshStatus | null>(null);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const prevRefreshState = useRef<DataRefreshStatus["status"] | null>(null);

  const [controls, setControls] = useState<ViewControls>(() => ({
    subtab: id || INITIAL_SUBTAB[tab],
    period: undefined,
    geoMode: "focus",
    regions: [],
    panelPeriods: {},
  }));

  // Sync subtab when route hash changes (e.g. from ⌘K navigation)
  useEffect(() => {
    const nextSub = id || INITIAL_SUBTAB[tab];
    setControls((prev) =>
      prev.subtab === nextSub
        ? prev
        : { ...prev, subtab: nextSub, period: undefined, geoMode: "focus", regions: [], panelPeriods: {} },
    );
  }, [tab, id]);

  // Listen for ⌘K indicator inspection events on the current view
  useEffect(() => {
    const onInspectEvent = (e: Event) => {
      const detail = (e as CustomEvent<string>).detail;
      if (detail) setInspectId(detail);
    };
    window.addEventListener("terminal:inspect", onInspectEvent);
    return () => window.removeEventListener("terminal:inspect", onInspectEvent);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    getTerminalCatalog(controller.signal)
      .then(setCatalog)
      .catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    getTerminalView(
      {
        tab,
        subtab: controls.subtab || undefined,
        period: controls.period,
        geoMode: controls.geoMode,
        regions: controls.regions,
        panelPeriods: controls.panelPeriods,
      },
      controller.signal,
    )
      .then((res) => {
        setView(res);
        setLoading(false);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : "Erreur de chargement du terminal");
        setLoading(false);
      });
    return () => controller.abort();
  }, [tab, controls, reloadKey]);

  useEffect(() => {
    if (tab !== "overview") return;
    const controller = new AbortController();
    getDataRefreshStatus(controller.signal)
      .then((status) => {
        prevRefreshState.current = status.status;
        setRefreshStatus(status);
      })
      .catch(() => {});
    return () => controller.abort();
  }, [tab]);

  useEffect(() => {
    if (tab !== "overview" || refreshStatus?.status !== "running") return;
    const controller = new AbortController();
    const timer = window.setInterval(() => {
      getDataRefreshStatus(controller.signal)
        .then((next) => {
          const wasRunning = prevRefreshState.current === "running";
          prevRefreshState.current = next.status;
          setRefreshStatus(next);
          if (wasRunning && next.status === "completed") {
            setReloadKey((k) => k + 1);
          }
        })
        .catch(() => {});
    }, 2500);
    return () => {
      window.clearInterval(timer);
      controller.abort();
    };
  }, [tab, refreshStatus?.status]);

  const handleRefreshData = () => {
    setRefreshError(null);
    startDataRefresh(true)
      .then((next) => {
        prevRefreshState.current = next.status;
        setRefreshStatus(next);
      })
      .catch((err) => {
        setRefreshError(err instanceof Error ? err.message : "Impossible de lancer l'actualisation");
      });
  };

  const tabSpec = catalog?.tabs.find((t) => t.id === tab);
  const subtabs = tabSpec?.subtabs ?? [];
  const activeSubtab = subtabs.find((s) => s.id === (controls.subtab || view?.subtab));
  const periods = catalog?.periods ?? [];
  const hasOverrides = Boolean(controls.period) || Object.keys(controls.panelPeriods).length > 0;

  const selectSubtab = (subId: string) => {
    setControls((prev) => ({
      ...prev,
      subtab: subId,
      period: undefined,
      geoMode: "focus",
      regions: [],
      panelPeriods: {},
    }));
    navigate(`${tab}/${subId}`);
  };

  const activeRegions = controls.regions.length ? controls.regions : (view?.regions ?? []);

  const toggleRegion = (code: string) => {
    setControls((prev) => {
      const current = prev.regions.length ? prev.regions : (view?.regions ?? []);
      if (prev.geoMode === "focus") {
        return { ...prev, regions: [code] };
      }
      const exists = current.includes(code);
      const next = exists
        ? current.filter((r) => r !== code)
        : [...current, code];
      return { ...prev, regions: next.length ? next : [code] };
    });
  };

  const setGeoMode = (mode: TerminalGeoMode) => {
    const avail = activeSubtab?.regions?.map((r) => r.code) ?? ["US", "EA"];
    setControls((prev) => ({
      ...prev,
      geoMode: mode,
      regions: mode === "compare" ? avail : [prev.regions[0] ?? avail[0] ?? "US"],
    }));
  };

  const setLocalPeriod = (panelId: string, period: TerminalPeriod | null) => {
    setControls((prev) => {
      const next = { ...prev.panelPeriods };
      if (period === null) delete next[panelId];
      else next[panelId] = period;
      return { ...prev, panelPeriods: next };
    });
  };

  const resetPeriods = () =>
    setControls((prev) => ({ ...prev, period: undefined, panelPeriods: {} }));

  const isRefreshingData = refreshStatus?.status === "running";
  const failedPreview = (refreshStatus?.errors ?? [])
    .slice(0, 5)
    .map((e) => `${e.series_id} : ${e.error}`)
    .join("\n");

  return (
    <div className="term-page">
      <div className="term-head">
        <div>
          <h1 className="term-title">{view?.title ?? tabSpec?.label ?? tab.toUpperCase()}</h1>
          <p className="term-subtitle">{view?.subtitle ?? tabSpec?.description ?? ""}</p>
        </div>
        {tab === "overview" && (
          <div className="term-head-actions">
            {refreshStatus?.status === "completed" && (
              <span
                className="term-refresh-meta"
                title={failedPreview || undefined}
              >
                {refreshStatus.total === 0
                  ? "Toutes les séries sont déjà à jour"
                  : `${refreshStatus.succeeded}/${refreshStatus.total} séries${refreshStatus.rows_new > 0 ? ` (+${refreshStatus.rows_new} obs.)` : ""}${refreshStatus.failed > 0 ? ` · ${refreshStatus.failed} erreur${refreshStatus.failed > 1 ? "s" : ""}` : ""}`}
              </span>
            )}
            <button
              type="button"
              className="btn"
              disabled={isRefreshingData}
              onClick={handleRefreshData}
              title="Synchroniser les séries dues ou en erreur dans Financial Data Engine"
            >
              <RefreshCw size={13} className={isRefreshingData ? "term-spin" : undefined} />
              {isRefreshingData ? "Actualisation en cours…" : "Actualiser les données"}
            </button>
          </div>
        )}
      </div>

      {tab === "overview" && (refreshError || refreshStatus?.status === "failed") && (
        <div className="error-box">
          Actualisation Financial Data Engine : {refreshError ?? refreshStatus?.message ?? "échec de la synchronisation"}
        </div>
      )}

      {subtabs.length > 0 && (
        <div className="term-subtabs" role="tablist" aria-label="Sous-onglets">
          {subtabs.map((sub) => {
            const active = (controls.subtab || view?.subtab) === sub.id;
            return (
              <button
                key={sub.id}
                type="button"
                role="tab"
                aria-selected={active}
                className={`term-subtab${active ? " is-active" : ""}${!sub.implemented ? " is-soon" : ""}`}
                onClick={() => selectSubtab(sub.id)}
              >
                <span>{sub.label}</span>
                {!sub.implemented && <span className="term-soon-dot" title="À venir" />}
              </button>
            );
          })}
        </div>
      )}

      {view?.implemented !== false && (
        <div className="term-toolbar">
          <div className="term-toolbar-group">
            <span className="term-toolbar-label">HORIZON</span>
            <div className="term-period-pills">
              {periods.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  className={`term-pill${controls.period === p.id ? " is-active" : ""}`}
                  onClick={() =>
                    setControls((prev) => ({
                      ...prev,
                      period: prev.period === p.id ? undefined : p.id,
                      panelPeriods: {},
                    }))
                  }
                >
                  {p.label}
                </button>
              ))}
              {hasOverrides && (
                <button
                  type="button"
                  className="term-pill term-pill-reset"
                  onClick={resetPeriods}
                  title="Revenir aux horizons par défaut de chaque indicateur"
                >
                  <RotateCcw size={11} /> Défaut
                </button>
              )}
            </div>
          </div>

          {activeSubtab?.supports_geo && (activeSubtab.regions?.length ?? 0) > 0 && (
            <div className="term-toolbar-group">
              <span className="term-toolbar-label">GÉOGRAPHIE</span>
              <div className="term-geo-mode">
                <button
                  type="button"
                  className={`term-pill${controls.geoMode === "focus" ? " is-active" : ""}`}
                  onClick={() => setGeoMode("focus")}
                >
                  Focus
                </button>
                <button
                  type="button"
                  className={`term-pill${controls.geoMode === "compare" ? " is-active" : ""}`}
                  onClick={() => setGeoMode("compare")}
                >
                  Comparer
                </button>
              </div>
              <div className="term-geo-regions">
                {(activeSubtab.regions ?? []).map((reg) => {
                  const selected = activeRegions.includes(reg.code);
                  return (
                    <button
                      key={reg.code}
                      type="button"
                      className={`term-pill${selected ? " is-geo-active" : ""}`}
                      onClick={() => toggleRegion(reg.code)}
                    >
                      {reg.label} <span className="term-ccy">{reg.currency}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

      {error && <div className="error-box">{error}</div>}
      {loading && !view && <div className="term-loading">Chargement des données Financial Data Engine…</div>}

      {view && !view.implemented && (
        <div className="term-placeholder">
          <h3>{view.title}</h3>
          <p>
            Ce sous-onglet est prêt dans le catalogue du terminal. Son fichier déclaratif Python sera branché sur
            Financial Data Engine dans les prochaines itérations sans modifier l'interface.
          </p>
        </div>
      )}

      {view && view.implemented && (
        <div className={`term-grid${loading ? " is-refreshing" : ""}`}>
          {(view.panels ?? []).map((panel) => (
            <PanelRenderer
              key={panel.id}
              panel={panel}
              localOverride={controls.panelPeriods[panel.id]}
              onSetLocalPeriod={setLocalPeriod}
              onInspect={setInspectId}
            />
          ))}
        </div>
      )}

      <InspectorDrawer indicatorId={inspectId} onClose={() => setInspectId(null)} />
    </div>
  );
}

export const OverviewModule = (props: ModuleProps) => <TerminalModule {...props} tab="overview" />;
export const MarketsModule = (props: ModuleProps) => <TerminalModule {...props} tab="markets" />;
export const EconomicsModule = (props: ModuleProps) => <TerminalModule {...props} tab="economics" />;
