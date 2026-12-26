#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎁 경품·응모전·무료 기프티콘·퀴즈·후기 이벤트 자동 발굴·검증·초안 큐 (event_sweep)

왜 필요한가
  2026-12-21 대표 지시(#56851) "너 경품당첨.이벤트참가.댓글달기.후기 이런거로 나 돈벌게 해줘"
  2026-12-26 대표 지시(#67781·#67804·#67815) — 경품·기프티콘·후기 이벤트를 24시간 계속 발굴,
  금액은 0원부터(무료·금액 미기재 포함), autopilot 매 회차마다 자동 실행.
  이 스크립트는 두 가지를 한다.
    ① data/event-opportunities.json 의 **검증 완료 원장(items)** 에서 오늘 열려 있는 적격 항목을
       등급(고액→중액→소액·기프티콘→무료·금액미기재)과 함께 추리고 맞춤 초안·마감 D-day를 보여 준다.
    ② 무료 공개 이벤트 목록 3곳(순차 조회·짧은 타임아웃)에서 **새 후보(candidates)** 를 자동
       발굴해 필터·중복 제거·카테고리 분류·간단 초안/정답 힌트를 붙여 '승인 대기 큐'에 쌓는다.
  지어내지 않는다 — 확인 못 한 값은 '확인 필요'로 남긴다.

원칙 (0원 · 무제재 · 정직)
  · 금액 하한 0원 — 무료로 응모할 수 있으면 금액이 적거나 미기재여도 포함한다. 단 참가비·배송비·
    유료 결제를 요구하는 공고는 버린다(유료 제외).
  · 공식만 — 검증 완료 원장(items)은 공식 브랜드·기관 페이지/공식 계정/공식 폼만 등록한다.
    자동 발굴 후보(candidates)는 공개 목록에서 온 '미검증' 후보이며, 공식 원문 확인 전에는
    응모하지 않는다(status=discovered · requires_approval=true).
  · 사람 손으로만 — 무차별 SNS 댓글 봇·매크로·다계정·AI 자동응모는 금지. 실제 제출·자동응모
    기능은 없다. 이 스크립트는 발굴·중복 제거·마감 필터·초안/정답 힌트 큐잉까지만 한다.
  · 실사용 후기만 — 체험단·후기 이벤트는 실제로 쓴 뒤 협찬 표기·유지 기간을 지킨다.
    미사용·과장·허위 후기는 절대 금지.
  · 중복 제거 — URL·제목 정규화 + notes.md에서 옮긴 기응모/제외 목록(seen_events)과 대조한다.
    이미 응모·검토한 건은 다시 추천하지 않는다.
  · 조용한 실패 없음 — 출처가 막히면 기존 원장·후보를 그대로 두고 상태만 기록한다(exit 0).

등급(tier / priority)
  · 50000원 이상        → 고액        (priority: high)
  · 10000 ~ 49999원     → 중액        (priority: medium)
  · 1 ~ 9999원          → 소액·기프티콘 (priority: normal)
  · 0원 또는 금액 미기재 → 무료·금액미기재 (priority: low) — 단 경품·혜택 확인 근거가 있을 때만

사용
    python3 scripts/event_sweep.py                    # 발굴(네트워크) → 원장 갱신 → 오늘 열린 목록
    python3 scripts/event_sweep.py --sweep            # 위와 동일 (명시)
    python3 scripts/event_sweep.py --sweep --offline  # 네트워크 없이 원장·후보만 정리
    python3 scripts/event_sweep.py --candidates       # 자동 발굴 후보(검증 대기) 목록
    python3 scripts/event_sweep.py --report           # Markdown 상세 보고서
    python3 scripts/event_sweep.py --today 2026-12-26
    python3 scripts/event_sweep.py --json             # 오늘 열린 항목 JSON
    python3 scripts/event_sweep.py --draft <id>       # 항목 하나의 맞춤 초안
    python3 scripts/event_sweep.py --skeleton <id>    # 초안 골격 자동 생성(창작 공모용)
    python3 scripts/event_sweep.py --verify           # 원장·후보·중복·정책·초안 글자수 검증
    python3 scripts/event_sweep.py --qualify cand.json  # 후보 목록 적격성 판정
    python3 scripts/event_sweep.py --summary "$GITHUB_STEP_SUMMARY"   # GitHub 스텝 요약 기록
"""
from __future__ import annotations

import argparse
import hashlib
import html as HTML
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_FILE = os.path.join(ROOT, "data", "event-opportunities.json")
STATUS_FILE = os.path.join(ROOT, "data", "event-sweep-status.json")

DEFAULT_MIN_VALUE_KRW = 0
# 4단계 등급 — 위에서부터 큰 금액. value_tier()가 이 표를 그대로 쓴다.
TIERS = (
    {"key": "high", "label": "고액", "priority": "high", "min_krw": 50000},
    {"key": "medium", "label": "중액", "priority": "medium", "min_krw": 10000},
    {"key": "normal", "label": "소액·기프티콘", "priority": "normal", "min_krw": 1},
    {"key": "low", "label": "무료·금액미기재", "priority": "low", "min_krw": 0},
)
TIER_BY_PRIORITY = {t["priority"]: t for t in TIERS}
TIER_RANK = {t["priority"]: i for i, t in enumerate(TIERS)}

FORBIDDEN_FLAGS = {"macro_or_bot", "multi_account", "fake_review", "unverified_operator"}
APPROVAL_FLAGS = {
    "sns_comment", "follow", "youtube_comment", "app_login", "offline_visit",
    "purchase_required", "identity_verification", "trial_review", "public_credit",
    "review_disclosure_required",
}
SHIPPING_FLAGS = {"shipping_fee", "shipping_fee_required", "paid_shipping"}
SENSITIVE_FLAGS = {"sensitive_info", "sensitive_info_required", "requires_sensitive_info"}
PAID_FLAGS = {"paid_entry", "paid_shipping"} | SHIPPING_FLAGS

REQUIRED_ITEM_KEYS = (
    "id", "title", "organizer", "category", "value_krw", "value_basis", "deadline",
    "official_url", "eligibility", "how_to_enter", "cost_krw", "effort_minutes",
    "risk_flags", "requires_approval", "approval_reason", "status", "verified_at",
    "verification_note", "draft",
)
REQUIRED_CANDIDATE_KEYS = (
    "id", "title", "organizer", "category", "value_krw", "tier", "priority", "reward",
    "deadline", "url", "source", "source_url", "link_kind", "risk_flags",
    "requires_approval", "approval_reason", "status", "draft_hint", "verification_note",
    "first_seen",
)
SEEN_EVENT_KEYS = ("title", "url", "status", "date")
SEEN_EVENT_STATUSES = ("submitted_or_seen", "excluded")

DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# ── 발굴 출처 (무료 공개 목록 · 로그인·키 불필요 · 한 번에 1곳씩 순차 조회) ──────────
UA = "Mozilla/5.0 (compatible; NighthawkAutopilot/1.0; +https://wewinjps.github.io/nighthawk-command/)"
SOURCES = (
    {"key": "ssulbox", "label": "썰박스 (무료 경품·설문·퀴즈 목록)",
     "url": "https://ssulbox.com/events/", "base": "https://ssulbox.com"},
    {"key": "nalmada", "label": "날마다 (무로그인 설문·퀴즈 목록)",
     "url": "https://event.nalmada.net/", "base": "https://event.nalmada.net"},
    {"key": "freeticket", "label": "프리티켓 (무료 응모 이벤트 목록)",
     "url": "https://freeticket.co.kr/c/giftcard/", "base": "https://freeticket.co.kr"},
)
AGGREGATOR_HOSTS = ("freeticket.co.kr", "ssulbox.com", "event.nalmada.net")
FETCH_TIMEOUT_S = 15
FETCH_ATTEMPTS = 2          # 네트워크 오류일 때만 1회 재시도(짧은 백오프)
FETCH_BACKOFF_S = 1.2
MAX_CANDIDATES = 200        # 승인 대기 후보 상한
SEEN_ORG_WINDOW_DAYS = 10   # 최근 10일 안에 본 이벤트는 같은 주최(집계 페이지)를 중복으로 본다

# 무료·안전 필터 — 하나라도 걸리면 후보에서 버린다.
FILTER_RULES = (
    ("paid", re.compile(r"참가비|이용료|입장료|결제\s*필수|구매\s*필수|유료\s*(?:회원|가입|응모|참여)|선입금|입금\s*후"), "참가비·유료 요구"),
    ("shipping_fee", re.compile(r"배송비"), "배송비 요구"),
    ("sensitive_info", re.compile(r"주민등록번호|주민번호|계좌\s*비밀번호|카드번호|운전면허번호|여권번호|신분증\s*사본|인터넷뱅킹\s*(?:비밀번호|인증서)"), "민감정보 요구"),
    ("fake_review", re.compile(r"허위\s*(?:후기|리뷰)|미사용\s*후기|사용하지\s*않고\s*(?:후기|리뷰)|후기\s*대필|알바\s*후기"), "허위·미사용 후기"),
    ("macro_or_bot", re.compile(r"매크로|다계정|다수\s*계정|봇\s*(?:응모|참여)|자동\s*응모\s*(?:프로그램|스크립트|툴)"), "매크로·봇·다계정"),
    ("spam", re.compile(r"도박|대출\s*광고|보이스피싱|스미싱|에어드랍"), "스팸·낚시"),
)
UNKNOWN_BENEFIT_RE = re.compile(
    r"^\s*(?:확인\s*필요|미확인|-|없음)?\s*$|품목\s*공지에\s*없음|경품\s*미공지|경품\s*미정|상품\s*미정|선물\s*미정|경품\s*없음|경품\s*품목\s*공지에\s*없음"
)

# 카테고리 자동 분류 — 위에서부터 먼저 맞는 것.
CATEGORY_RULES = (
    ("quiz", re.compile(r"퀴즈|설문|만족도\s*조사|실태\s*조사|수요\s*조사|의견\s*조사|인지도\s*조사|조사\s*이벤트|투표|OX|초성|낱말|빈칸|수수께끼|심사|평가단|서베이|survey", re.I)),
    ("trial_review", re.compile(r"체험단")),
    ("review_event", re.compile(r"후기|리뷰")),
    ("creative_form", re.compile(r"네이밍|공모|사연|슬로건|아이디어|문구|캐릭터\s*이름|이름을\s*지어|이름\s*공모")),
    ("sns_comment", re.compile(r"댓글|팔로우|좋아요|인스타|인스타그램|SNS|태그|친구\s*추가|친구추가|채널\s*친구|채널\s*인증|친구\s*맺", re.I)),
    ("shopping_cart_event", re.compile(r"장바구니")),
    ("visit_event", re.compile(r"방문|매장|오프라인|현장\s*인증")),
    ("free_gifticon", re.compile(r"기프티콘|무료\s*쿠폰|선착순|교환권\s*지급|쿠폰\s*배포|커피\s*쿠폰|기프트카드")),
    ("app_event", re.compile(r"앱\s|어플|출석|멤버십|은행\s*앱")),
    ("giveaway", re.compile(r"경품|응모|이벤트|추첨|증정")),
)

DRAFT_HINTS = {
    "quiz": "퀴즈·설문 — 공식 페이지 원문에서 문제·정답을 직접 확인해 기록한 뒤 대표님 승인 후 제출.",
    "free_gifticon": "무료 기프티콘·쿠폰 — 공식 페이지에서 지급 조건·선착순·잔여 수량 확인 후 대표님 승인 뒤 참여.",
    "review_event": "실사용 후기 이벤트 — 실제로 사용한 제품·서비스만 후기 작성. 협찬·제공 사실 표기(허위·미사용 후기 금지).",
    "trial_review": "실사용 체험단 — 제품 수령 후 실제 사용기 작성, 협찬 표기·유지 기간 준수.",
    "sns_comment": "SNS 댓글·팔로우 이벤트 — 계정 명의 활동이라 대표님 승인 후 실행. 맞춤 댓글 초안은 승인 시 작성.",
    "creative_form": "공식 폼 창작 공모 — 직접 창작 초안 작성(표절 금지), 글자수 제한 확인 후 승인.",
    "app_event": "앱 이벤트 — 앱 로그인 필요. 공식 페이지 확인 후 대표님 승인 뒤 신청.",
    "visit_event": "매장 방문·적립 — 방문 일정 확인 후 대표님 승인 뒤 참여.",
    "shopping_cart_event": "장바구니 인증 — 구매 없이 참여 가능한지 공식 원문 확인 후 승인.",
    "giveaway": "경품 응모 — 공식 페이지에서 참여 조건·응모 폼 확인 후 대표님 승인 뒤 제출.",
}


# ── 날짜·로딩 ────────────────────────────────────────────────────────────────
def today_kst() -> date:
    return datetime.now(KST).date()


def parse_date(value: str | date | None) -> date | None:
    """'2026-12-31' 또는 ISO datetime 문자열을 KST 기준 date로 바꾼다."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(KST).date() if value.tzinfo else value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    if not s:
        return None
    if DATE_ONLY_RE.match(s):
        try:
            return date.fromisoformat(s)
        except ValueError:
            return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(KST)
    return dt.date()


def parse_today(value: str | None) -> date:
    if not value:
        return today_kst()
    d = parse_date(value)
    if d is None:
        raise SystemExit(f"--today 날짜 형식이 올바르지 않습니다: {value} (예: 2026-12-21)")
    return d


def load_registry(path: str = DATA_FILE) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str, doc: dict) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")


def days_left(item: dict, today: date) -> int:
    dl = parse_date(item.get("deadline"))
    if dl is None:
        return -9999
    return (dl - today).days


def item_state(item: dict, today: date) -> str:
    start = parse_date(item.get("start_at")) or date.min
    deadline = parse_date(item.get("deadline"))
    if deadline is None:
        return "unverified"
    if today < start:
        return "upcoming"
    if today > deadline:
        return "closed"
    return "open"


# ── 금액·등급 ────────────────────────────────────────────────────────────────
def to_int(value) -> int:
    """숫자·'5,000원' 같은 문자열을 정수 원으로. 비면 0."""
    if value is None or isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    m = re.search(r"-?\d[\d,]*", str(value))
    if not m:
        return 0
    try:
        return int(m.group(0).replace(",", ""))
    except ValueError:
        return 0


def value_tier(value_krw) -> dict:
    """금액을 4단계 등급으로 — 고액(≥5만) · 중액(1만~) · 소액·기프티콘(1~) · 무료·금액미기재(0/미기재)."""
    v = to_int(value_krw)
    for t in TIERS:
        if v >= t["min_krw"]:
            return {"key": t["key"], "label": t["label"], "priority": t["priority"]}
    return {"key": TIERS[-1]["key"], "label": TIERS[-1]["label"], "priority": TIERS[-1]["priority"]}


def parse_value_krw(*texts: str) -> int:
    """경품 문구에서 1인당 금액(원) 추정 — '네이버페이 1만 원권', '5천원', '3,000원'."""
    best = 0
    for t in texts:
        t = str(t or "")
        for m in re.finditer(r"(\d[\d,]*)\s*만\s*원", t):
            best = max(best, int(m.group(1).replace(",", "")) * 10000)
        for m in re.finditer(r"(\d[\d,]*)\s*천\s*원", t):
            best = max(best, int(m.group(1).replace(",", "")) * 1000)
        for m in re.finditer(r"(\d{1,3}(?:,\d{3})+|\d{3,})\s*원", t):
            best = max(best, int(m.group(1).replace(",", "")))
    return best


def benefit_confirmed(obj: dict) -> bool:
    """경품·혜택이 실제로 확인되는가 — 0원/금액 미기재 항목의 유일한 허용 근거."""
    prizes = obj.get("prizes")
    if isinstance(prizes, list) and any(isinstance(p, dict) and str(p.get("item") or "").strip() for p in prizes):
        return True
    for k in ("value_basis", "value_short", "reward", "benefit"):
        s = str(obj.get(k) or "").strip()
        if s and not UNKNOWN_BENEFIT_RE.search(s):
            return True
    return False


# ── 안전 필터 ────────────────────────────────────────────────────────────────
def shipping_fee_required(obj: dict) -> bool:
    if to_int(obj.get("shipping_fee_krw")) > 0:
        return True
    if obj.get("shipping_fee_required") or obj.get("requires_shipping_fee"):
        return True
    return bool(set(obj.get("risk_flags") or []) & SHIPPING_FLAGS)


def sensitive_info_required(obj: dict) -> bool:
    if obj.get("sensitive_info_required") or obj.get("requires_sensitive_info") or obj.get("sensitive_info"):
        return True
    if obj.get("sensitive_fields"):
        return True
    return bool(set(obj.get("risk_flags") or []) & SENSITIVE_FLAGS)


def filter_reason_for_text(*texts: str) -> str:
    """제목·경품·안내 문구에서 유료/배송비/민감정보/허위후기/매크로/스팸 신호를 찾는다. 없으면 ''."""
    joined = " ".join(str(t or "") for t in texts)
    for key, rx, label in FILTER_RULES:
        if rx.search(joined):
            return f"{label}({key})"
    return ""


# ── 적격성 ───────────────────────────────────────────────────────────────────
def qualifies(item: dict, min_value_krw: int = DEFAULT_MIN_VALUE_KRW) -> tuple[bool, list[str]]:
    """원장 항목 1건이 적격 기준을 만족하는지 본다. 반환: (통과, 사유 목록)."""
    reasons: list[str] = []
    value = to_int(item.get("value_krw"))
    if value < min_value_krw:
        reasons.append(f"체감 가치 {value:,}원 — 기준 {min_value_krw:,}원 미만")
    if value <= 0 and not benefit_confirmed(item):
        reasons.append("금액 미기재(0원) — 경품·혜택 확인 근거 없음")
    url = str(item.get("official_url") or "")
    if not re.match(r"^https?://", url):
        reasons.append("공식 URL(http/https) 없음")
    if to_int(item.get("cost_krw")) > 0:
        reasons.append("참가비·이용료 요구")
    if shipping_fee_required(item):
        reasons.append("배송비 요구")
    if sensitive_info_required(item):
        reasons.append("민감정보 요구")
    for flag in item.get("risk_flags") or []:
        if flag in FORBIDDEN_FLAGS:
            reasons.append(f"금지 위험 플래그: {flag}")
    return (len(reasons) == 0), reasons


def qualify_candidate(c: dict, today: date, min_value_krw: int = DEFAULT_MIN_VALUE_KRW) -> tuple[bool, list[str]]:
    """공개 목록에서 긁어온 후보 1건을 원장에 넣어도 되는지 판정한다(JSON 후보용)."""
    reasons: list[str] = []
    if not str(c.get("title") or "").strip():
        reasons.append("제목 없음")
    if not str(c.get("organizer") or "").strip():
        reasons.append("주최(브랜드·기관) 불명")
    url = str(c.get("official_url") or c.get("url") or "")
    if not re.match(r"^https?://", url):
        reasons.append("공식 URL 없음")
    if c.get("official") is False or c.get("official_source") is False:
        reasons.append("공식 출처 아님")
    value = to_int(c.get("value_krw"))
    if value < min_value_krw:
        reasons.append(f"체감 가치 {value:,}원 — 기준 {min_value_krw:,}원 미만")
    if value <= 0 and not benefit_confirmed(c):
        reasons.append("금액 미기재(0원) — 경품·혜택 확인 근거 없음")
    if to_int(c.get("entry_fee_krw") or c.get("cost_krw")) > 0:
        reasons.append("참가비·이용료 요구")
    if shipping_fee_required(c):
        reasons.append("배송비 요구")
    if sensitive_info_required(c):
        reasons.append("민감정보 요구")
    dl = parse_date(c.get("deadline"))
    if dl is None:
        reasons.append("마감일 미확인")
    elif dl < today:
        reasons.append(f"이미 마감({dl.isoformat()})")
    if not (c.get("source_urls") or c.get("source")):
        reasons.append("교차 확인 출처 없음")
    if c.get("spam") or c.get("low_quality") or c.get("unverified_operator"):
        reasons.append("저수익 스팸·미확인 운영자")
    flags = set(c.get("risk_flags") or [])
    if flags & FORBIDDEN_FLAGS:
        reasons.append("금지 위험 플래그: " + ", ".join(sorted(flags & FORBIDDEN_FLAGS)))
    if c.get("macro") or c.get("auto_comment_bot"):
        reasons.append("매크로·봇 응모 방식 금지")
    if c.get("fake_review") or c.get("review_without_use"):
        reasons.append("미사용 허위 후기 금지")
    return (len(reasons) == 0), reasons


def priority_score(item: dict, today: date) -> float:
    """마감 임박·고액·손이 덜 가는 순으로 참고 점수(결정용 아님, 정렬용)."""
    import math
    value = max(to_int(item.get("value_krw")), 1)
    d = days_left(item, today)
    urgency = 20 if d <= 3 else 12 if d <= 7 else 6 if d <= 14 else 2
    effort = to_int(item.get("effort_minutes")) or 10
    ease = 10 if effort <= 3 else 5 if effort <= 10 else 0
    return round(math.log10(value) * 10 + urgency + ease, 2)


# ── 중복 제거 (URL·제목 정규화) ───────────────────────────────────────────────
def normalize_url(url: str) -> str:
    """프로토콜·www·끝 슬래시·추적 파라미터(utm_*·fbclid·gclid)를 떼고 대조용 키로."""
    s = str(url or "").strip()
    if not s:
        return ""
    try:
        p = urllib.parse.urlsplit(s)
    except ValueError:
        return s.lower().rstrip("/")
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=False)
         if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid", "igshid", "mc_cid", "mc_eid")]
    path = p.path.rstrip("/")
    key = host + path
    if q:
        key += "?" + urllib.parse.urlencode(sorted(q), doseq=True)
    return key


GENERIC_TITLE_SUFFIX = re.compile(r"(?:event|이벤트|응모전|응모|공모전|공모|신청|참여|진행)$")


def normalize_title(title: str) -> str:
    """대소문자·공백·기호를 걷어내고 소문자로 — 제목 대조용 키. 괄호 안 내용은 살린다."""
    s = unicodedata.normalize("NFKC", str(title or "")).lower()
    s = re.sub(r"[\[\]()<>《》「」『』{}]", " ", s)
    return re.sub(r"[^0-9a-z가-힣]+", "", s)


def title_keys(title: str) -> set[str]:
    """제목 정규화 키 집합 — 원형과 일반 접미사(이벤트·응모·공모 등)를 뗀 핵심형."""
    n = normalize_title(title)
    if not n:
        return set()
    core = n
    for _ in range(2):
        core = GENERIC_TITLE_SUFFIX.sub("", core)
    return {k for k in (n, core) if k}


def _title_contained(a: str, b: str) -> bool:
    """핵심 제목이 다른 제목 안에 통째로 들어 있으면 같은 이벤트로 본다(8자 이상만)."""
    if not a or not b:
        return False
    if len(a) >= 8 and a in b:
        return True
    if len(b) >= 8 and b in a:
        return True
    return False


def titles_overlap(keys_a: set[str], keys_b: set[str], norms_b: list[str] | None = None) -> bool:
    if keys_a & keys_b:
        return True
    pool = list(keys_b) + list(norms_b or [])
    for a in keys_a:
        if len(a) < 8:
            continue
        for b in pool:
            if _title_contained(a, b):
                return True
    return False


def organizer_tokens(organizer: str) -> list[str]:
    parts = re.split(r"[\s()\[\]{}·,;/|]+", str(organizer or ""))
    out = []
    for p in parts:
        n = normalize_title(p)
        if len(n) >= 3:
            out.append(n)
    return out


def _seen_recent_norms(reg: dict, today: date | None) -> list[str]:
    """최근(10일) 본 이벤트 제목 정규화 목록 — 집계 페이지(제목=경품)의 같은 주최 중복을 거른다."""
    today = today or today_kst()
    out = []
    for ev in reg.get("seen_events") or []:
        d = parse_date(ev.get("date"))
        if d is not None and (today - d).days > SEEN_ORG_WINDOW_DAYS:
            continue
        n = normalize_title(ev.get("title"))
        if n:
            out.append(n)
    return out


def build_dedupe_index(reg: dict, today: date | None = None) -> dict:
    """이미 응모·검토(seen_events)·검증 완료(items)·기존 후보에서 URL·제목 대조 키를 모은다."""
    today = today or today_kst()
    urls: set[str] = set()
    titles: set[str] = set()
    norms: list[str] = []
    for it in reg.get("items") or []:
        for k in ("official_url", "apply_url"):
            nu = normalize_url(it.get(k))
            if nu:
                urls.add(nu)
        tk = title_keys(it.get("title"))
        titles |= tk
        norms.extend(k for k in tk if len(k) >= 8)
    for ev in reg.get("seen_events") or []:
        nu = normalize_url(ev.get("url"))
        if nu:
            urls.add(nu)
        tk = title_keys(ev.get("title"))
        titles |= tk
        norms.extend(k for k in tk if len(k) >= 8)
    return {
        "urls": urls,
        "titles": titles,
        "title_norms": sorted(set(norms)),
        "seen_org_norms": _seen_recent_norms(reg, today),
    }


def duplicate_reason_against_index(cand: dict, idx: dict) -> str:
    """cand 가 이미 본 항목과 겹치면 사유('url'|'title'|'organizer'), 아니면 ''.

    · url/title: 정규화한 URL·제목(핵심형 포함·포함관계)이 겹치면 중복.
    · organizer: 최근 10일 안에 이미 응모·검토한 이벤트(seen_events) 제목 안에
      후보의 주최 기관명(3자 이상 토큰)이 들어 있으면 중복으로 본다 — 같은 기관의
      '다른 제목·다른 폼 주소'로 다시 올라온 기응모 건을 거르는 보수적 장치.
    """
    nu = normalize_url(cand.get("url"))
    if nu and nu in idx.get("urls", set()):
        return "url"
    tk = title_keys(cand.get("title"))
    if titles_overlap(tk, idx.get("titles", set()), idx.get("title_norms")):
        return "title"
    for tok in organizer_tokens(cand.get("organizer")):
        for sn in idx.get("seen_org_norms", []):
            if tok in sn:
                return "organizer"
    return ""


# ── 카테고리 분류·힌트 ───────────────────────────────────────────────────────
def classify_category(title: str, text: str = "") -> str:
    """제목(우선)·본문에서 카테고리를 고른다 — 퀴즈/후기/기프티콘/경품 등."""
    for hay in (title or "", text or ""):
        for key, rx in CATEGORY_RULES:
            if rx.search(hay):
                return key
    return "giveaway"


def risk_flags_for(category: str, text: str) -> list[str]:
    flags: list[str] = []
    if category == "sns_comment" or re.search(r"댓글|인스타그램|인스타|sns|태그|좋아요", text, re.I):
        flags.append("sns_comment")
    if re.search(r"팔로우|친구\s*추가|친구추가|채널\s*친구|구독", text):
        flags.append("follow")
    if re.search(r"앱\s*(?:로그인|설치|가입)|출석\s*체크|출석체크", text):
        flags.append("app_login")
    if category == "visit_event" or re.search(r"매장\s*방문|오프라인\s*방문|현장\s*방문", text):
        flags.append("offline_visit")
    if category in ("review_event", "trial_review"):
        flags.append("review_disclosure_required")
    if category == "trial_review":
        flags.append("trial_review")
    out: list[str] = []
    for f in flags:
        if f not in out:
            out.append(f)
    return out


def draft_hint_for(category: str, answer: str = "") -> str:
    hint = DRAFT_HINTS.get(category) or DRAFT_HINTS["giveaway"]
    ans = str(answer or "").strip()
    if ans:
        hint = hint.rstrip(".") + f". 참고 정답(집계 사이트 표기 — 공식 원문 재확인 후 제출): {ans}"
    return hint


def link_kind_for(url: str) -> str:
    host = (urllib.parse.urlsplit(str(url or "")).netloc or "").lower()
    for h in AGGREGATOR_HOSTS:
        if host == h or host.endswith("." + h):
            return "aggregator"
    return "official"


def candidate_id(url: str, title: str) -> str:
    base = normalize_url(url) or normalize_title(title)
    return "cand-" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:10]


# ── 무료 공개 목록 파서 (외부 라이브러리 없이 정규식) ──────────────────────────
def _text_of(s: str) -> str:
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", HTML.unescape(s)).strip()


def _strip_scripts(html: str) -> str:
    """<script> 안의 템플릿 문자열이 카드 목록처럼 보이는 경우를 막는다."""
    return re.sub(r"<script.*?</script>", " ", html or "", flags=re.S | re.I)


def parse_freeticket(html: str, base: str) -> list[dict]:
    html = _strip_scripts(html)
    out = []
    for blk in re.split(r'<article class="deal ', html)[1:]:
        head = blk[:2500]
        tm = re.search(r'<h3 class="benefit"><a href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S)
        if not tm:
            continue
        om = re.search(r'<p class="organizer">(.*?)<', blk, re.S)
        rm = re.search(r"<div><dt>경품</dt><dd>(.*?)</dd>", blk, re.S)
        sm = re.search(r'<p class="row-steps">(.*?)</p>', blk, re.S)
        wm = re.search(r'<div class="warn"><dt>주의</dt><dd>(.*?)</dd>', blk, re.S)
        ends = re.search(r'data-ends="([^"]*)"', head)
        winners = re.search(r'data-winners="(\d+)"', head)
        pop = re.search(r'data-pop="(\d+)"', head)
        href = HTML.unescape(tm.group(1))
        if href.startswith("/"):
            href = base + href
        out.append({
            "title": _text_of(tm.group(2)),
            "organizer": _text_of(om.group(1)) if om else "",
            "reward": _text_of(rm.group(1)) if rm else "",
            "deadline": ends.group(1) if ends else "",
            "winners": int(winners.group(1)) if winners else 0,
            "participants": int(pop.group(1)) if pop else 0,
            "no_login": None,
            "how": _text_of(sm.group(1)) if sm else "",
            "note": _text_of(wm.group(1)) if wm else "",
            "answer": "",
            "url": href,
        })
    return out


def parse_ssulbox(html: str, base: str) -> list[dict]:
    html = _strip_scripts(html)
    out = []
    for blk in re.split(r'<article class="ev-card', html)[1:]:
        tm = re.search(r'<h3 class="ev-card__title"><a href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S)
        if not tm:
            continue
        hm = re.search(r'<span class="ev-host">(.*?)</span>', blk, re.S)
        rm = re.search(r"<div><dt>경품</dt><dd>(.*?)</dd>", blk, re.S)
        pm = re.search(r"<div><dt>준비</dt><dd>(.*?)</dd>", blk, re.S)
        ends = re.search(r'data-deadline="([^"]*)"', blk)
        oneclick = re.search(r'data-oneclick="(\d)"', blk)
        winners = re.search(r'data-winners="(\d+)"', blk)
        href = HTML.unescape(tm.group(1))
        if href.startswith("/"):
            href = base + href
        out.append({
            "title": _text_of(tm.group(2)),
            "organizer": _text_of(hm.group(1)) if hm else "",
            "reward": _text_of(rm.group(1)) if rm else "",
            "deadline": ends.group(1) if ends else "",
            "winners": int(winners.group(1)) if winners else 0,
            "participants": 0,
            "no_login": True if (oneclick and oneclick.group(1) == "1") else None,
            "how": "",
            "note": _text_of(pm.group(1)) if pm else "",
            "answer": "",
            "url": href,
        })
    return out


def parse_nalmada(html: str, base: str) -> list[dict]:
    html = _strip_scripts(html)
    out = []
    for blk in re.split(r"<li>\s*<article>", html)[1:]:
        hm = re.search(r"<h2>(.*?)</h2>", blk, re.S)
        if not hm:
            continue
        meta = re.search(r'<p class="meta">(.*?)</p>', blk, re.S)
        reward = re.search(r'<p class="reward">(.*?)</p>', blk, re.S)
        tip = re.search(r'<p class="tip">(.*?)</p>', blk, re.S)
        link = re.search(r'<a href="([^"]+)"[^>]*>공식 공고</a>', blk)
        ans = re.search(r'<p class="answer"[^>]*>(.*?)</p>', blk, re.S)
        tags = " ".join(re.findall(r'<span class="[^"]*">(.*?)</span>', blk, re.S))
        meta_txt = _text_of(meta.group(1)) if meta else ""
        dm = re.search(r"마감\s*([0-9]{4}\.\s*[0-9]{1,2}\.\s*[0-9]{1,2}\.[^·]*)", meta_txt)
        deadline = ""
        if dm:
            dpart = re.search(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})", dm.group(1))
            if dpart:
                deadline = f"{int(dpart.group(1)):04d}-{int(dpart.group(2)):02d}-{int(dpart.group(3)):02d}"
        url = HTML.unescape(link.group(1)) if link else ""
        if url.startswith("/"):
            url = base + url
        reward_txt = _text_of(reward.group(1)) if reward else ""
        reward_txt = re.sub(r"^경품·시상\s*:\s*", "", reward_txt)
        out.append({
            "title": _text_of(hm.group(1)),
            "organizer": meta_txt.split("·")[0].strip() if meta_txt else "",
            "reward": reward_txt,
            "deadline": deadline,
            "winners": 0,
            "participants": 0,
            "no_login": True if "무로그인" in _text_of(tags) else None,
            "how": "",
            "note": _text_of(tip.group(1)) if tip else "",
            "answer": _text_of(ans.group(1)) if ans else "",
            "url": url,
        })
    return out


PARSERS = {"freeticket": parse_freeticket, "ssulbox": parse_ssulbox, "nalmada": parse_nalmada}


def fetch_url(url: str) -> tuple[str, str]:
    """(본문, 오류) — 예외를 던지지 않는다. 네트워크 오류면 짧은 백오프로 1회만 재시도."""
    last = ""
    for attempt in range(FETCH_ATTEMPTS):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
            with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT_S) as r:
                raw = r.read()
            for enc in ("utf-8", "cp949", "euc-kr"):
                try:
                    return raw.decode(enc), ""
                except UnicodeDecodeError:
                    continue
            return raw.decode("utf-8", "ignore"), ""
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if 400 <= e.code < 500:
                break                      # 4xx는 재시도해도 같다
        except Exception as exc:           # noqa: BLE001
            last = f"{type(exc).__name__}: {exc}"[:160]
        if attempt + 1 < FETCH_ATTEMPTS:
            time.sleep(FETCH_BACKOFF_S * (attempt + 1))
    return "", last


# ── 후보 만들기 ──────────────────────────────────────────────────────────────
def candidate_from_raw(raw: dict, source: dict, today: date) -> dict:
    title = str(raw.get("title") or "").strip()
    organizer = str(raw.get("organizer") or "").strip()
    if source["key"] == "freeticket" and organizer and organizer not in title:
        title = f"{organizer} — {title}"
    reward = str(raw.get("reward") or "").strip()
    url = str(raw.get("url") or "").strip()
    dl = parse_date(raw.get("deadline"))
    text = " ".join(x for x in (title, reward, raw.get("how") or "", raw.get("note") or "") if x)
    category = classify_category(title, " ".join(x for x in (reward, raw.get("how") or "", raw.get("note") or "") if x))
    value = parse_value_krw(reward, title)
    tier = value_tier(value)
    hint = draft_hint_for(category, raw.get("answer") or "")
    flags = risk_flags_for(category, text)
    return {
        "id": candidate_id(url, title),
        "title": title,
        "organizer": organizer,
        "category": category,
        "value_krw": value,
        "tier": tier["label"],
        "priority": tier["priority"],
        "reward": reward,
        "deadline": dl.isoformat() if dl else "",
        "url": url,
        "source": source["key"],
        "source_url": source["url"],
        "link_kind": link_kind_for(url),
        "no_login": raw.get("no_login"),
        "risk_flags": flags,
        "requires_approval": True,
        "approval_reason": "자동 발굴 후보 — 공식 원문 확인·대표님 승인 후 응모",
        "status": "discovered",
        "draft_hint": hint,
        "verification_note": "자동 발굴 후보(공식 원문 미확인) — 공식 페이지에서 조건·마감·경품 재확인 필요",
        "first_seen": today.isoformat(),
    }


def run_discovery(reg: dict, today: date, now: datetime | None = None,
                  sources: tuple | list | None = None,
                  reg_path: str | None = None, status_path: str | None = None) -> tuple[dict, dict]:
    """공개 목록 3곳을 순차 조회 → 필터·중복 제거 → 승인 대기 후보 갱신.

    · 출처가 실패하면 그 출처의 기존 후보는 그대로 보존한다(조용한 소실 없음).
    · 후보 집합이 그대로면 원장(event-opportunities.json)을 건드리지 않는다(멱등).
    · 항상 상태 파일(event-sweep-status.json)에 이번 회차 결과를 남긴다.
    """
    now = now or datetime.now(KST)
    sources = tuple(SOURCES if sources is None else sources)
    reg_path = reg_path or DATA_FILE
    status_path = status_path or STATUS_FILE

    prev_candidates = list(reg.get("candidates") or [])
    prev_ids = {c.get("id") for c in prev_candidates if isinstance(c, dict)}
    # 이전 후보의 first_seen 보존 — id/URL/제목으로 찾는다.
    prev_by_url: dict[str, dict] = {}
    prev_by_title: dict[str, dict] = {}
    for c in prev_candidates:
        if not isinstance(c, dict):
            continue
        nu = normalize_url(c.get("url"))
        if nu:
            prev_by_url.setdefault(nu, c)
        for k in title_keys(c.get("title")):
            prev_by_title.setdefault(k, c)

    idx = build_dedupe_index(reg, today)
    source_status: list[dict] = []
    counts = {"fetched": 0, "filtered": 0, "duplicates": 0, "accepted": 0, "new": 0}
    dup_examples: list[dict] = []
    filter_examples: list[dict] = []

    pool: list[dict] = []
    pool_urls: set[str] = set()
    pool_titles: set[str] = set()
    pool_norms: list[str] = []

    def try_add(cand: dict, origin: str) -> bool:
        reason = duplicate_reason_against_index(cand, idx)
        if reason:
            counts["duplicates"] += 1
            if len(dup_examples) < 20:
                dup_examples.append({"title": cand.get("title", "")[:80], "reason": reason, "source": cand.get("source", "")})
            return False
        nu = normalize_url(cand.get("url"))
        tk = title_keys(cand.get("title"))
        if (nu and nu in pool_urls) or titles_overlap(tk, pool_titles, pool_norms):
            counts["duplicates"] += 1
            if len(dup_examples) < 20:
                dup_examples.append({"title": cand.get("title", "")[:80], "reason": "url" if (nu and nu in pool_urls) else "title",
                                     "source": cand.get("source", ""), "dup_of": origin})
            return False
        pool.append(cand)
        if nu:
            pool_urls.add(nu)
        pool_titles.update(tk)
        pool_norms.extend(k for k in tk if len(k) >= 8)
        return True

    def attach_first_seen(cand: dict) -> dict:
        nu = normalize_url(cand.get("url"))
        prev = prev_by_url.get(nu) if nu else None
        if prev is None:
            for k in title_keys(cand.get("title")):
                if k in prev_by_title:
                    prev = prev_by_title[k]
                    break
        if prev and prev.get("first_seen"):
            cand["first_seen"] = prev["first_seen"]
        return cand

    for src in sources:
        body, err = fetch_url(src["url"])
        st = {"key": src["key"], "label": src["label"], "url": src["url"], "ok": bool(body), "error": err, "found": 0}
        if not body:
            source_status.append(st)
            # 실패한 출처 — 이전 후보 보존(마감 지난 것만 정리)
            for prev in prev_candidates:
                if not isinstance(prev, dict) or prev.get("source") != src["key"]:
                    continue
                dl = parse_date(prev.get("deadline"))
                if dl is not None and dl < today:
                    continue
                try_add(dict(prev), origin="prev")
            continue
        try:
            raws = PARSERS[src["key"]](body, src["base"])
        except Exception as exc:            # noqa: BLE001 — 파서가 깨져도 다른 출처는 살린다
            raws = []
            st["ok"] = False
            st["error"] = f"parser {type(exc).__name__}: {exc}"[:160]
        st["found"] = len(raws)
        source_status.append(st)
        counts["fetched"] += len(raws)
        if not raws:
            # 파싱 실패·빈 목록이면 이전 후보 보존
            for prev in prev_candidates:
                if not isinstance(prev, dict) or prev.get("source") != src["key"]:
                    continue
                dl = parse_date(prev.get("deadline"))
                if dl is not None and dl < today:
                    continue
                try_add(dict(prev), origin="prev")
            continue
        for raw in raws:
            cand = candidate_from_raw(raw, src, today)
            # ⓿ 깨진 제목(템플릿·스크립트 문자열) 제거
            if re.search(r"\+\s*esc\(|\{\{|\}\}|<script|javascript:", cand["title"]):
                counts["filtered"] += 1
                if len(filter_examples) < 20:
                    filter_examples.append({"title": cand["title"][:60], "reason": "깨진 제목(템플릿)"})
                continue
            # ① 필수값·마감
            if not cand["title"] or not cand["url"] or not cand["organizer"] or not cand["deadline"]:
                counts["filtered"] += 1
                if len(filter_examples) < 20:
                    filter_examples.append({"title": cand["title"][:60], "reason": "필수값(제목·주최·URL·마감) 누락"})
                continue
            dl = parse_date(cand["deadline"])
            if dl is None or dl < today:
                counts["filtered"] += 1
                continue
            # ② 무료·안전 필터 (유료·배송비·민감정보·허위후기·매크로·스팸)
            fr = filter_reason_for_text(cand["title"], cand["reward"], raw.get("how") or "", raw.get("note") or "")
            if fr:
                counts["filtered"] += 1
                if len(filter_examples) < 20:
                    filter_examples.append({"title": cand["title"][:60], "reason": fr})
                continue
            # ③ 경품·혜택 확인 (0원·금액 미기재도 경품/혜택 근거가 있어야 통과)
            if not benefit_confirmed(cand):
                counts["filtered"] += 1
                if len(filter_examples) < 20:
                    filter_examples.append({"title": cand["title"][:60], "reason": "경품·혜택 미확인"})
                continue
            # ④ 후보 적격성 한 번 더
            ok, reasons = qualify_candidate(cand, today, DEFAULT_MIN_VALUE_KRW)
            if not ok:
                counts["filtered"] += 1
                if len(filter_examples) < 20:
                    filter_examples.append({"title": cand["title"][:60], "reason": "; ".join(reasons)[:80]})
                continue
            attach_first_seen(cand)
            try_add(cand, origin=src["key"])

    # 정렬: 등급(고액→무료) → 마감 → 제목
    pool.sort(key=lambda c: (TIER_RANK.get(c.get("priority"), 9), c.get("deadline") or "9999-12-31", c.get("title") or ""))
    if len(pool) > MAX_CANDIDATES:
        pool = pool[:MAX_CANDIDATES]
    counts["accepted"] = len(pool)
    counts["new"] = sum(1 for c in pool if c.get("id") not in prev_ids)

    changed = json.dumps(pool, ensure_ascii=False, sort_keys=True) != json.dumps(prev_candidates, ensure_ascii=False, sort_keys=True)
    failed = [s["key"] for s in source_status if not s["ok"]]
    ok_count = sum(1 for s in source_status if s["ok"])
    status_word = "ok" if not failed else ("partial" if ok_count else "offline")

    status = {
        "schema": 1,
        "last_run_at": now.isoformat(timespec="seconds"),
        "last_run_date": today.isoformat(),
        "status": status_word,
        "sources": source_status,
        "counts": counts,
        "candidates_total": len(pool),
        "changed": changed,
        "duplicates_examples": dup_examples,
        "filtered_examples": filter_examples,
        "note": "자동 발굴 후보는 공식 원문 확인·대표님 승인 전에는 응모하지 않는다(제출·자동응모 없음).",
    }

    if changed:
        reg = dict(reg)
        reg["candidates"] = pool
        reg["discovery"] = {
            "last_changed_at": status["last_run_at"],
            "status": status_word,
            "sources": [{"key": s["key"], "label": s["label"], "url": s["url"], "ok": s["ok"], "error": s["error"], "found": s["found"]} for s in source_status],
            "counts": dict(counts),
            "note": status["note"],
        }
        reg["updated_at"] = now.isoformat(timespec="seconds")
        write_json(reg_path, reg)

    write_json(status_path, status)
    return reg, status


# ── 필터·정렬 ────────────────────────────────────────────────────────────────
def open_items(reg: dict, today: date, include_closed: bool = False) -> list[dict]:
    min_value = to_int((reg.get("policy") or {}).get("min_value_krw"))
    out = []
    for it in reg.get("items") or []:
        state = item_state(it, today)
        if not include_closed and state != "open":
            continue
        ok, _ = qualifies(it, min_value)
        if ok:
            out.append(it)
    out.sort(key=lambda it: (days_left(it, today), -priority_score(it, today)))
    return out


# ── 초안·글자수 ──────────────────────────────────────────────────────────────
def text_len(text: str) -> int:
    return len(text or "")


def draft_fields(item: dict) -> list[dict]:
    draft = item.get("draft") or {}
    return [f for f in (draft.get("fields") or []) if isinstance(f, dict)]


def draft_char_report(item: dict) -> list[dict]:
    """초안 필드별 글자수와 제한 초과 여부."""
    out = []
    for f in draft_fields(item):
        text = str(f.get("text") or "")
        limit = f.get("max_chars")
        length = text_len(text)
        out.append({
            "label": f.get("label", ""),
            "chars": length,
            "max_chars": limit,
            "ok": (limit is None) or (length <= int(limit)),
        })
    return out


def build_skeleton(item: dict) -> str:
    """창작 공모(creative_form) 항목의 초안 골격을 자동 생성한다.

    사람이 쓴 초안이 없거나 새 후보를 빨리 잡을 때, 폼 항목·글자수 제한·작성 각도를
    그대로 붙여 준다. 문장 자체는 반드시 직접 창작한다(표절 금지).
    """
    spec = item.get("form_spec") or []
    angles = item.get("angles") or []
    if not spec:
        return f"[{item.get('id')}] 폼 항목(form_spec) 정보가 없어 골격을 만들 수 없습니다."
    lines = [f"🧩 초안 골격 — {item.get('title')} ({item.get('id')})"]
    if angles:
        lines.append("작성 각도:")
        for i, a in enumerate(angles, 1):
            lines.append(f"  {i}. {a}")
    for s in spec:
        label = s.get("label") or s.get("key")
        lo = s.get("min_chars")
        hi = s.get("max_chars")
        rng = f"{lo}~{hi}자" if (lo is not None and hi is not None) else (f"최대 {hi}자" if hi else "분량 제한 없음")
        angle = angles[(len(lines)) % len(angles)] if angles else ""
        hint = f" — 각도: {angle}" if angle else ""
        lines.append(f"□ {label} ({rng}){hint}")
        lines.append("   → (여기에 직접 창작한 문장을 씁니다. 예시·타인 문구 복사 금지)")
    lines.append("확인: 글자수는 공백 포함 기준, 제출 전 --verify로 1차 확인 → 공식 폼에서 최종 확인.")
    return "\n".join(lines)


def format_draft(item: dict) -> str:
    draft = item.get("draft") or {}
    lines = [f"🎁 {item.get('title')} ({item.get('id')})"]
    lines.append(f"공식 링크: {item.get('official_url')}")
    if item.get("apply_url"):
        lines.append(f"응모 폼: {item.get('apply_url')}")
    lines.append(f"마감: {item.get('deadline')} · 발표: {item.get('announced_at') or '확인 필요'}")
    lines.append(f"경품: {item.get('value_basis')}")
    lines.append("")
    lines.append("── 맞춤 초안 ──")
    for f in draft_fields(item):
        lines.append(f"▸ {f.get('label', '')}")
        lines.append(str(f.get("text") or ""))
        if f.get("max_chars") is not None:
            n = text_len(str(f.get("text") or ""))
            mark = "OK" if n <= int(f["max_chars"]) else "초과!"
            lines.append(f"   ({n}자 / 최대 {f['max_chars']}자 · {mark})")
        lines.append("")
    if draft.get("alternatives"):
        lines.append("대안:")
        for alt in draft["alternatives"]:
            lines.append(f"  · {alt}")
        lines.append("")
    if draft.get("notes"):
        lines.append("주의·메모: " + str(draft["notes"]))
    return "\n".join(lines).rstrip()


# ── 검증 ─────────────────────────────────────────────────────────────────────
def verify_registry(reg: dict, today: date | None = None) -> list[str]:
    problems: list[str] = []
    today = today or today_kst()
    policy = reg.get("policy") or {}
    min_value = to_int(policy.get("min_value_krw"))
    if min_value < 0:
        problems.append(f"policy.min_value_krw 가 음수입니다: {min_value}")
    categories = reg.get("categories") or {}
    forbidden = set(policy.get("forbidden_risk_flags") or FORBIDDEN_FLAGS) | FORBIDDEN_FLAGS
    approval_flags = set(policy.get("approval_required") or []) | APPROVAL_FLAGS

    items = reg.get("items")
    if not isinstance(items, list) or not items:
        return ["items 배열이 비어 있습니다"]

    seen: set[str] = set()
    for i, it in enumerate(items):
        tag = it.get("id") or f"items[{i}]"
        for k in REQUIRED_ITEM_KEYS:
            if k not in it or it.get(k) in (None, "", []):
                problems.append(f"[{tag}] 필수 필드 누락: {k}")
        iid = it.get("id")
        if iid in seen:
            problems.append(f"[{tag}] id 중복")
        seen.add(iid)

        if it.get("category") not in categories:
            problems.append(f"[{tag}] 알 수 없는 category: {it.get('category')}")
        ok, reasons = qualifies(it, min_value)
        for r in reasons:
            problems.append(f"[{tag}] {r}")

        tier = value_tier(it.get("value_krw"))
        if it.get("tier") and it.get("tier") != tier["label"]:
            problems.append(f"[{tag}] tier 불일치: {it.get('tier')} != {tier['label']}")
        if it.get("priority") and it.get("priority") != tier["priority"]:
            problems.append(f"[{tag}] priority 불일치: {it.get('priority')} != {tier['priority']}")

        url = str(it.get("official_url") or "")
        if url and not re.match(r"^https?://", url):
            problems.append(f"[{tag}] official_url 형식 오류")
        st = parse_date(it.get("start_at"))
        dl = parse_date(it.get("deadline"))
        if dl is None:
            problems.append(f"[{tag}] deadline 날짜 파싱 실패: {it.get('deadline')!r}")
        if st and dl and st > dl:
            problems.append(f"[{tag}] start_at이 deadline보다 늦음")

        flags = set(it.get("risk_flags") or [])
        if flags & forbidden:
            problems.append(f"[{tag}] 금지 플래그 포함: {sorted(flags & forbidden)}")
        if flags & approval_flags and not it.get("requires_approval"):
            problems.append(f"[{tag}] 승인 필요 플래그가 있는데 requires_approval=false")
        if it.get("requires_approval") and not it.get("approval_reason"):
            problems.append(f"[{tag}] requires_approval=true인데 approval_reason 없음")

        draft = it.get("draft") or {}
        fields = draft.get("fields") or []
        if not fields:
            problems.append(f"[{tag}] draft.fields 없음")
        for f in fields:
            text = str(f.get("text") or "")
            if not text.strip():
                problems.append(f"[{tag}] 빈 초안 필드: {f.get('label')}")
                continue
            limit = f.get("max_chars")
            if limit is not None and text_len(text) > int(limit):
                problems.append(f"[{tag}] 초안 글자수 초과: {f.get('label')} {text_len(text)}자 > {limit}자")
            if "TODO" in text or "여기에" in text:
                problems.append(f"[{tag}] 초안에 자리표시자(TODO)가 남음: {f.get('label')}")
        if it.get("category") == "trial_review":
            notes = str(draft.get("notes") or "")
            if "협찬" not in notes:
                problems.append(f"[{tag}] 체험단 초안 메모에 협찬 표기 안내가 없음")
        if not str(it.get("verification_note") or "").strip():
            problems.append(f"[{tag}] verification_note 없음(검증 근거 필요)")
        if it.get("status") not in ("open_verified", "closed", "hold"):
            problems.append(f"[{tag}] status 값 확인: {it.get('status')}")

    # ── seen_events: notes.md에서 옮긴 기응모/제외 기록(비개인정보 4필드만) ──
    seen_events = reg.get("seen_events")
    if seen_events is not None:
        if not isinstance(seen_events, list):
            problems.append("seen_events 가 배열이 아닙니다")
        else:
            for i, ev in enumerate(seen_events):
                tag = f"seen_events[{i}]"
                if not isinstance(ev, dict):
                    problems.append(f"[{tag}] 객체가 아님")
                    continue
                extra = set(ev.keys()) - set(SEEN_EVENT_KEYS)
                if extra:
                    problems.append(f"[{tag}] 허용되지 않은 필드(비개인정보 4필드만): {sorted(extra)}")
                for k in ("title", "status", "date"):
                    if not str(ev.get(k) or "").strip():
                        problems.append(f"[{tag}] 필수 필드 누락: {k}")
                if ev.get("status") not in SEEN_EVENT_STATUSES:
                    problems.append(f"[{tag}] status 값 확인: {ev.get('status')}")
                if parse_date(ev.get("date")) is None:
                    problems.append(f"[{tag}] date 파싱 실패: {ev.get('date')!r}")

    # ── candidates: 자동 발굴 후보(승인 대기) ────────────────────────────────
    candidates = reg.get("candidates")
    if candidates is not None:
        if not isinstance(candidates, list):
            problems.append("candidates 가 배열이 아닙니다")
        else:
            c_urls: dict[str, str] = {}
            c_titles: dict[str, str] = {}
            c_title_norms: list[tuple[str, str]] = []
            for i, c in enumerate(candidates):
                if not isinstance(c, dict):
                    problems.append(f"candidates[{i}] 객체가 아님")
                    continue
                tag = c.get("id") or f"candidates[{i}]"
                for k in REQUIRED_CANDIDATE_KEYS:
                    if k not in c:
                        problems.append(f"[{tag}] 후보 필수 필드 누락: {k}")
                    elif k != "risk_flags" and c.get(k) in (None, "", []):
                        problems.append(f"[{tag}] 후보 필수 필드 누락: {k}")
                if c.get("category") not in categories:
                    problems.append(f"[{tag}] 알 수 없는 category: {c.get('category')}")
                if c.get("status") != "discovered":
                    problems.append(f"[{tag}] 후보 status 는 discovered 여야 함: {c.get('status')}")
                if c.get("requires_approval") is not True:
                    problems.append(f"[{tag}] 후보는 requires_approval=true 여야 함")
                tier = value_tier(c.get("value_krw"))
                if c.get("tier") != tier["label"] or c.get("priority") != tier["priority"]:
                    problems.append(f"[{tag}] 후보 tier/priority 불일치: {c.get('tier')}/{c.get('priority')} != {tier['label']}/{tier['priority']}")
                flags = set(c.get("risk_flags") or [])
                if flags & forbidden:
                    problems.append(f"[{tag}] 후보 금지 플래그 포함: {sorted(flags & forbidden)}")
                if flags & approval_flags and not c.get("requires_approval"):
                    problems.append(f"[{tag}] 후보 승인 필요 플래그인데 requires_approval=false")
                ok, reasons = qualifies(c, min_value)
                # 후보는 official_url 대신 url 을 쓴다.
                ok2, reasons2 = qualify_candidate({**c, "source_urls": [c.get("source_url")]}, today, min_value)
                for r in reasons2:
                    if r.startswith("이미 마감"):
                        continue          # 마감 지난 후보는 다음 스윕에서 정리(검증 차단 아님)
                    problems.append(f"[{tag}] {r}")
                dl = parse_date(c.get("deadline"))
                if dl is None:
                    problems.append(f"[{tag}] 후보 deadline 파싱 실패: {c.get('deadline')!r}")
                if not str(c.get("draft_hint") or "").strip():
                    problems.append(f"[{tag}] 후보 draft_hint 없음")
                nu = normalize_url(c.get("url"))
                if nu:
                    if nu in c_urls:
                        problems.append(f"[{tag}] 후보 URL 중복: {c_urls[nu]}")
                    c_urls[nu] = tag
                tk = title_keys(c.get("title"))
                for k in tk:
                    if k in c_titles and c_titles[k] != tag:
                        problems.append(f"[{tag}] 후보 제목 중복: {c_titles[k]}")
                    c_titles.setdefault(k, tag)
                for k in tk:
                    if len(k) >= 8:
                        c_title_norms.append((k, tag))
            # 후보끼리 제목 포함관계 중복
            for a, ta in c_title_norms:
                for b, tb in c_title_norms:
                    if ta != tb and a != b and _title_contained(a, b):
                        problems.append(f"[{ta}] 후보 제목 포함관계 중복: {tb}")
            # 후보 ↔ 기존 원장·기응모 목록 중복
            idx = build_dedupe_index({"items": items, "seen_events": seen_events or []}, today)
            for c in candidates:
                if not isinstance(c, dict):
                    continue
                r = duplicate_reason_against_index(c, idx)
                if r:
                    problems.append(f"[{c.get('id')}] 후보가 기존 항목과 중복({r}): {c.get('title')}")

    return problems


# ── 출력 ─────────────────────────────────────────────────────────────────────
def _won(n) -> str:
    try:
        return f"{int(n):,}원"
    except (TypeError, ValueError):
        return "확인 필요"


def markdown_row(it: dict, today: date) -> str:
    d = days_left(it, today)
    d_txt = f"D-{d}" if d > 0 else "D-DAY"
    short = str(it.get("value_short") or str(it.get("value_basis") or "").split(" — ")[0])
    how = {
        "sns_comment": "SNS 댓글",
        "app_event": "앱 응모",
        "visit_event": "매장 방문·적립",
        "creative_form": "공식 폼 창작",
        "trial_review": "실사용 체험단",
        "shopping_cart_event": "장바구니 인증",
    }.get(it.get("category"), it.get("category") or "")
    appr = "승인 후" if it.get("requires_approval") else "자동 가능"
    tier = value_tier(it.get("value_krw"))["label"]
    return f"| {d_txt} | {tier} | {it.get('title')} | {short} | {how} | {appr} |"


def render_table(items: list[dict], today: date) -> str:
    if not items:
        return "오늘 열려 있는 적격 항목이 없습니다."
    lines = [
        f"### 오늘({today.isoformat()}) 열려 있는 이벤트 {len(items)}건",
        "",
        "| 마감 | 등급 | 이벤트 | 최고 경품 | 참여 방식 | 실행 |",
        "|---|---|---|---|---|---|",
    ]
    lines += [markdown_row(it, today) for it in items]
    return "\n".join(lines)


def render_candidates_table(cands: list[dict], limit: int = 40) -> str:
    if not cands:
        return "발굴 후보가 없습니다."
    lines = [
        f"### 자동 발굴 후보(승인 대기) {len(cands)}건 — 상위 {min(limit, len(cands))}건",
        "",
        "| 등급 | 마감 | 분야 | 이벤트 | 경품 | 출처 |",
        "|---|---|---|---|---|---|",
    ]
    for c in cands[:limit]:
        lines.append(
            f"| {c.get('tier')} | {c.get('deadline')} | {c.get('category')} | {str(c.get('title') or '')[:60]} | "
            f"{str(c.get('reward') or '')[:50]} | {c.get('source')} |"
        )
    return "\n".join(lines)


def render_report(reg: dict, today: date, include_closed: bool = False) -> str:
    items = open_items(reg, today, include_closed=include_closed)
    out = [f"# 🎁 이벤트 스윕 — {today.isoformat()} (KST)", ""]
    out.append(render_table(items, today))
    out.append("")
    for n, it in enumerate(items, 1):
        d = days_left(it, today)
        out.append(f"## {n}. {it.get('title')}  ({'D-' + str(d) if d > 0 else 'D-DAY'})")
        out.append(f"- 주최: {it.get('organizer')} · 채널: {it.get('channel') or '-'} · 분류: {it.get('category')} · 등급: {value_tier(it.get('value_krw'))['label']}")
        out.append(f"- 기간: {str(it.get('start_at') or '')[:10]} ~ {str(it.get('deadline') or '')[:10]} (마감 {it.get('deadline')})")
        out.append(f"- 발표: {it.get('announced_at') or '확인 필요'}")
        out.append(f"- 경품: {it.get('value_basis')} (최고 {_won(it.get('value_krw'))}, 총 {it.get('total_winners', '?')}명)")
        out.append(f"- 대상: {it.get('eligibility')}")
        out.append("- 참여 방법:")
        for s in it.get("how_to_enter") or []:
            out.append(f"  {s}" if str(s).startswith(("1", "2", "3", "4")) else f"  · {s}")
        out.append(f"- 공식 링크: {it.get('official_url')}")
        if it.get("apply_url"):
            out.append(f"- 응모 폼: {it.get('apply_url')}")
        out.append(f"- 비용: {_won(it.get('cost_krw'))} · 예상 소요 {it.get('effort_minutes', '?')}분 · 위험 플래그: {', '.join(it.get('risk_flags') or []) or '없음'}")
        out.append(f"- 실행: {'대표님 승인 후 (' + str(it.get('approval_reason') or '') + ')' if it.get('requires_approval') else '자동 접수 가능'}")
        out.append(f"- 검증: {it.get('verified_at')} — {it.get('verification_note')}")
        out.append("")
        out.append("**맞춤 초안**")
        for f in draft_fields(it):
            out.append(f"- {f.get('label')}: {f.get('text')}")
            if f.get("max_chars") is not None:
                nchar = text_len(str(f.get("text") or ""))
                out.append(f"  - 글자수: {nchar}자 / 최대 {f['max_chars']}자 {'✅' if nchar <= int(f['max_chars']) else '❌'}")
        if (it.get("draft") or {}).get("alternatives"):
            for alt in it["draft"]["alternatives"]:
                out.append(f"- 대안: {alt}")
        if (it.get("draft") or {}).get("notes"):
            out.append(f"- 주의·메모: {it['draft']['notes']}")
        out.append("")
    cands = reg.get("candidates") or []
    if cands:
        out.append(render_candidates_table(cands))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def _print_verify(problems: list[str], reg: dict) -> int:
    n = len(reg.get("items") or [])
    m = len(reg.get("candidates") or [])
    s = len(reg.get("seen_events") or [])
    if problems:
        print(f"❌ event_sweep 검증 실패 — 문제 {len(problems)}건 (항목 {n}개 · 후보 {m}개 · 기응모/제외 {s}개)")
        for p in problems:
            print("  - " + p)
        return 1
    print(f"✅ event_sweep 검증 통과 — 검증 항목 {n}개 · 자동 발굴 후보 {m}개(승인 대기) · 기응모/제외 {s}개")
    print("   정책: 최소 0원(무료·금액미기재 포함) · 공식 URL · 참가비/배송비/민감정보/허위후기/매크로 0 · 초안 글자수 OK")
    return 0


def _append_summary(path: str | None, lines: list[str]) -> None:
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(lines).rstrip() + "\n")
    except Exception:                       # noqa: BLE001 — 요약 기록 실패가 본 작업을 막지 않는다
        pass


def _tier_distribution(cands: list[dict]) -> str:
    dist: dict[str, int] = {}
    for c in cands:
        k = c.get("tier") or value_tier(c.get("value_krw"))["label"]
        dist[k] = dist.get(k, 0) + 1
    order = [t["label"] for t in TIERS]
    return " · ".join(f"{k} {dist.get(k, 0)}" for k in order if dist.get(k, 0)) or "없음"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="🎁 경품·기프티콘·후기 이벤트 자동 발굴·검증 스윕")
    ap.add_argument("--file", default=DATA_FILE, help="원장 JSON 경로")
    ap.add_argument("--status-file", default=STATUS_FILE, help="회차 상태 JSON 경로")
    ap.add_argument("--today", default=None, help="기준일 YYYY-MM-DD (기본: 오늘 KST)")
    ap.add_argument("--sweep", action="store_true", help="발굴(공개 목록 순차 조회) → 원장 갱신 → 오늘 목록")
    ap.add_argument("--offline", action="store_true", help="네트워크 조회 없이 원장·후보만 정리")
    ap.add_argument("--candidates", action="store_true", help="자동 발굴 후보(승인 대기) 목록")
    ap.add_argument("--json", action="store_true", help="열린 항목 JSON으로 출력")
    ap.add_argument("--report", action="store_true", help="Markdown 상세 보고서")
    ap.add_argument("--top", type=int, default=None, help="상위 N건만")
    ap.add_argument("--all", action="store_true", help="마감된 항목도 포함")
    ap.add_argument("--priority", choices=["high", "medium", "normal", "low"], default=None, help="등급으로 거르기")
    ap.add_argument("--draft", metavar="ID", help="항목의 맞춤 초안 출력")
    ap.add_argument("--skeleton", metavar="ID", help="창작 공모 초안 골격 자동 생성")
    ap.add_argument("--verify", action="store_true", help="원장·후보·중복·정책·초안 검증")
    ap.add_argument("--qualify", metavar="FILE", help="후보 JSON 목록 적격성 판정")
    ap.add_argument("--summary", metavar="FILE", default=None, help="GitHub 스텝 요약(append)")
    args = ap.parse_args(argv)

    today = parse_today(args.today)
    reg = load_registry(args.file)

    if args.verify:
        return _print_verify(verify_registry(reg, today), reg)

    if args.qualify:
        with open(args.qualify, "r", encoding="utf-8") as f:
            cands = json.load(f)
        if isinstance(cands, dict):
            cands = cands.get("candidates") or cands.get("items") or []
        passed, failed = [], []
        for c in cands:
            ok, reasons = qualify_candidate(c, today, to_int((reg.get("policy") or {}).get("min_value_krw")))
            (passed if ok else failed).append((c, reasons))
        print(f"후보 {len(cands)}건 → 적격 {len(passed)} · 부적격 {len(failed)}")
        for c, _ in passed:
            print(f"  ✅ {c.get('title')} ({_won(c.get('value_krw'))})")
        for c, reasons in failed:
            print(f"  ❌ {c.get('title') or '(제목 없음)'} — {'; '.join(reasons)}")
        return 0

    by_id = {it.get("id"): it for it in reg.get("items") or []}

    if args.draft:
        it = by_id.get(args.draft)
        if not it:
            print(f"항목을 찾을 수 없습니다: {args.draft}", file=sys.stderr)
            return 2
        print(format_draft(it))
        return 0

    if args.skeleton:
        it = by_id.get(args.skeleton)
        if not it:
            print(f"항목을 찾을 수 없습니다: {args.skeleton}", file=sys.stderr)
            return 2
        print(build_skeleton(it))
        return 0

    read_only = any([args.report, args.json, args.top, args.all, args.candidates, args.priority])
    do_sweep = args.sweep or not read_only

    status = None
    if do_sweep:
        if args.offline:
            status = {"schema": 1, "last_run_at": datetime.now(KST).isoformat(timespec="seconds"),
                      "last_run_date": today.isoformat(), "status": "offline", "sources": [],
                      "counts": {"fetched": 0, "filtered": 0, "duplicates": 0, "accepted": len(reg.get("candidates") or []), "new": 0},
                      "candidates_total": len(reg.get("candidates") or []), "changed": False,
                      "note": "네트워크 조회 없이 원장·후보만 정리(--offline)."}
            try:
                write_json(args.status_file, status)
            except Exception:               # noqa: BLE001
                pass
        else:
            reg, status = run_discovery(reg, today, reg_path=args.file, status_path=args.status_file)
            if status.get("changed"):
                reg = load_registry(args.file)

    if args.candidates:
        cands = reg.get("candidates") or []
        if args.priority:
            cands = [c for c in cands if c.get("priority") == args.priority]
        print(render_candidates_table(cands))
        print()
        print(f"📍 발굴 후보 {len(cands)}건 · 등급 분포: {_tier_distribution(cands)}")
        print("   ※ 전부 승인 대기 후보(discovered) — 공식 원문 확인·대표님 승인 전에는 응모하지 않습니다.")
        return 0

    items = open_items(reg, today, include_closed=args.all)
    if args.priority:
        items = [it for it in items if value_tier(it.get("value_krw"))["priority"] == args.priority]
    if args.top:
        items = items[: args.top]

    if args.json:
        print(json.dumps({"today": today.isoformat(), "count": len(items), "items": items}, ensure_ascii=False, indent=2))
        return 0
    if args.report:
        print(render_report(reg, today, include_closed=args.all))
        return 0

    # ── 기본 출력: 발굴 요약 + 오늘 열린 목록 ────────────────────────────────
    cands = reg.get("candidates") or []
    summary_lines = [f"## 🎁 이벤트 스윕 — {today.isoformat()} (KST)", ""]
    if status is not None:
        word = {"ok": "정상", "partial": "부분", "offline": "출처 응답 없음(기존 원장 유지)"}.get(status.get("status"), status.get("status"))
        c = status.get("counts") or {}
        src_txt = " · ".join(
            f"{s.get('key')} {'OK' if s.get('ok') else '실패(' + str(s.get('error') or '')[:30] + ')'}({s.get('found', 0)})"
            for s in status.get("sources") or []
        ) or "-"
        print(f"📡 발굴 상태: {word} | 출처 {src_txt}")
        print(f"   수집 {c.get('fetched', 0)} · 필터 {c.get('filtered', 0)} · 중복 {c.get('duplicates', 0)} · 후보 {c.get('accepted', 0)} (신규 {c.get('new', 0)}) · 원장 변경 {'있음' if status.get('changed') else '없음'}")
        summary_lines.append(f"- 발굴 상태: **{word}** · 출처: {src_txt}")
        summary_lines.append(f"- 수집 {c.get('fetched', 0)} → 필터 {c.get('filtered', 0)} · 중복 {c.get('duplicates', 0)} · 후보 {c.get('accepted', 0)}(신규 {c.get('new', 0)}) · 원장 변경 {'있음' if status.get('changed') else '없음'}")

    print(f"🎁 {today.isoformat()} 열린 적격 이벤트 {len(items)}건 (최소 0원 · 무료·금액미기재 포함 · 공식 URL · 승인 필요 표시)\n")
    summary_lines.append(f"- 열린 검증 이벤트 **{len(items)}건** · 자동 발굴 후보 **{len(cands)}건**(승인 대기: {_tier_distribution(cands)})")
    if not items:
        print("오늘 열려 있는 적격 항목이 없습니다.")
    for it in items:
        d = days_left(it, today)
        d_txt = f"D-{d}" if d > 0 else "D-DAY"
        appr = "승인 후" if it.get("requires_approval") else "자동 가능"
        tier = value_tier(it.get("value_krw"))["label"]
        print(f"  [{d_txt}] [{tier}] {it.get('title')}")
        print(f"        경품: {str(it.get('value_basis') or '')[:110]}")
        print(f"        방식: {it.get('category')} · {appr} · {it.get('official_url')}")
    if cands:
        print()
        print(f"🆕 자동 발굴 후보 {len(cands)}건 (승인 대기) — {_tier_distribution(cands)}")
        for c in cands[:10]:
            print(f"  [{c.get('tier')}] {c.get('deadline')} · {c.get('category')} · {str(c.get('title') or '')[:70]} · {c.get('source')}")
        if len(cands) > 10:
            print(f"  … 나머지 {len(cands) - 10}건은 --candidates 로 확인")
        print("  ※ 후보는 공식 원문 확인·대표님 승인 전에는 응모하지 않습니다(제출·자동응모 없음).")

    _append_summary(args.summary, summary_lines)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
