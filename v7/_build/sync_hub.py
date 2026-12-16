#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把活動看板後台（rotary-events-hub）「上官網」的資料拉回官網資料檔（2026-12-02）。

  HUB_URL=https://rotary-hub-v7n2x8.pages.dev SITE_EXPORT_TOKEN=... python3 _build/sync_hub.py [--check]

  --check   只問後台有沒有待發布，印 pending=true/false，不改任何檔案
  （預設）  拉資料 → 寫 meetings.json（source=hub 的卡、官網原有卡的覆寫）、
            members.json（社友改的職稱與一句話）、profile_updates.json（近況）、
            下載照片轉 webp 放 assets/img/meetings/hub/ → 印摘要，pendingAt 寫到狀態檔

狀態檔寫在 $HUB_SYNC_STATE 或 $RUNNER_TEMP/rctsi-hub-sync.json（repo 外面）。
之後由呼叫者跑 build.py、check.py、commit、部署，再回報後台（見 .github/workflows/publish-from-hub.yml）。

熔斷（氖哥審第 7 點）：後台回應不是 200、格式不對、或後台的已發布卡比官網現有的少一半以上，
就整個停下來，一個檔案都不改。真的要大量下架時設 FORCE_SHRINK=1。
照片只從 HUB_URL 這個網域下載（氖哥審第 2 點），單張上限 8MB，用 Pillow 檢查真的是圖、轉正、去 EXIF。
"""
import datetime
import hashlib
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # v7/
DATA = os.path.join(ROOT, "_build", "data")
IMG_DIR = os.path.join(ROOT, "assets", "img", "meetings", "hub")
FORUM_IMG_DIR = os.path.join(ROOT, "assets", "img", "forum", "hub")
FORUM_TYPES = {"hero", "facts", "heading", "paragraph", "cards", "list", "table", "image", "button", "note"}
# 狀態檔放 repo 外面（氖哥審程式第 9 點：放 v7 裡會被 commit，每次都算有變化）
STATE = os.environ.get("HUB_SYNC_STATE") or os.path.join(os.environ.get("RUNNER_TEMP") or "/tmp", "rctsi-hub-sync.json")
BASE = "https://rctsi.3481.org"
MAX_IMG = 8 * 1024 * 1024
CATS = {"meeting", "club", "service", "region"}

HUB = os.environ.get("HUB_URL", "https://rotary-hub-v7n2x8.pages.dev").rstrip("/")
TOKEN = os.environ.get("SITE_EXPORT_TOKEN", "")


class Stop(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None   # 不跟轉址：轉到別的網域就等於繞過白名單


_OPENER = urllib.request.build_opener(_NoRedirect)


def fetch(url, accept="application/json", limit=4 * 1024 * 1024):
    u = urllib.parse.urlparse(url)
    if f"{u.scheme}://{u.netloc}" != HUB:
        raise Stop(f"只從後台網域下載，拒絕 {u.netloc}")
    headers = {"Accept": accept, "User-Agent": "rctsi-site-sync"}
    if u.path.startswith("/api/site/"):
        headers["Authorization"] = f"Bearer {TOKEN}"   # 金鑰只送給上官網的 API，不送給靜態檔
    req = urllib.request.Request(url, headers=headers)
    with _OPENER.open(req, timeout=30) as r:
        if r.status != 200:
            raise Stop(f"{url} 回 {r.status}")
        body = r.read(limit + 1)
        if len(body) > limit:
            raise Stop(f"{url} 超過 {limit} bytes")
        return body


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def dump(name, obj):
    p = os.path.join(DATA, name)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, p)


def real_date(s):
    """一定要是 YYYY-MM-DD 而且真的有這天（fromisoformat 在 3.11 以後也收 20261202，先比格式）。"""
    s = str(s or "")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        return False
    try:
        datetime.date.fromisoformat(s)
        return True
    except ValueError:
        return False


def rotary_year(date):
    y, m = int(date[:4]), int(date[5:7])
    s = y if m >= 7 else y - 1
    return f"{s}-{(s + 1) % 100:02d}"


def bi(v, n):
    v = v if isinstance(v, dict) else {}
    return {"zh": str(v.get("zh") or "")[:n], "en": str(v.get("en") or "")[:n]}


def validate(exp):
    if not isinstance(exp, dict) or exp.get("ok") is not True or exp.get("schema") != 1:
        raise Stop("後台匯出格式不對")
    for k in ("items", "overrides"):
        if not isinstance(exp.get(k), list):
            raise Stop(f"後台匯出少了 {k}")
    if not isinstance(exp.get("profiles"), dict):
        raise Stop("後台匯出少了 profiles")
    for it in exp["items"]:
        if not re.match(r"^ev-[a-z0-9-]{4,60}$", str(it.get("id", ""))):
            raise Stop(f"卡片 id 不對：{it.get('id')}")
        if not real_date(it.get("date")):
            raise Stop(f"{it['id']} 日期不對：{it.get('date')}")
        if it.get("cat") not in CATS:
            raise Stop(f"{it['id']} 類別不對")


def save_photo(src_url, w_max, out_path):
    from PIL import Image, ImageOps
    raw = fetch(src_url, accept="image/*", limit=MAX_IMG)
    im = Image.open(io.BytesIO(raw))
    im.verify()
    im = Image.open(io.BytesIO(raw))
    if im.format not in ("JPEG", "PNG", "WEBP"):
        raise Stop(f"不支援的圖檔格式 {im.format}")
    im = ImageOps.exif_transpose(im).convert("RGB")   # 轉正，轉 RGB 之後不帶 EXIF
    full = im.copy(); full.thumbnail((1600, 1600))
    small = im.copy(); small.thumbnail((w_max, w_max))
    full.save(out_path + ".webp", "WEBP", quality=82, method=5)
    small.save(out_path + "-s.webp", "WEBP", quality=78, method=5)
    return small.size, full.size


def photo_src(p):
    if p.get("key"):
        if not re.match(r"^site/[a-z0-9]{12,40}\.jpg$", p["key"]):
            raise Stop("照片 key 不對")
        return f"{HUB}/api/site/photo?k={urllib.parse.quote(p['key'])}"
    if p.get("path") and re.match(r"^photos/\d{4}-\d{2}-\d{2}/[0-9A-Za-z_-]{3,40}\.(jpg|jpeg|png)$", p["path"]):
        return f"{HUB}/{p['path']}"
    raise Stop("照片來源不對")


def _page_imgs(blocks):
    out = set()
    for b in blocks or []:
        if not isinstance(b, dict):
            continue
        for src in [b.get("src"), (b.get("image") or {}).get("src") if isinstance(b.get("image"), dict) else None]:
            m = re.match(r"^forum/([a-z0-9]{12,40})\.jpg$", str(src or ""))
            if m:
                out.update({m.group(1) + ".webp", m.group(1) + "-s.webp"})
    return out


def forum_sync(exp):
    """活動專區頁（2026-12-16；晚上通用化，影響力論壇＝forum）：後台 exp["zones"] → _build/data/zones.json，
    上傳的圖下載轉 webp。只處理上線的頁。某一頁有錯只沿用那頁上一版，某一區有錯只沿用那區上一版，
    整段出錯沿用整份上一版；例會與社友照常同步（氖哥審計劃第 5 點、審程式第 3 點）。FORUM_SYNC=off 整個跳過。"""
    if os.environ.get("FORUM_SYNC") == "off":
        return "活動專區同步已關閉（FORUM_SYNC=off）"
    zones = exp.get("zones")
    if not isinstance(zones, list):   # 舊版後台只有 forum 欄位
        f = exp.get("forum")
        zones = [{"id": "forum", "label": "2027 扶輪影響力論壇", "pages": f}] if isinstance(f, list) else []
    if not zones:
        return "後台沒有活動專區，沿用現有"
    try:
        import forum_render
        os.makedirs(FORUM_IMG_DIR, exist_ok=True)
        try:
            old_z = {z["id"]: z for z in load("zones.json").get("zones", [])}
        except Exception:
            try:
                old_z = {"forum": {"id": "forum", "pages": load("forum.json").get("pages", [])}}
            except Exception:
                old_z = {}
        # 先收齊每一區這次上線的頁，站內連結可以互連
        clean = []
        for z in zones[:30]:
            if not isinstance(z, dict) or not re.match(r"^[a-z][a-z0-9-]{1,29}$", str(z.get("id", ""))):
                continue
            pages = [p for p in (z.get("pages") or []) if isinstance(p, dict) and p.get("published") is True][:20]
            clean.append((str(z["id"]), str(z.get("label") or z["id"]), pages))
        plain = lambda v, n: re.sub(r"[<>\"'`{}\\\x00-\x1f]", "", str(v or ""))[:n].strip()
        out_z, used, skipped = [], set(), []
        # 第一階段：積木、圖片（不看站內連結）
        stage = []
        for zid, label, pages in clean:
            old = {p["slug"]: p for p in (old_z.get(zid) or {}).get("pages", [])}
            out = []
            for p in pages:
                try:
                    slug = str(p.get("slug", ""))
                    if not re.match(r"^[a-z0-9][a-z0-9-]{0,39}$", slug):
                        raise Stop(f"slug 不對：{slug}")
                    blocks = p.get("blocks")
                    if not isinstance(blocks, list) or not blocks or len(blocks) > 60:
                        raise Stop("積木數不對")
                    for b in blocks:
                        if not isinstance(b, dict) or b.get("type") not in FORUM_TYPES:
                            raise Stop("有不認得的積木")
                        for src in [b.get("src"), (b.get("image") or {}).get("src") if isinstance(b.get("image"), dict) else None]:
                            if not src:
                                continue
                            m = re.match(r"^forum/([a-z0-9]{12,40})\.jpg$", str(src))
                            if m:
                                out_path = os.path.join(FORUM_IMG_DIR, m.group(1))
                                if not os.path.exists(out_path + ".webp"):
                                    save_photo(f"{HUB}/api/site/photo?k={urllib.parse.quote(str(src))}", 800, out_path)
                            elif not (str(src).startswith("/assets/img/") and ".." not in str(src) and os.path.exists(os.path.join(ROOT, str(src)[1:]))):
                                raise Stop(f"圖片找不到：{src}")
                    forum_render.render_blocks(blocks, "../../")   # 試產一次：網址、圖片再驗
                    out.append({"slug": slug, "published": True, "title": plain(p.get("title"), 80),
                                "description": plain(p.get("description"), 200), "navLabel": plain(p.get("navLabel"), 20),
                                "order": p.get("order") if isinstance(p.get("order"), int) else 0, "blocks": blocks})
                except Exception as ex:
                    skipped.append(f"{zid}/{p.get('slug')}：{ex}")
                    prev = old.get(str(p.get("slug", "")))
                    if prev:
                        out.append(prev)
            # forum 是主選單入口：這次沒有可用的首頁就整區沿用上一版（氖哥審程式第 5 點）
            if zid == "forum" and not any(p["slug"] == "index" for p in out) and old_z.get("forum"):
                skipped.append("forum：首頁不在或有錯，整區沿用上一版")
                out = list(old_z["forum"].get("pages", []))
            stage.append((zid, label, out, old))

        # 第二階段：站內連結只能連到「真的會產出」的頁或官網既有檔案；拿掉一頁可能讓別頁變斷鏈，所以重複到穩定
        def link_ok(u, live):
            u = str(u or "")
            if not u.startswith("/") or u.startswith("//"):
                return True
            path, _ = forum_render.local_target(u)
            fm = re.match(r"^([a-z][a-z0-9-]{1,29})/(?:([a-z0-9-]+)/)?index\.html$", path)
            if fm and (fm.group(1), fm.group(2) or "index") in live:
                return True
            if fm and fm.group(1) in {z for z, _, _, _ in stage}:
                # 連到專區裡這次不會產出的頁：只有論壇首頁例外（它不會被刪）
                return path == "forum/index.html" and os.path.exists(os.path.join(ROOT, path))
            return os.path.exists(os.path.join(ROOT, path))

        def page_links(p):
            for b in p.get("blocks") or []:
                for l in (b.get("links") or []) if isinstance(b, dict) else []:
                    if isinstance(l, dict):
                        yield l.get("url")
                if isinstance(b, dict) and b.get("type") == "button":
                    yield b.get("url")

        for _ in range(5):
            live = set()
            for zid, _, out, _ in stage:
                if any(p["slug"] == "index" for p in out) and forum_render.zone_dir_ok(zid):
                    live.update((zid, p["slug"]) for p in out)
            changed = False
            for i, (zid, label, out, old) in enumerate(stage):
                keep = []
                for p in out:
                    bad = next((u for u in page_links(p) if not link_ok(u, live)), None)
                    if bad is None:
                        keep.append(p)
                        continue
                    changed = True
                    skipped.append(f"{zid}/{p['slug']}：站內連結找不到頁 {bad}")
                    prev = old.get(p["slug"])
                    if prev is not None and prev is not p and all(link_ok(u, live) for u in page_links(prev)):
                        keep.append(prev)
                stage[i] = (zid, label, keep, old)
            if not changed:
                break
        for zid, label, out, _ in stage:
            for p in out:
                used.update(_page_imgs(p.get("blocks")))
            out_z.append({"id": zid, "label": plain(label, 40) or zid, "pages": out})
        dump("zones.json", {"_說明": "活動專區頁（只有上線的頁），由活動看板經 sync_hub.py 寫入；手改會被下次同步蓋掉。", "zones": out_z})
        for fn in os.listdir(FORUM_IMG_DIR):
            if fn.endswith(".webp") and fn not in used:
                os.remove(os.path.join(FORUM_IMG_DIR, fn))
        msg = "活動專區：" + "、".join(f"{z['id']} {len(z['pages'])} 頁" for z in out_z)
        if skipped:
            msg += "；這幾頁有錯、沿用上一版：" + "；".join(skipped)
            print("::warning::" + msg)
        return msg
    except Exception as e:   # 專區出錯不擋全站
        print(f"::warning::活動專區同步跳過，沿用上一版：{e}")
        return f"活動專區同步失敗，沿用上一版：{e}"


def main():
    if not TOKEN:
        raise Stop("沒有 SITE_EXPORT_TOKEN")
    exp = json.loads(fetch(f"{HUB}/api/site/export"))
    validate(exp)
    pa = exp.get("pendingAt") or ""
    if pa and not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$", pa):
        raise Stop("pendingAt 格式不對")
    if "--check" in sys.argv:
        print(f"pending={'true' if exp.get('pending') else 'false'}")
        print(f"pendingAt={pa}")
        return

    meetings = load("meetings.json")
    members = load("members.json")
    old_hub = [c for c in meetings["cards"] if c.get("source") == "hub"]
    new_n = len(exp["items"])
    if old_hub and new_n < len(old_hub) * 0.5 and len(old_hub) - new_n >= 3 and os.environ.get("FORCE_SHRINK") != "1":
        raise Stop(f"後台已發布的卡從 {len(old_hub)} 張掉到 {new_n} 張，先停下來（確定要下架就設 FORCE_SHRINK=1）")

    os.makedirs(IMG_DIR, exist_ok=True)
    used_imgs = set()
    hub_cards = []
    for it in sorted(exp["items"], key=lambda x: (x["date"], x["id"])):
        cid = "hub-" + it["id"]
        gallery = []
        for p in it.get("photos") or []:
            src = photo_src(p)
            name = hashlib.sha1(src.encode()).hexdigest()[:16]
            out = os.path.join(IMG_DIR, name)
            if os.path.exists(out + ".webp") and os.path.exists(out + "-s.webp"):
                from PIL import Image
                with Image.open(out + "-s.webp") as im:
                    size = im.size
            else:
                size, _ = save_photo(src, 600, out)
            used_imgs.update({name + ".webp", name + "-s.webp"})
            gallery.append([f"hub/{name}", size[0], size[1]])
        title = bi(it.get("title"), 80)
        topic = bi(it.get("topic"), 400)
        ttype = it.get("topicType") if isinstance(it.get("topicType"), dict) else None
        card = {
            "id": cid, "source": "hub", "year": rotary_year(it["date"]), "cat": it["cat"], "date": it["date"],
            "dataTitle": title, "big": it.get("big") is True, "h3": title, "h3Html": False,
            "topicType": bi(ttype, 20) if ttype else None, "topic": topic if topic["zh"] else None, "topicHtml": False,
            "ld": True, "ldOnline": bool(ttype and "線上" in str(ttype.get("zh", ""))),
            "thumb": {"kind": "gallery"} if gallery else {},
            # 活動頁（報名、接龍）：看板每張上官網的活動卡都有，網址固定是 /e/<id>
            "reg": f"{HUB}/e/{it['id']}",
        }
        if isinstance(it.get("no"), int):
            card["no"] = it["no"]
        if gallery:
            card["gallery"] = gallery
            card["ldImage"] = f"{BASE}/assets/img/meetings/{gallery[0][0]}.webp"
        hub_cards.append(card)

    # 年度區塊：後台上的卡落在還沒有的年度就補一個
    have = {y["id"] for y in meetings["years"]}
    for c in hub_cards:
        if c["year"] not in have:
            meetings["years"].append({"id": c["year"], "title": {"zh": f"{c['year']} 年度", "en": c["year"]},
                                      "intro": {"zh": "這個年度的例會與活動陸續補上。", "en": "Meetings and activities of this year will be added as they happen."}})
            have.add(c["year"])
    meetings["years"].sort(key=lambda y: y["id"], reverse=True)

    # 官網原有卡的覆寫：每次重設，後台刪掉覆寫這裡也跟著拿掉
    ov = {o["ref"]: o for o in exp["overrides"] if isinstance(o, dict) and o.get("ref")}
    site_cards = []
    for c in meetings["cards"]:
        if c.get("source") == "hub":
            continue
        c.pop("override", None)
        o = ov.get(c["id"])
        if o:
            c["override"] = {"hidden": o.get("hidden") is True, "title": bi(o.get("title"), 80), "topic": bi(o.get("topic"), 400)}
        site_cards.append(c)
    meetings["cards"] = site_cards + hub_cards

    # 社友：名冊卡的職稱、一句話（存在 card["hub"]，原本的保留）
    profs = exp["profiles"]
    for sec in members.get("sections", []):
        for card in sec.get("cards", []):
            m = re.search(r"profiles/([^/]+)\.html$", card.get("profile") or "")
            card.pop("hub", None)
            if m and m.group(1) in profs:
                p = profs[m.group(1)]
                hub = {k: bi(p.get(k), 300) for k in ("role", "theme") if bi(p.get(k), 300)["zh"]}
                if hub:
                    card["hub"] = hub
    updates = {"_說明": "社友近況，由活動看板後台經 sync_hub.py 寫入；手改會被下次同步蓋掉。", "profiles": {}}
    for slug, p in sorted(profs.items()):
        if not re.match(r"^\d{2}-[a-z][a-z-]{1,40}$", slug):
            continue
        ups = []
        for u in (p.get("updates") or [])[:5]:
            if not isinstance(u, dict):
                continue
            if not real_date(u.get("date")):
                raise Stop(f"{slug} 的近況日期不對：{u.get('date')}")
            ups.append({"date": str(u["date"])[:10], "text": bi(u.get("text"), 300), "link": str(u.get("link") or "")[:500]})
        if ups:
            updates["profiles"][slug] = {"updates": ups}

    dump("meetings.json", meetings)
    dump("members.json", members)
    dump("profile_updates.json", updates)
    forum_msg = forum_sync(exp)
    # 清掉沒人用的舊照片
    removed = 0
    for fn in os.listdir(IMG_DIR):
        if fn.endswith(".webp") and fn not in used_imgs:
            os.remove(os.path.join(IMG_DIR, fn)); removed += 1
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump({"pendingAt": exp.get("pendingAt"), "items": len(hub_cards), "overrides": len(ov), "profiles": len(profs), "forum": forum_msg}, f)
    print(f"✅ 同步完成：後台卡 {len(hub_cards)} 張、覆寫 {len(ov)} 筆、社友 {len(profs)} 位、清掉舊照片 {removed} 個；{forum_msg}")


if __name__ == "__main__":
    try:
        main()
    except Stop as e:
        print(f"⛔ 停下來：{e}", file=sys.stderr)
        sys.exit(2)
