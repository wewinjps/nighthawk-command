#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧵 Threads 제휴마케팅 자동화 파이프라인 — 해외 바이럴 스레드 형식으로 매일 5세트.

대표 지시 (#57615 · #57623)
  `@song_ping7` 릴스 「해외 스레드(Threads) 제휴마케팅 자동화」 — "이렇게 해줘"
  해외에서 도는 스레드 제휴 글의 공통 구조를 그대로 우리 계정에 옮긴다:
    ① 스크롤을 멈추는 1줄 훅 (본문 첫 줄)
    ② 핵심 비교 · 실사용 팁 (불릿 3줄 이내)
    ③ 대가성 문구를 포함한 제휴 링크는 **첫 댓글**에 (Threads 본문은 링크가 잘 보이지 않는다)

무엇을 하나
  ① 매일 5세트를 날짜 시드로 새로 만든다(재현 가능 · 같은 날 중복 생성 없음).
     · 1~2번 쿠팡파트너스 — scripts/production_bank.py 의 DK_PRODUCTS(실제 발급 단축 링크 · 표기 가격 · 확인일)
     · 3번   Gumroad 고서 오디오북 — data/gumroad-publish.json 에서 실제 게시된 상품 URL
     · 4번   돈줄스캐너 / 마트팝 프로 — 날짜 홀짝으로 번갈아(둘 다 0원 자사 무료 도구)
     · 5번   무료 웹툴 — moneytools(무료 계산기 8종) · live-tools(무료 계산기 18종) 중 하나를 돌아가며
  ② THREADS_ACCESS_TOKEN · THREADS_USER_ID 가 있으면 공식 Threads Graph API 로
     **본문 게시 → 첫 댓글에 제휴 링크 + 대가성 고지 자동 달기**까지 0원 무인 실행한다.
     (scripts/social_publish.py 의 threads_publish(text, reply) 재사용 · 하루 4건·60분 간격은
      scripts/platform_rate_guard.py 가 막는다. 토큰이 없으면 큐만 만들고 실제 게시는 하지 않는다.)
  ③ 토큰이 없어도 오늘 바로 올릴 수 있는 **1클릭 큐 5세트**를 만든다.
     · data/threads-affiliate-queue.md   — 사람이 복사해 붙여넣는 보드 (본문·첫 댓글 블록)
     · data/threads-affiliate-queue.json — 상태 장부(대기 → 게시됨/실패 · media_id · reply_id)
     · data/sns-omnibus-board.md         — 같은 세트를 Threads 섹션으로 합친다(옴니버스 보드가 다시 써도 유지)
  ④ 발행 전 자동 검사(validate_item) — 500자 상한 · https 링크 · 대가성 고지 · 허위·과장 문구 0건 ·
     개인정보·개인 생활 0건(content_policy·security_gate) · 피클 홍보 0건 · 주식 앱은 '투자 권유 아님' + 매수·매도 0건.
  ⑤ 무인 실행 경로 — .github/workflows/autopilot.yml 이 매 회차 부르는 scripts/finalize_shards.py 4-G 가
     publish_pending(live=러너)을 호출한다(워크플로 YAML 수정 없이 편입 · GitHub App workflows 권한 없음).
     scripts/preflight_check.py 도 매 회차 test_threads_affiliate.py 를 돌려 생성물을 검수한다.

사용
    python3 scripts/threads_affiliate.py --generate          # 오늘 5세트 생성(큐 md·json + 옴니버스 보드)
    python3 scripts/threads_affiliate.py --status            # 자동/1클릭 모드 · 오늘 세트 상태
    python3 scripts/threads_affiliate.py --dry-run           # 게시 계획만(게시 0건)
    python3 scripts/threads_affiliate.py --live --max 1      # 토큰 있으면 실제 게시(Actions 안에서만)
    python3 scripts/threads_affiliate.py --board             # 큐 md + 옴니버스 보드 섹션 다시 쓰기
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
DATA = os.path.join(ROOT, "data")
QUEUE_PATH = os.path.join(DATA, "threads-affiliate-queue.json")
QUEUE_MD = os.path.join(DATA, "threads-affiliate-queue.md")
OMNIBUS_BOARD = os.path.join(DATA, "sns-omnibus-board.md")
PAUSE_PATH = os.path.join(DATA, "social-upload-pause.json")
GUMROAD_PUB = os.path.join(DATA, "gumroad-publish.json")
GUMROAD_Q = os.path.join(DATA, "gumroad-queue.json")
FUNNEL_PATH = os.path.join(DATA, "sns-funnel.json")
LIVE_STATUS_PATH = os.path.join(DATA, "live-status.json")

THREADS_LIMIT = 500
THREADS_POST_URL = "https://www.threads.net/"
GUARD_KEY = "threads"
SETS_PER_DAY = 5
MARK_START = "<!-- THREADS-AFFILIATE:START -->"
MARK_END = "<!-- THREADS-AFFILIATE:END -->"

# ── 대가성 표기 (공정위 표시광고법) ────────────────────────────────────────────
# 쿠팡파트너스 필수 문구 — scripts/production_bank.CU_DISCLOSURE 와 같은 문장 그대로.
COUPANG_DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
GUMROAD_DISCLOSURE = "※ 자사 상품 판매 링크가 포함된 광고입니다(대가성 수수료 없음)."
TOOL_DISCLOSURE = "※ 자사 무료 도구 안내입니다(대가성 수수료 없음)."

KIND_LABEL = {
    "coupang": "쿠팡파트너스",
    "gumroad": "Gumroad 고서 오디오북",
    "donjul": "돈줄스캐너",
    "martpop": "마트팝 프로",
    "webtools": "무료 웹툴",
}

# 링크는 이 호스트만 쓴다(제휴·자사 상품·자사 무료 도구).
ALLOWED_LINK_HOSTS = ("link.coupang.com", "moneyarchivelab.gumroad.com",
                      "wewinjps.github.io", "litt.ly")

# 허위·과장 문구 0건 — 생성물 검사에서 하나라도 걸리면 그 세트는 게시하지 않는다.
EXAGGERATIONS = ("100%", "완벽", "최고", "최저가 보장", "1위", "대박", "무조건", "유일",
                 "절대", "만능", "즉시 효과", "부작용 없")
# 써 보지 않은 것을 '써 봤다'고 쓰지 않는다.
EXPERIENCE_CLAIMS = ("써봤", "써 보니", "사용해보니", "사용해 봤", "먹어봤", "입어봤", "가봤는데")
# '무조건' 등 데이터 훅에 들어 있는 단어를 질문형으로 자연스럽게 다듬는다(과장 문구 0건 유지).
HOOK_REPLACE = {"무조건": "무작정"}

PII_RX = (
    ("휴대폰", re.compile(r"010[-.\s]?9101[-.\s]?3262")),
    ("개인 메일", re.compile(r"wewinjps@(?:nate|gmail)\.com", re.I)),
    ("자택", re.compile(r"서대구로\s*8길|위즈덤\s*501")),
    ("주민번호", re.compile(r"\b\d{6}\s?-\s?\d{7}\b")),
    ("계좌", re.compile(r"349-0206-1524|7000-1858-7209")),
)

NOTE = ("Threads 제휴마케팅 1일 5세트 — ① 1줄 훅 → ② 비교·실사용 팁 → ③ 대가성 고지 포함 제휴 링크 첫 댓글. "
        "토큰(THREADS_ACCESS_TOKEN·THREADS_USER_ID)이 있으면 공식 Threads API 로 본문+첫 댓글 무인 게시, "
        "없으면 이 큐를 사람이 1클릭으로 올린다.")
RULE = ("허위·과장 0건 · 개인정보·개인 생활 0건 · 피클 홍보 0건 · 대가성 고지 필수 · "
        "하루 자동 상한 4건·최소 60분 간격(platform_rate_guard) · 가격은 확인일 표기 기준.")


# ─────────────────────────────────────────────────────────────────────────────
# 기본 유틸
# ─────────────────────────────────────────────────────────────────────────────
def now() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def today_kst(dt: datetime | None = None) -> str:
    return (dt or now()).astimezone(KST).strftime("%Y-%m-%d")


def load(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")


def _pick(seq, ordinal: int):
    return seq[int(ordinal) % len(seq)] if seq else ""


def _limit(text: str, limit: int = THREADS_LIMIT) -> str:
    t = re.sub(r"\n{3,}", "\n\n", str(text or "")).strip()
    if len(t) <= limit:
        return t
    return t[: limit - 1].rstrip() + "…"


def _safe_terms(text: str) -> str:
    t = str(text or "").strip()
    for k, v in HOOK_REPLACE.items():
        t = t.replace(k, v)
    return t


# ─────────────────────────────────────────────────────────────────────────────
# 데이터 원천 (링크·가격·상품은 저장소의 단일 원천에서만 읽는다)
# ─────────────────────────────────────────────────────────────────────────────
def _funnel() -> dict:
    d = load(FUNNEL_PATH, {}) or {}
    return d if isinstance(d, dict) else {}


def _verified_live() -> dict:
    """data/live-status.json 에서 HTTP 200 으로 확인된 자사 URL 만."""
    d = load(LIVE_STATUS_PATH, {}) or {}
    out: dict[str, str] = {}
    for t in d.get("targets") or []:
        if isinstance(t, dict) and t.get("ok") and str(t.get("status")) == "200":
            out[str(t.get("id") or "")] = str(t.get("url") or "")
    return out


def links() -> dict:
    """퍼널 링크 + 200 확인된 자사 도구 URL."""
    base = dict(_funnel().get("links") or {})
    live = _verified_live()
    base.setdefault("donjul", live.get("donjul-scanner") or "https://wewinjps.github.io/donjul-scanner/")
    base.setdefault("moneytools", live.get("moneytools") or "https://wewinjps.github.io/moneytools/")
    base.setdefault("tools", "https://wewinjps.github.io/nighthawk-command/live-tools/index.html")
    base.setdefault("martpop", "https://wewinjps.github.io/mart-pop-studio/")
    base.setdefault("gumroad", live.get("gumroad") or "https://moneyarchivelab.gumroad.com")
    base.setdefault("site", "https://wewinjps.github.io/nighthawk-command")
    base.setdefault("linktree", "https://litt.ly/moneyarchivelab")
    return base


def dk_products() -> list[dict]:
    """쿠팡파트너스 직구 상품 — production_bank.DK_PRODUCTS (실제 발급 링크가 있는 것만)."""
    try:
        import production_bank as PB
        items = [p for p in getattr(PB, "DK_PRODUCTS", [])
                 if isinstance(p, dict) and str(p.get("link") or "").startswith("https://")]
        if items:
            return items
    except Exception:                                        # noqa: BLE001
        pass
    return []


def gumroad_books() -> list[dict]:
    """Gumroad 에 실제 게시(ok·url)된 고서 오디오북 — 오디오북이 있는 상품 우선."""
    pub = load(GUMROAD_PUB, {}) or {}
    q = load(GUMROAD_Q, {}) or {}
    qmap = {str(x.get("id")): x for x in (q.get("items") or []) if isinstance(x, dict)}
    latest: dict[str, dict] = {}
    for it in pub.get("items") or []:
        if isinstance(it, dict) and it.get("ok") and it.get("url") and it.get("id"):
            latest[str(it["id"])] = it
    out: list[dict] = []
    for pid, it in latest.items():
        meta = qmap.get(pid) or {}
        title = str(it.get("title") or meta.get("title") or "").strip()
        out.append({
            "id": pid, "title": title, "url": str(it.get("url") or "").strip(),
            "price_cents": int(meta.get("price_cents") or it.get("price_cents") or 0),
            "tags": list(meta.get("tags") or []), "slug": str(meta.get("slug") or ""),
            "audiobook": ("오디오북" in title),
        })
    out.sort(key=lambda x: x["id"])
    audio = [x for x in out if x["audiobook"]]
    return audio or out


# ── Gumroad 고서 오디오북 카피 (data/gumroad-queue.json 설명에서 확인한 사실만) ──
BOOK_COPY = {
    "gb-walden": {
        "short": "월든",
        "hooks": (
            "월든, 끝까지 못 읽었다면 — 이번엔 '듣기'로 끝내보세요.",
            "바쁜 주에 독서를 포기했다면, 월든을 69분 오디오북으로 만나보세요.",
        ),
        "intro": "소로가 월든 호숫가에서 혼자 보낸 2년 2개월의 기록입니다.",
        "facts": (
            "원서 18장 핵심 문단을 옮긴 정선 완역 + 장마다 실전 해설",
            "54쪽 PDF·EPUB + 자연 성우 오디오북 24트랙(약 69분)",
            "원문 대조 24문장 · 4주 실천 노트 28문항 수록",
        ),
        "tags": "#월든 #소로 #고전 #오디오북",
    },
    "gb-meditations": {
        "short": "명상록",
        "hooks": (
            "흔들리는 순간 꺼내 볼 문장이 없다면 — 전장에서 쓴 12권의 노트.",
            "명상록은 동기부여 문장집이 아닙니다. 황제가 자기에게 쓴 노트입니다.",
        ),
        "intro": "마르쿠스 아우렐리우스가 전장에서 자기만을 위해 쓴 12권의 기록입니다.",
        "facts": (
            "핵심 단락을 옮긴 정선 완역 + 권마다 실전 해설",
            "42쪽 PDF·EPUB + 자연 성우 오디오북 18트랙(약 70분)",
            "원문 대조 24문장 · 4주 실천 노트 28문항 수록",
        ),
        "tags": "#명상록 #스토아 #고전 #오디오북",
    },
}


# ── 무료 웹툴 (moneytools 페이지·live-tools 페이지 설명에서 확인한 사실만) ──
WEBTOOLS: tuple[dict, ...] = (
    # ── 머니아카이브랩 무료 계산기 8종 (https://wewinjps.github.io/moneytools/) ──
    {"id": "wt-margin", "name": "마진·수수료 계산기", "url": "moneytools", "source": "무료 계산기 8종",
     "hooks": ("판매가에서 수수료 떼고 얼마 남는지, 계산기로 바로 나옵니다.",
               "가격 정하기 전에 '진짜 마진'부터 확인하세요."),
     "facts": ("판매가·원가·플랫폼 수수료를 넣으면 마진율과 손익분기 판매가를 계산",
               "가입 없이 · 서버 전송 없음 — 입력값은 브라우저 밖으로 나가지 않습니다"),
     "close": "가격표 붙이기 전에 한 번 돌려보세요.", "tags": "#마진계산 #무료계산기",
     "cta": "마진·수수료 계산기 무료로 쓰기"},
    {"id": "wt-delivery", "name": "배달앱 정산 계산기", "url": "moneytools", "source": "무료 계산기 8종",
     "hooks": ("배달앱 수수료·광고비·포장비 빼면 건당 얼마 남을까요?",
               "배달 주문은 늘었는데 통장이 그대로라면."),
     "facts": ("배달앱 수수료·광고비·포장비를 넣고 실제 입금액과 건당 순이익을 확인",
               "가입 없이 · 서버 전송 없음 — 입력값은 브라우저 밖으로 나가지 않습니다"),
     "close": "건당 순이익부터 숫자로 확인해 보세요.", "tags": "#배달앱정산 #무료계산기",
     "cta": "배달앱 정산 계산기 무료로 쓰기"},
    {"id": "wt-freelance", "name": "프리랜서 3.3%·부가세 계산기", "url": "moneytools", "source": "무료 계산기 8종",
     "hooks": ("견적서 쓸 때 3.3% 떼고 얼마 받는지 바로 나옵니다.",
               "세금은 나중에 떼고 놀라는 일이 없도록, 견적 전에 계산하세요."),
     "facts": ("3.3% 원천징수, 부가세 포함·별도, 실수령액을 한 번에 계산",
               "가입 없이 · 서버 전송 없음 — 입력값은 브라우저 밖으로 나가지 않습니다"),
     "close": "프로젝트 견적 내기 전에 써보세요.", "tags": "#프리랜서 #세금계산",
     "cta": "프리랜서 3.3%·부가세 계산기 무료로 쓰기"},
    {"id": "wt-loan", "name": "대출 상환·대환 계산기", "url": "moneytools", "source": "무료 계산기 8종",
     "hooks": ("원리금균등과 원금균등, 나란히 놓고 비교해 보세요.",
               "대환으로 아끼는 이자가 수수료보다 큰지 계산해 보세요."),
     "facts": ("원리금균등·원금균등을 비교하고 금리 인하·대환으로 아끼는 이자를 계산",
               "가입 없이 · 서버 전송 없음 · 결과는 참고용"),
     "close": "실제 조건은 해당 기관의 최신 기준을 확인하세요.", "tags": "#대출계산 #무료계산기",
     "cta": "대출 상환·대환 계산기 무료로 쓰기"},
    {"id": "wt-youtube", "name": "유튜브 수익 추정 계산기", "url": "moneytools", "source": "무료 계산기 8종",
     "hooks": ("조회수 1만이면 유튜브 수익이 얼마일까요? RPM으로 계산해 보세요.",
               "유튜브 시작 전에 '현실적인 기대치'부터 잡아보세요."),
     "facts": ("조회수와 RPM으로 예상 광고 수익을 계산(쇼츠는 별도 기준)",
               "가입 없이 · 서버 전송 없음 — 입력값은 브라우저 밖으로 나가지 않습니다"),
     "close": "목표 세우기 전에 한 번 계산해 보세요.", "tags": "#유튜브수익 #무료계산기",
     "cta": "유튜브 수익 추정 계산기 무료로 쓰기"},
    {"id": "wt-image", "name": "이미지 압축·리사이즈", "url": "moneytools", "source": "무료 계산기 8종",
     "hooks": ("블로그·스토어 이미지가 무겁다고 느리다면, 브라우저에서 바로 줄이세요.",
               "업로드 없이 이미지 용량 줄이는 도구, 무료입니다."),
     "facts": ("브라우저에서 바로 이미지를 줄이고 리사이즈",
               "업로드 없이 내 기기에서만 처리 — 입력값이 서버로 가지 않습니다"),
     "close": "상품 사진 올리기 전에 한 번 줄여보세요.", "tags": "#이미지압축 #무료도구",
     "cta": "이미지 압축·리사이즈 무료로 쓰기"},
    {"id": "wt-charcount", "name": "글자수·바이트 계산기", "url": "moneytools", "source": "무료 계산기 8종",
     "hooks": ("블로그·상품 상세에 몇 자 썼는지 헷갈린다면.",
               "공백 포함·제외, 바이트까지 한 번에 세어줍니다."),
     "facts": ("공백 포함·제외 글자수, 단어수, 바이트(EUC-KR/UTF-8)를 즉시 계산",
               "가입 없이 · 서버 전송 없음 — 입력값은 브라우저 밖으로 나가지 않습니다"),
     "close": "제목·상세 쓰기 전에 열어두세요.", "tags": "#글자수 #무료도구",
     "cta": "글자수·바이트 계산기 무료로 쓰기"},
    {"id": "wt-dday", "name": "D-day·날짜 계산기", "url": "moneytools", "source": "무료 계산기 8종",
     "hooks": ("마감일 앞두고 며칠 남았는지 헷갈린다면.",
               "두 날짜 사이 일수와 영업일 기준 기한, 바로 계산해 줍니다."),
     "facts": ("두 날짜 사이의 일수, D-day, 영업일 기준 기한을 계산",
               "가입 없이 · 서버 전송 없음 — 입력값은 브라우저 밖으로 나가지 않습니다"),
     "close": "공모전·마감 준비할 때 써보세요.", "tags": "#디데이 #무료도구",
     "cta": "D-day·날짜 계산기 무료로 쓰기"},
    # ── 무료 계산기·가이드 18종 (https://wewinjps.github.io/nighthawk-command/live-tools/index.html) ──
    {"id": "wt-unitprice", "name": "단위가격 비교 계산기", "url": "tools", "source": "무료 계산기·가이드 18종",
     "hooks": ("500g과 1kg, 뭐가 더 싼지 3초 만에 확인하세요.",
               "용량이 다르면 가격 비교가 안 되죠. 100g·100ml당으로 바꿔줍니다."),
     "facts": ("용량이 다른 두 상품을 100g·100ml당 단가로 환산해 비교",
               "매대에서 바로 판단할 때 쓰는 무료 도구 · 설치 없이 브라우저에서"),
     "close": "가격표 붙이기 전에 써보세요.", "tags": "#단위가격 #무료계산기",
     "cta": "단위가격 비교 계산기 무료로 쓰기"},
    {"id": "wt-bogo", "name": "1+1·2+1 행사 실단가 계산기", "url": "tools", "source": "무료 계산기·가이드 18종",
     "hooks": ("1+1이 정말 반값인지, 개당 단가로 확인하세요.",
               "행사 문구와 체감이 다를 때 계산해 보세요."),
     "facts": ("1+1·2+1 행사 문구별 실제 개당 단가와 할인율을 계산",
               "무료 · 설치 없이 브라우저에서 바로"),
     "close": "행사 POP 만들기 전에 확인해 보세요.", "tags": "#행사계산 #무료계산기",
     "cta": "1+1·2+1 행사 실단가 계산기 무료로 쓰기"},
    {"id": "wt-loss", "name": "로스 반영 발주량 계산기", "url": "tools", "source": "무료 계산기·가이드 18종",
     "hooks": ("청과·정육 발주, 버리는 양까지 넣어야 맞습니다.",
               "예상 판매량만큼만 발주하면 로스가 생깁니다."),
     "facts": ("예상 판매량과 로스율로 실제 발주량을 계산",
               "버리는 양을 미리 계산에 넣는 무료 도구 · 설치 없이 브라우저에서"),
     "close": "내일 발주량 정하기 전에 써보세요.", "tags": "#발주 #로스관리",
     "cta": "로스 반영 발주량 계산기 무료로 쓰기"},
    {"id": "wt-stockout", "name": "재고 소진일 계산기", "url": "tools", "source": "무료 계산기·가이드 18종",
     "hooks": ("이 재고 언제 떨어질까? 발주 시점을 미리 잡아두세요.",
               "현재 재고와 하루 판매량만 넣으면 소진일이 보입니다."),
     "facts": ("현재 재고와 하루 판매량으로 소진일과 발주 시점을 계산",
               "무료 · 설치 없이 브라우저에서 바로"),
     "close": "발주 주기 정할 때 기준으로 쓰세요.", "tags": "#재고관리 #발주",
     "cta": "재고 소진일 계산기 무료로 쓰기"},
    {"id": "wt-expiry", "name": "유통기한 D-day·판매 마감일 계산기", "url": "tools", "source": "무료 계산기·가이드 18종",
     "hooks": ("유통기한 남은 일수, 언제 할인을 시작할지 미리 계산하세요.",
               "제조일과 소비기한만 넣으면 할인 시작일이 나옵니다."),
     "facts": ("제조일과 소비기한으로 남은 일수·할인 시작 권장일·폐기 예정일을 계산",
               "무료 · 설치 없이 브라우저에서 바로"),
     "close": "매대 정리 전에 한 번 확인해 보세요.", "tags": "#유통기한 #매장관리",
     "cta": "유통기한 D-day 계산기 무료로 쓰기"},
    {"id": "wt-wage", "name": "알바 인건비 계산기", "url": "tools", "source": "무료 계산기·가이드 18종",
     "hooks": ("시급만 곱했는데 주휴수당을 놓쳤다면.",
               "알바생과 사장님 모두 같은 공식으로 인건비를 계산해 보세요."),
     "facts": ("시급·근무시간으로 주 급여·주휴수당·월 예상·사업주 부담을 계산",
               "무료 · 설치 없이 브라우저에서 바로"),
     "close": "근로계약서 쓰기 전에 확인해 보세요.", "tags": "#주휴수당 #인건비",
     "cta": "알바 인건비 계산기 무료로 쓰기"},
    {"id": "wt-cardfee", "name": "카드·플랫폼 수수료 정산 계산기", "url": "tools", "source": "무료 계산기·가이드 18종",
     "hooks": ("카드 결제 후 실제 입금액, 수수료 부가세까지 뺀 값인가요?",
               "결제액과 수수료율만 넣으면 실입금액이 나옵니다."),
     "facts": ("결제액과 수수료율로 실입금액을 계산(수수료 부가세 반영 실수수료율 포함)",
               "무료 · 설치 없이 브라우저에서 바로"),
     "close": "정산 대조할 때 써보세요.", "tags": "#수수료정산 #무료계산기",
     "cta": "카드·플랫폼 수수료 정산 계산기 무료로 쓰기"},
    {"id": "wt-roas", "name": "광고 수익성(ROAS) 계산기", "url": "tools", "source": "무료 계산기·가이드 18종",
     "hooks": ("광고비 써도 남는지부터 확인하고 집행하세요.",
               "광고비·매출·원가율만 넣으면 ROAS와 광고 후 마진이 나옵니다."),
     "facts": ("광고비·매출·원가율로 ROAS와 광고 후 마진을 계산",
               "손익분기 ROAS도 함께 계산 · 무료 · 설치 없이 브라우저에서"),
     "close": "광고 시작 전에 손익분기부터 잡아보세요.", "tags": "#광고관리 #ROAS",
     "cta": "광고 수익성(ROAS) 계산기 무료로 쓰기"},
    {"id": "wt-popfont", "name": "POP 글자 크기 계산기", "url": "tools", "source": "무료 계산기·가이드 18종",
     "hooks": ("몇 미터에서 읽히는 POP인지, 글자 크기부터 정하세요.",
               "가격 숫자 크기를 보는 거리로 계산해 드립니다."),
     "facts": ("보는 거리로 최소·권장·가격 숫자 크기를 mm로 계산",
               "매장 POP 제작 전에 확인하는 무료 도구 · 설치 없이 브라우저에서"),
     "close": "POP 뽑기 전에 확인해 보세요.", "tags": "#POP #매장도구",
     "cta": "POP 글자 크기 계산기 무료로 쓰기"},
    {"id": "wt-subscription", "name": "구독·멤버십 연간 비용 계산기", "url": "tools", "source": "무료 계산기·가이드 18종",
     "hooks": ("월 구독료 몇 천 원, 1년으로 바꾸면 얼마일까요?",
               "안 쓰는 구독 정리하면 1년에 얼마가 남을까요?"),
     "facts": ("월 구독료를 연간으로 바꾸고, 정리했을 때 1년에 얼마가 남는지 계산",
               "무료 · 설치 없이 브라우저에서 바로"),
     "close": "고정비 점검할 때 써보세요.", "tags": "#구독정리 #고정비",
     "cta": "구독·멤버십 연간 비용 계산기 무료로 쓰기"},
)


# ─────────────────────────────────────────────────────────────────────────────
# ① ② ③ 생성기 — 훅 → 비교·실사용 팁 → 첫 댓글(링크+대가성 고지)
# ─────────────────────────────────────────────────────────────────────────────
COUPANG_LEADS = (
    "같은 가격대라도 총액이 갈리는 건 이 세 줄을 안 봤기 때문입니다.",
    "이름만 보고 사면 놓치는 게 있어서, 결제 전에 확인할 세 줄만 적습니다.",
    "{cat} 직구는 화면에 보이는 가격보다 '무엇으로 나누느냐'가 먼저입니다.",
    "가격표 숫자보다 단가·표기가 먼저 보여야 총액이 안 새어 나갑니다.",
)
COUPANG_CLOSES = (
    "가격은 상품 페이지 기준 · 링크는 첫 댓글에",
    "가격·구성은 상품 페이지 기준 · 링크는 첫 댓글에",
)

DONJUL_HOOKS = (
    "관심 종목 차트를 하나씩 열어 보는 습관, 한 화면으로 바꿔보세요.",
    "시세·수급·기술 지표를 종목마다 따로 찾고 있었다면.",
    "종목 지표를 빨강·파랑 두 가지 색으로만 표시한다면 어떨까요?",
)
MARTPOP_HOOKS = (
    "동네 마트 특가 POP, 디자이너 없이 1분이면 붙입니다.",
    "오늘 들어온 특가, 가격표 뽑느라 저녁 다 보내고 있다면.",
    "마트 이름·품목·가격이 제일 크게 보이는 가격표, 0원으로 뽑습니다.",
)


def build_coupang(p: dict, ordinal: int) -> dict:
    hook = _safe_terms(str(p.get("hook") or f"{p.get('name', '')} — 결제 전에 확인할 세 가지"))
    crit = [str(x).strip() for x in (p.get("crit") or []) if str(x).strip()][:3]
    cat = str(p.get("cat") or "").split("·")[0].strip() or "직구"
    lead = _pick(COUPANG_LEADS, ordinal).replace("{cat}", cat)
    price = str(p.get("price") or "").strip()
    checked = str(p.get("checked") or "").strip()
    price_line = f"표기 가격: {price}" if price else "가격: 상품 페이지 기준"
    if checked:
        price_line += f" ({checked} 쿠팡 화면 기준)"
    bullets = "\n".join(f"· {c}" for c in crit)
    text = _limit("\n\n".join(x for x in [
        hook, lead, bullets, f"{price_line} · {_pick(COUPANG_CLOSES, ordinal)}", "#광고 #쿠팡파트너스",
    ] if x))
    link = str(p.get("link") or "")
    comment = _limit("\n".join([
        f"🔗 상품 링크 → {link}",
        "가격·배송·구성은 상품 페이지 기준이며 달라질 수 있습니다.",
        COUPANG_DISCLOSURE,
    ]))
    return {"kind": "coupang", "kind_label": KIND_LABEL["coupang"], "title": str(p.get("name") or "").strip(),
            "hook": hook, "text": text, "comment": comment, "link": link, "affiliate": True,
            "disclosure": COUPANG_DISCLOSURE, "source_id": str(p.get("id") or "")}


def build_gumroad(book: dict, ordinal: int) -> dict:
    pid = str(book.get("id") or "")
    copy = BOOK_COPY.get(pid)
    url = str(book.get("url") or "")
    cents = int(book.get("price_cents") or 0)
    price = f"${cents / 100:g}" if cents else ""
    if copy:
        hook = _safe_terms(_pick(copy["hooks"], ordinal))
        short = copy["short"]
        intro = copy["intro"]
        facts = list(copy["facts"])
        tags = copy["tags"]
    else:
        title = str(book.get("title") or "").strip()
        short = title.split("—")[0].strip() or title
        hook = _safe_terms(f"{short}, 오늘 한 번 끝내기 좋은 고전 오디오북.")
        intro = title
        facts = ["정선 완역·해설 + 오디오북 수록", "결제 즉시 다운로드", "가입·배송 대기 없음"]
        tags = "#고전 #오디오북"
    bullets = "\n".join(f"· {f}" for f in facts[:3])
    tail = f"판매 링크는 첫 댓글에{f' · {price}' if price else ''}"
    text = _limit("\n\n".join(x for x in [hook, intro, bullets, tail, f"#광고 {tags}"] if x))
    note = f"{price} · 결제 즉시 다운로드." if price else "결제 즉시 다운로드."
    comment = _limit("\n".join([
        f"🔗 {short} 구매 페이지 → {url}",
        GUMROAD_DISCLOSURE,
        note,
    ]))
    return {"kind": "gumroad", "kind_label": KIND_LABEL["gumroad"], "title": str(book.get("title") or "").strip(),
            "hook": hook, "text": text, "comment": comment, "link": url, "affiliate": False,
            "disclosure": GUMROAD_DISCLOSURE, "source_id": pid}


def build_donjul(ordinal: int) -> dict:
    url = str(links().get("donjul") or "")
    hook = _safe_terms(_pick(DONJUL_HOOKS, ordinal))
    bullets = "\n".join([
        "· 실시간 스캔 — 모멘텀·수급·기술적 지표를 한 화면에",
        "· 4대 점수와 차트·기업 재무를 종목별로",
        "· 빨강(모멘텀·돌파 관찰) / 파랑(과열·이탈 주의)으로만 표시",
        "· 결제·구독·광고 없는 0원",
    ])
    text = _limit("\n\n".join([
        hook,
        "돈줄스캐너는 돈이 흐르는 줄을 먼저 읽는 무료 주식분석기입니다.",
        bullets,
        "※ 참고용 정보이며 투자 권유가 아닙니다. 모든 판단과 책임은 이용자 본인에게 있습니다.",
        "#무료도구 #주식분석",
    ]))
    comment = _limit("\n".join([
        f"🔗 돈줄스캐너 무료로 열기 → {url}",
        TOOL_DISCLOSURE + " 참고용 정보이며 투자 권유가 아닙니다.",
    ]))
    return {"kind": "donjul", "kind_label": KIND_LABEL["donjul"], "title": "돈줄스캐너 — 무료 주식분석기",
            "hook": hook, "text": text, "comment": comment, "link": url, "affiliate": False,
            "disclosure": TOOL_DISCLOSURE, "source_id": "donjul"}


def build_martpop(ordinal: int) -> dict:
    url = str(links().get("martpop") or "")
    hook = _safe_terms(_pick(MARTPOP_HOOKS, ordinal))
    bullets = "\n".join([
        "· 가격 강조 틀 + 초신선 실사 사진",
        "· 일러스트 배경 틀 6종 · 카톡 전단지까지",
        "· 매장 POP는 1MB 이하 초고화질 JPEG",
        "· 0원 · 결제 정보 입력 없음",
    ])
    text = _limit("\n\n".join([
        hook,
        "마트팝 프로는 마트 이름·품목명·판매가가 가장 크게 나오는 가격표·POP 스튜디오입니다.",
        bullets,
        "오늘의 특가를 오늘 바로 붙여야 할 때 쓰세요.",
        "#마트 #POP #가격표",
    ]))
    comment = _limit("\n".join([
        f"🔗 마트팝 프로 무료로 열기 → {url}",
        TOOL_DISCLOSURE + " 0원 · 결제 정보 입력 없음.",
    ]))
    return {"kind": "martpop", "kind_label": KIND_LABEL["martpop"], "title": "마트팝 프로 — 매장 가격표·POP 스튜디오",
            "hook": hook, "text": text, "comment": comment, "link": url, "affiliate": False,
            "disclosure": TOOL_DISCLOSURE, "source_id": "martpop"}


def build_webtools(idea: dict, ordinal: int) -> dict:
    url = str(links().get(idea.get("url") or "moneytools") or "")
    name = str(idea.get("name") or "")
    hook = _safe_terms(_pick(idea.get("hooks") or (), ordinal))
    facts = list(idea.get("facts") or ())[:3]
    bullets = "\n".join(f"· {f}" for f in facts)
    text = _limit("\n\n".join(x for x in [
        hook,
        f"{name} — 머니아카이브랩 {idea.get('source') or '무료 계산기'} 중 하나입니다.",
        bullets,
        str(idea.get("close") or "가입 없이 바로 써보세요."),
        str(idea.get("tags") or "#무료도구"),
    ] if x))
    note = ("입력값은 서버로 전송되지 않습니다." if str(idea.get("url") or "") == "moneytools"
            else "설치 없이 브라우저에서 바로 계산합니다.")
    comment = _limit("\n".join([
        f"🔗 {idea.get('cta') or name} → {url}",
        TOOL_DISCLOSURE + " " + note,
    ]))
    return {"kind": "webtools", "kind_label": KIND_LABEL["webtools"], "title": f"{name} — 무료 웹툴",
            "hook": hook, "text": text, "comment": comment, "link": url, "affiliate": False,
            "disclosure": TOOL_DISCLOSURE, "source_id": str(idea.get("id") or "")}


# ─────────────────────────────────────────────────────────────────────────────
# 발행 전 자동 검사 — 하나라도 걸리면 게시하지 않는다
# ─────────────────────────────────────────────────────────────────────────────
def _host_of(url: str) -> str:
    s = str(url or "").strip().lower()
    if "//" not in s:
        return ""
    host = s.split("//", 1)[1].split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    return host.split("@")[-1].split(":")[0]


def validate_item(item: dict) -> list[str]:
    """생성된 1세트의 발행 전 검사 목록(빈 리스트 = 통과)."""
    problems: list[str] = []
    text = str(item.get("text") or "")
    comment = str(item.get("comment") or "")
    full = text + "\n" + comment
    kind = str(item.get("kind") or "")
    link = str(item.get("link") or "")
    if not text.strip():
        problems.append("본문 없음")
    if not comment.strip():
        problems.append("첫 댓글 없음")
    if len(text) > THREADS_LIMIT:
        problems.append(f"본문 {len(text)}자 > {THREADS_LIMIT}자")
    if len(comment) > THREADS_LIMIT:
        problems.append(f"첫 댓글 {len(comment)}자 > {THREADS_LIMIT}자")
    if not link.startswith("https://"):
        problems.append("제휴/안내 링크가 https 아님")
    host = _host_of(link)
    if not any(host == h or host.endswith("." + h) for h in ALLOWED_LINK_HOSTS):
        problems.append(f"허용되지 않은 링크 호스트({host or '?'})")
    if link and link not in comment:
        problems.append("첫 댓글에 링크 없음")
    if "\n\n" in text and len([p for p in text.split("\n\n") if p.strip()]) < 3:
        problems.append("본문 구조(훅·팁·마무리) 부족")
    # 대가성·광고 고지
    if kind == "coupang":
        if COUPANG_DISCLOSURE not in comment:
            problems.append("쿠팡파트너스 대가성 고지 누락")
        if "#광고" not in text:
            problems.append("본문 #광고 표기 누락")
    elif kind == "gumroad":
        if "판매 링크" not in comment or "광고" not in comment:
            problems.append("Gumroad 판매 링크·광고 표기 누락")
        if "#광고" not in text:
            problems.append("본문 #광고 표기 누락")
    else:
        if "대가성" not in comment and "광고" not in comment:
            problems.append("자사 도구 고지(대가성/광고) 누락")
    # 허위·과장 0건 · 체험 사칭 0건
    for w in EXAGGERATIONS:
        if w in full:
            problems.append(f"과장 문구({w})")
    for w in EXPERIENCE_CLAIMS:
        if w in full:
            problems.append(f"체험 사칭 문구({w})")
    # 주식분석기 — 투자권유 금지어·면책
    if kind == "donjul":
        if "매수" in full or "매도" in full:
            problems.append("주식분석기 금지어(매수/매도)")
        if "투자 권유가 아닙니다" not in full:
            problems.append("투자 권유 아님 면책 문구 누락")
    # 개인정보·개인 생활·피클 홍보
    for label, rx in PII_RX:
        if rx.search(full):
            problems.append(f"개인정보({label})")
    try:
        import content_policy as CP
        okp, whyp = CP.promo_block(full)
        if not okp:
            problems.append(f"금칙 문구({whyp})")
    except Exception as exc:                                 # noqa: BLE001
        problems.append(f"정책 검사 생략 불가({type(exc).__name__})")
    try:
        import security_gate as SG
        r = SG.scan(full, scope="commercial")
        if not r.get("ok"):
            kinds = ", ".join(sorted({str(f.get("kind") or "") for f in r.get("findings") or []}))
            problems.append(f"보안 게이트({kinds[:80]})")
    except Exception as exc:                                 # noqa: BLE001
        problems.append(f"보안 검사 생략 불가({type(exc).__name__})")
    return problems


# ─────────────────────────────────────────────────────────────────────────────
# 그날의 5세트 구성 (날짜로만 결정 — 재현 가능 · 날마다 다른 상품)
# ─────────────────────────────────────────────────────────────────────────────
def pick_specs(day: str) -> list[dict]:
    ordinal = date.fromisoformat(day).toordinal()
    dk = dk_products()
    books = gumroad_books()
    specs: list[dict] = []
    if dk:
        specs.append({"slot": 1, "kind": "coupang", "source": dk[ordinal % len(dk)]})
        # 두 번째 상품은 첫 상품과 절대 겹치지 않는 오프셋(4·o+7 ≡ 0 mod 18 해 없음)
        specs.append({"slot": 2, "kind": "coupang", "source": dk[(ordinal * 5 + 7) % len(dk)]})
    if books:
        specs.append({"slot": 3, "kind": "gumroad", "source": books[ordinal % len(books)]})
    specs.append({"slot": 4, "kind": ("donjul" if ordinal % 2 == 0 else "martpop"), "source": {}})
    specs.append({"slot": 5, "kind": "webtools", "source": WEBTOOLS[ordinal % len(WEBTOOLS)]})
    return specs


def build_item(day: str, spec: dict, ordinal: int) -> dict:
    kind = spec["kind"]
    src = spec.get("source") or {}
    if kind == "coupang":
        item = build_coupang(src, ordinal)
    elif kind == "gumroad":
        item = build_gumroad(src, ordinal)
    elif kind == "donjul":
        item = build_donjul(ordinal)
    elif kind == "martpop":
        item = build_martpop(ordinal)
    else:
        item = build_webtools(src, ordinal)
    stamp = day.replace("-", "")
    item.update({
        "id": f"tha-{stamp}-{int(spec['slot']):02d}-{item.get('source_id') or kind}",
        "day": day, "slot": int(spec["slot"]), "status": "대기",
        "created_at": _iso(), "posted_at": "", "posted_url": "", "media_id": "", "reply_id": "",
        "attempts": 0, "error": "",
    })
    item["problems"] = validate_item(item)
    return item


# ─────────────────────────────────────────────────────────────────────────────
# 큐(json·md) + 옴니버스 보드 섹션
# ─────────────────────────────────────────────────────────────────────────────
def _new_doc(day: str) -> dict:
    return {"schema": 1, "updated_at": _iso(), "day": day, "note": NOTE, "rule": RULE,
            "items": [], "archive": [], "log": []}


def ensure_day(day: str | None = None, force: bool = False, now_dt: datetime | None = None) -> dict:
    """그날의 5세트를 보장한다(같은 날은 한 번만 생성)."""
    day = day or today_kst(now_dt)
    q = load(QUEUE_PATH, {})
    if not isinstance(q, dict) or "items" not in q:
        q = _new_doc(day)
    if q.get("day") == day and q.get("items") and not force:
        q["auto"] = _auto_block()
        return q
    if q.get("items"):
        q.setdefault("archive", []).extend(q["items"])
        q["archive"] = (q.get("archive") or [])[-70:]
        q["items"] = []
    ordinal = date.fromisoformat(day).toordinal()
    q["schema"] = 1
    q["day"] = day
    q["items"] = [build_item(day, spec, ordinal) for spec in pick_specs(day)]
    q["auto"] = _auto_block()
    q["note"] = NOTE
    q["rule"] = RULE
    q["updated_at"] = _iso(now_dt)
    save(QUEUE_PATH, q)
    write_queue_md(q, now_dt=now_dt)
    sync_omnibus_board(q)
    return q


def _auto_block() -> dict:
    ready = threads_ready()
    return {"ready": ready, "mode": "auto" if ready else "queue", "daily_cap": 4, "gap_min": 60,
            "need": "" if ready else "THREADS_ACCESS_TOKEN·THREADS_USER_ID — Threads 앱 threads_basic·threads_content_publish 권한으로 사용자 토큰 발급 후 GitHub Secrets 등록(1회)"}


def _counts(items: list[dict]) -> dict:
    c = {"전체": len(items), "대기": 0, "게시됨": 0, "실패": 0, "검증실패": 0}
    for x in items:
        st = str(x.get("status") or "대기")
        if st in c:
            c[st] += 1
        if x.get("problems"):
            c["검증실패"] += 1
    return c


def write_queue_md(q: dict | None = None, now_dt: datetime | None = None) -> str:
    q = q if isinstance(q, dict) else (load(QUEUE_PATH, {}) or {})
    day = q.get("day") or today_kst(now_dt)
    items = q.get("items") or []
    c = _counts(items)
    ready = threads_ready()
    lines = [
        f"# 🧵 Threads 제휴 1클릭 큐 — {day} ({len(items)}세트)",
        "",
        f"- 갱신: {_iso(now_dt)} · 오늘 세트 {c['전체']} · 게시됨 {c['게시됨']} · 대기 {c['대기']} · 검증실패 {c['검증실패']}",
        ("- 자동 게시: ✅ 연결됨(THREADS_ACCESS_TOKEN·THREADS_USER_ID) — GitHub Actions에서 본문 + 첫 댓글 제휴 링크까지 100% 무인 게시."
         if ready else
         "- 자동 게시: 📋 1클릭 모드 — THREADS_ACCESS_TOKEN·THREADS_USER_ID 미연결. 토큰을 Secrets에 넣으면 같은 큐를 100% 무인 게시합니다."),
        "- 사용법: Threads 앱/웹 → 아래 [본문] 붙여넣기 → 게시 → 같은 글에 [첫 댓글] 붙여넣기(제휴 링크·대가성 고지 포함).",
        "- 안전: 하루 자동 상한 4건 · 최소 60분 간격 · 대가성 고지·허위과장 0건 자동 검사 · 개인정보 0건.",
        "",
    ]
    for i, it in enumerate(items, 1):
        status = str(it.get("status") or "대기")
        if it.get("posted_url"):
            status += f" · {it.get('posted_url')}"
        lines += [
            f"## {i}. [{it.get('kind_label')}] {it.get('title')}",
            f"- 상태: {status}",
            f"- 게시 화면: {THREADS_POST_URL}",
            f"- 링크(첫 댓글): {it.get('link')}",
            f"- 검증: {'통과' if not it.get('problems') else '⚠ ' + '; '.join(it['problems'])}",
            "",
            "[본문]",
            "```",
            str(it.get("text") or "").strip(),
            "```",
            "[첫 댓글]",
            "```",
            str(it.get("comment") or "").strip(),
            "```",
            "",
        ]
    md = "\n".join(lines).rstrip() + "\n"
    os.makedirs(os.path.dirname(QUEUE_MD), exist_ok=True)
    with open(QUEUE_MD, "w", encoding="utf-8") as f:
        f.write(md)
    return QUEUE_MD


def board_section(q: dict | None = None) -> str:
    """data/sns-omnibus-board.md 에 합치는 🧵 Threads 제휴 섹션(마커 포함)."""
    q = q if isinstance(q, dict) else (load(QUEUE_PATH, {}) or {})
    items = q.get("items") or []
    if not items:
        return ""
    day = q.get("day") or ""
    ready = threads_ready()
    lines = [
        MARK_START,
        f"## 🧵 Threads 제휴 1클릭 큐 — {day} (오늘 {len(items)}세트)",
        "",
        ("- 모드: ✅ 자동 게시 연결됨 — 본문 + 첫 댓글 제휴 링크 자동" if ready else
         "- 모드: 📋 1클릭 큐 — THREADS_ACCESS_TOKEN·THREADS_USER_ID 연결 시 100% 무인 게시"),
        f"- 상세 보드: `data/threads-affiliate-queue.md` · 게시 화면: {THREADS_POST_URL}",
        "- 방법: 아래 블록의 본문을 붙여넣어 게시 → 같은 글의 첫 댓글에 '— 첫 댓글 —' 아래를 붙여넣기(링크·대가성 고지 포함).",
        "",
    ]
    for i, it in enumerate(items, 1):
        lines += [
            f"### {i}. [{it.get('kind_label')}] {it.get('title')} — {it.get('status')}",
            f"- 링크(첫 댓글): {it.get('link')} · 게시 화면: {THREADS_POST_URL}",
            "```",
            str(it.get("text") or "").strip(),
            "",
            "— 첫 댓글 —",
            str(it.get("comment") or "").strip(),
            "```",
            "",
        ]
    lines.append(MARK_END)
    return "\n".join(lines) + "\n"


def sync_omnibus_board(q: dict | None = None) -> str:
    """옴니버스 보드에 Threads 제휴 섹션을 마커 안에서만 갈아끼운다(다른 채널 섹션 보존)."""
    sec = board_section(q)
    if not sec:
        return OMNIBUS_BOARD
    cur = ""
    if os.path.exists(OMNIBUS_BOARD):
        with open(OMNIBUS_BOARD, encoding="utf-8") as f:
            cur = f.read()
    if MARK_START in cur:
        pre = cur.split(MARK_START, 1)[0].rstrip()
        post = cur.split(MARK_END, 1)[1].lstrip("\n") if MARK_END in cur else ""
        new = (pre + "\n\n" if pre else "") + sec + (("\n" + post) if post.strip() else "")
    else:
        new = (cur.rstrip() + "\n\n" if cur.strip() else "") + sec
    os.makedirs(os.path.dirname(OMNIBUS_BOARD), exist_ok=True)
    with open(OMNIBUS_BOARD, "w", encoding="utf-8") as f:
        f.write(new.rstrip() + "\n")
    return OMNIBUS_BOARD


# ─────────────────────────────────────────────────────────────────────────────
# Threads API 게시 (공식 graph.threads.net · scripts/social_publish.py 재사용)
# ─────────────────────────────────────────────────────────────────────────────
def threads_ready(env: dict | None = None) -> bool:
    env = os.environ if env is None else env
    return bool(str(env.get("THREADS_ACCESS_TOKEN") or "").strip()
                and str(env.get("THREADS_USER_ID") or "").strip())


def _live_allowed(live: bool) -> tuple[bool, str]:
    if not live:
        return False, "시험(dry-run)"
    if os.environ.get("GITHUB_ACTIONS") == "true":
        return True, "GitHub Actions"
    if os.environ.get("NH_SOCIAL_ALLOW_LOCAL") == "1":
        return True, "로컬 예외(NH_SOCIAL_ALLOW_LOCAL=1)"
    return False, "러너 밖 — 실제 게시 안 함(확인은 --dry-run)"


def _guard_check(item: dict) -> dict:
    try:
        import platform_rate_guard as G
        cat = "coupang" if item.get("kind") == "coupang" else ""
        full = (item.get("text") or "") + "\n" + (item.get("comment") or "")
        return G.check(GUARD_KEY, title=item.get("title") or "", text=full,
                       source=str(item.get("id") or ""), url=str(item.get("link") or ""), category=cat)
    except Exception as exc:                                 # noqa: BLE001
        return {"ok": True, "reason": f"가드 생략({type(exc).__name__})", "remain": None}


def _guard_record(item: dict, url: str) -> None:
    try:
        import platform_rate_guard as G
        G.record(GUARD_KEY, item_id=str(item.get("id") or ""), title=item.get("title") or "",
                 text=item.get("text") or "", url=url, source=str(item.get("id") or ""))
    except Exception:                                        # noqa: BLE001
        pass


def publish_pending(live: bool = False, max_n: int = 1, day: str | None = None,
                    now_dt: datetime | None = None) -> dict:
    """오늘 세트를 보장한 뒤, 토큰이 있으면 대기 항목을 게시한다(본문 + 첫 댓글 링크)."""
    now_dt = now_dt or now()
    day = day or today_kst(now_dt)
    q = ensure_day(day, now_dt=now_dt)
    items = q.get("items") or []
    res = {"ok": True, "day": day, "mode": "queue", "live": False, "published": [], "skipped": [],
           "preview": [], "queue": len(items), "total": len(items), "ready": threads_ready()}
    if not threads_ready():
        res["reason"] = "THREADS_ACCESS_TOKEN·THREADS_USER_ID 미연결 — 1클릭 큐로 생성(자동 게시 안 함)"
        # 이미 오늘 큐가 파일로 있으면 다시 쓰지 않는다(30분 회차마다 갱신 시각만 바뀌는 churn 방지).
        # 새 날짜·파일 유실일 때만 생성한다(ensure_day 가 새 날짜는 이미 기록한다).
        board_txt = ""
        if os.path.exists(OMNIBUS_BOARD):
            with open(OMNIBUS_BOARD, encoding="utf-8") as f:
                board_txt = f.read()
        if not os.path.exists(QUEUE_MD):
            write_queue_md(q, now_dt=now_dt)
        if MARK_START not in board_txt:
            sync_omnibus_board(q)
        return res
    res["mode"] = "auto"
    if live and os.path.exists(PAUSE_PATH):
        res["ok"] = False
        res["reason"] = "업로드 일시중지(data/social-upload-pause.json)"
        return res
    allowed, why = _live_allowed(live)
    res["live"] = allowed
    res["live_reason"] = why
    pending = [x for x in items if str(x.get("status") or "대기") == "대기"]
    if not allowed:
        for it in pending[:max(1, int(max_n))]:
            g = _guard_check(it)
            res["skipped"].append({"id": it.get("id"), "why": "미리보기", "guard_ok": bool(g.get("ok")),
                                   "guard": g.get("reason") or ""})
            res["preview"].append({"id": it.get("id"), "title": it.get("title"), "text": it.get("text"),
                                   "comment": it.get("comment")})
        return res
    try:
        import social_publish as SP
    except Exception as exc:                                 # noqa: BLE001
        res["ok"] = False
        res["reason"] = f"social_publish 로드 실패({type(exc).__name__})"
        return res
    done = 0
    for it in pending:
        if done >= max(1, int(max_n)):
            break
        probs = list(it.get("problems") or [])
        if probs:
            res["skipped"].append({"id": it.get("id"), "why": "검증 실패: " + "; ".join(probs)})
            continue
        g = _guard_check(it)
        if not g.get("ok"):
            res["skipped"].append({"id": it.get("id"), "why": g.get("reason") or "가드 차단",
                                   "remain": g.get("remain")})
            break                                            # 하루 상한·간격 → 다음 회차
        try:
            r = SP.threads_publish(str(it.get("text") or ""), reply=str(it.get("comment") or ""))
        except Exception as exc:                             # noqa: BLE001 - 한 건 실패가 회차를 멈추지 않는다
            r = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:200]}
        it["attempts"] = int(it.get("attempts") or 0) + 1
        if r.get("ok"):
            it["status"] = "게시됨"
            it["posted_at"] = _iso(now_dt)
            it["posted_url"] = r.get("url") or ""
            it["media_id"] = r.get("media_id") or ""
            rep = r.get("reply") or {}
            it["reply_id"] = rep.get("reply_id") or ""
            if rep and not rep.get("ok"):
                it["error"] = "첫 댓글 자동 실패 — 첫 댓글을 직접 붙여넣으세요: " + str(rep.get("error") or "")[:120]
            else:
                it["error"] = ""
            q.setdefault("log", []).append({"at": it["posted_at"], "id": it.get("id"), "ok": True,
                                            "url": it["posted_url"]})
            res["published"].append({"id": it.get("id"), "url": it["posted_url"],
                                     "reply_ok": bool(rep.get("ok")) if rep else None})
            _guard_record(it, it["posted_url"] or str(it.get("link") or ""))
            done += 1
        else:
            it["error"] = str(r.get("error") or r.get("skipped") or "게시 실패")[:200]
            if int(it["attempts"]) >= 3:
                it["status"] = "실패"
            q.setdefault("log", []).append({"at": _iso(now_dt), "id": it.get("id"), "ok": False,
                                            "error": it["error"]})
            res["skipped"].append({"id": it.get("id"), "why": it["error"]})
            break                                            # 토큰 만료 등 공통 오류 — 다음 회차에 다시
    q["updated_at"] = _iso(now_dt)
    q["log"] = (q.get("log") or [])[-100:]
    q["auto"] = _auto_block()
    save(QUEUE_PATH, q)
    write_queue_md(q, now_dt=now_dt)
    sync_omnibus_board(q)
    return res


# ─────────────────────────────────────────────────────────────────────────────
# 현황
# ─────────────────────────────────────────────────────────────────────────────
def status(day: str | None = None) -> dict:
    day = day or today_kst()
    q = load(QUEUE_PATH, {}) or {}
    items = q.get("items") or [] if q.get("day") == day else []
    ready = threads_ready()
    return {
        "schema": 1, "updated_at": _iso(), "day": day, "auto_ready": ready,
        "mode": "auto" if ready else "queue",
        "need": "" if ready else _auto_block()["need"],
        "daily_cap": 4, "gap_min": 60,
        "total": len(items), "counts": _counts(items),
        "items": [{"id": x.get("id"), "slot": x.get("slot"), "kind": x.get("kind"),
                   "kind_label": x.get("kind_label"), "title": x.get("title"),
                   "status": x.get("status"), "link": x.get("link"),
                   "posted_url": x.get("posted_url") or ""} for x in items],
    }


def status_text(doc: dict | None = None) -> str:
    d = doc or status()
    c = d.get("counts") or {}
    lines = [f"[Threads 제휴] {d['day']} · 모드 {'✅ 자동(API)' if d.get('auto_ready') else '📋 1클릭 큐'} · "
             f"세트 {d.get('total', 0)} (대기 {c.get('대기', 0)} · 게시됨 {c.get('게시됨', 0)} · 검증실패 {c.get('검증실패', 0)})"]
    if not d.get("auto_ready"):
        lines.append(f"  필요: {d.get('need')}")
    for it in d.get("items") or []:
        mark = "✅" if it.get("status") == "게시됨" else "📋"
        lines.append(f"  {mark} {it.get('slot')}. [{it.get('kind_label')}] {it.get('title')} · {it.get('status')}")
    return "\n".join(lines)


def summary_md(doc: dict | None = None) -> str:
    d = doc or status()
    c = d.get("counts") or {}
    lines = ["## 🧵 Threads 제휴마케팅 — 오늘의 5세트", "",
             f"- 날짜: {d['day']} · 모드: {'자동(API)' if d.get('auto_ready') else '1클릭 큐'} · "
             f"게시됨 {c.get('게시됨', 0)}/{d.get('total', 0)} · 대기 {c.get('대기', 0)} · 검증실패 {c.get('검증실패', 0)}",
             "- 큐: `data/threads-affiliate-queue.md` · `data/sns-omnibus-board.md`", ""]
    for it in d.get("items") or []:
        lines.append(f"- {it.get('slot')}. [{it.get('kind_label')}] {it.get('title')} — {it.get('status')}")
    if not d.get("auto_ready"):
        lines.append(f"- 자동 게시에 필요한 것: {d.get('need')}")
    return "\n".join(lines) + "\n"


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────
def main() -> int:
    ap = argparse.ArgumentParser(description="🧵 Threads 제휴마케팅 — 매일 5세트 생성 · 첫 댓글 제휴 링크 · 무인 게시")
    ap.add_argument("--generate", action="store_true", help="오늘 5세트 생성(큐 json·md + 옴니버스 보드)")
    ap.add_argument("--force", action="store_true", help="오늘 세트가 있어도 다시 생성")
    ap.add_argument("--day", default="", help="기준 날짜 YYYY-MM-DD (기본: 오늘 KST)")
    ap.add_argument("--status", action="store_true", help="오늘 큐·자동/1클릭 현황")
    ap.add_argument("--board", action="store_true", help="큐 md + 옴니버스 보드 섹션 다시 쓰기")
    ap.add_argument("--dry-run", action="store_true", help="게시 계획만(게시 0건)")
    ap.add_argument("--live", action="store_true", help="토큰 있으면 실제 게시(Actions 안에서만)")
    ap.add_argument("--max", type=int, default=1, help="이번 실행 최대 게시 수(기본 1)")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    a = ap.parse_args()
    day = a.day or today_kst()

    if a.status:
        doc = status(day)
        print(status_text(doc))
        if a.summary:
            with open(a.summary, "a", encoding="utf-8") as f:
                f.write(summary_md(doc) + "\n")
        return 0
    if a.board:
        q = ensure_day(day)
        write_queue_md(q)
        sync_omnibus_board(q)
        print(f"[Threads 제휴] 큐 → {QUEUE_MD}")
        print(f"[Threads 제휴] 옴니버스 보드 → {OMNIBUS_BOARD}")
        return 0
    if a.dry_run or a.live:
        res = publish_pending(live=a.live, max_n=a.max, day=day)
        print(f"[Threads 제휴] {day} · 모드 {res['mode']} · 세트 {res['total']} · "
              f"게시 {len(res['published'])} · 건너뜀 {len(res['skipped'])}")
        if res.get("reason"):
            print(f"  · {res['reason']}")
        for p in res.get("published") or []:
            print(f"  ✅ {p['id']} → {p.get('url')}")
        for s in res.get("skipped") or []:
            print(f"  ⏭ {s.get('id')} — {str(s.get('why'))[:140]}")
        for p in res.get("preview") or []:
            print(f"  · 미리보기 {p['id']}: {str(p.get('text'))[:90].replace(chr(10), ' / ')}")
        if a.summary:
            with open(a.summary, "a", encoding="utf-8") as f:
                f.write(summary_md(status(day)) + "\n")
        return 0
    # 기본(/--generate): 오늘 5세트 보장 + 현황
    q = ensure_day(day, force=a.force)
    print(f"[Threads 제휴] {day} · 오늘 세트 {len(q.get('items') or [])}개 생성/확인 → {QUEUE_MD}")
    doc = status(day)
    print(status_text(doc))
    if a.summary:
        with open(a.summary, "a", encoding="utf-8") as f:
            f.write(summary_md(doc) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
