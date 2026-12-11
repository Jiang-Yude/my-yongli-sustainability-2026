# -*- coding: utf-8 -*-
"""
例會與活動渲染器：從 _build/data/meetings.json 產生 meetings/index.html（中英）的
年度區塊、卡片牆、頁首統計數字與 JSON-LD 清單。被 build.py 呼叫。

資料驅動化第二階段（2026-12-02）：例會、活動只改 meetings.json，
或由活動看板後台（rotary-events-hub）「上官網」經 _build/sync_hub.py 合併進來。
不要手改 HTML 的 MEETINGS 標記區，下次 build 會被蓋掉。

卡片欄位（每個文字欄位都是 {"zh":..,"en":..}，en 空白時英文頁用中文）：
  id        唯一代號；遷移來的是 m-<日期>-<序>，後台來的是 hub-<活動 id>
  year      所屬年度區塊 id，例如 "2025-26"（扶輪年度 7 月起算）
  no        例會次數（可無）
  big       大卡
  cat       meeting / club / service / region
  date      ISO 日期 YYYY-MM-DD；dateLabel 可覆寫顯示字（預設自動加星期）
  dataTitle data-title 與照片替代文字
  thumb     {"kind":"gallery","more":N} 或 {"kind":"link","href":..,"src":..,"w":..,"h":..,"alt":{..},"style":..}
  gallery   [[檔名, 寬, 高], ...]（../assets/img/meetings/<檔名>-s.webp）
  h3        標題（可含連結 HTML，只有遷移與 owner 用）
  topicType 例如「實體例會」「線上例會」「活動紀錄」
  topic     主題、講者
  ld        要不要進 JSON-LD；ldName、ldDesc、ldImage 可覆寫
  source    "site"（官網原有）或 "hub"（後台上架）
  reg       （後台卡才有）活動看板的活動頁網址，卡片下方顯示「報名出席」按鈕
"""
import datetime
import html as _html
import json
import os
import re

DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "meetings.json")

MARK = ("<!--MEETINGS:START-->", "<!--MEETINGS:END-->")
LD_MARK = ("<!--MEETINGS-LD:START-->", "<!--MEETINGS-LD:END-->")

CAT_LABEL = {
    "meeting": {"zh": "例會", "en": "Meeting"},
    "club": {"zh": "社務大事", "en": "Club Milestone"},
    "service": {"zh": "服務活動", "en": "Service"},
    "region": {"zh": "地區活動", "en": "District Event"},
}
WEEK = {"zh": "一二三四五六日", "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]}
BASE = "https://rctsi.3481.org"


def load_data():
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


def lv(value, lang):
    if isinstance(value, dict):
        v = value.get(lang)
        if v in (None, "") and lang == "en":
            v = value.get("zh")
        return v if v is not None else ""
    return value if value is not None else ""


def esc(s):
    """雙引號屬性值：轉 & < > "，單引號保留（跟手寫頁一致）。"""
    return _html.escape(str(s), quote=False).replace('"', "&quot;")


def esct(s):
    """文字節點只轉 & < >，引號保留原樣（跟手寫頁一致）。"""
    return _html.escape(str(s), quote=False)


def date_label(card, lang):
    if card.get("dateLabel"):
        return lv(card["dateLabel"], lang)
    d = datetime.date.fromisoformat(card["date"])
    if lang == "zh":
        return f"{d:%Y.%m.%d}（{WEEK['zh'][d.weekday()]}）"
    return f"{d:%Y.%m.%d} ({WEEK['en'][d.weekday()]})"


def cat_label(card, lang):
    if card.get("catLabel"):
        return lv(card["catLabel"], lang)
    return CAT_LABEL[card["cat"]][lang]


def render_card(card, lang):
    data_title = lv(card["dataTitle"], lang)
    dl = date_label(card, lang)
    attrs = []
    if card.get("no") is not None and card.get("noFirst", True):
        attrs.append(f'data-no="{card["no"]}"')
    cls = "mt-card mt-big" if card.get("big") else "mt-card"
    attrs.append(f'class="{cls}"')
    if card.get("no") is not None and not card.get("noFirst", True):
        attrs.append(f'data-no="{card["no"]}"')
    attrs.append(f'data-cat="{card["cat"]}"')
    if card.get("gallery"):
        g = json.dumps(card["gallery"], ensure_ascii=False)
        # 單引號屬性：照片代號只會是英數、-、/（sync_hub 產生），這裡再擋一次，有怪字元就停
        if "'" in g or "<" in g or "&" in g:
            raise SystemExit(f"照片清單有不允許的字元：{card.get('id')}")
        attrs.append(f"data-gallery='{g}'")
    attrs.append(f'data-title="{esc(data_title)}"')
    attrs.append(f'data-date="{esc(dl)}"')
    out = [f'<article {" ".join(attrs)}>\n']

    th = card.get("thumb") or {}
    if th.get("kind") == "link":
        style = f' style="{th["style"]}"' if th.get("style") else ""
        img_style = f' style="{th["imgStyle"]}"' if th.get("imgStyle") else ""
        href = th.get("hrefEn") if lang == "en" and th.get("hrefEn") else th["href"]
        src = th.get("srcEn") if lang == "en" and th.get("srcEn") else th["src"]
        out.append(
            f'<a class="mt-thumb-link" href="{esc(href)}"{style}>'
            f'<img src="{esc(src)}" width="{th["w"]}" height="{th["h"]}" loading="lazy" '
            f'alt="{esc(lv(th["alt"], lang))}"{img_style}></a>\n'
        )
    elif card.get("gallery"):
        first = card["gallery"][0]
        more = len(card["gallery"]) - 1
        aria = (f"看 {data_title} 的照片" if lang == "zh" else lv(card.get("aria", {"en": f"View photos of {data_title}"}), lang))
        if card.get("aria"):
            aria = lv(card["aria"], lang)
        if lang == "en":
            src = th.get("srcEn") or f"../../assets/img/meetings/{first[0]}-s.webp"
        else:
            src = th.get("src") or f"../assets/img/meetings/{first[0]}-s.webp"
        out.append(
            f'<button class="mt-photo" type="button" aria-label="{esc(aria)}">'
            f'<img src="{esc(src)}" width="{first[1]}" height="{first[2]}" loading="lazy" alt="{esc(data_title)}">'
            + (f'<span class="mt-more">+{more}</span>' if more > 0 else "")
            + "</button>\n"
        )

    out.append(
        f'<div class="mt-body"><div class="mt-meta"><span class="mt-date">{esct(dl)}</span>'
        f'<span class="mt-cat mt-cat-{card["cat"]}">{esct(cat_label(card, lang))}</span></div>\n'
    )
    h3 = lv(card["h3"], lang) if card.get("h3Html") else esct(lv(card["h3"], lang))
    out.append(f"<h3>{h3}</h3>")
    topic = lv(card.get("topic"), lang)
    if topic:
        ttype = lv(card.get("topicType"), lang)
        tt = f'<span class="mt-type">{esct(ttype)}</span>' if ttype else ""
        body = topic if card.get("topicHtml") else esct(topic)
        out.append(f'<p class="mt-topic">{tt}{body}</p>')
    # 後台上架的活動卡有自己的活動頁（報名、接龍），2026-12-11 江江要官網也能直接按
    reg = card.get("reg")
    if reg:
        if not str(reg).startswith("https://rotary-hub-v7n2x8.pages.dev/e/ev-"):
            raise SystemExit(f"報名連結不對：{card.get('id')}")
        label = "＋1 報名出席・看接龍" if lang == "zh" else "Event page & RSVP"
        out.append(f'<a class="mt-reg" href="{esc(reg)}" target="_blank" rel="noopener">{label}</a>')
    out.append("</div></article>")
    return "".join(out)


def effective(card):
    """套上後台的覆寫（只有最高管理員能設）：hidden 就不出現；標題、主題改成純文字。"""
    ov = card.get("override") or {}
    if not ov:
        return card
    if ov.get("hidden"):
        return None
    c = dict(card)
    t = ov.get("title") or {}
    if t.get("zh"):
        c["h3"] = {"zh": t["zh"], "en": t.get("en") or ""}
        c["h3Html"] = False
        c["ldName"] = c["h3"]
        c["dataTitle"] = c["h3"]
    tp = ov.get("topic") or {}
    if tp.get("zh"):
        c["topic"] = {"zh": tp["zh"], "en": tp.get("en") or ""}
        c["topicHtml"] = False
        c["ldDesc"] = c["topic"]
    return c


def visible_cards(data):
    return [c for c in (effective(x) for x in data["cards"]) if c]


def render_years(data, lang):
    parts = []
    allc = visible_cards(data)
    for y in data["years"]:
        cards = [c for c in allc if c["year"] == y["id"]]
        cards.sort(key=lambda c: (c["date"], c.get("order", 0)), reverse=True)
        photos = sum(len(c.get("gallery") or []) for c in cards)
        unit = ("場例會與活動", "張照片與海報") if lang == "zh" else ("meetings and activities", "photos and posters")
        parts.append(
            f'<section class="profile-section mt-year" id="y{y["id"]}" data-year="{y["id"]}"> <div class="container">\n'
            f'<h2>{esct(lv(y["title"], lang))}</h2> <p class="mt-year-intro">{esct(lv(y["intro"], lang))}</p>\n'
            f'<div class="mt-year-stats"><span><b data-stat="year-records">{len(cards)}</b> {unit[0]}</span>'
            f'<span><b data-stat="year-photos">{photos}</b> {unit[1]}</span></div>\n'
            f'<div class="mt-wall">'
            + "".join(render_card(c, lang) for c in cards)
            + "</div>\n</div> </section>"
        )
    return "\n\n".join(parts)


def ld_item(card, lang, pos):
    name = lv(card.get("ldName") or card["h3"], lang)
    name = re.sub(r"<[^>]+>", "", name)
    online = card["ldOnline"] if "ldOnline" in card else ("線上" in lv(card.get("topicType"), "zh"))
    ev = {
        "@type": "Event",
        "name": name,
        "startDate": card["date"],
        "eventAttendanceMode": "https://schema.org/" + ("OnlineEventAttendanceMode" if online else "OfflineEventAttendanceMode"),
        "eventStatus": "https://schema.org/EventScheduled",
        "organizer": {
            "@type": "Organization",
            "name": "Rotary Club of Taipei Sustainable Impact",
            "alternateName": "台北永續影響力扶輪社",
            "url": BASE + "/",
        },
    }
    img = card.get("ldImage")
    if not img and card.get("gallery"):
        img = f"{BASE}/assets/img/meetings/{card['gallery'][0][0]}.webp"
    if img:
        ev["image"] = img
    desc = card.get("ldDesc")
    desc = lv(desc, lang) if desc else re.sub(r"<[^>]+>", "", lv(card.get("topic"), lang))
    if desc:
        ev["description"] = desc
    return {"@type": "ListItem", "position": pos, "item": ev}


def render_ld(data, lang):
    cards = [c for c in visible_cards(data) if c.get("ld", True)]
    cards.sort(key=lambda c: (c["date"], c.get("order", 0)))
    items = [ld_item(c, lang, i + 1) for i, c in enumerate(cards)]
    obj = {
        "@context": "https://schema.org",
        "@graph": [{
            "@type": "ItemList",
            "name": lv(data["ldName"], lang),
            "numberOfItems": len(items),
            "itemListElement": items,
        }],
    }
    # </ 跳脫，免得內容裡有 </script> 把區塊提早關掉（氖哥審第 2 點）
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + "</script>"


def hero_stats(data):
    cards = visible_cards(data)
    nos = [c["no"] for c in cards if c.get("no") is not None]
    if not cards:
        return {"meetings": 0, "records": 0, "photos": 0, "upto-zh": "", "upto-en": ""}
    last = max(c["date"] for c in cards)
    y, m = int(last[:4]), int(last[5:7])
    months = ["January", "February", "March", "April", "May", "June", "July", "August",
              "September", "October", "November", "December"]
    return {
        "meetings": max(nos) if nos else 0,
        "records": len(cards),
        "photos": sum(len(c.get("gallery") or []) for c in cards),
        "upto-zh": f"至 {y} 年 {m} 月",
        "upto-en": f"through {months[m - 1]} {y}",
    }


def replace_between(text, mark, new):
    a, b = mark
    i, j = text.find(a), text.find(b)
    if i < 0 or j < 0:
        raise SystemExit(f"找不到標記 {a}")
    return text[: i + len(a)] + new + text[j:]


def apply(text, lang, data=None):
    data = data or load_data()
    text = replace_between(text, MARK, render_years(data, lang))
    text = replace_between(text, LD_MARK, render_ld(data, lang))
    for k, v in hero_stats(data).items():
        text = re.sub(rf'(data-stat="{re.escape(k)}">)[^<]*', lambda m: m.group(1) + str(v), text)
    return text
