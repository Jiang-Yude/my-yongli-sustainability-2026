# -*- coding: utf-8 -*-
"""
個人頁「近況」區塊渲染器（2026-12-02）。

資料：_build/data/profile_updates.json
  { "profiles": { "<slug，例如 10-albee-chang>": { "updates": [ {"date": "YYYY-MM-DD",
        "text": {"zh": "...", "en": "..."}, "link": "https://..."} ] } } }
社友在活動看板後台「我的個人頁」寫近況，經 _build/sync_hub.py 寫進這份 JSON；
build.py 把它渲染到每個個人頁 hero 後面的 PROFILE-UPDATES 標記區。

安全：所有文字一律當純文字跳脫，只把換行轉 <br>；連結只收 http(s)。
沒有近況時標記區是空的，頁面跟原本一模一樣。
"""
import html as _html
import json
import os
import re

DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "profile_updates.json")
MARK = ("<!--PROFILE-UPDATES:START-->", "<!--PROFILE-UPDATES:END-->")
MAX_ITEMS = 5


def load_data():
    if not os.path.exists(DATA_PATH):
        return {"profiles": {}}
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


def _t(s):
    return _html.escape(str(s or ""), quote=False).replace("\r\n", "\n").replace("\n", "<br>")


def _lv(v, lang):
    if isinstance(v, dict):
        x = v.get(lang) or ""
        return x if x or lang != "en" else (v.get("zh") or "")
    return v or ""


def render(slug, lang, data):
    prof = (data.get("profiles") or {}).get(slug) or {}
    ups = [u for u in (prof.get("updates") or []) if _lv(u.get("text"), lang).strip()]
    ups.sort(key=lambda u: u.get("date") or "", reverse=True)
    ups = ups[:MAX_ITEMS]
    if not ups:
        return ""
    h2 = "近況" if lang == "zh" else "Latest"
    more = "看更多" if lang == "zh" else "More"
    items = []
    for u in ups:
        link = str(u.get("link") or "")
        a = ""
        if re.match(r"^https?://[^\s\"'<>]+$", link):
            a = f' <a href="{_html.escape(link, quote=True)}" target="_blank" rel="noopener noreferrer">{more} →</a>'
        date = re.sub(r"[^0-9-]", "", str(u.get("date") or ""))[:10].replace("-", ".")
        items.append(
            f'<li><span class="mt-date">{date}</span> {_t(_lv(u.get("text"), lang))}{a}</li>'
        )
    return (
        f' <section class="profile-section profile-updates"> <div class="container"> <h2>{h2}</h2> '
        f'<ul class="profile-updates-list">{"".join(items)}</ul> </div> </section>'
    )


def slug_of(rel_path):
    m = re.search(r"profiles/([^/]+)\.html$", rel_path.replace(os.sep, "/"))
    return m.group(1) if m else None


def apply(page_html, rel_path, lang, data=None):
    """有標記就換內容；個人頁還沒有標記就在 hero 後面插入一組（只插一次）。"""
    slug = slug_of(rel_path)
    if not slug:
        return page_html
    data = data if data is not None else load_data()
    a, b = MARK
    if a not in page_html:
        i = page_html.find('class="profile-hero"')
        if i < 0:
            return page_html
        j = page_html.find("</section>", i)
        if j < 0:
            return page_html
        j += len("</section>")
        page_html = page_html[:j] + a + b + page_html[j:]
    s, e = page_html.find(a), page_html.find(b)
    if s < 0 or e < s or page_html.count(a) != 1 or page_html.count(b) != 1:
        raise SystemExit(f"{rel_path} 的 PROFILE-UPDATES 標記壞了，先手動修好")
    return page_html[: s + len(a)] + render(slug, lang, data) + page_html[e:]
