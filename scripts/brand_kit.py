#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""브랜드 키트 — 웹사이트 주소 하나로 브랜드 DNA(색·글꼴·말투 키워드) + 마케팅 문안 + 카드 이미지.

2026-12-21 대표 지시(#56615 후속, @grit_park_ '구글 무료 AI 툴 15가지' 흡수)
  · 릴스가 소개한 ① 포멜리(Pomelli: 웹사이트 주소 → 브랜드 분석 → 광고 카피·SNS 이미지) 흐름을
    로그인·유료 없이 우리 0원 파이프라인으로 옮긴 '포멜리-라이트'다.
  · 분석: 사이트 HTML 만 읽어(읽기 전용) 색·테마색·글꼴·제목·설명·헤드라인 키워드를 뽑는다.
  · 문안: FreeHub(독립 무료 AI 허브 · 1순위 · X-Hub-Privacy: public)로 후킹·캡션·광고 문구·블로그 도입·해시태그를,
    허브가 비거나 실패하면 Gemini 무료 등급(기존 GEMINI_API_KEY) → 템플릿 순으로 폴백한다.
  · 이미지: motion_patterns 배경 + 브랜드 팔레트로 1080×1080(피드) · 1080×1920(스토리·릴스 커버) 카드를
    Pillow 로 그린다(외부 이미지 생성 0원).
  · 그 밖의 구글 무료 툴(스티치·노트북LM·제미나이 태스크·구글 AI 스튜디오 …) 정리는 docs/google-free-ai-tools.md.

사용
    python3 scripts/brand_kit.py --url https://example.com --topic "신제품 출시" --out 브랜드키트/example
    python3 scripts/brand_kit.py --selftest
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import math
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
FONTS = os.path.join(ROOT, "assets", "fonts")
FONT_HEAD = "NanumGothic-Bold.ttf"
FONT_BODY = "IBMPlexSansKR-Regular.ttf"
UA = {"User-Agent": "Mozilla/5.0 (compatible; nighthawk-brand-kit/1.0)"}
GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.1-flash-lite")

DEFAULT_DNA = {
    "name": "Brand", "url": "", "language": "ko",
    "palette": {"bg_top": "#111827", "bg_bottom": "#05070d", "accent": "#ffd34d",
                "accent_ink": "#1b1608", "ink": "#f7f5ef", "ink_sub": "#b9b4a7"},
    "fonts": ["NanumGothic"],
    "keywords": [],
    "tone": "친근하고 단순명료",
}

# 사이트에 쓸 만한 색이 없을 때 이름 해시로 고정 선택하는 강조색
ACCENT_FALLBACK = ("#ffd34d", "#7ce8b0", "#ff9f6b", "#8fb8ff", "#f59ad8", "#9fe3ff")


def now() -> datetime:
    return datetime.now(KST)


def _rgb(c: str, fallback=(255, 255, 255)) -> tuple[int, int, int]:
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(c or ""))
    if not m:
        return fallback
    v = m.group(1)
    return (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16))


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(x)))) for x in rgb)


def _mix(a, b, t: float) -> tuple[int, int, int]:
    return tuple(int(round(a[i] * (1 - t) + b[i] * t)) for i in range(3))


def _luminance(rgb) -> float:
    r, g, b = (x / 255.0 for x in rgb)
    return 0.299 * r + 0.587 * g + 0.114 * b


def _saturation(rgb) -> float:
    mx, mn = max(rgb) / 255.0, min(rgb) / 255.0
    return 0.0 if mx == 0 else (mx - mn) / mx


def fetch_html(url: str, *, timeout: int = 15, limit: int = 500_000) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(limit)
        ct = r.headers.get("Content-Type", "")
        enc = "utf-8"
        m = re.search(r"charset=([\w-]+)", ct)
        if m:
            enc = m.group(1)
        else:
            m2 = re.search(rb'charset=["\']?([\w-]+)', raw[:2000])
            if m2:
                enc = m2.group(1).decode("ascii", "ignore")
        try:
            return raw.decode(enc, "ignore")
        except LookupError:
            return raw.decode("utf-8", "ignore")


def _meta_tags(html: str) -> dict:
    out: dict = {}
    for m in re.finditer(r"<meta\b[^>]*>", html, flags=re.I):
        tag = m.group(0)
        attrs = dict(re.findall(r'([a-zA-Z:-]+)\s*=\s*["\']([^"\']*)["\']', tag))
        key = (attrs.get("name") or attrs.get("property") or attrs.get("itemprop") or "").lower()
        if key and attrs.get("content"):
            out.setdefault(key, html_lib.unescape(attrs["content"]).strip())
    return out


def extract_brand(html: str, url: str = "") -> dict:
    """HTML → 제목·설명·테마색·색 목록·글꼴·헤드라인 키워드 (정규식, 외부 파서 0)."""
    title_m = re.search(r"<title[^>]*>(.*?)</title>", html, flags=re.I | re.S)
    title = html_lib.unescape(re.sub(r"\s+", " ", title_m.group(1)).strip()) if title_m else ""
    meta = _meta_tags(html)
    heads = []
    for m in re.finditer(r"<h[12][^>]*>(.*?)</h[12]>", html, flags=re.I | re.S):
        t = html_lib.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))
        t = re.sub(r"\s+", " ", t).strip()
        if t:
            heads.append(t)
    # 색 — hex 6자리 빈도(흰색·검정 제외한 것도 함께 센다)
    colors: dict[str, int] = {}
    for m in re.finditer(r"#([0-9a-fA-F]{6})\b", html):
        c = "#" + m.group(1).lower()
        colors[c] = colors.get(c, 0) + 1
    for m in re.finditer(r"#([0-9a-fA-F]{3})\b", html):
        c = "#" + "".join(ch * 2 for ch in m.group(1).lower())
        colors[c] = colors.get(c, 0) + 1
    for m in re.finditer(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})", html):
        c = _hex(tuple(int(x) for x in m.groups()))
        colors[c] = colors.get(c, 0) + 1
    # 글꼴
    fonts: list[str] = []
    for m in re.finditer(r"font-family\s*:\s*([^;}]+)", html, flags=re.I):
        for f in m.group(1).split(","):
            f = f.strip().strip("\"'")
            if f and not f.startswith(("var(", "-webkit")) and f not in fonts and len(f) < 40:
                fonts.append(f)
    # 키워드 — 제목·설명·헤드라인에서 2글자 이상 낱말 빈도
    blob = " ".join([title, meta.get("description", ""), meta.get("og:description", ""), *heads])
    toks = re.findall(r"[가-힣]{2,}|[A-Za-z]{3,}", blob.lower())
    stop = {"합니다", "위한", "대한", "에서", "으로", "the", "and", "for", "with", "your", "you", "our", "this", "that"}
    freq: dict[str, int] = {}
    for t in toks:
        if t in stop:
            continue
        freq[t] = freq.get(t, 0) + 1
    keywords = [w for w, _c in sorted(freq.items(), key=lambda x: -x[1])[:12]]
    return {"url": url, "title": title, "site_name": meta.get("og:site_name", ""),
            "description": meta.get("description") or meta.get("og:description") or "",
            "theme_color": meta.get("theme-color", ""), "og_image": meta.get("og:image", ""),
            "headlines": heads[:8], "colors": colors, "fonts": fonts[:8], "keywords": keywords}


def build_dna(brand: dict) -> dict:
    """추출 결과 → 브랜드 DNA(팔레트·키워드·말투). 라이트/다크는 페이지 색의 평균 밝기로 판단."""
    dna = json.loads(json.dumps(DEFAULT_DNA))
    dna["url"] = brand.get("url", "")
    name = (brand.get("site_name") or brand.get("title") or "").strip()
    dna["name"] = (name[:40] if name else "Brand")
    dna["title"] = brand.get("title", "")
    dna["description"] = brand.get("description", "")
    dna["keywords"] = brand.get("keywords", [])
    dna["fonts"] = brand.get("fonts") or ["NanumGothic"]
    colors = brand.get("colors") or {}
    # 자주 쓰인 색 상위 20개
    top = sorted(colors.items(), key=lambda x: -x[1])[:20]
    rgb_list = [(c, n, _rgb(c)) for c, n in top]
    lum_mean = (sum(_luminance(rgb) * n for _c, n, rgb in rgb_list) / max(1, sum(n for _c, n, _rgb_ in rgb_list))
                if rgb_list else 0.25)
    light = lum_mean > 0.62
    # 강조색 — 채도 높고 너무 밝거나 어둡지 않은 색 중 빈도 1순위
    accent = None
    cand = [(n, rgb) for _c, n, rgb in rgb_list
            if _saturation(rgb) >= 0.32 and 0.18 <= _luminance(rgb) <= 0.82]
    if brand.get("theme_color"):
        tc = _rgb(brand["theme_color"], None) if re.fullmatch(r"#[0-9a-fA-F]{6}", brand["theme_color"]) else None
        if tc and _saturation(tc) >= 0.2:
            accent = tc
    if accent is None and cand:
        accent = max(cand, key=lambda x: x[0])[1]
    if accent is None:
        # 이름으로 고정 색을 만든다(재현성 — md5 해시)
        import hashlib
        h = int.from_bytes(hashlib.md5((dna["name"] + dna["url"]).encode("utf-8")).digest()[:2], "big") % 360
        accent = tuple(int(x) for x in (127.5 + 127.5 * math.cos(math.radians(h)),
                                         127.5 + 127.5 * math.cos(math.radians(h - 120)),
                                         127.5 + 127.5 * math.cos(math.radians(h + 120))))
    # 대비 보정 — 어두운 배경에는 너무 어두운 강조색이 묻힌다(실사이트에서 밝은색·어두운색 하나뿐일 때).
    if not light and _luminance(accent) < 0.45:
        lum = _luminance(accent)
        t = max(0.0, min(1.0, (0.62 - lum) / max(0.05, 1.0 - lum)))
        accent = _mix(accent, (255, 255, 255), t)
    if light and _luminance(accent) > 0.55:
        accent = _mix(accent, (0, 0, 0), 0.35)
    # 색이 거의 무채색(사이트가 회색·남색 하나뿐)일 때 — 이름 해시로 고정 강조색을 고른다.
    if _saturation(accent) < 0.22:
        import hashlib
        _k = int.from_bytes(hashlib.md5((dna["name"] + dna["url"]).encode("utf-8")).digest()[:2], "big")
        accent = _rgb(ACCENT_FALLBACK[_k % len(ACCENT_FALLBACK)])
    if light:
        bg_top, bg_bot = (250, 248, 243), (238, 232, 220)
        ink, ink_sub = (23, 21, 15), (92, 87, 76)
        accent_ink = _mix(accent, (0, 0, 0), 0.85)
    else:
        bg_top, bg_bot = _mix(accent, (0, 0, 0), 0.88), _mix(accent, (0, 0, 0), 0.95)
        ink = (247, 245, 239)
        ink_sub = _mix(ink, bg_top, 0.38)
        accent_ink = _mix(accent, (0, 0, 0), 0.85)
    dna["palette"] = {"bg_top": _hex(bg_top), "bg_bottom": _hex(bg_bot), "accent": _hex(accent),
                      "accent_ink": _hex(accent_ink), "ink": _hex(ink), "ink_sub": _hex(ink_sub)}
    dna["light"] = bool(light)
    dna["color_count"] = len(colors)
    return dna


# ─────────────────────────────────────────────────────────────────────────────
# 마케팅 문안 — FreeHub 1순위 → Gemini 무료 등급 폴백 → 템플릿 폴백
# ─────────────────────────────────────────────────────────────────────────────
def _free_hub_json(prompt: str, system: str, *, timeout: int = 45) -> dict:
    """FreeHub 1순위 호출 → JSON dict(모델 라벨 `_model`·`_routed_via` 포함). 비설정·실패면 {}"""
    try:
        import free_hub_client as FH
    except Exception:                                     # noqa: BLE001
        return {}
    if not FH.enabled():
        return {}
    r = FH.chat_json(prompt, system=system, max_tokens=900, temperature=0.7, timeout=timeout)
    if not r.get("ok"):
        return {}
    obj = r.get("data") or {}
    if not isinstance(obj, dict) or not obj:
        return {}
    obj = dict(obj)
    obj["_model"] = FH.routed_label(r) or "freehub:auto"
    obj["_routed_via"] = str(r.get("routed_via") or "")
    return obj


def _gemini_json(prompt: str, system: str, *, timeout: int = 45) -> dict:
    key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
           or os.environ.get("GEMINI_API_KEYS") or "").split(",")[0].strip()
    if not key or os.environ.get("REEL_NO_GEMINI") == "1":
        return {}
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.7, "maxOutputTokens": 900,
                                 "responseMimeType": "application/json"}}
    for model in GEMINI_MODELS:
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
               f"?key={key}")
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.load(r)
            parts = ((d.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
            txt = "".join(str(p.get("text") or "") for p in parts).strip()
            m = re.search(r"\{.*\}", txt, flags=re.S)
            if m:
                obj = json.loads(m.group(0))
                if isinstance(obj, dict) and obj:
                    obj["_model"] = model
                    return obj
        except Exception:                                 # noqa: BLE001
            continue
    return {}


MARKETING_SYSTEM = """너는 한국어 SNS 마케팅 카피라이터다. 브랜드 DNA(색·키워드·사이트 설명)를 보고
과장 없이 사실에 근거한 짧은 문안을 쓴다. 출력은 JSON 하나:
{"hook": "한 문장 후킹(30자 내외)",
 "caption": "인스타 캡션(3~5줄, 해시태그는 따로)",
 "ad_copy": ["광고 문구 3개(각 25자 내외)"],
 "blog_intro": "블로그 도입 2문장",
 "hashtags": ["#해시태그 6개"],
 "cta": "행동 유도 한 줄"}"""


def draft_copy_fallback(dna: dict, topic: str) -> dict:
    name = dna.get("name") or "Brand"
    kw = dna.get("keywords") or []
    topic = (topic or (kw[0] if kw else name)).strip()
    return {
        "hook": f"{topic}, {name}가 먼저 챙겼습니다",
        "caption": f"{topic} 준비하셨나요?\n{name}의 핵심만 짧게 정리했습니다.\n"
                   f"{'· ' + ', '.join(kw[:4]) if kw else '· 지금 바로 확인하세요'}\n프로필 링크에서 확인!",
        "ad_copy": [f"{topic} — {name}", f"오늘 바로, {name}", f"{name}의 선택, 결과가 다릅니다"],
        "blog_intro": f"{topic}을(를) 찾고 계셨다면, {name}의 정리를 먼저 읽어 보세요. "
                      f"핵심은 {', '.join(kw[:3]) if kw else '간결함'}입니다.",
        "hashtags": [f"#{name.replace(' ', '')}"] + [f"#{k.replace(' ', '')}" for k in kw[:5]],
        "cta": "프로필 링크에서 바로 보기",
        "_model": "template",
    }


def marketing_copy(dna: dict, topic: str = "") -> dict:
    prompt = (f"브랜드 이름: {dna.get('name')}\n사이트 제목: {dna.get('title')}\n"
              f"설명: {dna.get('description')}\n키워드: {', '.join(dna.get('keywords') or [])}\n"
              f"팔레트: {json.dumps(dna.get('palette'), ensure_ascii=False)}\n"
              f"이번에 알릴 주제: {topic or '(사이트 소개)'}\n\n위 브랜드의 마케팅 문안 JSON 을 써라.")
    out = _free_hub_json(prompt, MARKETING_SYSTEM)
    if not out or not out.get("caption"):
        out = _gemini_json(prompt, MARKETING_SYSTEM)
    if not out or not out.get("caption"):
        return draft_copy_fallback(dna, topic)
    base = draft_copy_fallback(dna, topic)
    base.update({k: v for k, v in out.items() if v})
    return base


# ─────────────────────────────────────────────────────────────────────────────
# 카드 이미지 — 1080×1080 피드 · 1080×1920 스토리/릴스 커버
# ─────────────────────────────────────────────────────────────────────────────
def _font(name: str, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(os.path.join(FONTS, name), max(8, int(size)))


def _wrap(draw, text: str, fnt, maxw: float) -> list[str]:
    out, cur = [], ""
    for w in str(text or "").replace("\n", " ").split(" "):
        trial = (cur + " " + w).strip()
        if not cur or draw.textlength(trial, font=fnt) <= maxw:
            cur = trial
        else:
            out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    return out or [""]


def render_card(dna: dict, out_path: str, *, size=(1080, 1080), headline: str = "",
                sub: str = "", badge: str = "", pattern: str = "rays") -> str:
    from PIL import Image, ImageDraw
    import motion_patterns as MP
    W, H = size
    pal = dna.get("palette") or DEFAULT_DNA["palette"]
    ch = {"theme": {"bg_top": pal["bg_top"], "bg_bottom": pal["bg_bottom"], "accent": pal["accent"],
                    "ink": pal["ink"], "accent_ink": pal["accent_ink"]}}
    img = MP.paint(pattern, ch, size=(W, H), index=0).convert("RGBA")
    # 가독성 — 아래쪽을 어둡게(라이트 테마면 그대로 밝게)
    light = bool(dna.get("light"))
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if not light:
        for y in range(int(H * 0.45), H):
            a = int(180 * ((y - H * 0.45) / (H * 0.55)) ** 1.3)
            od.line([(0, y), (W, y)], fill=(0, 0, 0, a))
    else:
        for y in range(int(H * 0.40), H):
            a = int(120 * ((y - H * 0.40) / (H * 0.60)) ** 1.2)
            od.line([(0, y), (W, y)], fill=(255, 252, 245, a))
    img.alpha_composite(ov)
    d = ImageDraw.Draw(img)
    ink = _rgb(pal["ink"])
    ink_sub = _rgb(pal["ink_sub"])
    accent = _rgb(pal["accent"])
    accent_ink = _rgb(pal["accent_ink"])
    m = int(W * 0.075)
    # 브랜드 배지
    name = str(dna.get("name") or "Brand")
    bf = _font(FONT_HEAD, int(W * 0.034))
    bw = d.textlength(name, font=bf) + int(W * 0.06)
    d.rounded_rectangle([m, int(H * 0.09), m + bw, int(H * 0.09) + int(W * 0.075)], radius=int(W * 0.04),
                        fill=accent + (255,))
    d.text((m + int(W * 0.03), int(H * 0.09) + int(W * 0.0375)), name, font=bf, fill=accent_ink, anchor="lm")
    if badge:
        bf2 = _font(FONT_BODY, int(W * 0.028))
        d.text((m + bw + int(W * 0.03), int(H * 0.09) + int(W * 0.0375)), badge, font=bf2,
               fill=ink_sub, anchor="lm")
    # 헤드라인
    head = headline or (dna.get("title") or name)
    fsize = int(W * 0.080)
    fnt = _font(FONT_HEAD, fsize)
    lines = _wrap(d, head, fnt, W - m * 2)[:4]
    while len(lines) > 2 and fsize > int(W * 0.046):
        fsize -= 6
        fnt = _font(FONT_HEAD, fsize)
        lines = _wrap(d, head, fnt, W - m * 2)[:4]
    y = int(H * 0.56) if len(lines) > 1 else int(H * 0.62)
    for ln in lines:
        d.text((m, y), ln, font=fnt, fill=ink, anchor="lm")
        y += int(fsize * 1.22)
    # 서브
    if sub:
        sf = _font(FONT_BODY, int(W * 0.036))
        for ln in _wrap(d, sub, sf, W - m * 2)[:2]:
            d.text((m, y + int(W * 0.02)), ln, font=sf, fill=ink_sub, anchor="lm")
            y += int(W * 0.052)
    # 하단 액센트 라인 + 사이트
    d.rectangle([m, H - int(H * 0.075), m + int(W * 0.16), H - int(H * 0.075) + max(4, int(W * 0.007))],
                fill=accent + (255,))
    uf = _font(FONT_BODY, int(W * 0.026))
    url = re.sub(r"^https?://(www\.)?", "", str(dna.get("url") or "")).strip("/")
    if url:
        d.text((m, H - int(H * 0.045)), url, font=uf, fill=ink_sub, anchor="lm")
    img.convert("RGB").save(out_path, "PNG")
    return out_path


def build_kit(url: str, *, topic: str = "", out_dir: str = "", pattern: str = "rays") -> dict:
    html = fetch_html(url)
    brand = extract_brand(html, url)
    dna = build_dna(brand)
    copy = marketing_copy(dna, topic)
    outdir = os.path.abspath(out_dir) if out_dir else os.path.join(os.getcwd(), "brand-kit")
    os.makedirs(outdir, exist_ok=True)
    cards = {}
    cards["feed"] = render_card(dna, os.path.join(outdir, "feed-1080x1080.png"), size=(1080, 1080),
                                headline=copy.get("hook"), sub=copy.get("ad_copy", [""])[0],
                                badge=topic or "BRAND KIT", pattern=pattern)
    cards["story"] = render_card(dna, os.path.join(outdir, "story-1080x1920.png"), size=(1080, 1920),
                                 headline=copy.get("hook"), sub=copy.get("caption", "").split("\n")[0],
                                 badge=topic or "BRAND KIT", pattern=pattern)
    kit = {"made_at": now().isoformat(timespec="seconds"), "url": url, "topic": topic,
           "dna": dna, "copy": copy, "cards": cards, "brand_raw": {k: brand[k] for k in
           ("title", "description", "theme_color", "keywords", "fonts")},
           "html_letters": len(html)}
    with open(os.path.join(outdir, "brand-kit.json"), "w", encoding="utf-8") as f:
        json.dump(kit, f, ensure_ascii=False, indent=1)
    lines = [f"# 브랜드 키트 — {dna['name']}", "", f"- 주소: {url}",
             f"- 팔레트: " + ", ".join(f"`{v}`" for v in dna["palette"].values()),
             f"- 글꼴: {', '.join(dna['fonts'][:4])}", f"- 키워드: {', '.join(dna['keywords'][:8])}",
             f"- 문안 모델: {copy.get('_model')}", "", "## 후킹", copy.get("hook", ""),
             "", "## 캡션", "```", copy.get("caption", ""), "```", "", "## 광고 문구",
             *[f"- {x}" for x in copy.get("ad_copy", [])], "", "## 블로그 도입", copy.get("blog_intro", ""),
             "", "## 해시태그", " ".join(copy.get("hashtags", [])), "", "## CTA", copy.get("cta", ""), ""]
    with open(os.path.join(outdir, "brand-kit.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return {"ok": True, "out_dir": outdir, "dna": dna, "copy": copy, "cards": cards}


def selftest() -> int:
    sample = """<!doctype html><html><head><title>해봄 스튜디오 — 생활 도구 리뷰</title>
    <meta name="description" content="생활 꿀팁과 디지털 도구를 직접 써 보고 정리합니다.">
    <meta property="og:site_name" content="해봄 스튜디오">
    <meta name="theme-color" content="#2f9e6e">
    <style>:root{--a:#2f9e6e;--b:#0e3b2a;--c:#f4f1e8;color:#111} body{font-family:'NanumGothic', sans-serif}</style>
    </head><body><h1>생활 꿀팁, 직접 써봤습니다</h1><h2>구글 도구로 하루 아끼기</h2></body></html>"""
    brand = extract_brand(sample, "https://example.com/haebom")
    dna = build_dna(brand)
    checks = {"title": "해봄" in brand["title"], "accent": dna["palette"]["accent"] == "#2f9e6e",
              "font": any("Nanum" in f for f in brand["fonts"]), "keywords": len(brand["keywords"]) >= 2}
    copy = draft_copy_fallback(dna, "생활 꿀팁")
    checks["copy"] = bool(copy["hook"] and copy["caption"] and len(copy["ad_copy"]) == 3)
    import tempfile
    outdir = tempfile.mkdtemp(prefix="brandkit_selftest_")
    card = render_card(dna, os.path.join(outdir, "feed.png"), size=(1080, 1080),
                       headline=copy["hook"], sub=copy["ad_copy"][0], badge="TEST")
    from PIL import Image
    im = Image.open(card)
    checks["card"] = im.size == (1080, 1080)
    story = render_card(dna, os.path.join(outdir, "story.png"), size=(1080, 1920),
                        headline=copy["hook"], sub="", badge="TEST")
    checks["story"] = Image.open(story).size == (1080, 1920)
    # 실제 사이트 1개(네트워크 실패는 건너뜀)
    live_ok = None
    try:
        b2 = extract_brand(fetch_html("https://example.com"), "https://example.com")
        live_ok = bool(b2["title"] and b2["colors"] is not None)
    except Exception:                                     # noqa: BLE001
        live_ok = None
    ok = all(checks.values())
    print(json.dumps({"ok": ok, "checks": checks, "live_fetch": live_ok,
                      "dna": {"name": dna["name"], "palette": dna["palette"], "keywords": dna["keywords"][:6]},
                      "cards": [card, story]}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="브랜드 키트 — 사이트 주소 → 브랜드 DNA·마케팅 문안·카드")
    ap.add_argument("--url", default="")
    ap.add_argument("--topic", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--pattern", default="rays")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.url:
        ap.print_help()
        return 2
    res = build_kit(a.url, topic=a.topic, out_dir=a.out, pattern=a.pattern)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:4000])
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
