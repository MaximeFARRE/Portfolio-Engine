import type {
  Experiment,
  ValidateConfig,
  SearchConfig,
  StudyBase,
} from "../../api/client";
import { object } from "../experiments/data";

export function studyFromExperiment(record: Experiment): ValidateConfig {
  if (record.kind === "strategy-search") {
    const config = record.config as unknown as SearchConfig;
    const {
      base_config,
      periods,
      space,
      protocol,
      objectives,
      constraints,
      method,
      n_trials,
      seed,
      risk_free,
      annualization,
    } = config;
    return {
      base_config,
      periods,
      space,
      protocol,
      search: {
        objectives,
        constraints,
        method,
        n_trials,
        seed,
        risk_free,
        annualization,
      },
      label_horizon: 0,
      embargo: 0,
      evaluate_final: false,
    };
  }
  if (record.kind !== "strategy")
    throw new Error("Sélectionnez une stratégie ou une recherche.");
  const saved = object(object(record.result).backtest_config);
  if (!Object.keys(saved).length)
    throw new Error(
      "Cette ancienne stratégie ne contient pas sa configuration de backtest. Créez une nouvelle version dans le Strategy Builder.",
    );
  const { start, end, decisions, ...base } = saved;
  void start;
  void end;
  void decisions;
  const base_config = {
    ...base,
    strategy: record.config,
  } as unknown as StudyBase;
  const asset = Object.keys(base_config.initial_weights ?? {})[0];
  if (!asset) throw new Error("La stratégie ne contient aucun actif.");
  return {
    base_config,
    space: {
      [`initial_weights.${asset}`]: [base_config.initial_weights[asset]],
    },
    periods: { research: ["", ""], validation: ["", ""], test: ["", ""] },
    protocol: "",
    search: {
      method: "grid",
      objectives: ["cagr"],
      seed: 0,
      risk_free: 0,
      annualization: 252,
    },
    label_horizon: 0,
    embargo: 0,
    evaluate_final: false,
  };
}

export function developmentConfig(config: ValidateConfig): ValidateConfig {
  return { ...structuredClone(config), evaluate_final: false };
}

export function finalConfig(
  record: Experiment,
  confirmation: string,
): ValidateConfig {
  if (record.kind !== "validate" || confirmation !== "OUVRIR")
    throw new Error("Confirmez l’ouverture en saisissant OUVRIR.");
  if (!("final_test" in object(record.result)))
    throw new Error(
      "Détails de validation indisponibles ; ouverture impossible.",
    );
  const config = record.config as unknown as ValidateConfig;
  if (config.evaluate_final || object(record.result).final_test)
    throw new Error("Ce résultat a déjà ouvert le test final.");
  if (
    !config.protocol ||
    !config.periods?.test?.[0] ||
    !config.periods?.test?.[1]
  )
    throw new Error("Protocole et période finale requis.");
  return { ...structuredClone(config), evaluate_final: true };
}

export function diagnostic(value: unknown): string {
  const d = object(value);
  if (typeof d.reason === "string") return `Non applicable : ${d.reason}`;
  return typeof d.probability === "number" && Number.isFinite(d.probability)
    ? `${(100 * d.probability).toLocaleString("fr-FR", { maximumFractionDigits: 2 })} %`
    : "Non disponible : les conditions nécessaires ne sont pas établies.";
}

export function finalNotice(record: Experiment): string {
  return object(record.result).final_test
    ? "Test final ouvert ; ce protocole est consommé."
    : "Aucun candidat retenu : le test final n’a pas été ouvert.";
}
