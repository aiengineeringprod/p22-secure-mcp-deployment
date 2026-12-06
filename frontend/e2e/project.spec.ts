import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

test.afterAll(() => {
  execFileSync("node", [fileURLToPath(new URL("../scripts/screenshots.mjs", import.meta.url))],
    { timeout: 120000 });
});

test("the request path animates to a scope denial for a reader closing a ticket", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Request Path" })).toBeVisible();
  await page.getByLabel("Scenario").selectOption("reader-close");
  await page.getByRole("button", { name: /Run request/ }).click();
  await expect(page.getByRole("status").filter({ hasText: "Denied at Scope" })).toBeVisible({ timeout: 10_000 });
  await expect(page.getByRole("list", { name: "Stage decisions" }).getByText("INSUFFICIENT_SCOPE")).toBeVisible();
});

test("an allowed writer request reaches the tool", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /Run request/ }).click();
  await expect(page.getByText("Allowed: the request reached the tool.")).toBeVisible({ timeout: 10_000 });
});

test("the knowledge base lists the pages in order and the quiz sits at the bottom of the menu", async ({ page }) => {
  await page.goto("/");
  const labels = await page.locator(".sidebar .nav-item").allInnerTexts();
  const cleaned = labels.map((label) => label.trim());
  const kb = cleaned.indexOf("About this Project");
  expect(cleaned.slice(kb, kb + 6)).toEqual(["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"]);
  expect(cleaned[cleaned.length - 1]).toBe("Check My Understanding");
});

test("check my understanding grades a track", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Check My Understanding" }).click();
  await expect(page.getByRole("heading", { name: "Check My Understanding" })).toBeVisible();
  const questions = page.locator("article.question");
  await expect(questions).toHaveCount(7);
  for (let index = 0; index < 7; index += 1) {
    await questions.nth(index).getByRole("button").first().click();
  }
  await page.getByRole("button", { name: "Check all 7 answers" }).click();
  await expect(page.getByRole("status")).toContainText("/ 7 correct");
});

test("a minted fixture token can list tickets in the tenant", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Tickets & Audit" }).click();
  await page.getByRole("button", { name: "Mint token" }).click();
  await expect(page.getByRole("heading", { name: "Tickets in this tenant" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Tickets" }).getByText("TKT-1001")).toBeVisible();
});

test("the API explorer lists the live operations", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "API Explorer" }).click();
  await expect(page.getByRole("table", { name: "API operations" }).getByText("/mcp")).toBeVisible();
});
