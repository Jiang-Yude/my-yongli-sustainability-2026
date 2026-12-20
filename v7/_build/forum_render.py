#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
活動專區頁產生器（2026-12-16；晚上改成通用：影響力論壇＝forum，之後的大活動照代號產到 /<代號>/）。

江江：論壇籌備主席（現任 Vincent）擁有官網 /forum/ 與分頁的完整編輯權，
由他的 AI 在活動看板 /api/forum/pages 直接改，官網每 10 分鐘經 sync_hub.py 拉回
_build/data/forum.json，這支把每一頁產成 forum/<slug>/index.html（index＝forum/index.html），
再由 build.py 套頁首頁尾、SEO、sitemap。

安全：頁面內容只有積木，這裡每個文字都 html.escape；網址再驗一次（只收 https 或站內路徑）。
產出的檔案有 GENERATED 標記；資料裡沒有的舊產出頁會刪掉（下架即消失）。
forum.json 不存在或沒有頁面時什麼都不做，手寫的 forum/index.html 原樣保留（退回用）。
"""
import html
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # v7/
DATA = os.path.join(ROOT, "_build", "data", "forum.json")
SHELL = os.path.join(ROOT, "_build", "templates", "forum.shell.html")
OUT = os.path.join(ROOT, "forum")
MARK = "<!--FORUM:GENERATED 由 _build/forum_render.py 產生，手改會被蓋掉；內容在活動看板 /api/forum/pages 改-->"
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
COLORS = ["#3f7d3a", "#c9a227", "#245fa8", "#b83a4b", "#6b4fa0", "#1f7f86"]

CSS = """<style>.fm{color-scheme:light;--paper:#fbf7ea;--card:#fff;--ink:#2b3420;--ink2:#56614a;--g:#3f6a26;--gd:#2c4d1a;--au:#c9a227;--line:#8a7a4a;background:var(--paper);color:var(--ink);font:400 19px/1.75 "Chiron GoRound TC","PingFang TC","Noto Sans TC",sans-serif;padding-bottom:40px}.fm *{box-sizing:border-box;min-width:0}.fm img{max-width:100%;height:auto;display:block}.fm h1,.fm h2,.fm h3{line-height:1.3;margin:0;font-weight:700;color:var(--gd)}.fm .wrap{max-width:1120px;margin:0 auto;padding:0 20px}.fm .hero .wrap{display:grid;grid-template-columns:1.3fr 1fr;gap:32px;align-items:center;padding-top:40px;padding-bottom:24px}.fm .hero.solo .wrap{grid-template-columns:1fr}.fm .hero small{color:var(--ink2);font-size:16px}.fm .hero h1{font-size:clamp(32px,5vw,52px);margin:8px 0 14px}.fm .facts{list-style:none;padding:0;margin:20px 0 0;display:flex;flex-wrap:wrap;gap:10px}.fm .facts li{background:var(--card);border:2px solid var(--line);border-radius:14px;padding:8px 16px;font-size:18px}.fm .facts b{display:block;font-size:14px;color:var(--ink2)}.fm .pic img{border-radius:24px;aspect-ratio:1/1;object-fit:cover}.fm section{padding:28px 0}.fm h2{font-size:clamp(26px,3.4vw,34px);margin-bottom:10px}.fm p{margin:0 0 12px}.fm .links{display:flex;flex-wrap:wrap;gap:8px 18px;margin:-4px 0 14px;font-size:17px}.fm .cards{list-style:none;padding:0;margin:0 0 14px;display:grid;grid-template-columns:repeat(2,1fr);gap:16px}.fm .card{background:var(--card);border-radius:18px;padding:20px 22px;border-top:8px solid var(--c)}.fm .card .no{font-size:14px;color:var(--c);font-weight:700}.fm .card h3{font-size:24px;margin:4px 0 8px}.fm .card p{margin:0;font-size:17px}.fm .note{background:var(--card);border:2px dashed var(--line);border-radius:14px;padding:14px 18px;margin:8px 0 14px}.fm .note.warn{border-color:#b83a4b}.fm ul.list,.fm ol.list{margin:0 0 14px;padding-left:1.4em}.fm .tbl{overflow-x:auto;margin:0 0 14px}.fm table{border-collapse:collapse;width:100%;background:var(--card);border-radius:14px;font-size:17px}.fm th,.fm td{text-align:left;padding:10px 14px;border-bottom:1px solid #e3dcc4;vertical-align:top}.fm th{color:var(--gd)}.fm figure{margin:0 0 14px}.fm figure img{border-radius:18px}.fm figcaption{color:var(--ink2);font-size:16px;margin-top:6px}.fm .btn{display:inline-flex;align-items:center;min-height:48px;padding:8px 24px;border-radius:999px;background:var(--g);color:#fff;font-weight:700;text-decoration:none;margin:0 10px 14px 0}.fm .fnav{background:var(--card);border-bottom:2px solid #e3dcc4}.fm .fnav .wrap{display:flex;gap:4px 18px;flex-wrap:wrap;padding-top:10px;padding-bottom:10px;font-size:17px}.fm .fnav a{color:var(--gd);text-decoration:none;padding:4px 0}.fm .fnav a[aria-current]{font-weight:700;border-bottom:3px solid var(--au)}@media (max-width:760px){.fm .hero .wrap{grid-template-columns:1fr}.fm .pic{max-width:320px}.fm .cards{grid-template-columns:1fr}}</style>"""

NOF = ' rel="nofollow noopener"'
CUR = ' aria-current="page"'
e = lambda s: html.escape(str(s or ""), quote=True)


def safe_url(u, rel):
    u = str(u or "")
    if u.startswith("https://") and not re.search(r"[\s<>\"'`]", u):
        return u
    if u.startswith("/") and not u.startswith("//") and ".." not in u and re.match(r"^/[A-Za-z0-9\-._~/#?=&%]*$", u):
        # 站內路徑轉成相對路徑，check.py 才驗得到斷鏈；查詢字串與錨點先拆開（氖哥審程式第 2 點）
        path, tail = local_target(u)
        return rel + path + tail
    raise ValueError(f"網址不合規格：{u}")


def local_target(u):
    """/meetings、/meetings/、/meetings/?a=1#x → ("meetings/index.html", "?a=1#x")"""
    m = re.match(r"^/([^?#]*)(.*)$", u)
    path, tail = m.group(1), m.group(2)
    if path == "" or path.endswith("/"):
        path += "index.html"
    elif not os.path.splitext(path)[1]:
        path += "/index.html"
    return path, tail


def img_src(src, rel):
    s = str(src or "")
    if s.startswith("/assets/img/") and ".." not in s:
        return rel + s[1:], os.path.join(ROOT, s[1:])
    m = re.match(r"^forum/([a-z0-9]{12,40})\.jpg$", s)
    if m:  # 活動看板上傳的圖：sync_hub.py 已下載轉成 assets/img/forum/hub/<名>.webp
        p = f"assets/img/forum/hub/{m.group(1)}.webp"
        return rel + p, os.path.join(ROOT, p)
    raise ValueError(f"圖片不合規格：{s}")


def img_tag(src, alt, rel, cls=""):
    url, path = img_src(src, rel)
    size = ""
    try:
        from PIL import Image
        with Image.open(path) as im:
            size = f' width="{im.size[0]}" height="{im.size[1]}"'
    except Exception:
        pass
    return f'<img src="{e(url)}" alt="{e(alt)}"{size} loading="lazy"{cls}>'


def render_blocks(blocks, rel):
    out, i, sec_open, hid = [], 0, False, 0
    def close():
        nonlocal sec_open
        if sec_open:
            out.append("</div></section>")
            sec_open = False
    def ensure():
        nonlocal sec_open
        if not sec_open:
            out.append('<section><div class="wrap">')
            sec_open = True
    while i < len(blocks):
        b = blocks[i]; t = b.get("type")
        if t == "hero":
            close()
            facts = ""
            if i + 1 < len(blocks) and blocks[i + 1].get("type") == "facts":
                i += 1
                facts = '<ul class="facts">' + "".join(f"<li><b>{e(x.get('label'))}</b>{e(x.get('value'))}</li>" for x in blocks[i].get("items", [])) + "</ul>"
            pic = ""
            if b.get("image"):
                pic = '<div class="pic">' + img_tag(b["image"].get("src"), b["image"].get("alt"), rel).replace(' loading="lazy"', "") + "</div>"
            out.append(f'<div class="hero{"" if pic else " solo"}"><div class="wrap"><div>'
                       + (f"<small>{e(b.get('kicker'))}</small>" if b.get("kicker") else "")
                       + f"<h1>{e(b.get('title'))}</h1>"
                       + (f"<p>{e(b.get('subtitle'))}</p>" if b.get("subtitle") else "")
                       + facts + "</div>" + pic + "</div></div>")
        elif t == "heading":
            close(); hid += 1
            out.append(f'<section aria-labelledby="fh{hid}"><div class="wrap"><h2 id="fh{hid}">{e(b.get("text"))}</h2>')
            sec_open = True
        else:
            ensure()
            if t == "facts":
                out.append('<ul class="facts">' + "".join(f"<li><b>{e(x.get('label'))}</b>{e(x.get('value'))}</li>" for x in b.get("items", [])) + "</ul>")
            elif t == "paragraph":
                paras = [p for p in str(b.get("text") or "").split("\n") if p.strip()]
                out.append("".join(f"<p>{e(p)}</p>" for p in paras))
                if b.get("links"):
                    out.append('<p class="links">' + "".join(f'<a href="{e(safe_url(l.get("url"), rel))}"{NOF if str(l.get("url")).startswith("https://") else ""}>{e(l.get("text"))}</a>' for l in b["links"]) + "</p>")
            elif t == "cards":
                out.append('<ul class="cards">' + "".join(
                    f'<li class="card" style="--c:{COLORS[k % len(COLORS)]}">' + (f'<span class="no">{e(c.get("tag"))}</span>' if c.get("tag") else "")
                    + f'<h3>{e(c.get("title"))}</h3>' + (f'<p>{e(c.get("text"))}</p>' if c.get("text") else "") + "</li>"
                    for k, c in enumerate(b.get("items", []))) + "</ul>")
            elif t == "list":
                tag = "ol" if b.get("ordered") else "ul"
                out.append(f'<{tag} class="list">' + "".join(f"<li>{e(x)}</li>" for x in b.get("items", [])) + f"</{tag}>")
            elif t == "table":
                out.append('<div class="tbl"><table><thead><tr>' + "".join(f"<th>{e(c)}</th>" for c in b.get("columns", [])) + "</tr></thead><tbody>"
                           + "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in b.get("rows", [])) + "</tbody></table></div>")
            elif t == "image":
                out.append("<figure>" + img_tag(b.get("src"), b.get("alt"), rel) + (f"<figcaption>{e(b.get('caption'))}</figcaption>" if b.get("caption") else "") + "</figure>")
            elif t == "button":
                u = str(b.get("url"))
                out.append(f'<a class="btn" href="{e(safe_url(u, rel))}"{NOF if u.startswith("https://") else ""}>{e(b.get("text"))}</a>')
            elif t == "note":
                out.append(f'<p class="note{" warn" if b.get("tone") == "warn" else ""}">{e(b.get("text"))}</p>')
            else:
                raise ValueError(f"不認得的積木：{t}")
        i += 1
    close()
    return "\n".join(out)


ZONES = os.path.join(ROOT, "_build", "data", "zones.json")
ZONE_RE = re.compile(r"^[a-z][a-z0-9-]{1,29}$")
SKIP_DIRS = {"_build", "assets", "en", "api", "profiles", "meetings", "services", ".git"}


def member_zone(rel):
    """社友協作區掛載點（未登入是 hidden，什麼都看不到）。forum/index.html 手寫版也放同一段。"""
    return f'<section id="member-zone" aria-label="社友協作區" hidden></section><script src="{rel}assets/js/member-zone.js" defer></script>\n'


def page_path(zid, slug):
    return os.path.join(ROOT, zid, "index.html") if slug == "index" else os.path.join(ROOT, zid, slug, "index.html")


def zone_dir_ok(zid):
    """專區代號不能蓋掉官網手寫的頁：資料夾不存在、或首頁是這支產的、或是 forum（原本手寫頁就是要換掉）。"""
    if not ZONE_RE.match(zid) or zid in SKIP_DIRS:
        return False
    idx = os.path.join(ROOT, zid, "index.html")
    if zid == "forum" or not os.path.exists(os.path.join(ROOT, zid)):
        return True
    if not os.path.exists(idx):
        return False
    with open(idx, encoding="utf-8") as f:
        return "<!--FORUM:GENERATED" in f.read()


def load():
    """回傳 [{id, label, pages}]；新格式 zones.json，沒有就讀舊的 forum.json（只有論壇）。都沒有回 None。"""
    if os.path.exists(ZONES):
        with open(ZONES, encoding="utf-8") as f:
            d = json.load(f)
        zs = d.get("zones", [])
    elif os.path.exists(DATA):
        with open(DATA, encoding="utf-8") as f:
            zs = [{"id": "forum", "label": "2027 扶輪影響力論壇", "pages": json.load(f).get("pages", [])}]
    else:
        return None
    out = []
    for z in zs:
        zid = str(z.get("id", ""))
        if not ZONE_RE.match(zid):
            continue
        pages = [p for p in z.get("pages", []) if SLUG_RE.match(str(p.get("slug", "")))]
        out.append({"id": zid, "label": str(z.get("label") or zid), "pages": pages})
    return out


def generate(preview=False):
    """產生所有活動專區的頁。回傳產了幾頁。沒有資料時什麼都不動（手寫的 forum/index.html 保留）。"""
    zones = load()
    if zones is None:
        return 0
    with open(SHELL, encoding="utf-8") as f:
        shell = f.read()
    keep, n = set(), 0
    for z in zones:
        zid, label = z["id"], re.sub(r"[<>\"'`{}\\\x00-\x1f]", "", z["label"]).strip() or z["id"]
        live = [p for p in z["pages"] if p.get("published") or preview]
        live.sort(key=lambda p: (0 if p["slug"] == "index" else 1, p.get("order", 0), p["slug"]))
        if not any(p["slug"] == "index" for p in live):
            continue   # 首頁沒上線：這區不出現（forum 保留手寫頁）
        if not zone_dir_ok(zid):
            print(f"::warning::專區 {zid} 的網址撞到官網既有的頁，跳過")
            continue
        for p in live:
            slug = p["slug"]
            rel = "../" if slug == "index" else "../../"
            nav = ""
            if len(live) > 1:
                nav = f'<nav class="fnav" aria-label="{e(label)} 分頁"><div class="wrap">' + "".join(
                    f'<a href="{rel}{zid}/{"" if q["slug"] == "index" else q["slug"] + "/"}index.html"{CUR if q is p else ""}>{e(q.get("navLabel") or q.get("title"))}</a>'
                    for q in live) + "</div></nav>"
            # 社友協作區（第 1 段示範）：只放空的掛載點與腳本，登入後才由腳本向 /api/me 抓，協作內容不進靜態 HTML
            mz = member_zone(rel) if zid == "forum" else ""
            main = f'<main class="fm" id="top-fm">\n{MARK}\n{nav}\n{render_blocks(p.get("blocks", []), rel)}\n{mz}</main>'
            title = re.sub(r"[<>\"'`{}\\\x00-\x1f]", "", str(p.get("title") or "")).strip() or label
            if slug != "index" and label not in title:
                title += "｜" + label
            # 一次替換：使用者文字填進去之後不會再被當成佔位符（氖哥審程式第 1 點）
            vals = {"TITLE": e(title + " — 台北永續影響力扶輪社"), "DESC": e(re.sub(r"[<>\"'`{}\\\x00-\x1f]", "", str(p.get("description") or "")).strip() or title), "MAIN": main, "CSS": CSS}
            base = shell.replace('href="../assets/css/common.css', f'href="{rel}assets/css/common.css')
            doc = re.sub(r"\{\{(TITLE|DESC|MAIN|CSS)\}\}", lambda m: vals[m.group(1)], base)
            path = page_path(zid, slug)
            if os.path.exists(path) and not (zid == "forum" and slug == "index"):
                with open(path, encoding="utf-8") as f:
                    if "<!--FORUM:GENERATED" not in f.read():
                        print(f"::warning::{zid}/{slug} 是官網手寫的頁，不覆寫")
                        continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(doc)
            keep.add(os.path.abspath(path))
            n += 1
    # 清掉下架、刪掉、或整區撤掉的舊產出頁（只刪有 GENERATED 標記的，手寫頁不動）
    for top in os.listdir(ROOT):
        d = os.path.join(ROOT, top)
        if top in SKIP_DIRS or not os.path.isdir(d):
            continue
        for dirpath, _, files in os.walk(d, topdown=False):
            for fn in files:
                fp = os.path.abspath(os.path.join(dirpath, fn))
                # 論壇首頁是主選單入口：就算這次沒資料也不刪（氖哥審程式第 5 點），保留最後一版
                if fn == "index.html" and fp not in keep and fp != os.path.abspath(os.path.join(ROOT, "forum", "index.html")):
                    with open(fp, encoding="utf-8") as f:
                        if "<!--FORUM:GENERATED" in f.read():
                            os.remove(fp)
            try:
                os.rmdir(dirpath)
            except OSError:
                pass
    return n


if __name__ == "__main__":
    print(f"活動專區頁：{generate(os.environ.get('FORUM_PREVIEW') == '1')} 頁")
