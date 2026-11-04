// Drives the real studio page in headless Chromium and checks the main user journeys.
import { mkdirSync } from "node:fs";
import { chromium } from "playwright";

const BASE = process.env.STUDIO_URL || "http://localhost:3000/";
const SHOTS = new URL("./artifacts/", import.meta.url).pathname;
mkdirSync(SHOTS, { recursive: true });

const results = [];
// soft: depends on outside websites, so a failure is reported but does not fail the run.
const check = (name, ok, detail = "", soft = false) => {
  results.push({ name, ok: ok || soft, detail });
  console.log(`${ok ? "PASS" : soft ? "WARN" : "FAIL"}  ${name} ${detail}`);
};

const browser = await chromium.launch();
// STUDIO_PASSWORD: the hosted copy shows its own login page first; the test signs in through it like a person.
const password = process.env.STUDIO_PASSWORD;
const context = await browser.newContext({ viewport: { width: 1400, height: 1000 } });
const page = await context.newPage();
const errors = [];
page.on("pageerror", e => errors.push(String(e)));
page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });

await page.goto(BASE, { waitUntil: "networkidle" });
if (password) {
  check("login page shown instead of the browser's sign-in box", page.url().includes("/login"), page.url());
  await page.fill("#password", "wrong-password");
  await page.click("button[type=submit]");
  check("wrong password is refused with a message", (await page.textContent("body")).includes("غير صحيحة"));
  await page.fill("#password", password);
  await page.click("button[type=submit]");
  await page.waitForLoadState("networkidle");
  check("correct password opens the studio", !page.url().includes("/login"), page.url());
}
await page.waitForTimeout(1500);
check("page loads without script errors", errors.length === 0, errors.join(" | ").slice(0, 300));

// 1. Server-side analysis drives the estimate and the cue notice
const editor = page.locator("#edited");
await editor.fill("مرحبا بكم في الاستوديو.\n(وقفة قصيرة)\nهذه جملة ثانية فيها 3 كلمات.\n(بصوت أخفض)\n\nالخاتمة.");
await page.waitForTimeout(1200);
const body = await page.textContent("body");
check("cue notice comes from server analysis", body.includes("الوقفات: 1") && body.includes("توجيهات النبرة: 1"));
const est = body.match(/المدة التقديرية ≈ (\d+:\d\d)/);
check("duration estimate shown", !!est && est[1] !== "0:00", est ? est[1] : "missing");
await page.screenshot({ path: SHOTS + "1-studio.png" });

// 2. Drawer: open from the rail, local grid, online tab, disabled providers, search, close with Escape
await page.locator(".rail-icon").nth(1).click();
await page.waitForSelector(".drawer-panel", { timeout: 5000 });
const cards = await page.locator(".drawer-panel .sound-card").count();
check("drawer opens on the local tab with sound cards", cards >= 30, `${cards} cards`);
check("rail highlights the local tab", await page.locator(".rail-icon").nth(1).evaluate(el => el.classList.contains("rail-selected")));
await page.locator(".drawer-tabs .chip-btn").nth(1).click();
await page.waitForTimeout(300);
check("rail follows the tab switch", await page.locator(".rail-icon").nth(2).evaluate(el => el.classList.contains("rail-selected")));
const pixabay = page.locator(".cat-pill", { hasText: "Pixabay" });
check("scraped provider is disabled by default", await pixabay.isDisabled());
check("official provider is enabled", !(await page.locator(".cat-pill", { hasText: "Openverse" }).isDisabled()));
await page.locator(".drawer-panel .search-input").first().fill("مطر");
await page.locator(".drawer-panel .search-bar .btn-primary").first().click();
await page.waitForFunction(() => document.querySelectorAll(".drawer-panel .sound-card").length > 0, null, { timeout: 30000 }).catch(() => {});
const online = await page.locator(".drawer-panel .sound-card").count();
check("online search returns results", online > 0, `${online} results`, true);
await page.screenshot({ path: SHOTS + "2-drawer.png" });
await page.keyboard.press("Escape");
await page.waitForTimeout(300);
check("Escape closes the drawer", (await page.locator(".drawer-panel").count()) === 0);

// 3. Choose music from the drawer, then generate and download, including the credits file
await page.locator(".rail-icon").nth(1).click();
await page.waitForSelector(".drawer-panel");
await page.locator(".drawer-tabs .chip-btn").first().click();
const musicCard = page.locator(".drawer-panel .sound-card", { hasText: "خلفية حماسية ملحمية" });
await musicCard.locator("button").click();
await page.locator(".drawer-footer .btn-primary").click();
check("music chosen in the drawer reaches the studio", (await page.locator("#music").inputValue()) === "music_epic");
check("intro/outro controls appear with music", (await page.locator("#musicOutro").count()) === 1);

await page.locator(".render-button").click();
await page.waitForSelector(".result", { timeout: 60000 }).catch(() => {});
const ready = await page.locator(".result").count();
check("generation completes and shows the result", ready === 1);
if (ready) {
  const links = await page.locator(".download-actions a").evaluateAll(as => as.map(a => a.getAttribute("href")));
  check("download links include credits", links.some(h => h.endsWith("/credits")), links.join(" "));
  for (const href of links) {
    const r = await page.request.get(new URL(href, BASE).href);
    check(`download ${href.split("/").pop()} works`, r.ok(), String(r.status()));
    if (href.endsWith("/credits")) check("credits name the chosen music", (await r.text()).includes("خلفية حماسية ملحمية"));
  }
}
await page.screenshot({ path: SHOTS + "3-result.png" });

// 4. Cancel a long generation
await editor.fill(Array.from({ length: 80 }, (_, i) => `جملة رقم ${i + 1}.`).join(" "));
await page.locator("#exactPauses").check().catch(() => {});
await page.locator(".render-button").click();
const stop = page.locator("button", { hasText: "إيقاف التوليد" }).first();
await stop.waitFor({ timeout: 10000 }).catch(() => {});
const stopShown = await stop.count();
check("stop button appears while generating", stopShown > 0);
if (stopShown) {
  await stop.click();
  await page.waitForTimeout(800);
  check("cancel resets the studio", (await page.textContent("body")).includes("أُلغي التوليد"));
}

// 5. Narrow screen still renders
await page.setViewportSize({ width: 390, height: 900 });
await page.waitForTimeout(500);
await page.screenshot({ path: SHOTS + "4-mobile.png", fullPage: false });
check("no script errors during the whole session", errors.length === 0, errors.join(" | ").slice(0, 400));

await browser.close();
const failed = results.filter(r => !r.ok).length;
console.log(`\n${results.length - failed}/${results.length} checks passed`);
process.exit(failed ? 1 : 0);
