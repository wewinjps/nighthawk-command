#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나이트호크 자가 복구·격리 엔진 — 한 항목이 막혀도 회차 전체(8/8)는 스스로 끝까지 간다.

왜 필요한가
  트랙 하나가 통째로 실패하면 finalize 가 '이전 결과로 채우는' 정도는 이미 했다.
  그러나 실제 장애는 대부분 **항목 1건**에서 난다. 보안 필터에 걸린 카드, 금칙 표현이 섞인 카드,
  같은 제목이 이미 라이브에 올라간 카드, 본문이 비어 나온 카드 — 이것들이 섞이면 그 카테고리 건수가
  모자라 회차가 '부분 완료'로 떨어진다. 이 모듈은 그 1건만 **격리(quarantine)** 하고,
  같은 카테고리의 예비 주제(이전 회차 카드 → 생산 은행의 다른 슬롯)로 **즉시 채워** 목표 건수를 지킨다.

원칙
  · 숫자를 지어내지 않는다. 채운 카드는 어디서 왔는지(shard.selfheal)에 남긴다.
  · 격리한 항목은 24시간 뒤 다시 시도한다(일시적 필터·API 오류가 영구 차단이 되지 않게).
  · 이 파일은 트랙 러너가 읽기만 하고, 원장(data/selfheal.json) 쓰기는 finalize 한 곳에서만 한다
    (여러 잡이 동시에 쓰면 서로 덮어쓴다).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
LEDGER_PATH = os.path.join(DATA, "selfheal.json")
KST = timezone(timedelta(hours=9))

QUARANTINE_HOURS = 24          # 격리 후 다시 시도하기까지
MAX_QUARANTINE_DAYS = 14       # 같은 항목이 계속 걸리면 기록만 남기고 더는 재시도 알림을 만들지 않는다

# 개인정보·비밀값 — 결과물에 절대 들어가면 안 되는 값(대표 실제 값 + 일반 패턴)
PERSONAL_PATTERNS = [
    ("주민등록번호", re.compile(r"\b\d{6}\s?-\s?\d{7}\b")),
    ("휴대폰 번호", re.compile(r"\b01[016789][-\s]?\d{3,4}[-\s]?\d{4}\b")),
    ("이메일 주소", re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")),
    ("계좌번호", re.compile(r"\b\d{3}-\d{4}-\d{4}\b")),
    ("대표 실명", re.compile(r"장평세|김하늘")),
    ("자택 상세주소", re.compile(r"서대구로\s*8길|위즈덤\s*501")),
]
# 본문이 이보다 짧으면 '카드'로 보지 않는다(껍데기 목록 금지)
MIN_BODY = 120
# 내부 요약·브리핑은 짧은 것이 정상 — 분량 검사에서 뺄다(2026-12-16: 118자 브리핑이 계속 격리되던 원인)
INTERNAL_CATS = ("brief", "summary", "run-summary")


def now_kst() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime | None = None) -> str:
    return (dt or now_kst()).isoformat(timespec="seconds")


def load(path: str = LEDGER_PATH) -> dict:
    """원장을 읽는다. 깨졌으면 빈 원장으로 시작한다(회차를 멈추지 않는다)."""
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        if not isinstance(doc, dict):
            raise ValueError("root")
        doc.setdefault("schema", 1)
        doc.setdefault("items", {})
        doc.setdefault("stats", {})
        return doc
    except Exception:                                    # noqa: BLE001
        return {"schema": 1, "updated_at": "", "items": {}, "stats": {},
                "note": "원장이 없거나 깨져 새로 시작했습니다."}


def save(doc: dict, path: str = LEDGER_PATH) -> dict:
    doc["schema"] = 1
    doc["updated_at"] = _iso()
    items = doc.get("items") or {}
    doc["open"] = sum(1 for v in items.values() if isinstance(v, dict) and v.get("status") == "quarantine")
    doc["count"] = len(items)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    return doc


def sig_of(item: dict) -> str:
    """항목 서명 — 카테고리 + 제목(공백·기호 제거). 같은 제목이 다시 나와도 같은 서명이다."""
    cat = str(item.get("category") or "")
    title = re.sub(r"\s+", "", str(item.get("title") or ""))[:120]
    return cat + "|" + hashlib.sha1(title.encode("utf-8")).hexdigest()[:12]


def _age_hours(iso: str | None) -> float:
    try:
        dt = datetime.fromisoformat(str(iso))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return (now_kst() - dt).total_seconds() / 3600
    except Exception:                                    # noqa: BLE001
        return 1e9


def is_quarantined(doc: dict, item: dict) -> tuple[bool, dict]:
    """지금 이 항목이 격리 중인가. 24시간이 지나면 다시 시도한다(자동 해제)."""
    rec = (doc.get("items") or {}).get(sig_of(item))
    if not isinstance(rec, dict) or rec.get("status") != "quarantine":
        return False, rec or {}
    if _age_hours(rec.get("last_at")) >= QUARANTINE_HOURS:
        return False, rec                                # 재시도 시간이 됐다
    return True, rec


def scan(items: list, *, banned=(), doc: dict | None = None) -> tuple[list, list]:
    """항목별 정적 검사 — 통과분과 격리분을 나눈다.

    검사: 본문 길이 / 금칙 표현 / 개인정보·비밀값 / 같은 회차 중복(제목·id) / 격리 원장
    중복은 격리하지 않고 이번 회차에서만 빼다(중복 목록은 호출자가 기록).
    """
    doc = doc or {"items": {}}
    clean, rejected, seen_keys, seen_titles = [], [], set(), set()
    duplicate: list = []
    for it in (items or []):
        if not isinstance(it, dict):
            continue
        why = ""
        body = str(it.get("body") or "")
        title = str(it.get("title") or "").strip()
        if not title:
            why = "제목 없음"
        elif len(body.strip()) < MIN_BODY and str(it.get("category") or "") not in INTERNAL_CATS:
            why = f"본문 {len(body.strip())}자(최소 {MIN_BODY}자)"
        if not why:
            hit = [w for w in banned if w and w in (title + " " + body)]
            if hit:
                why = "금칙 표현: " + ", ".join(hit[:3])
        if not why:
            for label, rx in PERSONAL_PATTERNS:
                # 공모전 카드의 권리 고지문(창작자 실명)은 플랫폼이 요구하는 필수 표기다.
                #   라이브 페이지로 나갈 때는 live_publish.scrub 이 '창작자'로 바꾼다.
                if label == "대표 실명" and str(it.get("category") or "") == "contest":
                    continue
                if rx.search(title + "\n" + body):
                    why = "개인정보 패턴: " + label
                    break
        key = str(it.get("id") or "")
        tkey = re.sub(r"\s+", "", title)
        if not why and ((key and key in seen_keys) or (tkey and tkey in seen_titles)):
            # 2026-12-16: 같은 회차 중복은 '결함'이 아니다 — 이번 회차에서만 빼고, 격리 원장에는
            #   남기지 않는다. (예전에는 제목이 매 회차 같은 카드가 영구 격리되어 그 칸이 계속 비었다)
            duplicate.append({"id": it.get("id"), "title": title[:80], "category": str(it.get("category") or "")})
            continue
        if not why:
            q, rec = is_quarantined(doc, it)
            if q:
                base = str(rec.get("reason") or "").strip()
                # 사유가 '격리 중(격리 중(...))'처럼 겹쳐 쌓이지 않게 원인만 남긴다.
                while base.startswith("격리 중(") and base.endswith(")"):
                    base = base[len("격리 중("):-1].strip()
                why = "격리 중(" + base[:60] + ")"
        if why:
            rejected.append({"id": it.get("id"), "title": title[:80], "why": why,
                             "category": str(it.get("category") or "")})
            continue
        clean.append(it)
        if key:
            seen_keys.add(key)
        if tkey:
            seen_titles.add(tkey)
    scan.last_duplicates = duplicate       # 호출자가 샤드에 남길 수 있게
    return clean, rejected


def quarantine(doc: dict, item: dict, reason: str, track: str = "") -> dict:
    """항목 1건을 격리 원장에 남긴다(같은 서명은 횟수를 올린다)."""
    sig = sig_of(item)
    items = doc.setdefault("items", {})
    rec = items.get(sig) if isinstance(items.get(sig), dict) else {}
    rec.update({
        "sig": sig,
        "category": item.get("category") or "",
        "title": str(item.get("title") or "")[:100],
        "track": track or rec.get("track", ""),
        "status": "quarantine",
        "reason": str(reason)[:200],
        "count": int(rec.get("count") or 0) + 1,
        "first_at": rec.get("first_at") or _iso(),
        "last_at": _iso(),
    })
    items[sig] = rec
    return rec


def release(doc: dict, item: dict, note: str = "") -> bool:
    """다시 통과했으면 격리를 푼다(원장에는 이력만 남긴다)."""
    sig = sig_of(item)
    rec = (doc.get("items") or {}).get(sig)
    if not isinstance(rec, dict) or rec.get("status") != "quarantine":
        return False
    rec["status"] = "released"
    rec["released_at"] = _iso()
    if note:
        rec["release_note"] = str(note)[:120]
    return True


def _sig_set(items: list) -> set:
    return {sig_of(x) for x in items if isinstance(x, dict)}


def reserve_pool(category: str, *, exclude: set, banned=(), need: int = 3,
                 slot_shift: int = 1, now: datetime | None = None) -> list:
    """생산 은행의 **다른 슬롯**에서 같은 카테고리 예비 주제를 꺼낸다(대체 엔진).

    실패해도 조용히 빈 목록을 돌려준다 — 예비 주제를 못 구했다고 회차를 멈추지 않는다.
    """
    if need <= 0:
        return []
    try:
        import production_bank as P                      # 지연 import — 무거운 모듈
        now = now or now_kst()
        slot = (now.timetuple().tm_yday * 12) + (now.hour // 2) + int(slot_shift)
        rows = [r for r in (P.build_production(slot, now) or []) if r.get("category") == category]
        out = []
        for r in rows:
            if sig_of(r) in exclude:
                continue
            if any(w and w in (str(r.get("title") or "") + " " + str(r.get("body") or "")) for w in banned):
                continue
            out.append(r)
            if len(out) >= need:
                break
        return out
    except Exception:                                    # noqa: BLE001
        return []


def topup(items: list, need: int, *, category: str, prev_items: list, banned=(),
          doc: dict | None = None, slot_shift: int = 1, now: datetime | None = None) -> dict:
    """한 카테고리를 목표 건수까지 채운다 — (1) 이번 결과 → (2) 이전 회차 → (3) 예비 슬롯.

    반환: {items, from_prev, from_reserve, short}
    """
    doc = doc if doc is not None else {"items": {}}
    got = [x for x in items if isinstance(x, dict)]
    have = len(got)
    from_prev = from_reserve = 0
    if have < need:
        used = _sig_set(got)
        for cand in (prev_items or []):
            if have >= need:
                break
            if not isinstance(cand, dict) or cand.get("category") != category:
                continue
            if sig_of(cand) in used:
                continue
            if any(w and w in (str(cand.get("title") or "") + " " + str(cand.get("body") or "")) for w in banned):
                continue
            q, _ = is_quarantined(doc, cand)
            if q:
                continue
            got.append(cand)
            used.add(sig_of(cand))
            have += 1
            from_prev += 1
    if have < need:
        used = _sig_set(got)
        for cand in reserve_pool(category, exclude=used, banned=banned,
                                 need=need - have, slot_shift=slot_shift, now=now):
            got.append(cand)
            have += 1
            from_reserve += 1
    return {"items": got[:need] if have >= need else got, "from_prev": from_prev,
            "from_reserve": from_reserve, "short": max(0, need - have)}


def heal_categories(items: list, cats: list, *, counts: dict, prev_items: list, banned=(),
                    doc: dict | None = None, now: datetime | None = None) -> dict:
    """트랙이 맡은 카테고리 전부를 목표 건수로 맞춘다.

    반환: {items, filled:[...], short:{cat:n}}
    """
    doc = doc if doc is not None else {"items": {}}
    by_cat: dict[str, list] = {}
    for it in (items or []):
        if isinstance(it, dict):
            by_cat.setdefault(it.get("category") or "", []).append(it)
    out, filled, short = [], [], {}
    for i, cat in enumerate(cats):
        need = int((counts or {}).get(cat, 0))
        res = topup(by_cat.get(cat) or [], need, category=cat, prev_items=prev_items,
                    banned=banned, doc=doc, slot_shift=i + 1, now=now)
        out.extend(res["items"])
        if res["from_prev"] or res["from_reserve"]:
            filled.append({"category": cat, "from_prev": res["from_prev"],
                           "from_reserve": res["from_reserve"], "need": need})
        if res["short"]:
            short[cat] = res["short"]
    return {"items": out, "filled": filled, "short": short}


def record_track_error(doc: dict, track: str, error: str, when: str = "") -> dict:
    """트랙 전체 실패도 서명으로 남겨, 같은 원인이 반복되면 다음 회차에 먼저 보이게 한다."""
    key = f"track|{track}"
    items = doc.setdefault("items", {})
    rec = items.get(key) if isinstance(items.get(key), dict) else {}
    rec.update({"sig": key, "category": "track", "title": track, "track": track,
                "status": "quarantine", "reason": str(error)[:200],
                "count": int(rec.get("count") or 0) + 1,
                "first_at": rec.get("first_at") or _iso(), "last_at": when or _iso()})
    items[key] = rec
    return rec


def release_track_error(doc: dict, track: str, note: str = "") -> bool:
    """트랙이 다음 회차에 정상 완료되면 '트랙 전체 실패' 기록을 푼다(원장에는 이력만 남긴다).

    record_track_error 는 같은 원인이 반복되는지 보려고 남기는 기록이다. 성공한 회차 뒤에도
    격리 상태로 남아 있으면 화면에는 '7개 트랙 고장'으로 보이므로, 정상 완료를 확인한 회차에서 푼다.
    """
    rec = (doc.get("items") or {}).get(f"track|{track}")
    if not isinstance(rec, dict) or rec.get("status") != "quarantine":
        return False
    rec["status"] = "released"
    rec["released_at"] = _iso()
    if note:
        rec["release_note"] = str(note)[:120]
    return True


def summary(doc: dict) -> dict:
    items = doc.get("items") or {}
    open_q = [v for v in items.values() if isinstance(v, dict) and v.get("status") == "quarantine"]
    released = [v for v in items.values() if isinstance(v, dict) and v.get("status") == "released"]
    reasons: dict[str, int] = {}
    for v in open_q:
        r = str(v.get("reason") or "")[:40]
        reasons[r] = reasons.get(r, 0) + 1
    return {
        "tracked": len(items), "quarantine": len(open_q), "released": len(released),
        "top_reasons": sorted(({"reason": k, "count": n} for k, n in reasons.items()),
                              key=lambda x: -x["count"])[:5],
        "updated_at": doc.get("updated_at", ""),
    }
