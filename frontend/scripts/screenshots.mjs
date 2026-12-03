// Captures the running UI into ../docs/screenshots. Run with: node scripts/screenshots.mjs
// Requires the UI on P22_BASE_URL (default http://127.0.0.1:5222) and Chromium from Playwright.
import { chromium } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const base = process.env.P22_BASE_URL || "http://127.0.0.1:5222";
const out = resolve(dirname(fileURLToPath(import.meta.url)), "../../docs/screenshots");

const browser = await chromium.launch();
const shots = [];
const page = await browser.newPage({ viewport: { width: 1440, height: 1100 }, reducedMotion: "reduce" });
await page.goto(base);

async function shot(name, fullPage = true) {
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${out}/${name}.png`, fullPage });
  shots.push(name);
}

await page.getByRole("heading", { name: "Request Path" }).waitFor();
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
await page.getByRole("status").filter({ hasText: /Success|Tool error|Gate refused/ }).waitFor();
await shot("tool-console");

// The token minted on the Tool Console is held in app state and reused here.
await page.getByRole("button", { name: "Tickets & Audit" }).click();
await page.getByRole("heading", { name: "Tickets in this tenant" }).waitFor();
await page.getByRole("heading", { name: "Audit events (tenant)" }).waitFor();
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
await page.waitForTimeout(500);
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
await phone.waitForTimeout(400);
await phone.screenshot({ path: `${out}/mobile-request-path.png`, fullPage: false });
shots.push("mobile-request-path");

await browser.close();
console.log(`captured ${shots.length} screenshots into ${out}`);
