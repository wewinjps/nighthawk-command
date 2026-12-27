#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""인스타·페이스북·스레드·유튜브 공통 '글로벌 노출' 설계 — 캡션 훅·영문 요약·글로벌 해시태그·피크타임.

왜 만들었나 (2026-12-13 대표 지시)
  "유튜브, 그외 전부 전세계인이 내꺼 잘 볼수있는 자체설계를 해줘"
  "유튜브보면 #머시기 이런것도있고 국제설정 모든글 자기나라위주로 보게 설정"

무엇을 하나
  ① `hook2()` — 캡션 맨 위 2줄 훅(스크롤을 멈추게 하는 두 줄).
  ② `en_line()` — 한국어 카드에서 뽑은 **영문 검색 요약 한 줄**(TOP50 테마의 영문 키워드 사용).
  ③ `tags()` — 글로벌 상위 50 해시태그 은행에서 주제에 맞는 것 + 범용을 골라 8~15개.
  ④ `caption(channel, …)` — 채널별 길이·링크 규칙에 맞춘 최종 캡션(해외 결제/제휴 허브 링크 포함).
  ⑤ `peak_slot()` / `next_peaks()` — US·EU·KR 시간대를 함께 본 발행 슬롯(언제가 가장 넓게 닿는가).
  ⑥ `en_topic()` — 한국어 제목을 '영문 주제명'으로 옮겨 유튜브 현지화(en) 제목 후보를 만든다.

원칙
  · 확인한 것만: 영문 문장은 카드 본문의 주제(TOP50 테마 키워드)에서만 만든다. 번역기를 흉내내지 않는다.
  · 0원·무키. 링크는 자기 허브(Gumroad · litt.ly)와 자기 사이트만.
  · 해시태그는 도배가 되지 않게 채널별 상한(인스타 15 · 페이스북 8 · 스레드 4 · 유튜브 8)을 지킨다.
"""
from __future__ import annotations

import re
from datetime import datetime, time, timedelta, timezone

KST = timezone(timedelta(hours=9))
GUMROAD = "https://moneyarchivelab.gumroad.com"
LINKTREE = "https://litt.ly/moneyarchivelab"

# 글로벌 해시태그 은행 — 영어권·유럽·아시아에서 실제로 쓰이는 상위 태그(범용 + 주제별).
TAG_BANK = {
    "generic": ["#shorts", "#reels", "#tips", "#howto", "#lifehacks", "#dailytips",
                "#learnontiktok", "#explore", "#trending", "#viral"],
    "money": ["#moneytips", "#personalfinance", "#savemoney", "#budgeting", "#frugalliving",
              "#moneysaving", "#financialfreedom", "#sidehustle", "#subscriptions", "#savingmoney"],
    "productivity": ["#productivity", "#timemanagement", "#deepwork", "#focus", "#habits",
                     "#selfimprovement", "#routine", "#planner", "#studygram", "#worksmarter"],
    "business": ["#smallbusiness", "#entrepreneur", "#marketing", "#sales", "#retail",
                 "#shopowner", "#ecommerce", "#pricing", "#inventory", "#startups"],
    "ai": ["#aitools", "#chatgpt", "#promptengineering", "#automation", "#workflow",
           "#artificialintelligence", "#futureofwork"],
    "health": ["#sleep", "#calm", "#breathwork", "#wellness", "#selfcare", "#mindfulness",
               "#sleepmusic", "#relaxing", "#ambientmusic", "#nightroutine"],
    "cooking": ["#recipe", "#homecooking", "#mealprep", "#foodie", "#kitchenhacks"],
    "home": ["#homeorganization", "#minimalism", "#slowliving", "#interiordesign", "#declutter"],
    "beauty": ["#skincare", "#kbeauty", "#beautytips", "#glowup"],
    "kids": ["#parenting", "#momlife", "#toddlerlife", "#familytime"],
    "language": ["#learnenglish", "#languagelearning", "#studytips"],
    "fiction": ["#storytime", "#booktok", "#shortstory"],
}

# 한국어 카드에서 자주 나오는데 TOP50 기본 사전에 약한 단어 → 테마 보정(주제를 지어내지 않고 단어만 맞춘다).
EXTRA_THEMES = {
    "money": ["구독", "구독료", "멤버십", "고정비", "통신비", "전기요금", "가스비", "배달비",
              "수수료", "카드값", "할부", "금리", "대출", "연금", "세금", "환급"],
    "business": ["마진", "매출", "발주", "재고", "납품", "도매", "판매가", "원가", "정산", "매장"],
    "productivity": ["루틴", "집중", "할 일", "우선순위", "알림", "일정"],
    "health": ["수면", "불면", "숙면", "명상", "호흡", "힐링"],
}

# 테마별 영어 요약 문구(검수한 표현만 쓴다 — 어간·오타 금지)
THEME_PHRASE = {
    "money": "cutting subscription costs · budgeting · saving",
    "productivity": "time management · focus blocks · routines",
    "business": "small-shop pricing · margin · inventory",
    "ai": "ai tools · prompts · workflow",
    "health": "sleep · calm · breathing",
    "cooking": "recipes · cost per serving",
    "home": "home order · decluttering · slow living",
    "beauty": "k-beauty · skincare routine",
    "kids": "family routines",
    "language": "learning habits",
    "fiction": "short stories",
    "selfhelp": "self improvement · habits · boundaries",
}

CAP = {"instagram": 15, "facebook": 8, "threads": 4, "youtube": 8, "x": 3}

# US·EU·KR 피크(한국 시간 기준). 값은 '그 시간대에 가장 많이 보는 구간'.
PEAKS = [
    ("KR", "한국 저녁", time(20, 0), time(23, 0)),
    ("KR", "한국 아침", time(7, 0), time(9, 0)),
    ("US", "미국 동부 저녁(ET 19–23)", time(9, 0), time(13, 0)),
    ("US", "미국 서부 저녁(PT 19–23)", time(12, 0), time(16, 0)),
    ("EU", "유럽 저녁(CET 19–22)", time(2, 0), time(6, 0)),
    ("JP", "일본 밤(JST 21–23)", time(21, 0), time(23, 0)),
]


def _now() -> datetime:
    return datetime.now(KST)


def themes_of(text: str) -> list[str]:
    """TOP50 테마 분류 + 한국어 보정 단어. (주제를 지어내지 않고 단어 매칭만 한다)"""
    try:
        import top50 as T50
        found = list(T50.topic_themes(text))
    except Exception:                                     # noqa: BLE001
        found = []
    for theme, words in EXTRA_THEMES.items():
        if any(w in str(text or "") for w in words) and theme not in found:
            found.insert(0, theme)
    return found


def tag_pool(themes: list[str]) -> list[str]:
    pool: list[str] = []
    for t in themes:
        pool += TAG_BANK.get(t, [])
    pool += TAG_BANK["generic"]
    seen, out = set(), []
    for t in pool:
        if t.lower() in seen:
            continue
        seen.add(t.lower())
        out.append(t)
    return out


def tags(text: str, channel: str = "instagram") -> list[str]:
    """주제에 맞는 글로벌 태그 + 범용 태그. 채널 상한을 넘지 않는다(주제는 첫 테마만)."""
    n = CAP.get(channel, 8)
    themes = themes_of(text)[:1]
    pool = tag_pool(themes)
    base = [t for t in pool if t not in TAG_BANK["generic"]]
    return (base + TAG_BANK["generic"])[:n]


# 태그 → 주제 역인덱스 — 주제와 무관한 태그(예: 자기계발 글에 #sleepmusic)를 거른다.
TAG_THEME: dict[str, str] = {}
for _theme, _lst in TAG_BANK.items():
    for _t in _lst:
        TAG_THEME.setdefault(_t.lower(), _theme)
# 채널 해시태그에 섞여 들어오는 음악·수면 태그도 같은 주제(health)로 분류한다.
TAG_THEME.update({"#ambient": "health", "#calmmusic": "health", "#focusmusic": "health",
                  "#healing": "health", "#lofi": "health", "#nightambient": "health",
                  "#breathe": "health", "#relax": "health", "#relaxingmusic": "health",
                  "#sleep": "health", "#studymusic": "health", "#music": "health"})


def _tag_norm(t) -> str:
    s = str(t or "").strip().strip(",.;")
    if not s:
        return ""
    return s if s.startswith("#") else "#" + s.lstrip("#")


def _trailing_tags(body: str) -> tuple[str, list[str]]:
    """본문 끝에 붙은 해시태그 줄을 떼어내 (본문, 태그목록)으로 돌려준다."""
    m = re.search(r"(?:^|\n)\s*((?:#[0-9A-Za-z가-힣_]+\s*)+)$", str(body or ""))
    if not m:
        return str(body or ""), []
    return str(body or "")[:m.start()].rstrip(), re.findall(r"#[0-9A-Za-z가-힣_]+", m.group(1))


def tagline_for(text: str, channel: str = "instagram", extra_tags=None, body_tags=None) -> str:
    """캡션 끝 해시태그 한 줄 — 본문 태그까지 합쳐 채널 상한(인스타 15 · 페이스북 8 · 스레드 4)을 지킨다.

    2026-12-27: 채널 해시태그(6~10개)와 주제 태그(8~15개)를 그냥 이어 붙여 페이스북 캡션에
    해시태그가 17~18개(#sleepmusic 중복 포함) 붙고, 자기계발 카드에 #sleepmusic #ambient 가
    찍히던 문제를 고친다.  ① 대소문자 무시 중복 제거 ② 본문에 쓴 태그(작성자 선택)는 먼저
    채우고 ③ 주제(themes_of)와 다른 태그 은행 주제는 버린다(분류 밖 태그는 통과) ④ 채널 상한까지.
    """
    n = int(CAP.get(channel, 8) or 8)
    themes = set(themes_of(text))
    out: list[str] = []
    seen: set[str] = set()

    def add(raw, check_theme: bool) -> None:
        t = _tag_norm(raw)
        if not t:
            return
        k = t.lower()
        if k in seen:
            return
        if check_theme:
            th = TAG_THEME.get(k)
            if th and th != "generic" and th not in themes:
                return                             # 주제 무관 태그(#sleepmusic 등) 차단
        seen.add(k)
        out.append(t)

    for t in (body_tags or []):
        add(t, False)                              # 본문에 이미 쓴 태그는 그대로
    for t in (extra_tags or []):
        add(t, True)
    for t in tag_pool(themes_of(text)[:1]):
        add(t, True)
    return " ".join(out[:n])


def en_topic(text: str, *, brand: str = "MoneyArchiveLab") -> str:
    """한국어 카드의 주제를 영문 '주제명'으로. (번역이 아니라 주제 표기 — 지어내지 않는다)"""
    themes = themes_of(text)
    names = {"money": "Money", "productivity": "Productivity", "business": "Small business",
             "ai": "AI tools", "health": "Calm & sleep", "cooking": "Cooking",
             "home": "Home & order", "beauty": "K-beauty", "kids": "Family",
             "language": "Learning", "fiction": "Story", "selfhelp": "Self improvement"}
    if not themes:
        return f"{brand} — quick check"
    labels = [names.get(t, t.title()) for t in themes[:2]]
    return f"{' · '.join(labels)} — {brand}"


def en_line(text: str, *, limit: int = 200) -> str:
    """영문 검색 요약 한 줄 — 테마별 검수된 영어 문구만 쓴다(원문에 없는 수치·주장 없음)."""
    themes = themes_of(text)
    phrases = [THEME_PHRASE[t] for t in themes[:2] if t in THEME_PHRASE]
    if not phrases:
        phrases = ["money tips", "budget"]
    tail = f" Free calculators & downloads → {GUMROAD}"
    line = f"Global readers: {' · '.join(phrases)}."
    if len(line) + len(tail) > limit:                     # 긴 주제면 첫 테마만 쓴다(주소가 잘리지 않게)
        line = f"Global readers: {phrases[0]}."
    return (line + tail)[:limit]


def hook2(title: str, body: str) -> list[str]:
    """캡션 맨 위 두 줄. 본문 첫 두 문장에서 뽑고, 없으면 제목을 나눈다."""
    text = re.sub(r"\s+", " ", str(body or "")).strip()
    text = re.sub(r"[①②③④⑤⑥⑦⑧⑨]", "·", text)
    sent = [s.strip() for s in re.split(r"(?<=[.!?。])\s+| · ", text) if len(s.strip()) > 6]
    out: list[str] = []
    if sent:
        out.append(sent[0][:80])
        if len(sent) > 1:
            out.append(sent[1][:80])
    if len(out) < 2:
        t = re.sub(r"\s+", " ", str(title or "")).strip()
        if t and (not out or t != out[0]):
            out.append(t[:80])
    if len(out) < 2:
        out.append("3분이면 확인됩니다" if not (title or "").isascii() else "Checked in 3 minutes")
    return out[:2]


def _tidy(out: str, limit: int) -> str:
    out = re.sub(r"\n{3,}", "\n\n", str(out or "")).strip()
    return out[:limit]


def caption(channel: str, *, title: str, body: str, link: str = "", extra_tags=None,
            cta: str = "") -> str:
    """채널별 최종 캡션 — 2줄 훅 → 본문 → 영문 요약 → 링크 → 글로벌 해시태그."""
    # 2026-12-27: 본문 끝 해시태그는 먼저 떼어 둔다(훅에 새어 들어가지 않게 · 마지막에 상한 안으로 다시 정리).
    body, body_tags = _trailing_tags(str(body or "").strip())
    head = hook2(title, body)
    hook = "\n".join(head)
    body = str(body or "").strip()
    # 훅과 본문이 겹치면 본문에서 덜어낸다(같은 문장 두 번 금지).
    for h in head:
        h = h.strip().rstrip(".。")
        if not h:
            continue
        if body.startswith(h):
            body = body[len(h):].lstrip(" .。\n·—-")
        body = re.sub(rf"^{re.escape(h)}[.。]?\s*", "", body).strip()
    tagline = tagline_for(f"{title} {body}", channel, extra_tags, body_tags)
    cta = cta or ("해외 결제·제휴 허브 → " + LINKTREE)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    if channel == "threads":
        short = re.sub(r"\s+", " ", body)[:260].strip()
        th_tags = tagline_for(f"{title} {body}", "threads", extra_tags, body_tags)
        return _tidy(f"{hook}\n\n{short}\n\n{LINKTREE}\n{th_tags}", 500)
    if channel == "facebook":
        return _tidy(f"{hook}\n\n{body}\n\n{en_line(title + ' ' + body)}\n\n{cta}\n{link}\n\n{tagline}", 4900)
    if channel == "youtube":
        return _tidy(f"{hook}\n\n{body}\n\n{en_line(title + ' ' + body)}\n\n{cta}\n{link}\n\n{tagline}", 4800)
    # instagram: 줄바꿈 유지, 2,180자 상한
    return _tidy(f"{hook}\n\n{body}\n\n{en_line(title + ' ' + body)}\n\n{cta}\n{link}\n\n{tagline}", 2180)


def peak_slot(when: datetime | None = None) -> dict:
    """지금이 어느 지역 피크타임인가. (피크가 아니어도 발행은 막지 않는다 — 기록만 남긴다)"""
    dt = when or _now()
    t = dt.timetz().replace(tzinfo=None)
    hits = []
    for region, label, start, end in PEAKS:
        if start <= end:
            inside = start <= t < end
        else:
            inside = t >= start or t < end
        if inside:
            hits.append({"region": region, "label": label})
    return {"at": dt.isoformat(timespec="seconds"), "peak": bool(hits),
            "regions": [h["region"] for h in hits], "labels": [h["label"] for h in hits],
            "slot": " · ".join(h["label"] for h in hits) or "off-peak(비피크)"}


def next_peaks(when: datetime | None = None, n: int = 3) -> list[dict]:
    """앞으로의 피크 구간 n개(한국 시간). 스케줄을 짤 때 쓴다."""
    dt = when or _now()
    out: list[dict] = []
    day = dt.date()
    for _ in range(3):
        for region, label, start, end in PEAKS:
            begin = datetime.combine(day, start, KST)
            if begin <= dt:
                continue
            out.append({"region": region, "label": label, "start": begin.isoformat(timespec="minutes"),
                        "end": datetime.combine(day, end, KST).isoformat(timespec="minutes")})
        day += timedelta(days=1)
        if len(out) >= n * 3:
            break
    out.sort(key=lambda x: x["start"])
    return out[:n]


if __name__ == "__main__":
    import json
    import sys
    demo = ("구독료 새는 곳 15분 점검. 고정비는 한 번만 정리해도 매달 되돌아옵니다. "
            "· 최근 3개월 결제 내역 보기 · 안 쓴 구독 하나 해지")
    print(json.dumps({"slot": peak_slot(), "next": next_peaks(),
                      "tags": tags(demo), "en": en_line(demo),
                      "caption": caption("instagram", title="구독료 점검", body=demo)},
                     ensure_ascii=False, indent=1)[:2200])
    sys.exit(0)
