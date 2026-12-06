// Captures the running UI into ../docs/screenshots. Run with: node scripts/screenshots.mjs
// Requires the UI on P22_BASE_URL (default http://127.0.0.1:5222) and Chromium from Playwright.
import { chromium, expect } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const base = process.env.P22_BASE_URL || "http://127.0.0.1:5222";
const out = process.env.P22_SCREENSHOT_DIR ||
  resolve(dirname(fileURLToPath(import.meta.url)), "../../docs/screenshots");

const browser = await chromium.launch();
try {
const shots = [];
const page = await browser.newPage({ viewport: { width: 1440, height: 1100 }, reducedMotion: "reduce" });
await page.goto(base);

async function shot(name, fullPage = true) {
  await page.screenshot({ path: `${out}/${name}.png`, fullPage });
  shots.push(name);
}

await page.getByRole("heading", { name: "Request Path" }).waitFor();
await page.getByRole("button", { name: /Run request/ }).click();
await expect(page.getByText("Allowed: the request reached the tool.")).toBeVisible();
await shot("request-path-allow");

await page.getByLabel("Scenario").selectOption("reader-close");
await page.getByRole("button", { name: /Run request/ }).click();
await page.getByText("Denied at Scope").waitFor({ timeout: 10000 });
await shot("request-path-deny-scope");

await page.getByLabel("Scenario").selectOption("cross-origin");
await page.getByRole("button", { name: /Run request/ }).click();
await page.getByText("Denied at Origin").waitFor({ timeout: 10000 });
await shot("request-path-deny-origin");

await page.getByRole("button", { name: "Tool Console" }).click();
await page.getByRole("button", { name: "Mint token" }).click();
await page.getByRole("button", { name: "tools/call" }).waitFor();
await page.getByRole("button", { name: "tools/call" }).click();
await expect(page.getByRole("status").filter({ hasText: "Success:" })).toBeVisible();
await shot("tool-console");

// The token minted on the Tool Console is held in app state and reused here.
await page.getByRole("button", { name: "Tickets & Audit" }).click();
await page.getByRole("heading", { name: "Tickets in this tenant" }).waitFor();
await page.getByRole("heading", { name: "Audit events (tenant)" }).waitFor();
await expect(page.getByRole("table", { name: "Tickets", exact: true })).toContainText("TKT-1001");
await expect(page.getByText("Audit needs ops.read. Mint the ops_valid token to read it.")).toBeVisible();
await shot("tickets-audit");

await page.getByRole("button", { name: "Controls" }).click();
await page.getByRole("heading", { name: "Controls" }).waitFor();
await shot("controls");

await page.getByRole("button", { name: "About this Project" }).click();
await page.getByRole("heading", { name: "About this Project" }).waitFor();
await shot("about-project");

await page.getByRole("button", { name: "Code Explained" }).click();
await page.getByText("Read the code that is actually running").waitFor();
await page.getByRole("tab", { name: "jwt_validator.py" }).click();
await expect(page.locator(".source-code")).toContainText("def ");
await shot("code-explained");

await page.getByRole("button", { name: "API Explorer" }).click();
await page.getByRole("table", { name: "API operations" }).waitFor();
await shot("api-explorer");

await page.getByRole("button", { name: "Check My Understanding" }).click();
await page.getByRole("heading", { name: "Check My Understanding" }).waitFor();
await shot("check-my-understanding");

const phone = await browser.newPage({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce", isMobile: true, hasTouch: true });
await phone.goto(base);
await phone.getByRole("heading", { name: "Request Path" }).waitFor();
const overflow = await phone.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
expect(overflow).toBeLessThanOrEqual(1);
await phone.screenshot({ path: `${out}/mobile-request-path.png`, fullPage: false });
shots.push("mobile-request-path");

console.log(`captured ${shots.length} screenshots into ${out}`);
} finally {
  await browser.close();
}
