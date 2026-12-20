// 官網 rctsi.3481.org/api/* 轉接到活動看板（第 1 段草稿，2026-12-20，尚未部署）。
// 原則：官網自己的 API（chat、chat-log、stats-admin、view）照舊在官網處理，其他 /api/* 原封轉給看板。
// 看板在另一個 Cloudflare 帳戶，只能走 HTTPS 轉接，不能直接綁看板的 KV、D1、R2。
// 退回方法：刪掉 functions/api/[[path]].js、把 functions/api/[name].js 的轉接那兩行拿掉，重新部署。

export const HUB_ORIGIN = "https://rotary-hub-v7n2x8.pages.dev";

// 不轉給看板的請求標頭：主機名稱與 Cloudflare 自己加的標頭由 fetch 重新產生
const DROP_REQ = new Set(["host", "content-length", "connection", "keep-alive", "transfer-encoding", "upgrade",
  "cf-connecting-ip", "cf-ipcountry", "cf-ray", "cf-visitor", "cf-worker", "x-forwarded-for", "x-forwarded-host",
  "x-forwarded-proto", "x-real-ip", "x-rctsi-proxy", "x-rctsi-client-ip"]);

// 把看板回來的一個 Set-Cookie 改成存在官網底下：拿掉 Domain（沒有 Domain 瀏覽器就存在目前網址 rctsi.3481.org）
export function rewriteSetCookie(line) {
  return line.split(";").map(s => s.trim()).filter(s => s && !/^domain=/i.test(s)).join("; ");
}

// 看板回的轉址如果指回看板自己的 /api/，改成官網網址（官網會再轉接）。
// 其他指回看板的（例如 /api/site/pubimg 轉去看板的靜態照片 /data/...）官網沒有那個檔，維持看板網址不改。
// 看板登入完成的轉址是相對路徑（/forum/ 這種），瀏覽器本來就會留在官網，不用改。
export function rewriteLocation(loc, publicOrigin, hubOrigin = HUB_ORIGIN) {
  if (!loc) return loc;
  if (loc.startsWith(hubOrigin + "/api/")) return publicOrigin + loc.slice(hubOrigin.length);
  return loc;
}

// secret：官網與看板兩邊設同一把 HUB_PROXY_SECRET（Pages secret，只有江江能設）。
// 有這把，看板才會相信 x-forwarded-for 是真的使用者 IP（看板用 IP 做密碼錯誤鎖定與 AI 申請次數限制）。
// 沒設也能轉接，只是看板看到的 IP 全是官網這台，一人打錯密碼可能鎖到大家（見計劃書風險七）。
export async function proxyToHub(request, { hubOrigin = HUB_ORIGIN, fetchImpl = fetch, secret = "" } = {}) {
  const url = new URL(request.url);
  if (!url.pathname.startsWith("/api/")) return new Response("Not found", { status: 404 });
  const target = hubOrigin + url.pathname + url.search;

  const headers = new Headers();
  request.headers.forEach((v, k) => { if (!DROP_REQ.has(k.toLowerCase())) headers.set(k, v); });
  // 告訴看板原本的網址是官網（看板程式要改成認這兩個標頭，登入回呼網址才會用官網，見計劃書風險一）
  headers.set("x-forwarded-host", url.host);
  headers.set("x-forwarded-proto", url.protocol.replace(":", ""));
  const ip = request.headers.get("cf-connecting-ip");
  if (ip) headers.set("x-forwarded-for", ip);
  // 2026-12-20 Codex 審：Cloudflare 跨帳戶子請求可能改寫 x-forwarded-for，另用專用標頭帶使用者 IP，看板驗過密語才信
  if (ip) headers.set("x-rctsi-client-ip", ip);
  if (secret) headers.set("x-rctsi-proxy", secret);

  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  const init = { method: request.method, headers, redirect: "manual" };
  if (hasBody) init.body = await request.arrayBuffer();

  let resp;
  try {
    resp = await fetchImpl(target, init);
  } catch (err) {
    return new Response(JSON.stringify({ ok: false, error: "活動看板暫時連不上" }), {
      status: 502, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
    });
  }

  const out = new Headers(resp.headers);
  // Set-Cookie 可能有好幾個，要一個一個改，不能用 get() 合併成一串
  // 2026-12-20 Codex 審：沒有 getSetCookie 時不能默默丟掉 cookie（登入會失敗又看不出原因），改用 Workers 的 getAll
  // 兩個都沒有就明確回錯，不用 get() 合併成一串再切（Expires 本身含逗號，會切壞）
  const cookies = typeof resp.headers.getSetCookie === "function" ? resp.headers.getSetCookie()
    : typeof resp.headers.getAll === "function" ? resp.headers.getAll("set-cookie")
    : null;
  if (cookies === null && resp.headers.get("set-cookie")) {
    return new Response(JSON.stringify({ ok: false, error: "轉接環境無法逐筆處理 cookie" }), {
      status: 502, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
    });
  }
  out.delete("set-cookie");
  for (const c of cookies || []) out.append("set-cookie", rewriteSetCookie(c));
  const loc = resp.headers.get("location");
  if (loc) out.set("location", rewriteLocation(loc, url.origin, hubOrigin));

  return new Response(resp.status === 204 || resp.status === 304 ? null : resp.body, { status: resp.status, headers: out });
}
