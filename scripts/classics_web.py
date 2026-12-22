#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""고서 단일 언어 판본 웹 페이지(판매·읽기·듣기) — 2026-12-22 대표 지시.

  · 기본 언어 = en  (`<html lang="en" data-nh-lang-default="en">`)
  · 접속자 브라우저 언어(navigator.language) · 주소 `?lang=ko|ja|es|zh|de|fr` 로 화면 UI 자동 전환
  · 본문 발췌(reader)와 음성은 **같은 판본 언어로만** 재생 (1:1) — 다른 언어 음성으로 읽지 않는다
  · 판매처는 이 판본 언어에 맞는 채널만 표시 (검증 안 된 채널은 live 로 적지 않는다)
"""
from __future__ import annotations

import html
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = "https://wewinjps.github.io/nighthawk-command"

LANGS = [
    {"code": "ko", "hreflang": "ko", "og": "ko_KR"},
    {"code": "en", "hreflang": "en", "og": "en_US"},
    {"code": "ja", "hreflang": "ja", "og": "ja_JP"},
    {"code": "es", "hreflang": "es", "og": "es_ES"},
    {"code": "zh", "hreflang": "zh-Hans", "og": "zh_CN"},
    {"code": "de", "hreflang": "de", "og": "de_DE"},
    {"code": "fr", "hreflang": "fr", "og": "fr_FR"},
]
LANG_NATIVE = {"en": "English", "ko": "한국어", "ja": "日本語", "es": "Español",
               "zh": "中文", "de": "Deutsch", "fr": "Français"}
STATUS_KEY = {"live": "cx_market_live", "ready": "cx_market_ready", "under_review": "cx_market_under_review",
              "needs_review": "cx_market_needs_review", "pending_account": "cx_market_pending"}


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def _hreflang(page_url: str, default_lang: str = "en") -> str:
    rows = []
    for l in LANGS:
        href = page_url if l["code"] == default_lang else "%s?lang=%s" % (page_url, l["code"])
        rows.append('<link rel="alternate" hreflang="%s" href="%s">' % (l["hreflang"], esc(href)))
    rows.append('<link rel="alternate" hreflang="x-default" href="%s">' % esc(page_url))
    return "\n".join(rows)


def _og_locales(default_lang: str = "en") -> str:
    cur = next((l["og"] for l in LANGS if l["code"] == default_lang), "en_US")
    out = ['<meta property="og:locale" content="%s">' % cur]
    for l in LANGS:
        if l["og"] != cur:
            out.append('<meta property="og:locale:alternate" content="%s">' % l["og"])
    return "\n".join(out)


def sample_text(book: dict) -> dict:
    """본문 맛보기 — 판본 언어 본문에서 고른 짧은 단일 언어 발췌."""
    chs = book.get("CHAPTERS") or []
    if not chs:
        return {"title": book.get("TITLE", ""), "paragraphs": [book.get("SUB", "")]}
    c0 = chs[0]
    paras = []
    for p in (c0.get("body") or [])[:2]:
        s = str(p).strip()
        if s:
            paras.append(s if len(s) <= 1100 else s[:1080].rsplit(" ", 1)[0] + " …")
    note = (c0.get("note") or [])
    if note:
        s = str(note[0]).strip()
        paras.append(s if len(s) <= 700 else s[:680].rsplit(" ", 1)[0] + " …")
    return {"title": str(c0.get("title", "")), "paragraphs": paras}


def build_page(*, slug: str, book: dict, man: dict, pages: int | None, audio_meta: dict | None,
               distribution: dict, lang: str = "en") -> str:
    """shop/<slug>.html — 기본 언어 en, 자동 언어 전환 + 같은 언어 음성 재생."""
    page_url = "%s/shop/%s.html" % (SITE, slug)
    title_main = man.get("title_en") or book.get("TITLE", "")
    sub = book.get("SUB", "")
    meta_title = man.get("meta_title") or ("%s — %s | MoneyArchiveLab" % (title_main, sub))
    meta_desc = man.get("meta_desc") or book.get("SUB", "")
    author = man.get("author_en") or book.get("AUTHOR", "")
    price_label = man.get("price_label", "$9")
    lang_native = LANG_NATIVE.get(lang, lang)

    # 상품 문구 — 7개 언어. 기본(en)은 원문 그대로, 나머지는 manifest.i18n (없으면 en 폴백)
    text_map = {"en": {"title": title_main, "pain": man.get("pain", ""),
                       "outcomes": man.get("outcomes", []), "value": man.get("value", "")}}
    for code, row in (man.get("i18n") or {}).items():
        if code in ("en",):
            continue
        if isinstance(row, dict):
            text_map[code] = {"title": row.get("title", ""), "pain": row.get("pain", ""),
                              "outcomes": row.get("outcomes", []), "value": row.get("value", "")}

    # 음성 — 이 판본 언어의 MP3 만 넣는다(다른 언어 트랙을 섞지 않는다)
    am = audio_meta or {}
    tracks = []
    if am and (am.get("lang") == lang):
        for t in am.get("tracks") or []:
            tracks.append({"idx": t.get("idx"), "title": t.get("title"), "web": t.get("web"),
                           "duration_s": t.get("duration_s")})
    editions = {lang: {"lang": lang, "speechLang": {}, "audioBase": "../assets/audio/%s/%s/" % (slug, lang),
                       "tracks": tracks, "duration_s": am.get("duration_s") if am else 0,
                       "voice": am.get("voice") if am else None, "text": sample_text(book)}}
    speech_map = {"en": "en-US", "ko": "ko-KR", "ja": "ja-JP", "es": "es-ES", "zh": "zh-CN",
                  "de": "de-DE", "fr": "fr-FR"}

    # 판매처 — 이 판본 언어(edition lang)의 채널만. 상태 문구는 화면 언어로 번역된다.
    rows = []
    for r in (distribution.get("matrix") or {}).get(lang) or []:
        cid = r.get("channel")
        ch = (distribution.get("channels") or {}).get(cid) or {}
        status = r.get("status") or ch.get("status") or ""
        fmt = r.get("format_support") or ch.get("format_support") or ""
        name = ch.get("name") or cid
        url = ch.get("url") or ""
        is_live = status == "live"
        st_key = STATUS_KEY.get(status, "cx_market_pending")
        link_open = ('<a href="%s" target="_blank" rel="noopener">' % esc(url)) if (is_live and url) else ""
        link_close = "</a>" if link_open else ""
        rows.append(
            '<li class="mkt" data-channel="%s" data-format="%s" data-status="%s">%s<b>%s</b>%s'
            ' <span class="badge st-%s" data-i18n="%s"></span> <span class="fmt">%s</span></li>'
            % (esc(cid), esc(fmt), esc(status), link_open, esc(name), link_close,
               esc(status), st_key, esc(fmt.replace("_", " "))))
    markets_html = "\n".join(rows) or '<li class="mkt">—</li>'

    # 같은 언어 오디오 정보
    track_n = len(tracks)
    dur_s = (am or {}).get("duration_s") or 0
    dur_text = _hms(dur_s)
    voice = (am or {}).get("voice") or "—"

    jsonld = {
        "@context": "https://schema.org", "@type": "Book",
        "name": title_main, "description": meta_desc, "url": page_url,
        "image": ["%s/assets/classics/%s/cover-1400x1980.jpg" % (SITE, slug)],
        "inLanguage": lang,
        "author": {"@type": "Person", "name": author},
        "publisher": {"@type": "Organization", "name": "MoneyArchiveLab"},
        "bookFormat": "https://schema.org/EBook",
        "numberOfPages": pages,
    }
    cover_url = "%s/assets/classics/%s/cover.jpg" % (SITE, slug)
    page_default = lang
    return f"""<!doctype html>
<html lang="{page_default}" data-nh-lang-default="{page_default}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(meta_title)}</title>
<meta name="description" content="{esc(meta_desc)}">
<link rel="canonical" href="{esc(page_url)}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta name="author" content="MoneyArchiveLab">
{_og_locales(lang)}
<meta property="og:type" content="book">
<meta property="og:title" content="{esc(meta_title)}">
<meta property="og:description" content="{esc(meta_desc)}">
<meta property="og:url" content="{esc(page_url)}">
<meta property="og:image" content="{esc(cover_url)}">
<meta name="twitter:card" content="summary_large_image">
{_hreflang(page_url, lang)}
<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>
<script src="../data/i18n-strings.js" defer></script>
<script src="../i18n-global.js" defer></script>
<script src="../classics-reader.js" defer></script>
<script>
window.NH_CLASSICS_TEXT = {json.dumps(text_map, ensure_ascii=False)};
window.NH_CLASSICS = {json.dumps({
    "slug": slug, "defaultLang": lang, "uiLang": "auto", "pages": pages,
    "editions": editions, "speechLang": speech_map,
    "markets": {"lang": lang, "channels": [{"channel": r.get("channel"), "status": r.get("status"),
                                              "format_support": r.get("format_support")}
                                             for r in ((distribution.get("matrix") or {}).get(lang) or [])]},
}, ensure_ascii=False)};
</script>
<style>
:root{{--ink:#12161c;--mut:#5b6470;--line:#e3e7ee;--acc:#8c6a3b;--acc2:#0f6b4f}}
*{{box-sizing:border-box}}
body{{margin:0;background:#f6f4ef;color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Apple SD Gothic Neo","Noto Sans KR",sans-serif}}
.wrap{{max-width:780px;margin:0 auto;padding:18px 16px 48px}}
a.brand{{display:inline-block;font-weight:900;color:var(--acc2);text-decoration:none;font-size:14px;margin-bottom:8px}}
nav.hub{{display:flex;gap:12px;flex-wrap:wrap;font-size:13px;margin-bottom:14px;padding-right:80px}}
nav.hub a{{color:var(--mut);text-decoration:none}}
.badge{{display:inline-block;font-size:11.5px;font-weight:800;border-radius:999px;padding:3px 9px;background:#f1e9da;color:#7a5a2e}}
h1{{font-size:clamp(26px,5.4vw,38px);line-height:1.15;margin:10px 0 8px;letter-spacing:-.02em;font-family:Georgia,"Times New Roman",serif}}
.lede{{color:var(--mut);font-size:15.5px;line-height:1.65;margin:0 0 16px}}
.card{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:16px;margin:14px 0}}
.card h2{{font-size:17px;margin:0 0 10px}}
.card ul{{margin:0;padding-left:18px;line-height:1.75;font-size:14.5px;color:#344054}}
.player{{background:#17130e;color:#f3ead9;border-radius:16px;padding:14px 14px 10px;margin:14px 0 4px}}
.player h2{{font-size:15px;margin:0 0 8px;color:#d9b77f}}
.player audio{{width:100%;margin:6px 0 8px}}
.trk{{display:flex;width:100%;gap:10px;align-items:center;background:#241c12;color:#f3ead9;border:1px solid #3a2e1d;border-radius:10px;padding:9px 11px;margin:6px 0;font-size:13.5px;text-align:left;cursor:pointer}}
.trk:hover,.trk.on{{background:#3a2e1d;border-color:#8c6a3b}}
.trk .tn{{color:#d9b77f;font-weight:800;min-width:24px}}
.trk .tt{{flex:1;font-weight:700}}
.trk .td{{color:#c9b799;font-size:12px;white-space:nowrap}}
.playnote{{font-size:12px;color:#c9b799;margin:4px 0 2px}}
button.speech{{display:inline-block;margin:8px 0 2px;background:#8c6a3b;color:#fff;border:0;border-radius:10px;padding:10px 14px;font-weight:800;font-size:14px;cursor:pointer}}
#reader{{font-family:Georgia,"Times New Roman",serif;font-size:17px;line-height:1.8;color:#1b1f24}}
#reader h3{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;font-size:15px;margin:6px 0 10px;color:var(--acc)}}
#reader p{{margin:0 0 12px}}
.mkt{{list-style:none;padding:9px 0;border-bottom:1px solid #f0efe9;font-size:14px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}}
.mkt a{{color:#0f6b4f;font-weight:800}}
ul.mkts{{list-style:none;margin:0;padding:0}}
.st-live{{background:#e3f4ea;color:#0f6b4f}}
.st-ready{{background:#e8effa;color:#1d4e89}}
.st-under_review,.st-needs_review{{background:#fdf1dc;color:#8a5a00}}
.st-pending_account{{background:#f1f1f1;color:#666}}
.fmt{{font-size:11px;color:#8b95a1}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th,td{{border-bottom:1px solid #eef1f5;padding:8px 4px;text-align:left;vertical-align:top}}
th{{color:var(--mut);font-weight:700;width:38%}}
.notice{{font-size:12.5px;color:var(--mut);line-height:1.65}}
.cover{{display:block;width:100%;max-width:360px;height:auto;border-radius:12px;margin:6px 0 16px;border:1px solid #e6e2d8}}
footer{{margin-top:24px;font-size:12px;color:var(--mut);line-height:1.7}}
footer a{{color:var(--acc2)}}
@media (max-width:820px){{body{{padding-bottom:20px}}}}
</style>
</head>
<body data-nh-page="classics" data-nh-title-key="cx_none" data-ko-title="{esc(meta_title)}">
<div class="wrap">
  <a class="brand" href="../shop.html" data-i18n="brand">MoneyArchiveLab</a>
  <nav class="hub">
    <a href="../shop.html" data-i18n="nav_shop">All products</a>
    <a href="../guides/index.html" data-i18n="nav_guides">Guides</a>
    <a href="../live-tools/index.html" data-i18n="nav_tools">Free calculators</a>
    <a href="../deals.html" data-i18n="nav_deals">Today's deals</a>
  </nav>
  <span class="badge" data-i18n="cx_edition_label">English Edition · single language, single volume</span>
  <h1 data-cx="title">{esc(title_main)}</h1>
  <p class="lede" data-cx="pain">{esc(man.get("pain", ""))}</p>
  <img class="cover" src="../assets/classics/{esc(slug)}/cover-1400x1980.jpg" width="1400" height="1980" alt="{esc(title_main)} cover" loading="eager" decoding="async">

  <div class="player" id="player">
    <h2 data-i18n="audio_title">Audiobook · play all</h2>
    <audio id="au" controls preload="none"></audio>
    <p class="playnote" id="nowplaying" data-i18n="audio_pick">Tap a track to play it right away.</p>
    <div id="tracks"></div>
    <p class="playnote" id="audionote"></p>
    <p class="playnote" id="audiofallback" hidden data-i18n="cx_no_audio_note"></p>
    <button type="button" class="speech" id="speechbtn" data-i18n="cx_speech_title">Listen in your language (browser voice)</button>
    <p class="playnote" id="speechnote" hidden></p>
  </div>

  <section class="card">
    <h2 data-i18n="cx_reader_title">Read a passage</h2>
    <p class="notice" data-i18n="cx_reader_note">A short sample from this single-language edition.</p>
    <div id="reader" lang="{esc(lang)}"></div>
  </section>

  <section class="card">
    <h2 data-i18n="cx_included">What's inside this edition</h2>
    <ul data-cx="outcomes"></ul>
    <p class="notice" data-cx="value">{esc(man.get("value", ""))}</p>
  </section>

  <section class="card">
    <h2 data-i18n="cx_details">Edition details</h2>
    <table>
      <tr><th data-i18n="cx_lang">Edition language</th><td>{esc(lang_native)} ({esc(lang)})</td></tr>
      <tr><th data-i18n="cx_pages">Pages</th><td>{esc(pages if pages is not None else "—")}</td></tr>
      <tr><th data-i18n="cx_audio_tracks">Audio tracks</th><td>{esc(track_n)} · {esc(dur_text)}</td></tr>
      <tr><th data-i18n="cx_voice">Voice</th><td>{esc(voice)}</td></tr>
      <tr><th data-i18n="p_price">Price</th><td><b>{esc(price_label)}</b></td></tr>
    </table>
  </section>

  <section class="card" id="markets">
    <h2 data-i18n="cx_marketplaces">Where this edition is sold</h2>
    <p class="notice" data-i18n="cx_listing_pending">The listing for this English edition is being prepared.</p>
    <ul class="mkts">
{markets_html}
    </ul>
  </section>

  <p class="notice" data-i18n="shop_notice">Affiliate disclosure — purchase links go to each store's own page; a sale may earn a commission. Prices as of the check date.</p>
  <p class="notice" data-i18n="p_footer1">Prices and availability are set by the store page. We do not collect personal information (name, phone, address).</p>
  <footer>
    <p><span data-i18n="p_footer2">© 2026 MoneyArchiveLab</span> · <a href="../shop.html" data-i18n="nav_shop">All products</a></p>
  </footer>
</div>
</body>
</html>
"""


def _hms(sec) -> str:
    try:
        sec = int(round(float(sec or 0)))
    except Exception:                                        # noqa: BLE001
        sec = 0
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return ("%dh %dm" % (h, m)) if h else ("%dm %ds" % (m, s))
