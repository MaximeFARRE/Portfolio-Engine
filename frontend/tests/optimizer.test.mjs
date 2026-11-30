import test from "node:test";
import assert from "node:assert/strict";
import {
  buildStrategyDraft,
  equalWeights,
  extractVariantDraft,
  normalizeWeights,
  weightSum,
} from "../src/modules/optimizer/model.ts";

test("equalWeights répartit exactement 100 % entre les actifs", () => {
  const weights = equalWeights(["SPY", "TLT", "GLD"]);
  assert.equal(Object.keys(weights).length, 3);
  assert.ok(Math.abs(weightSum(weights) - 1) < 1e-6);
  assert.ok(weights.SPY > 0.33 && weights.TLT > 0.33 && weights.GLD > 0.33);
});

test("normalizeWeights ramène des poids arbitraires à 100 %", () => {
  const weights = normalizeWeights({ A: 0.6, B: 0.6 });
  assert.ok(Math.abs(weights.A - 0.5) < 1e-6);
  assert.ok(Math.abs(weights.B - 0.5) < 1e-6);
  assert.ok(Math.abs(weightSum(weights) - 1) < 1e-6);
});

test("buildStrategyDraft génère fixed_allocation ou buy_hold selon le rééquilibrage", () => {
  const rebalanced = buildStrategyDraft({
    name: "60/40",
    weights: { SPY: 0.6, AGG: 0.4 },
    currency: "USD",
    start: "2020-01-02",
    end: "2025-12-31",
    rebalance: "quarterly",
    feeRate: 0.001,
  });
  assert.equal(rebalanced.config.name, "fixed_allocation");
  assert.equal(rebalanced.config.frequency, "quarterly");
  assert.deepEqual(rebalanced.backtest?.strategy, rebalanced.config);

  const bh = buildStrategyDraft({
    name: "Buy & Hold",
    weights: { SPY: 1 },
    currency: "USD",
    start: "2020-01-02",
    end: "2025-12-31",
    rebalance: "buy_hold",
    feeRate: 0,
  });
  assert.equal(bh.config.name, "buy_hold");
});

test("extractVariantDraft prépare une variante sans altérer l’original", () => {
  const seed = extractVariantDraft({
    id: "abc",
    kind: "strategy",
    name: "Portefeuille Core",
    created_at: "2026-01-01T00:00:00Z",
    parent_id: null,
    config: { name: "fixed_allocation", frequency: "monthly", availability_lag: 1 },
    summary: {},
    warnings: [],
    versions: {},
    data_fingerprints: {},
    result_sha256: "deadbeef",
    result: {
      backtest_config: {
        currency: "EUR",
        initial_weights: { CW8: 0.7, SGLD: 0.3 },
        fee_rate: 0.002,
        initial_cash: 50000,
        strategy: { name: "fixed_allocation", frequency: "monthly", availability_lag: 1 },
      },
    },
  });
  assert.equal(seed.name, "Portefeuille Core — variante");
  assert.deepEqual(seed.assets, ["CW8", "SGLD"]);
  assert.equal(seed.currency, "EUR");
  assert.equal(seed.rebalance, "monthly");
  assert.equal(seed.feeRate, 0.002);
});
