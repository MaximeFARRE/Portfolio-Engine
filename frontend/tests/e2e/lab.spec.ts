import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";

test("résultat final commun visible pour plusieurs profils", async ({ page, request }) => {
  const config = {
    base_config: { initial_weights: { AUDITX: .5, AUDITY: .5 }, currency: "USD", rebalance: "quarterly" },
    allocation: { step: .5 },
    periods: { research: ["2019-01-01", "2019-12-31"], validation: ["2020-01-01", "2020-12-31"], test: ["2021-01-01", "2021-12-31"] },
    protocol: "multi-browser", search: { objectives: ["cagr"] },
  };
  const created = await request.post("/api/v1/runs?details=true", { data: { kind: "validate", name: "Profils navigateur", config } });
  expect(created.status()).toBe(201);
  const record = await created.json();
  const frozenResponse = await request.post(`/api/v1/experiments/${record.id}/profiles`, { data: { selections: { Prudent: 0, Dynamique: 2 } } });
  expect(frozenResponse.status()).toBe(201);
  const frozen = await frozenResponse.json();
  await page.goto(`/#robustness/${frozen.id}`);
  await page.getByRole("tab", { name: "Test final" }).click();
  await expect(page.getByText(/Prudent :/)).toBeVisible();
  await page.getByLabel("Pour confirmer, saisir OUVRIR").fill("OUVRIR");
  await page.getByRole("button", { name: "Ouvrir et consommer le test final" }).click();
  await expect(page.getByText("Cette validation a consommé le test final. Résultat enregistré :")).toBeVisible();
  await expect(page.getByText("Prudent", { exact: true })).toBeVisible();
  await expect(page.getByText("Dynamique", { exact: true })).toBeVisible();
});

test("téléchargement du résultat enregistré sans recalcul", async ({ page, request }) => {
  const response = await request.get("/api/v1/experiments?kind=backtest&q=Backtest%20test");
  const [summary] = await response.json();
  const expected = await (await request.get(`/api/v1/experiments/${summary.id}?details=true`)).json();
  await page.goto(`/#experiences/${summary.id}`);
  await expect(page.getByRole("heading", { name: "Backtest test" })).toBeVisible();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Télécharger les données JSON" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe(`portfolio-engine-${summary.id}.json`);
  expect(JSON.parse(await readFile((await download.path())!, "utf8"))).toEqual(expected);
});

test("consultation, navigation et graphiques", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Backtesting & Analytics" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Backtest test" })).toBeVisible();
  await page.getByRole("tab", { name: "Performance", exact: true }).click();
  await expect(page.locator(".js-plotly-plot").first()).toBeVisible();
  for (const tab of ["Risque", "Allocation", "Transactions"]) {
    await page.getByRole("tab", { name: tab, exact: true }).click();
    await expect(page.getByRole("tab", { name: tab, exact: true })).toHaveAttribute("aria-selected", "true");
  }
  await page.getByRole("link", { name: "Portfolio Optimizer", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Portfolio Optimizer" })).toBeVisible();
  await page.getByRole("link", { name: "Strategy Optimizer", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Strategy Optimizer" })).toBeVisible();
  await page.getByRole("link", { name: "Robustness Lab", exact: true }).click();
  await page.getByRole("tab", { name: "Diagnostics" }).click();
  await expect(page.getByRole("heading", { name: /Validations enregistrées/ })).toBeVisible();
});

test("un outil n'ouvre pas le backtest masqué", async ({ page }) => {
  const requests: string[] = [];
  page.on("request", request => {
    if (request.url().includes("/api/v1/experiments")) requests.push(new URL(request.url()).search);
  });
  await page.goto("/#optimizer");
  await expect(page.getByRole("heading", { name: "Portfolio Optimizer" })).toBeVisible();
  await page.waitForTimeout(500);
  expect(requests.some(query => query.includes("kind=optimize"))).toBe(true);
  expect(requests.every(query => query.includes("kind=optimize"))).toBe(true);
});

test("erreur API et récupération", async ({ page }) => {
  await page.route("**/api/v1/experiments?**", route => route.fulfill({ status: 503, json: { detail: "Indisponible" } }));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Connexion impossible" })).toBeVisible();
  await page.unrouteAll();
  await page.getByRole("button", { name: "Actualiser", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Backtest test" })).toBeVisible();
});

test("validation enregistrée et ouverture du candidat figé", async ({ page, request }) => {
  const config = {
    base_config: { initial_weights: { AUDITX: 1 }, currency: "USD" },
    space: { "initial_weights.AUDITX": [0.5, 1] },
    periods: { research: ["2022-01-03", "2022-12-30"], validation: ["2023-01-02", "2023-12-29"], test: ["2024-01-01", "2024-12-31"] },
    protocol: "browser-final", search: { objectives: ["cagr"] },
  };
  const created = await request.post("/api/v1/runs?details=true", { data: { kind: "validate", name: "Validation navigateur", config } });
  expect(created.status()).toBe(201);
  const record = await created.json();
  await page.goto(`/#robustness/${record.id}`);
  await expect(page.getByRole("heading", { name: "Validation navigateur" })).toBeVisible();
  await page.getByRole("tab", { name: "Test final" }).click();
  await page.getByLabel("Pour confirmer, saisir OUVRIR").fill("OUVRIR");
  const details: string[] = [];
  page.on("request", req => { if (req.method() === "GET" && req.url().includes("details=true")) details.push(req.url()); });
  const finalResponse = page.waitForResponse(response => response.url().endsWith("/final") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Ouvrir et consommer le test final" }).click();
  const finalRecord = await (await finalResponse).json();
  await expect(page.getByText("Test final ouvert ; ce protocole est consommé.")).toBeVisible();
  await expect(page.getByText("Cette validation a consommé le test final.")).toBeVisible();
  expect(details.some(url => url.includes(finalRecord.id))).toBe(false);
  await page.getByRole("combobox", { name: "Validation", exact: true }).selectOption("");
  await page.getByRole("combobox", { name: "Validation", exact: true }).selectOption(finalRecord.id);
  await expect(page.getByText("Cette validation a consommé le test final.")).toBeVisible();
});

test("recherche dans tout le registre et affichage mobile", async ({ page, request }) => {
  for (let i = 0; i < 105; i++) {
    const response = await request.post("/api/v1/strategies", { data: { name: `Lot navigateur ${i}`, config: { name: "buy_hold" } } });
    expect(response.status()).toBe(201);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Stratégies", exact: true }).click();
  await page.getByPlaceholder("Rechercher une expérience").fill("SMA test");
  await expect(page.getByRole("button", { name: /SMA test/ })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  const response = await request.get("/api/v1/experiments?kind=backtest&q=Backtest%20test");
  const [record] = await response.json();
  await page.goto(`/#experiences/${record.id}`);
  await expect(page.getByRole("heading", { name: "Backtest test" })).toBeVisible();
});

test("Sharpe historique affiché avec les conventions demandées", async ({ page, request }) => {
  const config = { mode: "historical", assets: ["AUDITX", "AUDITY"], currency: "USD",
    start: "2022-01-03", end: "2023-12-29", method: "equal_weight", lookback: 20,
    availability: "assumed_next_session", risk_free: .03, annualization: 365 };
  const response = await request.post("/api/v1/runs?details=true", { data: { kind: "optimize", name: "Référence historique", config } });
  expect(response.status()).toBe(201);
  const record = await response.json();
  const nav = Object.values(record.result.nav) as number[];
  const returns = nav.slice(1).map((value, index) => value / nav[index] - 1);
  const mean = returns.reduce((sum, value) => sum + value, 0) / returns.length;
  const variance = returns.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (returns.length - 1);
  const sharpe = (mean - (1.03 ** (1 / 365) - 1)) / Math.sqrt(variance) * Math.sqrt(365);
  expect(record.result.analytics.metrics.sharpe).toBeCloseTo(sharpe, 10);
  await page.goto(`/#optimizer/${record.id}`);
  await expect(page.getByRole("heading", { name: "Référence historique" })).toBeVisible();
  await expect(page.getByRole("row", { name: /^Sharpe/ })).toContainText(
    sharpe.toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
  );
});

test("créer une stratégie, lancer un backtest et une optimisation", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Nouvelle stratégie" }).click();
  await page.getByLabel("Nom de la stratégie").fill("Créée dans le navigateur");
  await page.getByRole("button", { name: /^AUDITX Actif/ }).click();
  await page.getByLabel("Poids de AUDITX").fill("100");
  await page.getByLabel("Début", { exact: true }).fill("2022-01-03");
  await page.getByLabel("Fin", { exact: true }).fill("2024-12-31");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByText("Stratégie enregistrée", { exact: false })).toBeVisible();
  const responsePromise = page.waitForResponse(response => response.url().includes("/api/v1/runs") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Lancer le backtest" }).click();
  const response = await responsePromise;
  expect(response.status()).toBe(201);
  const result = await response.json();
  await expect(page.getByRole("heading", { name: result.name })).toBeVisible();
  const expected = (result.summary.metrics.total_return * 100).toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  await expect(page.getByRole("row", { name: /Rendement total/ })).toContainText(expected);
  await page.getByRole("link", { name: "Portfolio Optimizer", exact: true }).click();
  await page.getByRole("button", { name: /^AUDITX Actif/ }).click();
  await page.getByRole("button", { name: /^AUDITY Actif/ }).click();
  await page.getByLabel("Début", { exact: true }).fill("2022-01-03");
  await page.getByLabel("Fin", { exact: true }).fill("2023-12-29");
  await page.getByLabel(/Calculer la frontière efficiente/).check();
  await page.getByRole("button", { name: "Lancer les optimisations" }).click();
  await expect(page.getByText("Optimisation(s) enregistrée(s).")).toBeVisible();
  await expect(page.locator(".js-plotly-plot").first()).toBeVisible();
  const link = await page.getByRole("link", { name: "Lien vers cette optimisation" }).getAttribute("href");
  await page.goto(`/${link}`);
  await expect(page.getByRole("heading", { name: /Allocation · Minimum Variance/ })).toBeVisible();
});

test("recherche de paramètres et graphiques de robustesse", async ({ page }) => {
  await page.goto("/#strategy-search");
  await page.getByLabel("Rechercher une stratégie").fill("SMA test");
  await page.getByLabel("Stratégie enregistrée").selectOption({ label: "SMA test" });
  await expect(page.getByText(/Stratégie chargée/)).toBeVisible();
  if (!(await page.getByLabel("Paramètre 1", { exact: true }).count())) await page.getByRole("button", { name: "Ajouter un paramètre" }).click();
  await page.getByLabel("Paramètre 1", { exact: true }).selectOption("strategy.params.window");
  await page.getByLabel("Valeurs 1").fill("10,20");
  await page.getByLabel("Protocole").fill("browser-grid");
  for (const [label, value] of [
    ["Recherche · début", "2022-01-03"], ["Recherche · fin", "2022-12-30"],
    ["Validation · début", "2023-01-02"], ["Validation · fin", "2023-12-29"],
    ["Test final · début", "2025-01-01"], ["Test final · fin", "2025-12-31"],
  ]) await page.getByLabel(label).fill(value);
  await page.getByRole("button", { name: "Lancer la recherche" }).click();
  await expect(page.getByText("Recherche enregistrée. Le test final est resté fermé.")).toBeVisible();
  await expect(page.locator(".js-plotly-plot").first()).toBeVisible();
  const searchLink = await page.getByRole("link", { name: "Lien vers cette recherche" }).getAttribute("href");
  await page.goto(`/${searchLink}`);
  await expect(page.getByRole("heading", { name: "Recherche stratégie" })).toBeVisible();
  const searchId = searchLink!.split("/")[1];
  await page.getByLabel("Recherche enregistrée").selectOption("");
  await page.getByLabel("Recherche enregistrée").selectOption(searchId);
  await expect(page.getByRole("heading", { name: "Recherche stratégie" })).toBeVisible();
  await expect.poll(() => page.locator(".js-plotly-plot").evaluateAll(nodes =>
    nodes.some(node => (node as unknown as { data?: { type: string }[] }).data?.some(trace => trace.type === "heatmap")))).toBe(true);
  await page.getByRole("link", { name: "Robustness Lab", exact: true }).click();
  const source = page.getByRole("combobox", { name: "Source", exact: true });
  const option = page.getByRole("option", { name: /Recherche · Recherche stratégie/ });
  await expect(option).toHaveCount(1);
  await source.selectOption((await option.getAttribute("value"))!);
  await page.getByRole("button", { name: "Lancer les diagnostics" }).click();
  await expect(page.getByText("Validation enregistrée. Le test final reste fermé.")).toBeVisible();
  await expect(page.getByRole("heading", { name: /Bootstrap/ })).toBeVisible();
  await expect(page.locator(".js-plotly-plot").last()).toBeVisible();
  await expect.poll(() => page.locator(".js-plotly-plot").evaluateAll(nodes =>
    nodes.some(node => (node as unknown as { data?: { type: string }[] }).data?.some(trace => trace.type === "histogram")))).toBe(true);
});

test("recherche automatique d’allocations sans ouvrir le test final", async ({ page }) => {
  await page.goto("/#strategy-search");
  await page.getByLabel("Rechercher des allocations fixes").check();
  await page.getByRole("button", { name: /^AUDITX Actif/ }).click();
  await page.getByRole("button", { name: /^AUDITY Actif/ }).click();
  await page.getByLabel("Protocole").fill("browser-allocations-auto");
  for (const [label, value] of [
    ["Recherche · début", "2022-01-03"], ["Recherche · fin", "2022-12-30"],
    ["Validation · début", "2023-01-02"], ["Validation · fin", "2023-12-29"],
    ["Test final · début", "2029-01-01"], ["Test final · fin", "2029-12-31"],
  ]) await page.getByLabel(label).fill(value);
  const response = page.waitForResponse(r => r.url().includes('/api/v1/runs') && r.request().method() === 'POST');
  await page.getByRole("button", { name: "Lancer la recherche" }).click();
  const result = await response;
  expect(result.status()).toBe(201);
  expect((await result.json()).result.final_test).toBeNull();
  await expect(page.getByText(/confirmées par BT/)).toBeVisible();
});
