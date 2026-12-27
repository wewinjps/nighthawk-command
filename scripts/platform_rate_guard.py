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

# 표준 레이아웃 규칙(상단 이미지·팩트 분할·진입로·대가성 고지) — 규칙표·검증의 단일 원천은
# scripts/hero_layout.py 다. 여기서는 '발행 전에 막는' 단계로만 쓴다(2026-12-16 대표 지시 #41701).
try:
    import hero_layout as HL
except Exception:                                        # noqa: BLE001 - 없어도 한도 계산은 돈다
    HL = None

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
    # 2026-12-14 대표 지시: 네이버·티스토리는 "일 1~3건" 안전 상한 — 하루 3건까지(간격 30분 유지)
    "naver_blog": {"label": "네이버 블로그", "daily": 3, "gap_min": 30, "per_source": False, "group": "blog",
                   "why": "1일 1~3건 · 같은 글 재게시·복붙은 저품질 판정 · 실명·개인정보 0건"},
    "tistory": {"label": "티스토리", "daily": 3, "gap_min": 30, "per_source": False, "group": "blog",
                "why": "1일 1~2건 · 네이버 글과 제목·첫 문단을 다르게"},
    # 2026-12-13 대표 선택: Blogger 상한 2 → 4 (영문 원문만 · 하루 4편까지)
    "blogger": {"label": "Blogspot(영문)", "daily": 4, "gap_min": 60, "per_source": False, "group": "blog",
                "why": "영문 원문만 · 1편당 60분 간격 · 하루 4편(대표 승인 2026-12-13)"},
    "hashnode": {"label": "Hashnode", "daily": 1, "gap_min": 120, "per_source": False, "group": "blog",
                 "why": "개발 글 커뮤니티 — 하루 1편, 원문 재작성·캐노니컬"},
    # 2026-12-27 21:23 대표 지시 #72281: 빈 템플릿 헛발행 즉시 중지 — 완제품 승인 전 0건.
    #   (2026-12-24 08:11 보정으로 1/일 유지하던 것을 12-27 0건 중단으로 대체)
    #   근거: 12-27 글(중고거래 사기 예방…)은 요약·본문 문장 중복 복붙 + 수익 링크 0개 헛발행.
    "devto": {"label": "DEV.to", "daily": 0, "gap_min": 120, "per_source": False, "group": "blog",
              "paused": True,
              "paused_reason": "2026-12-27 대표 지시 #72281: 빈 템플릿 헛발행 중지 — 완제품 승인 전 0건 유지",
              "why": "0건/일 중단 — 빈 껍데기 템플릿 덤프(요약·본문 중복 복붙·수익 링크 0개) 차단(2026-12-27 대표 지시 #72281)"},
    "medium": {"label": "Medium", "daily": 1, "gap_min": 60, "per_source": False, "group": "blog",
               "why": "하루 1편 · Partner Program 은 정산 국가 확인 뒤"},
    # ── 숏폼·SNS ──
    # 2026-12-13 대표 선택: 인스타 상한 2 → 3 (같은 캡션·해시태그 세트 반복은 계속 금지)
    # 2026-12-24: 레인 상한 — crosspost(컨셉 카드)가 새벽에 3건을 다 써서 쿠팡 릴스 #2~#5 가 이틀째 못 올라갔다.
    #   crosspost 2건 상한 + 다른 레인 합계 2건 상한(reserved_lanes: 쿠팡 릴스 1자리 예약) → 쿠팡 릴스 몫 1건 확보(총 상한 3건은 그대로).
    "instagram": {"label": "인스타그램(릴스)", "daily": 3, "gap_min": 120, "per_source": False, "group": "shortform",
                  "lane_caps": {"crosspost": 2},
                  "reserved_lanes": {"coupang_reel": 1},
                  "why": "상한 3건(대표 승인 2026-12-13) · 2시간 간격 · 같은 캡션·해시태그 세트 반복 금지 · crosspost 레인 2건 상한(쿠팡 릴스 몫 1건 확보)"},
    "tiktok": {"label": "틱톡", "daily": 3, "gap_min": 120, "per_source": False, "group": "shortform",
               "why": "상한 3건 · 타 계정 영상 재업로드 금지"},
    "youtube": {"label": "유튜브(쇼츠 포함)", "daily": 1, "gap_min": 240, "per_source": False, "group": "video",
                "why": "채널당 1일 1편 · 같은 영상 재업로드 금지"},
    # ── 유튜브 4채널 컨셉 자동화(scripts/yt_channels.py) — 채널별 1일 1편 ──
    "youtube_happytree_music": {"label": "유튜브(해피트리Music)", "daily": 1, "gap_min": 240, "per_source": False,
                                "group": "video", "why": "채널당 1일 1편 · 음악 전량 통합(수면·힐링 앰비언트 + 3~4분 창작곡 + 리릭 비디오)"},
    "youtube_elysian": {"label": "유튜브(Elysian)", "daily": 1, "gap_min": 240, "per_source": False,
                        "group": "video", "why": "채널당 1일 1편 · 실버버튼 도전 글로벌 AI 반전·미스터리 숏폼(25~40초·영문+다국어 자막)"},
    "youtube_maeum": {"label": "유튜브(마음백과)", "daily": 1, "gap_min": 240, "per_source": False,
                      "group": "video", "why": "채널당 1일 1편 · 심리·관계 숏폼"},
    # 2026-12-14 대표 지시: 핀은 하루 4건까지 — 단, 연결 URL 이 실제로 200 으로 열릴 때만 등록
    "pinterest": {"label": "핀터레스트", "daily": 4, "gap_min": 20, "per_source": False, "group": "pin",
                  "why": "1일 4건 이내 · 연결 URL 200 확인 후에만 핀 등록 · 같은 이미지 반복 핀은 스팸 판정"},
    "sns": {"label": "스레드·X·페이스북", "daily": 4, "gap_min": 60, "per_source": False, "group": "sns",
            "why": "계정당 1일 2~4건 · 동일 문구 반복 트윗 금지"},
    "x": {"label": "X(트위터)", "daily": 4, "gap_min": 60, "per_source": False, "group": "sns", "why": "1일 2~4건"},
    "threads": {"label": "스레드", "daily": 4, "gap_min": 60, "per_source": False, "group": "sns", "why": "1일 2~4건"},
    # 2026-12-13 대표 지시 "오늘 가능한 건 다 올려라" → 페이스북 4 → 6 (60분 간격 유지)
    # 2026-12-14 대표 지시: 페이스북 6건 상한 유지, 간격은 60분 → 120분(최소 2시간+)으로 늘린다.
    "facebook": {"label": "페이스북", "daily": 6, "gap_min": 120, "per_source": False, "group": "sns",
                 "why": "1일 6건(대표 승인 2026-12-13) · 최소 2시간 간격(2026-12-14) · 같은 본문 2회 게시 금지"},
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
    "telegraph": {"label": "Telegraph(무료 공개)", "daily": 0, "gap_min": 20, "per_source": True, "group": "blog",
                  "paused": True,
                  "paused_reason": "2026-12-24 대표 승인: 무유입 페이지 대량 발행 중단(최근 7일 55건 중 47건 헛일)",
                  "why": "무유입 중단(0건/일) — 검색·구매 유입 거의 없는 페이지 대량 발행 중단(2026-12-24 대표 승인)"},
    # 2026-12-27 21:23 대표 지시 #72281: 빈 템플릿 헛발행 즉시 중지 — 완제품 승인 전 0건.
    #   (2026-12-24 08:11 보정으로 1/일 유지하던 것을 12-27 0건 중단으로 대체)
    #   근거: 12-27 페이지(연금저축·IRP…)는 계산기·파일·구매 링크 0개 빈 껍데기 + 조사 깨짐·복붙 문구.
    "cloudflare_pages": {"label": "Cloudflare Pages(무료 정적 블로그)", "daily": 0, "gap_min": 120, "per_source": True, "group": "blog",
                         "paused": True,
                         "paused_reason": "2026-12-27 대표 지시 #72281: 빈 템플릿 헛발행 중지 — 완제품 승인 전 0건 유지",
                         "why": "0건/일 중단 — 계산기·파일·구매 링크 0개 빈 껍데기 템플릿(조사 깨짐·복붙 문구) 차단(2026-12-27 대표 지시 #72281)"},
    "indexnow": {"label": "IndexNow(색인 핑)", "daily": None, "gap_min": 0, "per_source": True, "group": "index",
                 "why": "검색엔진 색인 알림 — 새 URL만, 같은 URL 하루 1회(과다 핑은 무시됨)"},
    # ── 게시가 아닌 작업(가입·링크·점검) ──
    "admin": {"label": "사이트 작업(가입·링크·점검)", "daily": 8, "gap_min": 0, "per_source": False, "group": "admin",
              "why": "게시가 아닌 준비 작업 — 하루 8건까지 묶어서 처리"},
}

# ── 채널 소유권 — 4대 주체 동종 카테고리 분담 (2026-12-14 대표 지시) ─────────────
#   "그애들 일을 동종카테고리별로 나눠서 업무분담 시키고 … 제재없도록 각사이트맞게 잘 분배"
#   한 채널은 한 주체만 쓴다. 두 주체가 같은 계정에 올리면 같은 문구·같은 시간대 도배로
#   잡혀 계정이 죽는다. 그래서 소유권을 표로 못 박고, check(actor=...) 로 어긋난 발행을
#   실행 단계에서 막는다(문서 규칙이 아니라 실행 규칙).
#     dawn    = 🦅 새벽 — 대량 생산·웹 배포·레이더
#     faith   = 🤖 믿음 — 품질 게이트·주제 선별·장문 칼럼
#     night   = 🛰 나이트 — 외부 제휴 유입·전환 동선·고단가 외주/펀딩
#     captain = 🦸 캡틴 — 실전 응대·개별 앱 섹터·기획서 초안
OWNER: dict[str, str] = {
    # 2026-12-16 대표 지시 — "캡틴(상용화)를 제외한 4종은 컨텐츠를 분야별 나눠 배정, 집중모드".
    #   채널 소유권의 단일 진실 원천은 scripts/field_budget.py 다(여기서 숫자를 따로 정하지 않는다).
    #   대빵=스토어 / 믿음=글·색인 / 나이트호크=영상·숏팜·제휴 / 새벽엔진=접수·제안·운영
}

# 채널별 실행 주체 — '누가 버튼/API 를 실제로 누르는가'. 자동화는 문안·한도까지.
EXEC: dict[str, str] = {
    "blogger": "자동(Blogger API)", "telegraph": "자동(공개 API)", "devto": "자동(API)",
    "hashnode": "자동(API)", "cloudflare_pages": "자동(Pages Direct Upload API)", "medium": "피클(로그인)", "youtube": "자동(YouTube API)",
    "youtube_happytree_music": "자동(YouTube API)", "youtube_elysian": "자동(YouTube API)",
    "youtube_maeum": "자동(YouTube API)", "indexnow": "자동(핑)",
    "naver_blog": "피클(로그인)", "tistory": "피클(로그인)",
    "instagram": "자동(Graph API)", "facebook": "자동(Graph API)", "threads": "자동(토큰 대기)",
    "x": "피클(로그인)", "sns": "자동(공식 API)", "tiktok": "피클(앱)", "pinterest": "자동(API)",
    "store": "피클(로그인)", "smartstore": "피클(로그인)", "email": "피클(승인 뒤)",
    "contest": "피클(접수·서명)", "admin": "피클",
}

OWNER_NAME = {"daebbang": "대빵", "faith": "믿음", "nighthawk": "나이트호크", "dawn": "새벽엔진"}
OWNER_EMOJI = {"daebbang": "📦", "faith": "🤖", "nighthawk": "🛰", "dawn": "🌅"}

# 분야 예산(하루 10건 × 4분야 = 40건) — scripts/field_budget.py 가 원본.
#   발행 단계에서도 같은 예산을 본다: 만들 때 10건, 올릴 때 10건이 어긋나지 않게 한다.
try:
    import field_budget as FB
    OWNER.update(FB.OWNER)
    ACTOR_DAILY = FB.DAILY_PER_FIELD
except Exception:                                    # noqa: BLE001 - 예산 모듈이 없어도 채널 한도는 돈다
    FB = None
    ACTOR_DAILY = 10

# 유튜브 4채널 성격 엄격 분리 — 다른 채널의 주제(ban)가 섞이면 그 채널에 올리지 않는다.
PERSONA: dict[str, dict] = {
    "youtube": {"channel": "Haebom Studio",
                "primary": "공모전·출품·수상·도전 (TOP50 생산성·재테크 시리즈는 교체 전까지 허용)",
                "ban": ["수면 음악", "힐링 앰비언트", "책 요약", "북토크"]},
    "youtube_happytree_music": {"channel": "해피트리Music",
                                "primary": "수면·집중·명상 앰비언트 + 3~4분 창작곡 + 리릭 비디오 (100% 영문, 음악 통합)",
                                "ban": ["공모전", "지원금", "책 요약", "재테크 수익률"]},
    "youtube_elysian": {"channel": "Elysian Healing Music",
                        "primary": "글로벌 AI 반전·미스터리 & 임팩트 숏폼 (영문 메인 + 다국어 자막, 7비트 반전 루프)",
                        "ban": ["공모전", "지원금", "책 요약", "수면 유도"]},
    "youtube_maeum": {"channel": "마음백과",
                      "primary": "생활심리·책 숏츠 (요약·해설 자체 작성, 원문 복제 0)",
                      "ban": ["수면 음악", "힐링 앰비언트", "감성 BGM", "공모전 접수"]},
}

# 대기열·외부 발행에서 쓰는 별칭 → CAPS 키
ALIAS = {
    "blog": "naver_blog", "content": "naver_blog", "none": "admin", "": "admin",
    "affiliate": "naver_blog", "growth": "email", "shortform": "instagram",
    "youtube_haebom": "youtube", "haebom": "youtube", "youtube_shorts": "youtube",
    "yt": "youtube", "pin": "pinterest", "fb": "facebook", "ig": "instagram",
    "yt_happytree": "youtube_happytree_music", "yt_elysian": "youtube_elysian",
    "yt_maeum": "youtube_maeum", "blogspot": "blogger", "twitter": "x",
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
    # 담당 주체·실행 주체·채널 성격을 한 번에 보여 준다(대시보드·검사기가 같이 쓴다)
    out["owner"] = OWNER.get(k, "")
    out["owner_name"] = OWNER_NAME.get(out["owner"], "")
    out["owner_emoji"] = OWNER_EMOJI.get(out["owner"], "")
    out["exec"] = EXEC.get(k, "")
    if k in PERSONA:
        out["persona"] = PERSONA[k]
    # 채널별 '이미지·링크·고지' 허용 규정 — 화면·발행 전 검사가 같은 표를 본다.
    if HL is not None:
        try:
            r = HL.rules(k)
            out["format"] = {kk: r[kk] for kk in ("image", "image_link", "body_link",
                                                  "disclosure", "cta", "html")}
        except Exception:                                # noqa: BLE001
            pass
    return out


# ── 발행 전 검사 도구 — 사이트별로 다른 제재 사유를 코드로 잡는다 ────────────────
_PII = [
    ("휴대폰 번호", re.compile(r"\b01[016789][-\s]?\d{3,4}[-\s]?\d{4}\b")),
    ("이메일 주소", re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")),
    ("주민등록번호", re.compile(r"\b\d{6}\s?-\s?\d{7}\b")),
    ("계좌번호", re.compile(r"\b\d{2,6}-\d{2,6}-\d{4,8}\b")),
    ("실명", re.compile(r"장평세|김하늘")),
    ("상세주소", re.compile(r"대구광역시\s*\S*구\s*\S*로\s*\d|서대구로\s*8길|위즈덤\s*\d")),
]
_BLOCK_TAGS = ("div", "section", "article", "table", "ul", "ol", "blockquote", "figure")


def pii_hits(text: str) -> list[str]:
    """실명·개인정보 0건 검사 — 블로그·장문 채널은 하나라도 있으면 발행하지 않는다."""
    t = str(text or "")
    return [kind for kind, rx in _PII if rx.search(t)]


def html_lint(text: str) -> tuple[bool, str]:
    """Blogger HTML 정상 렌더링 검사 — script/이벤트핸들러와 태그 불균형을 잡는다.

    블로그는 HTML 보기로 붙여넣기 때문에 닫히지 않은 <div> 하나로 본문 전체가
    깨져 보인다. 그 상태로 올리면 '빈 글'로 읽혀 품질이 떨어지고 반복되면 스팸 신호다.
    """
    t = str(text or "")
    low = t.lower()
    if "<script" in low:
        return False, "<script> 태그 포함 — Blogger 본문에 넣으면 저장이 막히거나 깨짐"
    if re.search(r"\son[a-z]+\s*=", low):
        return False, "on* 이벤트 핸들러 포함 — 본문에서 제거"
    if "javascript:" in low:
        return False, "javascript: 링크 포함 — 일반 https 링크로 바꿔야 함"
    for tag in _BLOCK_TAGS:
        opens = len(re.findall(rf"<{tag}(?:\s[^>]*)?>", low))
        closes = len(re.findall(rf"</{tag}\s*>", low))
        if opens != closes:
            return False, f"<{tag}> 태그 불균형(열림 {opens} · 닫힘 {closes}) — 렌더링 깨짐"
    return True, ""


def url_status(url: str, timeout: float = 8.0) -> tuple[int, str]:
    """연결 URL 이 실제로 열리는지 확인한다(핀은 200 만). 외부 라이브러리 없이 urllib."""
    u = str(url or "").strip()
    if not re.match(r"^https?://", u):
        return 0, "http(s) 주소가 아님"
    try:
        import urllib.request
        req = urllib.request.Request(u, method="GET", headers={"User-Agent": "nighthawk-guard/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:      # noqa: S310 - 공개 페이지만
            return int(getattr(r, "status", 200) or 200), ""
    except Exception as exc:                                  # noqa: BLE001
        code = getattr(exc, "code", 0) or 0
        return int(code), f"{type(exc).__name__}: {exc}"[:120]


def persona_verdict(c: dict, title: str, text: str) -> tuple[bool, str]:
    """유튜브 4채널 성격 분리 — 다른 채널 주제가 섞이면 그 채널엔 올리지 않는다."""
    p = c.get("persona")
    if not isinstance(p, dict):
        return True, ""
    hay = f"{title} {text}".lower()
    for word in (p.get("ban") or []):
        if str(word).lower() in hay:
            return False, (f"{p.get('channel') or c['label']} 성격과 다름 — '{word}' 주제는 이 채널 것이 아님"
                           f"(채널별 성격 엄격 분리)")
    return True, ""


def _title_seen(days: dict, title: str, ck: str) -> bool:
    """최근 30일 같은 제목이 이미 나갔는지 — Blogger 도배 판정 방지."""
    t = _norm_text(title)[:80]
    if not t:
        return False
    for _day, rows in (days or {}).items():
        for i in (((rows or {}).get(ck) or {}).get("items") or []):
            if isinstance(i, dict) and _norm_text(str(i.get("title") or ""))[:80] == t:
                return True
    return False


def _norm_text(text: str) -> str:
    """지문용 정규화 — 띄어쓰기·문장부호·이모지를 걷어내고 글자만 남긴다."""
    t = re.sub(r"https?://\S+", " ", str(text or ""))
    t = re.sub(r"[^0-9A-Za-z가-힣]+", "", t)
    return t.lower()


def fp(title: str, text: str = "") -> str:
    """같은 문구 판정용 지문(앞 700자 기준)."""
    return hashlib.sha1(_norm_text(f"{title} {text[:700]}")[:700].encode("utf-8")).hexdigest()[:16]


# ── 최근 N일 중복 게시 차단 (2026-12-27) ──────────────────────────────────────
#   같은 카드(스크립트 id)나 같은 문구가 최근 7일 안에 이 채널에 이미 나갔으면 다시 올리지 않는다.
#   (하루가 바뀌면 다시 올라가던 것까지 막는다 · 다른 레인이 같은 카드를 다시 올리는 것도 막는다)
DUP_DAYS = 7
# 카드 스크립트 id 토큰: ht-07 · hb-01 · ely-02 · mb-nvc-1214-43 …
_CARD_TOKEN_RX = re.compile(r"(?:^|[:\-])((?:ht|hb|ely)-\d+|mb-(?:[a-z0-9]+-)*\d+(?:-\d+)*)(?=[:\-]|$)")


def card_tokens(ident: str) -> set[str]:
    """'happytree_music:ht-07' · 'omni-ytc-happytree-music-ht-07-oog5sdabe' 에서 카드 id(ht-07 등)를 뽑는다."""
    s = str(ident or "").strip().lower()
    if not s:
        return set()
    out = set(m.group(1) for m in _CARD_TOKEN_RX.finditer(s))
    if ":" in s:
        tail = s.split(":")[-1]
        if len(tail) >= 4:                    # '04' 같은 짧은 해시 번호는 토큰 으로 안 쓴다
            out.add(tail)
    return out


def same_card(a: str, b: str) -> bool:
    """두 기록의 id 가 같은 카드인가 — 같거나, 한쪽 카드 id 토큰이 다른 쪽 id 에 들어 있으면 같은 카드."""
    a, b = str(a or "").strip().lower(), str(b or "").strip().lower()
    if not a or not b:
        return False
    if a == b:
        return True
    ta, tb = card_tokens(a), card_tokens(b)
    if ta & tb:
        return True
    for x, y in ((a, b), (b, a)):
        sid = x.split(":")[-1] if ":" in x else x
        if len(sid) >= 4 and (f"-{sid}-" in y or y.endswith("-" + sid)):
            return True
    return False


def _recent_posted(d: dict, key: str, days: int = DUP_DAYS) -> list[dict]:
    """최근 N일(오늘 포함) 이 채널에 올라간 기록 — 각 항목에 _day 를 붙여 돌려준다."""
    ck = norm_key(key)
    cutoff = (now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    out: list[dict] = []
    for day, rows in (d.get("days") or {}).items():
        if str(day) < cutoff:
            continue
        row = (rows or {}).get(ck) or {}
        for i in row.get("items") or []:
            if isinstance(i, dict):
                out.append({**i, "_day": str(day)})
    return out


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


def field_usage(d: dict | None = None, day: str | None = None) -> tuple[dict, str]:
    """오늘 분야별로 실제 올라간 건수 — 장부(platform-rate-guard.json)의 채널 기록을 분야로 묶는다.

    돌려주는 값: ({"daebbang": 3, ...}, 규칙 설명). 숫자는 장부에만 있다(지어내지 않는다).
    """
    d = d if isinstance(d, dict) else load_ledger()
    day = day or today()
    rows = (d.get("days") or {}).get(day) or {}
    out = {k: 0 for k in OWNER_NAME}
    for ch, row in rows.items():
        if not isinstance(row, dict):
            continue
        owner = OWNER.get(norm_key(ch))
        if owner:
            out[owner] = out.get(owner, 0) + int(row.get("count") or 0)
    return out, f"분야별 하루 {ACTOR_DAILY}건 상한(장부 기준)"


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
          d: dict | None = None, *, actor: str = "", category: str = "",
          url: str = "", verify_url: bool | None = None, media: str = "", lane: str = "") -> dict:
    """지금 이 채널에 이 카드를 '올려도 되는가'를 판정한다.

    돌려주는 값
      ok        지금 올릴 수 있으면 True
      reason    막혔을 때 이유(화면·보고에 그대로 쓴다)
      used/cap  오늘 사용량 / 상한
      remain    남은 건수
      next_at   간격 때문에 막혔을 때 다음 가능 시각
      owner     이 채널 담당 주체(있으면) — actor 를 주면 담당이 아닐 때 막는다
      rules     이번 판정에서 실제로 돌린 규칙과 결과(증거)
    """
    d = d if isinstance(d, dict) else load_ledger()
    c = cap(key)
    u = usage(d, c["key"])
    out = {"key": c["key"], "label": c["label"], "used": u["count"], "cap": c["daily"],
           "remain": None, "ok": True, "reason": "", "next_at": "",
           "owner": c.get("owner", ""), "owner_name": c.get("owner_name", ""),
           "exec": c.get("exec", ""), "rules": [], "warnings": []}

    def stop(rule: str, why: str) -> dict:
        out["rules"].append({"rule": rule, "ok": False, "why": why})
        out["ok"] = False
        out["reason"] = why
        return out

    # 0-a) 중단(paused / daily 0) — 무유입 페이지 대량 발행 0건(2026-12-24 대표 승인)
    if c.get("paused") or (c["daily"] is not None and int(c["daily"]) <= 0):
        out["paused"] = True
        out["cap"] = 0
        out["remain"] = 0
        return stop("paused", c.get("paused_reason") or "발행 중단(일일 상한 0건)")

    # 0) 채널 소유권 — 한 채널은 한 주체만. 담당이 아닌 주체가 올리려 하면 막는다.
    if actor:
        want = norm_actor(actor)
        if c.get("owner") and want and want != c["owner"]:
            return stop("owner", f"이 채널 담당은 {c.get('owner_name') or c['owner']} — "
                                 f"{OWNER_NAME.get(want, actor)} 중복 발행 금지(동종 카테고리 분담)")
        out["rules"].append({"rule": "owner", "ok": True, "why": f"담당 {c.get('owner_name')}"})
        # 0-b) 분야별 하루 10건 — 만드는 양(생산)과 올리는 양(발행)을 같은 예산으로 센다.
        field_used, _rule = field_usage(d)
        if want and want in field_used and field_used[want] >= ACTOR_DAILY:
            return stop("field_cap", f"{OWNER_NAME.get(want, want)} 오늘 {ACTOR_DAILY}건 달성"
                                     f"({field_used[want]}건) — 더 올리지 않고 내일로 넘긴다")
        out["rules"].append({"rule": "field_cap", "ok": True,
                             "why": f"{OWNER_NAME.get(want, want)} {field_used.get(want, 0)}/{ACTOR_DAILY}"})

    # 1) 하루 상한
    if c["daily"] is not None:
        out["remain"] = max(0, int(c["daily"]) - u["count"])
        if u["count"] >= int(c["daily"]):
            return stop("daily_cap", f"오늘 상한 도달({u['count']}/{c['daily']}건) — 내일 다시")
        out["rules"].append({"rule": "daily_cap", "ok": True, "why": f"{u['count']}/{c['daily']}"})

    # 1-b) 같은 채널 안 레인별 상한 — 한 레인이 하루 몫을 다 먹지 않게 한다(인스타 crosspost 2건 → 쿠팡 릴스 몫 1건 확보)
    lane_caps = c.get("lane_caps") or {}
    lane_k = str(lane or "").strip().lower()
    if lane_k:
        out["lane"] = lane_k
    if lane_k and lane_k in lane_caps:
        used_lane = sum(1 for i in u["items"]
                        if isinstance(i, dict) and str(i.get("lane") or "").strip().lower() == lane_k)
        out["lane_cap"] = int(lane_caps[lane_k])
        out["lane_used"] = used_lane
        if used_lane >= int(lane_caps[lane_k]):
            return stop("lane_cap", f"{c['label']} '{lane_k}' 레인 오늘 상한 도달({used_lane}/{lane_caps[lane_k]}건) — "
                                     f"다른 레인(쿠팡 릴스 등)에 자리를 남긴다")
        out["rules"].append({"rule": "lane_cap", "ok": True, "why": f"{lane_k} {used_lane}/{lane_caps[lane_k]}"})

    # 1-c) 예약 자리 — 쿠팡 릴스 몫을 남겨 둔다(reserved_lanes 밖의 레인은 daily − 예약 자리까지만 쓴다)
    reserved = c.get("reserved_lanes") or {}
    if reserved and lane_k not in reserved and c["daily"] is not None:
        reserve_n = sum(int(x) for x in reserved.values())
        other_limit = max(0, int(c["daily"]) - reserve_n)
        if u["count"] >= other_limit:
            return stop("lane_reserve", f"{c['label']} 다른 레인 오늘 몫 도달({u['count']}/{other_limit}건) — "
                                        f"{', '.join(reserved)} 몫 {reserve_n}건은 남긴다(쿠팡 릴스가 올라갈 자리)")

    # 2) 유튜브 채널 성격 분리
    pok, pwhy = persona_verdict(c, title, text)
    if not pok:
        return stop("persona", pwhy)
    if c.get("persona"):
        out["rules"].append({"rule": "persona", "ok": True, "why": c["persona"].get("channel", "")})

    # 3) 개인정보·실명 0건(글 채널은 필수, 그 외는 경고)
    hits = pii_hits(f"{title} {text}")
    if hits:
        if c["key"] in ("naver_blog", "tistory", "blogger", "medium", "telegraph", "devto", "hashnode", "cloudflare_pages"):
            return stop("pii", f"실명·개인정보 의심 {', '.join(hits)} — 글 채널은 0건이어야 발행")
        out["warnings"].append(f"개인정보 의심({', '.join(hits)}) — 본문에서 확인")

    # 4) Blogger HTML 렌더링 검사
    if c["key"] == "blogger" and "<" in str(text or ""):
        hok, hwhy = html_lint(text)
        if not hok:
            return stop("html", hwhy)
        out["rules"].append({"rule": "html", "ok": True, "why": "태그 균형 정상"})

    # 5) 같은 문구 지문(같은 채널 + 같은 날 다른 채널로의 복사) — 간격보다 먼저 본다(이유가 더 정확)
    f = fp(title, text) if (title or text) else ""
    if f:
        day = (d.get("days") or {}).get(today()) or {}
        for k, row in day.items():
            for i in (row.get("items") or []):
                if not isinstance(i, dict) or i.get("fp") != f:
                    continue
                if norm_key(k) == c["key"]:
                    return stop("same_text", "같은 문구가 오늘 이 채널에 이미 올라감 — 문구를 바꿔 다시")
                # 다른 채널이라도 같은 날 '같은 문장 그대로'는 도배 신호 → 막는다.
                return stop("same_text", f"같은 문구가 오늘 {cap(k)['label']}에 이미 올라감 — 채널별로 다시 써야 함")

    # 5-b) 오늘 같은 카드(id) 중복 — 문구가 조금 달라도 같은 스크립트 카드를 하루에 두 번 올리지 않는다.
    src0 = str(source or "").strip()
    if src0:
        for i in u["items"]:
            if isinstance(i, dict) and same_card(str(i.get("id") or ""), src0):
                return stop("same_card", f"같은 카드({src0})가 오늘 이 채널에 이미 올라감 — 중복 게시 차단")

    # 5-c) 최근 7일 중복 게시 차단 — 같은 카드·같은 문구가 이 채널에 최근 7일 안에 이미 나갔으면 막는다.
    #   2026-12-27 사고: 낡은 장부로 같은 컨셉 카드(happytree_music:ht-06/07/08, maeum:mb-nvc-1214-43)를
    #   6~8분 간격으로 두 번 올렸다. 다른 레인(옴니버스)이 같은 카드를 다시 올리는 것도 같이 막는다.
    if f or src0:
        for i in _recent_posted(d, c["key"], DUP_DAYS):
            if str(i.get("_day") or "") == today():
                continue                     # 오늘 것은 위 5) same_text · 5-b) same_card 가 이미 본다
            hit = bool(f) and i.get("fp") == f
            if not hit and src0 and same_card(str(i.get("id") or ""), src0):
                hit = True
            if hit:
                return stop("recent_dup", f"최근 {DUP_DAYS}일 안에 같은 카드가 이 채널에 이미 게시됨"
                                           f"({i.get('_day')} · {str(i.get('id') or i.get('title') or '')[:40]}) — 중복 게시 차단")
        out["rules"].append({"rule": "recent_dup", "ok": True, "why": f"최근 {DUP_DAYS}일 같은 카드 없음"})

    # 6) 같은 제목 도배(최근 30일) — 같은 제목에 본문만 바꿔 반복하면 도배로 잡힌다
    if c["key"] in ("blogger", "naver_blog", "tistory", "telegraph", "cloudflare_pages") and title:
        if _title_seen(d.get("days") or {}, title, c["key"]):
            return stop("title_repeat", "같은 제목이 이미 나갔음 — 제목을 바꿔 다시(도배 판정 방지)")

    # 7) 같은 공고·같은 상품 1회
    src = str(source or "").strip()
    if c.get("per_source") and src:
        for i in u["items"]:
            if str(i.get("source") or "") == src:
                return stop("per_source", f"같은 건({src})은 오늘 이미 처리 — 중복 금지")

    # 8) 최소 간격
    if c.get("gap_min"):
        last = _last_at(u["items"])
        if last is not None:
            nxt = last + timedelta(minutes=int(c["gap_min"]))
            if now() < nxt:
                out["next_at"] = nxt.isoformat(timespec="minutes")
                return stop("gap", f"간격 대기 — {nxt.strftime('%H:%M')} 이후 가능(최소 {c['gap_min']}분)")
        out["rules"].append({"rule": "gap", "ok": True, "why": f"최소 {c['gap_min']}분"})

    # 9) 제휴 글은 본문에 눌리는 링크가 있어야 한다(인스타·틱톡 — 링크 없으면 유입이 없다)
    if c["key"] in ("instagram", "tiktok") and str(category or "").lower() in ("coupang", "affiliate"):
        if not re.search(r"https?://\S+", f"{title} {text}"):
            return stop("link", "제휴 글인데 본문에 링크가 없음 — 본문·첫 댓글에 눌리는 https 링크 필요")
        out["rules"].append({"rule": "link", "ok": True, "why": "제휴 링크 포함"})

    # 10) 핀은 연결 URL 이 실제로 200 으로 열릴 때만
    if c["key"] == "pinterest" and (verify_url is not False):
        u0 = str(url or "").strip()
        if not u0:
            m = re.search(r"https?://\S+", f"{title} {text}")
            u0 = m.group(0).rstrip(".,;") if m else ""
        if u0 and os.environ.get("PINTEREST_URL_CHECK", "1") != "0":
            code, err = url_status(u0)
            if not (200 <= int(code) < 400):
                return stop("url", f"연결 URL 확인 실패(HTTP {code or '—'}) — 200 으로 열리는 주소만 핀 등록 {err}")
            out["rules"].append({"rule": "url", "ok": True, "why": f"HTTP {code}"})

    # 11) 채널 규정 — 상단 대표이미지·팩트 분할·구매 진입로·대가성 고지 (2026-12-16 대표 지시 #41701)
    #   "팔려는제품 대표이미지가 상단에 · 클릭하면 바로구매 가능 진입로 · 모든게 그사이트규정에 맞게"
    #   제휴(쿠팡·동종) 카드는 빠짐없이 막고, 그 밖의 글은 보완 권고(warn)만 남긴다.
    if HL is not None:
        try:
            verdicts = HL.compliance(c["key"], {"title": title, "body": text, "category": category,
                                         "media": media})
            bad = [v for v in verdicts if not v["ok"] and v["level"] == "block"]
            if bad:
                return stop("format", f"{bad[0]['why']} — 사이트 규정(상단이미지·진입로·고지)")
            out["rules"].append({"rule": "format", "ok": True,
                                 "why": "; ".join(f"{v['rule']}=" + ("ok" if v["ok"] else "보완")
                                                    for v in verdicts)})
            for v in (v for v in verdicts if not v["ok"]):
                out["warnings"].append(f"{v['rule']}: {v['why']}")
        except Exception as exc:                         # noqa: BLE001 - 규칙 모듈 오류가 발행을 멈추지 않는다
            out["warnings"].append(f"format 규칙 확인 생략({type(exc).__name__})")

    out["fp"] = f
    return out


def norm_actor(v) -> str:
    """'새벽'·'나이트'·'night' 등 예전 표기를 4분야 키로 맞춘다(field_budget.LEGACY 가 원본)."""
    s = str(v or "").strip().lower()
    if not s:
        return ""
    if s in OWNER_NAME:
        return s
    if FB is not None:
        k = FB.field_of(s)
        if k:
            return k
    if "새벽" in s or s in ("auto",):
        return "dawn"
    if "믿음" in s:
        return "faith"
    if "나이트" in s:
        return "nighthawk"
    if "대빵" in s:
        return "daebbang"
    if "캡틴" in s:
        return "dawn"                      # 캡틴(상용화)은 무인 분업에서 빠졌다 — 운영 채널(dawn)로 본다
    return ""


def record(key: str, item_id: str = "", title: str = "", text: str = "", url: str = "",
           source: str = "", d: dict | None = None, *, lane: str = "") -> dict:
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
             "fp": fp(title, text), "source": str(source or "")[:80],
             "owner": c.get("owner", ""), "owner_name": c.get("owner_name", ""),
             "lane": str(lane or "").strip().lower()}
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
                      "url": url_key or i_url, "owner": i.get("owner") or entry["owner"]})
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
    by_owner: dict[str, dict] = {}
    for key, c in CAPS.items():
        if key in ("admin",):
            continue                                     # 작업 칸은 표에 따로 두지 않는다
        c = cap(key)                                     # 담당 주체·실행 주체를 합쳐서 쓴다
        u = usage(d, key)
        verdict = check(key, d=d)
        rows.append({
            "key": key, "label": c["label"], "daily": c["daily"], "gap_min": c.get("gap_min", 0),
            "used": u["count"], "remain": verdict.get("remain"),
            "queued": qrows["platforms"].get(key, 0),
            "queue_cap": (int(c["daily"]) * QUEUE_DAYS) if c["daily"] is not None else None,
            "next_at": _next_slot(c, u),
            "blocked": "" if verdict.get("ok") else verdict.get("reason", ""),
            "paused": bool(c.get("paused")),
            "paused_reason": c.get("paused_reason") or "",
            "lane_caps": c.get("lane_caps") or {},
            "reserved_lanes": c.get("reserved_lanes") or {},
            "why": c.get("why", ""),
            # 담당 주체 — 한 채널은 한 주체만 쓴다(2026-12-14 분담)
            "owner": c.get("owner", ""), "owner_name": c.get("owner_name", ""),
            "owner_emoji": c.get("owner_emoji", ""), "exec": c.get("exec", ""),
        })
        if c["daily"] is not None:
            used_total += u["count"]
            cap_total += int(c["daily"])
            active_channels += 1
        ow = c.get("owner") or ""
        if ow:
            row = by_owner.setdefault(ow, {"name": OWNER_NAME.get(ow, ow), "emoji": OWNER_EMOJI.get(ow, ""),
                                            "channels": 0, "used": 0, "daily": 0})
            row["channels"] += 1
            row["used"] += int(u["count"])
            if c["daily"] is not None:
                row["daily"] += int(c["daily"])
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
        "by_owner": [{"key": k, **v} for k, v in by_owner.items()],
        "queue": {"count": q.get("count", 0), "pending": q.get("pending", 0),
                  "done": q.get("done", 0), "archived": q.get("archive_total", len(q.get("archive") or [])),
                  "archived_this_run": q.get("archived_this_run", 0)},
        "today_used": used_total,
        "today_cap": cap_total,
        "channels": active_channels,
        "paused_channels": [r["key"] for r in rows if r.get("paused")],
        "paused_note": "telegraph 일회성 덤프 중단(0건/일) — 2026-12-24 대표 승인 · cloudflare_pages·devto 0건/일 중단(2026-12-27 #72281 빈 템플릿 헛발행 중지, 완제품 승인 전 0건)",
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
        capv = "중단(0/일)" if r.get("paused") else ("공고별 1회" if r["daily"] is None else f"{r['used']}/{r['daily']}")
        flag = "⛔" if r["blocked"] else "✅"
        who = (r.get("owner_emoji") or "") + (r.get("owner_name") or "")
        lines.append(f"  {flag} {r['label']:<22} {capv:>9} · {(who or '—'):<6} · 대기 {r['queued']:>2}"
                     f" · 다음 {r['next_at']:<5} {r['blocked']}")
    for f in st["families"]:
        lines.append(f"  · {f['name']}: 대기 {f['queued']}건")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="플랫폼 안전 한도(제재 방지) 계산기")
    ap.add_argument("--status", action="store_true", help="채널별 오늘 상태")
    ap.add_argument("--json", action="store_true", help="data/platform-guard.json 갱신(대시보드)")
    ap.add_argument("--check", default="", help="채널 키(예: instagram)")
    ap.add_argument("--actor", default="", help="발행을 시도하는 주체(새벽·믿음·나이트·캡틴) — 담당이 아니면 막는다")
    ap.add_argument("--category", default="", help="카드 분류(coupang·affiliate 등) — 제휴 링크 검사에 쓴다")
    ap.add_argument("--owner", default="", help="이 채널 담당 주체 출력")
    ap.add_argument("--html", default="", help="Blogger HTML 렌더링 검사만")
    ap.add_argument("--pii", default="", help="실명·개인정보 검사만")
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

    if args.owner:
        k = norm_key(args.owner)
        print(json.dumps({"channel": k, "owner": OWNER.get(k, ""), "owner_name": OWNER_NAME.get(OWNER.get(k, ""), ""),
                          "exec": EXEC.get(k, ""), "daily": cap(k).get("daily"), "gap_min": cap(k).get("gap_min")},
                         ensure_ascii=False, indent=1))
        return 0
    if args.html:
        ok, why = html_lint(args.html)
        print(json.dumps({"ok": ok, "why": why}, ensure_ascii=False, indent=1))
        return 0
    if args.pii:
        print(json.dumps({"hits": pii_hits(args.pii)}, ensure_ascii=False, indent=1))
        return 0

    if args.check:
        print(json.dumps(check(args.check, args.title, args.text, args.source, actor=args.actor,
                              category=args.category, url=args.url), ensure_ascii=False, indent=1))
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
