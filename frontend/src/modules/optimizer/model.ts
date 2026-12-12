import type { Backtest, Draft, Experiment, Optimizer, Strategy } from "../../api/client";
import { object } from "../../ui/data";

export type RebalanceChoice = "buy_hold" | "monthly" | "quarterly";

export const METHOD_LABELS: Record<Optimizer, string> = {
  equal_weight: "Equal Weight",
  min_variance: "Minimum Variance",
  markowitz: "Markowitz",
  max_sharpe: "Maximum Sharpe",
  risk_parity: "Risk Parity",
  hrp: "HRP",
  max_diversification: "Maximum Diversification",
  min_cvar: "Minimum CVaR",
  min_cdar: "Minimum CDaR",
  nco: "NCO (Nested Clusters)",
  black_litterman: "Black-Litterman",
};

export const REBALANCE_LABELS: Record<RebalanceChoice, string> = {
  buy_hold: "Buy & Hold (sans rééquilibrage)",
  monthly: "Mensuel",
  quarterly: "Trimestriel",
};

export type ManualSeed = {
  name: string;
  assets: string[];
  weights: Record<string, number>;
  currency: string;
  rebalance: RebalanceChoice;
  feeRate: number;
  initialCash: number;
  allowIndexProxy: boolean;
};

export function equalWeights(assets: string[]): Record<string, number> {
  if (!assets.length) return {};
  const share = Number((1 / assets.length).toFixed(6));
  const out: Record<string, number> = {};
  let sum = 0;
  assets.forEach((asset, index) => {
    if (index === assets.length - 1) {
      out[asset] = Number(Math.max(0, 1 - sum).toFixed(6));
    } else {
      out[asset] = share;
      sum += share;
    }
  });
  return out;
}

export function weightSum(weights: Record<string, number>): number {
  return Object.values(weights).reduce((acc, value) => acc + (Number.isFinite(value) ? value : 0), 0);
}

export function normalizeWeights(weights: Record<string, number>): Record<string, number> {
  const entries = Object.entries(weights);
  if (!entries.length) return {};
  const total = weightSum(weights);
  if (total <= 0) return equalWeights(entries.map(([asset]) => asset));
  const out: Record<string, number> = {};
  let running = 0;
  entries.forEach(([asset, value], index) => {
    if (index === entries.length - 1) {
      out[asset] = Number(Math.max(0, 1 - running).toFixed(6));
    } else {
      const normalized = Number((Math.max(0, value) / total).toFixed(6));
      out[asset] = normalized;
      running += normalized;
    }
  });
  return out;
}

export function buildStrategyDraft(input: {
  name: string;
  weights: Record<string, number>;
  currency: string;
  start: string;
  end: string;
  rebalance: RebalanceChoice;
  feeRate: number;
  initialCash?: number;
  allowIndexProxy?: boolean;
  calendarPolicy?: "strict" | "intersection";
}): Draft {
  const strategy: Strategy =
    input.rebalance === "buy_hold"
      ? { name: "buy_hold", frequency: "monthly", availability_lag: 1 }
      : { name: "fixed_allocation", frequency: input.rebalance, availability_lag: 1 };

  const backtest: Backtest = {
    currency: input.currency,
    allow_index_proxy: Boolean(input.allowIndexProxy),
    calendar_policy: input.calendarPolicy ?? "intersection",
    initial_weights: input.weights,
    start: input.start,
    end: input.end,
    initial_cash: input.initialCash ?? 1_000_000,
    fee_rate: input.feeRate,
    strategy,
  };

  return {
    name: input.name.trim(),
    config: strategy,
    backtest,
  };
}

export function extractVariantDraft(record: Experiment): ManualSeed {
  const saved = object(object(record.result).backtest_config);
  const rawWeights = object(saved.initial_weights);
  const weights: Record<string, number> = {};
  for (const [asset, value] of Object.entries(rawWeights)) {
    if (typeof value === "number" && Number.isFinite(value)) {
      weights[asset] = value;
    }
  }
  const assets = Object.keys(weights);
  const strategy = object(saved.strategy ?? record.config);
  const rawFreq = strategy.name === "buy_hold" ? "buy_hold" : String(strategy.frequency ?? saved.rebalance ?? "quarterly");
  const rebalance: RebalanceChoice =
    rawFreq === "buy_hold" || rawFreq === "monthly" || rawFreq === "quarterly"
      ? rawFreq
      : "quarterly";

  return {
    name: `${record.name} — variante`,
    assets,
    weights,
    currency: typeof saved.currency === "string" ? saved.currency : "USD",
    rebalance,
    feeRate: typeof saved.fee_rate === "number" ? saved.fee_rate : 0,
    initialCash: typeof saved.initial_cash === "number" ? saved.initial_cash : 1_000_000,
    allowIndexProxy: Boolean(saved.allow_index_proxy),
  };
}
