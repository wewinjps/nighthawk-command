#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🔥 Captain 쿠팡 수익공장 V2 — ACTUAL COMMISSION 폐쇄형 학습 루프(0원 · 무결제).

대표 지시 2026-12-22 #58293 · #58309
  "생산량 ↑" 중심에서 "ACTUAL COMMISSION ↑" 중심으로 진화한다.
  상품 → 10가지 앵글 콘텐츠(A-01~A-10) → 검수 → 분산 → 허브 번호검색 → 쿠팡 클릭
  → 실제 커미션 → 승자 패턴 복제 → 다시 상품·앵글로.

무엇을 하나
  ① Revenue Score (0~100) — data/link-hub-products.json 검증 상품 18종을
     가격 메리트(할인율)·단가 경쟁력·영상성·수요 키워드·수수료 효율 5축으로 점수화·순위.
  ② 10가지 앵글 콘텐츠 원본 180개 — 18종 × 10앵글. 앵글마다 다른 훅·3줄 포인트·
     15초 5비트 스토리보드(0~1.5s 훅 / 2~5s 사용 장면 / 5~8s 문제 공감 /
     8~12s 해결 / 12~15s 번호 CTA + [광고] AI 생성 미디어 포함)·
     CTA `👆<N번>검색👆`·플랫폼 적합도·공정위 고지.
     content_id 는 직관적 `06-01`~`06-10` ({no:02d}-{angle:02d}, 1000 이상은 4자리 자동 확장),
     보조 id `P06-A01` 도 함께 제공.
  ③ 퍼널 DB (data/coupang-revenue-db.json) — content_id 별
     views·link_clicks·hub_visits·number_searches·coupang_clicks·orders·sales_krw·
     commission_krw·rating_stars·status(queued|approved|published).
     실제 확인된 값만 기록한다. 초기값 0 · 추정치 채우기 0.
  ④ --import-report <csv|json> — 쿠팡파트너스 실적 CSV/JSON 을 즉시 content_id/상품에
     귀속(앵글 미상은 상품 롤업에만 — 앵글에 억지 귀속 안 함) → ACTUAL COMMISSION ↑ 재정렬.
  ⑤ --analyze-winners — commission_krw>0 · CTR 상위 승자 패턴(앵글·훅 타입·가격대·플랫폼)을
     뽑아 data/coupang-winners.json 저장 + 유사 상품에 승자 앵글 증폭 큐잉.
     실제 데이터가 0건이면 status="cold_start" — "실제 클릭·주문 데이터 축적 대기" 정직 표기.
  ⑥ data/coupang-v2-board.json — 본사 홈피(captain-command/hq.html)가 읽는 요약 보드
     (kpi · top_products · angle_summary · winners · pipeline_10_steps · qa).

원칙
  · 0원: 유료 API 0건 · 네트워크 0건 · 공개 JSON 만 읽고 쓴다.
  · 정직: 실제 주문·커미션 숫자를 지어내지 않는다(실측 0원 유지).
  · 정책: 금지어·개인정보·고지 누락 검사 + 동일 상품 내 앵글 간 유사도(중복) 검사.
  · 렌더 한도: 실제 MP4 렌더는 Revenue Score 상위 상품 중심으로 순차 큐잉(render_queued).

사용
    python3 scripts/coupang_revenue_engine.py --build --check
    python3 scripts/coupang_revenue_engine.py --import-report /path/partners.csv
    python3 scripts/coupang_revenue_engine.py --analyze-winners
    python3 scripts/coupang_revenue_engine.py --status
    python3 scripts/coupang_revenue_engine.py --selftest        # 임시 DB · 네트워크 0 · 실DB 무변경
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"
PRODUCTS_PATH = DATA / "link-hub-products.json"
MATRIX_PATH = DATA / "fleet-mission-matrix.json"
CONTENT_PATH = DATA / "coupang-v2-content.json"
DB_PATH = DATA / "coupang-revenue-db.json"
WINNERS_PATH = DATA / "coupang-winners.json"
BOARD_PATH = DATA / "coupang-v2-board.json"

KST = timezone(timedelta(hours=9))
BUILD = "coupang-revenue-engine-v2-2026-12-22"

BRAND = "꿀팁노트"
HUB_URL = "https://wewinjps.github.io/captain-command/links/"

DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
LABELS = ["[광고]", "AI 생성 미디어 포함"]
FIXED_HASHTAGS = ["#쿠팡꿀템", "#쿠팡추천", "#살림템", "#쿠팡파트너스"]
CTA_TEMPLATE = "영상 속 제품 찾기 👇 프로필에서 👆<{n}번>검색👆"
CTA_RE = "👆<{n}번>검색👆"

# ── 10가지 앵글 (문제해결 → 실사용) ────────────────────────────────────────────
#  platforms : 플랫폼 적합도(앞이 대표 platform) · base: 렌더 우선순위 기본값
ANGLES: list[dict] = [
    {"key": "A-01", "idx": 1, "name": "문제해결형", "hook_type": "problem_solution",
     "platforms": ["tiktok", "instagram", "youtube"], "base": 90, "tag": "#문제해결"},
    {"key": "A-02", "idx": 2, "name": "전후 비교형", "hook_type": "before_after",
     "platforms": ["instagram", "tiktok", "youtube"], "base": 82, "tag": "#비교"},
    {"key": "A-03", "idx": 3, "name": "사용법형", "hook_type": "howto",
     "platforms": ["youtube", "tiktok"], "base": 78, "tag": "#꿀팁"},
    {"key": "A-04", "idx": 4, "name": "가격 메리트형", "hook_type": "price",
     "platforms": ["tiktok", "threads", "instagram"], "base": 88, "tag": "#할인"},
    {"key": "A-05", "idx": 5, "name": "숨은 기능형", "hook_type": "hidden_feature",
     "platforms": ["youtube", "instagram"], "base": 76, "tag": "#숨은기능"},
    {"key": "A-06", "idx": 6, "name": "구매 전 체크형", "hook_type": "checklist",
     "platforms": ["threads", "instagram", "blog"], "base": 74, "tag": "#구매전체크"},
    {"key": "A-07", "idx": 7, "name": "비교형", "hook_type": "compare",
     "platforms": ["blog", "instagram", "threads"], "base": 72, "tag": "#비교"},
    {"key": "A-08", "idx": 8, "name": "상황극형", "hook_type": "skit",
     "platforms": ["tiktok", "instagram"], "base": 84, "tag": "#상황극"},
    {"key": "A-09", "idx": 9, "name": "리뷰 분석형", "hook_type": "review_analysis",
     "platforms": ["blog", "youtube", "threads"], "base": 70, "tag": "#리뷰"},
    {"key": "A-10", "idx": 10, "name": "실사용형", "hook_type": "real_use",
     "platforms": ["tiktok", "instagram", "youtube"], "base": 80, "tag": "#실사용"},
]
ANGLE_BY_KEY = {a["key"]: a for a in ANGLES}
ANGLE_BY_IDX = {a["idx"]: a for a in ANGLES}

PLATFORM_LABEL = {
    "tiktok": "틱톡", "instagram": "인스타 릴스", "youtube": "유튜브 쇼츠",
    "threads": "스레드", "blog": "블로그(네이버·티스토리)",
}
RATE_GUARD_KEY = {"tiktok": "tiktok", "instagram": "instagram", "youtube": "youtube",
                  "threads": "threads", "blog": "naver_blog"}
PLATFORM_ORDER = ["tiktok", "instagram", "youtube", "threads", "blog"]

# 15초 5비트 스토리보드 표준(2026-12-22 #58309) — 광고 냄새 ↓ · 호기심 ↑
BEATS = [
    {"beat": "hook", "t": "0.0-1.5s", "role": "호기심 훅"},
    {"beat": "use_scene", "t": "2.0-5.0s", "role": "실제 사용 장면"},
    {"beat": "problem", "t": "5.0-8.0s", "role": "문제 공감"},
    {"beat": "solution", "t": "8.0-12.0s", "role": "해결되는 모습"},
    {"beat": "cta", "t": "12.0-15.0s", "role": "번호 행동 유도"},
]

# 카테고리별 사용 장면·문제 공감 문장
CATEGORY_CTX = {
    "coffee": {"scene": "아침 커피 준비", "moment": "출근 전 커피 한 잔",
               "problem": "매번 카페에서 한 잔 사 마시면 커피값이 금세 불어난다"},
    "snack": {"scene": "책상 위 간식 타임", "moment": "오후 3시 출출할 때",
              "problem": "간식을 살 때마다 단가를 안 보니 같은 돈으로 더 적게 산다"},
    "health": {"scene": "아침 영양제 챙기는 시간", "moment": "하루 한 번 영양제 먹을 때",
               "problem": "영양제는 이름만 보고 사면 1정당 가격을 모른 채 결제한다"},
    "beauty": {"scene": "샤워 후 3분 케어", "moment": "샤워 직후 보습할 때",
               "problem": "바르는 제품은 용량을 안 보고 사면 금방 바닥나 다시 사게 된다"},
    "kitchen": {"scene": "설거지 시작 전", "moment": "설거지 물 받을 때",
                "problem": "주방세제는 매번 새로 사면서 1L당 값은 본 적이 없다"},
    "office": {"scene": "책상 위 필기 순간", "moment": "회의·수업 필기할 때",
               "problem": "펜을 찾다가 시간을 보내고 정작 쓸 펜이 없을 때가 있다"},
}

CATEGORY_VIDEO = {"snack": 90, "beauty": 88, "kitchen": 82, "coffee": 80, "office": 72, "health": 65}
# 생활 필수성·카테고리 수요(0~100) — 인기 추정치의 한 축(실측 아님)
CATEGORY_DEMAND = {"kitchen": 95, "coffee": 92, "health": 88, "beauty": 85, "snack": 82, "office": 70}
# 수수료 효율 내부 가정(실제 요율 아님 — 상대 순위용 가격대·카테고리 가중치)
CATEGORY_COMMISSION_WEIGHT = {"health": 0.030, "beauty": 0.030, "coffee": 0.030,
                               "snack": 0.030, "kitchen": 0.020, "office": 0.020}
# 수요 키워드 가중치(0~10) — 상품 keywords 에서 상위 3개
DEMAND_WEIGHTS = {
    "커피": 10, "원두": 9, "스타벅스": 8, "비타민": 10, "비타민d": 9, "마그네슘": 9,
    "영양제": 8, "멀티비타민": 8, "주방세제": 10, "리필": 8, "바디로션": 9, "보습": 8,
    "히알루론": 7, "스킨케어": 7, "초콜릿": 8, "과자": 8, "초코파이": 8, "말차": 7,
    "형광펜": 7, "볼펜": 8, "멀티펜": 7, "50대": 7, "다크초콜릿": 8, "피넛버터": 7,
    "대용량": 8, "가성비": 8, "포션커피": 8, "무설탕": 8, "홀빈": 8, "핸드마일드": 7,
    "녹차": 7, "코코아": 7, "제트스트림": 8, "파이롯트": 7,
}

# 2026-12-22 #58334 "판매는 인기순으로" — 수요·인기 가중치를 최우선(30)으로
REVENUE_WEIGHTS = {"popularity": 30, "price_merit": 20, "unit_competitiveness": 20,
                   "video_ability": 15, "commission_efficiency": 15}

ESTIMATED_BASIS = ("초기 추정 인기순 — 할인율·생활 필수성·단가 경쟁력·수요 키워드 기반 추정치(실측 아님). "
                   "실제 쿠팡 클릭·주문·커미션이 쌓이면 실판매 인기순으로 자동 승격.")
ACTUAL_BASIS = "실판매 인기순 — 실제 주문·쿠팡 클릭·커미션 우선(실측), 동률 구간만 추정 인기순."

DUP_THRESHOLD = 0.55            # 동일 상품 내 앵글 간 유사도(combined) 임계값
RENDER_TOP_PRODUCTS = 6         # Revenue Score 상위 6종만 MP4 렌더 큐
RENDER_ANGLES_PER_PRODUCT = 2   # 상품당 상위 2앵글 → 12건 순차 큐

# 금지어(과장·허위·낚시) + 비체험 후기 표현 금지
BANNED_WORDS = ["최고", "최저가", "1위", "완벽", "무조건", "100%", "치료", "보장",
                "부작용", "유일", "역대급", "대박", "미친", "낚시", "떨이", "강추",
                "인생템", "필수템", "쓰레기", "공짜", "무료나눔"]
BANNED_PATTERNS = [r"써\s*봤", r"먹어\s*봤", r"사용해\s*봤", r"직접\s*써보니", r"후기\s*조작"]
PII_PATTERNS = [
    ("실명", re.compile(r"장평세|김하늘")),
    ("휴대폰", re.compile(r"01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}")),
    ("이메일", re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")),
    ("자택", re.compile(r"서대구로|위즈덤\s*\d|대구광역시\s*\S*구")),
    ("주민번호", re.compile(r"\b\d{6}\s?-?\s?\d{7}\b")),
    ("계좌", re.compile(r"349-0206-1524|7000-1858-7209")),
]
FORBIDDEN_PUBLIC = ["장평세", "010-9101", "9101-3262", "서대구로", "위즈덤",
                    "wewinjps@nate", "wewinjps@gmail", "ps._.1982"]

STATUSES = ("queued", "approved", "published")
METRIC_FIELDS = ("views", "link_clicks", "hub_visits", "number_searches",
                 "coupang_clicks", "orders", "sales_krw", "commission_krw")

# ── 2026-12-22 #58387 — Failure Hunter · Quality Gate · Revenue Attribution ──
# Revenue Attribution: 예상(expected)과 완전 분리한 실제(actual) 순수익 필드들
ATTRIBUTION_FIELDS = ("actual_clicks", "actual_orders", "actual_commission_krw",
                      "actual_refund_krw", "net_revenue_krw")

# Failure Hunter — 실패 원인 자동 분류(0건 데이터는 NO_DATA_YET 정직 표기)
FAILURE_CLASSES = ["HOOK_PROBLEM", "CTA_PRODUCT_PROBLEM", "PRICE_COMPETITIVENESS_PROBLEM",
                   "WINNER", "NO_DATA_YET"]
FAILURE_HOOK_VIEW_MIN = 100          # views < 100 → 훅 교체 대상
FAILURE_LINK_RATE_MIN = 0.03         # link_clicks / views < 3% → CTA·상품 소구 개선
FAILURE_ORDER_RATE_MIN = 0.02        # orders / coupang_clicks < 2% → 가격·할인 경쟁력 재점검
FAILURE_RULES = {
    "NO_DATA_YET": "views·link_clicks·hub_visits·coupang_clicks·orders 모두 0 — 실제 데이터 축적 대기",
    "HOOK_PROBLEM": f"views > 0 이고 views < {FAILURE_HOOK_VIEW_MIN} — 첫 1.5초 훅 교체 대상",
    "CTA_PRODUCT_PROBLEM": f"views ≥ {FAILURE_HOOK_VIEW_MIN} 인데 link_clicks/views < {int(FAILURE_LINK_RATE_MIN*100)}% (또는 link_clicks 0 · coupang_clicks 0) — CTA/상품 소구 개선",
    "PRICE_COMPETITIVENESS_PROBLEM": f"coupang_clicks > 0 인데 orders/coupang_clicks < {int(FAILURE_ORDER_RATE_MIN*100)}% — 가격·할인 경쟁력 재점검",
    "WINNER": "orders > 0 — 승자(증폭 대상)",
}

# Quality Gate — 엄격 3단 분류(+ 실주문 WINNER)
QUALITY_DISCARD_BELOW = 70
QUALITY_PUBLISH_FROM = 85
QUALITY_CLASSES = ["DISCARD", "REWORK", "PUBLISH_QUEUE", "WINNER"]


# ── 공통 유틸 ────────────────────────────────────────────────────────────────
def now_kst() -> datetime:
    return datetime.now(KST)


def iso_now() -> str:
    return now_kst().isoformat(timespec="seconds")


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                      # noqa: BLE001
        return default


def save_json(path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def josa(word: str, a: str, b: str) -> str:
    """한국어 조사 — 받침 없으면 a(를·는·가), 있으면 b(을·은·이)."""
    w = str(word or "").strip()
    if not w:
        return a
    ch = w[-1]
    if "가" <= ch <= "힣":
        jong = (ord(ch) - 0xAC00) % 28
        return a if jong == 0 else b
    if ch.isdigit():
        return b if ch in "013678" else a
    if ch.isalpha() and ch.isascii():
        return b if ch.lower() in "gmnbdkptl" and ch.lower() != "l" else a
    return a


def content_id_for(no: int, angle_idx: int) -> str:
    """직관적 id — 06-01 ~ 06-10 (1000 이상은 4자리 자동 확장: 1000-01)."""
    width = 2 if int(no) < 1000 else 4
    return f"{int(no):0{width}d}-{int(angle_idx):02d}"


def legacy_id_for(no: int, angle_idx: int) -> str:
    return f"P{int(no):02d}-A{int(angle_idx):02d}"


def content_ids_for(no: int, angle_idx: int) -> tuple[str, str]:
    return content_id_for(no, angle_idx), legacy_id_for(no, angle_idx)


def parse_content_ref(ref: str) -> tuple[int, int] | None:
    """'06-01' · 'P06-A01' · 'P6-A1' · '06_01' → (no, angle_idx)."""
    s = str(ref or "").strip().upper()
    if not s:
        return None
    m = re.match(r"^P?(\d{1,4})[-_ ]?A?(\d{1,2})$", s)
    if not m:
        return None
    no, idx = int(m.group(1)), int(m.group(2))
    if 1 <= idx <= 15:
        return no, idx
    return None


# ── Revenue Score ────────────────────────────────────────────────────────────
def _unit_parts(unit: str) -> tuple[str, int]:
    """'100g당 4,255원' → ('100g', 4255) · '1L당 5,336원' → ('1L', 5336)."""
    s = str(unit or "")
    m = re.search(r"([0-9가-힣]+)\s*당\s*([\d,]+)\s*원", s)
    if m:
        return m.group(1), int(m.group(2).replace(",", ""))
    m2 = re.search(r"([\d,]+)\s*원", s)
    return "", int(m2.group(1).replace(",", "")) if m2 else 0


def build_category_stats(products: list[dict]) -> dict:
    """카테고리 내 할인율 순위 · 같은 단가 기준(unit_key) 그룹 최저/최고 단가."""
    stats: dict = {"cat_count": {}, "disc_rank": {}, "unit_group": {}}
    for it in products:
        stats["cat_count"][it["id"]] = sum(1 for x in products if x["category"] == it["category"])
    for it in products:
        greater = sum(1 for x in products if x["category"] == it["category"]
                      and int(x.get("discount_pct") or 0) > int(it.get("discount_pct") or 0))
        stats["disc_rank"][it["id"]] = greater + 1
    groups: dict[tuple, list] = {}
    for it in products:
        uk, val = _unit_parts(it.get("unit", ""))
        it["_unit_key"], it["_unit_val"] = uk, val
        groups.setdefault((it["category"], uk), []).append((it["id"], val))
    for (cat, uk), rows in groups.items():
        vals = [v for _, v in rows if v > 0]
        lo, hi = (min(vals), max(vals)) if vals else (0, 0)
        for pid, v in rows:
            stats["unit_group"][pid] = {"key": uk, "val": v, "min": lo, "max": hi,
                                        "size": len(vals)}
    return stats


def revenue_score(it: dict, stats: dict, products: list[dict]) -> dict:
    """Revenue Score 0~100 — 가격 메리트·단가 경쟁력·영상성·수요 키워드·수수료 효율."""
    disc = int(it.get("discount_pct") or 0)
    price = int(it.get("price") or 0)
    cat = it.get("category") or ""
    kws = [str(k).lower() for k in (it.get("keywords") or [])]

    # 1) 가격 메리트 (할인율 50% → 100점)
    price_merit = clamp(disc * 2.0)

    # 2) 단가 경쟁력 — 같은 카테고리·같은 단가 기준 안에서 싸면 높음(최저 100 · 최고 30 · 단독 50)
    ug = stats["unit_group"].get(it["id"]) or {}
    if ug.get("size", 0) >= 2 and ug["max"] > ug["min"]:
        unit_comp = 100.0 - 70.0 * (ug["val"] - ug["min"]) / (ug["max"] - ug["min"])
    else:
        unit_comp = 50.0
    unit_comp = clamp(unit_comp)

    # 3) 영상성 — 카테고리 시각성 + 가격대(충동구매 구간) + 키워드 수
    video = float(CATEGORY_VIDEO.get(cat, 70))
    if 3000 <= price <= 15000:
        video += 10
    elif 15000 < price <= 25000:
        video += 4
    elif price > 25000:
        video -= 6
    video += 4 if len(kws) >= 5 else 0
    video = clamp(video)

    # 4) 수요·인기 — 수요 키워드(0~10 상위 3개) 60% + 생활 필수성(카테고리 수요) 40%
    vals = sorted([DEMAND_WEIGHTS.get(k, 4) for k in kws], reverse=True)[:3]
    demand = clamp(sum(vals) / 26.0 * 100.0)
    cat_demand = float(CATEGORY_DEMAND.get(cat, 70))
    popularity = clamp(demand * 0.6 + cat_demand * 0.4)

    # 5) 수수료 효율 — 가격 × 카테고리 가중치(내부 가정) 상대 정규화
    exp_comm = price * CATEGORY_COMMISSION_WEIGHT.get(cat, 0.02)
    max_exp = max((int(x.get("price") or 0) * CATEGORY_COMMISSION_WEIGHT.get(x.get("category") or "", 0.02)
                   for x in products), default=1) or 1
    commission = clamp(100.0 * exp_comm / max_exp)

    parts = {"popularity": round(popularity, 1), "price_merit": round(price_merit, 1),
             "unit_competitiveness": round(unit_comp, 1), "video_ability": round(video, 1),
             "commission_efficiency": round(commission, 1)}
    total = sum(parts[k] * w / 100.0 for k, w in REVENUE_WEIGHTS.items())
    return {"revenue_score": round(total, 1), "popularity_score": round(popularity, 1),
            "breakdown": parts,
            "sub": {"demand_keyword": round(demand, 1), "category_demand": cat_demand},
            "weights": dict(REVENUE_WEIGHTS),
            "basis": ("수요·인기(최우선)=수요 키워드 가중치 60%+생활 필수성 40% · 가격 메리트=할인율×2(상한 100) · "
                      "단가 경쟁력=같은 단가 기준 그룹 내 최저가 우선 · 영상성=카테고리 시각성+가격대+키워드 수 · "
                      "수수료 효율=가격×카테고리 내부 가중치(실제 요율 아님·상대 순위)")}


def angle_priority(base: int, angle_key: str, it: dict) -> float:
    """상품별 앵글 렌더 우선순위 — 앵글 기본값 + 상품 특성 보정."""
    p = float(base)
    cat = it.get("category") or ""
    disc = int(it.get("discount_pct") or 0)
    price = int(it.get("price") or 0)
    if angle_key == "A-04" and disc >= 40:
        p += 8
    if angle_key == "A-04" and price <= 10000 and disc >= 15:
        p += 4
    if angle_key == "A-04" and disc < 15:
        p -= 10
    if angle_key == "A-02" and disc >= 40:
        p += 4
    if angle_key == "A-08" and cat in ("snack", "beauty", "kitchen"):
        p += 6
    if angle_key == "A-02" and cat in ("snack", "beauty", "kitchen"):
        p += 3
    if angle_key == "A-06" and price >= 30000:
        p += 8
    if angle_key == "A-09" and price >= 30000:
        p += 6
    if angle_key == "A-01" and price >= 30000:
        p -= 3
    if angle_key == "A-03" and cat in ("health", "office"):
        p += 4
    if angle_key == "A-05" and cat in ("health", "office"):
        p += 4
    return clamp(p)


# ── 10앵글 카피 생성 (5비트 스토리보드) ──────────────────────────────────────
def _tokens(it: dict, cats: dict, stats: dict) -> dict:
    kws = list(it.get("keywords") or [])
    kw0 = kws[0] if kws else (it.get("title") or "")[:6]
    kw1 = kws[1] if len(kws) > 1 else kw0
    kw2 = kws[2] if len(kws) > 2 else kw1
    cat = it.get("category") or ""
    label = next((c.get("label", cat) for c in (cats.get("categories") or []) if c.get("key") == cat), cat)
    return {
        "n": int(it["id"]), "title": it["title"], "kw0": kw0, "kw1": kw1, "kw2": kw2,
        "unit": it.get("unit", ""), "price": f"{int(it.get('price') or 0):,}원",
        "orig": f"{int(it.get('original_price') or 0):,}원",
        "disc": int(it.get("discount_pct") or 0), "cat": cat, "cat_label": label,
        "cat_count": stats["cat_count"].get(it["id"], 1),
        "disc_rank": stats["disc_rank"].get(it["id"], 1),
        "checked_at": it.get("checked_at", ""),
        "scene": CATEGORY_CTX.get(cat, {}).get("scene", "일상 사용 장면"),
        "moment": CATEGORY_CTX.get(cat, {}).get("moment", "쓸 때마다"),
        "problem": CATEGORY_CTX.get(cat, {}).get("problem", "매번 같은 고민을 반복한다"),
    }


def _angle_copy(angle_key: str, k: dict) -> dict:
    """앵글별 서로 다른 훅·5비트·3줄 포인트. (fact 기반 · 비체험·과장 0)"""
    n, t = k["n"], k["title"]
    kw0, kw1, kw2 = k["kw0"], k["kw1"], k["kw2"]
    unit, price, orig, disc = k["unit"], k["price"], k["orig"], k["disc"]
    cat_label, cat_count, disc_rank = k["cat_label"], k["cat_count"], k["disc_rank"]
    checked_at = k["checked_at"]
    scene, moment, problem = k["scene"], k["moment"], k["problem"]

    if angle_key == "A-01":      # 문제해결형
        hook = f"이거 왜 이제 알았지? {kw0} 살 때마다 놓쳤던 단가"
        use_scene = f"{scene} — {t}, {unit} 기준으로 보는 장면"
        prob = problem
        solution = f"{t} · {unit} — 숫자 한 줄이면 비교 끝"
        points = [f"{kw0} 고를 때 기준은 단가 — {unit}",
                  f"{t} · 확인가 {price} ({disc}% 할인)",
                  f"허브 검색창에 {n}번 입력하면 바로 나오는 {kw0}"]
    elif angle_key == "A-02":    # 전후 비교형
        hook = f"알고 사는 것과 모르고 사는 것 — {kw0} 차이"
        use_scene = f"검색 전 {kw0} 아무거나 vs 검색 후 {t} {unit}"
        prob = f"단가를 모르고 사면 정가 {orig} 그대로 결제하기 쉽다"
        solution = f"{n}번 검색 후에는 확인가 {price}부터, {disc}% 할인도 함께 본다"
        points = [f"전 — 이름만 보고 결제 / 후 — {unit} 먼저 확인",
                  f"정가 {orig} → 확인가 {price} ({disc}% 할인)",
                  f"{n}번으로 바로 찾는 {t}"]
    elif angle_key == "A-03":    # 사용법형
        hook = f"3초 만에 찾는 법 — {kw0} 번호 검색 3단계"
        use_scene = f"영상 끝 번호 확인 → 프로필 링크 → 검색창에 {n} 입력"
        prob = f"링크를 찾느라 스크롤하다가 정작 {kw0} 검색을 놓치기 쉽다"
        solution = f"{n} 입력 → {t} 카드 → 쿠팡에서 보기 클릭, 끝"
        points = [f"1단계 — 프로필 링크 열고 검색창에 {n} 입력",
                  f"2단계 — {t} 카드 확인 ({unit})",
                  "3단계 — 쿠팡에서 보기로 이동"]
    elif angle_key == "A-04":    # 가격 메리트형
        hook = (f"이 가격이 진짜? {disc}% 할인 {price}" if disc >= 25
                else f"{price} — 정가 {orig}보다 낮아진 확인가")
        use_scene = "장바구니 담기 전 정가와 확인가를 나란히 놓고 보는 장면"
        prob = f"같은 {kw0} 제품이라도 정가 {orig}에 사는 것과 {disc}% 할인가로 사는 건 다르다"
        solution = f"{t} — 확인가 {price} (정가 {orig}) · {unit}"
        points = [f"정가 {orig} → 확인가 {price}",
                  f"할인율 {disc}% — {checked_at} 확인 기준",
                  f"{unit} · {t}"]
    elif angle_key == "A-05":    # 숨은 기능형
        hook = f"상품명엔 안 적힌 것 — {t} 단가 계산"
        use_scene = f"용량·수량 표기를 클로즈업으로 보여주며 {unit} 기준으로 계산하는 장면"
        prob = "용량이 커 보여도 단가를 계산해 보면 얘기가 달라진다"
        solution = f"{t}, {unit} — {kw0} 비교 기준으로 이 숫자 하나만 기억"
        points = [f"표기 용량·수량 대신 {unit} 기준으로 본다",
                  f"{t} · {kw1} · {kw2} 구성 체크",
                  f"확인가 {price} · 가격 확인일 {checked_at}"]
    elif angle_key == "A-06":    # 구매 전 체크형
        hook = f"결제 전 3초만 — {kw0} 사기 전 체크 3가지"
        use_scene = "결제 화면 앞에서 체크리스트를 하나씩 짚는 장면"
        prob = "급하게 사면 가격도 용량도 할인율도 안 보고 결제한다"
        solution = f"단가 {unit} · 할인 {disc}% · 가격 확인일 {checked_at}, 셋 다 이 카드에"
        points = [f"체크 1 — 단가 {unit} 확인",
                  f"체크 2 — {disc}% 할인, 확인가 {price}",
                  f"체크 3 — 가격 확인일 {checked_at} · 쿠팡 화면 기준"]
    elif angle_key == "A-07":    # 비교형
        hook = f"같은 {cat_label}인데 뭐가 다르지? {kw0} 비교 기준"
        use_scene = f"{cat_label} {cat_count}종을 단가와 할인율로 나란히 놓고 비교하는 장면"
        prob = "비교 기준이 없으면 눈에 띄는 것만 사게 된다"
        solution = f"{cat_label} {cat_count}종 중 할인율 {disc}%({disc_rank}번째) · {unit} · {t}"
        points = [f"비교 기준 ① 할인율 {disc}% — {cat_label} {cat_count}종 중 {disc_rank}번째",
                  f"비교 기준 ② 단가 {unit}",
                  f"비교 대상 — {t} (확인가 {price})"]
    elif angle_key == "A-08":    # 상황극형
        hook = f"\"그거 뭐야?\" \"프로필에서 {n}번 검색해 봐\" — 3초 상황극"
        use_scene = f"{scene} — 한 명은 묻고 한 명은 {t} · {n}번 검색으로 알려주는 대화"
        prob = f"\"어디서 샀어?\" 대답을 못 하면 {kw0}{josa(kw0, '는', '은')} 그냥 지나간다"
        solution = f"영상에 나온 번호 {n}번만 기억하면 대화가 바로 끝난다"
        points = [f"\"그거 뭐야?\" → \"프로필에서 {n}번 검색하면 나와\"",
                  f"{t} — {kw0} 찾을 때 바로 통하는 한 마디",
                  f"단가 {unit} · 확인가 {price}"]
    elif angle_key == "A-09":    # 리뷰 분석형
        hook = f"리뷰 보기 전 체크 — {kw0} 살 때 다들 궁금해하는 것"
        use_scene = "상세 페이지와 리뷰 화면을 가리키며 확인 포인트를 짚는 장면"
        prob = f"리뷰 수만 보고 사면 정작 {unit} 같은 숫자를 놓친다"
        solution = f"리뷰 분석 결론 — {t}, {unit} · {disc}% 할인"
        points = [f"리뷰에서 먼저 보는 건 용량 대비 값 — {unit}",
                  f"후기보다 확실한 숫자, 확인가 {price} (정가 {orig})",
                  f"{t} · 가격은 {checked_at} 기준 확인"]
    else:                        # A-10 실사용형
        hook = f"쓸 때마다 드는 생각 — {kw0} 실사용 장면"
        use_scene = f"{moment} — {t} 사용 장면"
        prob = "쓸 때마다 \"이거 얼마였지\" 싶지만 단가를 기억 못 한다"
        solution = f"{unit} · {price} · {t}, 영상에 나온 번호는 {n}번"
        points = [f"실사용 장면 — {moment}",
                  f"{t} · {unit}",
                  f"확인가 {price} · {disc}% 할인 · {n}번 검색"]

    return {"hook": hook, "hook_1s": hook,
            "beats": {"hook": hook, "use_scene": use_scene, "problem": prob,
                      "solution": solution},
            "points": points}


def _storyboard(copy: dict, n: int) -> list[dict]:
    """15초 5비트 스토리보드 — 12~15초 CTA 비트에 [광고] · AI 생성 미디어 포함 고정."""
    cta_line = CTA_TEMPLATE.format(n=n) + " [광고] AI 생성 미디어 포함"
    texts = {"hook": copy["beats"]["hook"], "use_scene": copy["beats"]["use_scene"],
             "problem": copy["beats"]["problem"], "solution": copy["beats"]["solution"],
             "cta": cta_line}
    return [{"t": b["t"], "beat": b["beat"], "role": b["role"], "text": texts[b["beat"]]}
            for b in BEATS]


def _hashtags(it: dict, angle: dict) -> list[str]:
    out: list[str] = []
    seen = set()
    for tag in list(it.get("hashtags") or []) + [angle.get("tag", "")] + FIXED_HASHTAGS:
        t = str(tag or "").strip()
        if not t:
            continue
        if not t.startswith("#"):
            t = "#" + t
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _has_actual_signal(actual_by_pid: dict | None) -> bool:
    if not actual_by_pid:
        return False
    for a in actual_by_pid.values():
        if not isinstance(a, dict):
            continue
        if int(a.get("commission_krw") or 0) > 0 or int(a.get("orders") or 0) > 0 \
                or int(a.get("coupang_clicks") or 0) > 0:
            return True
    return False


def product_popularity_order(products: list[dict], scored: dict,
                             actual_by_pid: dict | None = None) -> list[dict]:
    """인기순 정렬(2026-12-22 #58334) — 실판매(주문·클릭·커미션)가 있으면 실판매 우선,
    없으면 인기 추정치(popularity_score) 최우선 → Revenue Score → 번호."""
    active = _has_actual_signal(actual_by_pid)
    act = actual_by_pid or {}

    def key(it):
        pid = it["id"]
        a = act.get(pid) or act.get(str(pid)) or {}
        if active:
            own = (int(a.get("commission_krw") or 0) + int(a.get("orders") or 0)
                   + int(a.get("coupang_clicks") or 0))
            return (0 if own > 0 else 1, -int(a.get("commission_krw") or 0),
                    -int(a.get("orders") or 0), -int(a.get("coupang_clicks") or 0),
                    -float(scored[pid]["popularity_score"]), -float(scored[pid]["revenue_score"]), pid)
        return (-float(scored[pid]["popularity_score"]), -float(scored[pid]["revenue_score"]), pid)

    return sorted(products, key=key)


def build_contents(products_doc: dict, actual_by_pid: dict | None = None) -> tuple[list[dict], dict]:
    """18종 × 10앵글 = 180개 콘텐츠 원본 + 품질/정책/중복성 QA.

    인기순(#58334) — 렌더 큐·상품 순위는 인기 추정치 최우선, 실판매 데이터가 있으면 실판매 우선.
    """
    products = products_doc.get("items") or []
    stats = build_category_stats(products)
    cats = products_doc
    created = iso_now()
    scored = {}
    for it in products:
        scored[it["id"]] = revenue_score(it, stats, products)

    active_actual = _has_actual_signal(actual_by_pid)
    sort_basis = ACTUAL_BASIS if active_actual else ESTIMATED_BASIS
    order = product_popularity_order(products, scored, actual_by_pid)
    pop_rank = {it["id"]: i for i, it in enumerate(order, 1)}
    render_pick: dict[str, int] = {}
    rank = 0
    for it in order[:RENDER_TOP_PRODUCTS]:
        cand = sorted(ANGLES, key=lambda a: (-angle_priority(a["base"], a["key"], it), a["idx"]))
        for a in cand[:RENDER_ANGLES_PER_PRODUCT]:
            rank += 1
            cid, _alt = content_ids_for(it["id"], a["idx"])
            render_pick[cid] = rank

    contents: list[dict] = []
    for it in products:
        tok = _tokens(it, cats, stats)
        sc = scored[it["id"]]
        for a in ANGLES:
            cid, alt = content_ids_for(it["id"], a["idx"])
            copy = _angle_copy(a["key"], tok)
            board = _storyboard(copy, it["id"])
            cta = CTA_TEMPLATE.format(n=it["id"])
            tags = _hashtags(it, a)
            primary = a["platforms"][0]
            caption = (f"(AI활용) 👆<{it['id']}번>검색👆 {copy['hook']} "
                       f"[광고] AI 생성 미디어 포함 {' '.join(tags)}")
            content = {
                "content_id": cid,
                "content_alt_id": alt,
                "product_id": int(it["id"]),
                "product_code": str(it.get("code") or f"{int(it['id']):02d}"),
                "product_title": it["title"],
                "product_url": it["url"],
                "category": it.get("category"),
                "angle": a["key"],
                "angle_idx": a["idx"],
                "angle_name": a["name"],
                "hook_type": a["hook_type"],
                "hook": copy["hook"],
                "hook_1s": copy["hook_1s"],
                "points": copy["points"],
                "storyboard": board,
                "ratio": "9:16",
                "duration_s": 15,
                "cta": cta,
                "caption": caption,
                "labels": list(LABELS),
                "disclosure": DISCLOSURE,
                "hashtags": tags,
                "platform": primary,
                "platform_label": PLATFORM_LABEL.get(primary, primary),
                "platform_fit": list(a["platforms"]),
                "platform_rate_guard_key": RATE_GUARD_KEY.get(primary, primary),
                "hub_deeplink": f"{HUB_URL}?q={it['id']}&src={primary}&cid={cid}",
                "price": int(it.get("price") or 0),
                "original_price": int(it.get("original_price") or 0),
                "discount_pct": int(it.get("discount_pct") or 0),
                "unit": it.get("unit"),
                "checked_at": it.get("checked_at"),
                "revenue_score": sc["revenue_score"],
                "popularity_score": sc["popularity_score"],
                "popularity_rank": pop_rank[it["id"]],
                "popularity_sub": sc["sub"],
                "sort_basis": sort_basis,
                "revenue_breakdown": sc["breakdown"],
                "angle_priority": angle_priority(a["base"], a["key"], it),
                "render_queued": cid in render_pick,
                "render_queue_rank": render_pick.get(cid),
                "status": "queued",
                "created_at": created,
                "updated_at": created,
            }
            contents.append(content)

    # ── QA: 필수요소·고지·금지어·개인정보·중복성(동일 상품 내 앵글 간 유사도) ──
    qa = qa_check(contents)
    for c in contents:
        c["qa"] = qa["by_content"].get(c["content_id"], {"ok": False, "errors": ["QA 누락"]})
        c["quality_score"] = quality_score(c)
        c["quality_status"] = quality_status(c["quality_score"], 0)
        c["failure_class"] = "NO_DATA_YET"

    summary = {
        "schema": 1, "build": BUILD, "generated_at": created,
        "threshold": DUP_THRESHOLD,
        "passed_qa": qa["passed"], "failed_qa": qa["failed"],
        "dup_flagged": qa["dup_flagged"], "banned_hits": qa["banned_hits"],
        "pii_hits": qa["pii_hits"], "missing_disclosure": qa["missing_disclosure"],
        "max_similarity": qa["max_similarity"],
        "similarity_pairs_checked": qa["pairs_checked"],
        "sort_mode": ("actual_sales_popularity" if active_actual else "estimated_popularity"),
        "sort_basis": sort_basis,
        "quality_gate": {
            "discard_below": QUALITY_DISCARD_BELOW, "publish_from": QUALITY_PUBLISH_FROM,
            "counts": {k: sum(1 for c in contents if c["quality_status"] == k) for k in QUALITY_CLASSES},
            "avg_quality_score": round(sum(c["quality_score"] for c in contents) / len(contents), 1) if contents else 0,
        },
        "popularity_ranking": [{"popularity_rank": pop_rank[it["id"]], "product_id": it["id"],
                                "code": it.get("code"), "title": it.get("title"),
                                "popularity_score": scored[it["id"]]["popularity_score"],
                                "revenue_score": scored[it["id"]]["revenue_score"]}
                               for it in order],
    }
    return contents, summary


def _norm_sim(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]+", "", str(s or "").lower())


def _sim_tokens(s: str) -> set:
    return {t for t in re.split(r"[^0-9A-Za-z가-힣]+", str(s or "").lower()) if t}


def _sim_body(c: dict) -> str:
    """유사도 비교 대상 — 앵글 고유 본문(공통 CTA·고지·해시태그 제외)."""
    parts = [c["hook"]] + list(c["points"]) + [b["text"] for b in c["storyboard"][:4]]
    return " ".join(str(p) for p in parts)


def similarity(c1: dict, c2: dict) -> dict:
    a, b = _sim_body(c1), _sim_body(c2)
    ta, tb = _sim_tokens(a), _sim_tokens(b)
    jac = len(ta & tb) / len(ta | tb) if (ta | tb) else 0.0
    seq = SequenceMatcher(None, _norm_sim(a), _norm_sim(b)).ratio()
    return {"jaccard": round(jac, 3), "seq_ratio": round(seq, 3), "combined": round(max(jac, seq), 3)}


def qa_check(contents: list[dict]) -> dict:
    by_content: dict[str, dict] = {}
    banned_hits = pii_hits = missing_disclosure = 0
    dup_flagged = 0
    passed = 0
    # 동일 상품 내 앵글 간 유사도
    by_prod: dict[int, list[dict]] = {}
    for c in contents:
        by_prod.setdefault(int(c["product_id"]), []).append(c)
    pairs_checked = 0
    max_sim = 0.0
    for pid, group in by_prod.items():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                pairs_checked += 1
                sim = similarity(group[i], group[j])
                if sim["combined"] > max_sim:
                    max_sim = sim["combined"]
                for c in (group[i], group[j]):
                    cur = by_content.setdefault(c["content_id"], {"errors": [], "warnings": [],
                                                                    "dup_flagged": False,
                                                                    "max_similarity": 0.0,
                                                                    "similar_to": ""})
                    if sim["combined"] > cur.get("max_similarity", 0.0):
                        cur["max_similarity"] = sim["combined"]
                        cur["similar_to"] = (group[j]["content_id"] if c is group[i]
                                             else group[i]["content_id"])
                    if sim["combined"] >= DUP_THRESHOLD:
                        cur["dup_flagged"] = True
                        cur["warnings"].append(
                            f"유사도 {sim['combined']} ≥ {DUP_THRESHOLD} (상대 {group[j]['content_id'] if c is group[i] else group[i]['content_id']})")

    for c in contents:
        rec = by_content.setdefault(c["content_id"], {"errors": [], "warnings": [],
                                                        "dup_flagged": False,
                                                        "max_similarity": 0.0, "similar_to": ""})
        errors = rec["errors"]
        n = int(c["product_id"])
        # 1) 필수 요소
        if not str(c.get("hook") or "").strip():
            errors.append("hook 없음")
        if len([p for p in (c.get("points") or []) if str(p).strip()]) != 3:
            errors.append("points 는 3줄이어야 함")
        sb = c.get("storyboard") or []
        if [b.get("beat") for b in sb] != [b["beat"] for b in BEATS]:
            errors.append("스토리보드 5비트 구조 불일치")
        if len(str(c.get("hook") or "")) < 8:
            errors.append("hook 너무 짧음")
        # 2) CTA · 고지 · 라벨
        cta_tok = f"👆<{n}번>검색👆"
        if cta_tok not in str(c.get("cta") or ""):
            errors.append("CTA 에 👆<N번>검색👆 없음")
            missing_disclosure += 1
        if "[광고]" not in str(c.get("caption") or "") or "AI 생성 미디어 포함" not in str(c.get("caption") or ""):
            errors.append("캡션에 [광고] · AI 생성 미디어 포함 누락")
            missing_disclosure += 1
        if c.get("disclosure") != DISCLOSURE:
            errors.append("공정위 고지 누락")
            missing_disclosure += 1
        if "AI 생성 미디어 포함" not in str(sb[-1].get("text", "")) if sb else True:
            errors.append("CTA 비트에 AI 생성 미디어 포함 누락")
        labels = c.get("labels") or []
        if "[광고]" not in labels or "AI 생성 미디어 포함" not in labels:
            errors.append("labels 누락")
        # 3) 금지어 · 비체험 후기 표현
        hay = " ".join([str(c.get("hook") or ""), " ".join(c.get("points") or []),
                        " ".join(str(b.get("text") or "") for b in sb),
                        str(c.get("caption") or "")])
        for w in BANNED_WORDS:
            if w in hay:
                errors.append(f"금지어: {w}")
                banned_hits += 1
        for pat in BANNED_PATTERNS:
            if re.search(pat, hay):
                errors.append(f"금지 표현: {pat}")
                banned_hits += 1
        # 4) 개인정보
        for label, rx in PII_PATTERNS:
            if rx.search(hay):
                errors.append(f"개인정보 의심({label})")
                pii_hits += 1
        # 5) 중복 플래그
        if rec["dup_flagged"]:
            dup_flagged += 1
        ok = not errors
        rec["ok"] = ok
        if ok:
            passed += 1
    return {"by_content": by_content, "passed": passed, "failed": len(contents) - passed,
            "dup_flagged": dup_flagged, "banned_hits": banned_hits, "pii_hits": pii_hits,
            "missing_disclosure": missing_disclosure, "pairs_checked": pairs_checked,
            "max_similarity": round(max_sim, 3), "threshold": DUP_THRESHOLD}


# ── 퍼널 DB ─────────────────────────────────────────────────────────────────
def _zero_metrics() -> dict:
    return {"views": 0, "link_clicks": 0, "hub_visits": 0, "number_searches": 0,
            "coupang_clicks": 0, "orders": 0, "sales_krw": 0, "commission_krw": 0}


def _zero_attribution() -> dict:
    return {f: 0 for f in ATTRIBUTION_FIELDS}


def hook_quality(hook: str) -> float:
    """훅 품질(0~100) — 길이·질문·숫자·호기심 표현 기반 (결정적·외부 API 0)."""
    h = str(hook or "")
    s = 0.0
    if 12 <= len(h) <= 45:
        s += 40
    elif len(h) >= 8:
        s += 20
    if "?" in h or "？" in h:
        s += 15
    if re.search(r"\d", h):
        s += 15
    if any(w in h for w in ("이거", "왜", "진짜", "3초", "체크", "리뷰", "쓸 때마다", "그거", "만에", "비교", "차이")):
        s += 30
    return min(100.0, s)


def quality_score(content: dict) -> float:
    """Quality Gate 점수(0~100) = QA 30% + 앵글 우선순위 30% + 인기 25% + 훅 품질 15%."""
    qa = content.get("qa") or {}
    qa_pt = 100.0 if qa.get("ok") else (60.0 if not qa.get("dup_flagged") else 30.0)
    q = (0.30 * qa_pt + 0.30 * float(content.get("angle_priority") or 0)
         + 0.25 * float(content.get("popularity_score") or 0)
         + 0.15 * hook_quality(content.get("hook") or ""))
    return round(clamp(q), 1)


def quality_status(score: float, orders: int = 0) -> str:
    """엄격 3단 분류 — <70 DISCARD · 70≤q<85 REWORK · ≥85 PUBLISH_QUEUE · orders>0 WINNER."""
    if int(orders or 0) > 0:
        return "WINNER"
    if float(score or 0) < QUALITY_DISCARD_BELOW:
        return "DISCARD"
    if float(score or 0) < QUALITY_PUBLISH_FROM:
        return "REWORK"
    return "PUBLISH_QUEUE"


def failure_class_for(row: dict) -> str:
    """Failure Hunter — 실패 원인 자동 분류(데이터 0건 → NO_DATA_YET)."""
    views = int(row.get("views") or 0)
    lc = int(row.get("link_clicks") or 0)
    hv = int(row.get("hub_visits") or 0)
    cc = int(row.get("coupang_clicks") or 0)
    orders = int(row.get("orders") or 0)
    if orders > 0:
        return "WINNER"
    if views == 0 and lc == 0 and hv == 0 and cc == 0:
        return "NO_DATA_YET"
    if views > 0 and views < FAILURE_HOOK_VIEW_MIN:
        return "HOOK_PROBLEM"
    base = views if views > 0 else hv
    if lc == 0 or (base > 0 and (lc / base) < FAILURE_LINK_RATE_MIN):
        return "CTA_PRODUCT_PROBLEM"
    if cc == 0:
        return "CTA_PRODUCT_PROBLEM"
    if (orders / cc) < FAILURE_ORDER_RATE_MIN:
        return "PRICE_COMPETITIVENESS_PROBLEM"
    return "WINNER"


def build_db(products_doc: dict, contents: list[dict], existing: dict | None = None) -> dict:
    """DB 생성/병합 — 기존 실측 지표(views·orders·commission…)는 content_id 로 보존한다.

    2026-12-22 #58387 — 행마다 Failure Hunter 분류(failure_class) · Quality Gate(quality_score/
    quality_status) · Revenue Attribution(actual_clicks/actual_orders/actual_commission_krw/
    actual_refund_krw/net_revenue_krw) 을 함께 기록한다.
    """
    existing = existing if isinstance(existing, dict) else {}
    old_rows = {str(r.get("content_id")): r for r in (existing.get("contents") or [])
                if isinstance(r, dict)}
    rows: list[dict] = []
    for c in contents:
        e = old_rows.get(c["content_id"], {})
        m = {f: int(e.get(f) or 0) for f in METRIC_FIELDS}
        att = {f: int(e.get(f) or 0) for f in ATTRIBUTION_FIELDS}
        att["net_revenue_krw"] = att["actual_commission_krw"] - att["actual_refund_krw"]
        status = e.get("status") if e.get("status") in STATUSES else "queued"
        qscore = float(c.get("quality_score") if c.get("quality_score") is not None else 0)
        row = {
            "product_id": c["product_id"],
            "content_id": c["content_id"],
            "content_alt_id": c["content_alt_id"],
            "angle": c["angle"],
            "angle_name": c["angle_name"],
            "platform": c["platform"],
            "product_title": c["product_title"],
            "revenue_score": c["revenue_score"],
            "popularity_score": c.get("popularity_score", 0),
            "render_queued": bool(c.get("render_queued")),
            "render_queue_rank": c.get("render_queue_rank"),
            **m,
            "actual_clicks": att["actual_clicks"],
            "actual_orders": att["actual_orders"],
            "actual_commission_krw": att["actual_commission_krw"],
            "actual_refund_krw": att["actual_refund_krw"],
            "net_revenue_krw": att["net_revenue_krw"],
            "rating_stars": float(e.get("rating_stars") or 0),
            "quality_score": qscore,
            "status": status,
            "created_at": e.get("created_at") or c.get("created_at"),
            "updated_at": iso_now(),
            "last_report_at": e.get("last_report_at") or "",
        }
        row["failure_class"] = failure_class_for(row)
        row["quality_status"] = quality_status(qscore, row["orders"])
        rows.append(row)

    # 상품 롤업(앵글 미상 리포트 — 앵글에 억지 귀속하지 않는다)
    rollups: dict[str, dict] = {}
    old_roll = existing.get("product_rollups") if isinstance(existing.get("product_rollups"), dict) else {}
    for it in (products_doc.get("items") or []):
        key = str(it["id"])
        prev = old_roll.get(key) or {}
        att = {f: int(prev.get(f) or 0) for f in ATTRIBUTION_FIELDS}
        att["net_revenue_krw"] = att["actual_commission_krw"] - att["actual_refund_krw"]
        rollups[key] = {**{f: int(prev.get(f) or 0) for f in METRIC_FIELDS},
                        **att,
                        "rating_stars": float(prev.get("rating_stars") or 0),
                        "last_report_at": prev.get("last_report_at") or ""}

    db = {
        "schema": 1,
        "build": BUILD,
        "brand": BRAND,
        "hub_url": HUB_URL,
        "updated_at": iso_now(),
        "actual_only": True,
        "notice": ("실제 확인된 주문·커미션만 기록한다. 추정치를 채우지 않는다. "
                   "쿠팡파트너스 실적 CSV/JSON 을 --import-report 로 넣으면 즉시 귀속된다."),
        "revenue_attribution_note": ("expected(예상)와 분리된 실제(actual) 순수익 — "
                                     "net_revenue_krw = actual_commission_krw − actual_refund_krw"),
        "counts": {"products": len(products_doc.get("items") or []), "contents": len(rows)},
        "currency": "KRW",
        "contents": rows,
        "product_rollups": rollups,
        "imports": list(existing.get("imports") or [])[-50:],
        "unmatched_reports": list(existing.get("unmatched_reports") or [])[-50:],
    }
    db["totals"] = compute_totals(db)
    return db


def compute_totals(db: dict) -> dict:
    totals = {**_zero_metrics(), **_zero_attribution()}
    for r in (db.get("contents") or []):
        for f in METRIC_FIELDS + ATTRIBUTION_FIELDS:
            totals[f] += int(r.get(f) or 0)
    for r in (db.get("product_rollups") or {}).values():
        if isinstance(r, dict):
            for f in METRIC_FIELDS + ATTRIBUTION_FIELDS:
                totals[f] += int(r.get(f) or 0)
    totals["net_revenue_krw"] = totals["actual_commission_krw"] - totals["actual_refund_krw"]
    return totals


def product_totals(db: dict) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for r in (db.get("contents") or []):
        pid = int(r.get("product_id") or 0)
        row = out.setdefault(pid, {**{f: 0 for f in METRIC_FIELDS + ATTRIBUTION_FIELDS},
                                    "rating_stars": 0.0})
        for f in METRIC_FIELDS + ATTRIBUTION_FIELDS:
            row[f] += int(r.get(f) or 0)
    for k, v in (db.get("product_rollups") or {}).items():
        if not isinstance(v, dict):
            continue
        try:
            pid = int(k)
        except Exception:                                  # noqa: BLE001
            continue
        row = out.setdefault(pid, {**{f: 0 for f in METRIC_FIELDS + ATTRIBUTION_FIELDS},
                                    "rating_stars": 0.0})
        for f in METRIC_FIELDS + ATTRIBUTION_FIELDS:
            row[f] += int(v.get(f) or 0)
    return out


# ── 쿠팡파트너스 실적 임포트 ─────────────────────────────────────────────────
_HEADER_ALIASES = {
    "date": ["일자", "날짜", "기준일", "기준날짜", "date", "day"],
    "product_id": ["상품id", "상품아이디", "productid", "pid", "허브번호", "번호"],
    "product_name": ["상품명", "상품", "productname", "product", "상품제목"],
    "content_id": ["contentid", "cid", "콘텐츠id", "콘텐츠", "앵글id", "앵글코드"],
    "angle": ["angle", "앵글"],
    "platform": ["platform", "플랫폼", "채널", "source", "src"],
    "views": ["노출수", "노출", "조회수", "뷰", "views", "impressions"],
    "link_clicks": ["링크클릭수", "링크클릭", "linkclicks"],
    "hub_visits": ["허브방문수", "허브방문", "hubvisits"],
    "number_searches": ["번호검색수", "번호검색", "numbersearches"],
    "coupang_clicks": ["클릭수", "클릭", "coupangclicks", "clicks"],
    "orders": ["주문수", "주문건수", "구매수", "구매건수", "orders", "주문"],
    "sales_krw": ["구매금액", "구매금액원", "매출", "매출액", "saleskrw", "sales"],
    "commission_krw": ["수수료", "수수료원", "커미션", "커미션원", "commissionkrw", "commission",
                       "예상수수료", "확정수수료"],
    "refund_krw": ["환불", "환불금액", "환불금액원", "환불수수료", "환불수수료원", "취소수수료",
                   "취소금액", "반품금액", "refund", "refundkrw", "refundcommission", "차감수수료"],
    "row_status": ["상태", "구분", "유형", "구분명", "type", "status"],
    "rating_stars": ["별점", "평점", "ratingstars", "rating"],
}
_HEADER_LOOKUP: dict[str, str] = {}
for _field, _aliases in _HEADER_ALIASES.items():
    for _a in _aliases:
        _HEADER_LOOKUP[_a] = _field


def _norm_header(h: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", str(h or "").lower())


def _to_int(v) -> int:
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        return int(round(float(v)))
    s = str(v).strip().replace(",", "").replace("원", "").replace(" ", "")
    if not s:
        return 0
    try:
        return int(round(float(s)))
    except Exception:                                      # noqa: BLE001
        return 0


def _to_float(v) -> float:
    if v is None:
        return 0.0
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except Exception:                                      # noqa: BLE001
        return 0.0


def _read_text_any(path) -> str:
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp949", "euc-kr", "utf-8"):
        try:
            return raw.decode(enc)
        except Exception:                                  # noqa: BLE001
            continue
    return raw.decode("utf-8", errors="replace")


def load_report_rows(path) -> tuple[list[dict], str]:
    """CSV/JSON 실적 파일 → 정규화된 행 리스트. 헤더 별칭(한/영) 자동 매핑."""
    p = Path(path)
    text = _read_text_any(p)
    if p.suffix.lower() == ".json" or text.lstrip()[:1] in ("{", "["):
        doc = json.loads(text)
        raw_rows = None
        if isinstance(doc, list):
            raw_rows = doc
        elif isinstance(doc, dict):
            for k in ("rows", "items", "data", "report", "records"):
                if isinstance(doc.get(k), list):
                    raw_rows = doc[k]
                    break
            if raw_rows is None:
                # {content_id: {...}} 형태
                raw_rows = []
                for k, v in doc.items():
                    if isinstance(v, dict):
                        raw_rows.append({**v, "content_id": v.get("content_id", k)})
        raw_rows = raw_rows or []
        fmt = "json"
    else:
        sample = text[:2000]
        delim = ","
        try:
            delim = csv.Sniffer().sniff(sample, delimiters=",\t;").delimiter
        except Exception:                                  # noqa: BLE001
            for d in ("\t", ",", ";"):
                if sample.count(d) > sample.count(delim):
                    delim = d
        raw_rows = list(csv.DictReader(io.StringIO(text), delimiter=delim))
        fmt = "csv"

    rows: list[dict] = []
    for r in raw_rows:
        if not isinstance(r, dict):
            continue
        canon: dict = {}
        for k, v in r.items():
            f = _HEADER_LOOKUP.get(_norm_header(k))
            if f:
                canon[f] = v
        if not canon:
            continue
        rows.append(canon)
    return rows, fmt


def _match_product_by_name(name: str, products: list[dict]) -> int | None:
    nn = re.sub(r"\s+", "", str(name or "").lower())
    if not nn:
        return None
    best, best_score = None, 0.0
    for it in products:
        title_n = re.sub(r"\s+", "", str(it.get("title") or "").lower())
        full_n = re.sub(r"\s+", "", str(it.get("full_title") or "").lower())
        if title_n and (title_n in nn or nn in full_n):
            score = 1.0
        else:
            toks = [t for t in re.split(r"[\s/·,]+", str(it.get("title") or "")) if len(t) >= 2]
            if not toks:
                continue
            score = sum(1 for t in toks if t.lower() in nn) / len(toks)
            kws = [str(k) for k in (it.get("keywords") or [])]
            if score < 0.5 and sum(1 for k in kws if k and k.lower() in nn) >= 3:
                score = 0.5
        if score > best_score:
            best, best_score = it["id"], score
    return best if best_score >= 0.5 else None


def resolve_report_row(row: dict, products: list[dict], valid_ids: set[str]) -> dict:
    """행 하나를 content_id 또는 상품 롤업으로 귀속. (귀속 안 되면 unmatched)"""
    products = list(products)
    by_no = {int(p["id"]): p for p in products}
    cid_raw = str(row.get("content_id") or "").strip()
    angle_raw = str(row.get("angle") or "").strip()
    prod_no = None
    angle_idx = None

    if cid_raw:
        ref = parse_content_ref(cid_raw)
        if ref:
            cno, aidx = ref
            if content_id_for(cno, aidx) in valid_ids:
                return {"kind": "content", "content_id": content_id_for(cno, aidx),
                        "product_id": cno}
        # cid 가 상품 번호뿐일 수도 있다
        if cid_raw.isdigit() and int(cid_raw) in by_no:
            prod_no = int(cid_raw)

    if angle_raw:
        m = re.search(r"(\d{1,2})", angle_raw)
        if m and 1 <= int(m.group(1)) <= 15:
            angle_idx = int(m.group(1))

    pid_raw = row.get("product_id")
    if pid_raw is not None and str(pid_raw).strip() != "":
        try:
            v = int(float(str(pid_raw).replace(",", "").strip()))
        except Exception:                                  # noqa: BLE001
            v = None
        if v is not None and v in by_no:
            prod_no = v
    if prod_no is None:
        prod_no = _match_product_by_name(row.get("product_name"), products)

    if prod_no is None:
        return {"kind": "unmatched", "reason": "상품 매칭 실패"}
    if angle_idx is not None and content_id_for(prod_no, angle_idx) in valid_ids:
        return {"kind": "content", "content_id": content_id_for(prod_no, angle_idx),
                "product_id": prod_no}
    return {"kind": "product_rollup", "product_id": prod_no}


def apply_report_rows(db: dict, rows: list[dict], products_doc: dict,
                      source_label: str, fmt: str = "csv") -> dict:
    """실적 행을 DB에 귀속·합산 (실측만 · 추정 0)."""
    products = products_doc.get("items") or []
    by_cid = {r["content_id"]: r for r in db["contents"]}
    valid_ids = set(by_cid.keys())
    now = iso_now()
    log = {"at": now, "file": str(source_label)[:200], "format": fmt, "rows": len(rows),
           "matched_contents": 0, "matched_products_only": 0, "unmatched": 0,
           "orders": 0, "commission_krw": 0, "sales_krw": 0, "coupang_clicks": 0,
           "refunds": 0, "refund_krw": 0,
           "actual_clicks": 0, "actual_orders": 0, "actual_commission_krw": 0,
           "actual_refund_krw": 0, "net_revenue_krw": 0,
           "unmatched_examples": []}
    for row in rows:
        res = resolve_report_row(row, products, valid_ids)
        if res["kind"] == "unmatched":
            log["unmatched"] += 1
            if len(log["unmatched_examples"]) < 5:
                log["unmatched_examples"].append(
                    str(row.get("product_name") or row.get("content_id") or "?")[:60])
            if len(db["unmatched_reports"]) < 50:
                db["unmatched_reports"].append(
                    {"at": now, "product_name": str(row.get("product_name") or "")[:80],
                     "content_id": str(row.get("content_id") or "")[:40],
                     "reason": res.get("reason", "")})
            continue
        metrics = {f: _to_int(row.get(f)) for f in METRIC_FIELDS}
        rating = _to_float(row.get("rating_stars"))
        refund_in = _to_int(row.get("refund_krw"))
        row_status = str(row.get("row_status") or "").strip().lower()
        has_normal_amt = any(metrics[f] for f in ("orders", "commission_krw", "sales_krw"))
        is_refund = (any(w in row_status for w in ("환불", "취소", "반품", "refund", "cancel"))
                     or (refund_in > 0 and not has_normal_amt))
        if res["kind"] == "content":
            target = by_cid[res["content_id"]]
            log["matched_contents"] += 1
        else:
            target = db["product_rollups"].setdefault(str(res["product_id"]),
                                                        {**_zero_metrics(), **_zero_attribution(),
                                                         "rating_stars": 0.0, "last_report_at": ""})
            log["matched_products_only"] += 1
        if is_refund:
            # 2026-12-22 #58387 — 환불 행/컬럼은 자동 차감(순수익 = 커미션 − 환불)
            refund_amt = refund_in if refund_in > 0 else metrics["commission_krw"]
            ro = metrics["orders"] if metrics["orders"] > 0 else (1 if refund_amt > 0 else 0)
            target["actual_refund_krw"] = int(target.get("actual_refund_krw") or 0) + refund_amt
            target["orders"] = max(0, int(target.get("orders") or 0) - ro)
            target["actual_orders"] = max(0, int(target.get("actual_orders") or 0) - ro)
            log["refunds"] += 1
            log["refund_krw"] += refund_amt
            log["actual_refund_krw"] += refund_amt
            log["actual_orders"] -= ro
        else:
            for f in METRIC_FIELDS:
                target[f] = int(target.get(f) or 0) + metrics[f]
            target["actual_clicks"] = int(target.get("actual_clicks") or 0) + metrics["coupang_clicks"]
            target["actual_orders"] = int(target.get("actual_orders") or 0) + metrics["orders"]
            target["actual_commission_krw"] = int(target.get("actual_commission_krw") or 0) + metrics["commission_krw"]
            if refund_in > 0:
                target["actual_refund_krw"] = int(target.get("actual_refund_krw") or 0) + refund_in
                log["refund_krw"] += refund_in
                log["actual_refund_krw"] += refund_in
            log["actual_clicks"] += metrics["coupang_clicks"]
            log["actual_orders"] += metrics["orders"]
            log["actual_commission_krw"] += metrics["commission_krw"]
            for f in ("orders", "commission_krw", "sales_krw", "coupang_clicks"):
                log[f] += metrics[f]
        target["net_revenue_krw"] = (int(target.get("actual_commission_krw") or 0)
                                      - int(target.get("actual_refund_krw") or 0))
        if rating > 0:
            old = float(target.get("rating_stars") or 0)
            target["rating_stars"] = round(rating if old <= 0 else (old + rating) / 2.0, 2)
        target["last_report_at"] = now
    log["net_revenue_krw"] = log["actual_commission_krw"] - log["actual_refund_krw"]
    log["actual_orders"] = max(0, log["actual_orders"])
    db["imports"] = (list(db.get("imports") or []) + [log])[-50:]
    db["updated_at"] = now
    db["totals"] = compute_totals(db)
    return log


# ── Winner Replication Engine ────────────────────────────────────────────────
def _price_band(price: int) -> str:
    if price < 10000:
        return "1만원 미만"
    if price < 20000:
        return "1~2만원"
    return "2만원 이상"


def _ctr(r: dict) -> float:
    base = int(r.get("link_clicks") or 0) or int(r.get("hub_visits") or 0) or int(r.get("number_searches") or 0)
    if base <= 0:
        return 0.0
    return round(int(r.get("coupang_clicks") or 0) / base, 4)


def analyze_winners(db: dict, contents: list[dict], products_doc: dict) -> dict:
    """actual commission/클릭 상위 승자 패턴 추출. 데이터 0건이면 cold_start 정직 표기."""
    by_cid = {c["content_id"]: c for c in contents}
    products = products_doc.get("items") or []
    price_by_no = {int(p["id"]): int(p.get("price") or 0) for p in products}
    totals = compute_totals(db)
    rows = db.get("contents") or []
    signal_rows = [r for r in rows if int(r.get("commission_krw") or 0) > 0
                   or int(r.get("orders") or 0) > 0 or int(r.get("coupang_clicks") or 0) > 0]
    has_signal = totals["commission_krw"] > 0 or totals["orders"] > 0 or totals["coupang_clicks"] > 0

    base = {
        "schema": 1, "build": BUILD, "generated_at": iso_now(),
        "currency": "KRW", "totals": totals,
        "signal": {"contents_with_data": len(signal_rows),
                   "commission_krw": totals["commission_krw"], "orders": totals["orders"],
                   "coupang_clicks": totals["coupang_clicks"],
                   "link_clicks": totals["link_clicks"], "hub_visits": totals["hub_visits"]},
    }
    if not has_signal:
        return {
            **base,
            "status": "cold_start",
            "notice": "실제 클릭·주문 데이터 축적 대기 — 추정치로 승자를 만들지 않습니다.",
            "winner_angles": [], "winner_hook_types": [], "winner_price_bands": [],
            "winner_platforms": [], "winners": [], "replication_queue": [],
            "next_actions": [
                "쿠팡파트너스 실적 CSV/JSON 확보 → python3 scripts/coupang_revenue_engine.py --import-report <파일>",
                "허브 번호 검색·쿠팡 클릭 이벤트(?q=N&src=..&cid=..)가 쌓이면 --analyze-winners 재실행",
                "실데이터 0건 구간에서는 Revenue Score 상위 상품만 렌더 큐(render_queued)로 순차 제작",
            ],
        }

    # ── 승자 랭킹 ──
    def wkey(r):
        return (-int(r.get("commission_krw") or 0), -int(r.get("orders") or 0),
                -_ctr(r), -int(r.get("coupang_clicks") or 0))

    winners = []
    for r in sorted(signal_rows, key=wkey)[:10]:
        c = by_cid.get(r["content_id"]) or {}
        winners.append({
            "content_id": r["content_id"], "content_alt_id": r.get("content_alt_id"),
            "product_id": int(r["product_id"]), "product_title": r.get("product_title"),
            "angle": r["angle"], "angle_name": r.get("angle_name"),
            "hook_type": c.get("hook_type"), "platform": r.get("platform"),
            "price_band": _price_band(price_by_no.get(int(r["product_id"]), 0)),
            "commission_krw": int(r.get("commission_krw") or 0),
            "orders": int(r.get("orders") or 0),
            "coupang_clicks": int(r.get("coupang_clicks") or 0),
            "ctr": _ctr(r), "revenue_score": r.get("revenue_score"),
        })

    def agg(key_fn, rows_in):
        out: dict = {}
        for r in rows_in:
            k = key_fn(r)
            row = out.setdefault(k, {"key": k, "commission_krw": 0, "orders": 0,
                                      "coupang_clicks": 0, "contents": 0})
            row["commission_krw"] += int(r.get("commission_krw") or 0)
            row["orders"] += int(r.get("orders") or 0)
            row["coupang_clicks"] += int(r.get("coupang_clicks") or 0)
            row["contents"] += 1
        return sorted(out.values(), key=lambda x: (-x["commission_krw"], -x["orders"],
                                                    -x["coupang_clicks"], x["key"]))

    ang_agg = agg(lambda r: r["angle"], signal_rows)
    ang_meta = {a["key"]: a for a in ANGLES}
    winner_angles = [{"angle": x["key"], "angle_name": ang_meta.get(x["key"], {}).get("name", ""),
                      "hook_type": ang_meta.get(x["key"], {}).get("hook_type", ""),
                      "commission_krw": x["commission_krw"], "orders": x["orders"],
                      "coupang_clicks": x["coupang_clicks"], "contents": x["contents"]}
                     for x in ang_agg[:5]]
    winner_hook_types = [{"hook_type": x["hook_type"], "commission_krw": x["commission_krw"],
                          "orders": x["orders"], "coupang_clicks": x["coupang_clicks"]}
                         for x in winner_angles]
    winner_price_bands = agg(lambda r: _price_band(price_by_no.get(int(r["product_id"]), 0)), signal_rows)[:5]
    winner_price_bands = [{"price_band": x["key"], "commission_krw": x["commission_krw"],
                           "orders": x["orders"], "coupang_clicks": x["coupang_clicks"]}
                          for x in winner_price_bands]
    plat_agg = agg(lambda r: r["platform"], signal_rows)[:5]
    winner_platforms = [{"platform": x["key"], "label": PLATFORM_LABEL.get(x["key"], x["key"]),
                         "commission_krw": x["commission_krw"], "orders": x["orders"],
                         "coupang_clicks": x["coupang_clicks"]} for x in plat_agg]

    # ── Winner Replication — 승자 앵글을 아직 렌더/발행 안 된 유사(같은 카테고리 우선) 상품에 증폭 큐잉 ──
    top_angles = [x["angle"] for x in winner_angles[:2]]
    winning_product_ids = {int(w["product_id"]) for w in winners[:5]}
    cat_by_no = {int(p["id"]): p.get("category") for p in products}
    winner_cats = {cat_by_no.get(pid) for pid in winning_product_ids}
    queue: list[dict] = []
    for ang in top_angles:
        cands = []
        for r in rows:
            if r.get("angle") != ang or r.get("status") != "queued":
                continue
            pid = int(r["product_id"])
            c = by_cid.get(r["content_id"]) or {}
            same_cat = cat_by_no.get(pid) in winner_cats
            cands.append((0 if same_cat else 1, -float(r.get("revenue_score") or 0), r["content_id"], r, c))
        cands.sort()
        for _sc, _rs, cid, r, c in cands[:8]:
            if any(q["content_id"] == cid for q in queue):
                continue
            queue.append({
                "content_id": cid, "content_alt_id": r.get("content_alt_id"),
                "product_id": int(r["product_id"]), "product_title": r.get("product_title"),
                "angle": ang, "angle_name": r.get("angle_name"),
                "platform": r.get("platform"), "revenue_score": r.get("revenue_score"),
                "render_queued": bool(r.get("render_queued")),
                "reason": (f"승자 앵글 {ang} ({r.get('angle_name')}) 패턴 증폭 — "
                           f"실제 커미션 {winner_angles[0]['commission_krw']}원 · "
                           f"주문 {sum(w['orders'] for w in winners)}건 귀속 결과"),
            })
    queue = queue[:12]

    status = "active" if totals["commission_krw"] > 0 else "learning"
    notice = ("실제 커미션 발생 승자 패턴을 유사 상품에 복제하는 증폭 큐입니다."
              if status == "active" else
              "실제 클릭·주문 데이터로 학습 중 — 커미션이 발생하면 승자 앵글을 증폭 큐잉합니다.")
    return {
        **base, "status": status, "notice": notice,
        "winner_angles": winner_angles, "winner_hook_types": winner_hook_types,
        "winner_price_bands": winner_price_bands, "winner_platforms": winner_platforms,
        "winners": winners, "replication_queue": queue,
        "next_actions": ["--import-report 로 최신 실적 반영 후 --analyze-winners 재실행"],
    }


# ── 보드(요약) ───────────────────────────────────────────────────────────────
def _pipeline_steps(matrix_doc: dict | None) -> tuple[list[dict], list[dict]]:
    """에코 1~10호 역할을 쿠팡 수익공장 V2 퍼널 10단계에 매핑."""
    matrix_doc = matrix_doc if isinstance(matrix_doc, dict) else {}
    echoes = {int(e.get("echo_no") or 0): e for e in (matrix_doc.get("echoes") or [])
              if isinstance(e, dict)}
    steps_def = [
        (1, "상품 풀 & Revenue Score", 7,
         "링크 허브 검증 상품 18종·Revenue Score 재산정·우선순위(할인·단가·영상성·수요·수수료 효율)",
         "data/link-hub-products.json"),
        (2, "10앵글 콘텐츠 원본 180", 1,
         "18종×10앵글 — 15초 5비트 스토리보드·훅·3줄 포인트·CTA·캡션·플랫폼 적합도",
         "data/coupang-v2-content.json"),
        (3, "품질·정책·중복성 QA", 4,
         "금지어·개인정보·[광고]/AI 라벨/공정위 고지 누락 + 동일 상품 내 앵글 간 유사도 검사",
         "data/coupang-v2-content.json · qa"),
        (4, "9:16 15초 렌더 큐", 1,
         "Revenue Score 상위 6종 × 상위 2앵글 = 12건 순차 큐(무료 렌더 한도·용량 보호)",
         "data/coupang-v2-board.json · render_queue"),
        (5, "채널 분산 발행", 1,
         "틱톡·릴스·쇼츠·스레드·블로그 — platform_rate_guard 일일 안전 상한 준수(대량생산≠대량게시)",
         "scripts/platform_rate_guard.py"),
        (6, "번호 허브 유입", 7,
         "👆N번검색👆 → 허브 ?q=N&src=..&cid=.. — 6·06·0006 정규화, 0원 클라이언트 집계(개인정보 0)",
         "captain-command/links/app.js"),
        (7, "쿠팡 클릭·주문 전환", 10,
         "허브 '쿠팡에서 보기' → 쿠팡 파트너스 링크 → 주문(실측만 기록)",
         "data/coupang-revenue-db.json"),
        (8, "실적 리포트 임포트·귀속", 9,
         "--import-report CSV/JSON → content_id 귀속(앵글 미상은 상품 롤업) → ACTUAL COMMISSION ↑ 재정렬",
         "scripts/coupang_revenue_engine.py --import-report"),
        (9, "Winner Replication", 4,
         "commission_krw>0·CTR 상위 승자 앵글·훅·가격대·플랫폼 추출 → 유사 상품 증폭 큐잉(0건이면 cold_start)",
         "data/coupang-winners.json"),
        (10, "차기 상품·트랙 확장", 7,
         "상품 번호 0001~9999 확장 호환 · 다국어·글로벌·디지털 상품에 승자 패턴 복제",
         "data/coupang-v2-board.json · pipeline_10_steps"),
    ]
    used: dict[int, list[int]] = {}
    steps: list[dict] = []
    for no, stage, eco_no, what, evidence in steps_def:
        e = echoes.get(eco_no, {})
        used.setdefault(eco_no, []).append(no)
        steps.append({
            "step": no, "stage": stage,
            "eco_no": eco_no, "eco_name": e.get("echo_name") or f"에코 {eco_no}호",
            "center": e.get("center_name") or "", "assigned_app": e.get("assigned_app") or "",
            "eco_role": e.get("primary_short") or e.get("primary_mission") or "",
            "what": what, "evidence": evidence,
        })
    eco_roles = []
    for no in sorted(echoes):
        e = echoes[no]
        eco_roles.append({
            "eco_no": no, "eco_name": e.get("echo_name"), "center": e.get("center_name"),
            "assigned_app": e.get("assigned_app"), "role": e.get("primary_short"),
            "in_pipeline": no in used, "steps": used.get(no, []),
        })
    return steps, eco_roles


def build_board(products_doc: dict, contents: list[dict], qa_summary: dict,
                db: dict, winners_doc: dict, matrix_doc: dict | None) -> dict:
    products = products_doc.get("items") or []
    cats = {c.get("key"): c for c in (products_doc.get("categories") or [])}
    p_tot = product_totals(db)
    by_content = {c["content_id"]: c for c in contents}

    scores = {}
    for c in contents:
        scores.setdefault(c["product_id"], {"revenue_score": c["revenue_score"],
                                             "popularity_score": c.get("popularity_score", 0),
                                             "sub": c.get("popularity_sub") or {},
                                             "breakdown": c.get("revenue_breakdown") or {}})
    active_actual = _has_actual_signal(p_tot)
    sort_basis = ACTUAL_BASIS if active_actual else ESTIMATED_BASIS
    pop_order = product_popularity_order(products, scores, p_tot)
    pop_rank = {int(it["id"]): i for i, it in enumerate(pop_order, 1)}
    prod_rows = []
    for it in products:
        pid = int(it["id"])
        sc = scores.get(pid, {})
        pt = p_tot.get(pid, {**_zero_metrics(), **_zero_attribution(), "rating_stars": 0})
        rq = sum(1 for c in contents if c["product_id"] == pid and c.get("render_queued"))
        c0 = cats.get(it.get("category"), {})
        prod_rows.append({
            "product_id": pid, "code": it.get("code"), "title": it.get("title"),
            "category": it.get("category"),
            "category_label": f"{c0.get('emoji','')} {c0.get('label', it.get('category',''))}".strip(),
            "price": int(it.get("price") or 0), "original_price": int(it.get("original_price") or 0),
            "discount_pct": int(it.get("discount_pct") or 0), "unit": it.get("unit"),
            "revenue_score": sc.get("revenue_score", 0),
            "popularity_score": sc.get("popularity_score", 0),
            "popularity_sub": sc.get("sub") or {},
            "popularity_rank": pop_rank.get(pid, 999),
            "sort_basis": sort_basis,
            "score_breakdown": sc.get("breakdown") or {},
            "contents": sum(1 for c in contents if c["product_id"] == pid),
            "render_queued": rq,
            "commission_krw": int(pt.get("commission_krw") or 0),
            "orders": int(pt.get("orders") or 0),
            "coupang_clicks": int(pt.get("coupang_clicks") or 0),
            "sales_krw": int(pt.get("sales_krw") or 0),
            "actual_clicks": int(pt.get("actual_clicks") or 0),
            "actual_orders": int(pt.get("actual_orders") or 0),
            "actual_commission_krw": int(pt.get("actual_commission_krw") or 0),
            "actual_refund_krw": int(pt.get("actual_refund_krw") or 0),
            "net_revenue_krw": (int(pt.get("actual_commission_krw") or 0)
                                - int(pt.get("actual_refund_krw") or 0)),
        })
    # 인기순 정렬 — 실판매(주문·클릭·커미션) 발생 시 실판매 우선, 초기엔 인기 추정치 최우선
    prod_rows.sort(key=lambda x: (x["popularity_rank"], x["product_id"]))
    for i, r in enumerate(prod_rows, 1):
        r["rank"] = i
        r["popularity_rank"] = i
    # ACTUAL COMMISSION ↑ 재정렬(실측 커미션이 있는 상품 우선) — 없으면 0건만 표시
    actual_ranking = sorted(prod_rows, key=lambda x: (-x["commission_krw"], -x["orders"],
                                                        -x["coupang_clicks"], x["popularity_rank"]))
    for i, r in enumerate(actual_ranking, 1):
        r["actual_commission_rank"] = i

    # 앵글 요약
    angle_summary = []
    for a in ANGLES:
        rows = [c for c in contents if c["angle"] == a["key"]]
        drows = [r for r in db["contents"] if r["angle"] == a["key"]]
        angle_summary.append({
            "angle": a["key"], "angle_name": a["name"], "hook_type": a["hook_type"],
            "platform_primary": a["platforms"][0],
            "platform_label": PLATFORM_LABEL.get(a["platforms"][0], a["platforms"][0]),
            "platforms": a["platforms"],
            "count": len(rows),
            "passed_qa": sum(1 for c in rows if (c.get("qa") or {}).get("ok")),
            "dup_flagged": sum(1 for c in rows if (c.get("qa") or {}).get("dup_flagged")),
            "render_queued": sum(1 for c in rows if c.get("render_queued")),
            "avg_revenue_score": round(sum(float(c["revenue_score"]) for c in rows) / len(rows), 1) if rows else 0,
            "published_live": sum(1 for r in drows if r.get("status") == "published"),
            "commission_krw": sum(int(r.get("commission_krw") or 0) for r in drows),
            "orders": sum(int(r.get("orders") or 0) for r in drows),
            "coupang_clicks": sum(int(r.get("coupang_clicks") or 0) for r in drows),
        })

    render_queue = []
    for c in sorted([c for c in contents if c.get("render_queued")],
                    key=lambda x: int(x.get("render_queue_rank") or 999)):
        render_queue.append({
            "rank": c["render_queue_rank"], "content_id": c["content_id"],
            "content_alt_id": c["content_alt_id"], "product_id": c["product_id"],
            "product_title": c["product_title"], "angle": c["angle"], "angle_name": c["angle_name"],
            "platform": c["platform"], "revenue_score": c["revenue_score"],
            "angle_priority": c["angle_priority"], "hook": c["hook"],
            "why": (f"인기순 상위 상품(인기 {c.get('popularity_rank', '?')}위) · "
                    f"앵글 우선순위 {c['angle_priority']}"),
        })

    totals = compute_totals(db)
    drows_all = db["contents"]

    # ── Failure Hunter (실패 원인 자동 분류) ──────────────────────────────
    fail_counts = {k: 0 for k in FAILURE_CLASSES}
    fail_rows: dict[str, list] = {k: [] for k in FAILURE_CLASSES}
    for r in drows_all:
        fc = r.get("failure_class") or failure_class_for(r)
        fail_counts[fc] = fail_counts.get(fc, 0) + 1
        fail_rows.setdefault(fc, []).append(r)
    fail_queue = {}
    for k in ("HOOK_PROBLEM", "CTA_PRODUCT_PROBLEM", "PRICE_COMPETITIVENESS_PROBLEM", "WINNER"):
        rows_k = sorted(fail_rows.get(k) or [],
                        key=lambda x: (-int(x.get("orders") or 0), -int(x.get("coupang_clicks") or 0),
                                       -int(x.get("link_clicks") or 0), -int(x.get("views") or 0),
                                       -float(x.get("popularity_score") or 0), x["content_id"]))[:10]
        fail_queue[k] = [{"content_id": x["content_id"], "product_id": x["product_id"],
                          "product_title": x.get("product_title"), "angle": x["angle"],
                          "views": int(x.get("views") or 0), "link_clicks": int(x.get("link_clicks") or 0),
                          "coupang_clicks": int(x.get("coupang_clicks") or 0),
                          "orders": int(x.get("orders") or 0)} for x in rows_k]
    failure_hunter = {
        "classes": list(FAILURE_CLASSES), "rules": dict(FAILURE_RULES),
        "thresholds": {"hook_view_min": FAILURE_HOOK_VIEW_MIN,
                       "link_rate_min": FAILURE_LINK_RATE_MIN,
                       "order_rate_min": FAILURE_ORDER_RATE_MIN},
        "counts": fail_counts,
        "queue": fail_queue,
        "notice": ("실측 데이터가 0건인 콘텐츠는 정직하게 NO_DATA_YET — 추정치로 실패 판정을 만들지 않습니다."
                   if fail_counts.get("NO_DATA_YET", 0) == len(drows_all)
                   else "views·link_clicks·coupang_clicks·orders 실측으로 자동 분류한 결과입니다."),
    }

    # ── Quality Gate (엄격 3단 분류 + WINNER) ───────────────────────────
    q_counts = {k: 0 for k in QUALITY_CLASSES}
    q_rows: dict[str, list] = {k: [] for k in QUALITY_CLASSES}
    for r in drows_all:
        qs = float(r.get("quality_score") or 0)
        st = r.get("quality_status") or quality_status(qs, r.get("orders"))
        q_counts[st] = q_counts.get(st, 0) + 1
        q_rows.setdefault(st, []).append(r)

    def _qlist(rows_in, n=10, desc=True):
        return [{"content_id": x["content_id"], "product_id": x["product_id"],
                 "product_title": x.get("product_title"), "angle": x["angle"],
                 "quality_score": x.get("quality_score"),
                 "orders": int(x.get("orders") or 0),
                 "commission_krw": int(x.get("commission_krw") or 0)} for x in
                sorted(rows_in, key=lambda y: (-float(y.get("quality_score") or 0) if desc else float(y.get("quality_score") or 0),
                                               y["content_id"]))[:n]]

    quality_gate = {
        "rules": {"DISCARD": f"quality_score < {QUALITY_DISCARD_BELOW}",
                  "REWORK": f"{QUALITY_DISCARD_BELOW} <= quality_score < {QUALITY_PUBLISH_FROM}",
                  "PUBLISH_QUEUE": f"quality_score >= {QUALITY_PUBLISH_FROM}",
                  "WINNER": "orders > 0"},
        "thresholds": {"discard_below": QUALITY_DISCARD_BELOW, "publish_from": QUALITY_PUBLISH_FROM},
        "formula": "quality_score = QA 30% + 앵글 우선순위 30% + 인기 25% + 훅 품질 15%",
        "counts": q_counts,
        "avg_quality_score": round(sum(float(r.get("quality_score") or 0) for r in drows_all)
                                   / max(1, len(drows_all)), 1),
        "publish_queue_top": _qlist(q_rows.get("PUBLISH_QUEUE") or [], 10),
        "rework_top": _qlist(q_rows.get("REWORK") or [], 10),
        "discard_top": _qlist(q_rows.get("DISCARD") or [], 10, desc=False),
        "winner_list": _qlist(q_rows.get("WINNER") or [], 10),
        "notice": ("QA 180/180 통과·추정 인기순 초기 상태 — 실주문이 들어오면 WINNER 로 승격됩니다."
                   if q_counts.get("WINNER", 0) == 0 else "실주문 WINNER 를 포함한 품질 분류입니다."),
    }

    kpi = {
        "generated_contents": len(contents),
        "passed_qa": int(qa_summary.get("passed_qa") or 0),
        "dup_flagged": int(qa_summary.get("dup_flagged") or 0),
        "render_queued": len(render_queue),
        "published_live": sum(1 for r in db["contents"] if r.get("status") == "published"),
        "views": totals["views"], "link_clicks": totals["link_clicks"],
        "hub_visits": totals["hub_visits"], "number_searches": totals["number_searches"],
        "coupang_clicks": totals["coupang_clicks"], "orders": totals["orders"],
        "commission_krw": totals["commission_krw"],
        # 2026-12-22 #58387 — Quality Gate 상태별 개수
        "discarded": q_counts.get("DISCARD", 0),
        "rework": q_counts.get("REWORK", 0),
        "publish_queue": q_counts.get("PUBLISH_QUEUE", 0),
        "winners": q_counts.get("WINNER", 0),
        # Revenue Attribution(actual) — 예상과 분리된 실제 순수익
        "actual_clicks": totals["actual_clicks"],
        "actual_orders": totals["actual_orders"],
        "actual_commission_krw": totals["actual_commission_krw"],
        "actual_refund_krw": totals["actual_refund_krw"],
        "net_revenue_krw": totals["net_revenue_krw"],
    }
    revenue_attribution = {
        "actual_clicks": totals["actual_clicks"],
        "actual_orders": totals["actual_orders"],
        "actual_commission_krw": totals["actual_commission_krw"],
        "actual_refund_krw": totals["actual_refund_krw"],
        "net_revenue_krw": totals["net_revenue_krw"],
        "expected_revenue_krw": 0,
        "expected_revenue_note": ("예상(expected)은 실제(actual)와 합산하지 않는다 — "
                                  "현재 예상치 미산정(0), 실제 확인된 값만 기록"),
        "formula": "net_revenue_krw = actual_commission_krw − actual_refund_krw",
        "actual_only": True,
    }
    steps, eco_roles = _pipeline_steps(matrix_doc)
    board = {
        "schema": 1, "build": BUILD, "brand": BRAND, "hub_url": HUB_URL,
        "generated_at": iso_now(),
        "honesty": {"actual_only": True,
                    "notice": "주문·커미션은 실제 확인된 값만 기록합니다. 초기값은 0 — 추정치로 채우지 않습니다."},
        "product_count": len(products),
        "angle_count": len(ANGLES),
        "kpi": kpi,
        "revenue_attribution": revenue_attribution,
        "failure_hunter": failure_hunter,
        "quality_gate": quality_gate,
        "sort_mode": ("actual_sales_popularity" if active_actual else "estimated_popularity"),
        "sort_basis": sort_basis,
        "top_products": prod_rows[:10],
        "popularity_ranking": [{"popularity_rank": r["popularity_rank"], "product_id": r["product_id"],
                                "code": r["code"], "title": r["title"],
                                "popularity_score": r["popularity_score"],
                                "revenue_score": r["revenue_score"],
                                "discount_pct": r["discount_pct"],
                                "category": r["category"],
                                "sort_basis": sort_basis} for r in prod_rows],
        "actual_commission_ranking": [{"rank": r["actual_commission_rank"], "product_id": r["product_id"],
                                       "title": r["title"], "commission_krw": r["commission_krw"],
                                       "orders": r["orders"], "coupang_clicks": r["coupang_clicks"]}
                                      for r in actual_ranking[:10] if r["commission_krw"] > 0 or r["orders"] > 0
                                      or r["coupang_clicks"] > 0],
        "angle_summary": angle_summary,
        "winners": {"status": winners_doc.get("status"),
                    "notice": winners_doc.get("notice"),
                    "winner_angles": winners_doc.get("winner_angles") or [],
                    "winner_platforms": winners_doc.get("winner_platforms") or [],
                    "winners": (winners_doc.get("winners") or [])[:5],
                    "replication_queue": (winners_doc.get("replication_queue") or [])[:6],
                    "signal": winners_doc.get("signal") or {},
                    "next_actions": winners_doc.get("next_actions") or [],
                    "updated_at": winners_doc.get("generated_at")},
        "render_queue": render_queue,
        "pipeline_10_steps": steps,
        "eco_roles": eco_roles,
        "qa": {"checked": len(contents), "passed": qa_summary.get("passed_qa"),
               "dup_flagged": qa_summary.get("dup_flagged"),
               "banned_hits": qa_summary.get("banned_hits"),
               "pii_hits": qa_summary.get("pii_hits"),
               "missing_disclosure": qa_summary.get("missing_disclosure"),
               "threshold": qa_summary.get("threshold"),
               "max_similarity": qa_summary.get("max_similarity"),
               "pairs_checked": qa_summary.get("similarity_pairs_checked")},
        "sources": {"products": "data/link-hub-products.json", "contents": "data/coupang-v2-content.json",
                    "db": "data/coupang-revenue-db.json", "winners": "data/coupang-winners.json"},
    }
    return board


# ── 오케스트레이션 ───────────────────────────────────────────────────────────
def load_products(path=None) -> dict:
    return load_json(path or PRODUCTS_PATH, None) or {}


def _paths(opts) -> dict:
    """테스트용 경로 주입(--db/--out-dir)을 반영한 산출 경로."""
    out_dir = Path(getattr(opts, "out_dir", "") or DATA)
    return {
        "products": Path(getattr(opts, "products", "") or PRODUCTS_PATH),
        "matrix": MATRIX_PATH,
        "content": out_dir / "coupang-v2-content.json",
        "db": Path(getattr(opts, "db", "") or (out_dir / "coupang-revenue-db.json")),
        "winners": out_dir / "coupang-winners.json",
        "board": out_dir / "coupang-v2-board.json",
    }


def run_build(paths: dict, write: bool = True) -> dict:
    """콘텐츠 재생성 + 기존 실측 지표 보존 + 위너·보드 갱신.

    기존 DB 가 있으면 실측(주문·클릭·커미션)을 먼저 읽어 인기순(실판매 우선)을 적용한다.
    """
    products_doc = load_products(paths["products"])
    if not products_doc.get("items"):
        raise SystemExit(f"[ERROR] 상품 원본이 비어 있습니다: {paths['products']}")
    existing_db = load_json(paths["db"], None) if paths["db"].exists() else None
    actual = product_totals(existing_db) if isinstance(existing_db, dict) else None
    contents, qa_summary = build_contents(products_doc, actual)
    db = build_db(products_doc, contents, existing_db)
    winners = analyze_winners(db, contents, products_doc)
    board = build_board(products_doc, contents, qa_summary, db, winners,
                        load_json(paths["matrix"], None))
    if write:
        content_doc = {"schema": 1, "build": BUILD, "brand": BRAND, "generated_at": iso_now(),
                       "count": len(contents), "qa": qa_summary, "contents": contents}
        save_json(paths["content"], content_doc)
        save_json(paths["db"], db)
        save_json(paths["winners"], winners)
        save_json(paths["board"], board)
    return {"contents": contents, "qa": qa_summary, "db": db, "winners": winners, "board": board}


def run_import(paths: dict, report_path: str) -> dict:
    """실적 리포트 임포트 → content_id/상품 롤업 귀속 → ACTUAL COMMISSION ↑ 재정렬(인기순 승격)."""
    products_doc = load_products(paths["products"])
    if not paths["content"].exists() or not paths["db"].exists():
        run_build(paths, write=True)                    # 콘텐츠·DB 먼저 준비
    db = load_json(paths["db"], None)
    if not isinstance(db, dict) or not db.get("contents"):
        run_build(paths, write=True)
        db = load_json(paths["db"], None)
    rows, fmt = load_report_rows(report_path)
    log = apply_report_rows(db, rows, products_doc, report_path, fmt)
    save_json(paths["db"], db)
    # 실측 반영 후 전체 재빌드 — 실판매 인기순 · 렌더 큐 · 위너 · 보드가 자동으로 재정렬된다
    res = run_build(paths, write=True)
    return {"import": log, **res}


def run_analyze(paths: dict) -> dict:
    """승자 패턴 재분석 — 실측 지표 보존 상태로 전체 재빌드(인기순·렌더 큐 재정렬)."""
    return run_build(paths, write=True)


def set_status(paths: dict, content_ref: str, status: str) -> dict:
    if status not in STATUSES:
        raise SystemExit(f"[ERROR] status 는 {STATUSES} 중 하나: {status}")
    ref = parse_content_ref(content_ref)
    if not ref:
        raise SystemExit(f"[ERROR] content_id 형식 오류: {content_ref} (예: 06-01 또는 P06-A01)")
    cid = content_id_for(*ref)
    db = load_json(paths["db"], None)
    if not db:
        raise SystemExit("[ERROR] DB 가 없습니다 — 먼저 --build")
    hit = next((r for r in db["contents"] if r["content_id"] == cid), None)
    if not hit:
        raise SystemExit(f"[ERROR] content_id 없음: {cid}")
    hit["status"] = status
    hit["updated_at"] = iso_now()
    save_json(paths["db"], db)
    print(f"[OK] {cid} status → {status}")
    return hit


def check_text(res: dict) -> tuple[bool, list[str]]:
    lines = []
    qa = res["qa"]
    total = qa.get("checked", len(res["contents"]))
    ok = (qa.get("passed_qa") == total and
          int(qa.get("dup_flagged") or 0) == 0 and int(qa.get("banned_hits") or 0) == 0 and
          int(qa.get("pii_hits") or 0) == 0 and int(qa.get("missing_disclosure") or 0) == 0)
    lines.append(f"[CHECK] 콘텐츠 {len(res['contents'])}개 · QA 통과 {qa.get('passed_qa')} · "
                 f"중복 플래그 {qa.get('dup_flagged')} · 금지어 {qa.get('banned_hits')} · "
                 f"개인정보 {qa.get('pii_hits')} · 고지 누락 {qa.get('missing_disclosure')} · "
                 f"최대 유사도 {qa.get('max_similarity')} (임계 {qa.get('threshold')})")
    if not ok:
        fails = [c["content_id"] for c in res["contents"] if not (c.get("qa") or {}).get("ok")][:8]
        lines.append(f"[FAIL] QA 미통과 예시: {fails}")
    return ok, lines


def status_text(paths: dict) -> str:
    board = load_json(paths["board"], None)
    if not board:
        return "[status] 보드 없음 — 먼저 --build"
    k = board.get("kpi") or {}
    w = board.get("winners") or {}
    L = [f"🔥 쿠팡 수익공장 V2 — {board.get('generated_at')} · sort={board.get('sort_mode')}",
         f"  생성 원본 {k.get('generated_contents')} · QA 통과 {k.get('passed_qa')} · 중복 플래그 {k.get('dup_flagged')} · 렌더 큐 {k.get('render_queued')} · 실발행 {k.get('published_live')}",
         f"  유입: 허브방문 {k.get('hub_visits')} · 번호검색 {k.get('number_searches')} · 링크클릭 {k.get('link_clicks')} · 쿠팡클릭 {k.get('coupang_clicks')}",
         f"  전환: 주문 {k.get('orders')} · 실제 커미션 {k.get('commission_krw'):,}원",
         f"  Winners: {w.get('status')} — {w.get('notice')}"]
    for p in (board.get("top_products") or [])[:5]:
        L.append(f"   {p['rank']:>2}. [인기 {p['popularity_score']:>5} · RS {p['revenue_score']:>5}] {p['code']} {p['title']} "
                 f"({p['discount_pct']}% · {p['unit']}) 렌더 {p['render_queued']} · 커미션 {p['commission_krw']:,}원")
    L.append(f"  정렬 기준: {board.get('sort_mode')} — {board.get('sort_basis')}")
    return "\n".join(L)


# ── 셀프테스트 (임시 DB · 네트워크 0 · 실제 data 파일 무변경) ───────────────
def selftest() -> int:
    """빌드 → 180개 → QA → 임시 CSV 임포트 → Winner 추출 → 실DB 0원 유지 검증."""
    fails: list[str] = []

    def ok(cond: bool, msg: str):
        print(("  ✅ " if cond else "  ❌ ") + msg)
        if not cond:
            fails.append(msg)

    print("🔥 coupang_revenue_engine selftest (tmp · network 0)")
    with tempfile.TemporaryDirectory(prefix="cv2-selftest-") as td:
        tdp = Path(td)
        paths = {"products": PRODUCTS_PATH, "matrix": MATRIX_PATH,
                 "content": tdp / "coupang-v2-content.json",
                 "db": tdp / "coupang-revenue-db.json",
                 "winners": tdp / "coupang-winners.json",
                 "board": tdp / "coupang-v2-board.json"}
        res = run_build(paths, write=True)
        contents, qa, db, winners, board = (res["contents"], res["qa"], res["db"],
                                             res["winners"], res["board"])
        n_products = len(load_products(paths["products"]).get("items") or [])
        ok(len(contents) == n_products * 10 == 180, f"18종 × 10앵글 = {len(contents)}개 원본")
        ok(qa["passed_qa"] == len(contents), f"QA 통과 {qa['passed_qa']}/{len(contents)}")
        ok(qa["dup_flagged"] == 0, f"중복 플래그 {qa['dup_flagged']} (최대 유사도 {qa['max_similarity']})")
        ok(qa["banned_hits"] == 0 and qa["pii_hits"] == 0 and qa["missing_disclosure"] == 0,
           "금지어·개인정보·고지 누락 0")
        ok(winners["status"] == "cold_start", "실데이터 0건 → winners cold_start")
        ok(db["totals"]["commission_krw"] == 0 and db["totals"]["orders"] == 0,
           "임시 DB 초기 실측 0원")
        cid0 = contents[0]["content_id"]
        ok(re.fullmatch(r"\d{2}-\d{2}", cid0) is not None, f"content_id 형식 {cid0}")
        ok(content_id_for(1000, 1) == "1000-01", "1000 이상 content_id 4자리 자동 확장")
        ok(content_id_for(6, 1) == "06-01" and parse_content_ref("P06-A01") == (6, 1),
           "직관적 id 06-01 ↔ 보조 id P06-A01 호환")
        ok([b["beat"] for b in contents[0]["storyboard"]] ==
           ["hook", "use_scene", "problem", "solution", "cta"], "15초 5비트 스토리보드")
        ok("👆<1번>검색👆" in contents[0]["cta"] and "👆<1번>검색👆" in contents[0]["caption"],
           "CTA 👆<N번>검색👆 삽입")
        ok(("[광고]" in contents[0]["caption"] and "AI 생성 미디어 포함" in contents[0]["caption"]),
           "[광고] · AI 생성 미디어 포함")
        ok(contents[0]["disclosure"] == DISCLOSURE, "공정위 고지")
        ok(board["kpi"]["generated_contents"] == 180 and board["kpi"]["render_queued"] == 12,
           f"보드 KPI — 생성 {board['kpi']['generated_contents']} · 렌더 큐 {board['kpi']['render_queued']}")
        ok(len(board.get("pipeline_10_steps") or []) == 10, "pipeline_10_steps 10단계(ECO 1~10 매핑)")
        ok(board["sort_mode"] == "estimated_popularity" and
           [p["popularity_rank"] for p in board["top_products"]] == list(range(1, 11)) and
           len(board.get("popularity_ranking") or []) == 18,
           f"인기순(추정) 정렬 — top_products 인기 1~10위 · popularity_ranking 18종 · {board['sort_mode']}")
        ok(board["top_products"][0]["popularity_score"] >= board["top_products"][-1]["popularity_score"],
           "인기 점수 내림차순(인기 추정 최우선)")
        ok(all(c.get("popularity_rank") and c.get("sort_basis") for c in contents),
           "모든 콘텐츠에 popularity_rank · sort_basis 표기")

        # ── 2026-12-22 #58387 — Failure Hunter · Quality Gate · Revenue Attribution 초기(0건) ──
        fh0 = board.get("failure_hunter") or {}
        ok(fh0.get("counts", {}).get("NO_DATA_YET") == 180,
           f"Failure Hunter 초기 — NO_DATA_YET 180 (정직 표기): {fh0.get('counts')}")
        qg0 = board.get("quality_gate") or {}
        ok(sum((qg0.get("counts") or {}).values()) == 180 and
           all(k in (qg0.get("counts") or {}) for k in ("DISCARD", "REWORK", "PUBLISH_QUEUE", "WINNER")),
           f"Quality Gate 3단 집계 — {qg0.get('counts')}")
        k0 = board["kpi"]
        ok(k0.get("discarded") == qg0["counts"]["DISCARD"] and k0.get("rework") == qg0["counts"]["REWORK"]
           and k0.get("publish_queue") == qg0["counts"]["PUBLISH_QUEUE"] and k0.get("winners") == qg0["counts"]["WINNER"],
           f"kpi Quality Gate — discarded {k0.get('discarded')} · rework {k0.get('rework')} · publish_queue {k0.get('publish_queue')} · winners {k0.get('winners')}")
        ra0 = board.get("revenue_attribution") or {}
        ok(all(ra0.get(f) == 0 for f in ATTRIBUTION_FIELDS) and ra0.get("expected_revenue_krw") == 0,
           f"Revenue Attribution 초기 0원 — { {f: ra0.get(f) for f in ATTRIBUTION_FIELDS} }")
        row0 = db["contents"][0]
        ok(all(f in row0 for f in ATTRIBUTION_FIELDS) and row0.get("quality_score") and row0.get("failure_class") == "NO_DATA_YET",
           f"DB 행 필드 — actual_* 5필드 · quality_score {row0.get('quality_score')} · failure_class {row0.get('failure_class')}")

        # ── 가상 쿠팡파트너스 CSV (임시 /tmp) — 정상 + 상품롤업 + 미매칭 + 환불 행 ──
        csv_path = tdp / "partners-sample.csv"
        csv_path.write_text(
            "일자,상품명,콘텐츠ID,클릭수,주문수,구매금액,수수료,상태\n"
            f"2026-12-22,{contents[3]['product_title']},{contents[3]['content_id']},12,2,17020,510,정상\n"
            "2026-12-22,바세린 코코아 래디언트 바디로션 600ml,,8,1,8960,269,정상\n"
            "2026-12-22,존재하지 않는 상품,,1,0,0,0,정상\n"
            f"2026-12-22,{contents[3]['product_title']},{contents[3]['content_id']},0,1,0,100,환불\n",
            encoding="utf-8")
        imp = run_import(paths, str(csv_path))
        log = imp["import"]
        ok(log["rows"] == 4 and log["matched_contents"] == 2 and log["matched_products_only"] == 1
           and log["unmatched"] == 1 and log["refunds"] == 1 and log["refund_krw"] == 100,
           f"CSV 임포트 귀속 — 행 {log['rows']} · 콘텐츠 {log['matched_contents']} · 상품롤업 {log['matched_products_only']} · 미매칭 {log['unmatched']} · 환불 {log['refunds']}({log['refund_krw']}원)")
        db2 = imp["db"]
        hit = next(r for r in db2["contents"] if r["content_id"] == contents[3]["content_id"])
        ok(hit["commission_krw"] == 510 and hit["orders"] == 1 and hit["coupang_clicks"] == 12,
           f"{hit['content_id']} 귀속 — 커미션 {hit['commission_krw']} · 주문 {hit['orders']}(환불 1 차감) · 클릭 {hit['coupang_clicks']}")
        ok(hit["actual_clicks"] == 12 and hit["actual_orders"] == 1 and hit["actual_commission_krw"] == 510
           and hit["actual_refund_krw"] == 100 and hit["net_revenue_krw"] == 410,
           f"Revenue Attribution — actual_clicks {hit['actual_clicks']} · actual_orders {hit['actual_orders']} · actual_commission {hit['actual_commission_krw']} · refund {hit['actual_refund_krw']} · net {hit['net_revenue_krw']}")
        ok(db2["product_rollups"]["13"]["commission_krw"] == 269 and
           db2["product_rollups"]["13"]["orders"] == 1 and
           db2["product_rollups"]["13"]["net_revenue_krw"] == 269,
           "앵글 미상 행 → 상품 롤업에만 귀속(억지 앵글 귀속 0)")
        w2 = imp["winners"]
        ok(w2["status"] == "active" and w2["winner_angles"] and
           w2["winner_angles"][0]["angle"] == contents[3]["angle"],
           f"Winner 추출 — status {w2['status']} · 1위 앵글 {w2['winner_angles'][0]['angle'] if w2['winner_angles'] else None}")
        ok(len(w2.get("replication_queue") or []) > 0, "Winner Replication 증폭 큐 생성")
        b2 = imp["board"]
        ok(b2["sort_mode"] == "actual_sales_popularity" and
           b2["kpi"]["commission_krw"] == 779 and b2["kpi"]["net_revenue_krw"] == 679 and
           b2["kpi"]["actual_refund_krw"] == 100,
           f"ACTUAL COMMISSION ↑ 실판매 인기순 승격 — sort_mode {b2['sort_mode']} · 커미션 {b2['kpi']['commission_krw']} · 환불 {b2['kpi']['actual_refund_krw']} · 순수익 {b2['kpi']['net_revenue_krw']}")
        ok(b2["top_products"][0]["product_id"] == contents[3]["product_id"],
           "실판매 발생 상품이 인기순 1위로 자동 승격")
        ok(len(b2.get("actual_commission_ranking") or []) >= 1, "실제 커미션 랭킹 표시")
        ok(b2["failure_hunter"]["counts"].get("WINNER", 0) >= 1 and
           b2["quality_gate"]["counts"].get("WINNER", 0) >= 1 and b2["kpi"].get("winners", 0) >= 1,
           f"Failure Hunter·Quality Gate WINNER — fh {b2['failure_hunter']['counts'].get('WINNER')} · qg {b2['quality_gate']['counts'].get('WINNER')} · kpi.winners {b2['kpi'].get('winners')}")
        ok(b2["revenue_attribution"]["net_revenue_krw"] == 679 and b2["revenue_attribution"]["actual_commission_krw"] == 779,
           f"보드 revenue_attribution — { {f: b2['revenue_attribution'].get(f) for f in ATTRIBUTION_FIELDS} }")

        # ── Failure Hunter 분류 단위 검증(가상 지표) ──
        ok(failure_class_for({"views": 50}) == "HOOK_PROBLEM", "Failure Hunter — views<100 → HOOK_PROBLEM")
        ok(failure_class_for({"views": 1000, "link_clicks": 10}) == "CTA_PRODUCT_PROBLEM",
           "Failure Hunter — views↑ link_clicks 1% → CTA_PRODUCT_PROBLEM")
        ok(failure_class_for({"views": 1000, "link_clicks": 100, "coupang_clicks": 30, "orders": 0})
           == "PRICE_COMPETITIVENESS_PROBLEM",
           "Failure Hunter — coupang_clicks↑ orders 0 → PRICE_COMPETITIVENESS_PROBLEM")
        ok(failure_class_for({"views": 1000, "link_clicks": 100, "coupang_clicks": 30, "orders": 1})
           == "WINNER", "Failure Hunter — orders>0 → WINNER")
        ok(failure_class_for({**_zero_metrics()}) == "NO_DATA_YET", "Failure Hunter — 0건 → NO_DATA_YET")
        ok(quality_status(69.9) == "DISCARD" and quality_status(70) == "REWORK" and
           quality_status(84.9) == "REWORK" and quality_status(85) == "PUBLISH_QUEUE" and
           quality_status(10, orders=1) == "WINNER",
           "Quality Gate 경계값 — <70 DISCARD · 70~85 REWORK · ≥85 PUBLISH_QUEUE · orders>0 WINNER")

        # ── JSON 리포트 형식도 확인 ──
        jpath = tdp / "partners-sample.json"
        jpath.write_text(json.dumps({"rows": [
            {"content_id": "P06-A08", "clicks": 3, "orders": 1, "commission": 100}]}, ensure_ascii=False),
            encoding="utf-8")
        imp2 = run_import(paths, str(jpath))
        ok(imp2["import"]["matched_contents"] == 1, "JSON 리포트 + 보조 id(P06-A08) 귀속")

    # 실제 저장소 DB 가 실측 0원 그대로인지 확인
    real_db = load_json(DB_PATH, None)
    if real_db:
        t = real_db.get("totals") or compute_totals(real_db)
        ok(t["commission_krw"] == 0 and t["orders"] == 0 and t["coupang_clicks"] == 0
           and all(int(t.get(f) or 0) == 0 for f in ATTRIBUTION_FIELDS),
           "실제 data/coupang-revenue-db.json 실측·순수익 0원 유지")
    print("\n" + ("✅ selftest 통과" if not fails else f"❌ selftest 실패 {len(fails)}건: {fails}"))
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="🔥 Captain 쿠팡 수익공장 V2 — ACTUAL COMMISSION 엔진")
    ap.add_argument("--build", action="store_true", help="콘텐츠 180개·DB·위너·보드 생성(실측 지표 보존)")
    ap.add_argument("--check", action="store_true", help="품질/정책/중복성 검사(실패 시 exit 1)")
    ap.add_argument("--import-report", default="", help="쿠팡파트너스 실적 CSV/JSON 임포트 → 귀속·재정렬")
    ap.add_argument("--analyze-winners", action="store_true", help="승자 패턴 추출·증폭 큐(data/coupang-winners.json)")
    ap.add_argument("--set-status", nargs=2, metavar=("CONTENT_ID", "STATUS"),
                    help="콘텐츠 상태 변경 (queued|approved|published)")
    ap.add_argument("--selftest", action="store_true", help="임시 DB 셀프테스트(네트워크 0 · 실DB 무변경)")
    ap.add_argument("--status", action="store_true", help="요약 출력")
    ap.add_argument("--db", default="", help="(테스트용) DB 경로 대체")
    ap.add_argument("--out-dir", default="", help="(테스트용) 출력 폴더 대체")
    ap.add_argument("--products", default="", help="(테스트용) 상품 원본 경로 대체")
    args = ap.parse_args()
    paths = _paths(args)

    if args.selftest:
        return selftest()

    acted = False
    res = None
    if args.build:
        res = run_build(paths, write=True)
        acted = True
        board = res["board"]
        k = board["kpi"]
        print(f"[BUILD] 콘텐츠 {len(res['contents'])}개 · QA 통과 {k['passed_qa']} · "
              f"중복 플래그 {k['dup_flagged']} · 렌더 큐 {k['render_queued']} · "
              f"winners {board['winners']['status']}")
        print(f"[WRITE] {paths['content'].name} · {paths['db'].name} · {paths['winners'].name} · {paths['board'].name}")

    if args.import_report:
        res_i = run_import(paths, args.import_report)
        acted = True
        log = res_i["import"]
        print(f"[IMPORT] {log['file']} · 행 {log['rows']} → 콘텐츠 {log['matched_contents']} · "
              f"상품롤업 {log['matched_products_only']} · 미매칭 {log['unmatched']} · "
              f"주문 {log['orders']} · 커미션 {log['commission_krw']:,}원 · winners {res_i['winners']['status']}")

    if args.analyze_winners:
        res_w = run_analyze(paths)
        acted = True
        print(f"[WINNERS] {res_w['winners']['status']} — {res_w['winners']['notice']} "
              f"(winner_angles {len(res_w['winners']['winner_angles'])} · "
              f"replication_queue {len(res_w['winners']['replication_queue'])})")

    if args.set_status:
        set_status(paths, args.set_status[0], args.set_status[1])
        acted = True

    if args.check:
        # 파일에서(또는 방금 build 결과에서) 검사
        if res is None:
            res = run_build(paths, write=False)
        ok, lines = check_text(res)
        for ln in lines:
            print(ln)
        if not ok:
            return 1
        acted = True

    if args.status or not acted:
        print(status_text(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
