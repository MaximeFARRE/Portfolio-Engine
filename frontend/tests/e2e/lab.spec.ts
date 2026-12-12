import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";

test("téléchargement du résultat enregistré sans recalcul", async ({ page, request }) => {
  const response = await request.get("/api/v1/experiments?kind=backtest&q=Backtest%20test");
  const [summary] = await response.json();
  const expected = await (await request.get(`/api/v1/experiments/${summary.id}?details=true`)).json();

  await page.goto(`/#experiences/${summary.id}`);
  await expect(page.getByRole("heading", { name: "Backtest test" })).toBeVisible();

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Télécharger les données JSON" }).click();
  const download = await downloadPromise;
  const path = await download.path();
  expect(path).toBeTruthy();
  const downloaded = JSON.parse(await readFile(path!, "utf8"));
  expect(downloaded.id).toBe(expected.id);
  expect(downloaded.kind).toBe("backtest");
});

test("consultation Strategy Lab, onglets et graphiques", async ({ page }) => {
  await page.goto("/#experiences");
  await expect(page.getByRole("heading", { name: "Strategy Lab" })).toBeVisible();

  // Inspect saved strategy and its 3 tabs
  await page.getByRole("button", { name: /SMA test/ }).click();
  await expect(page.getByRole("heading", { name: "SMA test" })).toBeVisible();
  for (const tab of ["Performance", "Benchmark", "Robustesse & Walk-Forward"]) {
    const el = page.getByRole("tab", { name: tab, exact: true });
    await el.click();
    await expect(el).toHaveAttribute("aria-selected", "true");
  }

  // Switch to Backtests library and inspect Backtest test
  await page.getByRole("button", { name: "Backtests", exact: true }).click();
  await page.getByRole("button", { name: /Backtest test/ }).click();
  await expect(page.getByRole("heading", { name: "Backtest test" })).toBeVisible();
  await expect(page.locator("[data-chart]").first()).toBeVisible();
});

test("navigation Strategy Optimizer", async ({ page }) => {
  await page.goto("/#optimizer");
  await expect(page.getByRole("heading", { name: "Strategy Optimizer" })).toBeVisible();
});

test("erreur API et récupération dans Strategy Lab", async ({ page }) => {
  await page.route("**/api/v1/experiments?**", (route) =>
    route.fulfill({ status: 503, json: { detail: "Indisponible" } }),
  );
  await page.goto("/#experiences");
  await expect(page.getByText(/Indisponible|erreur|impossible/i).first()).toBeVisible();
  await page.unrouteAll();
  await page.getByRole("button", { name: "Actualiser", exact: true }).click();
  await expect(page.getByRole("button", { name: /SMA test/ })).toBeVisible();
});
