import { execFileSync } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const FILE = join(import.meta.dirname, "fixtures/synthetic_export.jsonl");
const real = !!process.env.UNFLIP_URL;
const errors: string[] = [];

test.beforeEach(({ page }) => {
  errors.length = 0;
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/404|status of/.test(m.text()) && errors.push(m.text()));
});
test.afterEach(() => expect(errors).toEqual([]));

const fits = async (page: Page) => expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
const accessible = async (page: Page) => {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes[0].html.slice(0, 160)}`)).toEqual([]);
};
// Tests never use the shared AI calls, which are for visitors. The page only knows after a moment whether this server has a key.
async function codeOnly(page: Page) {
  const box = page.getByText("Use code only and send nothing");
  await expect(box.or(page.getByText("This server uses code only"))).toBeVisible();
  if (await box.isVisible()) { await box.click(); await expect(page.getByRole("checkbox")).toBeChecked(); }
}
async function check(page: Page) {
  await page.goto("/");
  await codeOnly(page);
  await page.getByLabel("Adaption export file").setInputFiles(FILE);
  await page.getByRole("button", { name: "Check my data" }).click();
  await expect(page.getByRole("link", { name: "Download clean file" })).toBeVisible({ timeout: 30_000 });
}

test("my own file, from drop to verified download", async ({ page }) => {
  await check(page);
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/Adaptive Data rewrote 120 answers\. \d+ no longer say the same thing/);
  await fits(page);
  await accessible(page);
  const [d] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "Everything, with verify.py" }).click()]);
  const dir = mkdtempSync(join(tmpdir(), "unflip-"));
  await d.saveAs(join(dir, "u.zip"));
  execFileSync("python3", ["-m", "zipfile", "-e", "u.zip", "."], { cwd: dir });
  const args = ["verify.py", "original.jsonl", "adapted.jsonl", "clean.jsonl", "report.json"];
  expect(execFileSync("python3", args, { cwd: dir }).toString()).toContain("PASS");
  execFileSync("python3", ["-c", "p='clean.jsonl';s=open(p,encoding='utf-8').read();i=s.index('VALUE: $')+8;open(p,'w',encoding='utf-8').write(s[:i]+str((int(s[i])+1)%10)+s[i+1:])"], { cwd: dir });
  expect(() => execFileSync("python3", args, { cwd: dir, stdio: "pipe" })).toThrow();
});

test("landing and confirm pages fit and are accessible", async ({ page }) => {
  await page.goto("/");
  await page.waitForTimeout(5000); // until the opening animation has ended
  await fits(page);
  await accessible(page);
  await codeOnly(page);
  await page.getByLabel("Adaption export file").setInputFiles(FILE);
  await expect(page.getByRole("heading", { name: "These should never change" })).toBeFocused();
  await fits(page);
  await accessible(page);
});

test("decisions work by keyboard and can be undone", async ({ page }) => {
  await check(page);
  const need = async () => Number((await page.getByRole("button", { name: /^Needs you/ }).innerText()).match(/\d+/)![0]);
  const before = await need(), row = page.locator("[data-open-row]").first(), n = await row.getAttribute("data-open-row");
  await row.focus();
  await page.keyboard.press("2");
  await expect.poll(need).toBe(before - 1);
  await expect(page.locator("[data-open-row]").first()).toBeFocused(); // moved on to the next open row
  const done = page.getByRole("listitem", { name: new RegExp(`^Row ${n}, You kept the new answer`) });
  await done.focus();
  await page.keyboard.press("u");
  await expect.poll(need).toBe(before);
});

test("the whole path without a mouse", async ({ page }) => {
  await page.goto("/");
  await codeOnly(page);
  const choose = page.getByRole("button", { name: "Choose a file" });
  await choose.focus();
  const [picker] = await Promise.all([page.waitForEvent("filechooser"), choose.press("Enter")]);
  await picker.setFiles(FILE);
  await expect(page.getByRole("heading", { name: "These should never change" })).toBeFocused();
  for (let i = 0; i < 12; i++) {
    await page.keyboard.press("Tab");
    if (await page.getByRole("button", { name: "Check my data" }).evaluate((e) => e === document.activeElement)) break;
  }
  await page.keyboard.press("Enter");
  await expect(page.getByRole("link", { name: "Download clean file" })).toBeVisible({ timeout: 30_000 });
});

test("a refresh in the middle returns to the same run", async ({ page }) => {
  await page.goto("/");
  await codeOnly(page);
  await page.getByLabel("Adaption export file").setInputFiles(FILE);
  await page.getByRole("button", { name: "Check my data" }).waitFor();
  const url = page.url();
  await page.reload();
  await page.getByRole("button", { name: "Check my data" }).click();
  await page.reload();
  await expect(page.getByRole("link", { name: "Download clean file" })).toBeVisible({ timeout: 30_000 });
  expect(page.url()).toBe(url);
  await page.goto("/");
  await page.getByRole("link", { name: "Go back to your last check" }).click();
  expect(page.url()).toBe(url);
});

test("the last filter pressed wins, even while the first list is loading", async ({ page }) => {
  await page.route("**/rows?**", async (route) => { await new Promise((r) => setTimeout(r, 700)); await route.continue(); });
  await page.goto("/");
  await page.getByRole("button", { name: "See a real result" }).click();
  const wanted = page.waitForResponse((r) => r.url().includes("show=kept"), { timeout: 8000 });
  await page.getByRole("button", { name: "Kept", exact: true }).click();
  const { total } = await (await wanted).json();
  await expect(page.getByText(`${total} rows`, { exact: true })).toBeVisible();
});

test("the finished result and its tour", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "See a real result" }).click();
  await expect(page.getByRole("link", { name: "Download clean file" })).toBeVisible();
  await accessible(page);
  await page.getByRole("button", { name: "Take the 60-second tour" }).click();
  for (let i = 1; i <= 6; i++) {
    await expect(page.getByText(`${i} of 6`)).toBeVisible();
    await fits(page);
    await page.waitForTimeout(500); // driver.js ignores input while it moves
    if (i % 2) await page.keyboard.press("ArrowRight"); else await page.locator(".driver-popover-next-btn").click();
  }
  await expect(page.locator(".driver-popover")).toHaveCount(0);
  await page.reload();
  await expect(page.getByText("New here?")).toHaveCount(0);
});

test("a file added before the choice about AI is on screen stays with code only", async ({ page }) => {
  let open = () => {};
  const held = new Promise<void>((done) => { open = done; });
  await page.route("**/api/config", async (route) => { await held; await route.continue(); });
  await page.goto("/");
  await expect(page.getByText("The choice about AI models is loading")).toBeVisible();
  await expect(page.getByText("This server uses code only")).toHaveCount(0);
  const made = page.waitForResponse((r) => r.url().endsWith("/api/runs") && r.request().method() === "POST");
  await page.getByLabel("Adaption export file").setInputFiles(FILE);
  const { id } = await (await made).json();
  open();
  expect(await page.evaluate(async (run) => (await (await fetch(`/api/runs/${run}`)).json()).code_only, id)).toBe(true);
});

test("a wrong file gets a useful message", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Adaption export file").setInputFiles({ name: "x.csv", mimeType: "text/csv", buffer: Buffer.from("prompt,completion\na,b\n") });
  await expect(page.getByRole("alert").filter({ hasText: "enhanced_completion" })).toBeVisible();
});

test("delete now", async ({ page }) => {
  await check(page);
  const url = page.url();
  await page.getByRole("button", { name: "Delete now" }).click();
  await page.getByRole("button", { name: "Delete this run" }).click();
  await expect(page.getByRole("heading", { name: "Did your answers survive the upgrade?" })).toBeVisible();
  await page.goto(url);
  await expect(page.getByRole("heading", { name: "This run is gone" })).toBeVisible();
});

test("live runs explain themselves when they are not available", async ({ page }) => {
  test.skip(real, "the deployed site has a key");
  await page.goto("/");
  await expect(page.getByText("Our key is not switched on for this server")).toBeVisible();
  await expect(page.getByRole("button", { name: "Run 20 rows live" })).toBeDisabled();
});
