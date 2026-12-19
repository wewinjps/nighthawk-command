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
import urllib.parse
from datetime import datetime, timedelta, timezone

WC_BUILD = "2026-12-19-work-contract-1"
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
