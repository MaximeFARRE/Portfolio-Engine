import { expect, test } from "@playwright/test";

test("Terminal navigation and Live portfolio creation + deep-linking", async ({ page }) => {
  await page.goto("/#overview");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  // Navigate to Markets and Economics tabs
  await page.getByRole("link", { name: "Markets" }).click();
  await expect(page).toHaveURL(/#markets/);
  await page.getByRole("link", { name: "Economics" }).click();
  await expect(page).toHaveURL(/#economics/);

  // Navigate to Live Portfolios
  await page.getByRole("link", { name: "Portefeuilles" }).click();
  await expect(page.getByRole("heading", { name: "Portefeuilles Live" })).toBeVisible();

  // Promote an existing Strategy Lab experiment to Live
  await page.getByRole("link", { name: "Strategy Lab" }).click();
  await expect(page.getByRole("heading", { name: "Strategy Lab" })).toBeVisible();
  await page.getByRole("button", { name: /SMA test/ }).click();
  await page.getByRole("button", { name: /Promouvoir en Live/ }).click();

  // Verify deep-linked Live detail view + Settings + PDF link
  await expect(page).toHaveURL(/#portefeuilles\/[0-9a-f]{12}/);
  await expect(page.getByRole("link", { name: /PDF/ })).toBeVisible();
  await page.getByRole("button", { name: /Paramètres/ }).click();
  await expect(page.getByText("Paramètres du portefeuille")).toBeVisible();
});
