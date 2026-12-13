#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""플랫폼 안전 한도(Platform Rate Guard) — 사이트 제재를 막는 단일 기준표·계산기.

왜 필요한가
  카드가 아무리 좋아도 하루에 인스타에 19건이 올라가면 그 계정은 스팸으로 잡힌다.
  지금까지는 scripts/production_bank.py 의 UPLOAD_SAFETY 에 '글자로만' 적혀 있어서
  실제 대기열·발행이 그 선을 넘어도 막는 곳이 없었다. 이 파일이 그 선을 **실행**한다.

세 가지를 한 곳에서 정한다
  ① 채널별 하루 상한(daily) · 최소 간격(gap_min) · 같은 공고 1회(per_source)
  ② 같은 문구(지문 fingerprint) 중복 차단 — 같은 채널은 물론, 같은 날 다른 채널로의
     그대로 복사(도배 신호)도 막는다.
  ③ 오늘 실제로 나간 기록(ledger) — data/platform-rate-guard.json 한 파일에만 쓴다.

원칙
  · 0원: 외부 API 없음. 공개 파일(JSON)만 읽고 쓴다.
  · 보수적: 사이트 정책이 확인되지 않은 채널은 '1일 1~2건'으로 낮춰 잡는다.
    (실제 한도는 각 사 정책 화면에서 확인한 값으로 CAPS 만 고치면 전체에 반영된다)
  · 자동화는 '작성·한도 계산'까지. 로그인·게시 버튼은 사람이 누른다(매크로 금지).

쓰는 법
    python3 scripts/platform_rate_guard.py --status         # 채널별 오늘 상태 표
    python3 scripts/platform_rate_guard.py --json           # data/platform-guard.json 갱신(대시보드용)
    python3 scripts/platform_rate_guard.py --check instagram --title "..." --text "..."
    python3 scripts/platform_rate_guard.py --record instagram --id pp-... --title "..." --url https://...
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KST = timezone(timedelta(hours=9))

GUARD = os.path.join(ROOT, "data", "platform-rate-guard.json")
QUEUE = os.path.join(ROOT, "data", "pending-publish.json")
CONTENT = os.path.join(ROOT, "data", "auto-content.json")

# ── 채널별 안전 한도 ────────────────────────────────────────────────────────
# daily     하루 상한(건). None 이면 '공고·상품 단위'로만 센다.
# gap_min   같은 채널 연속 발행 최소 간격(분). 0 이면 간격 없음.
# per_source 같은 공고·같은 상품에 하루 1회만(중복 접수·중복 등록 금지).
# group     같은 날 '같은 문구 복사'를 막는 묶음(같은 묶음 안에서는 지문 공유).
CAPS: dict[str, dict] = {
    # ── 블로그·글 ──
    "naver_blog": {"label": "네이버 블로그", "daily": 2, "gap_min": 30, "per_source": False, "group": "blog",
                   "why": "1일 1~2건 · 같은 글 재게시·복붙은 저품질 판정"},
    "tistory": {"label": "티스토리", "daily": 2, "gap_min": 30, "per_source": False, "group": "blog",
                "why": "1일 1~2건 · 네이버 글과 제목·첫 문단을 다르게"},
    # 2026-12-13 대표 선택: Blogger 상한 2 → 4 (영문 원문만 · 하루 4편까지)
    "blogger": {"label": "Blogspot(영문)", "daily": 4, "gap_min": 60, "per_source": False, "group": "blog",
                "why": "영문 원문만 · 1편당 60분 간격 · 하루 4편(대표 승인 2026-12-13)"},
    "hashnode": {"label": "Hashnode", "daily": 1, "gap_min": 120, "per_source": False, "group": "blog",
                 "why": "개발 글 커뮤니티 — 하루 1편, 원문 재작성·캐노니컬"},
    "devto": {"label": "DEV.to", "daily": 1, "gap_min": 120, "per_source": False, "group": "blog",
              "why": "하루 1편 · 같은 글 복사 대신 캐노니컬 링크"},
    "medium": {"label": "Medium", "daily": 1, "gap_min": 60, "per_source": False, "group": "blog",
               "why": "하루 1편 · Partner Program 은 정산 국가 확인 뒤"},
    # ── 숏폼·SNS ──
    # 2026-12-13 대표 선택: 인스타 상한 2 → 3 (같은 캡션·해시태그 세트 반복은 계속 금지)
    "instagram": {"label": "인스타그램(릴스)", "daily": 3, "gap_min": 120, "per_source": False, "group": "shortform",
                  "why": "상한 3건(대표 승인 2026-12-13) · 2시간 간격 · 같은 캡션·해시태그 세트 반복 금지"},
    "tiktok": {"label": "틱톡", "daily": 3, "gap_min": 120, "per_source": False, "group": "shortform",
               "why": "상한 3건 · 타 계정 영상 재업로드 금지"},
    "youtube": {"label": "유튜브(쇼츠 포함)", "daily": 1, "gap_min": 240, "per_source": False, "group": "video",
                "why": "채널당 1일 1편 · 같은 영상 재업로드 금지"},
    # ── 유튜브 4채널 컨셉 자동화(scripts/yt_channels.py) — 채널별 1일 1편 ──
    "youtube_happytree_music": {"label": "유튜브(해피트리Music)", "daily": 1, "gap_min": 240, "per_source": False,
                                "group": "video", "why": "채널당 1일 1편 · 수면·힐링 앰비언트 숏폼"},
    "youtube_elysian": {"label": "유튜브(Elysian)", "daily": 1, "gap_min": 240, "per_source": False,
                        "group": "video", "why": "채널당 1일 1편 · 영문 감성 숏폼"},
    "youtube_maeum": {"label": "유튜브(마음백과)", "daily": 1, "gap_min": 240, "per_source": False,
                      "group": "video", "why": "채널당 1일 1편 · 심리·관계 숏폼"},
    "pinterest": {"label": "핀터레스트", "daily": 3, "gap_min": 20, "per_source": False, "group": "pin",
                  "why": "1일 3장 이내 · 같은 이미지 반복 핀은 스팸 판정"},
    "sns": {"label": "스레드·X·페이스북", "daily": 4, "gap_min": 60, "per_source": False, "group": "sns",
            "why": "계정당 1일 2~4건 · 동일 문구 반복 트윗 금지"},
    "x": {"label": "X(트위터)", "daily": 4, "gap_min": 60, "per_source": False, "group": "sns", "why": "1일 2~4건"},
    "threads": {"label": "스레드", "daily": 4, "gap_min": 60, "per_source": False, "group": "sns", "why": "1일 2~4건"},
    # 2026-12-13 대표 지시 "오늘 가능한 건 다 올려라" → 페이스북 4 → 6 (60분 간격 유지)
    "facebook": {"label": "페이스북", "daily": 6, "gap_min": 60, "per_source": False, "group": "sns",
                 "why": "1일 6건(대표 승인 2026-12-13) · 60분 간격 · 같은 문구 복사 금지"},
    # ── 판매·스토어 ──
    "smartstore": {"label": "스마트스토어", "daily": 2, "gap_min": 30, "per_source": True, "group": "store",
                   "why": "상품 1~2개 · 같은 상품 중복 등록 금지(전자상거래법 표기 필수)"},
    "store": {"label": "전자책·굿즈·번역 상품 등록", "daily": 4, "gap_min": 30, "per_source": True, "group": "store",
              "why": "검로드·크티·Gumroad·Play 북스·KDP·Spreadshirt·Printful — 채널 합계 4개, 같은 상품은 채널별 1회"},
    # ── 공모전·외주 ──
    "contest": {"label": "공모전 접수", "daily": 6, "gap_min": 0, "per_source": True, "group": "contest",
                "why": "공고당 1회(중복 접수 금지) · 하루 6건까지만 접수(권리 이전형은 대표 승인 뒤)"},
    "email": {"label": "제안·회신 메일", "daily": 3, "gap_min": 30, "per_source": True, "group": "mail",
              "why": "1건씩 · 같은 곳에 하루 2통 이상 보내지 않는다(스팸 판정)"},
    # ── 0원 공식 API 발행(2026-12-13) ──
    # 2026-12-13 대표 지시로 4 → 5 (20분 간격 유지, 같은 원고 1회)
    "telegraph": {"label": "Telegraph(무료 공개)", "daily": 5, "gap_min": 20, "per_source": True, "group": "blog",
                  "why": "로그인·캡차 없이 공개되지만 같은 글 반복 발행은 저품질 — 하루 4건·같은 원고 1회"},
    "indexnow": {"label": "IndexNow(색인 핑)", "daily": None, "gap_min": 0, "per_source": True, "group": "index",
                 "why": "검색엔진 색인 알림 — 새 URL만, 같은 URL 하루 1회(과다 핑은 무시됨)"},
    # ── 게시가 아닌 작업(가입·링크·점검) ──
    "admin": {"label": "사이트 작업(가입·링크·점검)", "daily": 8, "gap_min": 0, "per_source": False, "group": "admin",
              "why": "게시가 아닌 준비 작업 — 하루 8건까지 묶어서 처리"},
}

# 대기열·외부 발행에서 쓰는 별칭 → CAPS 키
ALIAS = {
    "blog": "naver_blog", "content": "naver_blog", "none": "admin", "": "admin",
    "affiliate": "naver_blog", "growth": "email", "shortform": "instagram",
    "shorts": "youtube", "reels": "instagram",
}

# 안전 기본값 — 표에 없는 채널은 이 선을 넘지 않는다(확인 전 보수 운영)
DEFAULT = {"label": "기타 채널", "daily": 2, "gap_min": 60, "per_source": False, "group": "other",
           "why": "정책 미확인 채널 — 하루 2건 이하로 보수 운영"}

# 대기열에 '이틀치'까지만 쌓는다(상한 × QUEUE_DAYS). 오늘 상한이 2건이면 대기 4건까지.
QUEUE_DAYS = 2

# 트랙 4분류 — 대표가 요구한 '공모전 / 숏폼 / 쿠팡·해외제휴·광고 / 전자책·굿즈·번역'
FAMILIES = [
    ("contest", "🏆 공모전", ("contest",)),
    ("shortform", "🎬 숏폼(릴스·틱톡·쇼츠)", ("instagram", "tiktok", "youtube", "shorts")),
    ("commerce", "🛒 쿠팡·해외제휴·광고", ("coupang", "affiliate")),
    ("digital", "📚 전자책·굿즈·번역", ("ebook", "goods", "translation", "emoji", "stock")),
]


def now() -> datetime:
    return datetime.now(KST)


def today() -> str:
    return now().strftime("%Y-%m-%d")


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def _save(path, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def norm_key(key: str) -> str:
    k = str(key or "").strip().lower()
    k = ALIAS.get(k, k)
    return k if k in CAPS else (k or "admin")


def cap(key: str) -> dict:
    k = norm_key(key)
    base = CAPS.get(k) or dict(DEFAULT)
    out = dict(base)
    out["key"] = k
    out.setdefault("label", DEFAULT["label"])
    return out


def _norm_text(text: str) -> str:
    """지문용 정규화 — 띄어쓰기·문장부호·이모지를 걷어내고 글자만 남긴다."""
    t = re.sub(r"https?://\S+", " ", str(text or ""))
    t = re.sub(r"[^0-9A-Za-z가-힣]+", "", t)
    return t.lower()


def fp(title: str, text: str = "") -> str:
    """같은 문구 판정용 지문(앞 700자 기준)."""
    return hashlib.sha1(_norm_text(f"{title} {text[:700]}")[:700].encode("utf-8")).hexdigest()[:16]


def _seed() -> dict:
    return {"schema": 1, "updated_at": "", "days": {}, "log": [], "blocked": []}


def load_ledger() -> dict:
    d = _load(GUARD, None)
    if not isinstance(d, dict) or not d:
        return _seed()
    d.setdefault("days", {})
    d.setdefault("log", [])
    d.setdefault("blocked", [])
    return d


def save_ledger(d: dict) -> None:
    d["schema"] = 1
    d["updated_at"] = now().isoformat(timespec="seconds")
    d["log"] = (d.get("log") or [])[-400:]
    d["blocked"] = (d.get("blocked") or [])[-200:]
    _save(GUARD, d)


def usage(d: dict, key: str, day: str | None = None) -> dict:
    day = day or today()
    row = ((d.get("days") or {}).get(day) or {}).get(norm_key(key)) or {}
    items = [i for i in (row.get("items") or []) if isinstance(i, dict)]
    return {"count": int(row.get("count") or len(items)), "items": items}


def _last_at(items: list[dict]) -> datetime | None:
    best = None
    for i in items:
        try:
            t = datetime.fromisoformat(str(i.get("at")))
        except Exception:                                    # noqa: BLE001
            continue
        if best is None or t > best:
            best = t
    return best


def check(key: str, title: str = "", text: str = "", source: str = "",
          d: dict | None = None) -> dict:
    """지금 이 채널에 이 카드를 '올려도 되는가'를 판정한다.

    돌려주는 값
      ok        지금 올릴 수 있으면 True
      reason    막혔을 때 이유(화면·보고에 그대로 쓴다)
      used/cap  오늘 사용량 / 상한
      remain    남은 건수
      next_at   간격 때문에 막혔을 때 다음 가능 시각
    """
    d = d if isinstance(d, dict) else load_ledger()
    c = cap(key)
    u = usage(d, c["key"])
    out = {"key": c["key"], "label": c["label"], "used": u["count"], "cap": c["daily"],
           "remain": None, "ok": True, "reason": "", "next_at": ""}

    if c["daily"] is not None:
        out["remain"] = max(0, int(c["daily"]) - u["count"])
        if u["count"] >= int(c["daily"]):
            out["ok"] = False
            out["reason"] = f"오늘 상한 도달({u['count']}/{c['daily']}건) — 내일 다시"
            return out

    # 같은 문구 지문(같은 채널 + 같은 날 다른 채널로의 복사) — 간격보다 먼저 본다(이유가 더 정확)
    f = fp(title, text) if (title or text) else ""
    if f:
        day = (d.get("days") or {}).get(today()) or {}
        for k, row in day.items():
            for i in (row.get("items") or []):
                if not isinstance(i, dict) or i.get("fp") != f:
                    continue
                if norm_key(k) == c["key"]:
                    out["ok"] = False
                    out["reason"] = f"같은 문구가 오늘 이 채널에 이미 올라감 — 문구를 바꿔 다시"
                    return out
                # 다른 채널이라도 같은 날 '같은 문장 그대로'는 도배 신호 → 막는다.
                out["ok"] = False
                out["reason"] = f"같은 문구가 오늘 {cap(k)['label']}에 이미 올라감 — 채널별로 다시 써야 함"
                return out

    # 같은 공고·같은 상품 1회
    src = str(source or "").strip()
    if c.get("per_source") and src:
        for i in u["items"]:
            if str(i.get("source") or "") == src:
                out["ok"] = False
                out["reason"] = f"같은 건({src})은 오늘 이미 처리 — 중복 금지"
                return out

    # 최소 간격
    if c.get("gap_min"):
        last = _last_at(u["items"])
        if last is not None:
            nxt = last + timedelta(minutes=int(c["gap_min"]))
            if now() < nxt:
                out["ok"] = False
                out["next_at"] = nxt.isoformat(timespec="minutes")
                out["reason"] = f"간격 대기 — {nxt.strftime('%H:%M')} 이후 가능(최소 {c['gap_min']}분)"
                return out
    out["fp"] = f
    return out


def record(key: str, item_id: str = "", title: str = "", text: str = "", url: str = "",
           source: str = "", d: dict | None = None) -> dict:
    """실제로 올라간 1건을 장부에 남긴다(--done · 외부 발행 성공 시).

    같은 URL 을 두 번 기록하면(발행 기록 + 보고 백필) 개수는 한 번만 올린다 —
    예전에는 같은 글이 2건으로 잡혀 '오늘 상한' 판단이 실제보다 빨리 막혔다.
    """
    d = d if isinstance(d, dict) else load_ledger()
    c = cap(key)
    day = today()
    ck = c["key"]
    days = d.setdefault("days", {})
    days.setdefault(day, {}).setdefault(ck, {"count": 0, "items": []})
    row = days[day][ck]
    entry = {"id": str(item_id or "")[:60], "title": str(title or "")[:90],
             "at": now().isoformat(timespec="seconds"), "url": str(url or "")[:300],
             "fp": fp(title, text), "source": str(source or "")[:80]}
    url_key = str(url or "").strip()
    title_key = str(title or "").strip()[:90]
    for i in row.get("items") or []:
        if not isinstance(i, dict):
            continue
        i_url = str(i.get("url") or "").strip()
        i_title = str(i.get("title") or "").strip()[:90]
        same_url = bool(url_key) and i_url == url_key
        # 같은 제목 + (한쪽 URL 비어 있음) = 보낸 기록과 피드 확인이 같은 글을 가리키는 경우
        same_pending = bool(title_key) and i_title == title_key and (not url_key or not i_url)
        if same_url or same_pending:
            # 이미 오늘 올라간 같은 글 — 개수는 올리지 않고 시각·URL·제목만 채운다
            i.update({"at": entry["at"], "title": entry["title"] or i.get("title", ""),
                      "url": url_key or i_url})
            save_ledger(d)
            return i
    row["items"] = ([entry] + [i for i in (row.get("items") or []) if i.get("fp") != entry["fp"]])[:40]
    row["count"] = int(row.get("count") or 0) + 1
    d.setdefault("log", []).insert(0, {"at": entry["at"], "key": ck, "id": entry["id"], "url": entry["url"]})
    save_ledger(d)
    return entry


def _key_from_text(text: str) -> str:
    """보고 문구("인스타 @hamster... 실제 게시")에서 채널 키를 찾는다."""
    t = str(text or "").lower()
    table = [
        ("인스타", "instagram"), ("틱톡", "tiktok"), ("핀터레스트", "pinterest"),
        ("유튜브", "youtube"), ("쇼츠", "youtube"),
        ("네이버", "naver_blog"), ("티스토리", "tistory"),
        ("blogger", "blogger"), ("blogspot", "blogger"),
        ("스레드", "sns"), ("페이스북", "sns"),
        ("스마트스토어", "smartstore"),
        ("공모전", "contest"), ("접수", "contest"),
        ("검로드", "store"), ("크티", "store"), ("gumroad", "store"), ("play 북스", "store"),
        ("부크크", "store"), ("마플샵", "store"), ("spreadshirt", "store"), ("printful", "store"),
        ("ogq", "store"), ("adobe stock", "store"), ("kdp", "store"), ("payhip", "store"),
        ("메일", "email"), ("리틀리", "admin"),
    ]
    for word, key in table:
        if word in t:
            return key
    return ""


def backfill_from_reports(day: str | None = None, repo_root: str = ROOT) -> dict:
    """오늘 업무 보고의 '실제 게시·제출 완료'를 장부에 한 번만 옮긴다.

    왜: 한도표를 저녁에 넣었다면 그 전에 올린 글(Blogger 2건·인스타 1건…)이 장부에 없다.
    그 상태로 상한을 판단하면 이미 나간 하루 몫을 모른 채 같은 채널에 또 권하게 된다.
    그래서 오늘 보고에 이미 적힌 실제 게시를 한 번 채워 넣는다(같은 건은 id 로 걸러 한 번만).
    """
    day = day or today()
    path = os.path.join(repo_root, "data", "daily-reports", f"{day}.json")
    report = _load(path, {}) or {}
    d = load_ledger()
    added, skipped = [], 0
    for x in (report.get("done") or []):
        if not isinstance(x, dict):
            continue
        status = str(x.get("status") or "")
        bundle = str(x.get("bundle") or "")
        if "게시" not in status and "실제 게시" not in bundle and "제출 완료" not in status:
            continue
        title = str(x.get("title") or bundle)
        key = _key_from_text(f"{bundle} {title}")
        if not key:
            continue
        at = str(x.get("at") or "")[:16]
        rid = f"report:{key}:{at}:{title[:30]}"
        rows = ((d.get("days") or {}).get(day) or {}).get(key) or {}
        link = str(x.get("link") or "").strip()
        if any(str(i.get("id")) == rid for i in (rows.get("items") or [])) or \
                (link and any(str(i.get("url") or "").strip() == link for i in (rows.get("items") or []))):
            skipped += 1
            continue
        days = d.setdefault("days", {})
        days.setdefault(day, {}).setdefault(key, {"count": 0, "items": []})
        row = days[day][key]
        row["items"] = ([{"id": rid, "title": title[:90], "at": x.get("at") or "",
                         "url": x.get("link") or "", "fp": "", "source": "report"}]
                        + list(row.get("items") or []))[:40]
        row["count"] = int(row.get("count") or 0) + 1
        added.append({"key": key, "title": title[:60]})
    if added:
        save_ledger(d)
    return {"ok": True, "day": day, "added": added, "skipped": skipped}


def dedupe_day(day: str | None = None) -> dict:
    """같은 글을 두 번 센 장부를 바로잡는다 — 같은 URL·같은 제목이면 1건으로 합친다.

    왜: 발행 기록(pending_publish·sync_blogger)과 보고 백필이 같은 글을 각각 남겨
    Blogger 1편이 2/2 로, 인스타 1건이 2/2 로 잡혔다. 그 상태로는 실제보다 먼저 상한이 막힌다.
    """
    day = day or today()
    d = load_ledger()
    removed: list[dict] = []
    for k, row in ((d.get("days") or {}).get(day) or {}).items():
        items = [i for i in (row.get("items") or []) if isinstance(i, dict)]
        seen: set = set()
        keep: list[dict] = []
        for i in items:
            u = str(i.get("url") or "").strip()
            t = str(i.get("title") or "").strip()[:90]
            key = (u, t) if u else None
            if key is not None and key in seen:
                removed.append({"channel": k, "id": i.get("id"), "url": u})
                continue
            if key is not None:
                seen.add(key)
            keep.append(i)
        if len(keep) != len(items):
            row["items"] = keep
            row["count"] = max(0, int(row.get("count") or 0) - (len(items) - len(keep)))
    if removed:
        save_ledger(d)
    return {"ok": True, "day": day, "removed": removed, "count": len(removed)}


def _next_slot(c: dict, u: dict) -> str:
    """다음 발행 가능 시각(사람이 읽는 형태)."""
    if c["daily"] is not None and u["count"] >= int(c["daily"]):
        return "내일"
    last = _last_at(u["items"])
    if last is not None and c.get("gap_min"):
        nxt = last + timedelta(minutes=int(c["gap_min"]))
        if now() < nxt:
            return nxt.strftime("%H:%M")
    return "지금"


def _queue_rows(queue: dict | None) -> dict:
    """대기열의 활성 카드(대기·보류)를 채널별로 센다."""
    q = queue if isinstance(queue, dict) else _load(QUEUE, {})
    out: dict[str, int] = {}
    fam: dict[str, int] = {k: 0 for k, _n, _w in FAMILIES}
    for x in (q.get("items") or []):
        if not isinstance(x, dict) or x.get("status") not in ("대기", "보류"):
            continue
        k = norm_key(x.get("platform_key") or "")
        out[k] = out.get(k, 0) + 1
        f = family_of(x)
        if f in fam:
            fam[f] += 1
    return {"platforms": out, "families": fam}


def family_of(item: dict) -> str:
    """카드 하나를 대표가 요구한 4분류 중 하나로 붙인다(대시보드 표시용)."""
    cat = str(item.get("category") or "").lower()
    track = f"{item.get('track') or ''} {item.get('sub_track') or ''}".lower()
    key = norm_key(item.get("platform_key") or "")
    if cat == "contest":
        return "contest"
    if cat in ("coupang", "affiliate"):
        return "commerce"
    text = f"{track} {item.get('title') or ''}".lower()
    if any(w in text for w in ("번역", "전자책", "굿즈", "이모티콘", "스톡", "ebook", "goods", "translation")):
        return "digital"
    if key in ("instagram", "tiktok", "youtube") or any(w in text for w in ("숏폼", "릴스", "쇼츠", "shorts")):
        return "shortform"
    if cat in ("storefront",):
        return "digital"
    if cat == "youtube":
        return "shortform"
    return "other"


def state(queue: dict | None = None) -> dict:
    """대시보드용 한 장 요약 — 채널별 상태 + 4분류 현황 + 오늘 합계."""
    d = load_ledger()
    qrows = _queue_rows(queue)
    rows = []
    used_total, cap_total, active_channels = 0, 0, 0
    for key, c in CAPS.items():
        if key in ("admin",):
            continue                                     # 작업 칸은 표에 따로 두지 않는다
        u = usage(d, key)
        verdict = check(key, d=d)
        rows.append({
            "key": key, "label": c["label"], "daily": c["daily"], "gap_min": c.get("gap_min", 0),
            "used": u["count"], "remain": verdict.get("remain"),
            "queued": qrows["platforms"].get(key, 0),
            "queue_cap": (int(c["daily"]) * QUEUE_DAYS) if c["daily"] is not None else None,
            "next_at": _next_slot(c, u),
            "blocked": "" if verdict.get("ok") else verdict.get("reason", ""),
            "why": c.get("why", ""),
        })
        if c["daily"] is not None:
            used_total += u["count"]
            cap_total += int(c["daily"])
            active_channels += 1
    rows.sort(key=lambda r: (r["queued"] == 0, r["daily"] or 99, r["key"]))

    admin = usage(d, "admin")
    q = queue if isinstance(queue, dict) else _load(QUEUE, {})
    fams = []
    famq = qrows["families"]
    for key, name, words in FAMILIES:
        fams.append({"key": key, "name": name, "queued": famq.get(key, 0)})
    return {
        "schema": 1,
        "updated_at": now().isoformat(timespec="seconds"),
        "day": today(),
        "note": ("사이트 정책이 확인된 값만 표에 넣었고, 확인 안 된 채널은 보수적으로 낮췄습니다. "
                 "자동화는 문안·한도 계산까지 — 로그인·게시 버튼은 사람이 누릅니다."),
        "platforms": rows,
        "families": fams,
        "queue": {"count": q.get("count", 0), "pending": q.get("pending", 0),
                  "done": q.get("done", 0), "archived": q.get("archive_total", len(q.get("archive") or [])),
                  "archived_this_run": q.get("archived_this_run", 0)},
        "today_used": used_total,
        "today_cap": cap_total,
        "channels": active_channels,
        "admin_used": admin["count"],
        "log": (d.get("log") or [])[:12],
    }


def write_state(queue: dict | None = None) -> dict:
    st = state(queue)
    _save(os.path.join(ROOT, "data", "platform-guard.json"), st)
    return st


def status_text() -> str:
    st = state()
    lines = [f"🚦 플랫폼 안전 한도 — {st['day']} · 오늘 발행 {st['today_used']}건 / 채널 {st['channels']}곳",
             f"   대기열 {st['queue']['pending']}건(보관 누적 {st['queue']['archived']}건)"]
    for r in st["platforms"]:
        capv = "공고별 1회" if r["daily"] is None else f"{r['used']}/{r['daily']}"
        flag = "⛔" if r["blocked"] else "✅"
        lines.append(f"  {flag} {r['label']:<22} {capv:>9} · 대기 {r['queued']:>2}"
                     f" · 다음 {r['next_at']:<5} {r['blocked']}")
    for f in st["families"]:
        lines.append(f"  · {f['name']}: 대기 {f['queued']}건")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="플랫폼 안전 한도(제재 방지) 계산기")
    ap.add_argument("--status", action="store_true", help="채널별 오늘 상태")
    ap.add_argument("--json", action="store_true", help="data/platform-guard.json 갱신(대시보드)")
    ap.add_argument("--check", default="", help="채널 키(예: instagram)")
    ap.add_argument("--record", default="", help="실제 발행 기록을 남길 채널 키")
    ap.add_argument("--id", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--text", default="")
    ap.add_argument("--url", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--backfill", action="store_true", help="오늘 업무 보고의 실제 게시·제출을 장부에 한 번 채워 넣기")
    ap.add_argument("--dedupe", action="store_true", help="같은 글을 두 번 센 오늘 장부를 1건으로 합치기")
    args = ap.parse_args()

    if args.dedupe:
        print(json.dumps(dedupe_day(), ensure_ascii=False, indent=1))
        return 0
    if args.backfill:
        print(json.dumps(backfill_from_reports(), ensure_ascii=False, indent=1))
        return 0

    if args.check:
        print(json.dumps(check(args.check, args.title, args.text, args.source), ensure_ascii=False, indent=1))
        return 0
    if args.record:
        print(json.dumps(record(args.record, args.id, args.title, args.text, args.url, args.source),
                         ensure_ascii=False, indent=1))
        return 0
    if args.json:
        st = write_state()
        print(f"[guard] data/platform-guard.json 갱신 — 채널 {len(st['platforms'])}곳 · 대기열 {st['queue']['pending']}건")
        return 0
    print(status_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
