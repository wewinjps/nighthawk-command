#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧾 6공장 Work Contract (Step 2 · 2026-12-19) — job_id 하나로 대빵→믿음→나이트호크→오로라 추적

무엇을 하나
  · 카드 1건이 만들어지면 **job_id**(`nh-YYYYMMDD-<hash8>`)·factory_id(1~6)·quality_score·
    expected_value·funnel_url·stage 를 선택 필드로 붙인다(기존 JSON 구조는 그대로 — 추가만).
  · PRODUCT FUNNEL 단계를 분리한다 — **PRODUCED ≠ SELLABLE**
      PRODUCED → QUALITY_CHECK(Q1) → SELLABILITY_CHECK(Q2) → READY_TO_SUBMIT →
      SUBMITTED → APPROVED/REJECTED → LISTED → TRAFFIC → CONVERSION → SALE → REVENUE
      (뒤의 TRAFFIC·CONVERSION·SALE·REVENUE 는 실제 퍼널 사건이 있을 때만 — 추정 생성 0)
  · Q1 품질 검사: 기존 `aurora_product_gate.evaluate_card`(품질 80·개인정보 0·저작권·법적 0) 와
    `pending_publish.quality_score_of` 를 그대로 쓴다(새 기준을 지어내지 않는다).
  · Q2 판매 가능성 검사: 제목·본문 길이·채널·링크(funnel_url 또는 link)·태그·개인정보 0건·가격표기.
  · 거절 사유 분류(ROOT CAUSE) → TARGETED_REWORK(부분 재작업) 연결.
  * 재고 없는 공장: 대기 재고가 많으면 신규 저가치 생산을 억제하고, 유휴 시간 우선순위
    (①기존 입점/판매 ②실패 재작업 ③판매페이지 개선 … ⑧신규 생산)를 돌려준다.
  * UTM 링크는 개인정보 0건 — utm_source/medium/campaign/content + service/job_id/factory_id 만.

외부 부작용 0 — 판정·계산만 한다.
"""
from __future__ import annotations

import hashlib
import re
import statistics
import urllib.parse
from datetime import datetime, timedelta, timezone

WC_BUILD = "2026-12-20-work-contract-2"
KST = timezone(timedelta(hours=9))

# ── PRODUCT FUNNEL 단계 (PRODUCED ≠ SELLABLE) ────────────────────────────────
ST_PRODUCED = "PRODUCED"
ST_QUALITY = "QUALITY_CHECK"
ST_SELLABILITY = "SELLABILITY_CHECK"
ST_READY = "READY_TO_SUBMIT"
ST_SUBMITTED = "SUBMITTED"
ST_APPROVED = "APPROVED"
ST_REJECTED = "REJECTED"
ST_LISTED = "LISTED"
ST_TRAFFIC = "TRAFFIC"
ST_CONVERSION = "CONVERSION"
ST_SALE = "SALE"
ST_REVENUE = "REVENUE"
ST_REWORK = "TARGETED_REWORK"

STAGES = (ST_PRODUCED, ST_QUALITY, ST_SELLABILITY, ST_READY, ST_SUBMITTED, ST_APPROVED,
          ST_REJECTED, ST_LISTED, ST_TRAFFIC, ST_CONVERSION, ST_SALE, ST_REVENUE, ST_REWORK)
# 지금 상태 → 다음에 가야 할 단계
STAGE_FLOW = {
    ST_PRODUCED: ST_QUALITY, ST_QUALITY: ST_SELLABILITY, ST_SELLABILITY: ST_READY,
    ST_READY: ST_SUBMITTED, ST_SUBMITTED: ST_APPROVED, ST_APPROVED: ST_LISTED,
    ST_REJECTED: ST_REWORK, ST_REWORK: ST_QUALITY, ST_LISTED: ST_TRAFFIC,
    ST_TRAFFIC: ST_CONVERSION, ST_CONVERSION: ST_SALE, ST_SALE: ST_REVENUE, ST_REVENUE: ST_REVENUE,
}
# 기존 status → 단계(호환). 상태 이름은 바꾸지 않고 stage 만 붙인다.
_STATUS_STAGE = {
    "대기": ST_READY, "완료": ST_LISTED, "대기(피클검수)": ST_QUALITY, "재생성": ST_REWORK,
    "승인대기": ST_QUALITY, "보류": ST_QUALITY, "폐기": ST_REJECTED, "종결": ST_REJECTED,
    "ready": ST_SELLABILITY,
}

# 카테고리 → 공장 번호 (aurora_factories.FACTORIES 와 같은 번호 체계)
#   1 캡틴(기획·문안) · 2 대빵(검색·연구) · 3 믿음(콘텐츠·미디어) · 4 나이트호크(금융·시장·수익정보)
#   5 새벽(Browser·실행·자동화) · 6 세계(QA·검증)
FACTORY_BY_CATEGORY = {"contest": 2, "content": 3, "storefront": 3, "coupang": 4,
                       "affiliate": 4, "youtube": 5, "growth": 1}
FACTORY_NAMES = {1: "캡틴", 2: "대빵", 3: "믿음", 4: "나이트호크", 5: "새벽", 6: "세계"}

# 저가치 카테고리 — 대기 재고가 많을 때 신규 생산을 억제하는 대상
LOW_VALUE_CATS = ("content", "coupang", "affiliate", "growth")
INVENTORY_PRESSURE = 12       # READY_TO_SUBMIT(대기) 이 수 이상이면 억제
INVENTORY_HARD = 24

# ── 서비스 CTA + UTM (Step 1 · 개인정보 0건) ────────────────────────────────
SERVICE_TARGETS = {
    "captain-ai": "https://wewinjps.github.io/captain-command/",
    "martpop": "https://wewinjps.github.io/mart-pop-studio/",
    "jinju": "https://wewinjps.github.io/jinju-ai/",
}
SERVICE_LABELS = {"captain-ai": "캡틴 AI", "martpop": "마트팝 프로", "jinju": "진주면사무소국시집"}
# 관련성 판별 키워드 — 관련 없는 콘텐츠에는 CTA 를 넣지 않는다(억지 광고 0).
SERVICE_KEYWORDS = {
    "captain-ai": ("캡틴 ai", "captain ai", "ai 비서", "ai 에이전트", "ai 자동화", "ai 직원",
                   "프롬프트", "생성형 ai", "chatgpt 대안", "무료 ai", "ai 앱"),
    "martpop": ("마트", "점장", "소상공인", "동네 가게", "동네가게", "pop ", "팝 문구", "가격표",
                "행사 라벨", "진열", "매장", "편의점", "식자재", "납품", "판매 촉진", "매대"),
    "jinju": ("진주", "국시집", "국수", "잔치국수", "면사무소국시집", "진주면사무소"),
}
_SAFE_VAL = re.compile(r"[^A-Za-z0-9_.-]+")
_TAG_RX = re.compile(r"[<>{}]")


def _iso_now(day: str | None = None) -> str:
    return (day or datetime.now(KST).strftime("%Y-%m-%d"))


def _safe_val(v, n: int = 48) -> str:
    return _SAFE_VAL.sub("-", str(v or "").strip())[:n].strip("-")


def job_id_for(source_key: str, day: str | None = None) -> str:
    """결정적 job_id — 같은 출처·날짜면 같은 값(중복 생성 방지 · 개인정보 0건)."""
    d = str(day or datetime.now(KST).strftime("%Y-%m-%d")).replace("-", "")[:8]
    h = hashlib.sha1(str(source_key or "").encode("utf-8")).hexdigest()[:8]
    return "nh-%s-%s" % (d, h)


def factory_id_for(category: str, track: str = "") -> int:
    cat = str(category or "").strip().lower()
    if cat in FACTORY_BY_CATEGORY:
        return FACTORY_BY_CATEGORY[cat]
    tr = str(track or "")
    if "공모전" in tr:
        return 2
    if "쿠팡" in tr or "제휴" in tr or "달러" in tr:
        return 4
    if "유튜브" in tr or "숏폼" in tr or "릴스" in tr:
        return 5
    return 3


def _text_of(item: dict) -> str:
    it = item or {}
    tags = it.get("tags")
    tag_s = " ".join(str(t) for t in tags) if isinstance(tags, list) else str(tags or "")
    return ("%s %s %s" % (it.get("title") or "", it.get("body") or "", tag_s)).lower()


def service_for_item(item: dict) -> str:
    """콘텐츠와 관련성이 높은 서비스 하나만 고른다 — 없으면 "" (CTA 미삽입)."""
    t = _text_of(item)
    if not t.strip():
        return ""
    best, score = "", 0
    for svc, kws in SERVICE_KEYWORDS.items():
        n = sum(1 for k in kws if k in t)
        if n > score:
            best, score = svc, n
    return best if score >= 1 else ""


def build_utm_url(service: str, *, source: str = "nighthawk", medium: str = "content",
                  campaign: str = "funnel", content: str = "", job_id: str = "",
                  factory_id="") -> str:
    """추적 가능한 UTM URL — 개인정보 0건(허용한 7개 파라미터만)."""
    svc = str(service or "").strip().lower()
    base = SERVICE_TARGETS.get(svc) or SERVICE_TARGETS["captain-ai"]
    q = {
        "utm_source": _safe_val(source or "nighthawk", 24),
        "utm_medium": _safe_val(medium or "content", 24),
        "utm_campaign": _safe_val(campaign or "funnel", 32),
        "utm_content": _safe_val(content or "card", 40),
        "service": svc if svc in SERVICE_TARGETS else "etc",
        "job_id": _safe_val(job_id, 48),
        "factory_id": _safe_val(factory_id, 8),
    }
    return base + "?" + urllib.parse.urlencode({k: v for k, v in q.items() if v})


def cta_block_for(service: str, url: str) -> str:
    """관련 콘텐츠 끝에 붙는 짧은 CTA — 광고성 문구 최소, 광고 표시 포함."""
    svc = str(service or "")
    label = SERVICE_LABELS.get(svc, "")
    if not label or not url:
        return ""
    return ("\n\n---\n\n▶ 함께 쓰면 좋은 무료 도구: **%s** — %s\n"
            "(광고·제휴 링크가 아닌 자사 무료 서비스 안내입니다)" % (label, url))


def expected_value_of(item: dict) -> float:
    """예상 가치(원) — 기존 필드에서만 읽는다(없으면 0 · 추정 생성 금지)."""
    it = item or {}
    for k in ("expected_value", "expected_revenue", "est_value"):
        if it.get(k) is not None:
            try:
                return max(0.0, float(it.get(k) or 0))
            except Exception:                            # noqa: BLE001
                pass
    try:
        return max(0.0, float(it.get("est_min") or 0)) * 1000.0 if it.get("est_min") else 0.0
    except Exception:                                    # noqa: BLE001
        return 0.0


def stage_from_status(status: str) -> str:
    return _STATUS_STAGE.get(str(status or ""), ST_PRODUCED)


def next_stage_of(stage: str) -> str:
    return STAGE_FLOW.get(str(stage or ""), ST_READY)


def contract_fields(it: dict, *, day: str | None = None, source_key: str = "",
                    category: str | None = None, status: str | None = None,
                    job_id: str = "") -> dict:
    """카드에 붙일 Work Contract 선택 필드(기존 키는 건드리지 않는다)."""
    it = dict(it or {})
    cat = str(category if category is not None else (it.get("category") or ""))
    src = str(source_key or it.get("source") or it.get("id") or "")
    jid = str(job_id or it.get("job_id") or (job_id_for(src, day) if src else ""))
    fid = int(it.get("factory_id") or factory_id_for(cat, str(it.get("track") or "")))
    svc = service_for_item(it)
    funnel_url = str(it.get("funnel_url") or "")
    if not funnel_url and jid:
        funnel_url = (build_utm_url(svc or "captain-ai", source="nighthawk", medium="card",
                                    campaign="funnel", content=str(it.get("id") or "card")[-24:],
                                    job_id=jid, factory_id=fid) if svc else "")
    st = str(it.get("stage") or "") or stage_from_status(status if status is not None else it.get("status"))
    return {
        "job_id": jid, "factory_id": fid, "factory": FACTORY_NAMES.get(fid, ""),
        "expected_value": round(expected_value_of(it), 2),
        "funnel_url": funnel_url, "service": svc,
        "stage": st, "next_stage": next_stage_of(st),
        "parent_job_id": str(it.get("parent_job_id") or ""),
        "retry_count": int(it.get("retry_count") or 0),
    }


def ensure_contract(card: dict, *, day: str | None = None) -> dict:
    """이미 있는 카드에 빠진 계약 필드만 채운다(기존 값 보존 · 호환)."""
    c = card if isinstance(card, dict) else {}
    if not c.get("job_id"):
        src = str(c.get("source") or c.get("id") or "")
        if src:
            c["job_id"] = job_id_for(src, day or str(c.get("created_at") or "")[:10] or None)
    if not c.get("factory_id"):
        c["factory_id"] = factory_id_for(str(c.get("category") or ""), str(c.get("source_track") or ""))
    if c.get("expected_value") is None:
        c["expected_value"] = 0.0
    if c.get("retry_count") is None:
        c["retry_count"] = 0
    if c.get("parent_job_id") is None:
        c["parent_job_id"] = ""
    want = stage_from_status(c.get("status"))
    cur = str(c.get("stage") or "").strip().upper()
    # 상태에서 유도한 단계가 더 진행된 값이면 맞춘다(예: '대기' → READY_TO_SUBMIT)
    #   · 표준 단계(STAGES)가 아닌 옛 표기('발행'·'접수완료' 등)도 status 기준 표준 단계로 정규화한다.
    if (not cur) or (cur not in STAGES) or (cur == ST_PRODUCED) or (
            c.get("status") and cur in (ST_QUALITY, ST_REWORK) and want in (ST_READY, ST_LISTED)):
        c["stage"] = want
    c.setdefault("stage", ST_PRODUCED)
    c["next_stage"] = next_stage_of(c["stage"])
    if "service" not in c:
        c["service"] = service_for_item(c)
    if not c.get("funnel_url") and c.get("job_id"):
        svc = c.get("service") or ""
        if svc:
            c["funnel_url"] = build_utm_url(svc, source="nighthawk", medium="card", campaign="funnel",
                                            content=str(c.get("id") or "card")[-24:],
                                            job_id=str(c.get("job_id")), factory_id=str(c.get("factory_id") or ""))
    return c


# ── Q2 판매 가능성 검사 (Q1 품질과 분리) ──────────────────────────────────────
_PII_PATTERNS = (
    ("rrn", re.compile(r"\b\d{6}\s?[-–]\s?[1-4]\d{6}\b")),
    ("phone", re.compile(r"\b01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}\b")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("card", re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")),
)


def sellability_check(card: dict, min_body: int = 600) -> dict:
    """Q2 — '팔 수 있는 카드인가'(채널·본문·링크·태그·개인정보). Q1 품질은 aurora_product_gate 담당."""
    c = card or {}
    body = str(c.get("body") or "")
    title = str(c.get("title") or "").strip()
    link = str(c.get("funnel_url") or c.get("link") or "")
    if not link and isinstance(c.get("cta"), list) and c.get("cta") and isinstance(c["cta"][0], dict):
        link = str(c["cta"][0].get("url") or "")          # cta[0].url 도 링크로 인정(2026-12-20)
    tags = c.get("tags") if isinstance(c.get("tags"), list) else []
    pk = str(c.get("platform_key") or "").strip()
    reasons = []
    if not title or len(title) < 6:
        reasons.append("제목 없음·너무 짧음")
    if len(body) < min_body:
        reasons.append("본문 부족(%d자 < %d)" % (len(body), min_body))
    if pk in ("", "ceo_approval") and str(c.get("status") or "") == "대기":
        reasons.append("올릴 채널 없음")
    if pk not in ("live_direct", "ceo_approval") and not link.startswith("https://"):
        reasons.append("링크(https) 없음")
    if not tags and pk not in ("live_direct", "ceo_approval"):
        reasons.append("태그 없음")
    blob = title + "\n" + body
    for kind, rx in _PII_PATTERNS:
        if rx.search(blob):
            reasons.append("개인정보 감지: " + kind)
    if _TAG_RX.search(title):
        reasons.append("제목에 태그 문자")
    return {"ok": not reasons, "stage": ST_READY if not reasons else ST_SELLABILITY,
            "reasons": reasons, "checked": ["title", "body_len", "channel", "link", "tags", "pii"]}


# ── 거절 사유 분류 → TARGETED_REWORK ─────────────────────────────────────────
ROOT_CAUSES = {
    "FACT_ERROR": {"label": "사실 오류", "rework": "틀린 문장만 근거와 함께 고쳐 쓴다"},
    "QUALITY_LOW": {"label": "품질 점수 미달", "rework": "분량·근거·구체성을 보강해 다시 쓴다"},
    "STYLE_LOW": {"label": "문체·가독성 미달", "rework": "문장을 짧게 다듬고 소제목·표를 넣는다"},
    "MISSING_REQUIREMENT": {"label": "필수 항목 누락", "rework": "빠진 필수 항목(CTA·가격·기간)만 채운다"},
    "RESEARCH_INSUFFICIENT": {"label": "근거·자료 부족", "rework": "출처를 1~2개 더 찾아 해당 절만 보강한다"},
    "FORMAT_ERROR": {"label": "형식 오류", "rework": "머리글·표·링크 형식만 고친다"},
    "POLICY_PII": {"label": "개인정보·금칙 표현", "rework": "감지된 표현만 지우고 다시 검사한다"},
    "CONTENT_SHORT": {"label": "분량 부족", "rework": "짧은 절만 늘려 최소 분량을 채운다"},
    "PLACEHOLDER": {"label": "자리표시 남음", "rework": "자리표시 부분만 실제 내용으로 채운다"},
    "DUPLICATE": {"label": "중복 문구", "rework": "제목·도입부만 새로 써서 중복을 벗어난다"},
    "CAP_REACHED": {"label": "플랫폼 한도", "rework": ""},
    "PUBLISH_ERROR": {"label": "발행·제출 실패", "rework": "실패 채널만 다른 채널/시간으로 다시 시도"},
    "BROWSER_ERROR": {"label": "브라우저 실행 실패", "rework": "같은 단계만 다시 실행"},
    "UNKNOWN": {"label": "미분류", "rework": "원인을 한 줄로 적은 뒤 다시 큐에 넣는다"},
}
_REASONS = (
    ("POLICY_PII", ("개인정보", "실명", "전화번호", "이메일", "금칙")),
    ("PLACEHOLDER", ("자리표시", "placeholder", "todo", "tbd", "미정")),
    ("CONTENT_SHORT", ("너무 짧", "분량", "짧음", "글자")),
    ("MISSING_REQUIREMENT", ("누락", "없음", "필수", "cta", "링크")),
    ("QUALITY_LOW", ("품질", "100점", "90점", "점수", "미달", "프리미엄")),
    ("STYLE_LOW", ("문체", "가독", "미사여구", "상투")),
    ("RESEARCH_INSUFFICIENT", ("근거", "출처", "자료", "리서치")),
    ("FORMAT_ERROR", ("형식", "표 ", "제목")),
    ("DUPLICATE", ("중복", "같은 문구")),
    ("FACT_ERROR", ("사실", "오류", "틀린")),
    ("CAP_REACHED", ("상한", "한도")),
    ("PUBLISH_ERROR", ("발행", "제출")),
    ("BROWSER_ERROR", ("브라우저", "timeout", "캡차")),
)


def classify_rejection(reason: str) -> dict:
    t = str(reason or "").lower()
    for code, keys in _REASONS:
        if any(k in t for k in keys):
            info = ROOT_CAUSES[code]
            return {"root_cause": code, "label": info["label"], "rework_action": info["rework"],
                    "stage": ST_REWORK, "targeted": bool(info["rework"]),
                    "reason": str(reason or "")[:160]}
    info = ROOT_CAUSES["UNKNOWN"]
    return {"root_cause": "UNKNOWN", "label": info["label"], "rework_action": info["rework"],
            "stage": ST_REWORK, "targeted": True, "reason": str(reason or "")[:160]}


# ── 재고 없는 공장 정책 ──────────────────────────────────────────────────────
def inventory_state(items: list) -> dict:
    """대기 재고 상태 — 많으면 신규 저가치 생산 억제(기존 field_budget 백프레셔와 같은 방향)."""
    its = [x for x in (items or []) if isinstance(x, dict)]
    ready = sum(1 for x in its if str(x.get("status") or "") == "대기")
    review = sum(1 for x in its if str(x.get("status") or "") == "대기(피클검수)")
    approve = sum(1 for x in its if str(x.get("status") or "") == "승인대기")
    rework = sum(1 for x in its if str(x.get("status") or "") == "재생성")
    done = sum(1 for x in its if str(x.get("status") or "") == "완료")
    pressure = ("HIGH" if ready >= INVENTORY_HARD else
                ("MEDIUM" if ready >= INVENTORY_PRESSURE else "LOW"))
    return {"ready_to_submit": ready, "pickle_review": review, "approval_waiting": approve,
            "rework": rework, "done_listed": done, "total": len(its),
            "pressure": pressure, "limit": INVENTORY_PRESSURE,
            "suppress_new_production": ready >= INVENTORY_PRESSURE,
            "suppress_categories": list(LOW_VALUE_CATS) if ready >= INVENTORY_PRESSURE else [],
            "rule": "대기 재고 %d건 이상 → 저가치 신규 생산 억제, 입점·재작업 우선" % INVENTORY_PRESSURE}


def idle_priority_plan(items: list) -> list:
    """유휴 시간 우선순위 — ①기존 입점/판매 ②실패 재작업 ③판매페이지 개선 … ⑧신규 생산."""
    inv = inventory_state(items)
    its = [x for x in (items or []) if isinstance(x, dict)]
    unwritten = sum(1 for x in its if str(x.get("status") or "") == "대기" and not x.get("publish_url"))
    rows = [
        (1, "기존 입점·판매", "대기 카드 %d건을 실제로 올린다" % inv["ready_to_submit"], inv["ready_to_submit"] > 0),
        (2, "실패 재작업", "재생성·보류 %d건을 부분 수정(TARGETED_REWORK)한다" % inv["rework"], inv["rework"] > 0),
        (3, "판매페이지 개선", "판매 페이지·CTA·가격 표기를 손본다", True),
        (4, "유입·전환", "발행 글에 UTM CTA 를 달고 유입→가입을 본다", True),
        (5, "리드·문의 응대", "접수된 리드·문의에 답한다", False),
        (6, "제출·승인 후속", "승인 대기 %d건을 확인한다" % inv["approval_waiting"], inv["approval_waiting"] > 0),
        (7, "가격·CTA 최적화", "성과 낮은 카드의 제목·CTA 를 바꾼다", True),
        (8, "신규 생산", "위 우선순위가 모두 비었을 때만 새로 만든다"
         + (" (억제 중)" if inv["suppress_new_production"] else ""), not inv["suppress_new_production"]),
    ]
    out = [{"rank": r, "name": n, "detail": d, "active": bool(a)} for r, n, d, a in rows]
    return [{"rank": o["rank"], "name": o["name"], "detail": o["detail"], "active": o["active"],
             "first_actionable": False} for o in out]


def apply_idle_flags(plan: list) -> list:
    """지금 당장 할 수 있는 1순위에 first_actionable=True 표시."""
    done = False
    for row in plan:
        if row.get("active") and not done:
            row["first_actionable"] = True
            done = True
    return plan


def _now_iso(now=None) -> str:
    return (now or datetime.now(KST)).isoformat(timespec="seconds")


# ════════════════════════════════════════════════════════════════════════════
# ④ P4/P5 — TARGETED_REWORK 실행 경로 + Multi-Judge 합의 (2026-12-20 · #51568)
#   거절 원인(root_cause)에 맞는 '해당 부위만' 다시 고친다 — 전체 재생성 금지.
# ════════════════════════════════════════════════════════════════════════════
REWORK_TARGETS = {
    "FACT_ERROR": {"target": "body.fact", "parts": ["body"], "auto": False},
    "QUALITY_LOW": {"target": "body.quality", "parts": ["body"], "auto": False},
    "STYLE_LOW": {"target": "body.style", "parts": ["body"], "auto": False},
    "MISSING_REQUIREMENT": {"target": "cta", "parts": ["cta", "link"], "auto": True},
    "RESEARCH_INSUFFICIENT": {"target": "body.evidence", "parts": ["body"], "auto": False},
    "FORMAT_ERROR": {"target": "format", "parts": ["title", "body", "link"], "auto": True},
    "POLICY_PII": {"target": "pii", "parts": ["title", "body"], "auto": True},
    "CONTENT_SHORT": {"target": "body.expand", "parts": ["body"], "auto": False},
    "PLACEHOLDER": {"target": "placeholder", "parts": ["body"], "auto": True},
    "DUPLICATE": {"target": "title", "parts": ["title", "hook"], "auto": True},
    "CAP_REACHED": {"target": "channel", "parts": ["platform"], "auto": False, "no_rework": True},
    "PUBLISH_ERROR": {"target": "channel", "parts": ["platform"], "auto": False},
    "BROWSER_ERROR": {"target": "retry_step", "parts": [], "auto": False},
    "UNKNOWN": {"target": "reanalyze", "parts": ["analysis"], "auto": False},
}
REWORK_FIELD_KEYS = ("title", "hook", "body", "cta", "link", "funnel_url", "tags", "platform_key", "platform")


def targeted_rework(card, *, root_cause=None, reason="", now=None) -> dict:
    """부분 재작업 계획 — root_cause 에 따른 '해당 부위(parts)'만 고친다(전체 재생성 0)."""
    c = card if isinstance(card, dict) else {}
    rc = str(root_cause or "").strip().upper()
    if rc not in REWORK_TARGETS:
        text = reason or " ".join(str(m) for m in (c.get("premium_missing") or [])) or str(c.get("note") or "")
        rc = classify_rejection(text)["root_cause"]
    info = REWORK_TARGETS.get(rc) or REWORK_TARGETS["UNKNOWN"]
    rc_info = ROOT_CAUSES.get(rc) or ROOT_CAUSES["UNKNOWN"]
    attempts = int(c.get("rework_attempts") or c.get("retry_count") or 0) + 1
    parts = list(info["parts"])
    return {
        "ok": True, "root_cause": rc, "label": rc_info["label"],
        "target": info["target"], "parts": parts, "auto": bool(info["auto"]),
        "no_rework": bool(info.get("no_rework")), "rework_action": rc_info["rework"],
        "instruction": "전체를 다시 쓰지 말고 %s 부위만 고친다: %s" % (", ".join(parts) or "해당 없음", rc_info["rework"]),
        "attempts": attempts, "stage": ST_REWORK, "next_stage": ST_QUALITY,
        "targeted": True, "reason": str(reason or "")[:160], "at": _now_iso(now),
    }


def _strip_pii(text: str) -> str:
    out = str(text or "")
    for _kind, rx in _PII_PATTERNS:
        out = rx.sub("", out)
    return out


def apply_targeted_rework(card, plan=None, *, fixer=None, root_cause=None, reason="", now=None) -> dict:
    """TARGETED_REWORK 실행 — 계획의 parts(해당 부위)만 수정하고 나머지 필드는 그대로 둔다.

    · 자동 수정 가능한 부위(PII 제거·CTA/링크 채움·형식/자리표시 정리)는 fixer 없이도 적용한다.
    · 본문 재작성처럼 생성이 필요한 부위는 fixer(카드, 계획) → {필드: 값} 이 있으면 그 부위만 반영한다.
    · 어느 경우에도 전체 초안을 새로 만들지 않는다(나머지 필드·본문의 나머지 부분 불변).
    """
    c = card if isinstance(card, dict) else {}
    pl = plan if isinstance(plan, dict) and plan.get("target") else targeted_rework(
        c, root_cause=root_cause, reason=reason, now=now)
    target = pl.get("target")
    parts = list(pl.get("parts") or [])
    before = {k: c.get(k) for k in REWORK_FIELD_KEYS}
    applied = []
    if target == "pii":
        for k in ("title", "body"):
            if k in parts and c.get(k):
                new = _strip_pii(c.get(k))
                if new != c.get(k):
                    c[k] = new
                    applied.append(k)
    elif target == "cta":
        url = str(c.get("funnel_url") or c.get("link") or "").strip()
        if url and not (c.get("cta") or []):
            c["cta"] = [{"label": "자세히 보기", "url": url}]
            applied.append("cta")
        if url and not str(c.get("link") or "").startswith("https://"):
            c["link"] = url
            applied.append("link")
    elif target == "format":
        if isinstance(c.get("body"), str):
            nb = re.sub(r"\n{3,}", "\n\n", c["body"]).strip()
            if nb != c.get("body"):
                c["body"] = nb
                applied.append("body")
        if isinstance(c.get("title"), str) and _TAG_RX.search(c["title"]):
            c["title"] = _TAG_RX.sub("", c["title"]).strip()
            applied.append("title")
    elif target == "placeholder":
        if isinstance(c.get("body"), str):
            nb = re.sub(r"(?i)\b(todo|tbd|placeholder|미정|자리표시)\b[:：]?", "", c["body"]).strip()
            if nb != c.get("body"):
                c["body"] = nb
                applied.append("body")
    # 생성이 필요한 부위 — fixer 가 돌려준 '허용된 부위'만 반영한다(전체 교체 금지).
    if callable(fixer):
        try:
            patch = fixer(c, pl) or {}
        except Exception as exc:                          # noqa: BLE001 - fixer 실패해도 카드 전체는 안 죽는다
            patch = {}
            c["rework_error"] = type(exc).__name__
        if isinstance(patch, dict):
            allowed = set(parts) | {"hook"}
            for k, v in patch.items():
                if k in allowed and k in REWORK_FIELD_KEYS and v not in (None, ""):
                    c[k] = v
                    applied.append(k)
    hist = list(c.get("rework_history") or [])
    hist.append({"at": _now_iso(now), "root_cause": pl.get("root_cause"), "target": target,
                 "parts": parts, "applied": applied, "attempts": int(pl.get("attempts") or 0)})
    c["rework_history"] = hist[-12:]
    c["rework_plan"] = {k: pl.get(k) for k in ("root_cause", "label", "target", "parts", "instruction", "rework_action")}
    c["rework_attempts"] = int(pl.get("attempts") or 0)
    c["retry_count"] = int(c.get("retry_count") or 0) + 1
    c["targeted_rework"] = True
    c["root_cause"] = pl.get("root_cause")
    c["rework_action"] = pl.get("rework_action")
    if applied:
        c["stage"] = ST_REWORK
    c["next_stage"] = ST_QUALITY
    changed = [k for k in REWORK_FIELD_KEYS if before.get(k) != c.get(k)]
    return {"ok": True, "root_cause": pl.get("root_cause"), "target": target, "parts": parts,
            "applied": applied, "changed_fields": changed, "attempts": c["rework_attempts"],
            "needs_generation": bool(not applied and parts and not pl.get("no_rework")),
            "stage": c.get("stage") or ST_REWORK, "next_stage": ST_QUALITY}


# ── Multi-Judge 합의 — 평균/중앙값 + 이상치 완화 ───────────────────────────────
OUTLIER_DELTA = 12.0


def multi_judge_consensus(scores, *, outlier_delta: float = OUTLIER_DELTA) -> dict:
    """2~3명 이상 심사 점수를 합의 점수 하나로 — 평균/중앙값 + 이상치 완화.

    · 0~100 범위로 자른 유효 점수만 쓴다(숫자가 아닌 값·NaN 무시).
    · 3명 이상이면 중앙값에서 outlier_delta 넘게 벗어난 점수는 이상치로 빼고 나은 점수의 평균을 합의 점수로 쓴다.
      (남는 표본이 2개 미만이면 제거 취소 · 2명이면 그대로 평균)
    """
    vals = []
    for s in (scores or []):
        try:
            v = s.get("score") if isinstance(s, dict) else s
            v = float(v)
        except Exception:                                # noqa: BLE001
            continue
        if v != v:                                       # NaN
            continue
        vals.append(max(0.0, min(100.0, v)))
    if not vals:
        return {"ok": False, "n": 0, "scores": [], "consensus": None, "mean": None, "median": None,
                "outliers": [], "outlier_dropped": 0, "spread": None, "strict": None}
    med = statistics.median(vals)
    out_idx = set()
    if len(vals) >= 3:
        out_idx = {i for i, v in enumerate(vals) if abs(v - med) > float(outlier_delta)}
        if len(vals) - len(out_idx) < 2:
            out_idx = set()
    kept = [v for i, v in enumerate(vals) if i not in out_idx]
    consensus = round(statistics.fmean(kept), 1)
    return {"ok": True, "n": len(vals), "scores": [round(v, 1) for v in vals],
            "mean": round(statistics.fmean(vals), 1), "median": round(med, 1),
            "consensus": consensus, "outliers": [round(vals[i], 1) for i in sorted(out_idx)],
            "outlier_dropped": len(out_idx), "spread": round(max(vals) - min(vals), 1),
            "strict": round(min(kept), 1),
            "method": "중앙값 기준 이상치(|s-median|>%s) 제거 후 평균 — 3명 이상만 적용" % outlier_delta}


# ════════════════════════════════════════════════════════════════════════════
# ⑤ P7 수익가중 Scheduler — (입점확률 × 판매확률 × 예상수익) / 자원비 (2026-12-20)
#   추정치는 expected_score / priority 용으로만 쓴다 — actual_revenue 와 절대 섮지 않는다.
# ════════════════════════════════════════════════════════════════════════════
CATEGORY_ECON = {
    "contest": {"listing_prob": 0.25, "sell_prob": 0.20, "expected_value": 300000.0, "resource_cost": 6.0},
    "coupang": {"listing_prob": 0.55, "sell_prob": 0.12, "expected_value": 12000.0, "resource_cost": 1.0},
    "content": {"listing_prob": 0.50, "sell_prob": 0.06, "expected_value": 6000.0, "resource_cost": 1.5},
    "storefront": {"listing_prob": 0.40, "sell_prob": 0.10, "expected_value": 25000.0, "resource_cost": 2.0},
    "youtube": {"listing_prob": 0.45, "sell_prob": 0.08, "expected_value": 10000.0, "resource_cost": 3.0},
    "affiliate": {"listing_prob": 0.50, "sell_prob": 0.07, "expected_value": 8000.0, "resource_cost": 1.2},
    "growth": {"listing_prob": 0.30, "sell_prob": 0.10, "expected_value": 40000.0, "resource_cost": 2.0},
}
LOW_ROI_FLOOR = 100.0          # 우선도 점수 하한 — 이 아래는 낮은 ROI 과생산 억제


def priority_score(item, *, category=None) -> dict:
    """P7 — 작업 우선도 = (입점확률 × 판매확률 × 예상수익) / 자원비. 추정치(actual_revenue 아님)."""
    it = item if isinstance(item, dict) else {}
    cat = str(category if category is not None else (it.get("category") or it.get("field_category") or "")).strip().lower()
    econ = CATEGORY_ECON.get(cat) or {"listing_prob": 0.35, "sell_prob": 0.08, "expected_value": 8000.0, "resource_cost": 1.5}
    listing, sell, basis = None, None, {}
    try:
        import factory_intelligence as FI                       # 선택 의존 — 없으면 기본 추정치
        lp = FI.predict_listing_prob(it)
        if isinstance(lp, dict) and lp.get("prob") is not None:
            listing = float(lp["prob"])
            basis["listing"] = lp.get("basis")
        sp = FI.predict_sell_prob(it)
        if isinstance(sp, dict) and sp.get("sell_prob") is not None:
            sell = float(sp["sell_prob"])
            basis["sell"] = sp.get("components")
    except Exception:                                            # noqa: BLE001
        pass
    if listing is None:
        listing = float(it["listing_prob"]) if it.get("listing_prob") is not None else float(econ["listing_prob"])
    if sell is None:
        sell = float(it["sell_prob"]) if it.get("sell_prob") is not None else float(econ["sell_prob"])
    ev = expected_value_of(it)
    if ev <= 0:
        try:
            ev = float(it.get("estimate_value") or econ["expected_value"])
        except Exception:                                        # noqa: BLE001
            ev = float(econ["expected_value"])
    try:
        cost = float(it.get("resource_cost") or econ["resource_cost"] or 1.0)
    except Exception:                                            # noqa: BLE001
        cost = float(econ["resource_cost"])
    score = round((listing * sell * ev) / max(0.1, cost), 2)
    return {"ok": True, "score": score, "estimated": True, "revenue_basis": "estimate_not_actual",
            "category": cat, "basis": basis,
            "components": {"listing_prob": round(listing, 4), "sell_prob": round(sell, 4),
                           "expected_value": round(ev, 2), "resource_cost": cost},
            "formula": "(입점확률 × 판매확률 × 예상수익) / 자원비"}


def scheduler_rank(items, *, limit: int | None = None) -> dict:
    """수익가중 우선 배정 — 점수 내림순 + 낮은 ROI 과생산 억제 목록."""
    rows = []
    for it in (items or []):
        if not isinstance(it, dict):
            continue
        ps = priority_score(it)
        rows.append({"id": it.get("id") or it.get("job_id") or "", "title": str(it.get("title") or "")[:60],
                     "category": ps["category"], "score": ps["score"], "estimated": True,
                     **ps["components"]})
    rows.sort(key=lambda r: -float(r["score"]))
    top = float(rows[0]["score"]) if rows else 0.0
    for r in rows:
        r["low_roi"] = bool(float(r["score"]) < LOW_ROI_FLOOR)
        r["deprioritized"] = bool(len(rows) >= 5 and float(r["score"]) < top * 0.25)
    return {"ok": True, "count": len(rows), "rows": rows[:limit] if limit else rows, "top_score": top,
            "low_roi_floor": LOW_ROI_FLOOR,
            "suppressed": [r["id"] for r in rows if r["low_roi"] or r["deprioritized"]],
            "estimated": True, "revenue_basis": "estimate_not_actual",
            "rule": "(입점확률 × 판매확률 × 예상수익) / 자원비 — 추정치(actual_revenue 아님). 낮은 ROI 과생산은 억제하고 고효율에 우선 배정"}


def should_suppress_low_roi(item) -> bool:
    """낮은 ROI 과생산 억제 대상인가 — 우선도 점수가 하한 미만."""
    try:
        return float(priority_score(item).get("score") or 0) < LOW_ROI_FLOOR
    except Exception:                                            # noqa: BLE001
        return False


# ════════════════════════════════════════════════════════════════════════════
#  🏆 캐빤 간단 고상금 공모전 트랙 (contest_simple_track · #51634 · 2026-12-20)
#    "캐빤만큼은 무엇보다 좀더 빠르게… 캐빤에게 고상금공모전 일부를 진행하게해. 간단한거부터"
#    기존 '모든 공모전 캐빤 금지' 잠금을 풀지 않고, **텍스트·기획·아이디어 등록·양식 답변·가사 등
#    간단한 고상금 공모전의 1차 초안 제작**만 캐빤 fast-lane 이 직접 수행할 수 있게 허용한다.
#    · 최종 제출(SUBMITTED) 전 사용자 승인 잠금(WAITING_APPROVAL)은 그대로 유지된다.
# ════════════════════════════════════════════════════════════════════════════
CONTEST_SIMPLE_TRACK = "contest_simple_track"
CAPTAIN_FAST_LANE = "captain-fast-lane"
SIMPLE_CONTEST_KINDS = ("text", "text_only", "plan", "idea", "form", "qna", "essay", "lyrics", "slogan", "naming", "copy")
SIMPLE_CONTEST_WORDS = ("텍스트", "기획서", "기획안", "아이디어", "양식", "질의응답", "답변", "가사", "에세이", "수기",
                        "슬로건", "네이밍", "이름 공모", "문안", "카피", "시 공모", "시·수필", "편지", "표어", "표현문")
HEAVY_CONTEST_WORDS = ("영상", "video", "음원", "음악", "작곡", "웹툰", "게임", "앱 개발", "소프트웨어", "해커톤",
                       "창업", "사업계획", "디자인", "포스터", "캐릭터", "3d", "시제품", "출판", "장편", "드라마", "광고영상")
SIMPLE_CONTEST_HIGH_PRIZE_KRW = 1_000_000


def contest_simple_track(item) -> dict:
    """간단한 고상금 공모전 트랙 판정 — 캐빤 fast-lane 이 '1차 초안'만 직접 제작할 수 있는가.

    허용: 텍스트·기획(서)·아이디어 등록·양식 답변·가사·에세이·슬로건 등 글 중심 결과물.
    제외: 영상·음악·디자인·게임·앱·해커톤·사업계획 등 무거운 제작물 → 기존 고상금 프리미엄 트랙.
    최종 제출 전 사용자 승인 잠금(WAITING_APPROVAL)은 두 트랙 모두 그대로다.
    """
    it = item if isinstance(item, dict) else {}
    is_contest = (str(it.get("category") or "").lower() == "contest" or "공모전" in str(it.get("track") or ""))
    if not is_contest:
        return {"ok": True, "track": "", "eligible": False, "contest": False,
                "creator": "", "executor": "", "first_draft_only": True,
                "approval_lock": "WAITING_APPROVAL", "rule": "공모전 카드 아님"}
    kind = str(it.get("contest_kind") or it.get("deliverable_kind") or it.get("deliverable") or "").strip().lower()
    blob = " ".join(str(it.get(k) or "") for k in ("title", "track", "kind", "bundle", "deliverables", "note"))
    low = blob.lower()
    heavy = any(w in low for w in HEAVY_CONTEST_WORDS)
    simple_kind = any(k and k in kind for k in SIMPLE_CONTEST_KINDS)
    simple_word = any(w in blob for w in SIMPLE_CONTEST_WORDS) and not heavy
    try:
        prize = float(it.get("prize_krw") or 0)
    except Exception:                                            # noqa: BLE001
        prize = 0.0
    high_prize = prize >= SIMPLE_CONTEST_HIGH_PRIZE_KRW or it.get("high_prize") is True or it.get("focus") is True
    forced = it.get("captain_contest") is True
    eligible = bool(forced or ((simple_kind or simple_word) and not heavy))
    return {"ok": True, "contest": True, "track": CONTEST_SIMPLE_TRACK if eligible else "contest_premium",
            "eligible": eligible, "simple_kind": simple_kind, "simple_word": simple_word, "heavy": heavy,
            "high_prize": bool(high_prize and eligible), "prize_krw": prize,
            "creator": CAPTAIN_FAST_LANE if eligible else "dawn-captain-premium",
            "executor": CAPTAIN_FAST_LANE if eligible else "",
            "first_draft_only": True, "approval_lock": "WAITING_APPROVAL", "submit_locked": True,
            "rule": ("간단한 고상금 공모전(텍스트·기획·아이디어 등록·양식 답변·가사 등) 1차 초안은 캐빤 fast-lane 이 직접 제작. "
                     "최종 제출(SUBMITTED) 전 사용자 승인 잠금(WAITING_APPROVAL)은 그대로.")}


# ════════════════════════════════════════════════════════════════════════════
#  #51621 최상위 운영정책 — 적정품질·판매단계 우선 / Blocked Job Isolation /
#  TIME_TO_SELL·SALES_STAGE KPI (2026-12-20)
# ════════════════════════════════════════════════════════════════════════════
QUALITY_TIERS = ("BLOCKED", "NEEDS_WORK", "GOOD_ENOUGH_TO_SELL", "PREMIUM_QUALITY")
GOOD_ENOUGH_MIN = 85.0          # 일반 제품 — 90~95점을 기다리지 않고 내보내는 최소 품질
PREMIUM_MIN = 95.0              # 고상금 공모전·고가치만 정밀 Multi-Judge
PREMIUM_VALUE_KRW = 100000.0


def _score_of(item) -> float | None:
    it = item if isinstance(item, dict) else {}
    q = it.get("quality")
    if isinstance(q, dict) and isinstance(q.get("score"), (int, float)) and not isinstance(q.get("score"), bool):
        return float(q["score"])
    for k in ("quality_score", "score"):
        v = it.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
    if isinstance(q, (int, float)) and not isinstance(q, bool):
        return float(q)
    return None


def is_premium(item) -> bool:
    """고상금 공모전·고가치(프리미엄)인가 — 이 트랙만 PREMIUM_QUALITY(95+) 정밀 Multi-Judge 를 기다린다."""
    it = item if isinstance(item, dict) else {}
    if it.get("premium") is True or it.get("focus") is True:
        return True
    if str(it.get("category") or "").strip().lower() == "contest":
        return True
    try:
        if float(it.get("expected_value") or it.get("prize_krw") or 0) >= PREMIUM_VALUE_KRW:
            return True
    except Exception:                                            # noqa: BLE001
        pass
    return False


def quality_tier(item, *, score=None) -> dict:
    """적정품질(GOOD_ENOUGH_TO_SELL) vs 고품질(PREMIUM_QUALITY) 판정.

    정책·저작권·허위·기술·안전 결함 0건 + 판매 가능(Q2) 충족이면 일반 제품은 90~95점을 기다리지 않고
    GOOD_ENOUGH_TO_SELL 로 즉시 내보낸다. 고상금 공모전·고가치만 PREMIUM_QUALITY(95+) 정밀 심사.
    """
    it = item if isinstance(item, dict) else {}
    sc = score if score is not None else _score_of(it)
    defects = []
    q = it.get("quality")
    if isinstance(q, dict):
        for m in (q.get("missing") or [])[:6]:
            defects.append("누락: " + str(m)[:80])
        if q.get("pass") is False:
            defects.append("품질 게이트 미통과")
    for d in (it.get("defects") or []):
        defects.append(str(d)[:80])
    for flag in ("policy_violation", "copyright_risk", "false_claim", "safety_issue", "tech_error"):
        if it.get(flag) is True:
            defects.append(flag)
    blob = str(it.get("title") or "") + "\n" + str(it.get("body") or "")
    for kind, rx in _PII_PATTERNS:
        if rx.search(blob):
            defects.append("개인정보 감지: " + kind)
    try:
        q2 = sellability_check(it)
        for r in q2.get("reasons") or []:
            if r not in defects:
                defects.append(r)
    except Exception:                                            # noqa: BLE001
        pass
    premium = is_premium(it)
    if defects:
        tier = "BLOCKED"
    elif premium:
        tier = "PREMIUM_QUALITY" if (sc is not None and sc >= PREMIUM_MIN) else "NEEDS_WORK"
    elif sc is not None and sc >= GOOD_ENOUGH_MIN:
        tier = "GOOD_ENOUGH_TO_SELL"
    else:
        tier = "NEEDS_WORK"
    return {"tier": tier, "premium": premium, "score": sc, "defects": defects[:8],
            "ready_to_ship": tier in ("GOOD_ENOUGH_TO_SELL", "PREMIUM_QUALITY"),
            "thresholds": {"good_enough": GOOD_ENOUGH_MIN, "premium": PREMIUM_MIN},
            "rule": ("정책·저작권·허위·기술·안전 결함 0건 + 판매 가능(Q2) 충족 → 일반 제품은 GOOD_ENOUGH_TO_SELL(%s+)로 "
                     "즉시 READY_TO_SUBMIT→SUBMITTED→LISTED. 고상금 공모전·고가치만 PREMIUM_QUALITY(%s+) 정밀 Multi-Judge."
                     % (GOOD_ENOUGH_MIN, PREMIUM_MIN))}


def good_enough_pass(item) -> bool:
    """적정품질 즉시 발행 자격 — 일반 0원 트랙: 결함 0 + 판매 가능(Q2) + 품질 85+. 프리미엄은 제외."""
    it = item if isinstance(item, dict) else {}
    if is_premium(it):
        return False
    for flag in ("policy_violation", "copyright_risk", "false_claim", "safety_issue", "tech_error"):
        if it.get(flag) is True:
            return False
    if it.get("defects"):
        return False
    q = it.get("quality")
    if isinstance(q, dict):
        if q.get("missing") or q.get("pass") is False:
            return False
    sc = _score_of(it)
    if sc is None or sc < GOOD_ENOUGH_MIN:
        return False
    blob = str(it.get("title") or "") + "\n" + str(it.get("body") or "")
    for _kind, rx in _PII_PATTERNS:
        if rx.search(blob):
            return False
    try:
        return bool(sellability_check(it).get("ok"))
    except Exception:                                            # noqa: BLE001
        return False


def quality_budget(item) -> dict:
    """품질·시간·자원 예산 — 일반/저가치 실험은 빠른 검수, 고상금 공모전·고가치는 정밀 Multi-Judge."""
    it = item if isinstance(item, dict) else {}
    cat = str(it.get("category") or it.get("field_category") or "").strip().lower()
    if is_premium(it):
        return {"tier": "PREMIUM", "judges": 3, "max_reworks": 3, "time_budget_s": 900,
                "resource_budget": 3.0, "min_score": PREMIUM_MIN,
                "rule": "고상금 공모전·고가치 — 정밀 Multi-Judge(3명 합의) · 재작업 최대 3회 · 15분"}
    if cat in LOW_VALUE_CATS:
        return {"tier": "FAST", "judges": 1, "max_reworks": 1, "time_budget_s": 60,
                "resource_budget": 1.0, "min_score": GOOD_ENOUGH_MIN,
                "rule": "일반·저가치 실험 — 빠른 검수(1명) · 재작업 최대 1회 · 60초 · GOOD_ENOUGH_TO_SELL"}
    return {"tier": "STANDARD", "judges": 2, "max_reworks": 2, "time_budget_s": 240,
            "resource_budget": 1.5, "min_score": GOOD_ENOUGH_MIN,
            "rule": "일반 제품 — 2명 합의 · 재작업 최대 2회 · 4분 · GOOD_ENOUGH_TO_SELL"}


def budget_ok(budget: dict, *, elapsed_s: float | None = None, reworks: int = 0, judges: int = 0) -> dict:
    b = budget if isinstance(budget, dict) else {}
    over = []
    if elapsed_s is not None and elapsed_s > float(b.get("time_budget_s") or 0):
        over.append("time")
    if reworks > int(b.get("max_reworks") or 0):
        over.append("reworks")
    if judges > int(b.get("judges") or 0):
        over.append("judges")
    return {"ok": not over, "over": over, "budget": b}


# ── Blocked Job Isolation — 실패한 Job 1건만 격리 · 공장은 계속 돈다 ──────────────
ISOLATION_ACTIONS = ("RETRY", "REWORK", "HOLD", "REDIRECT", "ARCHIVE")
_REWORK_CAUSES = ("POLICY_PII", "PLACEHOLDER", "CONTENT_SHORT", "QUALITY_LOW", "STYLE_LOW",
                  "MISSING_REQUIREMENT", "FORMAT_ERROR", "DUPLICATE", "FACT_ERROR", "RESEARCH_INSUFFICIENT")


def _iso_action(root_cause: str, card: dict) -> str:
    attempts = int(card.get("retry_count") or card.get("rework_attempts") or 0)
    if root_cause == "CAP_REACHED":
        return "REDIRECT"
    if root_cause in ("BROWSER_ERROR", "PUBLISH_ERROR"):
        return "RETRY" if attempts < 3 else "HOLD"
    if root_cause in _REWORK_CAUSES:
        return "REWORK" if attempts < 5 else "ARCHIVE"
    return "HOLD"


def isolate_blocked_job(job, *, error: str = "", root_cause: str | None = None, now=None) -> dict:
    """Blocked Job Isolation — 특정 Provider·플랫폼·Browser·단일 Job 실패는 '그 Job만' 격리한다.

    공장 전체·다른 Queue 는 계속 돈다(queue_continues=True). 행동: RETRY / REWORK / HOLD / REDIRECT / ARCHIVE.
    """
    c = job if isinstance(job, dict) else {}
    rc = str(root_cause or "").strip().upper()
    if rc not in REWORK_TARGETS:
        rc = classify_rejection(error or str(c.get("note") or "") or "unknown")["root_cause"]
    action = _iso_action(rc, c)
    row = {"isolated": True, "job_id": str(c.get("job_id") or c.get("id") or ""), "root_cause": rc,
           "action": action, "queue_continues": True, "error": str(error or "")[:160],
           "attempts": int(c.get("retry_count") or c.get("rework_attempts") or 0), "at": _now_iso(now),
           "rule": "실패한 Job 1건만 격리(RETRY·REWORK·HOLD·REDIRECT·ARCHIVE) — 공장 전체·나머지 Queue 는 계속"}
    if c:
        c["isolation"] = row
        c["isolation_action"] = action
        c["isolated_at"] = row["at"]
        if action == "RETRY":
            c["retry_count"] = int(c.get("retry_count") or 0) + 1
    return row


def run_isolated(jobs, worker, *, now=None) -> dict:
    """Jobs 를 하나씩 실행하되 — 하나가 실패해도 그 Job 만 격리하고 나머지는 계속 처리한다(무중단 Queue)."""
    results, isolated = [], []
    for j in (jobs or []):
        try:
            r = worker(j)
            results.append({"job": j, "ok": True, "result": r})
        except Exception as exc:                              # noqa: BLE001
            iso = isolate_blocked_job(j if isinstance(j, dict) else {"id": str(j)},
                                      error="%s: %s" % (type(exc).__name__, exc), now=now)
            isolated.append(iso)
            results.append({"job": j, "ok": False, "isolation": iso})
    return {"ok": True, "total": len(results), "done": sum(1 for r in results if r["ok"]),
            "isolated": isolated, "results": results, "queue_continues": True}


# ── TIME_TO_SELL · SALES_STAGE_COUNT / PRODUCED_COUNT 효율 지표 ────────────────
SALES_STAGES = (ST_READY, ST_SUBMITTED, ST_APPROVED, ST_LISTED, ST_TRAFFIC, ST_CONVERSION, ST_SALE, ST_REVENUE)
LISTED_STAGES = (ST_LISTED, ST_TRAFFIC, ST_CONVERSION, ST_SALE, ST_REVENUE)
_STAGE_TS = (("PRODUCED", ("created_at",)), ("QUALITY_CHECK", ("quality_at", "checked_at")),
             ("SELLABILITY_CHECK", ("sellability_at",)), ("READY_TO_SUBMIT", ("ready_at",)),
             ("SUBMITTED", ("submitted_at",)), ("APPROVED", ("approved_at",)),
             ("LISTED", ("listed_at", "done_at", "published_at")))


def _parse_ts(v) -> float | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v) if v > 0 else None
    try:
        return datetime.fromisoformat(str(v).strip().replace("Z", "+00:00")).timestamp()
    except Exception:                                            # noqa: BLE001
        return None


def time_to_sell(card, now=None) -> dict:
    """생산(created_at) → 검수 → 제출 → 입점(listed_at/done_at) 소요 시간(시간) — 실제 시각이 있는 구간만 계산."""
    c = card if isinstance(card, dict) else {}
    n_ts = (now.timestamp() if isinstance(now, datetime) else _parse_ts(now)) or datetime.now(KST).timestamp()
    marks = {}
    for stg, fields in _STAGE_TS:
        for f in fields:
            ts = _parse_ts(c.get(f))
            if ts is not None:
                marks.setdefault(stg, ts)
                break
    t0 = marks.get("PRODUCED")
    total_h = round((marks["LISTED"] - t0) / 3600.0, 2) if (t0 and marks.get("LISTED") and marks["LISTED"] >= t0) else None
    elapsed_h = round((n_ts - t0) / 3600.0, 2) if t0 else None
    steps, prev = {}, None
    for stg, _f in _STAGE_TS:
        if stg in marks:
            if prev is not None and marks[stg] >= marks[prev]:
                steps["%s→%s" % (prev, stg)] = round((marks[stg] - marks[prev]) / 3600.0, 2)
            prev = stg
    return {"job_id": str(c.get("job_id") or c.get("id") or ""), "stage": c.get("stage") or "",
            "created_at": c.get("created_at"),
            "listed_at": c.get("listed_at") or c.get("done_at") or c.get("published_at") or "",
            "time_to_sell_h": total_h, "elapsed_h": elapsed_h, "steps_h": steps}


def funnel_efficiency(cards, now=None) -> dict:
    """TIME_TO_SELL 평균·중앙값 + SALES_STAGE_COUNT / PRODUCED_COUNT 효율(실제 시각·단계 기준)."""
    its = [x for x in (cards or []) if isinstance(x, dict)]
    prod = len(its)
    sales = listed = 0
    tts = []
    for x in its:
        st = str(x.get("stage") or stage_from_status(x.get("status")) or "").upper()
        if st in SALES_STAGES:
            sales += 1
        if st in LISTED_STAGES or str(x.get("status") or "") == "완료":
            listed += 1
        t = time_to_sell(x, now=now)
        if t["time_to_sell_h"] is not None:
            tts.append(t["time_to_sell_h"])
    avg = round(statistics.fmean(tts), 2) if tts else None
    med = round(statistics.median(tts), 2) if tts else None
    return {"produced_count": prod, "sales_stage_count": sales, "listed_count": listed,
            "sales_stage_ratio": round(sales / prod, 3) if prod else None,
            "listed_ratio": round(listed / prod, 3) if prod else None,
            "time_to_sell_avg_h": avg, "time_to_sell_median_h": med, "time_to_sell_samples": len(tts),
            "rule": "SALES_STAGE_COUNT(READY_TO_SUBMIT 이상) / PRODUCED_COUNT · TIME_TO_SELL = 생산→입점 실제 소요(시각 기록분만)",
            "at": _now_iso(now)}


# ════════════════════════════════════════════════════════════════════════════
#  🧬 Captain AI ULTIMATE — Work Contract × 12 Brain 연결 (추가형 · 2026-12-20)
#    · World Model 예측(입점확률·판매확률·예상 매출) + Risk Brain 점수 + Red Team 약점.
#    · 기존 계약 필드·점수·게이트는 그대로 — 읽기 전용 view 만 붙인다(비영속 기본).
# ════════════════════════════════════════════════════════════════════════════
def ultimate_view(card, *, persist: bool = False) -> dict:
    """카드 1건의 Ultimate Brain 뷰 — World Model · Risk Brain · Red Team · Knowledge Graph 연결."""
    c = card if isinstance(card, dict) else {}
    try:
        import ultimate_brain as UB
    except Exception as exc:                             # noqa: BLE001
        return {"ok": False, "error": type(exc).__name__}
    wm = UB.world_model_card(c, persist=persist)
    rk = UB.risk_card(c, action=("external_submit" if c.get("approval_required") else "draft"),
                      context={"duplicate": c.get("duplicate") is True}, persist=persist)
    rt = UB.red_team_card(c, context={"contest": str(c.get("category") or "") == "contest",
                                      "approval": not c.get("approval_required")}, persist=persist)
    return {"ok": True, "build": UB.UB_BUILD, "card_id": str(c.get("id") or c.get("job_id") or "")[:64],
            "world_model": wm, "risk": rk, "red_team": {"verdict": rt["verdict"], "score": rt["score"],
                                                       "rework_targets": rt["rework_targets"]},
            "engine": UB.engine_of_card(c),
            "rule": "World Model·Risk·Red Team 뷰(예측·추정) — 승인 잠금·예상/실제 분리 유지"}
