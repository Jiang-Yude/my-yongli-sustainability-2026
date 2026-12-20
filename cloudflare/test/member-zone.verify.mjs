// 論壇頁「社友協作區」本機驗證：用假的 /api/me 測三種情況（不連看板、不碰線上）。
// 需要 Playwright。跑法（repo 根目錄）：
//   (cd v7 && python3 -m http.server 8790 &) ; node cloudflare/test/member-zone.verify.mjs
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("playwright");

const BASE = process.env.BASE || "http://127.0.0.1:8790";
const cases = [
  { name: "未登入", status: 200, body: { ok: true, user: null, loginReady: true }, expectShown: false },
  { name: "登入但還是路人", status: 200, body: { ok: true, user: { name: "路人甲", role: "guest", perms: [] }, loginReady: true }, expectShown: false },
  { name: "登入的社友", status: 200, body: { ok: true, user: { name: "<b>測試社友</b>", role: "member", perms: ["own_profile"] }, loginReady: true }, expectShown: true },
  { name: "/api/me 不存在", status: 404, body: "Not found", expectShown: false },
];

const browser = await chromium.launch();
let fail = 0;
for (const c of cases) {
  const page = await browser.newPage();
  await page.route("**/api/me", r => r.fulfill({
    status: c.status,
    contentType: typeof c.body === "string" ? "text/plain" : "application/json",
    body: typeof c.body === "string" ? c.body : JSON.stringify(c.body),
  }));
  await page.goto(BASE + "/forum/index.html");
  await page.waitForTimeout(500);
  const shown = await page.locator("#member-zone").isVisible();
  const text = shown ? await page.locator("#member-zone").innerText() : "";
  const ok = shown === c.expectShown && (!shown || (text.includes("社友協作區") && text.includes("<b>測試社友</b>")));
  console.log(`${ok ? "通過" : "失敗"}：${c.name}（顯示=${shown}）`);
  if (!ok) fail++;
  await page.close();
}
await browser.close();
process.exit(fail ? 1 : 0);
