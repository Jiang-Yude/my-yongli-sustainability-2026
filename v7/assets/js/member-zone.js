/* 社友協作區（第 1 段示範，2026-12-20 草稿，尚未上線）
 * 同一頁：路人只看到宣傳內容；社友登入後，這裡多出「社友協作區」。
 * 協作內容一律登入後向 /api/me（經官網轉接到活動看板）抓，不寫進靜態 HTML。
 * 沒登入、/api/me 不存在（例如轉接還沒上線、GitHub Pages 鏡像）、或出錯，整區都不出現。
 * /api/me 回傳格式依看板首頁實測：{ ok, user: { name, picture, perms, ... } | null, loginReady }
 * 「哪些人算社友」（例如看 user.perms 或會員身分欄位）待在本機看板 repo 核對，目前只要有登入就顯示佔位。
 */
(function () {
  var mount = document.getElementById("member-zone");
  if (!mount || !window.fetch) return;
  fetch("/api/me", { credentials: "same-origin", cache: "no-store" })
    .then(function (r) {
      var ct = r.headers.get("content-type") || "";
      if (!r.ok || ct.indexOf("json") < 0) return null;
      return r.json();
    })
    .then(function (j) {
      if (!j || !j.user) return;
      var name = String(j.user.name || "社友");
      mount.innerHTML =
        '<div class="wrap"><h2>社友協作區</h2>' +
        '<p class="mz-hi"></p>' +
        '<p class="note">這裡之後會放只有社友看得到的分工、籌備進度與討論（示範佔位，內容尚未接上）。</p></div>';
      mount.querySelector(".mz-hi").textContent = name + "，歡迎回來。";
      mount.hidden = false;
    })
    .catch(function () {});
})();
