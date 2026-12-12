import { lazy, type ComponentType, type LazyExoticComponent } from "react";
import {
  Briefcase,
  CandlestickChart,
  FlaskConical,
  Globe2,
  LayoutDashboard,
  SlidersHorizontal,
} from "lucide-react";

const OverviewModule = lazy(() =>
  import("../modules/terminal/TerminalModule").then((m) => ({ default: m.OverviewModule })),
);
const MarketsModule = lazy(() =>
  import("../modules/terminal/TerminalModule").then((m) => ({ default: m.MarketsModule })),
);
const EconomicsModule = lazy(() =>
  import("../modules/terminal/TerminalModule").then((m) => ({ default: m.EconomicsModule })),
);
const LabModule = lazy(() =>
  import("../modules/lab/LabModule").then((m) => ({ default: m.LabModule })),
);
const OptimizerModule = lazy(() =>
  import("../modules/optimizer/OptimizerModule").then((m) => ({ default: m.OptimizerModule })),
);
const LiveModule = lazy(() =>
  import("../modules/live/LiveModule").then((m) => ({ default: m.LiveModule })),
);

export type ModuleProps = {
  id: string;
  navigate: (hash: string) => void;
};

export type ModuleDef = {
  id: string;
  hash: string;
  label: string;
  group: string;
  icon: ComponentType<{ size?: number }>;
  Component: ComponentType<ModuleProps> | LazyExoticComponent<ComponentType<ModuleProps>>;
};

export const MODULES: ModuleDef[] = [
  {
    id: "overview",
    hash: "overview",
    label: "Overview",
    group: "TERMINAL",
    icon: LayoutDashboard,
    Component: OverviewModule,
  },
  {
    id: "markets",
    hash: "markets",
    label: "Markets",
    group: "TERMINAL",
    icon: CandlestickChart,
    Component: MarketsModule,
  },
  {
    id: "economics",
    hash: "economics",
    label: "Economics",
    group: "TERMINAL",
    icon: Globe2,
    Component: EconomicsModule,
  },
  {
    id: "lab",
    hash: "experiences",
    label: "Strategy Lab",
    group: "STRATEGY LAB",
    icon: FlaskConical,
    Component: LabModule,
  },
  {
    id: "optimizer",
    hash: "optimizer",
    label: "Strategy Optimizer",
    group: "STRATEGY LAB",
    icon: SlidersHorizontal,
    Component: OptimizerModule,
  },
  {
    id: "live",
    hash: "portefeuilles",
    label: "Portefeuilles",
    group: "GESTION",
    icon: Briefcase,
    Component: LiveModule,
  },
];

const LEGACY_LAB_SECTIONS = new Set(["experiences", "robustness", "strategy-search"]);

export function resolveModule(section: string): ModuleDef {
  if (LEGACY_LAB_SECTIONS.has(section)) {
    return MODULES.find((m) => m.id === "lab") ?? MODULES[0];
  }
  return MODULES.find((m) => m.hash === section) ?? MODULES[0];
}
