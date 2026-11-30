import type { ComponentType } from "react";
import { FlaskConical, SlidersHorizontal } from "lucide-react";
import { LabModule } from "../modules/lab/LabModule";
import { OptimizerModule } from "../modules/optimizer/OptimizerModule";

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
    label: "Strategy Optimizer",
    group: "STRATEGY LAB",
    icon: SlidersHorizontal,
    Component: OptimizerModule,
  },
];

export function resolveModule(section: string): ModuleDef {
  return MODULES.find((m) => m.hash === section) ?? MODULES[0];
}
