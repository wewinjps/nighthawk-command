#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🏆 공모전 자동 발굴(Scout) — 국내+전세계 사이트를 실제로 열어 후보를 모으고
   `data/dawn-contests.json` 에 **status=candidate** 로만 넣는다(자동 제작·제출 금지).

2026-12-16 대표 지시
  #43303 "공모전 계속하자. 전세계공모전 하나도 빠짐없이 들고와라"
  #43314 "사이트 더 디벼라. 있는건 최대한 다하자"
  #43281 "공모전을 계속 발굴해서 모든 앱들 가동시켜라"

왜 이렇게 만드나
  · 사이트가 30곳이 넘는다. 하나가 막혀도(403·JS 렌더) 나머지는 계속 돌아야 한다 → 소스별 try/catch,
    소스별 결과(HTTP 코드·추출 건수·실패 사유)를 `data/contest-scout-report.json` 에 남긴다.
  · 자동으로 긁은 제목·마감은 **틀릴 수 있다**. 그래서 후보는 `candidate` 이고, 요강 원문·권리 조항을
    사람(또는 에이전트)이 확인한 뒤에만 `--promote <id>` 로 `ready_for_creation` 이 된다.
  · 거르는 기준은 data/contest-sources.json 의 block_* 목록 — 대학생 전용·참가비·AI 금지.
    2026-12-21 대표 지시 #56267("저작권은 내창업관련 아니면 포기해도 좋다.앞으로"):
    권리 양도(block_rights)는 내 창업·자사 사업(rights_strict_keywords) 관련 공모전에만 적용한다.
    일반 영상·디자인·문예·아이디어 공모전은 주최측 귀속·양도 조항이 있어도 후보로 올린다.
  · 이미 접수한 건(dawn-contests.json 전체 + memory/topics/money-pipelines/docs/contests.md)과 제목이
    겹치면 넣지 않는다(대표가 싫어한 '중복 추천' 방지).

사용
    python3 scripts/contest_scout.py --run              # 전체 소스 1회 탐색(기본 상한 12건)
    python3 scripts/contest_scout.py --run --max 20
    python3 scripts/contest_scout.py --status           # 마지막 탐색 결과(소스별)
    python3 scripts/contest_scout.py --promote <id> [--status ...]   # 후보 → 제작 착수 승격
    python3 scripts/contest_scout.py --list             # 후보 목록
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
SOURCE = os.path.join(DATA, "dawn-contests.json")
REGISTRY = os.path.join(DATA, "contest-sources.json")
REPORT = os.path.join(DATA, "contest-scout-report.json")
MEMORY_CONTESTS = os.path.join(os.path.dirname(ROOT), "memory", "topics",
                               "money-pipelines", "docs", "contests.md")
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; PickleContestScout/1.0; +https://wewinjps.github.io/nighthawk-command/)"
# 🌊 에코(FreeHub) — 공모전 발굴 검증 1순위 엔진 (#57133 · 2026-12-21). 실패 시 규칙 기반 그대로.
try:
    import contest_echo as CE
except Exception:                                             # noqa: BLE001
    CE = None
SCOUT_ECHO_ENV = "NH_CONTEST_ECHO_SCOUT"

# 마감 후보 — 2026-12-17 ~ 2027-03-31 사이 날짜만 받는다(이미 지난 공고·먼 미래 공고 제외).
WIN_FROM = "2026-12-17"
WIN_TO = "2027-03-31"


def now_kst() -> datetime:
    return datetime.now(KST)


# ── 파일 ────────────────────────────────────────────────────────────────────
def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                             # noqa: BLE001
        return default


def _save(path, obj) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


# ── 수집 ────────────────────────────────────────────────────────────────────
def fetch(url: str, timeout: int = 25):
    """(status, text) — 실패해도 예외 대신 (0, 사유)를 돌려준다."""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "ko,en;q=0.8",
        "Accept-Encoding": "identity",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(3_000_000)
            enc = "utf-8"
            m = re.search(r"charset=([\w-]+)", r.headers.get("Content-Type", "") or "", re.I)
            if m:
                enc = m.group(1)
            try:
                return r.status, raw.decode(enc, "ignore")
            except LookupError:
                return r.status, raw.decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.code, f"HTTP {e.code}"
    except Exception as e:                                        # noqa: BLE001
        return 0, f"{type(e).__name__}: {e}"


DATE_PAT = re.compile(r"(20 ?2[6-7])[.\-/년]\s?(\d{1,2})[.\-/월]\s?(\d{1,2})")
# 국내 사이트는 연도를 생략한다("12.20 마감", "01.05 까지"). 창(window) 안의 날짜만 받는다.
MD_PAT = re.compile(r"(?<!\d)(\d{1,2})\s?[./-]\s?(\d{1,2})(?!\d)")


def dates_in(text: str) -> list[str]:
    out = []
    for y, m, d in DATE_PAT.findall(text or ""):
        y = "20" + y[-2:]
        try:
            iso = f"{y}-{int(m):02d}-{int(d):02d}"
        except ValueError:
            continue
        if WIN_FROM <= iso <= WIN_TO:
            out.append(iso)
    for m, d in MD_PAT.findall(text or ""):
        try:
            mo, da = int(m), int(d)
        except ValueError:
            continue
        if not (1 <= mo <= 12 and 1 <= da <= 31):
            continue
        # 12월인데 17일 이후면 2026, 그 밖(1~3월)은 2027.
        year = 2026 if (mo == 12 and da >= 17) else 2027
        iso = f"{year}-{mo:02d}-{da:02d}"
        if WIN_FROM <= iso <= WIN_TO:
            out.append(iso)
    return sorted(set(out))


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", str(s or "")).lower()
    return re.sub(r"[^0-9a-z가-힣]+", "", s)


def tokens(s: str) -> set:
    s = unicodedata.normalize("NFKC", str(s or ""))
    return {t for t in re.split(r"[\s\[\]\(\)<>·,.\|/\-–—:;\"'!?~]+", s) if len(t) >= 2}


# ── 소스별 추출기 ───────────────────────────────────────────────────────────
def extract_devpost(status: int, text: str, src: dict) -> list[dict]:
    if status != 200:
        return []
    try:
        doc = json.loads(text)
    except Exception:                                             # noqa: BLE001
        return []
    out = []
    for h in (doc.get("hackathons") or [])[:60]:
        title = str(h.get("title") or "").strip()
        url = str(h.get("url") or "")
        period = str(h.get("submission_period_dates") or "")
        prize = str(h.get("prize_amount") or "")
        out.append({"title": title, "url": url, "raw_date": period, "prize_text": prize,
                    "text": f"{title} {prize} {period}", "organizer": "Devpost"})
    return out


def extract_kaggle(status: int, text: str, src: dict) -> list[dict]:
    if status != 200:
        return []
    try:
        doc = json.loads(text)
    except Exception:                                             # noqa: BLE001
        return []
    out = []
    for c in (doc if isinstance(doc, list) else [])[:60]:
        title = str(c.get("title") or "").strip()
        out.append({"title": title, "url": f"https://www.kaggle.com/c/{c.get('ref', '')}",
                    "raw_date": str(c.get("deadline") or "")[:10],
                    "prize_text": str(c.get("reward") or ""),
                    "text": f"{title} {c.get('reward', '')}", "organizer": "Kaggle"})
    return out


def extract_json(status: int, text: str, src: dict) -> list[dict]:
    if status != 200:
        return []
    try:
        doc = json.loads(text)
    except Exception:                                             # noqa: BLE001
        return []
    rows = doc if isinstance(doc, list) else (doc.get("challenges") or doc.get("items") or doc.get("data") or [])
    out = []
    for r in rows[:60]:
        if not isinstance(r, dict):
            continue
        title = str(r.get("name") or r.get("title") or r.get("challengeTitle") or "").strip()
        if not title:
            continue
        url = str(r.get("url") or r.get("web_url") or r.get("permalink") or src["url"])
        raw = " ".join(str(r.get(k) or "") for k in ("deadline", "endDate", "end_date", "submissionDeadline", "closeDate"))
        prize = str(r.get("prize") or r.get("prizeAmount") or r.get("reward") or "")
        out.append({"title": title, "url": url, "raw_date": raw, "prize_text": prize,
                    "text": f"{title} {prize} {raw}", "organizer": src["name"]})
    return out


def extract_html(status: int, text: str, src: dict) -> list[dict]:
    """HTML 목록 — <a> 텍스트 주변(400자)에서 제목·날짜를 뽑는다. 사이트별 DOM 은 매번 바뀌므로
    구조 대신 '링크 + 날짜 패턴'만 본다(정확도는 사람 확인으로 보완)."""
    if status != 200 or len(text) < 200:
        return []
    out, seen = [], set()
    for m in re.finditer(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.{2,300}?)</a>", text, re.S | re.I):
        href, inner = m.group(1), m.group(2)
        title = re.sub(r"<[^>]+>", " ", inner)
        title = re.sub(r"\s+", " ", title).strip()
        if len(title) < 8 or norm(title) in seen:
            continue
        ctx = text[m.end(): m.end() + 400]
        ds = dates_in(title + " " + ctx)
        if not ds:
            continue
        if str(href).startswith("/"):
            base = re.match(r"(https?://[^/]+)", src["url"])
            href = (base.group(1) if base else "") + href
        if not str(href).startswith("http"):
            continue
        seen.add(norm(title))
        out.append({"title": title, "url": href, "raw_date": ds[0],
                    "prize_text": "", "text": f"{title} {ctx[:200]}", "organizer": src["name"]})
        if len(out) >= 40:
            break
    return out


EXTRACTORS = {"devpost": extract_devpost, "kaggle": extract_kaggle,
              "json": extract_json, "html": extract_html, "manual": lambda s, t, src: []}


# ── 거르기 ──────────────────────────────────────────────────────────────────
# '공모전처럼 보이는가' — 모집·서포터즈·장학 글을 걸러내는 최소 근거.
CONTEST_HINT = ("공모", "공모전", "경진", "챌린지", "contest", "challenge", "award", "prize",
                "작품", "아이디어", "idea", "hackathon", "해커톤", "film", "영화제", "essay", "수필")
RECRUIT_WORDS = ("모집", "서포터즈", "봉사단", "멘토단", "멘토링", "크루", "모니터단", "기자단", "장학",
                 "인턴", "채용", "교육생", "양성과정", "아카데미", "부트캠프", "클럽", "동아리")


def not_a_contest(cand: dict) -> str:
    title = str(cand.get("title") or "")
    if "대학생" in title or "대학원생" in title or "청년" in title:
        return "대학생·청년 한정으로 보임"
    low = (title + " " + str(cand.get("text") or "")).lower()
    if any(w in title for w in RECRUIT_WORDS):
        return "모집·서포터즈·교육 공고(공모전 아님)"
    if not any(w.lower() in low for w in CONTEST_HINT):
        return "공모전 근거 없음(제목·본문에 공모/경진/작품 키워드 없음)"
    if "대학생" in title and any(w in title for w in ("단", "크루", "기자", "서포터")):
        return "대학생 한정 모집"
    return ""


def startup_related(cand: dict, reg: dict) -> bool:
    """내 창업·자사 사업(㈜선행·GACHI ON·캡틴·마트팝·돈줄스캐너 등)과 직접 관련된 공모전인가."""
    text = f"{cand.get('title', '')} {cand.get('text', '')}".lower()
    return any(str(w).lower() in text for w in reg.get("rights_strict_keywords") or [])


def blocked(cand: dict, reg: dict) -> str:
    text = f"{cand.get('title', '')} {cand.get('text', '')}"
    low = text.lower()
    # 2026-12-21 대표 지시 #56267 — "저작권은 내창업관련 아니면 포기해도 좋다.앞으로"
    #   저작권 비양도(100% 본인 귀속)는 내 창업·자사 사업 관련 공모전에만 필수로 본다.
    #   일반 영상·디자인·문예·아이디어 공모전은 권리 양도·주최측 귀속 조항이 있어도 자동 차단하지 않는다.
    if startup_related(cand, reg):
        for w in reg.get("block_rights") or []:
            if w.lower() in low:
                return f"창업·자사 사업 관련 — 권리 양도·독점 조항('{w}')"
    for w in reg.get("block_ai") or []:
        if w.lower() in low:
            return f"AI 사용 제한('{w}')"
    for w in reg.get("block_any") or []:
        if w.lower() in low:
            return f"자격 제한('{w}')"
    for w in reg.get("block_money") or []:
        if w.lower() in low:
            return f"참가비 있음('{w}')"
    return ""


def _norm_url(u) -> str:
    """공식 URL 정규화 — 쿼리·조각·www·끝 슬래시 제거(스카우트 중복 스킵용)."""
    from urllib.parse import urlparse
    raw = str(u or "").strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    try:
        p = urlparse(raw)
    except Exception:                                             # noqa: BLE001
        return raw.lower().rstrip("/")
    host = (p.netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return f"{host}{(p.path or '').rstrip('/')}".lower()


def dup_reason(title: str, existing: list[dict], memory_titles: set, url: str = "") -> str:
    """중복 스킵 — 기제출(submitted) + 제외(excluded) + 진행 중(owner 배정됨) 전부 대조한다.

    2026-12-24 08:19 대표 지시: "공모전은 중복없게 진행시키라고"
      · 예전에는 items 만 봐서 이미 제외(excluded)한 공모전을 다시 후보로 들여왔다.
      · 공식 URL 이 같고 제목이 사실상 같은 후보도 막는다(같은 축제의 다른 출품작은 제목이 달라 통과).
    """
    t = norm(title)
    if not t:
        return "제목 없음"
    if t in memory_titles:
        return "이미 접수한 공모전과 같은 제목"
    tt = tokens(title)
    cu = _norm_url(url)
    for x in existing:
        xid = x.get("id") or f"excluded:{str(x.get('title') or '')[:24]}"
        st = str(x.get("status") or "")
        tag = "기제출" if st in ("submitted", "submitted_partial") else (
            f"진행 중(owner {x.get('owner')})" if x.get("owner") else "기존 항목")
        xa = norm(x.get("title") or "")
        if xa:
            if t == xa or (t in xa or xa in t) and min(len(t), len(xa)) / max(1, len(xa), len(t)) >= 0.7:
                return f"{tag}과 중복({xid})"
            share = len(tt & tokens(x.get("title") or ""))
            if share >= 4 and share / max(1, len(tt)) >= 0.6:
                return f"{tag}과 유사({xid})"
        if cu:
            xu = _norm_url(x.get("submission_url") or x.get("source") or "")
            if xu and cu == xu:
                return f"{tag}과 같은 공식 URL({xid})"
    return ""


def memory_titles() -> set:
    out = set()
    try:
        with open(MEMORY_CONTESTS, encoding="utf-8") as f:
            txt = f.read()
    except OSError:
        return out
    for seg in re.findall(r"\*\*([^*]{4,80})\*\*", txt):
        out.add(norm(seg))
    return out


def score(cand: dict, reg: dict) -> int:
    text = f"{cand.get('title', '')} {cand.get('text', '')}"
    s = 0
    for w in reg.get("prefer") or []:
        if w.lower() in text.lower():
            s += 3
    if re.search(r"[\$₩]\s?\d|만원|만 원|USD|prize", text, re.I):
        s += 6
    if cand.get("prize_text"):
        s += 6
    if dates_in(str(cand.get("raw_date") or "") + " " + text):
        s += 4
    return s


def slug(s: str) -> str:
    a = unicodedata.normalize("NFKC", s).lower()
    a = re.sub(r"[^0-9a-z가-힣]+", "-", a).strip("-")
    return (a[:40] or "contest")


# ── 실행 ────────────────────────────────────────────────────────────────────
def echo_scout_enabled() -> bool:
    """발굴 후보를 🌊 에코로 1차 검증할지 — 에코 켜짐 + NH_CONTEST_ECHO_SCOUT≠0."""
    if CE is None:
        return False
    if str(os.environ.get(SCOUT_ECHO_ENV, "1")).strip().lower() in ("0", "off", "false", "no"):
        return False
    try:
        return bool(CE.echo_enabled())
    except Exception:                                             # noqa: BLE001
        return False


def echo_review(cand: dict) -> dict:
    """🌊 에코 발굴 검증 — 공고 원문 일부로 공모전 여부·요강 핵심(마감·상금·자격·참가비·AI·권리)을 JSON 정리.

    실패하면 ok:false + fallback:"existing" → 호출자는 기존 규칙(scout) 추출값을 그대로 쓴다.
    """
    if not echo_scout_enabled():
        return {"ok": False, "via": "none", "fallback": "existing", "error": "echo_disabled", "data": {}}
    prompt = ("[공모전 발굴 검증]\n제목: %s\n출처: %s\n원문 일부:\n%s\n\n"
              "이 글이 실제 공모전인지, 그리고 요강의 핵심(마감일 YYYY-MM-DD·상금·자격·참가비·AI 허용·권리 조항)을 "
              "원문에 있는 그대로만 뽑아 JSON 하나로. 확인 못 한 값은 빈 문자열."
              % (str(cand.get("title") or "")[:200], str(cand.get("url") or cand.get("source") or "")[:200],
                 str(cand.get("text") or "")[:3000]))
    system = ("너는 공모전 공고 검증 심사위원이다. 원문에 없는 내용은 지어내지 않는다.\n"
              'JSON: {"is_contest":true,"deadline":"","prize":"","eligibility":"","fee":"","ai_allowed":"","rights":""}')
    r = CE.echo_chat(prompt, system=system, max_tokens=500, temperature=0.1, json_mode=True)
    data = r.get("data") if isinstance(r.get("data"), dict) else {}
    if not r.get("ok") or "is_contest" not in data:
        return {"ok": False, "via": "echo", "fallback": "existing",
                "error": str(r.get("error") or "schema_invalid")[:160], "data": {}}
    return {"ok": True, "via": "echo", "fallback": "", "data": data,
            "engine": r.get("engine"), "routed_via": r.get("routed_via") or ""}


def run(max_new: int = 12, only: str = "") -> dict:
    reg = _load(REGISTRY, {})
    doc = _load(SOURCE, {})
    items = doc.get("items") or []
    mem = memory_titles()
    per_source, cands = [], []
    sources = [(a, "domestic") for a in reg.get("domestic") or []] + \
              [(a, "global") for a in reg.get("global") or []]
    for src, scope in sources:
        if only and only.lower() not in src["name"].lower():
            continue
        if src.get("kind") == "manual":
            per_source.append({"name": src["name"], "kind": "manual", "status": None,
                               "found": 0, "note": src.get("why") or "수동 확인"})
            continue
        status, text = fetch(src["url"])
        rows = EXTRACTORS.get(src.get("kind") or "html", extract_html)(status, text, src)
        got = 0
        for c in rows:
            c["scope"] = scope
            c["source_name"] = src["name"]
            if blocked(c, reg):
                continue
            if not_a_contest(c):
                continue
            if dup_reason(c["title"], items + list(doc.get("excluded") or []) + cands, mem, url=c.get("url") or ""):
                continue
            sc = score(c, reg)
            if scope == "global" and sc < 12:
                continue                      # 글로벌은 상금·키워드 근거가 약하면 넣지 않는다
            c["score"] = sc
            cands.append(c)
            got += 1
        per_source.append({"name": src["name"], "kind": src.get("kind"), "status": status,
                           "rows": len(rows), "kept": got,
                           "note": "" if status == 200 else f"요청 실패({text[:60]})"})
    cands.sort(key=lambda c: -int(c.get("score") or 0))
    picked = cands[:max(0, max_new)]
    added = []
    echo_used = 0
    for c in picked:
        cid = f"scout-{slug(c['title'])[:34]}"
        if any(x.get("id") == cid for x in items):
            continue
        # 🌊 에코 1순위 발굴 검증 — 실패해도 규칙 기반 후보는 그대로 올라간다.
        er = echo_review(c) if echo_scout_enabled() else None
        if isinstance(er, dict) and er.get("ok"):
            echo_used += 1
        ds = sorted(set(dates_in(str(c.get("raw_date") or "") + " " + c.get("text", ""))))
        items.append({
            "id": cid, "title": c["title"].strip()[:120], "scope": c.get("scope", "domestic"),
            "organizer": c.get("organizer") or c.get("source_name", ""),
            "topic": "자동 발굴 — 요강 원문 확인 전",
            "deadline_iso": (ds[0] + "T23:59:00+09:00") if ds else "",
            "deadline_confirmed": False,
            "deadline_note": "자동 추출값 — 공고 원문에서 마감·시각 확인 필요",
            "prize_krw": 0, "prize_text": (c.get("prize_text") or "")[:80],
            "fee_krw": 0, "eligibility": "확인 필요(자동 발굴)",
            "deliverables": "확인 필요(자동 발굴)", "submission": "확인 필요(자동 발굴)",
            "submission_url": c.get("url") or "", "rights": "확인 필요(자동 발굴)",
            "rights_ok": False, "status": "candidate", "approval_required": True,
            "assigned_to": [], "artifact": "", "preview": "", "packet": "",
            "next_action": "요강 원문에서 자격·마감·권리 조항 확인 → --promote 로 승격",
            "source": c.get("url") or "", "discovered_at": now_kst().isoformat(timespec="seconds"),
            "discovered_by": c.get("source_name", ""), "score": c.get("score", 0),
            "verified_at": "", "verified_note": "자동 발굴 후보",
            **({"echo_review": {"via": er.get("via"), "data": er.get("data") or {}}} if isinstance(er, dict) and er.get("ok") else {}),
        })
        added.append(cid)
    doc["items"] = items
    doc["updated_at"] = now_kst().isoformat(timespec="seconds")
    doc["counts"] = {"total": len(items),
                     "awaiting_approval": sum(1 for x in items
                                              if x.get("status") == "completed_awaiting_approval")}
    report = {
        "schema": 1, "at": now_kst().isoformat(timespec="seconds"),
        "sources_total": len(sources),
        "sources_ok": sum(1 for s in per_source if s.get("status") == 200),
        "sources_failed": sum(1 for s in per_source if s.get("status") not in (200, None)),
        "manual": sum(1 for s in per_source if s["kind"] == "manual"),
        "candidates_seen": len(cands), "added": added, "echo_reviewed": echo_used,
        "note": ("자동 발굴 후보는 status=candidate 이며 제작·제출 대상이 아니다. "
                 "요강 원문 확인 뒤에만 승격한다."),
        "per_source": per_source,
    }
    doc["scout"] = {"at": report["at"], "sources": report["sources_total"],
                    "ok": report["sources_ok"], "added": len(added),
                    "candidates": sum(1 for x in items if x.get("status") == "candidate")}
    _save(SOURCE, doc)
    _save(REPORT, report)
    return report


def promote(cid: str, status: str = "ready_for_creation", apps: str = "") -> int:
    doc = _load(SOURCE, {})
    for x in doc.get("items") or []:
        if x.get("id") != cid:
            continue
        x["status"] = status
        x["verified_at"] = now_kst().isoformat(timespec="seconds")
        x["verified_note"] = (x.get("verified_note") or "") + " · 사람 승격"
        if apps:
            x["assigned_to"] = [a.strip() for a in apps.split(",") if a.strip()]
        x["rights_ok"] = bool(x.get("rights_ok"))
        _save(SOURCE, doc)
        print(f"승격: {cid} → {status} (배정 {x.get('assigned_to')})")
        return 0
    print(f"없는 id: {cid}")
    return 1


def status_text() -> str:
    rep = _load(REPORT, {})
    if not rep:
        return "[scout] 아직 탐색 기록이 없습니다 — --run 으로 1회 돌리세요."
    lines = [f"🔎 공모전 발굴 {rep.get('at', '')} — 소스 {rep.get('sources_total')}곳 "
             f"(성공 {rep.get('sources_ok')} · 실패 {rep.get('sources_failed')} · 수동 {rep.get('manual')}) "
             f"· 후보 {rep.get('candidates_seen')} → 신규 {len(rep.get('added') or [])}"
             f" · 누적 후보 {(_load(SOURCE, {}).get('scout') or {}).get('candidates', 0)}"]
    for s in rep.get("per_source") or []:
        lines.append(f"  · {s['name']:<22} {str(s.get('status') or '-'):>4}  "
                     f"rows {s.get('rows', 0):>3} kept {s.get('kept', 0):>3}  {s.get('note', '')}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="공모전 자동 발굴")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--max", type=int, default=12)
    ap.add_argument("--only", default="")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--promote", default="")
    ap.add_argument("--to", default="ready_for_creation")
    ap.add_argument("--apps", default="")
    a = ap.parse_args()
    if a.promote:
        return promote(a.promote, a.to, a.apps)
    if a.list:
        doc = _load(SOURCE, {})
        rows = [x for x in doc.get("items") or [] if x.get("status") == "candidate"]
        for x in rows:
            print(f"  {x['id']}  {x.get('deadline_iso', '')[:10]}  {x.get('title', '')[:60]}  {x.get('source', '')[:60]}")
        print(f"[후보] {len(rows)}건")
        return 0
    if a.run:
        rep = run(a.max, a.only)
        print(status_text())
        print(f"신규 {len(rep['added'])}건: {', '.join(rep['added']) or '없음'}")
        return 0
    print(status_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
