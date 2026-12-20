#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""4종 분야별 전담 · 하루 예산(Field Budget) — 생산·발행의 **상한을 실행하는** 단일 기준표.

2026-12-16 대표 지시
  "캡틴(상용화)를 제외한 4종은 앞으로 전부 지금껏 컨텐츠를 모두 분야별 나눠서 배정시키고
   집중모드로간다. … 만드는 양을 적절히 조정하고 양질의 컨텐츠제작과 입점까지 성공률에 집중한다.
   하루 성공입점률 일단 10개씩 총 4군데 총합40개 달성을 우선시 목표로
   만든것을 재검토해서 100점 만점의 고퀄리티상품만을 추구하자."

왜 필요한가
  지금까지 무인 공장은 회차(10분)마다 카드 39건 + POP 3건을 찍어 하루 2,000건 넘게 쌓았다.
  대표가 원한 것은 **양이 아니라 팔리는 것**이다. 그래서 생산 단계에서 분야별 하루 상한을
  못 넘게 막고, 남은 예산이 없으면 그 회차는 **만들지 않는다**(0건). 만든 뒤 버리는 방식은
  AI 호출·크레딧을 그대로 쓰므로 금지한다.

네 분야 (캡틴 상용화는 분업에서 제외)
  · daebbang  📦 대빵 AI     — 전자책 · 명저 완역 · 고단가 문서/사업계획서/템플릿  (부크크·유페이퍼·검로드·리틀리·그로블)
  · faith     🤖 믿음 AI     — 블로그 · 웹툴 · SEO/제휴 가이드                   (영문 Blogger·티스토리·네이버)
  · nighthawk 🛰 나이트호크  — 영상 · 음원 · 숏폼/릴스/유튜브 · 쿠팡/아마존 제휴   (유튜브 4채널·인스타·틱톡·핀터레스트)
  · dawn      🌅 새벽엔진    — 글로벌 달러 상품 · 스톡 · 이모티콘 · 공모전/외주 패키지 (itch.io·어도비 스톡·POD·크몽/Fiverr)

숫자는 한 곳에만 둔다
  생산(production_bank)은 CATEGORY_COUNT 를 이 파일의 plan() 에서 받고,
  발행(platform_rate_guard)은 check(actor=...) 로 이 파일의 남은 예산을 함께 본다.
  그래서 '만들 때 상한'과 '올릴 때 상한'이 어긋나지 않는다.

사용
    python3 scripts/field_budget.py --status          # 네 분야 오늘 현황
    python3 scripts/field_budget.py --plan            # 이번 회차 생산 계획
    python3 scripts/field_budget.py --json            # data/field-budget.json 정리
    python3 scripts/field_budget.py --reset           # 오늘 예산 되돌리기(테스트용·수동)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "field-budget.json")
KST = timezone(timedelta(hours=9))

# 🏆 공모전 최우선 1순위 — data/dawn-contests.json(2026-12-16 대표 지시 #42863·#42879).
#   이 모듈이 있으면 새벽엔진의 오늘 생산 계획에서 contest 칸을 growth 보다 먼저 잡는다.
try:
    import dawn_contests as DC
except Exception:                                            # noqa: BLE001 - 파일이 없어도 예산은 돈다
    DC = None

# 🏆 공모전 집중 모드 — data/focus-mode.json (2026-12-16 대표 지시 #43238·#43256·#43281·#43292)
#   contest_only=true 이면 일반 카테고리 예산을 0으로 잠그고 4종 전부 공모전만 만든다.
try:
    import focus_mode as FM
except Exception:                                            # noqa: BLE001 - 없으면 일반 모드로 돈다
    FM = None

# 2026-12-17 대표 지시 (#46716) — "애들 제한을 걸어둬서 일을 안하네. 풀어서 무인자동화로
#   수익 낼 일거리를 더더 추가해서 시켜라".
#   로 분야당 상한이 10 → 30건이 됐다가, 2026-12-18 대표 지시(#49916·#49930)
#   "제작과 발매가 좀 동일하게 되도록해서 무료키소비를 줄여라" · "3번이 문제다 그럼 하루 찍어내는 양이 한계다"
#   로 다시 **실제 발행 가능량에 맞춘 정예 소량**으로 낮췄다.
#   근거: 하루 실제 외부 발행은 약 20~25건(Telegraph 5 · 블로그/티스토리 · 스나이퍼 게시)인데
#         생산은 분야당 100~190건씩 찍어 무료 AI 키(429)만 태우고 발행 못 한 카드는 대기열·보관함에 쌓였다.
#   조치: 분야당 하루 생산 상한 30 → 6건(총 24건/일 = 실제 발행 가능량) · quota 도 6칸에 맞게 재배분.
#   추가: 대기열(pending-publish.json)에 미발행 대기물이 BACKPRESSURE_PENDING(15)건 이상 쌓이면
#         새 생산을 멈추고 기존 대기물 정리·검수·발행에 집중한다(백프레셔, plan() 참고).
DAILY_PER_FIELD = 6         # 분야당 하루 생산 상한 — 실제 발행 가능량에 맞춘 정예 소량(2026-12-18 #49916·#49930)

# ── 네 분야 정의 ───────────────────────────────────────────────────────────
#   quota   : 오늘 만들 수 있는 카테고리별 칸(합계 = DAILY_PER_FIELD)
#   slots   : 회차마다 만들 수 있는 최대 칸(1 = 회차당 1건 · 시간당 최대 1건)
#   gap_min : 같은 분야가 연속으로 만들지 않는 최소 간격(10분 회차 × 6 = 1시간)
FIELDS: dict[str, dict] = {
    "daebbang": {
        "name": "대빵", "label": "대빵 AI", "emoji": "📦", "daily": DAILY_PER_FIELD,
        "slots": 1, "gap_min": 20,
        "lane": "전자책 · 명저 완역 · 고단가 문서/사업계획서/템플릿",
        "sites": ["부크크", "유페이퍼", "검로드", "리틀리", "그로블", "크티", "Payhip", "itch.io"],
        "quota": {"content": 2, "storefront": 2, "contest": 1, "growth": 1},
        "kpi": "유료 상품 등록(가격·구성·미리보기 완비) 6건", 
    },
    "faith": {
        "name": "믿음", "label": "믿음 AI", "emoji": "🤖", "daily": DAILY_PER_FIELD,
        "slots": 1, "gap_min": 20,
        "lane": "블로그 · 웹툴 · SEO/제휴 가이드",
        "sites": ["영문 Blogger", "티스토리", "네이버 블로그", "웹툴 허브", "Substack", "DEV.to"],
        "quota": {"content": 3, "storefront": 1, "contest": 1, "growth": 1},
        "kpi": "본문 1,500자·링크 3개 이상 공개 글 6건",
    },
    "nighthawk": {
        "name": "나이트호크", "label": "나이트호크", "emoji": "🛰", "daily": DAILY_PER_FIELD,
        "slots": 1, "gap_min": 20,
        "lane": "영상 · 음원 · 숏폼/릴스/유튜브 · 쿠팡/아마존 제휴",
        "sites": ["유튜브 4채널", "인스타 릴스", "틱톡", "핀터레스트", "페이스북", "스레드/X"],
        # 2026-12-20 번들 편중 수리: content 칸 1을 쿠팡파트너스로 넘겼다.
        #   content 를 나이트호크 몫으로 남겨 두면 production_bank 가 그 카드를 대빵 상품으로
        #   찍어(대빵 content 112건) 대빵 예산을 넘기고, 쿠팡·제휴가 뒤로 밀렸다.
        #   이제 나이트호크는 자기 레인(영상·쿠팡·제휴·공모전)만 만든다.
        "quota": {"youtube": 1, "coupang": 3, "affiliate": 1, "contest": 1},
        "kpi": "업로드 완료 영상·숏폼·제휴 게시물 6건",
    },
    "dawn": {
        "name": "새벽엔진", "label": "새벽엔진", "emoji": "🌅", "daily": DAILY_PER_FIELD,
        "slots": 1, "gap_min": 20,
        "lane": "글로벌 달러 상품 · 스톡 · 이모티콘 · 공모전/외주 패키지",
        "sites": ["itch.io", "어도비 스톡", "POD", "크몽/Fiverr", "공모전 접수처", "Gumroad", "Kickstarter"],
        # 2026-12-20 번들 편중 수리: content 칸 1을 growth(글로벌 발굴·달러 틈새·B2B)로 넘겼다.
        #   content 는 대빵·믿음 두 분야만 쓴다(CONTENT_FIELDS) — 새벽엔진은 달러 상품·발굴·공모전만.
        "quota": {"contest": 2, "growth": 3, "storefront": 1},
        "kpi": "달러 상품·출품 패키지 제출 6건", 
    },
}
FIELDS_TOTAL = DAILY_PER_FIELD * len(FIELDS)          # 분야 수 × 분야당 상한(4 × 6 = 24건/일)

# ── 백프레셔 ────────────────────────────────────────────────────────────────
#   2026-12-18 대표 지시 #49916·#49930 — "제작과 발매가 동일하게" · "하루 찍어내는 양이 한계다".
#   대기열에 아직 발행하지 못한 대기물이 이만큼 쌓이면 새 생산을 멈추고 기존 대기물 정리·검수·발행에 집중한다.
#   (무료 AI 키 429 를 태우며 못 올릴 물량을 더 찍어내는 것을 막는다)
BACKPRESSURE_PENDING = 15
PENDING_PATH = os.path.join(DATA, "pending-publish.json")
WAITING_STATUSES = ("대기", "대기(피클검수)", "승인대기", "보류")

# 카테고리 → 분야 (한 카테고리를 두 분야가 나눠 쓰는 content 는 예외로 처리한다)
CATEGORY_FIELD = {
    "content": "",             # 대빵(상품) + 믿음(블로그) 이 칸을 나눠 쓴다 — quota 로 결정
    "storefront": "daebbang",
    "brief": "faith",
    "contest": "dawn",
    "growth": "dawn",
    "youtube": "nighthawk",
    "coupang": "nighthawk",
    "affiliate": "nighthawk",
}
CONTENT_FIELDS = ("daebbang", "faith")     # content 칸을 나눠 쓰는 두 분야
# 생산 모듈(production_bank.build_production)이 실제로 채우는 카테고리만 회차 계획에 넣는다.
#   brief(오늘의 계산 브리핑)는 내부 요약이라 분야 예산·성공입점 합계에서 제외한다.
PRODUCIBLE = ("content", "storefront", "contest", "growth", "youtube", "coupang", "affiliate")

# 발행 채널 소유권 — 한 채널은 한 분야만 쓴다(같은 계정에 두 주체가 올리면 스팸 판정).
OWNER: dict[str, str] = {
    # 대빵 — 상품을 실제로 파는 스토어
    "store": "daebbang", "smartstore": "daebbang",
    # 믿음 — 글·블로그·색인
    "naver_blog": "faith", "tistory": "faith", "blogger": "faith", "medium": "faith",
    "telegraph": "faith", "devto": "faith", "hashnode": "faith", "indexnow": "faith",
    "cloudflare_pages": "faith",
    # 나이트호크 — 영상·숏폼·제휴 유입
    "youtube": "nighthawk", "youtube_happytree_music": "nighthawk", "youtube_elysian": "nighthawk",
    "youtube_maeum": "nighthawk", "instagram": "nighthawk", "tiktok": "nighthawk",
    "facebook": "nighthawk", "threads": "nighthawk", "x": "nighthawk", "sns": "nighthawk",
    "pinterest": "nighthawk",
    # 새벽엔진 — 접수·제안·운영 준비
    "contest": "dawn", "admin": "dawn", "email": "dawn",
}

# 옛 키(2026-12-15 이전 분담표·카드에 남아 있는 값) → 새 분야
LEGACY = {"night": "nighthawk", "nighthawk": "nighthawk", "dawn": "dawn", "faith": "faith",
          "daebbang": "daebbang", "대빵": "daebbang", "믿음": "faith", "새벽": "dawn",
          "나이트": "nighthawk", "나이트호크": "nighthawk", "새벽엔진": "dawn"}
# 캡틴(상용화)은 이 무인 분업에서 제외한다 — 예전 카드의 actor 표기만 남아 있을 수 있다.
RETIRED = {"captain", "캡틴"}


def now_kst() -> datetime:
    return datetime.now(KST)


def today(now: datetime | None = None) -> str:
    return (now or now_kst()).strftime("%Y-%m-%d")


def field_of(value: str | None) -> str:
    """'night'·'새벽' 같은 옛 표기까지 새 분야 키로 맞춘다. 모르면 빈 문자열."""
    s = str(value or "").strip().lower()
    if s in RETIRED:
        return ""
    return LEGACY.get(s, "")


def name_of(key: str) -> str:
    return (FIELDS.get(key) or {}).get("label") or key


def emoji_of(key: str) -> str:
    return (FIELDS.get(key) or {}).get("emoji") or ""


# ── 원장 ───────────────────────────────────────────────────────────────────
def _load(path: str | None = None) -> dict:
    path = path or OUT
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        if isinstance(doc, dict):
            return doc
    except Exception:                                        # noqa: BLE001
        pass
    return {}


def _save(doc: dict, path: str | None = None) -> dict:
    path = path or OUT
    doc["schema"] = 1
    doc["updated_at"] = now_kst().isoformat(timespec="seconds")
    doc["daily_per_field"] = DAILY_PER_FIELD
    doc["daily_total"] = FIELDS_TOTAL
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    return doc


def _blank(day: str) -> dict:
    return {
        "schema": 1, "day": day,
        "fields": {k: {"limit": DAILY_PER_FIELD, "used": 0, "by_category": {},
                       "ids": [], "last_at": ""} for k in FIELDS},
    }


def load_day(day: str | None = None) -> dict:
    """오늘 원장 — 날짜가 바뀌면 새로 시작한다(어제 숫자를 오늘로 가져오지 않는다)."""
    day = day or today()
    doc = _load(OUT)
    if doc.get("day") != day or not isinstance(doc.get("fields"), dict):
        doc = _blank(day)
    for k in FIELDS:
        doc["fields"].setdefault(k, {"limit": DAILY_PER_FIELD, "used": 0, "by_category": {},
                                     "ids": [], "last_at": ""})
        doc["fields"][k]["limit"] = DAILY_PER_FIELD
    return doc


def pending_backlog(path: str | None = None) -> dict:
    """대기열(pending-publish.json)의 '아직 발행되지 않은' 대기물 — 백프레셔 판정 근거.

    상태가 대기 · 대기(피클검수) · 승인대기 · 보류 인 항목만 센다(완료·재생성·폐기·종결 제외).
    읽기만 한다(파일을 쓰지 않는다).
    """
    try:
        with open(path or PENDING_PATH, encoding="utf-8") as f:
            q = json.load(f)
    except Exception:                                        # noqa: BLE001 - 파일이 없으면 0건
        q = {}
    by: dict[str, int] = {}
    for x in (q.get("items") or []):
        if not isinstance(x, dict):
            continue
        st = str(x.get("status") or "")
        if st in WAITING_STATUSES:
            by[st] = by.get(st, 0) + 1
    waiting = sum(by.values())
    return {"pending": waiting, "limit": BACKPRESSURE_PENDING, "by_status": by,
            "limited": waiting >= BACKPRESSURE_PENDING}


def backpressure() -> dict:
    """지금 새 생산을 멈춰야 하는가(대기물이 BACKPRESSURE_PENDING 이상)."""
    return pending_backlog()


def _minutes_since(stamp: str, now: datetime | None = None) -> float:
    try:
        at = datetime.fromisoformat(str(stamp))
    except Exception:                                        # noqa: BLE001
        return 1e9
    if at.tzinfo is None:
        at = at.replace(tzinfo=KST)
    return max(0.0, ((now or now_kst()) - at).total_seconds() / 60.0)


def remaining(field: str, doc: dict | None = None) -> int:
    """이 분야가 오늘 더 만들 수 있는 건수.

    집중 모드에서는 **공모전 카드만** 새 예산으로 센다 — 오전에 일반 카드로 10/10을 이미 썼어도
    공모전 트랙은 지금 바로 돌 수 있어야 한다(2026-12-16 지시: "당일 예산 소진으로 막혀 있던
    부분도 집중 모드에서는 바로 돌게"). 일반 카드 기록은 지우지 않고 원장에 그대로 남긴다.
    """
    doc = doc or load_day()
    rec = (doc.get("fields") or {}).get(field) or {}
    limit = int(rec.get("limit") or DAILY_PER_FIELD)
    if focus_on():
        used = int((rec.get("by_category") or {}).get("contest") or 0)
    else:
        used = int(rec.get("used") or 0)
    return max(0, limit - used)


def due(field: str, doc: dict | None = None, now: datetime | None = None) -> bool:
    """지금 이 분야가 만들 차례인가 — 남은 예산이 있고, 최소 간격이 지났는가."""
    doc = doc or load_day()
    rec = (doc.get("fields") or {}).get(field) or {}
    if remaining(field, doc) <= 0:
        return False
    gap = int((FIELDS.get(field) or {}).get("gap_min") or 0)
    return _minutes_since(rec.get("last_at") or "", now) >= gap


def _contest_info(now: datetime | None = None) -> dict:
    """🏆 공모전 1순위 현황 — 대시보드·상태판·생산 계획이 같은 숫자를 본다."""
    if DC is None:
        return {"available": False, "priority": 0, "ready_for_creation": 0, "awaiting_approval": 0}
    try:
        s = DC.summary(now)
        c = s.get("counts") or {}
        return {
            "available": True, "priority": c.get("priority", 0),
            "ready_for_creation": c.get("ready_for_creation", 0),
            "awaiting_approval": c.get("awaiting_approval", 0),
            "by_app": {r["key"]: r["assigned"] for r in (s.get("by_app") or [])},
            "top": next((r["top"] for r in (s.get("by_app") or []) if r.get("top")), None),
            "rule": "승인 대기 → 제작 순 1순위 · 승인 전 제출·발송·게시 금지",
        }
    except Exception as exc:                                 # noqa: BLE001
        return {"available": False, "priority": 0, "error": str(exc)[:120]}


def allowed_categories(field: str) -> set:
    """이 분야가 회차 계획에서 받을 수 있는 카테고리 — 번들 편중을 막는 한 겹.

    2026-12-20 수리: content 는 대빵(상품)·믿음(블로그) 두 분야만 쓴다. 나이트호크·새벽엔진이
    content 칸을 받으면 production_bank 가 그 카드를 대빵 상품으로 찍어 대빵 예산이 100건
    넘게 새고 정작 자기 레인(쿠팡·제휴·달러 틈새)은 0건이 됐다.
    """
    quota = ((FIELDS.get(field) or {}).get("quota") or {})
    cats = {c for c in quota if c in PRODUCIBLE}
    if field not in CONTENT_FIELDS:
        cats.discard("content")
    return cats


def _pick_category(field: str, doc: dict, prefer: str = "", avoid: str = "") -> str:
    """이 분야가 이번 회차에 채울 카테고리.

    prefer(예: 'contest')가 남아 있으면 그 칸을 먼저 쓴다 — 공모전 1순위가 일반 카드에
    밀리지 않게 하기 위해서다(2026-12-16 대표 지시 #42863).
    """
    rec = (doc.get("fields") or {}).get(field) or {}
    used = rec.get("by_category") or {}
    quota = ((FIELDS.get(field) or {}).get("quota") or {})
    allowed = allowed_categories(field)
    if prefer and prefer in quota and prefer in allowed:
        if int(quota[prefer]) - int(used.get(prefer) or 0) > 0:
            return prefer
    best, best_left = "", 0
    for cat, q in quota.items():
        if cat not in allowed:
            continue
        if avoid and cat == avoid:
            continue
        left = int(q) - int(used.get(cat) or 0)
        if left > best_left:
            best, best_left = cat, left
    if best_left > 0:
        return best
    # 2026-12-17 #46716 — 칸 quota 가 다 찾는데 분야 하루 예상은 남아 있을 때 멈추지 않는다.
    #   (예: 공모전을 오늘 다 만든 뒤 contest 칸이 비면, 남은 12칸이 통째로 놀았다 → 0건.)
    #   남은 예산은 가장 큰 칸에 이어 담는다. 진짜 상한은 '분야 하루 상한(DAILY_PER_FIELD)'이다.
    #   2026-12-20: 이 보충도 자기 레인(allowed) 안에서만 고른다 — content 로 새지 않게.
    spare = [(cat, int(q)) for cat, q in (FIELDS.get(field) or {}).get("quota", {}).items()
             if cat in allowed and cat != avoid]
    if not spare:
        spare = [(cat, int(q)) for cat, q in (FIELDS.get(field) or {}).get("quota", {}).items()
                 if cat in allowed]
    return max(spare, key=lambda kv: kv[1])[0] if spare else ""


def _avoid_category(field: str, prefer: str, now: datetime | None = None) -> str:
    """오늘 이미 다 만든 공모전을 같은 날 또 찍지 않는다 — contest 칸을 비켜 준다."""
    if field != "dawn" or prefer or DC is None:
        return ""
    try:
        return "" if DC.pending_production(now) else "contest"
    except Exception:                                        # noqa: BLE001
        return ""


def _prefer_category(field: str, now: datetime | None = None) -> str:
    """이 분야가 이번 회차에 먼저 채워야 할 칸.

    새벽엔진(dawn)은 data/dawn-contests.json 에 제작할 공모전이 남아 있는 동안 contest 칸을 먼저 쓴다.
    (공모전은 마감이 있어 늦으면 기회가 사라진다 — growth 카드보다 우선)
    now 를 받아 같은 기준시각의 pending_production(now) 으로 판단한다(기준시각 불일치 방지).
    """
    if field != "dawn" or DC is None:
        if focus_on():
            return "contest"                # 집중 모드에서는 4종 모두 공모전 칸을 쓴다
        return ""
    try:
        # 24시간 안에 이미 만든 공모전은 다시 찍지 않는다 — 남은 대상이 있을 때만 contest 칸을 잡는다.
        return "contest" if DC.pending_production(now) else ""
    except Exception:                                        # noqa: BLE001
        return ""


def focus_on() -> bool:
    """지금 공모전 집중 모드인가(파일이 없거나 모듈이 없으면 꺼짐)."""
    try:
        return bool(FM and FM.active())
    except Exception:                                        # noqa: BLE001
        return False


def _focus_plan(doc: dict, now: datetime | None = None) -> dict:
    """공모전 집중 모드의 이번 회차 계획 — 4종 모두 '공모전' 칸만 하나씩.

    일반 카테고리(콘텐츠·스토어·성장·유튜브·쿠팡·제휴)는 하루 예산을 0으로 두고 만들지 않는다.
    분야별 하루 상한은 그대로라서 하루 상한 전부가 공모전 카드가 된다.
    """
    doc = doc or load_day()
    bp = backpressure()
    if bp["limited"]:
        why = (f"백프레셔 — 대기열 미발행 {bp['pending']}건(≥ {bp['limit']}건): "
               "새로 만들지 않고 대기물 정리·검수·발행부터")
        return {"counts": {}, "slots": [], "fields": {k: 0 for k in FIELDS},
                "remaining": {k: remaining(k, doc) for k in FIELDS}, "skipped": {k: why for k in FIELDS},
                "total": 0, "day": doc.get("day"), "contests": _contest_info(now), "backpressure": bp,
                "focus": {"contest_only": True, "paused": list(FIELDS),
                          "rule": "백프레셔 — 대기열 정리 우선"}}
    slots, skipped, by_field = [], {}, {}
    for field in FIELDS:
        left = remaining(field, doc)
        if left <= 0:
            skipped[field] = f"오늘 공모전 {DAILY_PER_FIELD}건 달성 — 더 만들지 않는다"
            by_field[field] = 0
            continue
        if not due(field, doc, now):
            skipped[field] = f"간격 대기({int((FIELDS.get(field) or {}).get('gap_min') or 0)}분)"
            by_field[field] = 0
            continue
        slots.append({"field": field, "category": "contest"})
        by_field[field] = 1
    # 집중 모드에서는 brief 도 만들지 않는다 — 회차 산출물은 전부 공모전 카드다(합계 = 칸 수).
    counts = {"contest": len(slots)}
    return {
        "counts": counts, "slots": slots, "fields": by_field,
        "remaining": {k: remaining(k, doc) for k in FIELDS},
        "skipped": skipped, "total": sum(counts.values()), "day": doc.get("day"),
        "contests": _contest_info(now),
        "focus": {"contest_only": True, "paused": list(FIELDS),
                  "rule": "일반 카테고리 예산 0 · 4종 모두 공모전만 제작(승인 전 제출 금지)"},
    }


def plan(now: datetime | None = None, doc: dict | None = None) -> dict:
    """이번 회차 생산 계획.

    반환
      {"counts": {카테고리: 건수}, "slots": [{field, category}...], "fields": {분야: 건수},
       "remaining": {분야: 남은 칸}, "skipped": {분야: 이유}, "total": n}
    """
    doc = doc or load_day()
    if focus_on():
        return _focus_plan(doc, now)
    bp = backpressure()
    if bp["limited"]:
        why = (f"백프레셔 — 대기열 미발행 {bp['pending']}건(≥ {bp['limit']}건): "
               "새로 만들지 않고 대기물 정리·검수·발행부터")
        return {"counts": {}, "slots": [], "fields": {k: 0 for k in FIELDS},
                "remaining": {k: remaining(k, doc) for k in FIELDS}, "skipped": {k: why for k in FIELDS},
                "total": 0, "day": doc.get("day"), "contests": _contest_info(now), "backpressure": bp}
    counts: dict[str, int] = {}
    slots: list[dict] = []
    by_field: dict[str, int] = {}
    skipped: dict[str, str] = {}
    for field in FIELDS:
        n_slots = int((FIELDS[field] or {}).get("slots") or 1)
        left = remaining(field, doc)
        if left <= 0:
            skipped[field] = f"오늘 {DAILY_PER_FIELD}건 달성 — 더 만들지 않는다"
            by_field[field] = 0
            continue
        if not due(field, doc, now):
            skipped[field] = f"간격 대기({int((FIELDS[field] or {}).get('gap_min') or 0)}분)"
            by_field[field] = 0
            continue
        made = 0
        probe = json.loads(json.dumps(doc))       # 이번 회차 안에서 quota 를 미리 소진해 본다
        prefer = _prefer_category(field, now)
        avoid = _avoid_category(field, prefer, now)
        for _ in range(min(n_slots, left)):
            cat = _pick_category(field, probe, prefer=prefer, avoid=avoid)
            if not cat:
                skipped[field] = "분야 안 카테고리 quota 소진"
                break
            probe["fields"][field].setdefault("by_category", {})[cat] = \
                int((probe["fields"][field].get("by_category") or {}).get(cat) or 0) + 1
            counts[cat] = counts.get(cat, 0) + 1
            slots.append({"field": field, "category": cat})
            made += 1
        by_field[field] = made
    return {
        "counts": counts, "slots": slots, "fields": by_field,
        "remaining": {k: remaining(k, doc) for k in FIELDS},
        "skipped": skipped, "total": sum(counts.values()), "day": doc.get("day"),
        "contests": _contest_info(now), "backpressure": bp,
    }


def plan_categories(now: datetime | None = None) -> dict:
    """production_bank 가 CATEGORY_COUNT 로 쓰는 형태 — 카테고리 8칸 전부(0 포함)."""
    p = plan(now)
    return {c: int(p["counts"].get(c, 0)) for c in
            ("brief", "content", "storefront", "contest", "growth", "youtube", "coupang", "affiliate")}


def slots_for(category: str) -> dict:
    """이번 회차 그 카테고리에서 분야별로 몇 건인가(content 는 대빵·믿음이 나눠 쓴다)."""
    p = plan()
    out: dict[str, int] = {}
    for s in p["slots"]:
        if s["category"] == category:
            out[s["field"]] = out.get(s["field"], 0) + 1
    return out


def commit(items: list, now: datetime | None = None, path: str | None = None) -> dict:
    """이번 회차 실제로 만든 카드로 예산을 소진 처리한다.

    같은 id 가 다시 와더라도 '만든 시도'는 한 칸을 쓴 것으로 센다 — 그래야 같은 카드를
    계속 다시 만드는 무한 반복이 생기지 않는다(중복 자체는 대기열이 한 번만 발행하게 막는다).
    """
    doc = load_day(today(now))
    for it in (items or []):
        if not isinstance(it, dict):
            continue
        field = field_of(it.get("field")) or CATEGORY_FIELD.get(str(it.get("category") or ""), "")
        if not field:
            continue
        rec = doc["fields"].setdefault(field, {"limit": DAILY_PER_FIELD, "used": 0,
                                               "by_category": {}, "ids": [], "last_at": ""})
        iid = str(it.get("id") or "")
        if iid and iid in (rec.get("ids") or []):
            rec["dupes"] = int(rec.get("dupes") or 0) + 1
        rec["used"] = int(rec.get("used") or 0) + 1
        cat = str(it.get("category") or "")
        rec.setdefault("by_category", {})[cat] = int((rec["by_category"] or {}).get(cat) or 0) + 1
        if iid and iid not in (rec.get("ids") or []):
            rec["ids"] = (rec.get("ids") or [])[-200:] + [iid]
        rec["last_at"] = (now or now_kst()).isoformat(timespec="seconds")
    return _save(doc, path or OUT)



def rebuild(now: datetime | None = None) -> dict:
    """오늘 원장을 **실제 파일**로 다시 계산한다(지어낸 숫자·테스트 값 제거).

    data/auto-content.json 의 카드 중 made_at 이 오늘인 것만 골라 분야별로 센다.
    이 함수가 숫자의 유일한 근거다 — 손으로 고치지 않는다.
    """
    now = now or now_kst()
    day = today(now)
    try:
        with open(os.path.join(DATA, "auto-content.json"), encoding="utf-8") as f:
            cards = [x for x in (json.load(f).get("items") or []) if isinstance(x, dict)]
    except Exception:                                        # noqa: BLE001
        cards = []
    doc = _blank(day)
    seen: dict[str, set] = {}
    for it in cards:
        made = str(it.get("made_at") or "")
        if not made.startswith(day):
            continue
        field = field_of(it.get("field")) or CATEGORY_FIELD.get(str(it.get("category") or ""), "")
        if not field:
            continue
        rec = doc["fields"][field]
        iid = str(it.get("id") or "")
        bucket = seen.setdefault(field, set())
        if iid and iid in bucket:
            continue
        if iid:
            bucket.add(iid)
            rec["ids"].append(iid)
        cat = str(it.get("category") or "")
        rec["by_category"][cat] = int(rec["by_category"].get(cat) or 0) + 1
        rec["used"] += 1
        if made > str(rec.get("last_at") or ""):
            rec["last_at"] = made
    doc["rebuild"] = {"at": now.isoformat(timespec="seconds"),
                      "rule": "auto-content.json 의 오늘 카드(made_at 기준)로만 센다"}
    return _save(doc, OUT)

def summary(now: datetime | None = None) -> dict:
    """대시보드·상태판에 싣는 오늘의 4분야 현황(숫자는 원장에서만)."""
    doc = load_day(today(now))
    rows = []
    for key, spec in FIELDS.items():
        rec = doc["fields"].get(key) or {}
        used = int(rec.get("used") or 0)
        rows.append({
            "key": key, "name": spec["label"], "emoji": spec["emoji"], "lane": spec["lane"],
            "sites": spec["sites"], "kpi": spec["kpi"],
            "limit": DAILY_PER_FIELD, "used": used, "remain": max(0, DAILY_PER_FIELD - used),
            "percent": round(100 * min(used, DAILY_PER_FIELD) / DAILY_PER_FIELD),
            "by_category": rec.get("by_category") or {},
            "last_at": rec.get("last_at") or "",
        })
    return {
        "schema": 1, "day": doc.get("day"), "updated_at": now_kst().isoformat(timespec="seconds"),
        "daily_per_field": DAILY_PER_FIELD, "daily_total": FIELDS_TOTAL,
        "used_total": sum(r["used"] for r in rows),
        "rule": (f"분야당 하루 {DAILY_PER_FIELD}건 · 총 {FIELDS_TOTAL}건 상한(2026-12-18 #49916·#49930 — "
                 "실제 발행 가능량에 맞춘 제작=발매 균형). 예산이 없거나 대기열이 차면 생산하지 않고(0건), "
                 "발행도 막는다. 만든 뒤 버리는 낭비 생성 금지."),
        "backpressure": backpressure(),
        "contests": _contest_info(now),
        "fields": rows,
    }


def write_summary(now: datetime | None = None) -> dict:
    doc = load_day(today(now))
    doc["summary"] = summary(now)
    return _save(doc)


def status_text(now: datetime | None = None) -> str:
    s = summary(now)
    p = plan(now)
    lines = [f"📦 4종 분야별 전담 — {s['day']} · 분야당 {DAILY_PER_FIELD}건 / 총 {FIELDS_TOTAL}건 "
             f"(오늘 {s['used_total']}/{FIELDS_TOTAL})"]
    for r in s["fields"]:
        lines.append(f"  {r['emoji']} {r['name']:<6} {r['used']:>2}/{r['limit']}  {r['lane']}")
        if r["by_category"]:
            lines.append("       " + " · ".join(f"{k} {v}" for k, v in r["by_category"].items()))
    lines.append(f"  이번 회차 생산 계획: {p['counts'] or '없음(예산 소진·간격 대기)'} → {p['total']}건")
    ci = s.get("contests") or {}
    if ci.get("available"):
        lines.append(f"  🏆 공모전 1순위 {ci.get('priority', 0)}건 "
                     f"(승인 대기 {ci.get('awaiting_approval', 0)} · 제작 {ci.get('ready_for_creation', 0)}) "
                     "— 승인 전 제출·발송·게시 금지")
    for f, why in (p.get("skipped") or {}).items():
        lines.append(f"      · {name_of(f)}: {why}")
    bp = s.get("backpressure") or {}
    if bp.get("limited"):
        lines.append(f"  ⏸ 백프레셔 발동 — 대기열 미발행 {bp.get('pending')}건(기준 {bp.get('limit')}건): 새 생산 0건, 대기물 정리 우선")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="4종 분야별 하루 생산 예산")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--reset", action="store_true", help="오늘 예산 되돌리기(수동)")
    ap.add_argument("--rebuild", action="store_true", help="오늘 실제 카드로 원장 다시 계산")
    ap.add_argument("--contests", action="store_true", help="🏆 공모전 1순위 현황(4종별)")
    a = ap.parse_args()
    if a.contests:
        print(json.dumps(_contest_info(), ensure_ascii=False, indent=1))
        return 0
    if a.rebuild:
        doc = rebuild()
        print(json.dumps({k: v["used"] for k, v in doc["fields"].items()}, ensure_ascii=False))
        return 0
    if a.reset:
        _save(_blank(today()))
        print(f"[field] {today()} 예산을 초기화했습니다")
        return 0
    if a.plan:
        print(json.dumps(plan(), ensure_ascii=False, indent=1))
        return 0
    if a.json or not (a.status or a.plan):
        doc = write_summary()
        print(json.dumps(doc.get("summary"), ensure_ascii=False, indent=1)[:2000])
        return 0
    print(status_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
