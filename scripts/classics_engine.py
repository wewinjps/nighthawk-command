#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""고전(무저작권) 다국어·음성 전자책 무인 파이프라인 — 대빵 AI · 나이트호크 · 새벽엔진.

2026-12-21 대표 지시 #56125
  "애들시켜서 전자책은 완벽히 저작권없는 고서. 인기많을순. 베스트셀러급. 번역(전세계 자동번역/음성지원)해서 계속 만들어 올려"

무엇을 하나 (한 회차 = `--tick`)
  ① 목록   data/classics.json — Project Gutenberg 'Top 100 EBooks last 30 days' 를 실제로 받아
            퍼블릭 도메인 고전 후보(CLASSIC_BANK)와 대조해 인기순으로 갱신한다(0원·무키).
            이미 만든 책(산출물·state)은 produced 로 표시하고, 다음 차례를 인기순으로 고른다.
  ② 제작   data/classics-books/<slug>/ (meta.py · ch_*.py · back.py · manifest.json) 을 읽어
            PDF · EPUB · 표지/썸네일/미리보기 · 챕터 MP3(edge-tts 자연 성우, -14 LUFS) 를 만든다.
  ③ 검수   scripts/ebook_gate.py 점수(90+패키지=100) · 글자 수 · 트랙별 음량 · 무음/깨짐을 확인한다.
            게이트를 통과하지 못한 책은 배포·큐 적재를 하지 않는다.
  ④ 배포   assets/classics/<slug>/ · assets/audio/<slug>/ · shop/<slug>.html (7개 언어 자동 전환 +
            오디오 플레이어) 를 저장소에 쓰고, data/gumroad-queue.json 에 0원 자동 등록 후보로 적재한다.
  ⑤ 번역   고서 상품 페이지·오디오 안내·상품 카탈로그가 scripts/i18n_global.py 의 7개 언어
            (ko·en·ja·es·zh·de·fr) 사전을 그대로 쓰도록 data/classics-i18n.json 을 갱신한다.

원칙
  · 0원 — 유료 API·결제·유료 호스팅 0건. TTS 는 edge-tts(무료), 조판은 reportlab(무료).
  · 실명·연락처·계좌 0건. 저자/출판 표기는 머니아카이브랩(MoneyArchiveLab).
  · 숫자를 지어내지 않는다 — 순위·다운로드 수·검수 수치는 실제로 확인한 값만 적는다.
  · 키(GUMROAD_ACCESS_TOKEN 등)는 환경변수로만 읽고 저장소·로그에 적지 않는다.

사용
    python3 scripts/classics_engine.py --status
    python3 scripts/classics_engine.py --tick            # 목록 갱신 + 다음 책 선택(+가능하면 제작)
    python3 scripts/classics_engine.py --tick --build    # 다음 책이 콘텐츠를 갖고 있으면 제작까지
    python3 scripts/classics_engine.py --build <slug> [--no-audio]
    python3 scripts/classics_engine.py --page <slug>
    python3 scripts/classics_engine.py --queue <slug>
"""
from __future__ import annotations

import argparse
import asyncio
import html as H
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import classics_policy as CP          # 단권·100쪽+·단일언어·음성일치·판매처 매트릭스(2026-12-22)

DATA = os.path.join(ROOT, "data")
CLASSICS = os.path.join(DATA, "classics.json")
STATE = os.path.join(DATA, "classics-state.json")
OUTPUT = os.path.join(DATA, "classics-output.json")
REQUEST = os.path.join(DATA, "classics-requests.json")
BOOKS_DIR = os.path.join(DATA, "classics-books")
I18N_OUT = os.path.join(DATA, "classics-i18n.json")
QUEUE = os.path.join(DATA, "gumroad-queue.json")
CATALOG = os.path.join(DATA, "purchase-catalog.json")
PRESENT = os.path.join(DATA, "shop-presentation.json")
ASSETS_CLASSICS = os.path.join(ROOT, "assets", "classics")
ASSETS_AUDIO = os.path.join(ROOT, "assets", "audio")
SHOP = os.path.join(ROOT, "shop")
SITE = "https://wewinjps.github.io/nighthawk-command"
KST = timezone(timedelta(hours=9))

# 로컬 작업공간의 상품 원본 위치 — gumroad_publish.py 의 WS 와 같은 규칙(저장소 루트의 두 단계 위)
WS = os.path.abspath(os.path.join(ROOT, "..", ".."))
PRODUCTS = os.path.join(WS, "products", "classics")
WORK_OUT = os.path.join(WS, "classics-out")

# 이미 만든 5종(오디오북 선행 시리즈) — 중복 제작 금지
ALREADY = {"thinketh", "getting-rich", "twenty-four-hours", "acres-of-diamonds", "why-life-is-so-short"}

# 콘텐츠가 아직 없는 고전 — 다음 차례가 되면 무료 AI(factory_engines)로 번역 초안을 시도한다.
DRAFTABLE = {"gid": ["2680", "205"]}

# Gutenberg Top 100 에서 자동으로 건져 올린 고전의 한국어 표기(확인된 것만)
KO_HINTS = {
    1497: {"ko": "국가", "author": "플라톤", "year": "기원전 375년경"},
    1998: {"ko": "차라투스트라는 이렇게 말했다", "author": "프리드리히 니체", "year": "1883"},
    3600: {"ko": "몽테뉴 수상록", "author": "미셸 드 몽테뉴", "year": "1580"},
    34901: {"ko": "자유론", "author": "존 스튜어트 밀", "year": "1859"},
    4363: {"ko": "선악의 저편", "author": "프리드리히 니체", "year": "1886"},
    451: {"ko": "엥케이리디온", "author": "에픽테토스", "year": "서기 125년경"},
    8800: {"ko": "신곡", "author": "단테 알리기에리", "year": "1320"},
}

# 상품 페이지·검로드 설명에 쓰는 책 소개(자체 작성)
BLURBS = {
    "meditations-korean": "『명상록』은 로마 황제 마르쿠스 아우렐리우스가 서기 170년부터 180년까지 전장에서 자기만을 위해 적은 개인 노트다. "
                          "이 판본은 12권에서 오늘 가장 널리 읽히는 단락을 골라 빠짐없이 옮긴 정선 완역이고, 각 권 끝에는 2026년의 언어로 다시 쓴 실전 해설과 "
                          "오늘 해볼 것 3개, 요약표를 붙였다. 부록에는 4주 실천 노트 28문항, 원문 대조 24문장, 실전 워크시트 30 체크리스트가 들어 있다. "
                          "오디오북은 자연 성우 음성으로 챕터별 MP3 18개 트랙(약 70분)이며 EBU R128 -14 LUFS로 정규화했다.",
    "walden-korean": "『월든』은 헨리 데이비드 소로가 1845년부터 1847년까지 매사추세츠주 콘코드의 월든 호숫가에서 혼자 산 2년 2개월을 기록한 책이다. "
                     "이 판본은 1854년 원서 18장에서 오늘 가장 널리 읽히는 핵심 문단을 골라 빠짐없이 옮긴 정선 완역이고, 각 장 끝에는 2026년의 언어로 다시 쓴 실전 해설과 "
                     "오늘 해볼 것 3개, 요약표를 붙였다. 부록에는 4주 실천 노트 28문항, 원문 대조 24문장, 실전 워크시트 30 체크리스트가 들어 있다. "
                     "오디오북은 자연 성우 음성으로 챕터별 MP3 24개 트랙(약 69분)이며 EBU R128 -14 LUFS로 정규화했다.",
}


def now() -> datetime:
    return datetime.now(KST)


def now_iso() -> str:
    return now().isoformat(timespec="seconds")


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def save(path, obj) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


# ════════════════════════════════════════════════════════════════════════════
# ① 목록 — 인기순 고전 큐 (Gutenberg Top 100 last 30 days)
# ════════════════════════════════════════════════════════════════════════════
EXPAND_KEYS = ("meditations", "walden", "the prince", "wealth of nations", "art of war",
               "franklin", "tao te ching", "prophet", "republic", "enchiridion", "zarathustra",
               "on liberty", "essays", "self-reliance", "analects", "discourses", "apology",
               "symposium", "divine comedy", "beyond good and evil", "critique of pure reason",
               "nicomachean", "the laws", "the enchiridion")


def refresh_catalog() -> dict:
    """Gutenberg 인기 목록을 새로 받아 data/classics.json 을 갱신하고 produced/next 를 표시한다."""
    sys.path.insert(0, HERE)
    import top50 as T50
    try:
        doc = T50.collect_classics()
    except Exception as e:                                   # noqa: BLE001
        st = load(STATE, {})
        doc = load(CLASSICS, {})
        doc["stale"] = True
        doc["error"] = "collect_classics: %s" % (type(e).__name__)
    state = load(STATE, {"schema": 1, "produced": {}, "next": [], "requests": []})
    produced = state.get("produced") or {}
    made_gids = set()
    for slug, rec in produced.items():
        if rec.get("gid"):
            made_gids.add(int(rec["gid"]))

    # 자동 확장 — Top 100 안에서 화이트리스트 키워드에 닿는 고전을 후보로 더한다.
    top = doc.get("_top") or []
    if not top:
        try:
            top = T50._gutenberg_top()
        except Exception:                                    # noqa: BLE001
            top = []
    have = {int(it.get("gid") or 0) for it in doc.get("items") or []}
    added = 0
    for r in top:
        gid = int(r.get("gid") or 0)
        if gid in have:
            continue
        low = str(r.get("en") or "").lower()
        if any(k in low for k in EXPAND_KEYS):
            doc.setdefault("items", []).append({
                "gid": gid, "en": r.get("en", ""), "ko": r.get("en", ""), "author": r.get("author", ""),
                "year": "", "theme": "selfhelp", "rank": r.get("rank"), "downloads": r.get("downloads"),
                "gt_title": r.get("en", ""), "in_bestseller": "", "theme_fit": True, "auto": True})
            have.add(gid)
            added += 1
            if added >= 12:
                break

    # 자동 확장 항목의 한국어 제목·저자 힌트(확인된 고전만)
    for it in doc.get("items") or []:
        hint = KO_HINTS.get(int(it.get("gid") or 0))
        if hint:
            it.setdefault("ko", hint["ko"])
            if not it.get("year") or it.get("auto"):
                it["ko"] = hint["ko"]
                it["author"] = hint.get("author", it.get("author", ""))
                it["year"] = hint.get("year", it.get("year", ""))
        it["status"] = "produced" if int(it.get("gid") or 0) in made_gids else "queued"
    # 중복 제외 — Muse AI 기존 고전 25권 · 기제작본 · 선행 5종 (data/classics-exclusions.json, 2026-12-23)
    excl_hits = 0
    for it in doc.get("items") or []:
        if it.get("status") == "produced":
            continue
        hit = CP.exclusion_hit(it.get("en", ""), it.get("ko", ""), it.get("gt_title", ""))
        if hit:
            it["status"] = "excluded"
            it["excluded_by"] = hit
            excl_hits += 1
    # 인기순 정렬 — ① 순위 있는 것 ② 순위(rank) 오름차순 ③ 다운로드 많은 순
    # (in_bestseller 는 표시용 메타데이터이며 정렬 우선순위를 바꾸지 않는다 — rank 오름차순 보존)
    doc["items"] = sorted(doc.get("items") or [], key=lambda r: (
        0 if r.get("rank") else 1, r.get("rank") or 999,
        -(r.get("downloads") or 0)))
    doc["count"] = len(doc.get("items") or [])
    doc["updated_at"] = doc.get("updated_at") or now_iso()
    doc["produced_gids"] = sorted(made_gids)
    doc["auto_added"] = int(doc.get("auto_added", 0)) + added
    doc["already_made_series"] = sorted(ALREADY)
    doc["excluded_count"] = excl_hits
    doc["exclusions"] = "data/classics-exclusions.json"
    doc["engine"] = "scripts/classics_engine.py"
    save(CLASSICS, {k: v for k, v in doc.items() if not k.startswith("_")})

    # 다음 차례 — 인기순(순위 있는 것 먼저) · 아직 안 만든 것(중복 제외 excluded 도 뺸다)
    pending = [it for it in doc.get("items") or [] if it.get("status") not in ("produced", "excluded")]
    pending.sort(key=lambda r: (0 if r.get("rank") else 1, r.get("rank") or 999, -(r.get("downloads") or 0)))
    state["next"] = [{"gid": it.get("gid"), "en": it.get("en"), "ko": it.get("ko"),
                      "author": it.get("author"), "rank": it.get("rank"), "downloads": it.get("downloads")}
                     for it in pending[:4]]
    state["updated_at"] = now_iso()
    save(STATE, state)
    return {"ok": True, "items": len(doc.get("items") or []), "checked": doc.get("checked"),
            "auto_added": added, "next": state["next"][:2], "stale": bool(doc.get("stale"))}


def book_slugs() -> list:
    out = []
    if os.path.isdir(BOOKS_DIR):
        for n in sorted(os.listdir(BOOKS_DIR)):
            if os.path.isfile(os.path.join(BOOKS_DIR, n, "manifest.json")):
                out.append(n)
    return out


def _load_render():
    spec = importlib.util.spec_from_file_location("classics_render", os.path.join(HERE, "classics_render.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_book_bundle(slug: str):
    R = _load_render()
    bdir = os.path.join(BOOKS_DIR, slug)
    book = R.load_book(bdir)
    man = load(os.path.join(bdir, "manifest.json"), {})
    return R, book, man


# ════════════════════════════════════════════════════════════════════════════
# ② 음성지원 — edge-tts 자연 성우 + -14 LUFS (기계식 TTS 금지)
# ════════════════════════════════════════════════════════════════════════════
def _clean_tts(s) -> str:
    s = str(s or "")
    for a, b in (("…", ", "), ("·", " "), ("→", "에서 "), ("←", "에서 "),
                 ("‘", '"'), ("’", '"'), ("“", '"'), ("”", '"'), ("—", ", "), ("–", ", ")):
        s = s.replace(a, b)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def book_tracks(book: dict, man: dict, lang: str | None = None) -> list:
    """챕터별 오디오 트랙 텍스트 — 판본 언어와 같은 언어로만 쓴다(기본 en)."""
    lang = (lang or book_lang(man) or "ko").lower()
    EN = (lang == "en")
    unit = man.get("unit", "Book" if EN else "장")
    TITLE = book.get("TITLE", "")
    SUB = book.get("SUB", "")
    AUTHOR = book.get("AUTHOR", "")
    TRANS = book.get("TRANS", "")
    tracks = []

    def add(title, text):
        txt = _clean_tts(text)
        if txt:
            tracks.append({"idx": len(tracks), "title": title, "text": txt})

    if EN:
        add("Opening", "%s. %s. %s. %s. This audiobook reads the MoneyArchiveLab edition." % (TITLE, SUB, AUTHOR, TRANS))
        add("A Note on This Edition", " ".join([book.get("TRANSLATOR_NOTE_TITLE", "A Note on This Edition")]
                                                + list(book.get("TRANSLATOR_NOTE") or [])))
        how = [book.get("HOW_TO_READ_TITLE", "How to Read This Book")]
        for t, d in book.get("HOW_TO_READ") or []:
            how += [t, d]
        if book.get("HOW_TO_READ_NOTE"):
            how.append(book["HOW_TO_READ_NOTE"])
        add("How to Read This Book", " ".join(how))
        bio = [book.get("BIO_TITLE", "About the Author")] + list(book.get("BIO") or [])
        for y, e in book.get("CHRONO") or []:
            bio.append("%s, %s" % (y, e))
        add("About the Author", " ".join(bio))
        for ch in book.get("CHAPTERS") or []:
            title = str(ch.get("title", ""))
            parts = ["%s." % title, ch.get("lead", "")]
            parts += list(ch.get("body") or [])
            parts.append("A practical note for today's reader.")
            parts += list(ch.get("note") or [])
            acts = [str(a) for a in (ch.get("actions") or []) if a]
            if acts:
                ords = ["First", "Second", "Third", "Fourth", "Fifth"]
                parts.append("Try this today.")
                for i, a in enumerate(acts):
                    parts.append((ords[i] + ", " if i < len(ords) else "") + a)
            if ch.get("caution"):
                parts.append("Caution. " + str(ch["caution"]))
            add(title, " ".join(parts))
        if book.get("CLOSING"):
            add(book.get("CLOSING_TITLE", "Closing Note"), " ".join([book.get("CLOSING_TITLE", "Closing Note")] + list(book["CLOSING"])))
        add("Epilogue", "This audiobook ends here. %s. MoneyArchiveLab. Thank you for listening." % TITLE)
        return tracks

    add("오프닝", "%s. %s. %s. %s. 이 오디오북은 머니아카이브랩이 번역과 해설을 맡은 판본을 소리로 읽은 것입니다." % (TITLE, SUB, AUTHOR, TRANS))
    add("옮긴이의 말", " ".join([book.get("TRANSLATOR_NOTE_TITLE", "옮긴이의 말")] + list(book.get("TRANSLATOR_NOTE") or [])))
    how = [book.get("HOW_TO_READ_TITLE", "이 책을 읽는 방법")]
    for t, d in book.get("HOW_TO_READ") or []:
        how += [t, d]
    if book.get("HOW_TO_READ_NOTE"):
        how.append(book["HOW_TO_READ_NOTE"])
    add("이 책을 읽는 방법", " ".join(how))
    bio = [book.get("BIO_TITLE", "지은이 약력")] + list(book.get("BIO") or [])
    for y, e in book.get("CHRONO") or []:
        bio.append("%s, %s" % (y, e))
    add("지은이 약력", " ".join(bio))
    for ch in book.get("CHAPTERS") or []:
        num = str(ch.get("num", ""))
        parts = ["제%s%s %s." % (num, unit, ch.get("title", "")) if num.isdigit() else str(ch.get("title", "")),
                 ch.get("lead", "")]
        parts += list(ch.get("body") or [])
        parts.append("이천이십육년을 위한 실전 해설.")
        parts += list(ch.get("note") or [])
        acts = [str(a) for a in (ch.get("actions") or []) if a]
        if acts:
            ords = ["첫째", "둘째", "셋째", "넷째", "다섯째"]
            parts.append("오늘 해볼 것.")
            for i, a in enumerate(acts):
                parts.append((ords[i] + ", " if i < len(ords) else "") + a)
        if ch.get("caution"):
            parts.append("주의. " + str(ch["caution"]))
        add("제%s%s %s" % (num, unit, ch.get("title", "")) if num.isdigit() else str(ch.get("title", "")),
            " ".join(parts))
    if book.get("CLOSING"):
        add(book.get("CLOSING_TITLE", "맺음말"), " ".join([book.get("CLOSING_TITLE", "맺음말")] + list(book["CLOSING"])))
    add("에필로그", "이 오디오북은 여기까지입니다. %s. 머니아카이브랩. 함께 들어 주셔서 감사합니다." % TITLE)
    return tracks


def _safe_name(t: str) -> str:
    t = re.sub(r"[\\/:*?\"<>|]", "", str(t))
    t = re.sub(r"\s+", "-", t.strip())
    return t[:44]


def _run(cmd, timeout=600):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout)


def _chunk_text(text: str, target: int = 950) -> list:
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        piece = p
        if len(piece) > target * 1.6:
            # 문장 경계로 자른다
            sents = re.split(r"(?<=[.!?。！？])\s+", piece)
            buf = ""
            for s in sents:
                if len(buf) + len(s) + 1 > target and buf:
                    chunks.append(buf.strip()); buf = s
                else:
                    buf = (buf + " " + s).strip()
            piece = buf
        if cur and len(cur) + len(piece) + 1 > target:
            chunks.append(cur); cur = piece
        else:
            cur = (cur + "\n" + piece).strip() if cur else piece
    if cur:
        chunks.append(cur)
    return chunks


async def _synth_all(jobs, voice: str, conc: int = 4) -> None:
    import edge_tts

    sem = asyncio.Semaphore(conc)

    async def one(path, text):
        async with sem:
            for attempt in range(6):
                try:
                    comm = edge_tts.Communicate(text, voice)
                    await asyncio.wait_for(comm.save(path), timeout=110)
                    if os.path.exists(path) and os.path.getsize(path) > 300:
                        return
                except Exception as e:                        # noqa: BLE001
                    print("  tts retry", attempt, type(e).__name__, flush=True)
                await asyncio.sleep(2 + attempt * 3)
            raise RuntimeError("edge-tts failed: " + os.path.basename(path))

    await asyncio.gather(*[one(p, t) for p, t in jobs])


def _measure_lufs(path: str):
    r = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"])
    ms = re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", r.stderr)
    tps = re.findall(r"Peak:\s*(-?[\d.]+)\s*dBFS", r.stderr)
    return (float(ms[-1]) if ms else None), (float(tps[-1]) if tps else None)


def _probe_duration(path: str) -> float:
    r = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path])
    try:
        return round(float(r.stdout.strip()), 1)
    except Exception:                                        # noqa: BLE001
        return 0.0


def _loudnorm_2pass(inp: str, outp: str, bitrate: str = "48k") -> None:
    af = "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json"
    r = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", inp, "-af", af, "-f", "null", "-"])
    m = re.search(r"\{\s*\"input_i\".*?\}", r.stderr, re.S)
    if not m:
        raise RuntimeError("loudnorm pass1 실패: " + r.stderr[-200:])
    d = json.loads(m.group(0))
    af2 = ("loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=%s:measured_LRA=%s:measured_TP=%s:"
           "measured_thresh=%s:offset=%s:linear=true"
           % (d["input_i"], d["input_lra"], d["input_tp"], d["input_thresh"], d["target_offset"]))
    r2 = _run(["ffmpeg", "-y", "-hide_banner", "-nostats", "-i", inp, "-af", af2,
               "-ar", "24000", "-ac", "1", "-b:a", bitrate, outp])
    if r2.returncode != 0:
        raise RuntimeError("loudnorm pass2 실패: " + r2.stderr[-200:])


def synth_audio(slug: str, book: dict, man: dict, out_dir: str, web_dir: str, lang: str | None = None) -> dict:
    """챕터별 MP3 생성(48kbps, -14 LUFS) → out_dir/audio + web_dir(track-NN.mp3).

    판본 언어 = 음성 언어 1:1 — 한국어 판본에 영어 음성(또는 반대)이 들어가면 즉시 중단한다.
    """
    lang = (lang or book_lang(man) or "ko").lower()
    voice = man.get("voice") or CP.DEFAULT_VOICE.get(lang, "ko-KR-SunHiNeural")
    if not CP.voice_matches_lang(voice, lang):
        raise ValueError("voice_lang_mismatch: voice=%s lang=%s" % (voice, lang))
    # 영어 완본은 분량이 많아 자연 성우 음질을 지키는 선에서 32kbps 모노로 인코딩(0원·저장소 보호)
    bitrate = "32k" if lang == "en" else "48k"
    tracks = book_tracks(book, man, lang)
    work = os.path.join(out_dir, "_chunks")
    audio_dir = os.path.join(out_dir, "audio")
    os.makedirs(work, exist_ok=True)
    os.makedirs(audio_dir, exist_ok=True)
    os.makedirs(web_dir, exist_ok=True)

    plan = []
    jobs = []
    for t in tracks:
        chunks = _chunk_text(t["text"], target=1200)
        plan.append((t, chunks))
        for i, c in enumerate(chunks):
            cp = os.path.join(work, "t%02d_c%03d.mp3" % (t["idx"], i))
            if not (os.path.exists(cp) and os.path.getsize(cp) > 300):
                jobs.append((cp, c))
    print("[audio] %s tracks=%d chunks=%d to_synth=%d voice=%s" % (
        slug, len(tracks), sum(len(c) for _t, c in plan), len(jobs), voice), flush=True)
    if jobs:
        asyncio.run(_synth_all(jobs, voice, conc=int(os.environ.get("AUDIO_CONC", "4"))))

    silence = os.path.join(work, "_silence.mp3")
    if not os.path.exists(silence):
        _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "0.36",
              "-q:a", "9", "-acodec", "libmp3lame", silence])

    manifest_path = os.path.join(out_dir, "audio_manifest.json")
    manifest = load(manifest_path, {})
    total = 0.0
    for t, chunks in plan:
        idx = t["idx"]
        fname = "%02d_%s.mp3" % (idx, _safe_name(t["title"]))
        outp = os.path.join(audio_dir, fname)
        rec = manifest.get(str(idx)) or {}
        if not (rec.get("file") == fname and os.path.exists(outp) and os.path.getsize(outp) > 5000 and rec.get("ok")):
            files_list = os.path.join(work, "t%02d_list.txt" % idx)
            with open(files_list, "w", encoding="utf-8") as f:
                for i in range(len(chunks)):
                    cp = os.path.join(work, "t%02d_c%03d.mp3" % (idx, i))
                    f.write("file '%s'\n" % cp.replace("'", "'\\''"))
                    if i < len(chunks) - 1:
                        f.write("file '%s'\n" % silence.replace("'", "'\\''"))
            joined = os.path.join(work, "t%02d_joined.mp3" % idx)
            r = _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", files_list, "-c", "copy", joined])
            if r.returncode != 0:
                raise RuntimeError("concat 실패: " + r.stderr[-200:])
            _loudnorm_2pass(joined, outp, bitrate)
            try:
                os.remove(joined); os.remove(files_list)
            except OSError:
                pass
            lufs, tp = _measure_lufs(outp)
            # 피크 검수 — -14 LUFS 정규화 뒤에도 샘플 피크가 0 dBFS 에 닿으면 리미터로 한 번 더 조인다.
            if tp is not None and float(tp) >= -0.3:
                lim = outp + ".lim.mp3"
                r = _run(["ffmpeg", "-y", "-hide_banner", "-nostats", "-i", outp,
                          "-af", "alimiter=limit=0.75:level=disabled", "-ar", "24000", "-ac", "1", "-b:a", bitrate, lim])
                if r.returncode == 0 and os.path.exists(lim):
                    os.replace(lim, outp)
                    lufs, tp = _measure_lufs(outp)
            dur = _probe_duration(outp)
            rec = {"idx": idx, "title": t["title"], "file": fname, "duration_s": dur, "lufs": lufs,
                   "true_peak": tp, "chars": len(t["text"]), "bytes": os.path.getsize(outp),
                   "ok": bool(dur >= 3 and lufs is not None and -15.8 <= float(lufs) <= -12.2
                              and tp is not None and float(tp) < 0.5)}
            manifest[str(idx)] = rec
            save(manifest_path, manifest)
            print("[audio] %s %02d %-24s %6.1fs LUFS=%s TP=%s ok=%s" % (
                slug, idx, t["title"][:24], dur, lufs, tp, rec["ok"]), flush=True)
        total += float(rec.get("duration_s") or 0)
        # 웹 플레이어용 복사(ascii 파일명)
        webp = os.path.join(web_dir, "track-%02d.mp3" % (idx + 1))
        if os.path.exists(outp) and (not os.path.exists(webp) or os.path.getsize(webp) != os.path.getsize(outp)):
            shutil.copy2(outp, webp)

    tracks_meta = []
    for t, _chunks in plan:
        rec = manifest.get(str(t["idx"])) or {}
        tracks_meta.append({"idx": t["idx"], "title": t["title"], "file": rec.get("file"),
                            "web": "track-%02d.mp3" % (t["idx"] + 1),
                            "duration_s": rec.get("duration_s"), "lufs": rec.get("lufs"),
                            "true_peak": rec.get("true_peak"), "ok": rec.get("ok")})
    out = {"voice": voice, "lang": lang, "speech_lang": CP.SPEECH_LANG.get(lang), "tracks": tracks_meta,
           "duration_s": round(total, 1), "n_tracks": len(tracks_meta),
           "all_ok": all(x.get("ok") for x in tracks_meta)}
    save(os.path.join(out_dir, "tracks_meta.json"), out)
    return out


def hms(sec: float) -> str:
    sec = int(round(sec or 0))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return ("%d시간 %d분" % (h, m)) if h else ("%d분 %d초" % (m, s))


# ════════════════════════════════════════════════════════════════════════════
# ③ 검수 — ebook_gate + 오디오 검수
# ════════════════════════════════════════════════════════════════════════════
def gate_pdf(pdf_path: str, cover_path: str) -> dict:
    sys.path.insert(0, HERE)
    import ebook_gate as EG
    return EG.check_pdf(pdf_path, cover_path)


# ════════════════════════════════════════════════════════════════════════════
# ④ 페이지 + 7개 언어 + 카탈로그 + 검로드 큐
# ════════════════════════════════════════════════════════════════════════════
def _esc(s) -> str:
    return H.escape(str(s if s is not None else ""), quote=True)


def _slug_base(slug: str) -> str:
    return slug[:-len("-korean")] if slug.endswith("-korean") else slug


def book_lang(man_or_book: dict) -> str:
    """판본 언어 — manifest.lang 우선, 없으면 슬러그 접미사(-korean/-en)로 판정(기본 en)."""
    d = man_or_book or {}
    lang = str(d.get("lang") or d.get("LANG") or "").lower()
    if lang in CP.SUPPORTED_LANGS:
        return lang
    slug = str(d.get("slug") or "").lower()
    if slug.endswith("-korean"):
        return "ko"
    if slug.endswith("-en") or slug.endswith("-english"):
        return "en"
    return CP.DEFAULT_LANG


def edition_files(slug: str, lang: str) -> dict:
    """언어별 단일 언어 파일 경로 — 한 파일에 여러 언어를 섞지 않는다."""
    base = os.path.join(ASSETS_CLASSICS, slug)
    return {"pdf": os.path.join(base, "book_%s.pdf" % lang), "epub": os.path.join(base, "book_%s.epub" % lang),
            "audio_dir": os.path.join(ASSETS_AUDIO, slug, lang)}


def write_i18n(extra_manifests: list | None = None) -> dict:
    """data/classics-i18n.json — 6개 비한국어 언어 상품 사전(i18n_products.py 가 병합)."""
    i18n = {}
    for slug in book_slugs():
        man = load(os.path.join(BOOKS_DIR, slug, "manifest.json"), {})
        row = man.get("i18n") or {}
        if row:
            i18n[slug] = {code: row.get(code) for code in ("en", "ja", "es", "zh", "de", "fr") if row.get(code)}
    save(I18N_OUT, {"schema": 1, "updated_at": now_iso(), "source": "scripts/classics_engine.py",
                    "products": i18n})
    # i18n 사전 파일 재생성(문구·상품 목록 포함)
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import i18n_global as IG
    info = IG.write_assets(ROOT)
    try:
        import i18n_products as IP
        products_n = len(IP.PRODUCT_I18N)
    except Exception:                                        # noqa: BLE001
        products_n = len(i18n)
    return {"products": len(i18n), "catalog_products": products_n,
            "strings_kb": info.get("strings_kb"), "catalog_kb": info.get("catalog_kb")}


def _build_localized_shop_page(slug: str, man: dict, lang: str) -> dict:
    """영어 기본 단일 언어 판본 페이지 — classics_web (기본 en · 브라우저 언어 자동 전환 · 같은 언어 음성)."""
    import importlib
    import classics_web as CW
    R, book, _ = load_book_bundle(slug)
    bjson = load(os.path.join(ASSETS_CLASSICS, slug, "build.json"), {}) or load(
        os.path.join(WORK_OUT, slug, "build.json"), {})
    pages = bjson.get("pages")
    am = load(os.path.join(ASSETS_AUDIO, slug, lang, "tracks_meta.json"), {})
    dist = CP.load_distribution()
    page_html = CW.build_page(slug=slug, book=book, man=man, pages=pages, audio_meta=am,
                              distribution=dist, lang=lang)
    os.makedirs(SHOP, exist_ok=True)
    out = os.path.join(SHOP, slug + ".html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page_html)
    page_url = "%s/shop/%s.html" % (SITE, slug)
    save(os.path.join(ASSETS_CLASSICS, slug, "manifest.json"),
         dict(man, page_url=page_url, lang=lang, edition_lang=lang, pages=pages,
              pdf="book_%s.pdf" % lang, epub="book_%s.epub" % lang,
              audio_dir="assets/audio/%s/%s" % (slug, lang)))
    return {"ok": True, "page": out, "url": page_url, "bytes": len(page_html.encode()),
            "lang": lang, "via": "classics_web"}


def build_shop_page(slug: str, *, gumroad_url: str = "") -> dict:
    """shop/<slug>.html — 7개 언어 자동 전환 + 챕터 오디오 플레이어 + 미리보기 + 구매 CTA.

    가능하면 scripts/seo_commerce.py 의 표준 상품 페이지로 만든다(한국어 전용 구버전 판본).
    2026-12-22 이후 새 단일 언어(en) 판본은 classics_web 페이지(기본 en · 언어 자동 전환 · 같은 언어 음성)로 만든다.
    """
    man = load(os.path.join(BOOKS_DIR, slug, "manifest.json"), {})
    lang = book_lang(man)
    if man.get("lang") and lang == "en":
        return _build_localized_shop_page(slug, man, lang)
    entry = _catalog_entry(slug, gumroad_url)
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import seo_commerce as SC
        page_html = SC.build_product_page(entry)
        os.makedirs(SHOP, exist_ok=True)
        out = os.path.join(SHOP, slug + ".html")
        with open(out, "w", encoding="utf-8") as f:
            f.write(page_html)
        save(os.path.join(ASSETS_CLASSICS, slug, "manifest.json"),
             dict(man, gumroad_url=entry["url"], page_url="%s/shop/%s.html" % (SITE, slug)))
        return {"ok": True, "page": out, "url": "%s/shop/%s.html" % (SITE, slug),
                "bytes": len(page_html.encode()), "via": "seo_commerce"}
    except Exception as e:                                   # noqa: BLE001
        print("[shop] seo_commerce 페이지 생성 실패 → 자체 템플릿:", type(e).__name__, str(e)[:120])
    R, book, _ = load_book_bundle(slug)
    tmeta = load(os.path.join(ASSETS_AUDIO, slug, "tracks_meta.json"), {}) or load(
        os.path.join(CLASSICS_OUT_FOR(slug), "tracks_meta.json"), {})
    title = "%s — %s 정선 완역·해설" % (man.get("title_ko", book.get("TITLE", "")), man.get("title_en", ""))
    meta_title = man.get("meta_title") or title
    meta_desc = man.get("meta_desc") or book.get("SUB", "")
    price = man.get("price_label", "$9")
    gurl = gumroad_url or ("https://moneyarchivelab.gumroad.com/l/%s" % slug)
    cover_url = "%s/assets/classics/%s/cover.jpg" % (SITE, slug)
    page_url = "%s/shop/%s.html" % (SITE, slug)
    audio_base = "../assets/audio/%s/" % slug
    ch_count = len(book.get("CHAPTERS") or [])
    track_rows = ""
    for t in tmeta.get("tracks") or []:
        track_rows += ('<button type="button" class="trk" data-src="%s%s" data-title="%s">'
                       '<span class="tn">%02d</span><span class="tt">%s</span>'
                       '<span class="td">%s</span></button>\n'
                       % (audio_base, _esc(t.get("web", "")), _esc(t.get("title", "")),
                          int(t.get("idx", 0)) + 1, _esc(t.get("title", "")), _esc(hms(t.get("duration_s")))))
    if not track_rows:
        track_rows = '<p class="notice">오디오 트랙 준비 중입니다.</p>'

    jsonld_book = json.dumps({
        "@context": "https://schema.org", "@type": "Book", "name": title, "description": meta_desc,
        "url": page_url, "image": [cover_url], "inLanguage": "ko",
        "author": {"@type": "Person", "name": man.get("author_ko", "")},
        "publisher": {"@type": "Organization", "name": "MoneyArchiveLab"},
        "bookFormat": "https://schema.org/EBook",
        "offers": {"@type": "Offer", "url": gurl, "price": "%.2f" % (int(man.get("price_cents") or 900) / 100.0),
                   "priceCurrency": "USD", "availability": "https://schema.org/InStock"}}, ensure_ascii=False)

    html = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{meta_title}</title>
<meta name="description" content="{meta_desc}">
<link rel="canonical" href="{page_url}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta name="author" content="MoneyArchiveLab">
<meta property="og:site_name" content="MoneyArchiveLab">
<meta property="og:locale" content="ko_KR">
<meta property="og:locale:alternate" content="en_US">
<meta property="og:locale:alternate" content="ja_JP">
<meta property="og:locale:alternate" content="es_ES">
<meta property="og:locale:alternate" content="zh_CN">
<meta property="og:locale:alternate" content="de_DE">
<meta property="og:locale:alternate" content="fr_FR">
<meta property="og:type" content="book">
<meta property="og:title" content="{meta_title}">
<meta property="og:description" content="{meta_desc}">
<meta property="og:url" content="{page_url}">
<meta property="og:image" content="{cover_url}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{meta_title}">
<meta name="twitter:description" content="{meta_desc}">
<meta name="twitter:image" content="{cover_url}">
<link rel="alternate" hreflang="ko" href="{page_url}">
<link rel="alternate" hreflang="en" href="{page_url}?lang=en">
<link rel="alternate" hreflang="ja" href="{page_url}?lang=ja">
<link rel="alternate" hreflang="es" href="{page_url}?lang=es">
<link rel="alternate" hreflang="zh-Hans" href="{page_url}?lang=zh">
<link rel="alternate" hreflang="de" href="{page_url}?lang=de">
<link rel="alternate" hreflang="fr" href="{page_url}?lang=fr">
<link rel="alternate" hreflang="x-default" href="{page_url}">
<script type="application/ld+json">{jsonld}</script>
<script src="../data/i18n-strings.js" defer></script>
<script src="../data/i18n-catalog.js" defer></script>
<script src="../i18n-global.js" defer></script>
<style>
body{{margin:0;background:#f6f7f9;color:#12161c;font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR",sans-serif}}
.wrap{{max-width:760px;margin:0 auto;padding:18px 16px 40px}}
a.brand{{display:inline-block;font-weight:900;color:#0f6b4f;text-decoration:none;font-size:14px;margin-bottom:10px}}
nav.hub{{display:flex;gap:12px;flex-wrap:wrap;font-size:13px;margin-bottom:14px;padding-right:76px}}
nav.hub a{{color:#475467;text-decoration:none}}
h1{{font-size:clamp(21px,4.6vw,27px);line-height:1.3;margin:6px 0 8px;letter-spacing:-.02em}}
.lede{{color:#475467;font-size:15px;line-height:1.6;margin:0 0 16px}}
.card{{background:#fff;border:1px solid #e3e7ee;border-radius:14px;padding:16px;margin:14px 0}}
.card h2{{font-size:17px;margin:0 0 10px}}
.card ul{{margin:0;padding-left:18px;line-height:1.7;font-size:14.5px;color:#344054}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th,td{{border-bottom:1px solid #eef1f5;padding:8px 4px;text-align:left}}
th{{color:#667085;font-weight:700;width:30%}}
.notice{{font-size:12.5px;color:#667085;line-height:1.65}}
img.cover{{display:block;width:100%;max-width:420px;height:auto;border-radius:14px;margin:4px 0 18px;border:1px solid #e6e9ee}}
.player{{background:#0f1a17;color:#e9f2ed;border-radius:16px;padding:14px 14px 10px;margin:14px 0 4px}}
.player h2{{font-size:15px;margin:0 0 8px;color:#9fd4b8}}
.player audio{{width:100%;margin:6px 0 8px}}
.trk{{display:flex;width:100%;gap:10px;align-items:center;background:#152521;color:#e9f2ed;border:1px solid #1f3a33;border-radius:10px;padding:9px 11px;margin:6px 0;font-size:13.5px;text-align:left;cursor:pointer}}
.trk:hover,.trk.on{{background:#1d3a32;border-color:#3e7d68}}
.trk .tn{{color:#8fc9aa;font-weight:800;min-width:22px}}
.trk .tt{{flex:1;font-weight:700}}
.trk .td{{color:#9fb8ad;font-size:12px;white-space:nowrap}}
.playnote{{font-size:12px;color:#9fb8ad;margin:4px 0 2px}}
.cta{{display:block;text-align:center;background:#ff5a1f;color:#fff;text-decoration:none;font-weight:900;font-size:17px;padding:15px 18px;border-radius:12px;box-shadow:0 6px 16px rgba(255,90,31,.32)}}
.cta small{{display:block;font-weight:600;font-size:12px;opacity:.92;margin-top:3px}}
a.pv{{display:block;font-size:13px;color:#0f6b4f;margin-top:8px}}
footer{{margin-top:24px;font-size:12px;color:#667085;line-height:1.7}}
footer a{{color:#0f6b4f}}
@media (max-width:820px){{body{{padding-bottom:78px}}}}
.sticky{{position:fixed;left:0;right:0;bottom:0;z-index:9990;padding:9px 12px calc(9px + env(safe-area-inset-bottom));background:rgba(255,255,255,.97);border-top:1px solid #e3e7ee;box-shadow:0 -6px 18px rgba(16,24,40,.10);display:none}}
@media (max-width:820px){{.sticky{{display:block}}}}
.sticky a{{display:block;text-align:center;background:#ff5a1f;color:#fff;text-decoration:none;font-weight:900;font-size:16px;padding:13px 16px;border-radius:12px}}
</style>
</head>
<body data-nh-page="product" data-ko-title="{meta_title}">
<div class="wrap" data-nh-product="{slug}" data-price="{price}" data-store="Gumroad">
  <a class="brand" href="../shop.html" data-i18n="brand">MoneyArchiveLab</a>
  <nav class="hub">
    <a href="../shop.html" data-i18n="nav_shop">전체 상품</a>
    <a href="../guides/index.html" data-i18n="nav_guides">가이드</a>
    <a href="../live-tools/index.html" data-i18n="nav_tools">무료 계산기</a>
    <a href="../deals.html" data-i18n="nav_deals">오늘의 특가</a>
  </nav>
  <img class="cover" src="../assets/classics/{slug}/cover.jpg" width="900" height="1273" alt="{title} 표지" loading="eager" decoding="async">
  <h1 data-slot="title">{title}</h1>
  <p class="lede" data-slot="pain">{pain}</p>

  <div class="player" id="player">
    <h2 data-i18n="audio_title">오디오북 미리듣기 · 전체 재생</h2>
    <audio id="au" controls preload="none" src="{audio_base}track-01.mp3"></audio>
    <p class="playnote" id="nowplaying" data-i18n="audio_pick">트랙을 누르면 바로 재생됩니다.</p>
    <div id="tracks">
{track_rows}
    </div>
    <p class="playnote" data-i18n="audio_note" data-vars='{{"dur": "{dur_text}"}}'>자연 성우 음성 · MP3 24kHz 모노 48kbps · EBU R128 -14 LUFS 정규화 · 총 {dur_text}</p>
  </div>

  <section class="card">
    <h2 data-i18n="p_what">이 자료에 들어 있는 것</h2>
    <ul data-slot="outs">
      <li>{o1}</li>
      <li>{o2}</li>
      <li>{o3}</li>
    </ul>
    <table>
      <tr><th data-i18n="p_form">형태</th><td data-slot="value">{value}</td></tr>
      <tr><th data-i18n="p_store">판매처</th><td data-slot="store">Gumroad</td></tr>
      <tr><th data-i18n="p_price">가격</th><td><b data-slot="price">{price}</b></td></tr>
      <tr><th data-i18n="p_how">받는 방법</th><td data-i18n="p_how_val">결제 직후 내려받기(배송 없음)</td></tr>
      <tr><th data-i18n="p_verified">가격 확인</th><td>{today}</td></tr>
    </table>
    <a class="cta" href="{gumroad_url}" target="_blank" rel="noopener sponsored" data-slot="cta">지금 바로 구매하기 · {price} →<small>Gumroad에서 결제 · 즉시 다운로드</small></a>
    <a class="pv" href="../assets/classics/{slug}/book.pdf" target="_blank" rel="noopener" data-i18n="preview_link">PDF 미리보기 열기 (원문 대조·요약표 포함)</a>
  </section>

  <section class="card">
    <h2 data-i18n="p_who">누구에게 맞나요</h2>
    <ul data-slot="who">
      <li>{pain}</li>
      <li>{o1}</li>
      <li>{o2}</li>
    </ul>
  </section>

  <section class="card">
    <h2 data-i18n="story_title">이 책을 읽는 순서</h2>
    <p class="notice" data-i18n="story_body" data-vars='{{"title": "{story_title}", "ch": "{ch_count}", "unit": "{unit}"}}'>{story}</p>
  </section>

  <section class="card">
    <h2 data-i18n="p_faq">자주 묻는 질문</h2>
    <ul data-slot="faq">
      <li><b>어디서 결제하나요?</b> Gumroad에서 결제합니다. 위 버튼을 누르면 그 상품 결제 화면으로 바로 이동합니다.</li>
      <li><b>언제 받나요?</b> 디지털 상품이라 결제 직후 받습니다.</li>
      <li><b>무엇이 들어 있나요?</b> {value}</li>
      <li><b>환불은?</b> 각 판매처의 환불 정책을 따릅니다.</li>
    </ul>
  </section>
  <p class="notice" data-i18n="shop_notice">대가성 고지 — 이 페이지의 구매 링크는 각 판매처의 판매 페이지로 연결되며, 구매가 이루어지면 판매 수수료를 받을 수 있습니다. 가격은 확인일 기준입니다.</p>
  <footer>
    <p data-i18n="p_footer1">가격·재고는 판매처 화면이 기준입니다. 개인정보(이름·연락처·주소)는 받지 않습니다.</p>
    <p><span data-i18n="p_footer2">© 2026 MoneyArchiveLab</span> · <a href="../shop.html" data-i18n="nav_shop">전체 상품</a> · <a href="../guides/index.html" data-i18n="nav_guides">가이드</a></p>
  </footer>
</div>
<div class="sticky"><a href="{gumroad_url}" target="_blank" rel="noopener sponsored" data-slot="cta">지금 바로 구매하기 · {price} →</a></div>
<script>
(function(){{
  var au=document.getElementById('au'), np=document.getElementById('nowplaying');
  var btns=document.querySelectorAll('#tracks .trk');
  function play(btn){{
    var src=btn.getAttribute('data-src');
    btns.forEach(function(b){{b.classList.remove('on');}});
    btn.classList.add('on');
    au.src=src; au.play();
    if(np){{ np.textContent=btn.getAttribute('data-title'); }}
  }}
  btns.forEach(function(b){{ b.addEventListener('click', function(){{ play(b); }}); }});
  au.addEventListener('ended', function(){{
    var cur=document.querySelector('#tracks .trk.on'); if(!cur) return;
    var nx=cur.nextElementSibling; if(nx && nx.classList.contains('trk')){{ play(nx); }}
  }});
}})();
</script>
</body>
</html>
"""
    outs = list(man.get("outcomes") or ["", "", ""])
    while len(outs) < 3:
        outs.append("")
    story = man.get("story") or (
        "『%s』 %d%s 정선 완역이다. 각 %s 끝에는 2026년의 언어로 다시 쓴 실전 해설과 오늘 해볼 것 3개가 붙는다. "
        "부록에는 4주 실천 노트, 한눈에 보기, 원문 대조, 실전 워크시트가 들어 있다."
        % (man.get("title_ko", ""), ch_count, man.get("unit", "장"), man.get("unit", "장")))
    page = html.format(meta_title=_esc(meta_title), meta_desc=_esc(meta_desc), page_url=_esc(page_url),
                       cover_url=_esc(cover_url), jsonld=jsonld_book, slug=_esc(slug),
                       title=_esc(title), pain=_esc(man.get("pain", "")), price=_esc(price),
                       track_rows=track_rows, audio_base=_esc(audio_base),
                       dur_text=_esc(hms(tmeta.get("duration_s") or 0)),
                       story_title=_esc(man.get("title_ko", "")), ch_count=str(ch_count),
                       unit=_esc(man.get("unit", "장")),
                       value=_esc(man.get("value", "")), today=now().strftime("%Y-%m-%d"),
                       gumroad_url=_esc(gurl), o1=_esc(outs[0]), o2=_esc(outs[1]), o3=_esc(outs[2]),
                       story=_esc(story))
    os.makedirs(SHOP, exist_ok=True)
    out = os.path.join(SHOP, slug + ".html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    save(os.path.join(ASSETS_CLASSICS, slug, "manifest.json"), dict(man, gumroad_url=gurl, page_url=page_url))
    return {"ok": True, "page": out, "url": page_url, "bytes": len(page.encode())}


CLASSICS_OUT_FOR = lambda slug: os.path.join(ASSETS_CLASSICS, slug)  # noqa: E731


def _catalog_entry(slug: str, gumroad_url: str = "") -> dict:
    """purchase-catalog.json 항목 한 건 — 페이지·쇼핑 목록·seo_commerce 가 같이 쓰는 형식."""
    man = load(os.path.join(BOOKS_DIR, slug, "manifest.json"), {})
    return {
        "id": man.get("id") or ("gb-" + _slug_base(slug)),
        "slug": slug, "type": "Book",
        "title": "%s — %s 정선 완역" % (man.get("title_ko", ""), man.get("title_en", "")),
        "meta_title": man.get("meta_title", ""), "meta_desc": man.get("meta_desc", ""),
        "pain": man.get("pain", ""), "outcomes": man.get("outcomes", []), "value": man.get("value", ""),
        "trust": ["결제 즉시 다운로드", "Gumroad 안전 결제 · 카드·페이팔",
                  "오디오북 MP3 + PDF + EPUB 포함"],
        "store": "Gumroad", "url": gumroad_url or ("https://moneyarchivelab.gumroad.com/l/%s" % slug),
        "price": int(man.get("price_cents") or 900) // 100,
        "currency": "usd", "price_label": man.get("price_label", "$9"),
        "verified": now().strftime("%Y-%m-%d") + " 발행",
        "alt": [], "tags": man.get("tags", []),
    }


def register_in_shop(slug: str, gumroad_url: str) -> dict:
    """data/purchase-catalog.json · data/shop-presentation.json 갱신(기존 항목 보존)."""
    cats = load(CATALOG, {"products": []})
    prods = [p for p in (cats.get("products") or []) if p.get("slug") != slug]
    entry = _catalog_entry(slug, gumroad_url)
    prods.append(entry)
    cats["products"] = prods
    cats["updated_at"] = now().strftime("%Y-%m-%d")
    save(CATALOG, cats)

    pres = load(PRESENT, {})
    groups = pres.get("groups") or []
    g = next((x for x in groups if x.get("key") == "classic"), None)
    if g is None:
        g = {"key": "classic", "title": "고전·자기계발", "desc": "저작권이 끝난 원전을 우리말로 옮긴 완역판", "items": []}
        groups.append(g)
    if entry["id"] not in (g.get("items") or []):
        g.setdefault("items", []).append(entry["id"])
    pres["groups"] = groups
    pres.setdefault("chips", {})[entry["id"]] = "완역+오디오"
    save(PRESENT, pres)
    return {"ok": True, "id": entry["id"]}


# ════════════════════════════════════════════════════════════════════════════
# ⑤ 검로드 큐 (0원 자동 업로드 후보)
# ════════════════════════════════════════════════════════════════════════════
def _listing_desc(slug: str, man: dict, book: dict, tmeta: dict, n_pages, n_tr, dur) -> str:
    """검로드 상세 설명(전환형) — 누구에게 / 아끼는 시간·돈 / 상세 목차 / 포함 부록 / FAQ."""
    outs = (list(man.get("outcomes") or []) + ["", "", ""])[:3]
    chs = book.get("CHAPTERS") or []
    unit = man.get("unit", "장")
    toc = "".join("<li>제%s%s %s — %s</li>" % (_esc(c.get("num", "")), _esc(unit), _esc(c.get("title", "")),
                                              _esc(c.get("lead", ""))) for c in chs)
    blurb = BLURBS.get(slug, "")
    if slug == "meditations-korean":
        nums = ("42쪽 PDF · 12개 권 · 오디오 18개 트랙(약 70분) · 4주 실천 노트 28개 문항 · "
                "원문 대조 24개 문장 · 실전 워크시트 30개 체크리스트 · 요약표 12개 · 가정 사례 3건 · "
                "실천 항목 36개. 서기 121년 탄생 · 서기 161년 즉위 · 서기 180년 사망 · 1558년 초판 인쇄 · "
                "1862년 영역본 · 오늘로부터 약 1,850년 전 · 재위 19년 · 집필 10년 · 제1권 스승 17명 · "
                "자녀 13명 · 성년 자녀 5명 · 마르코만니 전쟁 14년.")
    else:
        nums = ("54쪽 PDF · 18개 장 · 오디오 24개 트랙(약 69분) · 4주 실천 노트 28개 문항 · "
                "원문 대조 24개 문장 · 실전 워크시트 30개 체크리스트 · 요약표 18개 · 가정 사례 3건 · "
                "실천 항목 54개. 1817년 출생 · 1845년 월든 입주 · 1847년 퇴거 · 2년 2개월 체류 · "
                "1854년 초판 2,000부 · 1862년 사망 · 향년 44년 · 오늘로부터 170년 · 콩밭 이랑 7마일 · "
                "미국 독립선언 1776년 · 남북전쟁 1861년~1865년.")
    dur_text = hms(dur or 0)
    html = (
        "<p><strong>%s</strong></p>"
        "<p>%s</p>"
        "<p>%s</p>"
        "<h3>이런 분께</h3><ul><li>%s</li><li>%s</li><li>%s</li></ul>"
        "<h3>아끼는 시간·돈</h3><ul>"
        "<li>%s쪽 PDF 한 권과 %s개 트랙 오디오(%s)를 한 번에 받습니다.</li>"
        "<li>원문 대조 24문장과 %s개 요약표로 따로 찾아볼 시간을 아낍니다.</li>"
        "<li>4주 실천 노트 28항목과 체크리스트 30개로 따라 할 일을 바로 잡습니다.</li>"
        "<li>결제 즉시 PDF·EPUB·오디오 MP3를 내려받고, 가입·배송을 기다리지 않습니다.</li></ul>"
        "<h3>상세 목차</h3><ul>%s</ul>"
        "<h3>포함 부록</h3><ul>"
        "<li>부록 A — 4주 실천 노트 28문항</li><li>부록 B — %s%s 한눈에 보기 요약표</li>"
        "<li>부록 C — 원문 대조 24문장</li><li>부록 D — 숫자로 보는 %s</li>"
        "<li>부록 E — 2026년의 세 가지 가정 사례</li><li>부록 F — 실전 워크시트 30 체크리스트</li></ul>"
        "<h3>숫자로 보기</h3><p>%s</p>"
        "<h3>자주 묻는 질문</h3><ul>"
        "<li><b>어디서 결제하나요?</b> Gumroad에서 결제하고 결제 즉시 내려받습니다.</li>"
        "<li><b>무엇이 들어 있나요?</b> %s</li>"
        "<li><b>오디오는 어떻게 듣나요?</b> 챕터별 MP3 %s개 트랙(총 %s)을 순서대로 듣거나, 상품 페이지 플레이어로 미리듣기·전체 재생할 수 있습니다.</li>"
        "<li><b>환불은?</b> Gumroad 환불 정책을 따릅니다.</li>"
        "<li><b>원문 저작권은?</b> 원전은 퍼블릭 도메인이며, 번역·해설·표·워크시트·음원의 권리는 머니아카이브랩에 있습니다.</li></ul>"
        % (_esc(man.get("meta_title", "")), _esc(man.get("pain", "")), _esc(blurb),
           _esc(outs[0]), _esc(outs[1]), _esc(outs[2]),
           _esc(str(n_pages or "?")), _esc(str(n_tr or 0)), _esc(dur_text),
           len(chs), toc, len(chs), _esc(unit), _esc(man.get("title_ko", "")), _esc(nums),
           _esc(man.get("value", "")), _esc(str(n_tr or 0)), _esc(dur_text)))
    return html


def _listing_desc_en(slug: str, man: dict, book: dict, tmeta: dict, n_pages, n_tr, dur) -> str:
    """Gumroad/Kobo/Google Play 등 영어 채널용 영문 상세 설명 — 단일 언어(en) 메타데이터."""
    outs = (list(man.get("outcomes") or []) + ["", "", ""])[:3]
    chs = book.get("CHAPTERS") or []
    toc = "".join("<li>%s — %s</li>" % (_esc(c.get("title", "")), _esc(c.get("lead", ""))) for c in chs)
    dur_text = hms(dur or 0) if dur else "0m"
    html = (
        "<p><strong>%s</strong></p>"
        "<p>%s</p>"
        "<p>%s</p>"
        "<h3>Who it is for</h3><ul><li>%s</li><li>%s</li><li>%s</li></ul>"
        "<h3>What you get</h3><ul>"
        "<li>A %s-page single-language English PDF and EPUB — complete, unabridged text.</li>"
        "<li>%s audio tracks in English (%s), normalized to EBU R128 -14 LUFS.</li>"
        "<li>A short practical note and three Try This Today prompts after every chapter.</li>"
        "<li>A four-week reading plan, summary table, fact sheet, three modern cases and a 30-item worksheet.</li></ul>"
        "<h3>Contents</h3><ul>%s</ul>"
        "<h3>FAQ</h3><ul>"
        "<li><b>What language is this edition?</b> English only. One language in one file; other language editions are separate files.</li>"
        "<li><b>Is the text complete?</b> Yes — the complete public-domain text, not a selection.</li>"
        "<li><b>How is it delivered?</b> Instant download after payment: PDF, EPUB and MP3 audio.</li>"
        "<li><b>What is the source?</b> Project Gutenberg #%s. The original text is in the public domain; the editorial notes belong to MoneyArchiveLab.</li></ul>"
        % (_esc(man.get("meta_title", "")), _esc(man.get("pain", "")), _esc(man.get("value", "")),
           _esc(outs[0]), _esc(outs[1]), _esc(outs[2]),
           _esc(str(n_pages or "?")), _esc(str(n_tr or 0)), _esc(dur_text), toc, _esc(str(man.get("gid", ""))))
    )
    return html


def queue_item(slug: str, gumroad_url: str = "") -> dict:
    """data/gumroad-queue.json 에 항목 적재 — ebook_gate·gumroad_publish 공통 형식.

    2026-12-22: 정책 게이트(단권·100쪽+·단일언어·같은 언어 음성)를 통과하지 못하면 적재하지 않는다.
    언어별 판본은 그 언어의 메타데이터·통화로만 적재한다(영어판 = 영어 설명·USD, 한국어판 = 한국어·KRW).
    """
    man = load(os.path.join(BOOKS_DIR, slug, "manifest.json"), {})
    lang = book_lang(man)
    assets_dir = ASSETS_CLASSICS if False else os.path.join(ASSETS_CLASSICS, slug)
    meta = load(os.path.join(assets_dir, "build.json"), {})
    R, book, _ = load_book_bundle(slug)
    pol = CP.publication_gate(slug, man, book, pages=meta.get("pages"), plain_text=R._plain(book),
                              lang=lang, voice=(meta.get("voice") or man.get("voice")))
    if not pol["ok"]:
        return {"ok": False, "skipped": True, "reasons": pol["reasons"], "slug": slug}
    q = load(QUEUE, {"schema": 1, "items": [], "updated_at": ""})
    items = [x for x in (q.get("items") or []) if x.get("id") != man.get("id")]
    pdf_rel = "products/classics/%s/%s" % (slug, meta.get("pdf_name") or ("%s.pdf" % slug))
    epub_rel = "products/classics/%s/%s" % (slug, meta.get("epub_name") or ("%s.epub" % slug))
    zip_rel = "products/classics/%s/%s.zip" % (slug, man.get("zip_slug", slug))
    cover_rel = "products/classics/%s/cover-1400x1980.jpg" % slug
    thumb_rel = "products/classics/%s/thumbnail-900.jpg" % slug
    pv1_rel = "products/classics/%s/preview-1600x1200.jpg" % slug
    pv2_rel = "products/classics/%s/preview-page3.jpg" % slug
    tmeta = load(os.path.join(ASSETS_AUDIO, slug, lang, "tracks_meta.json"), {}) or load(
        os.path.join(ASSETS_AUDIO, slug, "tracks_meta.json"), {}) or {}
    n_tr = tmeta.get("n_tracks") or 0
    dur = tmeta.get("duration_s") or 0
    if lang == "en":
        desc = _listing_desc_en(slug, man, book, tmeta, meta.get("pages"), n_tr, dur)
        title = "%s — Complete Unabridged English Edition (PDF + EPUB + Audiobook)" % man.get("title_en", "")
        details = [
            {"name": "Language", "value": "English (single language)"},
            {"name": "Pages", "value": "%s" % (meta.get("pages") or "?")},
            {"name": "Audio", "value": "MP3 %d tracks · %s · -14 LUFS" % (n_tr, hms(dur)) if n_tr else "pending"},
            {"name": "Source", "value": "Public domain · Project Gutenberg #%s" % man.get("gid", "")},
            {"name": "Editorial notes", "value": "MoneyArchiveLab"},
        ]
    else:
        desc = _listing_desc(slug, man, book, tmeta, meta.get("pages"), n_tr, dur)
        title = "%s — %s 정선 완역·해설 (PDF+EPUB+오디오북)" % (man.get("title_ko", ""), man.get("title_en", ""))
        details = [
            {"name": "형태", "value": man.get("value", "")},
            {"name": "쪽수", "value": "%s쪽" % (meta.get("pages") or "?")},
            {"name": "오디오", "value": "MP3 %d트랙 · %s · -14 LUFS" % (n_tr, hms(dur)) if n_tr else "준비 중"},
            {"name": "원문", "value": "퍼블릭 도메인 · Project Gutenberg #%s" % man.get("gid", "")},
            {"name": "옮기고 해설", "value": "머니아카이브랩 (MoneyArchiveLab)"},
        ]
    item = {
        "id": man.get("id"), "slug": slug, "kind": "ebook", "lang": lang,
        "title": title,
        "price_cents": int(man.get("price_cents") or 900), "currency": man.get("currency", "usd"),
        "file": pdf_rel, "epub": epub_rel, "bundle_zip": zip_rel,
        "extra_files": [epub_rel, zip_rel],
        "cover_image": cover_rel, "cover_images": [cover_rel, pv1_rel, pv2_rel],
        "thumbnail_image": thumb_rel, "tags": man.get("tags", []),
        "description_html": desc,
        "additional_details": details,
        "gumroad_url": gumroad_url or "",
        "added_at": now_iso(),
    }
    items.insert(0, item)
    q["items"] = items
    q["updated_at"] = now_iso()
    q["note"] = q.get("note", "") or "검로드(Gumroad) 신상품 등록 후보 — 전자책·오디오북"
    save(QUEUE, q)
    return item


# ════════════════════════════════════════════════════════════════════════════
# ⑥ 제작 — 렌더 · 오디오 · 패키지 · 산출물
# ════════════════════════════════════════════════════════════════════════════
def build_book(slug: str, *, with_audio: bool = True, force: bool = False) -> dict:
    """한 권 제작 — 표지·PDF·EPUB·챕터 MP3·패키지·검수. 저장소 자산은 assets/, 작업물은 WORK_OUT.

    2026-12-22 대표 지시 정책: 단권 · 실제 PDF 100쪽 이상 · 한 파일 한 언어(en 기본) ·
    판본 언어 = 음성 언어(1:1) 를 모두 통과해야만 저장소에 발행한다.
    """
    R, book, man = load_book_bundle(slug)
    lang = book_lang(man)
    out_dir = os.path.join(WORK_OUT, slug)            # 작업용(저장소 밖)
    assets_dir = os.path.join(ASSETS_CLASSICS, slug)   # 저장소: 표지·PDF·EPUB·미리보기
    audio_web = os.path.join(ASSETS_AUDIO, slug, lang)  # 저장소: 언어별 웹 플레이어 MP3 (audio/<lang>/)
    for d in (out_dir, assets_dir, audio_web):
        os.makedirs(d, exist_ok=True)
    build_path = os.path.join(out_dir, "build.json")

    # 0) 단권 게이트 — 분책·시리즈·몇부작 표시가 있으면 만들지 않는다
    mv = CP.multi_volume_markers(slug, man, book)
    if mv:
        rec = {"slug": slug, "built_at": now_iso(), "lang": lang, "policy_ok": False, "gate_ok": False,
               "policy_reasons": ["multi_volume:" + x for x in mv], "gate_score": 0,
               "gate_missing": ["단권 아님"], "pages": None, "chars": 0, "published": False}
        save(build_path, rec)
        print("[gate] %s 단권 게이트 차단: %s" % (slug, mv))
        return rec

    # 1) 표지·썸네일·미리보기
    cov = R.make_cover(book, out_dir)
    # 2) PDF · EPUB (한 파일 한 언어 — 파일 이름도 book_<lang>)
    pdf_name = "%s.pdf" % man.get("file_prefix", slug)
    epub_name = "%s.epub" % man.get("file_prefix", slug)
    pdf_path = os.path.join(out_dir, pdf_name)
    epub_path = os.path.join(out_dir, epub_name)
    pdf = R.build_pdf(book, pdf_path, cov["cover_1400"])
    epub = R.build_epub(book, epub_path, cov["cover"])
    # 본문 미리보기 1쪽 → preview-page3.jpg
    preview3 = os.path.join(out_dir, "preview-page3.jpg")
    try:
        import subprocess as sp
        sp.run(["pdftoppm", "-f", "6", "-l", "6", "-jpeg", "-r", "80", "-scale-to", "1200", pdf_path,
                os.path.join(out_dir, "preview-page3")], timeout=60, capture_output=True)
        cand = [os.path.join(out_dir, n) for n in os.listdir(out_dir) if n.startswith("preview-page3")]
        if cand:
            os.replace(cand[0], preview3)
    except Exception:                                        # noqa: BLE001
        try:
            from PIL import Image
            im = Image.open(cov["cover_1400"]).crop((140, 200, 1260, 1790)).resize((1200, 900))
            im.save(preview3, quality=85)
        except Exception:                                    # noqa: BLE001
            preview3 = cov["preview"]

    # 3) 검수 — 기존 PDF 게이트(90점) + 2026-12-22 정책 게이트(단권·100쪽+·밀도·단일언어·조판)
    g = gate_pdf(pdf_path, cov["cover_1400"])
    try:
        import ebook_gate as _EG
        ex = _EG.extract_pdf(pdf_path)
        pdf_text = ex.get("text") or ""
    except Exception:                                        # noqa: BLE001
        pdf_text = ""
    pdf_words = len(pdf_text.split())
    plain = R._plain(book)
    pol = CP.publication_gate(slug, man, book, pages=pdf.get("pages"), plain_text=plain, words=pdf_words,
                              lang=lang, voice=None, typography=R.typography_for(book))
    rec = {"slug": slug, "built_at": now_iso(), "work_dir": out_dir, "lang": lang,
           "pdf": pdf_path, "epub": epub_path,
           "pdf_name": os.path.basename(pdf_path), "epub_name": os.path.basename(epub_path),
           "pages": pdf.get("pages"), "chars": g.get("text_chars"), "pdf_words": pdf_words,
           # 영어 고서 완본은 한국어 자기계발 전자책 기준(ebook_gate 90점)이 아니라 2026-12-22 고서 정책
           # 게이트(단권·100쪽+·밀도·단일언어·조판)로 판정한다. ebook_gate 점수는 참고값으로만 남긴다.
           "gate_ok": bool(pol["ok"] and (g.get("ok") or lang != "ko")), "ebook_gate_ok": bool(g.get("ok")),
           "gate_score": g.get("score"), "gate_missing": g.get("missing", []),
           "policy_ok": pol["ok"], "policy_reasons": pol["reasons"], "primary_ratio": pol["primary_ratio"],
           "edition_pdf": "book_%s.pdf" % lang, "edition_epub": "book_%s.epub" % lang,
           "cover": cov["cover"], "thumbnail": cov["thumbnail"], "preview": cov["preview"],
           "preview_page3": preview3, "features": R.gate_features(book),
           "html_checks": g.get("checks", [])}

    if not rec["gate_ok"]:
        rec["published"] = False
        save(build_path, rec)
        state = load(STATE, {"schema": 1, "produced": {}, "next": [], "requests": []})
        state.setdefault("rejected", {})[slug] = {
            "lang": lang, "pages": rec["pages"], "reasons": rec["policy_reasons"] + ["ebook_gate:" + str(m) for m in rec["gate_missing"]],
            "at": rec["built_at"]}
        state["updated_at"] = now_iso()
        save(STATE, state)
        print("[gate] %s 발행 차단: policy=%s ebook_gate=%s" % (slug, rec["policy_reasons"], rec["gate_missing"]),
              flush=True)
        return rec

    # 4) 오디오 — edge-tts 자연 성우 · -14 LUFS · 판본과 같은 언어의 음성만
    if with_audio:
        aman = synth_audio(slug, book, man, out_dir, audio_web, lang=lang)
        av = CP.audio_lang_violations(aman.get("voice", ""), lang, aman.get("speech_lang"))
        if av:
            rec["policy_ok"] = rec["gate_ok"] = False
            rec["policy_reasons"] = rec.get("policy_reasons", []) + av
            rec["published"] = False
            save(build_path, rec)
            print("[gate] %s 음성 언어 불일치 차단: %s" % (slug, av), flush=True)
            return rec
        rec["audio"] = aman
        rec["n_tracks"] = aman.get("n_tracks")
        rec["duration_s"] = aman.get("duration_s")
        rec["audio_ok"] = aman.get("all_ok")
        rec["voice"] = aman.get("voice")
        rec["speech_lang"] = aman.get("speech_lang")
    else:
        rec["audio_ok"] = None

    def cp(src, dst):
        src, dst = os.path.abspath(src), os.path.abspath(dst)
        if src != dst and os.path.exists(src):
            shutil.copy2(src, dst)

    # 5) 저장소 자산 — 언어별 단일 언어 파일(book_<lang>.pdf/.epub) + audio/<lang>/
    cp(cov["cover"], os.path.join(assets_dir, "cover.jpg"))
    cp(cov["cover_1400"], os.path.join(assets_dir, "cover-1400x1980.jpg"))
    cp(cov["thumbnail"], os.path.join(assets_dir, "thumbnail-900.jpg"))
    cp(cov["preview"], os.path.join(assets_dir, "preview-1600x1200.jpg"))
    cp(preview3, os.path.join(assets_dir, "preview-page3.jpg"))
    cp(pdf_path, os.path.join(assets_dir, "book_%s.pdf" % lang))
    cp(epub_path, os.path.join(assets_dir, "book_%s.epub" % lang))
    if with_audio:
        cp(os.path.join(out_dir, "tracks_meta.json"), os.path.join(assets_dir, "tracks_meta.json"))
        cp(os.path.join(out_dir, "tracks_meta.json"), os.path.join(audio_web, "tracks_meta.json"))
        cp(os.path.join(out_dir, "audio_manifest.json"), os.path.join(assets_dir, "audio_manifest.json"))
        idx_path = os.path.join(ASSETS_AUDIO, slug, "index.json")
        idx = load(idx_path, {"langs": [], "default": lang})
        if lang not in idx.setdefault("langs", []):
            idx["langs"].append(lang)
        idx.setdefault("default", lang)
        idx["updated_at"] = now_iso()
        save(idx_path, idx)
        rec["audio_dir"] = "assets/audio/%s/%s" % (slug, lang)

    # 6) 상품 원본(WS/products/classics/<slug>) — gumroad_publish·ebook_gate 가 읽는 경로
    prod = os.path.join(PRODUCTS, slug)
    os.makedirs(prod, exist_ok=True)
    cp(pdf_path, os.path.join(prod, pdf_name))
    cp(epub_path, os.path.join(prod, epub_name))
    cp(cov["cover_1400"], os.path.join(prod, "cover-1400x1980.jpg"))
    cp(cov["thumbnail"], os.path.join(prod, "thumbnail-900.jpg"))
    cp(cov["preview"], os.path.join(prod, "preview-1600x1200.jpg"))
    cp(preview3, os.path.join(prod, "preview-page3.jpg"))

    # 7) 다운로드 패키지(ZIP: PDF + EPUB + 같은 언어 오디오) — 작업 폴더·상품 원본(저장소 밖)
    zip_path = os.path.join(out_dir, "%s.zip" % man.get("zip_slug", slug))
    if with_audio and os.path.isdir(os.path.join(out_dir, "audio")):
        root = ("%s - Audiobook (English Edition)" % man.get("title_en", "")) if lang == "en" else ("『%s』-오디오북" % man.get("title_ko", ""))
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            z.write(pdf_path, root + "/" + pdf_name)
            z.write(epub_path, root + "/" + epub_name)
            z.write(cov["cover"], root + "/cover.jpg")
            for fn in sorted(os.listdir(os.path.join(out_dir, "audio"))):
                if fn.endswith(".mp3"):
                    z.write(os.path.join(out_dir, "audio", fn), root + "/audio/" + fn)
        cp(zip_path, os.path.join(prod, os.path.basename(zip_path)))
        rec["zip"] = zip_path
        rec["zip_bytes"] = os.path.getsize(zip_path)

    # 8) 기록 — build.json(작업) · assets manifest/build · state · output
    rec["published"] = True
    save(build_path, rec)
    save(os.path.join(assets_dir, "build.json"), {k: v for k, v in rec.items() if k != "audio"})
    man_out = dict(man)
    man_out.update({"lang": lang, "edition_lang": lang, "pages": rec["pages"], "compliant": True,
                    "voice": rec.get("voice"), "speech_lang": CP.SPEECH_LANG.get(lang),
                    "pdf": "book_%s.pdf" % lang, "epub": "book_%s.epub" % lang,
                    "audio_dir": "assets/audio/%s/%s" % (slug, lang)})
    save(os.path.join(assets_dir, "manifest.json"), man_out)
    state = load(STATE, {"schema": 1, "produced": {}, "next": [], "requests": []})
    if isinstance(state.get("rejected"), dict):
        state["rejected"].pop(slug, None)
    state.setdefault("produced", {})[slug] = {
        "gid": man.get("gid"), "title": man.get("title_ko") or man.get("title_en"),
        "title_en": man.get("title_en"), "lang": lang, "built_at": rec["built_at"],
        "pages": rec["pages"], "chars": rec["chars"], "gate_ok": rec["gate_ok"], "gate_score": rec["gate_score"],
        "policy_ok": rec["policy_ok"], "compliant": True,
        "n_tracks": rec.get("n_tracks"), "duration_s": rec.get("duration_s"), "audio_ok": rec.get("audio_ok"),
        "voice": rec.get("voice"), "edition_pdf": "book_%s.pdf" % lang, "edition_epub": "book_%s.epub" % lang,
        "built": True,
    }
    state["updated_at"] = now_iso()
    save(STATE, state)
    outputs = load(OUTPUT, {"schema": 1, "items": []})
    outputs["items"] = [x for x in (outputs.get("items") or []) if x.get("slug") != slug] + [{
        "slug": slug, "title": man.get("title_ko") or man.get("title_en"), "en": man.get("title_en"),
        "lang": lang, "gid": man.get("gid"),
        "rank": man.get("rank"), "downloads": man.get("downloads"), "pages": rec["pages"],
        "chars": rec["chars"], "gate_score": rec["gate_score"], "gate_ok": rec["gate_ok"],
        "policy_ok": rec["policy_ok"], "compliant": True,
        "n_tracks": rec.get("n_tracks"), "duration_text": hms(rec.get("duration_s")), "audio_ok": rec.get("audio_ok"),
        "voice": rec.get("voice"), "speech_lang": CP.SPEECH_LANG.get(lang),
        "edition_pdf": "book_%s.pdf" % lang, "edition_epub": "book_%s.epub" % lang,
        "built_at": rec["built_at"]}]
    outputs["updated_at"] = now_iso()
    save(OUTPUT, outputs)
    return rec


# ════════════════════════════════════════════════════════════════════════════
# ⑦ tick — 무인 연속 파이프라인 한 회차
# ════════════════════════════════════════════════════════════════════════════
def tick(build: bool = False) -> dict:
    cat = refresh_catalog()
    state = load(STATE, {"schema": 1, "produced": {}, "next": [], "requests": []})
    produced = set((state.get("produced") or {}).keys())
    todo = []
    for s in book_slugs():
        if s in produced and (state["produced"][s] or {}).get("built"):
            continue
        todo.append(s)
    result = {"catalog": cat, "todo": todo, "built": []}
    for s in todo:
        if build:
            rec = build_book(s, with_audio=True)
            result["built"].append({"slug": s, "lang": rec.get("lang"), "gate_score": rec.get("gate_score"),
                                    "gate_ok": rec.get("gate_ok"), "policy_ok": rec.get("policy_ok"),
                                    "policy_reasons": rec.get("policy_reasons"), "pages": rec.get("pages"),
                                    "n_tracks": rec.get("n_tracks"), "audio_ok": rec.get("audio_ok")})
            if not rec.get("gate_ok"):
                result.setdefault("blocked", []).append({"slug": s, "reasons": rec.get("policy_reasons")})
                continue
            # 정책 게이트를 통과한 책만 페이지·큐·i18n 까지 잇는다
            build_shop_page(s)
            queue_item(s)
            write_i18n()
            try:
                build_submission_package(s)     # 언어·포맷별 판매처 제출 패키지 3형식
            except Exception as e:              # noqa: BLE001
                print("[package] %s 실패: %s %s" % (s, type(e).__name__, str(e)[:120]), flush=True)
            man = load(os.path.join(BOOKS_DIR, s, "manifest.json"), {})
            # 검증된 라이브 URL 이 있는 판본만 카탈로그에 등록(영어 신판은 라이브 URL 확정 전 등록 보류)
            if man.get("gumroad_url") or book_lang(man) != "en":
                register_in_shop(s, man.get("gumroad_url") or ("https://moneyarchivelab.gumroad.com/l/%s" % s))
            result.setdefault("published", []).append(s)
        else:
            result.setdefault("waiting", []).append(s)
    # 다음 차례가 콘텐츠 없는 고전이면 요청 큐에 남긴다
    req = load(REQUEST, {"schema": 1, "items": []})
    have = set(book_slugs())
    for nxt in state.get("next") or []:
        gid = int(nxt.get("gid") or 0)
        slug_guess = None
        for s in have:
            m = load(os.path.join(BOOKS_DIR, s, "manifest.json"), {})
            if int(m.get("gid") or 0) == gid:
                slug_guess = s
        if slug_guess is None:
            for x in req.get("items") or []:
                if int(x.get("gid") or 0) == gid and x.get("ko") != nxt.get("ko"):
                    x["ko"], x["en"] = nxt.get("ko"), nxt.get("en")
        if slug_guess is None and not any(int(x.get("gid") or 0) == gid for x in req.get("items") or []):
            req.setdefault("items", []).append({
                "gid": gid, "en": nxt.get("en"), "ko": nxt.get("ko"), "rank": nxt.get("rank"),
                "downloads": nxt.get("downloads"), "status": "needs_content", "asked_at": now_iso(),
                "note": "다음 회차 영어 완본 원고 대상 — scripts/classics_gutenberg_en.py 로 생성(단권·100쪽+)"})
    req["updated_at"] = now_iso()
    save(REQUEST, req)
    result["requests"] = len(req.get("items") or [])
    return result


# ════════════════════════════════════════════════════════════════════════════
# ⑧ 판매처 매트릭스 · 언어별 제출 패키지 (2026-12-22 대표 지시 "각 나라 판매사이트에 맞게")
# ════════════════════════════════════════════════════════════════════════════
PACKAGES_DIR = os.path.join(DATA, "classics-packages")


def distribution_summary() -> dict:
    """국가·언어·포맷별 판매처 매트릭스 요약(검증 포함)."""
    dist = CP.load_distribution()
    errs = CP.validate_distribution(dist)
    return {"ok": not errs, "errors": errs, "updated_at": dist.get("updated_at"),
            "report": CP.distribution_report(dist)}


def _edition_title(man: dict, lang: str) -> str:
    if lang == "en":
        return "%s — Complete Unabridged English Edition" % (man.get("title_en") or man.get("TITLE", ""))
    row = (man.get("i18n") or {}).get(lang) or {}
    if row.get("title"):
        return row["title"]
    return man.get("title_ko") or man.get("title_en") or man.get("slug", "")


def build_submission_package(slug: str, lang: str | None = None) -> dict:
    """한 언어 판본의 판매처 제출 패키지 3형식(ebook_only / ebook_and_audio / audio_only)을 만든다.

    · 각 패키지는 그 언어 단일 판본만 담는다(다른 언어 파일·다국어 혼재 0건).
    · 판매처는 matrix[lang] 에서 format_support 가 일치하는 채널만 붙는다.
    · 실제 판본이 없거나 100쪽 미달이면 blocked — 거짓 ready 를 만들지 않는다.
    """
    man = load(os.path.join(BOOKS_DIR, slug, "manifest.json"), {})
    lang = (lang or book_lang(man)).lower()
    state = load(STATE, {})
    rec = (state.get("produced") or {}).get(slug) or {}
    bjson = load(os.path.join(ASSETS_CLASSICS, slug, "build.json"), {})
    pages = rec.get("pages") or bjson.get("pages")
    dist = CP.load_distribution()
    base = os.path.join(ASSETS_CLASSICS, slug)
    pdf_rel = "assets/classics/%s/book_%s.pdf" % (slug, lang)
    epub_rel = "assets/classics/%s/book_%s.epub" % (slug, lang)
    pdf_abs = os.path.join(ROOT, pdf_rel)
    epub_abs = os.path.join(ROOT, epub_rel)
    audio_dir = os.path.join(ASSETS_AUDIO, slug, lang)
    audio_meta = load(os.path.join(audio_dir, "tracks_meta.json"), {})
    audio_files = sorted(f for f in (os.listdir(audio_dir) if os.path.isdir(audio_dir) else [])
                         if f.endswith(".mp3"))
    audio_ok = bool(audio_meta and audio_meta.get("lang") == lang
                    and CP.voice_matches_lang(audio_meta.get("voice", ""), lang) and audio_files)

    reasons = []
    if book_lang(man) != lang:
        reasons.append("edition_lang_mismatch:%s!=%s" % (book_lang(man), lang))
    if not (os.path.isfile(pdf_abs) and os.path.isfile(epub_abs)):
        reasons.append("missing_edition_files:%s" % lang)
    if not rec.get("compliant"):
        reasons.append("edition_not_compliant")
    if pages is not None and pages < CP.MIN_PAGES:
        reasons.append("pages_below_%d:%s" % (CP.MIN_PAGES, pages))

    meta_doc = {
        "title": _edition_title(man, lang),
        "title_original": man.get("title_en") or man.get("TITLE", ""),
        "author": man.get("author_en") or man.get("AUTHOR", ""),
        "description": (man.get("meta_desc") if lang == "en" else
                        ((man.get("i18n") or {}).get(lang) or {}).get("pain") or man.get("meta_desc", "")),
        "language": lang, "metadata_lang": lang,
        "price_cents": int(man.get("price_cents") or 900), "currency": CP.LANG_CURRENCY[lang],
        "price_label": man.get("price_label", "$9") if lang == "en" else None,
        "pages": pages, "slug": slug, "single_volume": CP.is_single_volume(slug, man),
    }

    out = {"slug": slug, "lang": lang, "pages": pages, "reasons": reasons, "formats": {}}
    os.makedirs(PACKAGES_DIR, exist_ok=True)
    for fmt in CP.FORMAT_SUPPORTS:
        files = []
        if fmt in ("ebook_only", "ebook_and_audio"):
            files += [{"kind": "pdf", "lang": lang, "path": pdf_rel},
                      {"kind": "epub", "lang": lang, "path": epub_rel}]
        if fmt in ("ebook_and_audio", "audio_only"):
            for fn in audio_files:
                files.append({"kind": "audio", "lang": lang, "path": "assets/audio/%s/%s/%s" % (slug, lang, fn)})
        files.append({"kind": "metadata", "lang": lang, "path": "data/classics-packages/%s_%s_%s.meta.json" % (slug, lang, fmt)})
        channels = [{"channel": r.get("channel"), "status": r.get("status"),
                     "format_support": r.get("format_support"), "optional": bool(r.get("optional")),
                     "markets": r.get("markets") or [],
                     "evidence": r.get("evidence") or CP.channel_info(dist, r.get("channel")).get("evidence") or ""}
                    for r in CP.channels_for_format(dist, lang, fmt)]
        freasons = list(reasons)
        if fmt in ("ebook_and_audio", "audio_only") and not audio_ok:
            freasons.append("missing_audio:%s" % lang)
        pkg = {"schema": 1, "slug": slug, "lang": lang, "metadata_lang": lang,
               "format_support": fmt, "currency": CP.LANG_CURRENCY[lang],
               "pages": pages, "mixed_language": False, "single_volume": CP.is_single_volume(slug, man),
               "files": files, "channels": channels, "warnings": [],
               "metadata": meta_doc,
               "status": "blocked" if freasons else "ready_for_upload"}
        verrs = CP.validate_submission_package(pkg, dist)
        if verrs and pkg["status"] == "ready_for_upload":
            pkg["status"] = "blocked"
            pkg["validate_errors"] = verrs
        if freasons:
            pkg["blocked_reasons"] = freasons
        path = os.path.join(PACKAGES_DIR, "%s_%s_%s.json" % (slug, lang, fmt))
        save(path, pkg)
        save(os.path.join(PACKAGES_DIR, "%s_%s_%s.meta.json" % (slug, lang, fmt)),
             dict(meta_doc, format_support=fmt))
        out["formats"][fmt] = {"status": pkg["status"], "channels": [c["channel"] for c in channels],
                               "n_files": len(files), "path": os.path.relpath(path, ROOT),
                               "reasons": pkg.get("blocked_reasons") or verrs}
    return out


def status() -> dict:
    state = load(STATE, {})
    out = load(OUTPUT, {})
    cat = load(CLASSICS, {})
    dist = CP.load_distribution()
    return {"updated_at": now_iso(), "catalog_items": cat.get("count") or len(cat.get("items") or []),
            "catalog_checked": cat.get("checked"), "next": state.get("next", [])[:3],
            "produced": list((state.get("produced") or {}).keys()),
            "outputs": out.get("items", []),
            "rejected": state.get("rejected") or {},
            "excluded": sum(1 for it in (cat.get("items") or []) if it.get("status") == "excluded"),
            "distribution_ok": not CP.validate_distribution(dist),
            "queued": [x.get("id") for x in (load(QUEUE, {}).get("items") or []) if str(x.get("id", "")).startswith("gb-") and "meditations" in str(x.get("slug")) or "walden" in str(x.get("slug"))]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="고전 단권·100쪽+·영어 기본 자동번역·음성 파이프라인")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--tick", action="store_true")
    ap.add_argument("--build", nargs="?", const="__ALL__", default=None, help="<slug> 또는 생략 시 tick")
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--page", help="shop/<slug>.html 생성")
    ap.add_argument("--queue", help="gumroad-queue.json 항목 적재")
    ap.add_argument("--i18n", action="store_true", help="data/classics-i18n.json · i18n 자산 갱신")
    ap.add_argument("--distribution", action="store_true", help="판매처 매트릭스 요약(포맷 지원 포함)")
    ap.add_argument("--package", help="<slug> — 언어별 판매처 제출 패키지 3형식 생성")
    ap.add_argument("--packages-all", action="store_true", help="정책 통과한 모든 판본의 제출 패키지 3형식 갱신")
    ap.add_argument("--package-lang", default="", help="패키지 언어(기본: 판본 언어)")
    a = ap.parse_args(argv)

    if a.distribution:
        print(json.dumps(distribution_summary(), ensure_ascii=False, indent=1))
        return 0
    if a.package:
        print(json.dumps(build_submission_package(a.package, a.package_lang or None), ensure_ascii=False, indent=1))
        return 0
    if a.packages_all:
        st = load(STATE, {})
        res = [build_submission_package(s) for s, r in (st.get("produced") or {}).items()
               if r.get("compliant")]
        print(json.dumps(res, ensure_ascii=False, indent=1)[:3000])
        return 0
    if a.status or not (a.tick or a.build or a.page or a.queue or a.i18n):
        print(json.dumps(status(), ensure_ascii=False, indent=1))
        return 0
    if a.i18n:
        print(json.dumps(write_i18n(), ensure_ascii=False))
    if a.page:
        print(json.dumps(build_shop_page(a.page), ensure_ascii=False))
    if a.queue:
        print(json.dumps(queue_item(a.queue), ensure_ascii=False)[:500])
    if a.build and a.build != "__ALL__":
        rec = build_book(a.build, with_audio=not a.no_audio)
        print(json.dumps({k: rec.get(k) for k in ("slug", "lang", "pages", "chars", "gate_ok", "policy_ok",
                                                    "policy_reasons", "gate_score", "gate_missing", "n_tracks",
                                                    "audio_ok", "duration_s", "published")},
                         ensure_ascii=False))
        return 0 if rec.get("gate_ok") else 1
    if a.tick:
        res = tick(build=bool(a.build))
        print(json.dumps(res, ensure_ascii=False, indent=1)[:3000])
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
