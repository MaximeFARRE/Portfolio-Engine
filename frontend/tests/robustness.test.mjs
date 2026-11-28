import test from "node:test";
import assert from "node:assert/strict";
import {
  developmentConfig,
  confirmFinal,
  finalNotice,
  diagnostic,
  studyFromExperiment,
} from "../src/features/robustness/model.ts";

const config = {
  base_config: { initial_weights: { A: 1 } },
  periods: {
    research: ["2020-01-01", "2020-12-31"],
    validation: ["2021-01-01", "2021-12-31"],
    test: ["2022-01-01", "2022-12-31"],
  },
  space: { "initial_weights.A": [1] },
  protocol: "test",
  evaluate_final: false,
};
const saved = { kind: "validate", config, result: { final_test: null } };
test("les diagnostics ne peuvent pas ouvrir le test final", () => {
  assert.equal(
    developmentConfig({ ...config, evaluate_final: true }).evaluate_final,
    false,
  );
  assert.equal(config.evaluate_final, false);
});
test("ouverture explicite uniquement sur une validation non ouverte", () => {
  assert.throws(() => confirmFinal(saved, ""), /OUVRIR/);
  assert.throws(
    () => confirmFinal({ ...saved, result: null }, "OUVRIR"),
    /indisponibles/,
  );
  assert.throws(
    () => confirmFinal({ ...saved, kind: "strategy-search" }, "OUVRIR"),
    /OUVRIR/,
  );
  assert.throws(
    () =>
      confirmFinal(
        { ...saved, config: { ...config, evaluate_final: true } },
        "OUVRIR",
      ),
    /déjà ouvert/,
  );
  assert.throws(
    () =>
      confirmFinal(
        { ...saved, result: { final_test: { error: "indisponible" } } },
        "OUVRIR",
      ),
    /déjà ouvert/,
  );
  confirmFinal(saved, "OUVRIR");
  confirmFinal({ ...saved, config: { ...config, protocol: undefined } }, "OUVRIR");
  assert.equal(config.evaluate_final, false);
});
test("les données insuffisantes ne deviennent pas un indicateur favorable", () => {
  assert.match(
    diagnostic({ reason: "cohorte incomplète" }),
    /Non applicable.*cohorte/,
  );
  assert.match(diagnostic({}), /Non disponible/);
  assert.equal(diagnostic({ probability: 0 }), "0 %");
});
test("une recherche est reprise sans autoriser le test final", () => {
  const source = {
    kind: "strategy-search",
    config: {
      ...config,
      method: "grid",
      evaluate_test: true,
      objectives: ["cagr"],
    },
  };
  const study = studyFromExperiment(source);
  assert.equal(study.evaluate_final, false);
  assert.equal(study.search.method, "grid");
  assert.deepEqual(study.periods, config.periods);
  assert.equal("evaluate_test" in study, false);
});
test("une recherche d'allocations conserve sa grille et ses profils", () => {
  const allocation = { step: .25 };
  const profiles = { prudent: { objective: "cagr", constraints: [] } };
  const study = studyFromExperiment({ kind: "strategy-search", config: { ...config, space: {}, allocation, profiles } });
  assert.deepEqual(study.allocation, allocation);
  assert.deepEqual(study.profiles, profiles);
});
test("une stratégie ancienne sans backtest ne fabrique pas de données", () => {
  assert.throws(
    () => studyFromExperiment({ kind: "strategy", result: {} }),
    /ancienne stratégie/,
  );
});

test("un échec de sélection ne prétend pas avoir consommé le test", () => {
  assert.match(
    finalNotice({ result: { final_test: null } }),
    /n’a pas été ouvert/,
  );
  assert.match(
    finalNotice({ result: { final_test: { error: "données absentes" } } }),
    /consommé/,
  );
});
