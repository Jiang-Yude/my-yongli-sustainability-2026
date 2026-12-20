/* 社友協作區（第 1 段示範，2026-12-20 草稿，尚未上線）
 * 同一頁：路人只看到宣傳內容；社友登入後，這裡多出「社友協作區」。
 * 協作內容一律登入後向 /api/me（經官網轉接到活動看板）抓，不寫進靜態 HTML。
 * 沒登入、/api/me 不存在（例如轉接還沒上線、GitHub Pages 鏡像）、或出錯，整區都不出現。
 * /api/me 回傳格式（看板 functions/api/me.js 已核對）：{ ok, user: { name, role, roleLabel, perms, ... } | null, loginReady }
 * 社友才顯示：看板身分 role 是 member（社友）、secretary、president、owner；guest（路人，剛登入還沒被設身分）不顯示。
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
      if (!j || !j.user || !j.user.role || j.user.role === "guest") return;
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
