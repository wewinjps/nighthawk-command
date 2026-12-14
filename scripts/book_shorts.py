#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""책 소개 숏폼 생산기 — 베스트셀러·명저 팩트 20초 → 여운 → 책 소개 + 구입 링크.

2026-12-13 대표 지시(영구 반영)
  · 영상 라인의 기본 테마를 '베스트셀러 핵심 팩트 → 책 소개 + 구매 링크'로 고정한다.
  · 매 회차(새벽엔진 30분 주기)마다 data/book-bank.json 의 책 풀에서 새 책을 뽑아
    대본을 만들고, 대기열(data/yt-shorts-queue.json)에 쌓는다.
  · 벤치마킹(철학하루·BookTok·1분 책요약): ① 1.5초 훅 ② 중앙 굵은 자막 2~3초 컷
    ③ 감정선 피크에서 책 제목 카드 전환 ④ '더 보려면 고정 댓글 링크'로 닫기.
    ⑤ 40~46초, 중저음·느린 호흡 내레이션. 문안은 100% 자체 작성(원문 복제 0).

사용
    python3 scripts/book_shorts.py --list                 # 책 풀 현황
    python3 scripts/book_shorts.py --next 3               # 다음에 만들 책 3권 미리보기
    python3 scripts/book_shorts.py --install 3            # 3권 문안을 채널 설정에 추가
    python3 scripts/book_shorts.py --render mb-bk-money-1214-20   # 영상 1편 생성·검증
    python3 scripts/book_shorts.py --produce 3            # 문안 추가 + 영상 생성 + 대기열 등록
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
BANK = os.path.join(ROOT, "data", "book-bank.json")
STATE = os.path.join(ROOT, "data", "book-bank-state.json")
CONFIG = os.path.join(ROOT, "data", "youtube-channels.json")
QUEUE = os.path.join(ROOT, "data", "yt-shorts-queue.json")
PENDING = os.path.join(ROOT, "data", "pending-publish.json")
OUTBOX = os.path.join(ROOT, "data", "_outbox", "yt")
CHANNEL = "maeum"
BOOK_LINK = "https://litt.ly/moneyarchivelab"      # 리틀리 허브(실제 링크) — 책별 제휴 단축 링크가 나오면 이 값만 바꾼다
SEARCH_BASE = "https://www.coupang.com/np/search?q="
SHOP_URL = "https://wewinjps.github.io/nighthawk-command/shop.html"   # 도서·번역 명저 전자책 전체 목록(즉시 구매)
EBOOK_SHOP = SHOP_URL

# 장면 템포 — 훅 1.5초 → 팩트 → 여운 → 책 카드 → CTA (합계 40~46초)
SEC = {"hook": 1.6, "hook2": 2.2, "fact": 2.6, "twist": 2.8, "after": 3.4,
       "peak": 2.8, "cover": 3.6, "why": 3.2, "cta": 3.2, "close": 2.6}
KICKER = {"hook": "오늘의 책", "fact": "팩트", "after": "여운", "peak": "그래서",
          "cover": "책 소개", "why": "읽는 이유", "cta": "구입 경로", "close": ""}


def now() -> datetime:
    return datetime.now(KST)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                      # noqa: BLE001
        return default


def save(path, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def bank() -> dict:
    return load(BANK, {"books": []})


def state() -> dict:
    s = load(STATE, {})
    s.setdefault("schema", 1)
    s.setdefault("used", {})
    s.setdefault("series", 18)
    s.setdefault("last_ids", [])
    return s


def search_url(book: dict) -> str:
    return SEARCH_BASE + quote(str(book.get("search_q") or book.get("title") or "책"))


def _t(fact, i: int) -> str:
    try:
        return str(fact[i] or "")
    except (IndexError, TypeError):
        return ""


def pick(n: int = 1, category: str = "") -> list[dict]:
    """아직 안 쓴 책 → 오래된 책 순. 분류는 돌아가며 뽑아 한 주제가 몰리지 않게 한다."""
    b = bank().get("books") or []
    st = state()
    used = st.get("used") or {}
    last_ids = st.get("last_ids") or []
    pool = [x for x in b if not category or x.get("category") == category]
    if not pool:
        pool = b
    cats: dict[str, list] = {}
    for x in sorted(pool, key=lambda x: (int((used.get(x["id"]) or {}).get("count", 0)),
                                         str((used.get(x["id"]) or {}).get("last_at", "")))):
        cats.setdefault(x.get("category") or "기타", []).append(x)
    out: list[dict] = []
    order = [c for c in cats if c not in [y.get("category") for y in out]]
    rounds = 0
    while len(out) < n and rounds < 40:
        moved = False
        for c in list(cats):
            if len(out) >= n:
                break
            lst = [x for x in cats[c] if x["id"] not in (y["id"] for y in out)]
            if not lst:
                continue
            nxt = [x for x in lst if x["id"] not in last_ids] or lst
            out.append(nxt[0])
            moved = True
        rounds += 1
        if not moved:
            break
    if len(out) < n:                                       # 풀이 작으면 반복 순환
        i = 0
        while len(out) < n and pool:
            cand = pool[i % len(pool)]
            if cand["id"] not in (y["id"] for y in out):
                out.append(cand)
            i += 1
            if i > len(pool) * 3:
                break
    return out


def video_title(book: dict) -> str:
    t = str(book.get("video_title") or "").strip()
    if t:
        return t
    hook = re.sub(r"\s*\n\s*", " ", str(book.get("hook1") or "")).strip()
    return f"{hook} — {book.get('title')}"


def video_title_en(book: dict) -> str:
    t = str(book.get("video_title_en") or "").strip()
    if t:
        return t
    return f"{book.get('title_en') or book.get('title')} — {book.get('author')}"


def caption_ko(book: dict) -> str:
    facts = book.get("facts") or []
    lines = [video_title(book), "", str(book.get("one_line") or "").strip(), ""]
    for i, f in enumerate(facts[:3]):
        head = re.sub(r"\s*\n\s*", " ", _t(f, 0)).strip()
        lines.append(f"· {head}")
    lines += ["", f"책: {book.get('title')} ({book.get('author')}, {book.get('year')})"]
    eb = book.get("ebook") or {}
    if eb.get("title"):
        lines.append(f"전자책 바로 읽기: {eb.get('title')}")
    lines.append("구입 경로는 설명란 아래와 고정 댓글에 있습니다.")
    return "\n".join(x for x in lines if x is not None).strip()


def caption_en(book: dict) -> str:
    facts = book.get("facts") or []
    points = " ".join(_t(f, 2).strip().rstrip(".") + "." for f in facts[:3])
    return (f"{video_title_en(book)}\n\n{points}\n\nBook: {book.get('title_en') or book.get('title')} "
            f"by {book.get('author_en') or book.get('author')}. Purchase link in the description and the pinned comment.").strip()


def i18n(book: dict) -> dict:
    facts = book.get("facts") or []
    out = {"en": {"title": video_title_en(book), "description": caption_en(book)}}
    for code, idx in (("ja", 3), ("es", 4)):
        pts = "".join(_t(f, idx).strip().rstrip("。.") + "。 " if code == "ja" else _t(f, idx).strip().rstrip(".") + ". "
                      for f in facts[:3]).strip()
        title = {"ja": f"{book.get('title')} — {book.get('author')}",
                 "es": f"{book.get('title_en') or book.get('title')} — {book.get('author')}"}[code]
        tail = {"ja": "購入リンクは説明欄と固定コメントにあります。",
                "es": "El enlace de compra está en la descripción y en el comentario fijado."}[code]
        out[code] = {"title": title, "description": f"{pts}\n\n{tail}"}
    return out


def build_script(book: dict) -> dict:
    """책 1권 → 45초 숏폼 문안(장면 16개). 100% 자체 작성 요약·해설."""
    st = state()
    series = int(st.get("series") or 18) + 1
    stamp = now().strftime("%m%d")
    sid = f"mb-{book['id'].replace('bk-', '')}-{stamp}-{series}"
    facts = (book.get("facts") or [])[:6]
    slides: list[dict] = []

    slides.append({"kicker": KICKER["hook"], "head": book.get("hook1"), "sub": "",
                   "en": video_title_en(book).split(" — ")[0][:72],
                   "ja": _t(facts[0], 3) if facts else "", "es": _t(facts[0], 4) if facts else "",
                   "sec": SEC["hook"], "kind": "hook"})
    slides.append({"kicker": "", "head": book.get("hook2"), "sub": "",
                   "en": (_t(facts[0], 2) if facts else "")[:80],
                   "ja": _t(facts[1], 3) if len(facts) > 1 else "", "es": _t(facts[1], 4) if len(facts) > 1 else "",
                   "sec": SEC["hook2"], "kind": "hook"})
    n_fact = len(facts)
    for i, f in enumerate(facts):
        slides.append({"kicker": f"{KICKER['fact']} {i + 1}",
                       "head": _t(f, 0), "sub": _t(f, 1), "en": _t(f, 2),
                       "ja": _t(f, 3), "es": _t(f, 4), "sec": SEC["fact"]})
    tw = book.get("twist") or ["", "", "", "", ""]
    slides.append({"kicker": "반전", "head": _t(tw, 0), "sub": _t(tw, 1), "en": _t(tw, 2),
                   "ja": _t(tw, 3), "es": _t(tw, 4), "sec": SEC["twist"]})
    for a in (book.get("after") or [])[:3]:
        slides.append({"kicker": KICKER["after"], "head": _t(a, 0), "sub": _t(a, 1), "en": _t(a, 2),
                       "ja": _t(a, 3), "es": _t(a, 4), "sec": SEC["after"]})
    pk = book.get("peak") or ["", "", "", "", ""]
    slides.append({"kicker": KICKER["peak"], "head": _t(pk, 0), "sub": _t(pk, 1), "en": _t(pk, 2),
                   "ja": _t(pk, 3), "es": _t(pk, 4), "sec": SEC["peak"]})
    cover_head = str(book.get("title") or "")
    slides.append({"kicker": KICKER["cover"], "head": cover_head, "sub": f"{book.get('author')}",
                   "en": "구매 링크 · 설명란 & 고정 댓글", "ja": "購入リンクは説明欄と固定コメント",
                   "es": "Enlace en la descripción y comentario fijado", "kind": "cover", "sec": SEC["cover"]})
    why = book.get("why") or ["", "", "", "", ""]
    slides.append({"kicker": KICKER["why"], "head": _t(why, 0), "sub": _t(why, 1), "en": _t(why, 2),
                   "ja": _t(why, 3), "es": _t(why, 4), "sec": SEC["why"]})
    cta = book.get("cta") or ["", "", "", "", ""]
    slides.append({"kicker": KICKER["cta"], "head": _t(cta, 0), "sub": _t(cta, 1), "en": _t(cta, 2),
                   "ja": _t(cta, 3), "es": _t(cta, 4), "sec": SEC["cta"]})
    # ── 구매 CTA 장면(2026-12-14 대표 지시) ────────────────────────────
    #   "책하고 연동해서 바로 판매도 이루어질 수 있게" — 영상 안에서 구입 동선을 한 번 더 닫는다.
    #   자체 전자책(book.ebook)이 있으면 그 상품을, 없으면 전체 전자책 목록(shop.html)을 가리킨다.
    eb = book.get("ebook") or {}
    slides.append({"kicker": "바로 구매",
                   "head": ("전자책으로\n바로 읽기" if eb.get("url") else "전자책으로\n더 읽기"),
                   "sub": "설명란 · 고정 댓글 링크 ↓",
                   "en": "Buy now — link in description & pinned comment" if eb.get("url") else "Instant ebook — link in description",
                   "ja": "購入は説明欄・固定コメントのリンクへ",
                   "es": "Compra ya: enlace en la descripción",
                   "sec": 2.6, "kind": "cta", "say": ""})
    cl = book.get("close") or ["", "", "", "", ""]
    slides.append({"kicker": KICKER["close"], "head": _t(cl, 0), "sub": _t(cl, 1), "en": _t(cl, 2),
                   "ja": _t(cl, 3), "es": _t(cl, 4), "sec": SEC["close"]})

    # ── 읽는 말(say)과 자막(head) 분리 ─────────────────────────────────
    #   화면 자막은 길어도 되지만, 입으로 읽는 문장은 8~15자로 끊어야
    #   중저음·느린 호흡이 살고 45초를 넘기지 않는다. say 가 없으면 head 를 읽되,
    #   팩트 4번째부터와 여운 2번째부터는 침묶(숨 고르기)으로 두어 말이 몰리지 않게 한다.
    says = book.get("say") or []
    fact_seen = after_seen = 0
    for i, sl in enumerate(slides):
        if i < len(says) and str(says[i] or "").strip():
            sl["say"] = str(says[i]).strip()
        elif says:
            sl["say"] = ""
        elif str(sl.get("kicker") or "").startswith(KICKER["fact"]):
            fact_seen += 1
            if fact_seen > 3:
                sl["say"] = ""
        elif str(sl.get("kicker") or "") == KICKER["after"]:
            after_seen += 1
            if after_seen > 1:
                sl["say"] = ""
        if sl.get("say") == "":
            sl["sec"] = 2.2 if str(sl.get("kicker") or "").startswith(KICKER["fact"]) else 2.6

    script = {
        "id": sid, "format": "book_fact_20s", "slide_sec": SEC["fact"], "narration": True,
        "book_id": book["id"], "book_title": book.get("title"), "book_author": book.get("author"),
        "book_search": search_url(book), "book_link": BOOK_LINK,
        "book_ebook": book.get("ebook") or {}, "book_shop": SHOP_URL,
        "series_no": series,
        "title": video_title(book)[:95], "title_en": video_title_en(book)[:95],
        "slides": slides,
        "caption": caption_ko(book), "caption_en": caption_en(book), "i18n": i18n(book),
        "themes": (book.get("themes") or ["books"]) + ["books"],
        "made_at": now().isoformat(timespec="seconds"),
    }
    return spoken(script)


def spoken(script: dict, ch_key: str = CHANNEL) -> dict:
    """대본을 태어날 때부터 '사람 말'로 — 화면 자막은 짧은 구절, 읽는 말은 입말(2026-12-15).

    전에는 `say` 를 비워 두고 화면 자막(head)을 그대로 읽어서 `~합니다/~입니다` 낭독이 됐다.
    LLM(무료 등급)이 1순위, 실패하면 human_voice 규칙 엔진으로 내려간다(둘 다 0원).
    """
    try:
        sys.path.insert(0, HERE)
        import human_voice as HV
    except Exception:                                      # noqa: BLE001 - 엔진이 없으면 옛 문안 그대로
        return script
    ch = (load(CONFIG, {}).get("channels") or {}).get(ch_key) or {}
    try:
        return HV.apply_to_script(script, ch)
    except Exception:                                      # noqa: BLE001
        return script


def script_seconds(script: dict) -> float:
    return round(sum(float(s.get("sec") or SEC["fact"]) for s in script.get("slides") or []), 2)


def install(script: dict, ch_key: str = CHANNEL) -> dict:
    """채널 설정(youtube-channels.json)의 scripts 에 문안을 넣는다(같은 id 는 교체)."""
    cfg = load(CONFIG, {})
    ch = (cfg.get("channels") or {}).get(ch_key)
    if not ch:
        return {"ok": False, "error": f"채널 없음: {ch_key}"}
    scripts = [s for s in (ch.get("scripts") or []) if s.get("id") != script["id"]]
    scripts.append(script)
    ch["scripts"] = scripts
    cfg["channels"][ch_key] = ch
    save(CONFIG, cfg)
    st = state()
    used = st.setdefault("used", {})
    rec = used.setdefault(script["book_id"], {"count": 0})
    rec["count"] = int(rec.get("count") or 0) + 1
    rec["last_at"] = now().isoformat(timespec="seconds")
    rec["script_id"] = script["id"]
    st["series"] = int(script.get("series_no") or st.get("series") or 0)
    st["last_ids"] = ([script["book_id"]] + [x for x in (st.get("last_ids") or []) if x != script["book_id"]])[:6]
    save(STATE, st)
    return {"ok": True, "script_id": script["id"], "scripts": len(scripts)}


def render(script_id: str) -> dict:
    import yt_channels as Y
    cfg = load(CONFIG, {})
    ch = (cfg.get("channels") or {}).get(CHANNEL) or {}
    script = next((s for s in (ch.get("scripts") or []) if s.get("id") == script_id), None)
    if not script:
        return {"ok": False, "error": f"문안 없음: {script_id}"}
    r = Y.make(CHANNEL, ch, script)
    if r.get("ok"):                                        # 사이드카 — 나중에 발행 패키지를 만들 때 그대로 쓴다
        try:
            save(os.path.join(os.path.dirname(r["video"]), "meta.json"),
                 {k: r.get(k) for k in ("title", "seconds", "durs", "narration", "comment",
                                        "tags", "hashtags", "desc", "verify", "book_title", "book_author",
                                        "slides")})
        except Exception:                                  # noqa: BLE001
            pass
    return r


def _hook_line(script: dict) -> str:
    for sl in script.get("slides") or []:
        if sl.get("kind") == "hook" or str(sl.get("kicker") or "") == KICKER["hook"]:
            return re.sub(r"\s*\n\s*", " ", str(sl.get("head") or "")).strip()
    return str(script.get("title") or "")


def _points(script: dict, n: int = 3) -> list[str]:
    out = []
    for sl in script.get("slides") or []:
        if str(sl.get("kicker") or "").startswith(KICKER["fact"]):
            out.append(re.sub(r"\s*\n\s*", " ", str(sl.get("head") or "")).strip())
    return out[:n]


def platform_copy(script: dict, made: dict) -> dict:
    """유튜브·인스타 릴스·틱톡·페북 릴스에 그대로 붙여넣는 문안."""
    link = BOOK_LINK
    search = script.get("book_search")
    title = made.get("title") or script.get("title")
    hook = _hook_line(script)
    pts = _points(script)
    tags_ko = " ".join(made.get("hashtags") or ["#책추천", "#책요약", "#Shorts"])
    disc = "※ 구입 링크는 제휴 링크이며, 구매 시 일정 수수료를 받을 수 있습니다. 가격·배송은 판매 페이지 기준입니다."
    return {
        "youtube": {
            "title": title,
            "description": made.get("desc") or "",
            "tags": made.get("tags") or [],
            "hashtags": made.get("hashtags") or [],
            "pinned_comment": made.get("comment") or "",
        },
        "instagram": {
            "caption": "\n".join([hook, "", *[f"· {p}" for p in pts], "",
                                  f"책: {script.get('book_title')} ({script.get('book_author')})",
                                  f"구입 링크는 프로필 링크에 있어요: {link}", "", tags_ko, disc]),
            "note": "릴스 캡션 링크는 눌리지 않는다 — 프로필 링크(리틀리)로 안내하고, 첫 댓글에 링크를 남긴다.",
            "first_comment": made.get("comment") or "",
        },
        "tiktok": {
            "caption": "\n".join([hook, "", *[f"· {p}" for p in pts], "",
                                  f"📚 {script.get('book_title')} · 프로필 링크",
                                  "#책추천 #북토크 #책요약 #자기계발 #shorts #booktok #fyp"]),
            "note": "틱톡 캡션 링크는 눌리지 않는다 — 프로필 링크 + 첫 댓글에 구입 경로.",
            "first_comment": made.get("comment") or "",
        },
        "facebook": {
            "caption": "\n".join([hook, "", *[f"· {p}" for p in pts], "",
                                  f"📚 {script.get('book_title')} ({script.get('book_author')})",
                                  f"구입: {link}", f"검색: {search}", "", tags_ko, disc]),
            "note": "페북 릴스는 본문 링크가 눌린다 — 설명란과 같은 링크를 쓴다.",
        },
    }


def package(script_id: str, out_root: str = "", folder: str = "") -> dict:
    """이미 만든 영상을 발행 패키지로 묶는다 — 영상·썸네일·자막 4개·플랫폼별 문안·대본."""
    import yt_channels as Y
    cfg = load(CONFIG, {})
    ch = (cfg.get("channels") or {}).get(CHANNEL) or {}
    script = next((s for s in (ch.get("scripts") or []) if s.get("id") == script_id), None)
    if not script:
        return {"ok": False, "error": f"문안 없음: {script_id}"}
    workdir = os.path.join(OUTBOX, CHANNEL, script_id)
    mp4 = os.path.join(workdir, f"{CHANNEL}-{script_id}.mp4")
    if not os.path.exists(mp4):
        return {"ok": False, "error": f"영상 없음: {mp4}"}
    side = load(os.path.join(workdir, "meta.json"), {}) or {}
    meta = Y._meta(ch, script)
    # 렌더 때 내레이션 길이에 맞춰 줄어든 장면이 있으면 그 장면으로 대본을 쓴다.
    if side.get("slides"):
        script = dict(script, slides=side["slides"])
    # 최신 문안(meta)이 우선 — 사이드카는 영상 실측값(초·검증·내레이션)만 덮어쓴다.
    made = {k: v for k, v in side.items() if k in ("seconds", "narration", "verify", "durs")}
    made.update(meta)
    made["video"] = mp4
    made["seconds"] = side.get("seconds") or Y.media_seconds(mp4)
    made.setdefault("title", meta.get("title"))
    made.setdefault("comment", meta.get("comment"))
    srt = write_srt(script, made)
    made["srt_files"] = srt
    q = queue_item(script, made, len((load(QUEUE, {"items": []}) or {}).get("items") or []))
    add_queue(q)
    pend = add_pending(pending_item(script, made, q))

    out_root = out_root or os.path.join(ROOT, "deliverables", f"book-shorts-{now():%Y-%m-%d}")
    if not folder:
        idx = 1 + len([d for d in os.listdir(out_root) if os.path.isdir(os.path.join(out_root, d))]) if os.path.isdir(out_root) else 1
        folder = os.path.join(out_root, f"{idx:02d}-{script['book_id'].replace('bk-', '')}")
    os.makedirs(os.path.join(folder, "captions"), exist_ok=True)
    shutil.copy2(mp4, os.path.join(folder, "video.mp4"))
    for code, p in srt.items():
        shutil.copy2(p, os.path.join(folder, "captions", f"{code}.srt"))
    # 썸네일 — 훅 장면과 책 카드 장면
    thumbs = {}
    # 책 카드 장면의 시작 시각을 장면 목록에서 계산(대충 뒤에서 자르면 CTA가 잡힌다).
    cover_at, tt = max(0.6, float(made.get("seconds") or 45) - 9), 0.0
    for i, sl in enumerate(script.get("slides") or []):
        dd = float((made.get("durs") or [])[i]) if i < len(made.get("durs") or []) else float(sl.get("sec") or SEC["fact"])
        if sl.get("kind") == "cover":
            cover_at = tt + dd * 0.55
            break
        tt += dd
    for label, at in (("thumb_hook", 0.6), ("thumb_cover", cover_at)):
        p = os.path.join(folder, f"{label}.png")
        subprocess.run([Y.ffmpeg(), "-v", "quiet", "-y", "-ss", f"{at:.2f}", "-i", mp4, "-frames:v", "1", p],
                       capture_output=True, timeout=120)
        if os.path.exists(p):
            thumbs[label] = p

    lines = []
    t = 0.0
    durs = made.get("durs") or []
    for i, sl in enumerate(script.get("slides") or []):
        d = float(durs[i]) if i < len(durs) else float(sl.get("sec") or SEC["fact"])
        head = re.sub(r"\s*\n\s*", " ", str(sl.get("head") or ""))
        say = Y.narration_text(sl) or "(침묵)"
        lines.append(f"{t:05.1f}~{t + d:05.1f} | {head}" + (f" / {sl.get('sub')}" if sl.get("sub") else "")
                     + f"\n        └ 내레이션: {say}")
        t += d
    script_md = "\n".join([f"# {made.get('title')}", "", f"책: {script.get('book_title')} · {script.get('book_author')}",
                            f"길이: {made.get('seconds')}초 · 9:16 1080×1920 · 내레이션 {json.dumps(made.get('narration') or {}, ensure_ascii=False)}",
                            "", "## 초 단위 대본 (화면 자막 / 내레이션)", "", *lines])
    with open(os.path.join(folder, "script.md"), "w", encoding="utf-8") as f:
        f.write(script_md + "\n")
    pc = platform_copy(script, made)
    with open(os.path.join(folder, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump({"script": script, "packaged": pc, "queue": q, "pending_id": pend.get("id")},
                  f, ensure_ascii=False, indent=1)
    with open(os.path.join(folder, "COPY-PASTE.md"), "w", encoding="utf-8") as f:
        f.write(f"# {made.get('title')}\n\n## 1) 유튜브 (마음백과 · 쇼츠)\n\n**제목**\n```\n{pc['youtube']['title']}\n```\n\n"
                f"**설명란**\n```\n{pc['youtube']['description']}\n```\n\n"
                f"**고정 댓글**\n```\n{pc['youtube']['pinned_comment']}\n```\n\n"
                f"**태그**\n```\n{', '.join(pc['youtube']['tags'])}\n```\n\n"
                f"## 2) 인스타 릴스\n\n```\n{pc['instagram']['caption']}\n```\n\n> {pc['instagram']['note']}\n\n"
                f"## 3) 틱톡\n\n```\n{pc['tiktok']['caption']}\n```\n\n> {pc['tiktok']['note']}\n\n"
                f"## 4) 페북 릴스\n\n```\n{pc['facebook']['caption']}\n```\n\n> {pc['facebook']['note']}\n")
    return {"ok": True, "folder": folder, "video": os.path.join(folder, "video.mp4"), "seconds": made.get("seconds"),
            "thumbs": thumbs, "srt": sorted(srt), "pending": pend.get("id"), "publish_at": q.get("publish_at")}



def queue_item(script: dict, made: dict, idx: int = 0) -> dict:
    """예약 시각 — 자정(00:10)부터 250분 간격(채널 최소 간격 240분 + 여유).

    같은 문안을 다시 패키징해도 예약 시각이 밀리지 않게 기존 값을 먼저 본다.
    """
    prev = next((x for x in (load(QUEUE, {"items": []}).get("items") or [])
                 if x.get("id") == script["id"]), None)
    base = (now() + timedelta(days=1)).replace(hour=0, minute=10, second=0, microsecond=0)
    if now().hour < 1:                                  # 이미 자정 직후 회차면 오늘 새벽 슬롯
        base = now().replace(hour=0, minute=10, second=0, microsecond=0)
    publish_at = (prev.get("publish_at") if prev and prev.get("publish_at")
                  else (base + timedelta(minutes=250 * idx)).isoformat(timespec="seconds"))
    return {
        "schema": 1,
        "id": script["id"],
        "book_id": script.get("book_id"), "book_title": script.get("book_title"),
        "channel": CHANNEL, "title": made.get("title") or script.get("title"),
        "video": made.get("video"), "seconds": made.get("seconds"),
        "ink": made.get("verify", {}).get("frame_ink"),
        "narration": made.get("narration"),
        "srt": made.get("srt_files") or {},
        "publish_at": publish_at if isinstance(publish_at, str) else publish_at.isoformat(timespec="seconds"),
        "status": "영상 완성 · 업로드 대기",
        "blocked": "채널 OAuth 토큰(YOUTUBE_REFRESH_TOKEN_MAEUM) 없으면 자동 업로드 불가 — 업로드 전 검증(dry-run)만 돈다",
        "links": {"book": BOOK_LINK, "search": script.get("book_search"),
                  "ebook": (script.get("book_ebook") or {}).get("url"), "shop": script.get("book_shop") or SHOP_URL},
        "created_at": now().isoformat(timespec="seconds"),
    }


def add_queue(item: dict) -> None:
    q = load(QUEUE, {"schema": 1, "items": []})
    items = [x for x in (q.get("items") or []) if x.get("id") != item["id"]] + [item]
    q["items"] = items[-200:]
    q["updated_at"] = now().isoformat(timespec="seconds")
    save(QUEUE, q)


PLATFORM_LABEL = {"youtube": "유튜브 업로드"}


def pending_item(script: dict, made: dict, queue: dict) -> dict:
    import yt_channels as Y
    cfg = load(CONFIG, {})
    ch = (cfg.get("channels") or {}).get(CHANNEL) or {}
    comment = made.get("comment") or ""
    rows = []
    t = 0.0
    for s in script.get("slides") or []:
        d = float(s.get("sec") or SEC["fact"])
        head = re.sub(r"\s*\n\s*", " ", str(s.get("head") or "")).strip()
        sub = re.sub(r"\s*\n\s*", " ", str(s.get("sub") or "")).strip()
        rows.append(f"{int(t) // 60}:{int(t) % 60:02d}~{int(t + d) // 60}:{int(t + d) % 60:02d}  "
                    + head + (f" / {sub}" if sub else ""))
        t += d
    body = "\n".join([
        f"**책** {script.get('book_title')} · {script.get('book_author')}",
        "**형식** 9:16 세로 1080×1920 · 약 45초 · 중앙 굵은 자막 2~3초 컷 · 사람 말 내레이션"
        f"(ko-KR-HyunsuMultilingualNeural, 장면마다 rate -12~0%, pitch -2Hz, 쉼 0.18~0.35초)",
        "**구성** 훅 1.5초 → 핵심 팩트 → 반전 → 여운 → 책 제목 카드 → CTA(고정 댓글 링크)",
        "",
        "**초 단위 대본**",
        *rows,
        "",
        "**설명란에 넣을 구입 경로**",
        (f"· 전자책 바로 구매: {(script.get('book_ebook') or {}).get('url')}" if (script.get("book_ebook") or {}).get("url") else "· 전자책·도서 전체 목록: " + str(script.get("book_shop") or SHOP_URL)),
        f"· 책 구입·목록: {BOOK_LINK}",
        f"· 쿠팡 도서 검색: {script.get('book_search')}",
        f"· 고지: {Y.BOOK_DISCLOSURE_KO}",
        "",
        "**고정 댓글에 그대로 붙여넣기**",
        comment or "(링크 없음)",
        "",
        "**자막 파일** ko · en · ja · es (srt 4개 동봉)",
        f"**해시태그** {' '.join(made.get('hashtags') or [])}",
        f"**검증** 프레임 글자 픽셀 {made.get('verify', {}).get('frame_ink')} · 길이 {made.get('seconds')}초 · "
        f"오디오 피크 {made.get('verify', {}).get('audio', {}).get('max_db')}dB",
        f"**예약** {queue.get('publish_at')} (KST) — 유튜브 채널 마음백과",
        "※ 이 카드의 구입 링크는 제휴(쿠팡 도서·동종 제휴)이며, 구매 시 일정 수수료를 받을 수 있습니다.",
    ])
    slot = int(now().strftime("%H%M"))
    pid = f"pp-{now():%Y%m%d}-{slot}-ytb-0-{script['id'][-6:]}"
    return {
        "id": pid, "created_at": now().isoformat(timespec="seconds"), "status": "대기",
        "platform": "유튜브 업로드", "platform_key": "youtube", "bundle": "책 소개 숏폼",
        "category": "youtube", "actor": "피클", "made_by": "나이트호크",
        "priority": 5, "urgent": False,
        "title": f"책 소개 숏폼 — {made.get('title') or script.get('title')}",
        "body": body, "tags": ["책추천", "책요약", script.get("book_title") or "", "Shorts"],
        "link": BOOK_LINK,
        "how": "YouTube Studio > 만들기 > 동영상 업로드 > 영상 선택 > 제목·설명 붙여넣기 > 자막 4개 업로드 > 고정 댓글 > 공개(예약)",
        "note": "설명란과 고정 댓글 링크가 같은지 확인 · 제휴 고지 유지",
        "source": f"book:{script.get('book_id')}", "publish_url": "", "done_at": "",
        "slot": slot, "deadline": queue.get("publish_at"), "stage": "발행",
        "badge": "[나이트] 책팩트→영상→예약",
    }


def add_pending(item: dict) -> dict:
    q = load(PENDING, {"schema": 1, "items": []})
    items = [x for x in (q.get("items") or [])
             if x.get("id") != item["id"] and x.get("source") != item.get("source")]
    items.insert(0, item)
    q["items"] = items
    q["count"] = len(items)
    q["pending"] = sum(1 for x in items if x.get("status") == "대기")
    q["updated_at"] = now().isoformat(timespec="seconds")
    save(PENDING, q)
    return {"ok": True, "id": item["id"], "pending": q["pending"]}


def write_srt(script: dict, made: dict) -> dict:
    import yt_channels as Y
    cfg = load(CONFIG, {})
    ch = (cfg.get("channels") or {}).get(CHANNEL) or {}
    base = os.path.dirname(made.get("video") or "")
    files = {}
    for code in ("ko", "en", "ja", "es"):
        srt = Y.caption_srt(ch, script, "" if code == "ko" else code)
        if not srt.strip():
            continue
        p = os.path.join(base, f"{script['id']}.{code}.srt")
        with open(p, "w", encoding="utf-8") as f:
            f.write(srt)
        files[code] = p
    return files


def produce(n: int = 1, do_render: bool = True, book_ids: list[str] | None = None) -> dict:
    out = []
    pool = bank().get("books") or []
    chosen = [b for bid in (book_ids or []) for b in pool if b.get("id") == bid]
    for i, book in enumerate(chosen or pick(n)):
        script = build_script(book)
        ins = install(script)
        rec = {"book": book["id"], "script": script["id"], "install": ins, "seconds": script_seconds(script)}
        if do_render:
            made = render(script["id"])
            rec["ok"] = made.get("ok")
            if made.get("ok"):
                made["srt_files"] = write_srt(script, made)
                q = queue_item(script, made, i)
                add_queue(q)
                rec["pending"] = add_pending(pending_item(script, made, q))
                rec["video"] = made.get("video")
                rec["title"] = made.get("title")
                rec["verify"] = made.get("verify")
                rec["narration"] = made.get("narration")
            else:
                rec["error"] = made.get("error")
                rec["stage"] = made.get("stage")
        out.append(rec)
        print(json.dumps(rec, ensure_ascii=False)[:1200])
    return {"ok": all(r.get("ok", True) for r in out), "items": out}


def main() -> int:
    ap = argparse.ArgumentParser(description="책 소개 숏폼 생산기")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--next", type=int, default=0)
    ap.add_argument("--install", type=int, default=0)
    ap.add_argument("--render", default="")
    ap.add_argument("--package", default="")
    ap.add_argument("--folder", default="", help="패키지 폴더(있으면 그 자리에서 갱신)")
    ap.add_argument("--produce", type=int, default=0)
    ap.add_argument("--book", action="append", default=[],
                    help="특정 책 id로 만들기(예: --book bk-shortlife). 여러 번 쓸 수 있다.")
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args()

    if a.list:
        st = state()
        rows = [{"id": b["id"], "title": b.get("title"), "category": b.get("category"),
                 "used": (st.get("used") or {}).get(b["id"], {}).get("count", 0)} for b in bank().get("books") or []]
        print(json.dumps({"books": rows, "series": st.get("series"),
                          "pool": len(rows), "unused": sum(1 for r in rows if not r["used"])},
                         ensure_ascii=False, indent=1))
        return 0
    if a.next:
        print(json.dumps([{"id": b["id"], "title": b.get("title"), "category": b.get("category")}
                          for b in pick(a.next)], ensure_ascii=False, indent=1))
        return 0
    if a.install:
        res = []
        for book in pick(a.install):
            s = build_script(book)
            res.append({"book": book["id"], "script": s["id"], "seconds": script_seconds(s), **install(s)})
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    if a.render:
        r = render(a.render)
        print(json.dumps({k: r.get(k) for k in ("ok", "video", "title", "seconds", "verify", "error", "stage")},
                         ensure_ascii=False, indent=1)[:3000])
        return 0 if r.get("ok") else 1
    if a.package:
        r = package(a.package, folder=a.folder)
        print(json.dumps(r, ensure_ascii=False, indent=1)[:3000])
        return 0 if r.get("ok") else 1
    if a.produce or a.book:
        return 0 if produce(a.produce or len(a.book), do_render=not a.no_render, book_ids=a.book).get("ok") else 1
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
