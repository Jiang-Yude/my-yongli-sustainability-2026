// 轉接 function 的本機測試（不連網、不碰 Cloudflare）：用假的看板回應驗證轉接行為。
// 跑法：node --test cloudflare/test/hub-proxy.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { proxyToHub, rewriteSetCookie, rewriteLocation, HUB_ORIGIN } from "../lib/hub-proxy.js";

function fakeHub(respond) {
  const calls = [];
  const fetchImpl = async (url, init) => { calls.push({ url, init }); return respond(url, init); };
  return { calls, fetchImpl };
}

test("GET /api/me：網址、查詢字串、cookie 原封轉給看板", async () => {
  const hub = fakeHub(() => new Response('{"ok":true,"user":null}', { status: 200, headers: { "content-type": "application/json" } }));
  const req = new Request("https://rctsi.3481.org/api/me?x=1", { headers: { cookie: "rh_sess=abc", "cf-connecting-ip": "1.2.3.4" } });
  const res = await proxyToHub(req, { fetchImpl: hub.fetchImpl });
  assert.equal(res.status, 200);
  assert.equal(await res.text(), '{"ok":true,"user":null}');
  const { url, init } = hub.calls[0];
  assert.equal(url, HUB_ORIGIN + "/api/me?x=1");
  assert.equal(init.method, "GET");
  assert.equal(init.redirect, "manual");
  assert.equal(init.body, undefined);
  assert.equal(init.headers.get("cookie"), "rh_sess=abc");
  assert.equal(init.headers.get("x-forwarded-host"), "rctsi.3481.org");
  assert.equal(init.headers.get("x-forwarded-proto"), "https");
  assert.equal(init.headers.get("x-forwarded-for"), "1.2.3.4");
  assert.equal(init.headers.get("x-rctsi-client-ip"), "1.2.3.4");
  assert.equal(init.headers.get("host"), null);
});

test("POST：方法與內容原封轉", async () => {
  const hub = fakeHub(async (url, init) => new Response(new TextDecoder().decode(init.body), { status: 201 }));
  const req = new Request("https://rctsi.3481.org/api/me", { method: "POST", headers: { "content-type": "application/json" }, body: '{"newsletter":true}' });
  const res = await proxyToHub(req, { fetchImpl: hub.fetchImpl });
  assert.equal(res.status, 201);
  assert.equal(await res.text(), '{"newsletter":true}');
  assert.equal(hub.calls[0].init.method, "POST");
  assert.equal(hub.calls[0].init.headers.get("content-type"), "application/json");
});

test("Set-Cookie：多個都保留，Domain 拿掉，其他屬性不動", async () => {
  const h = new Headers();
  h.append("set-cookie", "rh_state=s1; Path=/api/auth; HttpOnly; Secure; SameSite=Lax; Max-Age=600");
  h.append("set-cookie", "rh_sess=s2; Domain=rotary-hub-v7n2x8.pages.dev; Path=/; HttpOnly; Secure; SameSite=Lax");
  const hub = fakeHub(() => new Response(null, { status: 302, headers: h }));
  const res = await proxyToHub(new Request("https://rctsi.3481.org/api/auth/login?next=/"), { fetchImpl: hub.fetchImpl });
  const got = res.headers.getSetCookie();
  assert.deepEqual(got, [
    "rh_state=s1; Path=/api/auth; HttpOnly; Secure; SameSite=Lax; Max-Age=600",
    "rh_sess=s2; Path=/; HttpOnly; Secure; SameSite=Lax",
  ]);
});

test("轉址：指回看板 /api/ 的改成官網，看板靜態檔與 Google 的不動", async () => {
  assert.equal(rewriteLocation(HUB_ORIGIN + "/api/me?x=1", "https://rctsi.3481.org"), "https://rctsi.3481.org/api/me?x=1");
  assert.equal(rewriteLocation(HUB_ORIGIN + "/data/photos/a.webp", "https://rctsi.3481.org"), HUB_ORIGIN + "/data/photos/a.webp");
  assert.equal(rewriteLocation(HUB_ORIGIN + "/", "https://rctsi.3481.org"), HUB_ORIGIN + "/");
  assert.equal(rewriteLocation("/forum/", "https://rctsi.3481.org"), "/forum/");
  const g = "https://accounts.google.com/o/oauth2/v2/auth?redirect_uri=" + encodeURIComponent(HUB_ORIGIN + "/api/auth/callback");
  assert.equal(rewriteLocation(g, "https://rctsi.3481.org"), g);
  // 長得像但不是看板網域，不改
  assert.equal(rewriteLocation(HUB_ORIGIN + ".evil.example/x", "https://rctsi.3481.org"), HUB_ORIGIN + ".evil.example/x");

  // 看板登入完成回的是相對路徑，原樣交給瀏覽器
  const hub = fakeHub(() => new Response(null, { status: 302, headers: { location: "/forum/" } }));
  const res = await proxyToHub(new Request("https://rctsi.3481.org/api/auth/callback?code=x&state=y"), { fetchImpl: hub.fetchImpl });
  assert.equal(res.status, 302);
  assert.equal(res.headers.get("location"), "/forum/");
});

test("rewriteSetCookie 大小寫與空白", () => {
  assert.equal(rewriteSetCookie("a=1;domain=.x.dev; path=/ ;Secure"), "a=1; path=/; Secure");
});

test("看板連不上：回 502 JSON，不丟例外", async () => {
  const res = await proxyToHub(new Request("https://rctsi.3481.org/api/me"), { fetchImpl: async () => { throw new Error("down"); } });
  assert.equal(res.status, 502);
  assert.equal((await res.json()).ok, false);
});

test("不是 /api/ 開頭的不轉", async () => {
  const hub = fakeHub(() => new Response("x"));
  const res = await proxyToHub(new Request("https://rctsi.3481.org/forum/"), { fetchImpl: hub.fetchImpl });
  assert.equal(res.status, 404);
  assert.equal(hub.calls.length, 0);
});

test("轉接密語：有設才帶，使用者自己帶的一律丟掉", async () => {
  const hub = fakeHub(() => new Response("ok"));
  const forged = { headers: { "x-rctsi-proxy": "forged", "x-forwarded-host": "evil.example", "x-rctsi-client-ip": "6.6.6.6" } };
  await proxyToHub(new Request("https://rctsi.3481.org/api/me", forged), { fetchImpl: hub.fetchImpl });
  assert.equal(hub.calls[0].init.headers.get("x-rctsi-proxy"), null);
  assert.equal(hub.calls[0].init.headers.get("x-forwarded-host"), "rctsi.3481.org");
  assert.equal(hub.calls[0].init.headers.get("x-rctsi-client-ip"), null);
  await proxyToHub(new Request("https://rctsi.3481.org/api/me", forged), { fetchImpl: hub.fetchImpl, secret: "s3" });
  assert.equal(hub.calls[1].init.headers.get("x-rctsi-proxy"), "s3");
});

test("回應沒有 getSetCookie 時改用 getAll，不默默丟 cookie", async () => {
  const fake = { status: 200, body: null, headers: {
    forEach() {}, get: k => (k === "set-cookie" ? "a=1; Domain=x.dev" : null),
    getAll: k => (k === "set-cookie" ? ["a=1; Domain=x.dev; Path=/", "b=2; Path=/api/auth"] : []),
  } };
  const res = await proxyToHub(new Request("https://rctsi.3481.org/api/me"), { fetchImpl: async () => fake });
  assert.deepEqual(res.headers.getSetCookie(), ["a=1; Path=/", "b=2; Path=/api/auth"]);
});

test("兩種逐筆讀 cookie 的方法都沒有：明確回 502，不默默丟", async () => {
  const fake = { status: 200, body: null, headers: { forEach() {}, get: k => (k === "set-cookie" ? "a=1, b=2" : null) } };
  const res = await proxyToHub(new Request("https://rctsi.3481.org/api/me"), { fetchImpl: async () => fake });
  assert.equal(res.status, 502);
});
