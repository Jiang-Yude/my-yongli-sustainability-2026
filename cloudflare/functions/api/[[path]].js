// /api/ 底下兩層以上的網址（例如 /api/auth/login、/api/auth/callback、/api/site/export）一律轉給活動看板。
// 一層的網址（/api/me、/api/chat）走同資料夾的 [name].js：官網自己的 API 先處理，其餘再轉給看板。
import { proxyToHub } from "../../lib/hub-proxy.js";

export function onRequest({ request, env }) {
  return proxyToHub(request, { secret: env.HUB_PROXY_SECRET || "" });
}
