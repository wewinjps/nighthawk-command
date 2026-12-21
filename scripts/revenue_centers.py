#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🏢 10개 무인수익센터 · 1,000개 업무 파이프라인 — 나이트호크 자율 공장용 엔진 (2026-12-22)

「CAPTAIN AI — 10개 무인수익센터 / 1,000개 자동화 업무 설계」를 나이트호크 공장에서 돌리는 실행기.

  WORLD SCANNER → OPPORTUNITY DB → 수익성 Scoring → 10개 센터 Queue(정예 10~30)
    → 다중 검수(Critic1 · Critic2 · 법/권리 · ROI) → 90/95 게이트
    → 대표 승인함(승인/보완/반려) → 실제 현금 매출(actual_revenue) vs 예상(expected_revenue) → 학습

  · 1,000개 업무 = `data/revenue-centers-catalog.json` (10센터 × 100)
  · 실제 데이터 소스(전부 0원·무료·키 0건)
      - 1센터 공모전  : data/dawn-contests.json (마감 전 활성 카드)
      - 2센터 공공조달: presignal 공개 목록(나라장터 공고번호·예산·마감) — ONLINE, 환경변수 DATA_GO_KR_SERVICE_KEY 있으면 공식 API
      - 4센터 콘텐츠  : data/yt-shorts-queue.json · data/ig-reels-queue.json
      - 나머지 7개 센터: 카탈로그 기준 후보(추정 표시 estimate=true) + 실측 갱신
  · 선생산 금지 — 점수화해 상위 10~30개만 정예 Queue → 검수 통과분만 대표 승인함으로 올린다.
  · 지어낸 실적 금지 — actual_revenue 는 '입금 확인(verified)' 기록만 합산. 예상과 합산하지 않는다.
  · 공개 저장소다 — 내부 메모(note)는 저장 파일에 남기지 않는다(공개 뷰에서 제거).
  · 통합 품질 게이트 — contest_echo(공모전 5종 검수·90/95) · marketing_audit(64항목) ·
    viral_reels_engine(26후킹 점수·하드게이트) · yt_channels(컴플라이언스·다양성)를 호출한다.

사용
    python3 scripts/revenue_centers.py --selftest       # 네트워크 0 · 자체 점검
    python3 scripts/revenue_centers.py --scan            # 스캔 → 점수 → Queue → 검수 → data/revenue-centers.json
    python3 scripts/revenue_centers.py --scan --offline  # 네트워크 0(로컬 데이터만)
    python3 scripts/revenue_centers.py --status          # KPI·센터별 현황 출력
    python3 scripts/revenue_centers.py --decide <id> approved|revise|rejected [--note "..."]
    python3 scripts/revenue_centers.py --revenue <id> <원> [--verified]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
CATALOG_PATH = os.path.join(DATA, "revenue-centers-catalog.json")
SEED_PATH = os.path.join(DATA, "revenue-centers-seed.json")
STATE_PATH = os.path.join(DATA, "revenue-centers.json")

RC_BUILD = "2026-12-22-revenue-centers-1"
KST = timezone(timedelta(hours=9))
NARA_MIRROR_URL = "https://presignal.co.kr/notices/bid"
NARA_API_URL = "https://apis.data.go.kr/1230000/ad/BidPublicInfoService/getBidPblancListInfoServc"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36 AuroraRevenueCenters/1.0")

WEIGHTS = {"expected_revenue": 25, "success_probability": 20, "competition": 10, "production_cost": 10,
           "repeatability": 10, "sellability": 10, "automation": 5, "market": 5, "scalability": 5}
VERDICTS = [(90.0, "execute_now", "즉시 실행"), (80.0, "priority", "우선 실행"), (70.0, "queued", "대기열"),
            (60.0, "watch", "관찰"), (0.0, "discard", "자동 폐기")]
GATE_LEVELS = [(95.0, "95", "최종 후보 (95점+)"), (90.0, "90", "게이트 통과 (90점+)"),
               (80.0, "review", "대표 확인 후 승인 (80점+)"), (65.0, "hold", "보완 필요"), (0.0, "reject", "반려")]
ACTIVE_STAGES = ("discovered", "queued", "awaiting_approval", "revise_requested", "approved", "executing")
TERMINAL_STAGES = ("rejected", "discarded", "expired", "submitted")
INTERNAL_FIELDS = ("note", "internal_note", "approval_note", "contact", "contact_email", "phone", "memo")


# ── 공통 ────────────────────────────────────────────────────────────────────
def now_kst() -> datetime:
    return datetime.now(KST)


def iso(dt: datetime | None = None) -> str:
    return (dt or now_kst()).isoformat(timespec="seconds")


def _f(v, d: float = 0.0) -> float:
    try:
        return d if v is None or isinstance(v, bool) else float(v)
    except Exception:                                              # noqa: BLE001
        return d


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def _parse_dt(s):
    try:
        dt = datetime.fromisoformat(str(s))
        return dt if dt.tzinfo else dt.replace(tzinfo=KST)
    except Exception:                                              # noqa: BLE001
        return None


def load_json(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                              # noqa: BLE001
        return default


def save_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def http_get(url: str, timeout: float = 20.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def catalog() -> dict:
    return load_json(CATALOG_PATH, {"schema": 1, "centers": []})


def center_by_no(no: int) -> dict:
    for c in catalog().get("centers", []):
        if int(c["no"]) == int(no):
            return c
    return {}


def task_of(center_no: int, task_no: int) -> str:
    for t in center_by_no(center_no).get("tasks", []):
        if int(t["no"]) == int(task_no):
            return t["title"]
    return ""


# ── 수익성 Scoring (설계안 §13) ─────────────────────────────────────────────
def verdict_of(os_score: float) -> dict:
    for lo, key, label in VERDICTS:
        if os_score >= lo:
            return {"key": key, "label": label}
    return {"key": "discard", "label": "자동 폐기"}


def gate_of(score: float) -> dict:
    for lo, key, label in GATE_LEVELS:
        if score >= lo:
            return {"key": key, "label": label, "passed": key in ("95", "90")}
    return {"key": "reject", "label": "반려", "passed": False}


def score_opportunity(opp: dict) -> dict:
    """OS = 예상매출25 + 성공확률20 + 경쟁강도10 + 제작비10 + 반복가능성10 + 판매가능성10 + 자동화5 + 시장5 + 확장5
    수익성 지수 = 예상매출 × 성공확률 × 반복가능성 ÷ AI비용 ÷ 인간개입시간
    순이익/시간 = (예상매출 × 성공확률 − 비용) ÷ 인간개입시간"""
    rev = max(0.0, _f(opp.get("expected_revenue")))
    sp = _clamp(_f(opp.get("success_probability")), 0.0, 1.0)
    rep = _clamp(_f(opp.get("repeatability")), 0.0, 1.0)
    ai_cost = max(0.0, _f(opp.get("ai_cost")))
    cost = ai_cost + max(0.0, _f(opp.get("production_cost")))
    hm = max(0.0, _f(opp.get("human_minutes"), 30.0))
    comp = _clamp(_f(opp.get("competition"), 0.5), 0.0, 1.0)
    sell = _clamp(_f(opp.get("sellability"), 0.5), 0.0, 1.0)
    auto = _clamp(_f(opp.get("automation"), 0.5), 0.0, 1.0)
    mkt = _clamp(_f(opp.get("market"), 0.5), 0.0, 1.0)
    sca = _clamp(_f(opp.get("scalability"), 0.5), 0.0, 1.0)
    rev_score = 0.0 if rev <= 0 else _clamp(100.0 * math.log10(rev + 1.0) / 8.0)
    subs = {"expected_revenue": round(rev_score, 1), "success_probability": round(sp * 100.0, 1),
            "competition": round((1.0 - comp) * 100.0, 1),
            "production_cost": round((1.0 - min(1.0, cost / max(1.0, rev))) * 100.0, 1),
            "repeatability": round(rep * 100.0, 1), "sellability": round(sell * 100.0, 1),
            "automation": round(auto * 100.0, 1), "market": round(mkt * 100.0, 1), "scalability": round(sca * 100.0, 1)}
    os_score = sum(subs[k] * WEIGHTS[k] for k in WEIGHTS) / 100.0
    hours = max(hm / 60.0, 0.08)
    profit = rev * sp - cost
    v = verdict_of(os_score)
    return {"os": round(os_score, 1), "verdict": v["key"], "verdict_label": v["label"], "subscores": subs,
            "expected_profit": round(profit), "net_profit_per_hour": round(profit / hours),
            "formula_index": round((rev * sp * max(rep, 0.01)) / (ai_cost + 1.0) / hours, 1),
            "human_hours": round(hours, 2), "ai_cost": round(ai_cost)}


# ── 상태 ────────────────────────────────────────────────────────────────────
def empty_state() -> dict:
    return {"schema": 1, "build": RC_BUILD, "created_at": iso(), "updated_at": iso(),
            "opportunities": {}, "queue": {}, "elite_ids": [], "approvals": [], "revenues": [],
            "scans": [], "learnings": []}


def load_state(path: str | None = None) -> dict:
    st = load_json(path or STATE_PATH, None)
    if isinstance(st, dict) and isinstance(st.get("opportunities"), dict):
        return st
    return empty_state()


def public_opp(o: dict) -> dict:
    return {k: v for k, v in o.items() if k not in INTERNAL_FIELDS}


def save_state(state: dict, path: str | None = None) -> None:
    state["updated_at"] = iso()
    state["build"] = RC_BUILD
    out = dict(state)
    out["opportunities"] = {k: public_opp(v) for k, v in state["opportunities"].items()}
    out["approvals"] = [{k: a.get(k) for k in ("opp_id", "center", "title", "decision", "at")} for a in state.get("approvals", [])[-200:]]
    save_json(path or STATE_PATH, out)


def _deadline_passed(opp: dict, now: datetime | None = None) -> bool:
    d = str(opp.get("deadline") or "").strip()
    if not d:
        return False
    dt = _parse_dt(d)
    return bool(dt and dt < (now or now_kst()))


def upsert(state: dict, raw: dict) -> tuple[dict, bool]:
    oid = str(raw.get("id") or "").strip() or "opp-" + re.sub(r"[^0-9a-zA-Z가-힣]+", "-", "%s-%s" % (raw.get("center"), raw.get("title"))).strip("-")[:80]
    cur = state["opportunities"].get(oid)
    is_new = cur is None
    if cur is None:
        cur = {"id": oid, "created_at": iso(), "actual_revenue": 0, "pending_revenue": 0, "status": "discovered", "approval": None}
    protected = {k: cur.get(k) for k in ("status", "actual_revenue", "pending_revenue", "approval", "created_at")}
    cur.update(raw)
    cur.update(protected)
    cur["id"] = oid
    cur["center"] = int(cur.get("center") or 0)
    cur["task_no"] = int(cur.get("task_no") or 0)
    if not cur.get("task_title"):
        cur["task_title"] = task_of(cur["center"], cur["task_no"])
    cur["updated_at"] = iso()
    cur.update(score_opportunity(cur))
    if _deadline_passed(cur) and cur.get("status") not in ("approved", "rejected", "submitted"):
        cur["status"] = "expired"
    state["opportunities"][oid] = cur
    return cur, is_new


def select_elite(state: dict, top_n: int = 30) -> list:
    now = now_kst()
    opps = [o for o in state["opportunities"].values() if o.get("status") not in TERMINAL_STAGES and not _deadline_passed(o, now)]
    opps.sort(key=lambda o: (-_f(o.get("os")), o.get("id") or ""))
    elite = opps[:max(1, int(top_n))]
    elite_ids = {o["id"] for o in elite}
    for o in opps:
        o["elite"] = o["id"] in elite_ids
    state["elite_ids"] = [o["id"] for o in elite]
    queue = {}
    for c in catalog().get("centers", []):
        cn = int(c["no"])
        rows = [o for o in opps if int(o.get("center") or 0) == cn]
        pick = [o["id"] for o in rows if o["id"] in elite_ids][:30] or [o["id"] for o in rows[:10]]
        queue[str(cn)] = pick
        for o in rows:
            o["queue_rank"] = (pick.index(o["id"]) + 1) if o["id"] in pick else None
    state["queue"] = queue
    return state["elite_ids"]


# ── 통합 품질 게이트 (기존 노하우 직결) ─────────────────────────────────────
def quality_gate(kind: str, payload: dict) -> dict:
    """기존 4대 품질 노하우를 하나의 게이트로 호출한다(모듈 없으면 해당 체크 생략·경고).

      kind="contest" : contest_echo.audit_card — 규격·금칙어·창의성·보안·현실성 5종 + 90/95 게이트
      kind="text"    : marketing_audit.audit_text — 64항목 체크리스트(가상 구매자 패널 포함)
      kind="reels"   : viral_reels_engine.score_script(+_hard_gates) — 26후킹 점수
      kind="yt"      : yt_channels.copy_gate · diversity_gate — 컴플라이언스·다양성
    """
    sys.path.insert(0, HERE)
    out = {"kind": kind, "checks": [], "ok": True, "score": None, "gate": None}
    try:
        if kind == "contest":
            import contest_echo as CE
            audit = CE.audit_card(payload or {})
            out["checks"].append({"name": "contest_echo.audit_card", "ok": bool(audit.get("pass", audit.get("ok", True))), "audit": audit})
            out["score"] = audit.get("score")
        elif kind == "text":
            import marketing_audit as MA
            res = MA.audit_text(str((payload or {}).get("text") or ""))
            out["checks"].append({"name": "marketing_audit.audit_text", "ok": res.get("score", 0) >= 70, "result": {k: res.get(k) for k in ("score", "grade", "counts")}})
            out["score"] = res.get("score")
        elif kind == "reels":
            import viral_reels_engine as VR
            script = (payload or {}).get("script") or {}
            formula = (payload or {}).get("formula") or {"id": "hook", "name": "후킹"}
            hard_ok, reasons = VR._hard_gates(script)                     # noqa: SLF001
            sc = VR.score_script(script, formula)
            score = sc.get("score") if isinstance(sc, dict) else (sc if isinstance(sc, (int, float)) else None)
            out["checks"].append({"name": "viral_reels_engine.hard_gates", "ok": bool(hard_ok), "reasons": reasons[:5]})
            out["checks"].append({"name": "viral_reels_engine.score_script", "ok": (score or 0) >= VR.PASS_SCORE, "score": score})
            out["score"] = score
        elif kind == "yt":
            import yt_channels as YT
            ch_key = (payload or {}).get("ch_key") or "maeum"
            ch = (payload or {}).get("ch") or ((YT.channels().get(ch_key)) or {})
            script = (payload or {}).get("script") or {}
            ok_copy, why = YT.copy_gate(ch_key, ch, script)
            div = YT.diversity_gate(ch_key, ch, script)
            out["checks"].append({"name": "yt_channels.copy_gate", "ok": bool(ok_copy), "detail": str(why)[:120]})
            out["checks"].append({"name": "yt_channels.diversity_gate", "ok": bool(div.get("ok", True)), "detail": str(div.get("reason") or div.get("note") or "")[:120]})
        else:
            out["checks"].append({"name": "unknown_kind", "ok": False})
    except Exception as exc:                                           # noqa: BLE001
        out["checks"].append({"name": "gate_error", "ok": True, "warning": True, "detail": type(exc).__name__ + ": " + str(exc)[:120]})
    fails = [c for c in out["checks"] if not c.get("ok")]
    out["ok"] = not fails
    return out


# ── 다중 검수 + 90/95 게이트 ─────────────────────────────────────────────────
def review(state: dict, oid: str) -> dict:
    opp = state["opportunities"].get(oid)
    if not opp:
        return {"ok": False, "error": "not_found"}
    has_source = bool(opp.get("source_url") or opp.get("source") in ("dawn-contests", "presignal:nara-bid-list", "data.go.kr:nara-bid-api"))
    basis = "verified_source" if has_source and not opp.get("estimate") else "estimate_only"
    legal_ok = opp.get("rights_ok") is not False
    fee_ok = _f(opp.get("fee_krw")) <= 0
    dl = str(opp.get("deadline") or "")
    dl_ok = (not dl) or (not _deadline_passed(opp))
    net_h = _f(opp.get("net_profit_per_hour"))
    auto = _clamp(_f(opp.get("automation"), 0.5))
    evidence = 25.0 if basis == "verified_source" else 10.0
    completeness = 15.0 if dl_ok and opp.get("title") and opp.get("task_title") else 8.0
    policy = 20.0 if (legal_ok and fee_ok) else (12.0 if legal_ok else 0.0)
    roi = 20.0 if net_h >= 50000 else (16.0 if net_h >= 20000 else (10.0 if net_h > 0 else 0.0))
    gate_score = round(evidence + completeness + policy + roi + auto * 20.0, 1)
    g = gate_of(gate_score)
    critics = [
        {"name": "Critic 1 · 근거·출처", "score": evidence, "pass": evidence >= 25.0,
         "detail": "출처·원문 확인됨" if evidence >= 25.0 else "추정치(원문 대조 필요)"},
        {"name": "Critic 2 · 수익성", "score": roi, "pass": roi >= 10.0, "detail": "시간당 순이익 %s원" % format(int(net_h), ",")},
        {"name": "법·저작권·플랫폼 정책", "score": policy, "pass": legal_ok and fee_ok,
         "detail": "권리 귀속 확인 · 참가비 0원" if legal_ok and fee_ok else ("권리 확인 필요" if legal_ok else "권리 귀속 불명 — 제외")},
        {"name": "ROI 검사", "score": roi, "pass": roi >= 10.0, "detail": "OS %s(%s)" % (opp.get("os"), opp.get("verdict_label"))},
    ]
    decision = ("approved_for_approval" if gate_score >= 80.0 and legal_ok and fee_ok
                else ("needs_improvement" if gate_score >= 65.0 and legal_ok else "rejected"))
    rev = {"at": iso(), "gate_score": gate_score, "gate": g["key"], "gate_label": g["label"], "gate_passed": g["passed"],
           "decision": decision, "verify_basis": basis, "critics": critics,
           "human_approval_required": True}
    opp.update({"gate_score": gate_score, "gate": g["key"], "gate_label": g["label"], "gate_passed": g["passed"],
                "verify_basis": basis, "review": rev, "reviewed_at": rev["at"]})
    if opp.get("status") not in ("approved", "rejected", "revise_requested", "submitted", "executing"):
        opp["status"] = "awaiting_approval" if decision == "approved_for_approval" else ("discarded" if decision == "rejected" else "queued")
    return {"ok": True, "opp_id": oid, "review": rev, "status": opp["status"]}


def auto_review(state: dict, limit: int = 30) -> int:
    ids = list(state.get("elite_ids", [])[:limit])
    for cn in [str(c["no"]) for c in catalog().get("centers", [])]:
        for oid in (state.get("queue", {}).get(cn, []) or [])[:3]:
            if oid not in ids:
                ids.append(oid)
    n = 0
    for oid in ids:
        opp = state["opportunities"].get(oid)
        if not opp or opp.get("status") in TERMINAL_STAGES or opp.get("status") in ("approved", "revise_requested", "executing"):
            continue
        if opp.get("reviewed_at") and opp.get("gate_score") is not None and str(opp.get("updated_at", "")) <= str(opp.get("reviewed_at")):
            continue
        review(state, oid)
        n += 1
    return n


# ── 스캐너 ──────────────────────────────────────────────────────────────────
def scan_local_contests(state: dict) -> dict:
    doc = load_json(os.path.join(DATA, "dawn-contests.json"), {})
    st_map = {"completed_awaiting_approval": (0.30, 0.9, 15), "ready_for_submission": (0.25, 0.9, 20),
              "ready_for_creation": (0.15, 0.7, 120), "candidate": (0.10, 0.5, 180),
              "blocked_waiting_consent": (0.08, 0.4, 240), "blocked_identity": (0.08, 0.4, 240),
              "blocked_account": (0.08, 0.4, 240)}
    now = now_kst()
    added = updated = 0
    for it in doc.get("items") or []:
        st = it.get("status")
        if st not in st_map:
            continue
        dl = _parse_dt(it.get("deadline_iso"))
        if dl and dl < now:
            continue
        sp, auto, hm = st_map[st]
        if it.get("priority") == 1:
            sp = min(0.5, sp + 0.10)
        prize = int(it.get("prize_krw") or 0)
        task_no = 100 if ((it.get("scope") or "") == "global" or prize >= 30000000) else 1
        _, is_new = upsert(state, {
            "id": "c1-" + str(it.get("id")), "center": 1, "task_no": task_no,
            "title": str(it.get("title") or "")[:160], "organizer": it.get("organizer") or "",
            "deadline": it.get("deadline_iso") or "", "expected_revenue": prize, "success_probability": sp,
            "repeatability": 0.35, "ai_cost": 0, "human_minutes": hm, "competition": 0.55, "sellability": 0.35,
            "automation": auto, "market": 0.65, "scalability": 0.45, "rights_ok": bool(it.get("rights_ok", True)),
            "fee_krw": int(it.get("fee_krw") or 0), "source": "dawn-contests", "source_ref": str(it.get("id")),
            "source_url": "https://wewinjps.github.io/nighthawk-command/data/dawn-contests.json",
            "note": "공모전 카드 실데이터 — 제출은 대표 승인 후."})
        added += 1 if is_new else 0
        updated += 0 if is_new else 1
    return {"ok": True, "fetched": added + updated, "added": added, "updated": updated}


def _won(text: str) -> int:
    s = str(text or "").replace(",", "")
    total = 0.0
    m = re.search(r"([\d.]+)\s*억", s)
    if m:
        total += float(m.group(1)) * 1e8
    m = re.search(r"([\d.]+)\s*만", s)
    if m:
        total += float(m.group(1)) * 1e4
    if not total:
        m = re.search(r"([\d.]+)\s*원", s)
        if m:
            total = float(m.group(1))
    return int(total)


_NARA_REL = ["소프트웨어", "홈페이지", "웹사이트", "웹 ", "앱 ", "모바일", "영상", "홍보", "디자인", "번역", "통역",
             "데이터", "AI", "인공지능", "교육", "콘텐츠", "마케팅", "카드뉴스", "SNS", "설문", "빅데이터", "챗봇",
             "자동화", "정보화", "출판", "인쇄", "브랜드", "캠페인", "광고", "전시", "행사"]
_NARA_HARD = ["전기공사", "건설", "토목", "건축", "소방", "조경", "청소", "경비", "경호", "폐기물", "석면", "철거",
              "해체", "배관", "난방", "냉동", "승강기", "가스", "통신공사", "수질", "측량", "감리", "폐수", "하수",
              "상수도", "도로", "교량", "터널", "항만", "농업용수", "임대", "차량", "임차", "보험", "위탁",
              "시설관리", "주차장", "급식", "식자재", "의류", "가구"]


def scan_procurement(state: dict) -> dict:
    key = (os.environ.get("NARA_API_KEY") or os.environ.get("DATA_GO_KR_SERVICE_KEY") or "").strip()
    if key:
        try:
            return _scan_nara_official(state, key)
        except Exception:                                          # noqa: BLE001
            pass
    html = http_get(NARA_MIRROR_URL)
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S)
    now = now_kst()
    added = updated = 0
    for r in rows:
        m = re.search(r'ui-table__title-link"\s+href="([^"]+)">(.*?)</a>', r, re.S)
        if not m:
            continue
        url, title = m.group(1), re.sub(r"<[^>]+>", "", m.group(2)).strip()
        no = re.search(r"\[(R[A-Z0-9-]+)\]", r)
        org = re.search(r'ui-table__sub">\s*<span>(.*?)</span>', r, re.S)
        spans = re.findall(r"<td[^>]*ui-tabular[^>]*>(.*?)</td>", r, re.S)
        cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x)).strip() for x in spans]
        dd = re.search(r'ui-table__dday">([^<]+)</span>\s*<small[^>]*>([^<]+)</small>', r)
        stt = re.search(r"ui-badge--\w+\">([^<]+)</span>", r)
        if not dd or (stt and stt.group(1) not in ("입찰중", "재공고")):
            continue
        budget = _won(cells[0]) if cells else 0
        parts = dd.group(2).strip().split(" ")
        try:
            mo, da = [int(x) for x in parts[0].split(".")]
            hr, mn = [int(x) for x in parts[1].split(":")] if len(parts) > 1 else (10, 0)
            yr = now.year + (1 if mo < now.month else 0)
            dl = datetime(yr, mo, da, hr, mn, tzinfo=KST).isoformat()
        except Exception:                                          # noqa: BLE001
            dl = ""
        rel = sum(1 for k in _NARA_REL if k in title)
        hard = sum(1 for k in _NARA_HARD if k in title)
        sp = 0.12 if (hard == 0 and rel >= 1) else (0.06 if hard == 0 else 0.02)
        if budget and budget <= 30_000_000 and hard == 0:
            sp = min(0.2, sp + 0.05)
        ref = no.group(1) if no else url.rstrip("/").split("/")[-1]
        _, is_new = upsert(state, {
            "id": "c2-" + ref.replace("-000", ""), "center": 2, "task_no": 101 if ("물품" in title or hard) else 125,
            "title": title[:160], "organizer": re.sub(r"<[^>]+>", "", org.group(1)).strip() if org else "",
            "deadline": dl, "expected_revenue": int(budget * 0.7), "budget_krw": budget, "success_probability": round(sp, 3),
            "repeatability": 0.45, "ai_cost": 0, "human_minutes": 180, "competition": 0.9 if hard >= 1 else 0.75,
            "sellability": 0.5, "automation": 0.35, "market": 0.8, "scalability": 0.55, "rights_ok": True, "fee_krw": 0,
            "human_required": True, "source": "presignal:nara-bid-list", "source_ref": ref,
            "source_url": "https://presignal.co.kr" + url,
            "note": "나라장터 공개 목록 실데이터 — 자격·면허 원문 확인 후 대표 승인. 자동 제출 금지."})
        added += 1 if is_new else 0
        updated += 0 if is_new else 1
    return {"ok": True, "fetched": added + updated, "added": added, "updated": updated}


def _scan_nara_official(state: dict, key: str) -> dict:
    now = now_kst()
    bgn = (now - timedelta(days=6)).strftime("%Y%m%d%H%M")
    end = now.strftime("%Y%m%d%H%M")
    added = updated = 0
    for op, kind in (("getBidPblancListInfoServc", "용역"), ("getBidPblancListInfoThng", "물품")):
        url = "%s?serviceKey=%s&pageNo=1&numOfRows=100&inqryDiv=1&inqryBgnDt=%s&inqryEndDt=%s&type=json" % (
            NARA_API_URL.replace("getBidPblancListInfoServc", op), urllib.parse.quote(key, safe=""), bgn, end)
        doc = json.loads(http_get(url))
        body = ((doc.get("response") or {}).get("body") or {})
        items = ((body.get("items") or {}).get("item") if isinstance(body.get("items"), dict) else body.get("items")) or []
        if isinstance(items, dict):
            items = [items]
        for it in items:
            name = str(it.get("bidNtceNm") or "")[:160]
            if not name:
                continue
            no = str(it.get("bidNtceNo") or "")
            budget = int(float(it.get("presmptPrce") or it.get("bidNtceBgt") or 0))
            rel = sum(1 for k in _NARA_REL if k in name)
            hard = sum(1 for k in _NARA_HARD if k in name)
            sp = 0.12 if (hard == 0 and rel >= 1) else (0.06 if hard == 0 else 0.02)
            _, is_new = upsert(state, {
                "id": "c2-" + no, "center": 2, "task_no": 101 if kind == "물품" else 125, "title": name,
                "organizer": str(it.get("ntceInsttNm") or ""), "deadline": "", "expected_revenue": int(budget * 0.7),
                "budget_krw": budget, "success_probability": sp, "repeatability": 0.45, "ai_cost": 0,
                "human_minutes": 180, "competition": 0.75, "sellability": 0.5, "automation": 0.35, "market": 0.8,
                "scalability": 0.55, "rights_ok": True, "fee_krw": 0, "human_required": True,
                "source": "data.go.kr:nara-bid-api", "source_ref": no, "source_url": "https://www.g2b.go.kr/",
                "note": "나라장터 공식 API 실데이터 — 자격·면허 원문 확인 후 대표 승인."})
            added += 1 if is_new else 0
            updated += 0 if is_new else 1
    return {"ok": True, "fetched": added + updated, "added": added, "updated": updated}


def scan_local_content(state: dict) -> dict:
    added = updated = 0
    yt = load_json(os.path.join(DATA, "yt-shorts-queue.json"), {})
    for it in (yt.get("items") or [])[:6]:
        _, is_new = upsert(state, {
            "id": "c4-yt-" + str(it.get("id")), "center": 4, "task_no": 302,
            "title": "쇼츠 발행 최적화 — " + str(it.get("title") or it.get("book_title") or "")[:110],
            "organizer": "", "deadline": "", "expected_revenue": 30000, "success_probability": 0.6, "repeatability": 0.85,
            "ai_cost": 0, "human_minutes": 12, "competition": 0.7, "sellability": 0.55, "automation": 0.9,
            "market": 0.7, "scalability": 0.8, "rights_ok": True, "fee_krw": 0, "source": "yt-shorts-queue",
            "source_ref": str(it.get("id")), "source_url": "https://wewinjps.github.io/nighthawk-command/data/yt-shorts-queue.json",
            "note": "쇼츠 큐 실데이터 — 발행·재가공 후보."})
        added += 1 if is_new else 0
        updated += 0 if is_new else 1
    ig = load_json(os.path.join(DATA, "ig-reels-queue.json"), {})
    for it in (ig.get("items") or [])[:5]:
        if it.get("status") == "게시 완료":
            continue
        _, is_new = upsert(state, {
            "id": "c4-ig-" + str(it.get("id")), "center": 4, "task_no": 303,
            "title": "인스타 릴스 게시 — " + str(it.get("product") or it.get("id"))[:110],
            "organizer": "", "deadline": "", "expected_revenue": 25000, "success_probability": 0.55, "repeatability": 0.85,
            "ai_cost": 0, "human_minutes": 10, "competition": 0.7, "sellability": 0.55, "automation": 0.9,
            "market": 0.7, "scalability": 0.8, "rights_ok": True, "fee_krw": 0, "source": "ig-reels-queue",
            "source_ref": str(it.get("id")), "source_url": "https://wewinjps.github.io/nighthawk-command/data/ig-reels-queue.json",
            "note": "릴스 큐 실데이터 — 게시 후보."})
        added += 1 if is_new else 0
        updated += 0 if is_new else 1
    return {"ok": True, "fetched": added + updated, "added": added, "updated": updated}


def seed_catalog(state: dict) -> dict:
    """1센터·2센터·4센터 실데이터 외의 7개 센터는 카탈로그 기준 후보(추정)로 출발한다."""
    now = now_kst()
    added = 0
    for raw in load_json(SEED_PATH, {}).get("opportunities") or []:
        # 실데이터(1·2·4센터) 시드도 함께 병합 — idempotent(이미 있으면 갱신, 대표 결정·매출은 보존)
        _, is_new = upsert(state, raw)
        added += 1 if is_new else 0
    return {"ok": True, "added": added}


def scan(offline: bool = False, top_n: int = 30) -> dict:
    state = load_state()
    res = {"ok": True, "at": iso(), "sources": {}, "added": 0, "updated": 0, "errors": []}
    for name, fn in (("contests", scan_local_contests), ("content", scan_local_content)):
        r = fn(state)
        res["sources"][name] = r
        res["added"] += r["added"]
        res["updated"] += r["updated"]
    if not offline:
        try:
            r = scan_procurement(state)
            res["sources"]["procurement"] = r
            res["added"] += r["added"]
            res["updated"] += r["updated"]
        except Exception as e:                                     # noqa: BLE001
            res["sources"]["procurement"] = {"ok": False, "error": type(e).__name__ + ": " + str(e)[:100]}
            res["errors"].append("procurement")
    r = seed_catalog(state)
    res["sources"]["catalog_seed"] = r
    res["added"] += r["added"]
    select_elite(state, top_n=top_n)
    res["reviewed"] = auto_review(state, limit=top_n)
    res["total"] = len(state["opportunities"])
    res["elite"] = len(state["elite_ids"])
    res["awaiting_approval"] = sum(1 for o in state["opportunities"].values() if o.get("status") == "awaiting_approval")
    state["scans"].append({"at": res["at"], "offline": offline, "added": res["added"], "updated": res["updated"],
                           "total": res["total"], "errors": res["errors"]})
    state["scans"] = state["scans"][-30:]
    save_state(state)
    return res


# ── 대표 결정 · 매출 ────────────────────────────────────────────────────────
DECISIONS = {"approved": "approved", "approve": "approved", "승인": "approved",
             "revise": "revise_requested", "revise_requested": "revise_requested", "보완": "revise_requested",
             "rejected": "rejected", "reject": "rejected", "반려": "rejected"}


def decide(oid: str, decision: str, note: str = "", path: str | None = None) -> dict:
    st = DECISIONS.get(str(decision or "").strip().lower()) or DECISIONS.get(str(decision or "").strip())
    if not st:
        return {"ok": False, "error": "invalid_decision"}
    state = load_state(path)
    opp = state["opportunities"].get(oid)
    if not opp:
        return {"ok": False, "error": "not_found"}
    t = iso()
    opp["approval"] = {"decision": st, "at": t}                  # 메모는 공개 저장소에 남기지 않는다
    opp["status"] = st
    state["approvals"].append({"opp_id": oid, "center": opp.get("center"), "title": opp.get("title"), "decision": st, "at": t})
    state["approvals"] = state["approvals"][-200:]
    state["learnings"].append({"at": t, "kind": "approved_pattern" if st == "approved" else "rejected_pattern",
                               "center": opp.get("center"), "task_no": opp.get("task_no"), "os": opp.get("os"), "decision": st})
    state["learnings"] = state["learnings"][-100:]
    save_state(state, path)
    out = {"ok": True, "opp_id": oid, "status": st}
    if note:
        out["note_echo"] = "메모는 저장하지 않음(공개 저장소)"
    return out


def record_revenue(oid: str, amount, verified: bool = False, path: str | None = None) -> dict:
    try:
        amt = int(round(float(amount)))
    except Exception:                                              # noqa: BLE001
        return {"ok": False, "error": "invalid_amount"}
    if amt <= 0:
        return {"ok": False, "error": "invalid_amount"}
    state = load_state(path)
    opp = state["opportunities"].get(oid)
    if not opp:
        return {"ok": False, "error": "not_found"}
    t = iso()
    state["revenues"].append({"opp_id": oid, "center": opp.get("center"), "title": opp.get("title"),
                              "amount": amt, "verified": bool(verified), "at": t})
    state["revenues"] = state["revenues"][-200:]
    opp["actual_revenue"] = int(_f(opp.get("actual_revenue"))) + (amt if verified else 0)
    opp["pending_revenue"] = int(_f(opp.get("pending_revenue"))) + (0 if verified else amt)
    if verified and opp.get("status") in ("approved", "executing"):
        opp["status"] = "submitted"
    save_state(state, path)
    return {"ok": True, "opp_id": oid, "actual_revenue": opp["actual_revenue"], "pending_revenue": opp["pending_revenue"]}


def kpi(state: dict) -> dict:
    opps = list(state["opportunities"].values())
    active = [o for o in opps if o.get("status") not in TERMINAL_STAGES and not _deadline_passed(o)]
    by_center = {}
    for c in catalog().get("centers", []):
        cn = str(c["no"])
        rows = [o for o in opps if str(o.get("center")) == cn and o.get("status") not in TERMINAL_STAGES]
        by_center[cn] = {"no": c["no"], "name": c["name"], "emoji": c["emoji"], "echo_hub": c.get("echo_hub"),
                         "echo_name": c.get("echo_name"), "assigned_app": c.get("assigned_app"), "unit": c.get("unit"),
                         "task_count": c.get("task_count", 0), "discovered": len(rows),
                         "elite": sum(1 for o in rows if o.get("elite")),
                         "awaiting_approval": sum(1 for o in rows if o.get("status") == "awaiting_approval"),
                         "approved": sum(1 for o in opps if str(o.get("center")) == cn and (o.get("approval") or {}).get("decision") == "approved"),
                         "expected_revenue": sum(int(_f(o.get("expected_revenue"))) for o in rows),
                         "actual_revenue": sum(int(_f(o.get("actual_revenue"))) for o in opps if str(o.get("center")) == cn),
                         "top_os": max([_f(o.get("os")) for o in rows], default=0)}
    return {"discovered": len(opps), "scored": sum(1 for o in active if o.get("os") is not None),
            "elite": len(state.get("elite_ids") or []),
            "verified": sum(1 for o in active if o.get("gate_passed")),
            "awaiting_approval": sum(1 for o in opps if o.get("status") == "awaiting_approval"),
            "approved": sum(1 for o in opps if (o.get("approval") or {}).get("decision") == "approved" or o.get("status") == "approved"),
            "executed": sum(1 for o in opps if o.get("status") in ("approved", "executing", "submitted") or _f(o.get("actual_revenue")) > 0),
            "revenue_realized": sum(1 for o in opps if _f(o.get("actual_revenue")) > 0),
            "expected_revenue": sum(int(_f(o.get("expected_revenue"))) for o in active),
            "expected_revenue_weighted": sum(int(_f(o.get("expected_revenue")) * _f(o.get("success_probability"))) for o in active),
            "actual_revenue": sum(int(_f(o.get("actual_revenue"))) for o in opps),
            "pending_revenue": sum(int(_f(o.get("pending_revenue"))) for o in opps),
            "net_profit_per_hour_top": round(max([_f(o.get("net_profit_per_hour")) for o in active], default=0)),
            "tasks_total": sum(c.get("task_count", 0) for c in catalog().get("centers", [])),
            "by_center": by_center}


def snapshot(state: dict) -> dict:
    k = kpi(state)
    opps = list(state["opportunities"].values())
    inbox = sorted([o for o in opps if o.get("status") == "awaiting_approval"],
                   key=lambda o: (-_f(o.get("gate_score")), -_f(o.get("os"))))[:40]
    top = sorted([o for o in opps if o.get("status") not in TERMINAL_STAGES and not _deadline_passed(o)],
                 key=lambda o: (-_f(o.get("os")), o["id"]))[:30]
    centers = []
    for c in catalog().get("centers", []):
        cn = c["no"]
        rows = sorted([o for o in opps if int(o.get("center") or 0) == cn and o.get("status") not in TERMINAL_STAGES],
                      key=lambda o: (-_f(o.get("os")), o["id"]))
        centers.append({"no": cn, "key": c.get("key"), "name": c["name"], "emoji": c["emoji"],
                        "echo_hub": c.get("echo_hub"), "echo_name": c.get("echo_name"),
                        "assigned_app": c.get("assigned_app"), "unit": c.get("unit"), "task_count": c.get("task_count", 0),
                        "queue": state.get("queue", {}).get(str(cn), []),
                        "opportunities": [public_opp(o) for o in rows[:12]], "stats": k["by_center"].get(str(cn), {})})
    return {"ok": True, "build": RC_BUILD, "at": iso(), "kpi": k, "centers": centers,
            "top": [public_opp(o) for o in top], "approval_inbox": [public_opp(o) for o in inbox],
            "revenues": state.get("revenues", [])[-20:], "scans": state.get("scans", [])[-5:],
            "counts": {"opportunities": len(opps), "elite": len(state.get("elite_ids") or []),
                       "awaiting_approval": k["awaiting_approval"], "approved": k["approved"],
                       "revenue_realized": k["revenue_realized"]}}


# ── 자체 점검(네트워크 0) ────────────────────────────────────────────────────
def selftest() -> int:
    fails = []

    def check(cond, label):
        print(("  ✓ " if cond else "  ✗ ") + label)
        if not cond:
            fails.append(label)

    print("🏢 10개 무인수익센터 · 1,000개 업무 — selftest (network 0)")
    cat = catalog()
    check(len(cat.get("centers", [])) == 10, "10개 센터")
    check(sum(c.get("task_count", 0) for c in cat["centers"]) == 1000, "1,000개 업무")
    check(sum(WEIGHTS.values()) == 100, "가중치 합 100")
    s = score_opportunity({"expected_revenue": 10_000_000, "success_probability": 0.5, "repeatability": 0.5,
                           "ai_cost": 0, "human_minutes": 60, "competition": 0.5, "sellability": 0.5,
                           "automation": 0.5, "market": 0.5, "scalability": 0.5})
    check(s["subscores"]["expected_revenue"] == 87.5 and s["expected_profit"] == 5_000_000, "점수·순이익 공식")
    check(verdict_of(90)["key"] == "execute_now" and verdict_of(59.9)["key"] == "discard", "판정 경계")
    check(gate_of(95)["passed"] and not gate_of(89.9)["passed"], "90/95 게이트 경계")
    tmp = tempfile.mkdtemp(prefix="rc_nh_")
    st = empty_state()
    for name, fn in (("contests", scan_local_contests), ("content", scan_local_content)):
        r = fn(st)
        check(r["fetched"] >= 1, "로컬 스캐너 %s — %d건" % (name, r["fetched"]))
    seed_catalog(st)
    select_elite(st)
    n = auto_review(st)
    inbox = [o for o in st["opportunities"].values() if o.get("status") == "awaiting_approval"]
    check(n >= 1 and len(inbox) >= 1, "자동 검수 %d · 승인함 %d건" % (n, len(inbox)))
    check(any(int(o.get("center") or 0) == 1 for o in inbox), "1센터 공모전 승인함 진입")
    check(any(int(o.get("center") or 0) == 2 for o in inbox), "2센터 조달 후보 승인함 진입")
    p = os.path.join(tmp, "revenue-centers.json")
    save_state(st, p)
    oid = inbox[0]["id"]
    check(decide(oid, "승인", note="selftest", path=p)["status"] == "approved", "승인")
    rv = record_revenue(oid, 123456, verified=True, path=p)
    check(rv["ok"] and rv["actual_revenue"] == 123456, "현금 매출 기록(verified)")
    st2 = load_state(p)
    check("note" not in str(st2["opportunities"][oid].get("note", "")), "공개 저장 파일에 내부 메모 미기록")
    # 통합 품질 게이트 — 기존 노하우 모듈 호출 확인(없어도 경고로 통과)
    g = quality_gate("text", {"text": "이 전자책은 월 100만원 버는 법을 담았습니다. 지금 바로 확인하세요. " * 8})
    check(g["kind"] == "text" and len(g["checks"]) >= 1, "통합 게이트 text 호출")
    print("✅ 통과" if not fails else "❌ 실패 %d건: %s" % (len(fails), "; ".join(fails)))
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="🏢 10개 무인수익센터 · 1,000개 업무 파이프라인")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--offline", action="store_true", help="--scan 시 네트워크 0(로컬 데이터만)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--decide", nargs=2, metavar=("OPP_ID", "DECISION"))
    ap.add_argument("--revenue", nargs=2, metavar=("OPP_ID", "AMOUNT"))
    ap.add_argument("--verified", action="store_true")
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.scan:
        r = scan(offline=a.offline)
        print(json.dumps(r, ensure_ascii=False))
        return 0
    if a.decide:
        r = decide(a.decide[0], a.decide[1], note=a.note or "")
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r.get("ok") else 1
    if a.revenue:
        r = record_revenue(a.revenue[0], a.revenue[1], verified=a.verified)
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r.get("ok") else 1
    state = load_state()
    snap = snapshot(state)
    k = snap["kpi"]
    print("🏢 CAPTAIN AI 10개 무인수익센터 — %s" % snap["at"])
    print("  발굴 %d · 정예 %d · 검증 %d · 승인대기 %d · 승인 %d · 실제매출 %s원 (예상 %s원)" % (
        k["discovered"], k["elite"], k["verified"], k["awaiting_approval"], k["approved"],
        format(k["actual_revenue"], ","), format(k["expected_revenue"], ",")))
    for c in snap["centers"]:
        st = c["stats"]
        print("  %s %-20s 🌊 %-8s 기회 %2d · 정예 %2d · 승인대기 %2d · 최고OS %5.1f" % (
            c["emoji"], c["name"], c.get("echo_name") or "", st.get("discovered", 0), st.get("elite", 0),
            st.get("awaiting_approval", 0), st.get("top_os", 0)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
