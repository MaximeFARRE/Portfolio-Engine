import type { ComponentType } from "react";
import { FlaskConical, PieChart, ShieldCheck, SlidersHorizontal } from "lucide-react";
import { LabModule } from "../modules/lab/LabModule";
import { OptimizerModule } from "../modules/optimizer/OptimizerModule";
import { SearchModule } from "../modules/search/SearchModule";
import { RobustnessModule } from "../modules/robustness/RobustnessModule";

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
    label: "Portfolio Optimizer",
    group: "STRATEGY LAB",
    icon: PieChart,
    Component: OptimizerModule,
  },
  {
    id: "search",
    hash: "strategy-search",
    label: "Strategy Optimizer",
    group: "STRATEGY LAB",
    icon: SlidersHorizontal,
    Component: SearchModule,
  },
  {
    id: "robustness",
    hash: "robustness",
    label: "Robustness Lab",
    group: "STRATEGY LAB",
    icon: ShieldCheck,
    Component: RobustnessModule,
  },
];

export function resolveModule(section: string): ModuleDef {
  return MODULES.find((m) => m.hash === section) ?? MODULES[0];
}
