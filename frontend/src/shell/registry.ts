import type { ComponentType } from "react";
import {
  Briefcase,
  CandlestickChart,
  FlaskConical,
  Globe2,
  LayoutDashboard,
  SlidersHorizontal,
} from "lucide-react";
import { LabModule } from "../modules/lab/LabModule";
import { LiveModule } from "../modules/live/LiveModule";
import { OptimizerModule } from "../modules/optimizer/OptimizerModule";
import { EconomicsModule, MarketsModule, OverviewModule } from "../modules/terminal/TerminalModule";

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
  Component: ComponentType<ModuleProps>;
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
