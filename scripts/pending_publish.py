#!/usr/bin/env python3
"""나이트호크 발행 대기열 — 나이트호크가 만든 카드를 '바로 올릴 수 있는 형태'로 뽑아 둔다.

왜 필요한가
  초안 JSON 만 쌓으면 빈 깡통이다(대표 지시 #30895). 외부 사이트(네이버·티스토리·인스타·유튜브·스토어)에
  실제로 올리는 건 로그인이 필요하므로, 나이트호크는 '제목·본문·태그·링크·올릴 곳·방법'까지 완성된
  한 건씩을 data/pending-publish.json 에 쌓고, 피클은 그걸 그대로 가져가 올린 뒤 URL 만 기록한다.

쓰는 법(피클·사람 공통)
    python3 scripts/pending_publish.py --list            # 대기열 보기(우선순위 순)
    python3 scripts/pending_publish.py --claim 5         # 다음 5건을 그대로 출력(붙여넣기용)
    python3 scripts/pending_publish.py --done pp-... --url https://...   # 실제 게시 완료 기록
    python3 scripts/pending_publish.py --hold pp-...     # 보류(이유는 --note)

  · 완료 기록은 data/daily-reports/{오늘}.json 의 done 배열에도 '실제 게시 완료'로 들어간다.
  · 대기열은 **실제로 올릴 수 있는 만큼만** 유지한다(2026-12-12):
      - 플랫폼별로 '하루 상한 × 2일치'까지만 쌓는다(인스타 2/일 → 대기 4건).
        상한은 scripts/platform_rate_guard.py 한 곳에서 온다(사이트 제재 방지).
      - 36시간 넘은 대기·마감 지난 공모전·같은 채널 같은 문구는 data/pending-publish.json 의
        archive 로 옮긴다(지우지 않고 이유와 함께 보관 — 나중에 근거로 쓴다).
      - 정렬은 고수익(공모전·전자책·굿즈·번역 판매) → 마감 임박 → 최신 순.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import platform_rate_guard as G  # noqa: E402 - 플랫폼 안전 한도(제재 방지) 단일 기준

# 🏆 공모전 승인 잠금 — 대표 승인 전 제출·발송·게시를 코드로 막는다(2026-12-16 대표 지시 #42879).
try:
    import dawn_contests as DC
except Exception:                                              # noqa: BLE001 - 파일이 없어도 대기열은 돈다
    DC = None

# 🛒 무승인 0원 상품화 게이트 — 저위험 0원 디지털 상품은 승인대기로 묶지 않는다(2026-12-18 대표 지시 #49434).
#   donjul-api aurora_productization 기준(서버 /api/aurora/productize → 없으면 같은 규칙 로컬 판정).
try:
    import aurora_product_gate as AGATE
except Exception:                                              # noqa: BLE001 - 파일이 없어도 기존 승인 잠금은 그대로 돈다
    AGATE = None

# 🧾 6공장 Work Contract (Step 2 · 2026-12-19) — job_id·factory_id·stage(PRODUCED≠SELLABLE)·Q2 판매성 검사·재고 없는 공장
try:
    import work_contract as WC
except Exception:                                              # noqa: BLE001 - 없으면 기존 동작 그대로
    WC = None

# ⚖️ 독립 심사위원 게이트 + 수상 가능성 (#51409 · 2026-12-19) — 제작 AI 와 분리된 심사.
try:
    import contest_judge as CJ
except Exception:                                              # noqa: BLE001 - 없으면 기존 그대로
    CJ = None

# 🧠 자율 수익 공장 10대 엔진 (P9~P15 · 2026-12-20) — 입점/판매 예측·실패 KB·수명주기·중복제거·성공기억·A/B·Dead-End
#   없으면 기존 동작 그대로(선택 의존).
try:
    import factory_intelligence as FI
except Exception:                                              # noqa: BLE001
    FI = None

# 🎯 Opportunity Hunter (P13) — 발견→검증→스코어링→소규모 실험(pilot)→확대/폐기 게이트
try:
    import opportunity_hunter as OH
except Exception:                                              # noqa: BLE001
    OH = None

# 🧬 Captain AI ULTIMATE Brain (12 Brain · 12 Control Layer · 10 Engine · 0원 Tool Registry · 2026-12-20)
try:
    import ultimate_brain as UB
except Exception:                                              # noqa: BLE001
    UB = None

# 🌊 에코(FreeHub) — 공모전 1등 엔진(기획·초안·고도화·독립 심사위원) + 90/95 ready 게이트 (#57133).
try:
    import contest_echo as CE
except Exception:                                              # noqa: BLE001 - 없으면 기존 심사만
    CE = None

KST = timezone(timedelta(hours=9))

QUEUE = os.path.join(ROOT, "data", "pending-publish.json")
DAILY_DIR = os.path.join(ROOT, "data", "daily-reports")
INDEX = os.path.join(ROOT, "data", "reports-index.json")
CONTENT = os.path.join(ROOT, "data", "auto-content.json")

# 상한 — '많이 쌓기'가 아니라 '올릴 수 있는 만큼만'
MAX_ITEMS = 60          # 파일에 남기는 활성 카드 상한(대기+보류+완료)
ACTIVE_MAX = 48         # 대기+보류 상한 — 넘으면 우선순위 낮은 것부터 보관
NEW_PER_RUN = 14
STALE_HOURS = 36        # 36시간 넘게 안 올라간 대기 카드는 보관(지문이 낡아 다시 써야 함)
ARCHIVE_MAX = 400       # 보관함 상한(이유·제목만 남긴다 — 본문은 버린다)

DEALS = "https://wewinjps.github.io/nighthawk-command/deals.html"

SCRUB = [
    (re.compile(r"장평세"), "창작자"),
    (re.compile(r"김하늘"), "창작자"),
    (re.compile(r"㈜\s*선행"), "창작자 법인"),
    (re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"), ""),
    (re.compile(r"\b01\d[-.\s]?\d{3,4}[-.\s]?\d{4}\b"), ""),
    (re.compile(r"대구광역시[^\s,.]*"), "대구"),
]

# 카테고리 → 올릴 곳(플랫폼) · 올리는 방법 · 우선순위
PLATFORMS = {
    "coupang": [
        ("인스타 릴스", "instagram", "인스타그램 앱 > 릴스 > 영상/사진 선택 > 캡션 붙여넣기 > 해시태그 > 공유",
         "캡션 템플릿 (AI활용) 👆<N번>검색👆 … [광고] AI 생성 미디어 포함 + 해시태그. 링크는 프로필 링크(꿀팁노트 허브)에 넣고 캡션에는 '프로필 링크'로 안내"),
        ("핀터레스트", "pinterest", "Pinterest > 핀 만들기 > 이미지 업로드 > 제목·설명 붙여넣기 > 링크 입력 > 게시",
         "세로 이미지(1000×1500) 필수. 설명 첫 문장에 상품명을 넣습니다"),
    ],
    "content": [
        ("네이버 블로그", "naver_blog", "blog.naver.com > 글쓰기 > 제목·본문 붙여넣기 > 태그 입력 > 발행 > 주소 복사",
         "본문 1,800자 이상 유지 · 발행 후 '네이버 검색 등록'에서 색인 요청"),
        ("티스토리", "tistory", "tistory.com 관리자 > 글쓰기 > 제목·본문 > 태그 > 공개 발행 > 주소 복사",
         "네이버와 같은 문장을 쓰지 말고 문단 순서를 바꿔 재구성합니다"),
    ],
    "storefront": [
        ("스마트스토어", "smartstore", "스마트스토어센터 > 상품 등록 > 상세 설명에 본문 붙여넣기 > 저장 후 상품 URL 복사",
         "상세페이지 첫 화면에 가격·배송·원산지를 넣습니다(전자상거래법)"),
    ],
    "youtube": [
        ("유튜브 업로드", "youtube", "YouTube Studio > 만들기 > 동영상 업로드 > 제목·설명 붙여넣기 > 공개",
         "설명 첫 두 줄에 핵심 + 링크, 고정 댓글에 상품 허브 링크"),
    ],
    "contest": [
        ("공모전 접수", "contest", "공모전 접수 페이지 > 제출 양식 작성 > 첨부 > 제출 > 접수번호 캡처",
         "권리 이전 조항 확인 후 제출(대표 승인 필요)"),
    ],
    "growth": [
        ("제안 메일", "email", "메일 앱 > 새 메일 > 제목·본문 붙여넣기 > 받는 곳 확인 > 보내기",
         "제안 메일은 1건씩. 발송 전 받는 곳·첨부 확인"),
    ],
    "affiliate": [
        ("블로그·SNS", "naver_blog", "블로그 > 글쓰기 > 본문 붙여넣기 > 대가성 고지 확인 > 발행",
         "제휴 링크에는 대가성 고지를 본문 상단에 넣습니다"),
    ],
}
PRIORITY = {"contest": 1, "coupang": 2, "content": 3, "storefront": 4, "youtube": 5, "affiliate": 6, "growth": 7}

# 고수익·판매 직결 카드를 앞에 세운다(같은 카테고리 안에서도 순서가 갈린다)
REVENUE_RANK = {"contest": 0, "coupang": 0, "storefront": 0, "youtube": 1, "affiliate": 1,
                "content": 2, "growth": 3}
SALE_WORDS = ("번역", "전자책", "굿즈", "이모티콘", "스톡", "ebook", "goods", "translation")

# ── 카드 종류별 '올릴 곳' 라우팅 ───────────────────────────────────────────
#   지금까지는 쿠팡 카드 8장이 모두 인스타+핀터레스트로 가서 하루 대기만 19건씩 쌓였다.
#   카드가 실제로 올라갈 채널 하나에만 붙게 나눈다(한 카드 = 실제 올릴 채널 몫).
STORE_HOW = ("해당 스토어(검로드·크티·Gumroad·Google Play 북스·Amazon KDP·Spreadshirt·Printful·마플샵) > "
             "상품 등록 > 가격·구성·환불 정책 입력 > 저장 > 상품 URL 복사")
STORE_NOTE = ("같은 상품은 채널별 1회만. 표지·미리보기·도안은 전부 자체 제작(외부 이미지 0건). "
              "정산 계좌·사업자 정보가 판매자 정보와 같아야 한다.")
ADMIN_HOW = "해당 사이트 로그인 > 화면 그대로 따라 하기 > 결과 화면(URL·캡처) 저장"
ADMIN_NOTE = "게시가 아니라 준비 작업(가입·링크·점검)입니다. 하루 8건까지 묶어서 처리합니다."

# 2026-12-22 개편 — 틱톡·릴스는 @nanahome_s2 식 「번호 검색형 링크 허브」 표준으로 통일
# 캡션: (AI활용) 👆<N번>검색👆 {후킹 한 줄} [광고] AI 생성 미디어 포함 #쿠팡꿀템 #쿠팡추천 #살림템 #쿠팡파트너스
# 라벨: 틱톡 「AI 생성 콘텐츠」 ON · 공정위 고지 · 프로필 링크 = 꿀팁노트 허브(links/)
# 번호별 캡션·스토리보드 원본: data/link-hub-captions.md · data/coupang-reel-pack.json
HUB_URL = "https://wewinjps.github.io/captain-command/links/"
TIKTOK_HOW = "틱톡 앱 > + > 영상 업로드 > 캡션 붙여넣기 > AI 생성 콘텐츠 라벨 ON > 게시"
TIKTOK_NOTE = ("15~20초 9:16 · 캡션은 (AI활용) 👆<N번>검색👆 … [광고] AI 생성 미디어 포함 + 해시태그 · "
               "프로필 링크=꿀팁노트 허브 · 타 계정 영상 재업로드 금지")

COUPANG_KIND = {
    "릴스": [("인스타 릴스", "instagram", "인스타그램 앱 > 릴스 > 영상/사진 선택 > 캡션 붙여넣기 > 해시태그 > 공유",
             "캡션 템플릿 (AI활용) 👆<N번>검색👆 … [광고] AI 생성 미디어 포함 + 해시태그. 링크는 프로필 링크(꿀팁노트 허브)에 넣고 캡션에는 '프로필 링크'로 안내")],
    "5채널": [("네이버 블로그", "naver_blog", "blog.naver.com > 글쓰기 > 제목·본문 붙여넣기 > 태그 > 발행 > 주소 복사",
              "본문 1,800자 이상 · 대가성 고지를 본문 상단에"),
             ("티스토리", "tistory", "tistory.com 관리자 > 글쓰기 > 제목·본문 > 태그 > 공개 발행 > 주소 복사",
              "네이버와 같은 문장 금지 — 문단 순서를 바꿔 재구성")],
    "핀": [("핀터레스트", "pinterest", "Pinterest > 핀 만들기 > 이미지 업로드 > 제목·설명 > 링크 > 게시",
             "세로 1000×1500 · 같은 이미지 반복 핀 금지"),
           ("틱톡", "tiktok", TIKTOK_HOW, TIKTOK_NOTE)],
    "영문": [("Blogspot 영문", "blogger", "blogger.com > 새 글 > 제목·본문(영문) > 라벨 > 게시",
              "기계 번역 그대로 금지 · 제휴 고지 1줄 필수")],
}


def _platforms_for(it: dict) -> list:
    """이 카드가 실제로 올라갈 채널(들). 카드가 지정했으면 그대로 따른다."""
    ov = it.get("platform_override")
    if ov:
        return ov
    cat = it.get("category") or ""
    track = str(it.get("track") or "")
    kind = str(it.get("kind") or "")
    if cat == "coupang":
        for word, plats in COUPANG_KIND.items():
            if word in kind:
                return plats
        return [("사이트 작업", "admin", ADMIN_HOW, ADMIN_NOTE)]     # 링크 동선·제휴 경로·통관 점검
    if cat == "content":
        if any(w in track for w in ("번역", "전자책", "굿즈")):
            return [("전자책·굿즈·번역 상품 등록", "store", STORE_HOW, STORE_NOTE)]
        if "이모티콘" in track or "스톡" in track:
            return [("이모티콘·스톡 등록", "store", STORE_HOW, STORE_NOTE)]
        if "핀" in track:
            return [("핀터레스트", "pinterest", "Pinterest > 핀 만들기 > 이미지 > 제목·설명 > 링크 > 게시",
                     "세로 1000×1500 · 설명 첫 문장에 상품명")]
        if "숏폼" in track:
            return [("인스타 릴스", "instagram", "인스타그램 앱 > 릴스 > 업로드 > 캡션 > 공유",
                     "20초 · 자막 필수 · 해시태그 8개"),
                    ("틱톡", "tiktok", TIKTOK_HOW, TIKTOK_NOTE)]
        if "웹툴" in track:
            return [("블로그 소개 글", "naver_blog", "블로그 > 글쓰기 > 본문 > 발행",
                     "웹툴 주소를 본문 2번째 문단에 · 스크린샷 1장")]
    if cat == "storefront":
        return PLATFORMS["storefront"]
    if cat == "growth" and ("지원금" in track or "지원금" in kind):
        # 지원금 탐색 카드는 '제안 메일'이 아니라 공고 확인 글(블로그)로 올린다 — 금액·마감은 원문 표기만.
        return [("네이버 블로그", "naver_blog",
                 "blog.naver.com > 글쓰기 > 제목·본문 붙여넣기 > 태그 > 발행 > 주소 복사",
                 "금액·마감은 공고 원문 표기만 · 확인일과 공고번호를 남깁니다")]
    return PLATFORMS.get(cat) or []


# ── 2026-12-13 대표 지시: "자동으로 라이브 배포 가능한 건 대기열에 쌓지 말고 그 회차에 바로 완료" ──
#   content·storefront·growth 카드는 같은 회차에 guides/{id}.html 로 이미 라이브에 올라간다.
#   그래서 그 카드는 '대기'로 쌓지 않고, 라이브 URL 을 붙여 '완료(자동 직행)'로 기록한다.
#   로그인·본인인증이 있어야만 되는 채널(공모전 접수·스토어 등록·SNS 게시)만 blocked-for-pickle 로 간다.
AUTO_DIRECT_CATS = ("content", "storefront", "growth")
LIVE_REG = os.path.join(ROOT, "data", "live-published.json")
LIVE_SITE = "https://wewinjps.github.io/nighthawk-command"


def _live_index() -> dict:
    """이미 라이브에 올라간 페이지 — 제목·경로 → URL."""
    reg = _load(LIVE_REG, {}) or {}
    idx = {"by_title": {}, "by_path": {}}
    for x in (reg.get("items") or []):
        if not isinstance(x, dict):
            continue
        url = str(x.get("url") or "")
        t = str(x.get("title") or "").strip()
        pth = str(x.get("path") or "")
        if t and url:
            idx["by_title"][t] = url
        if pth and url:
            idx["by_path"][pth] = url
    return idx


def _live_url_for(it: dict, title: str, idx: dict) -> str:
    """이 카드의 자동 발행판(가이드 페이지)이 이미 라이브에 있으면 그 URL."""
    try:
        import live_publish as L                      # slug 규칙을 한 곳에서만 쓴다
        slug = L._guide_slug(it)
        gtitle = L._guide_title(it)
    except Exception:                                 # noqa: BLE001
        slug, gtitle = "", ""
    for pth in (f"guides/{slug}.html", f"live-tools/{slug}.html"):
        if pth in idx["by_path"]:
            return idx["by_path"][pth]
    for t in (gtitle, title):
        t = str(t or "").strip()
        if t and t in idx["by_title"]:
            return idx["by_title"][t]
    return ""


def _now() -> datetime:
    return datetime.now(KST)


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                    # noqa: BLE001
        return default


def scrub(text: str) -> str:
    out = str(text or "")
    for pat, rep in SCRUB:
        out = pat.sub(rep, out)
    return out


def _tags(item: dict) -> list[str]:
    tags = [scrub(t).strip("# ") for t in (item.get("tags") or []) if t]
    kind = scrub(item.get("kind") or "").split()[0] if item.get("kind") else ""
    if kind and kind not in tags:
        tags.append(kind)
    tags = [t for t in tags if t]
    return tags[:10] or ["마트", "소상공인", "무료자료"]


def _plain(text: str) -> str:
    """블로그·SNS 에 그대로 붙여넣을 수 있게 마크다운 기호를 걷어낸다.

    2026-12-16 대표 지시 #41701 — 대표 이미지 문법은 지우지 않고
    '이미지 주소 + 클릭 주소' 두 줄로 바꿔 둔다(붙여넣은 뒤 사진을 그 주소에서 받으면 된다).
    """
    out = []
    for line in str(text or "").splitlines():
        r = line.rstrip()
        m = re.match(r"^\s*\[!\[([^\]]*)\]\((https?://[^\s)]+)\)\]\((https?://[^\s)]+)\)\s*$", r)
        if m:
            out.append(f"▸ 대표 이미지: {m.group(2)}")
            out.append(f"▸ 이미지 클릭 주소: {m.group(3)}")
            out.append("")
            continue
        m = re.match(r"^\s*!\[([^\]]*)\]\((https?://[^\s)]+)\)\s*$", r)
        if m:
            out.append(f"▸ 대표 이미지: {m.group(2)}")
            out.append("")
            continue
        if not r.strip():
            out.append("")
            continue
        if r.startswith("|"):
            cells = [c.strip() for c in r.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            out.append(" · ".join(c for c in cells if c))
            continue
        r = re.sub(r"^#+\s*", "", r).replace("▸", "▶").replace("**", "").replace("`", "")
        r = re.sub(r"^[-•]\s+", "· ", r)
        r = re.sub(r"\[([^\]]{1,120})\]\((https?://[^\s)]+)\)", r"\1 (\2)", r)
        out.append(r)
    txt = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", txt).strip()


def _body(item: dict, platform_note: str, key: str = "") -> str:
    body = _plain(scrub(item.get("body") or "")).strip()
    cta = (item.get("cta") or [{}])[0] or {}
    link = cta.get("url") or DEALS
    # 2026-12-16 대표 지시 #41701 — 붙여넣기 본문에도 '상단 대표 이미지'와 클릭 진입로를 남긴다.
    #   마크다운을 걷어낸 텍스트라 이미지가 사라지므로, 주소와 클릭 안내를 문장으로 남긴다.
    img = str(item.get("image") or "")
    if img.startswith("https://") and img not in body:
        body = (f"▸ 대표 이미지: {img}\n▸ 이미지 클릭 주소: {link}\n\n{body}")
    # 피클 홍보 카드는 추가 링크를 그대로 둔다(허브 주소로 바꾸면 추천코드가 죽는다).
    is_ref = bool(item.get("referral_code"))
    if "wewinjps.github.io" not in link and not is_ref:
        link = DEALS
    if is_ref:
        tail = (f"\n\n▸ 초대 링크 (추천코드 {item.get('referral_code')})\n{link}\n\n"
                f"▸ 올리는 요령\n{platform_note}\n\n"
                "※ 보상은 '친구가 초대 링크로 가입을 마치면 양쪽에 전체 초기화 티켓'뿐입니다. "
                "현금·수익 보장 표현은 쓰지 않습니다.")
    else:
        tail = (f"\n\n▸ 자료·가격 링크\n{link}\n\n"
                f"▸ 올리는 요령\n{platform_note}\n\n"
                "※ 이 글은 쿠팡 파트너스 활동의 일환으로 일정액의 수수료를 제공받습니다(해당 상품 링크 포함 시).")
    return body + tail


def _product_gate(it: dict) -> dict | None:
    """승인 잠금 전에 무승인 0원 상품화 게이트(aurora_productization 기준)에 묻는다.

    APPROVED_AUTO 면 승인대기로 묶지 않고 바로 상품화·발행 대기열로 보낸다(#49434).
    공모전 카드·유료결제·광고비·계약·금융거래·계정보안변경·전화·법적책임은 게이트가
    WAITING_APPROVAL 로 남긴다(기존 승인 잠금 그대로).
    """
    if AGATE is None:
        return None
    try:
        return AGATE.evaluate_card(it)
    except Exception as exc:                             # noqa: BLE001 - 게이트 실패는 보수적으로(기존 잠금 유지)
        return {"decision": "WAITING_APPROVAL", "status": "WAITING_APPROVAL",
                "error": (type(exc).__name__ + ": " + str(exc))[:160]}


def _premium_ready(rec: dict) -> tuple[bool, list]:
    """공모전 카드가 '승인대기'로 올라갈 자격인가 — 100점 + 1등 프리미엄 기준(2026-12-16 #43570·#43583).

    "목표는 1등이야. 허접한 거 만들지마" — 100점 미만이거나 추상적 미사여구·자리표시·
    배점 미대응 카드는 승인대기로도 올리지 않고 재생성·보완으로 돌린다.
    """
    try:
        import quality100 as Q
        sc, miss = Q.score100(rec)
    except Exception as exc:                             # noqa: BLE001 - 게이트를 못 돌리면 올리지 않는다(보수적)
        return False, [f"품질 게이트 확인 불가({type(exc).__name__})"]
    miss = list(miss or [])
    if int(sc) < int(getattr(Q, "PASS_LINE", 100)) or miss:
        return False, (miss or [f"{sc}점(100점 미만)"])
    # 보안·현실성 교차 게이트도 같이 본다 — 점수만 높고 과장·위험 문구가 있는 초안은 승인대기로 올리지 않는다.
    try:
        import security_gate as SG
        sec = SG.scan(str(rec.get("title") or "") + "\n" + str(rec.get("body") or ""))
        if not sec.get("ok"):
            return False, ["보안:" + ",".join(str(f.get("kind") or "") for f in (sec.get("findings") or []))[:80]]
    except Exception:                                    # noqa: BLE001
        pass
    try:
        import reality_gate as RG
        rt = RG.check(rec)
        if not rt.get("ok"):
            return False, ["현실성:" + ",".join(str(f.get("code") or "") for f in (rt.get("findings") or [])
                                                 if f.get("severity") == "block")[:80]]
    except Exception:                                    # noqa: BLE001
        pass
    return True, []


# ── 2026-12-18 대표 지시 #49916·#49930 — 피클 검수 관문(2트랙 이원화) ────────────
#   "너의 검수와 너의 수정이 필요한데 너가 그냥 무인화시켜버리면 작품들이 형편없지 싶다"
#   "3번이 문제다 그럼 하루 찍어내는 양이 한계다" → 매 건 피클 수동 검수를 기다리지 않는다.
#   ① 일반 0원 디지털(가이드·제휴·블로그) 트랙: 기존 품질 3단 검수(90점+ · 교차검수 통과) 정예는
#      피클 수동 검수를 기다리지 않고 바로 발행한다(status "대기").
#   ② 고상금 공모전 · 유료/브랜드 중요 트랙 · 정예 미달 초안: status = "대기(피클검수)" 로만 쌓고
#      피클이 직접 검수·수정해 pickle_reviewed: true 로 표시하기 전에는 어떤 발행 경로도 집어 가지 않는다.
#      pickle_reviewed: true 가 되면 대표 추가 승인 없이 바로 발행된다.
PICKLE_REVIEW_STATUS = "대기(피클검수)"
ELITE_SCORE = 90
IMPORTANT_FLAGS = ("paid_payment", "ad_spend", "contract", "financial_transaction",
                   "account_security_change", "phone_call", "legal_liability")
IMPORTANT_WORDS = ("공모전", "브랜드", "유료", "계약", "달러 틈새", "제안 메일", "외주", "B2B", "입점 제안")
WAITING_ST = ("대기", "보류", PICKLE_REVIEW_STATUS)
# 2027-01-02 수리 — 종료된 카드(폐기·종결·완료)가 MAX_ITEMS(60) 자리를 차지해 새 카드가 같은 회차에
#   '파일 상한 초과'로 보관되던 문제(실측: 폐기 50 + 종결 3 + ready 5 가 60칸을 점유). 종료 카드는
#   아래 시간만 보여주고 보관한다 — 활성 대기열 자리를 되찾고, 카운트(pending)도 실제 대기만 세게 한다.
TERMINAL_KEEP_HOURS = {"폐기": 2, "종결": 2, "완료": 24}


def quality_score_of(it: dict) -> float | None:
    """카드·대기열 레코드의 품질 점수 — quality.score(품질 채점) → quality_score → score 순.

    점수 기록이 없으면 100점 루브릭(quality100.score100)으로 매긴다. 확인 불가면 None.
    """
    q = it.get("quality")
    if isinstance(q, dict) and isinstance(q.get("score"), (int, float)) and not isinstance(q.get("score"), bool):
        return float(q["score"])
    for k in ("quality_score", "score"):
        v = it.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
    if isinstance(q, (int, float)) and not isinstance(q, bool):
        return float(q)
    try:
        import quality100 as Q
        sc, _miss = Q.score100(it)
        return float(sc)
    except Exception:                                        # noqa: BLE001 - 채점기 없으면 점수 없음(보수적)
        return None


def cross_review_pass(it: dict) -> bool:
    """2·3차 교차검수(현실성 게이트) 통과 여부 — block 0건."""
    try:
        import reality_gate as RG
        return bool(RG.check(it).get("ok"))
    except Exception:                                        # noqa: BLE001 - 확인 불가(보수적)
        return False


def elite_quality_pass(it: dict) -> bool:
    """일반 0원 트랙 '정예 즉시 발행' 자격 — 품질 90점+ · 교차검수 통과 · 보안 게이트 통과."""
    sc = quality_score_of(it)
    if sc is None or sc < ELITE_SCORE:
        return False
    if not cross_review_pass(it):
        return False
    try:
        import security_gate as SG
        sec = SG.scan(str(it.get("title") or "") + "\n" + str(it.get("body") or ""))
        if not sec.get("ok"):
            return False
    except Exception:                                        # noqa: BLE001
        pass
    return True


def _wants_pickle_review(it: dict) -> bool:
    """중요 트랙인가 — 고상금 공모전 · 유료/브랜드 · 승인 필요한 행위(결제·광고·계약·전화·법적책임 등)."""
    c = it or {}
    if str(c.get("category") or "").strip().lower() == "contest":
        return True
    if c.get("approval_required") is True or c.get("needs_human") is True or c.get("important") is True:
        return True
    if c.get("brand") is True or c.get("venue") or c.get("prize") or c.get("prize_krw"):
        return True
    for f in IMPORTANT_FLAGS:
        if c.get(f) is True:
            return True
    blob = " ".join(str(c.get(k) or "") for k in ("kind", "bundle", "track", "source_track"))
    return any(w in blob for w in IMPORTANT_WORDS)


def needs_pickle_review(it: dict) -> bool:
    """피클 직접 검수·수정(pickle_reviewed: true)이 있어야만 발행되는가.

    중요 트랙(공모전·유료/브랜드 등)은 항상 그렇고, 일반 0원 트랙은
    품질 3단 검수(90점+·교차검수) 정예 또는 적정품질(GOOD_ENOUGH_TO_SELL · 85점+·결함 0·판매가능)이면
    피클 검수 없이 발행한다 (#51621 — 90~95점을 기다리며 멈추지 않는다).
    """
    if it.get("pickle_reviewed") is True:
        return False
    if _wants_pickle_review(it):
        return True
    if it.get("elite_pass") is True:
        return False
    if WC is not None and WC.good_enough_pass(it):
        return False
    return not elite_quality_pass(it)


def publish_allowed(it: dict) -> bool:
    """외부 발행·라이브 발행 공통 관문 — 피클 검수 또는 정예/적정품질 통과 없이는 내보내지 않는다.

    2026-12-18 #49916·#49930 2트랙 이원화 + 2026-12-20 #51621 적정품질:
      · 고상금 공모전·유료/브랜드 중요 트랙 → pickle_reviewed: true 일 때만(대표 추가 승인 불필요)
      · 일반 0원 디지털 트랙 → 정예(90점+·교차검수) 또는 GOOD_ENOUGH_TO_SELL(85점+·결함 0·판매가능)이면 바로
    """
    if it.get("pickle_reviewed") is True:
        return True
    if _wants_pickle_review(it):
        return False
    if it.get("elite_pass") is True:
        return True
    if WC is not None and WC.good_enough_pass(it):
        return True
    return elite_quality_pass(it)


def load_queue() -> dict:
    q = _load(QUEUE, {})
    if not isinstance(q, dict):
        q = {}
    q.setdefault("schema", 1)
    q.setdefault("items", [])
    q.setdefault("archive", [])
    return q


PLAN_CATEGORIES = {"contest", "content", "storefront"}


def _made_by(category: str) -> str:
    """이 카드를 기획·검수한 주체 — 공모전·콘텐츠·스토어는 캡틴, 나머지 무인 생성은 나이트."""
    return "캡틴" if (category or "") in PLAN_CATEGORIES else "나이트"


def _revenue_rank(x: dict) -> int:
    """고수익·판매 직결이 앞 — 공모전·판매 상품(전자책·굿즈·번역) → 쿠팡·제휴 → 콘텐츠 → 발굴."""
    text = f"{x.get('source_track') or ''} {x.get('title') or ''} {x.get('bundle') or ''}"
    if any(w in text for w in SALE_WORDS):
        return 0
    return REVENUE_RANK.get(x.get("category") or "", 9)


def _deadline_ts(x: dict) -> float:
    """마감이 가까운 카드를 위로. 마감이 없는 카드는 뒤로 보낸다."""
    for key in ("deadline", "deadline_iso"):
        v = str(x.get(key) or "").strip()
        if not v:
            continue
        try:
            t = datetime.fromisoformat(v.replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=KST)
            return t.timestamp()
        except Exception:                                # noqa: BLE001
            continue
    return 9e18


def _stale_why(x: dict, now: datetime) -> str:
    """이 대기 카드를 지금 보관해야 하는 이유(없으면 빈 문자열).

    '대기(피클검수)'도 같은 기준으로 본다 — 36시간 넘게 검수되지 않은 초안은 새 카드로 교체한다.
    2027-01-02: 종료 카드(폐기·종결·완료)도 일정 시간이 지나면 보관해 활성 대기열 자리를 되찾는다.
    """
    st = str(x.get("status") or "")
    if st in TERMINAL_KEEP_HOURS:
        age_h = (now.timestamp() - _ts(x.get("created_at"))) / 3600 if _ts(x.get("created_at")) else 0
        if age_h > TERMINAL_KEEP_HOURS[st]:
            return f"종료 카드({st}) 정리 — {int(age_h)}시간 경과(활성 대기열 상한 보호)"
        return ""
    if st not in ("대기", PICKLE_REVIEW_STATUS):
        return ""
    # 마감이 지난 공모전 카드는 접수할 수 없다 → 보관(근거로 남긴다)
    if x.get("category") == "contest" and x.get("deadline"):
        try:
            t = datetime.fromisoformat(str(x["deadline"]).replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=KST)
            if t < now:
                return "마감 지남 — 접수 불가(기록만 보관)"
        except Exception:                                # noqa: BLE001
            pass
    age_h = (now.timestamp() - _ts(x.get("created_at"))) / 3600 if _ts(x.get("created_at")) else 0
    if age_h > STALE_HOURS:
        return f"오래된 대기({int(age_h)}시간 경과) — 새 카드로 교체"
    return ""


def _archive(x: dict, archive: list, why: str, now: datetime) -> None:
    """대기에서 빼고 이유와 함께 보관(본문은 버리고 제목·채널·이유만 남긴다)."""
    archive.append({
        "id": x.get("id"), "title": x.get("title"), "platform": x.get("platform"),
        "platform_key": x.get("platform_key"), "category": x.get("category"),
        "created_at": x.get("created_at"), "archived_at": now.isoformat(timespec="seconds"),
        "why": why,
    })


def _sort_key(x: dict):
    # P7 수익가중(2026-12-20): urgent → 우선도 점수(입점확률×판매확률×예상수익/자원비, 추정) 내림 → 고수익 → 마감 → 최신
    try:
        ps = -float(x.get("priority_score") or 0)
    except Exception:                                                      # noqa: BLE001
        ps = 0.0
    return (0 if x.get("status") == "대기" else 1,
            0 if x.get("urgent") else 1,
            ps,
            _revenue_rank(x),
            _deadline_ts(x),
            -_ts(x.get("created_at")))


def _promo_text(text: str) -> bool:
    """피클 홍보·친구추천 문구인가(발행 금지 규칙)."""
    try:
        import security_gate as SG
        return bool(SG.promo_blocked(text))
    except Exception:                                     # noqa: BLE001
        import re as _re
        return bool(_re.search(r"피클\s*홍보|pickle\.com|친구\s*추천", text or ""))


def purge_promo(old: dict, now: datetime) -> int:
    """대기열의 피클 홍보·친구추천 카드를 '종결'로 확정한다(다시 되살아나지 않는다)."""
    n = 0
    for x in (old or {}).values():
        if x.get("status") == "종결":
            continue
        blob = f"{x.get('title') or ''}\n{x.get('body') or ''}"
        if x.get("referral_code") or _promo_text(blob):
            x["status"] = "종결"
            x["closed_at"] = now.isoformat(timespec="seconds")
            x["blocked_note"] = "피클 홍보·친구추천 — 대표 지시로 영구 종결(2026-12-13)"
            n += 1
    return n


def build(content: dict | None = None) -> dict:
    """이번 회차 카드에서 '바로 올릴 수 있는' 대기 항목을 만든다(이미 있는 id 는 상태 보존).

    2026-12-12 개편 — 60건이 영원히 60건이던 대기열을 '실제로 올릴 수 있는 만큼'으로 바꿨다.
      ① 오래된 대기·마감 지난 공모전·같은 채널 같은 문구 → archive(이유 기록)
      ② 플랫폼별 대기 상한 = 하루 상한 × QUEUE_DAYS(2일치) · 오늘 상한·간격·지문은
         platform_rate_guard 가 판정(사이트 제재 방지)
      ③ 정렬 = 고수익·판매 직결 → 마감 임박 → 최신
    """
    content = content if isinstance(content, dict) else (_load(CONTENT, {}) or {})
    q = load_queue()
    old = {x.get("id"): x for x in q["items"] if isinstance(x, dict)}
    archive = [a for a in (q.get("archive") or []) if isinstance(a, dict)]
    archived_now = 0
    skipped: list[dict] = []
    slot = content.get("slot") or int(_now().strftime("%H%M"))
    date = content.get("edition") or _now().strftime("%Y-%m-%d")
    now = _now()
    live_idx = _live_index()
    auto_direct = 0

    # ── 1. 오래된 대기·마감 지난 카드 정리 ──
    for pid in list(old):
        why = _stale_why(old[pid], now)
        if why:
            _archive(old.pop(pid), archive, why, now)
            archived_now += 1

    # ── 2-0. 같은 제목 '재생성' 카드 중복 정리 (2026-12-19) ──
    #   품질 게이트 미달 카드는 회차마다 같은 제목으로 새 id(ap-…)로 다시 쌓인다
    #   (실측: 에임무비 패키지 13장 · 양동시장 6장 — 429·검수 대기가 아니라 중복 누적).
    #   '재생성'은 승인·발행 대상이 아니므로, 제목·채널이 같은 것 중 최신 1장만 남기고
    #   6시간 지난 오래된 시도는 이유와 함께 보관한다(최근 시도는 이번 회차 처리용으로 남긴다).
    regen = sorted((x for x in old.values() if x.get("status") == "재생성" and not x.get("pickle_reviewed")),
                   key=lambda x: -_ts(x.get("created_at")))
    seen_regen: dict = {}
    for x in regen:
        rk = (x.get("platform_key"), re.sub(r"\s+", " ", str(x.get("title") or "")).strip())
        age_h = (now.timestamp() - _ts(x.get("created_at"))) / 3600 if _ts(x.get("created_at")) else 0
        if rk in seen_regen and age_h > 6:
            _archive(old.pop(x["id"], x), archive,
                     f"같은 제목 재생성 중복({int(age_h)}시간 경과) — 최신 카드만 유지", now)
            archived_now += 1
            continue
        seen_regen.setdefault(rk, x)

    # ── 2. 같은 채널·같은 문구 중복 정리(최신 것만 남긴다) ──
    newest_first = sorted((x for x in old.values() if x.get("status") in ("대기", PICKLE_REVIEW_STATUS)),
                          key=lambda x: -_ts(x.get("created_at")))
    seen_fp = set()
    for x in newest_first:
        k = (x.get("platform_key"), G.fp(x.get("title"), x.get("body")))
        if k in seen_fp:
            _archive(old.pop(x["id"], x), archive, "같은 채널 같은 문구(중복) — 최신 것만 유지", now)
            archived_now += 1
            continue
        seen_fp.add(k)

    # ── 2-1. 플랫폼별 대기 상한으로 줄이기 ──
    #  인스타 하루 2건인데 대기 19건이면 아무도 못 올리고 영원히 19건이다.
    #  '하루 상한 × 2일치'만 남기고 우선순위 낮은(오래된) 것부터 보관한다.
    by_plat: dict[str, list] = {}
    for x in sorted((y for y in old.values() if y.get("status") in WAITING_ST), key=_sort_key):
        by_plat.setdefault(G.norm_key(x.get("platform_key") or ""), []).append(x)
    for k, lst in by_plat.items():
        c = G.cap(k)
        q_cap = (int(c["daily"]) * G.QUEUE_DAYS) if c["daily"] is not None else 12
        for x in lst[q_cap:]:
            _archive(old.pop(x["id"], x), archive,
                     f"플랫폼 대기 상한({q_cap}건 = 하루 {c['daily']}건×{G.QUEUE_DAYS}일)", now)
            archived_now += 1

    # 피클 홍보·친구추천 카드 영구 종결 (2026-12-13 대표 지시 "피클홍보영상 내가 쓰지말랬자나")
    closed = purge_promo(old, now)
    if closed:
        print(f"[pending] 🚫 피클 홍보·친구추천 카드 {closed}건 영구 종결(대표 지시)")

    items = [it for it in (content.get("items") or [])
             if (it.get("category") in PLATFORMS or it.get("platform_override"))
             and len(str(it.get("body") or "")) > 200
             and not it.get("referral_code")          # 추천코드(피클 홍보) 카드는 다시 만들지 않는다
             and not _promo_text(f"{it.get('title') or ''} {it.get('body') or ''}")]
    # 마감 임박·대표 지시 공모전(focus)은 큐 앞으로 당긴다.
    urgent = [it for it in items if it.get("focus") is True]
    rest = [it for it in items if not (it.get("focus") is True)]
    # 분류를 번갈아 배치 — 한 분류가 회차 물량을 다 먹지 않게(공모전·숏폼·쿠팡·전자책·굿즈·번역이 매일 같이 돈다).
    order = ["contest", "coupang", "content", "affiliate", "storefront", "youtube", "growth"]
    buckets: dict[str, list] = {c: [] for c in order}
    other: list = []
    for it in rest:
        (buckets.get(it.get("category")) or other).append(it)
    for c in buckets:
        buckets[c].sort(key=lambda it: (0 if any(w in f"{it.get('track') or ''} {it.get('title') or ''}"
                                                        for w in SALE_WORDS) else 1,
                                        PRIORITY.get(c, 9)))
    inter: list = []
    while any(buckets.values()):
        for c in order:
            if buckets[c]:
                inter.append(buckets[c].pop(0))
    items = urgent + inter + other

    # 플랫폼별 '지금 대기 중' 개수 — 상한(하루 상한 × 2일)까지만 쌓는다.
    active_per: dict[str, int] = {}
    for x in old.values():
        if x.get("status") in WAITING_ST:
            k = G.norm_key(x.get("platform_key") or "")
            active_per[k] = active_per.get(k, 0) + 1

    # ── 2-2. 이미 라이브에 올라간 카드는 '대기'가 아니라 '완료(자동 직행)'로 바꾼다 ──
    #   (자동 가능한 건 그 회차에 이미 발행됐는데 대기열에 또 쌓여 '대기 80건'으로 보이던 문제)
    for x in list(old.values()):
        if x.get("status") != "대기" or x.get("platform_override") or x.get("referral_code"):
            continue
        if (x.get("category") or "") not in AUTO_DIRECT_CATS:
            continue
        url = _live_url_for({"id": (x.get("source") or "").split(":")[-1], "title": x.get("title")},
                            str(x.get("title") or ""), live_idx)
        if url:
            x["status"] = "완료"
            x["publish_mode"] = "자동 직행(Pages 라이브)"
            x["publish_url"] = url
            x["platform_prev"] = x.get("platform")
            x["platform"] = "자동 발행 페이지(Pages)"
            x["platform_key"] = "live_direct"
            x["done_at"] = x.get("done_at") or now.isoformat(timespec="seconds")
            x["note"] = "같은 회차에 사이트 가이드 페이지로 자동 배포됨(로그인 불필요). 블로그 확장 발행은 선택."
            auto_direct += 1

    made = 0
    approval_locked = 0
    approval_auto = 0          # #49434 — 승인 없이 바로 상품화(READY_TO_PUBLISH)한 건수
    # ② 실제 무료 LLM 심사위원 호출 예산 — 전체 후보가 아니라 상위 후보 선별분만(회차 최대 N건).
    try:
        llm_judge_left = max(0, int(os.environ.get("NH_CONTEST_LLM_MAX", "3") or 3))
    except Exception:                                                    # noqa: BLE001
        llm_judge_left = 3
    llm_judge_used = 0
    seen_key = {(x.get("platform_key"), str(x.get("title") or "").strip()) for x in old.values()}
    # 🧾 재고 없는 공장 (Step 2 · 2026-12-19) — 대기 재고가 많으면 신규 저가치 생산을 억제한다.
    inv = WC.inventory_state(list(old.values())) if WC is not None else {}
    idle_plan = WC.apply_idle_flags(WC.idle_priority_plan(list(old.values()))) if WC is not None else []
    for it in items:
        cat = it.get("category")
        auto_gate = None
        already_reviewed = it.get("pickle_reviewed") is True
        # 🎯 Opportunity Hunter 게이트 (P13 · 2026-12-20) — 탐색 결과를 바로 생산하지 않는다.
        #   발견→검증→스코어링→소규모 실험(pilot) 통과분만 생산 대기열로 들어온다.
        if OH is not None and (it.get("hunter_candidate") is True or str(it.get("source") or "") == "opportunity"):
            try:
                hg = OH.gate_item(it, now=now)
                if not hg.get("passed"):
                    skipped.append({"platform": "", "key": "", "title": scrub(it.get("title") or "")[:60],
                                    "why": "Opportunity Hunter 게이트: %s" % str(hg.get("reason") or hg.get("stage") or "")[:90]})
                    continue
                it = dict(it)
                it["hunter_gate"] = {"stage": hg.get("stage"), "score": hg.get("score"), "passed": True}
            except Exception:                                    # noqa: BLE001 - 게이트 오류가 회차를 멈추지 않는다
                pass
        # 🧬 중복 제거 엔진 (P11 · 2026-12-20) — 기존 산출물·대기열과 제목·키워드·의도 유사도 비교 → 중복 제작 차단.
        if FI is not None and not it.get("approval_required") and not already_reviewed:
            try:
                dd = FI.dedupe_idea(it, list(old.values()))
                if dd.get("duplicate"):
                    skipped.append({"platform": "", "key": "", "title": scrub(it.get("title") or "")[:60],
                                    "why": "중복 제작 차단(유사 %.2f · %s) — 기존 결과 재사용" % (float(dd.get("score") or 0), dd.get("match_id") or "")})
                    continue
            except Exception:                                    # noqa: BLE001
                pass
        # 💰 P7 수익가중 Scheduler — 낮은 ROI 작업의 과생산을 억제한다(추정치 기준 · actual_revenue 아님).
        if WC is not None and it.get("focus") is not True and not already_reviewed and it.get("approval_required") is not True:
            try:
                if WC.should_suppress_low_roi(it):
                    ps0 = WC.priority_score(it)
                    skipped.append({"platform": "", "key": "", "title": scrub(it.get("title") or "")[:60],
                                    "why": "ROI 낮음(우선도 %.0f < %.0f) — 과생산 억제" % (float(ps0.get("score") or 0), float(WC.LOW_ROI_FLOOR))})
                    continue
            except Exception:                                    # noqa: BLE001
                pass
        # 대기 재고 압박 시: 저가치 카테고리의 신규 카드(승인·검수된 것 제외)는 이번 회차에 만들지 않는다.
        if (WC is not None and inv.get("suppress_new_production")
                and str(cat) in WC.LOW_VALUE_CATS and it.get("focus") is not True
                and not already_reviewed and it.get("approval_required") is not True):
            skipped.append({"platform": "", "key": "", "title": scrub(it.get("title") or "")[:60],
                            "why": "재고 없는 공장: 대기 재고 %d건(≥%d) — 신규 저가치 생산 억제"
                                   % (int(inv.get("ready_to_submit") or 0), int(inv.get("limit") or 0))})
            continue
        # 🏆 절대 안전장치 — 대표 승인 전에는 **어떤 자동 발행·제출 경로에도 넣지 않는다.**
        #   대기열에 '승인대기'로만 쌓고, external_publish·live_publish·social_publish 는
        #   '대기' 상태만 집어 가므로 이 카드는 자동으로 외부에 나갈 수 없다(2026-12-16 지시 #42879).
        #   (#49434) 다만 0원·저위험 디지털 상품(개인정보 0건·저작권/법적 리스크 0건·유료결제/계약/전화 아님)은
        #   aurora_productization 게이트가 APPROVED_AUTO 로 판정하면 승인대기로 묶지 않고 바로 상품화·발행 대기열로 보낸다.
        #   (2026-12-18 #49916·#49930) 피클이 이미 직접 검수·수정한 카드(pickle_reviewed: true)는
        #   대표 추가 승인 없이 바로 발행 대기열로 보낸다.
        if it.get("approval_required") is True and not already_reviewed:
            auto_gate = _product_gate(it)
            if not (auto_gate and auto_gate.get("decision") == "APPROVED_AUTO"):
                title0 = scrub(it.get("title") or "").strip()
                apid = (f"ap-{date.replace('-', '')}-{slot:04d}-"
                        f"{re.sub(r'[^a-z0-9]+', '', str(it.get('id') or ''))[-8:] or 'x'}")
                if title0 and apid not in old:
                    rec = {
                        "id": apid, "created_at": now.isoformat(timespec="seconds"),
                        "status": "승인대기",          # '대기'가 아니다 — 자동 발행 대상이 아니다
                        "platform": "🏆 대표 승인 대기(제출 금지)", "platform_key": "ceo_approval",
                        "bundle": it.get("kind") or cat, "category": cat, "field": str(it.get("field") or ""),
                        "actor": "대표", "made_by": "나이트", "priority": 0, "urgent": True,
                        "title": title0, "body": _body(it, "대표 승인 뒤 사람이 제출·게시", "ceo_approval"),
                        "tags": _tags(it), "link": it.get("url") or "",
                        "how": "완성본·검수표 확인 → 대표 승인 → 접수 화면에서 제출 → 접수번호 저장",
                        "note": "승인 전 자동 제출·발송·게시 금지(자동화가 만드는 마지막 상태는 '승인 대기')입니다.",
                        "source": f"{cat}:{it.get('id')}", "publish_url": "", "done_at": "", "slot": slot,
                        "approval_required": True, "approval_state": "awaiting_ceo",
                        "dawn_id": it.get("dawn_id") or "", "deadline": it.get("deadline") or it.get("when") or "",
                        "blocked_note": it.get("blocked_note") or "", "source_track": it.get("track") or "",
                    }
                    if WC is not None:
                        rec.update(WC.contract_fields(it, day=date, source_key=f"{cat}:{it.get('id')}",
                                                      category=cat, status="승인대기"))
                        # 🏆 #51634 간단 고상금 공모전 트랙 — 캡틴 fast-lane 이 1차 초안만 직접 제작(승인 잠금 유지).
                        try:
                            _st = WC.contest_simple_track(it)
                            if _st.get("eligible"):
                                rec["contest_simple_track"] = True
                                rec["contest_track"] = WC.CONTEST_SIMPLE_TRACK
                                rec["executor"] = WC.CAPTAIN_FAST_LANE
                                rec["first_draft_only"] = True
                                rec["approval_lock"] = "WAITING_APPROVAL"
                                rec["actor"] = "캡틴(fast-lane)"
                        except Exception:                    # noqa: BLE001
                            pass
                    # 🏆 1등 프리미엄 잠금 — 100점 + 배점 1:1·실제 근거·미사여구/자리표시 0건을 갖춘 완성본만 승인대기.
                    ok, miss = _premium_ready(rec)
                    if ok:
                        rec["status"] = "승인대기"
                        rec["approval_state"] = "awaiting_ceo"
                        approval_locked += 1
                    else:
                        rec["status"] = "재생성"
                        rec["approval_state"] = "regenerate"
                        rec["premium_missing"] = [str(m)[:120] for m in miss[:5]]
                        rec["note"] = ("100점 미만·1등 프리미엄 미달 — 승인대기 아님. 배점표 1:1 대응·실제 근거·"
                                       "추상적 미사여구/자리표시 0건으로 다시 쓴 뒤 승인대기로 올립니다.")
                    # ⚖️ 독립 심사위원 게이트 (#51409) — 제작 AI 와 분리된 '심사위원 관점' 채점.
                    #   <80 폐기 · <90 자동 개선 · 95 이상 최종 후보. (승인 잠금·제출 금지는 그대로)
                    #   ② 2026-12-20: 상위 후보 선별분만 무료 LLM 심사위원 병렬 호출(use_llm) — 예산 소진 시 루브릭만.
                    if CJ is not None:
                        try:
                            use_judge_llm = False
                            if llm_judge_left > 0 and hasattr(CJ, "llm_judge_enabled") and CJ.llm_judge_enabled():
                                try:
                                    aw = CJ.award_probability(it, now) if hasattr(CJ, "award_probability") else {}
                                    if it.get("focus") is True or float(aw.get("score") or 0) >= 45.0:
                                        use_judge_llm = True
                                except Exception:                    # noqa: BLE001
                                    use_judge_llm = False
                            jr = CJ.judge_review(rec, now=now, use_llm=use_judge_llm,
                                                 producer_provider=str(it.get("producer_provider") or os.environ.get("NH_PRODUCER_PROVIDER", "")))
                            if jr.get("llm_judge_used"):
                                llm_judge_left -= 1
                                llm_judge_used += 1
                                rec["llm_judge_used"] = True
                            rec["judge_review"] = CJ.judge_compact(jr)
                            rec["judge_score"] = jr["judge_score"]
                            rec["judge_verdict"] = jr["verdict"]
                            rec["judge_why_reject"] = list(jr["why_reject"])[:4]
                            rec["rework_actions"] = list(jr["improve_actions"])[:5]
                            # 🌊 에코 1등 게이트(#57133) — 창의성·규격·금칙어·보안·현실성 검수 + 90/95점.
                            #   ready = 95점 이상(FINAL_CANDIDATE) + 검수 5종 통과 → 그때만 '승인대기'(ready)로 올린다.
                            echo_pstat = ""
                            if CE is not None:
                                try:
                                    aud = CE.audit_card(rec)
                                    echo_pstat, echo_why = CE.promote_status(jr, aud)
                                    rec["echo_ready"] = bool(echo_pstat == "ready")
                                    rec["echo_verdict"] = echo_pstat
                                    rec["echo_audit"] = {"ok": bool(aud.get("ok")),
                                                         "missing": list(aud.get("missing") or [])[:5],
                                                         "creativity_score": (aud.get("checks") or {}).get("creativity", {}).get("score")}
                                    rec["echo_reasons"] = list(echo_why or [])[:5]
                                    rec["echo_panel"] = (jr.get("llm_judge_panel") or {}).get("engines") or []
                                except Exception:                    # noqa: BLE001 - 검수 실패가 심사 판정을 지우지 않는다
                                    echo_pstat = ""
                            if jr["verdict"] == "DISCARD":
                                rec["status"] = "폐기"
                                rec["approval_state"] = "discarded"
                                rec["note"] = ("⚖️ 독립 심사위원 게이트: %s점 — 80점 미만 폐기. "
                                               % jr["judge_score"]) + "; ".join(jr["why_reject"][:2])
                            elif rec["status"] == "승인대기" and (jr["verdict"] != "FINAL_CANDIDATE" or echo_pstat in ("재생성", "폐기")):
                                rec["status"] = "재생성"
                                rec["approval_state"] = "regenerate"
                                rec["premium_missing"] = list(rec.get("premium_missing") or [])[:5] or list(jr["why_reject"])[:5]
                                why_more = (" · 검수: " + "; ".join(list(rec.get("echo_reasons") or [])[:2])) if echo_pstat == "재생성" else ""
                                rec["note"] = (("⚖️ 독립 심사위원 %s점 — 95점 이상 + 창의성·규격·금칙어·보안·현실성 검수 통과만 최종 후보. "
                                               "자동 개선 뒤 다시 심사합니다." % jr["judge_score"]) + why_more)
                        except Exception:                    # noqa: BLE001 - 심사 실패가 카드 생성을 막지 않는다
                            pass
                    old[apid] = rec
                continue
            # ↓ 게이트 APPROVED_AUTO — 승인 잠금을 풀고 아래 일반 상품화·발행 대기열 경로로 보낸다.
            approval_auto += 1
            it = dict(it)
            it["approval_required"] = False
        if already_reviewed:
            # 피클 직접 검수·수정 완료(pickle_reviewed: true) — 대표 추가 승인 없이 바로 발행 대기열로.
            it = dict(it)
            it["approval_required"] = False
            it["approval_state"] = "pickle_reviewed"
        # 카드가 자기 플랫폼을 지정할 수 있다(피클 홍보 = 쇼츠·릴스·틱톡·블로그·스레드).
        plats = _platforms_for(it)
        for pi, (label, key, how, note) in enumerate(plats):
            if made >= NEW_PER_RUN:
                break
            title = scrub(it.get("title") or "").strip()
            if not title:
                continue
            # 같은 카드·같은 올릐 곳은 한 번만 — 회차마다 제목만 바뀌어 중복으로 쌓이지 않게 한다.
            if (key, title) in seen_key:
                continue
            live_url = _live_url_for(it, title, live_idx) if (cat in AUTO_DIRECT_CATS and not it.get("platform_override")) else ""
            src_key = f"{cat}:{it.get('id')}"
            pid = f"pp-{date.replace('-', '')}-{slot:04d}-{cat[:4]}-{pi}-" \
                  f"{re.sub(r'[^a-z0-9]+', '', str(it.get('id') or ''))[-8:] or 'x'}"
            if live_url:
                # 2027-01-02 수리 — 같은 카드의 자동 라이브 기록을 회차마다 새 id 로 또 쌓지 않는다
                #   (auto-content 에 남은 카드가 매 회차 새 완료 레코드를 만들어 대기열을 채우던 문제).
                if any(v.get("platform_key") == "live_direct" and str(v.get("source") or "") == src_key
                       for v in old.values()):
                    break
                # 자동으로 라이브 배포된 카드 — 대기열 대신 '완료' 한 줄로 기록하고 다음 카드로.
                dpid = f"pp-{date.replace('-', '')}-{slot:04d}-{cat[:4]}-live-" \
                       f"{re.sub(r'[^a-z0-9]+', '', str(it.get('id') or ''))[-8:] or 'x'}"
                if dpid not in old and made < NEW_PER_RUN:
                    old[dpid] = {
                        "id": dpid, "created_at": now.isoformat(timespec="seconds"),
                        "status": "완료", "platform": "자동 발행 페이지(Pages)", "platform_key": "live_direct",
                        "bundle": it.get("kind") or cat, "category": cat, "field": str(it.get("field") or ""),
                        "actor": "나이트",
                        "made_by": "나이트", "priority": PRIORITY.get(cat, 9), "urgent": False,
                        "title": title, "body": _body(it, "자동 발행 — 사이트 가이드 페이지로 배포"),
                        "tags": _tags(it), "link": live_url, "how": "자동(코드가 발행)",
                        "note": "로그인·본인인증 없이 사이트에 바로 배포된 카드입니다(대기 0건).",
                        "source": f"{cat}:{it.get('id')}", "publish_url": live_url,
                        "publish_mode": "자동 직행(Pages 라이브)",
                        "done_at": now.isoformat(timespec="seconds"), "slot": slot,
                        "ready_at": now.isoformat(timespec="seconds"),
                        "listed_at": now.isoformat(timespec="seconds"),
                        "blocked_note": "", "deadline": it.get("deadline") or it.get("when") or "",
                        "referral_version": None, "referral_code": "", "source_track": it.get("track") or "",
                    }
                    if WC is not None:
                        old[dpid].update(WC.contract_fields(it, day=date, source_key=f"{cat}:{it.get('id')}",
                                                           category=cat, status="완료"))
                    if auto_gate is not None:
                        old[dpid]["productization"] = AGATE.compact(auto_gate)
                    auto_direct += 1
                made += 1
                break
            if pid in old:
                continue
            # ── 제재 방지 게이트 ──
            c = G.cap(key)
            q_cap = (int(c["daily"]) * G.QUEUE_DAYS) if c["daily"] is not None else 12
            if active_per.get(c["key"], 0) >= q_cap:
                skipped.append({"platform": label, "key": c["key"],
                                "why": f"대기 상한({active_per.get(c['key'], 0)}/{q_cap}건) — 오늘 몫이 차서 다음으로"})
                continue
            body_text = _body(it, note, key)
            try:
                verdict = G.check(key, title, body_text, source=f"{cat}:{it.get('id')}",
                                  category=str(cat or ""))
            except Exception as exc:                         # noqa: BLE001 - 단일 채널 실패는 그 Job 만 격리(무중단)
                iso = WC.isolate_blocked_job({"job_id": WC.job_id_for(f"{cat}:{it.get('id')}", date) if WC else "",
                                              "title": title, "category": cat}, error=str(exc), now=now) if WC else {}
                skipped.append({"platform": label, "key": c["key"],
                                "why": "Job 격리(%s) — 나머지 Queue 계속: %s" % (iso.get("action") or "HOLD", str(exc)[:80])})
                continue
            if not verdict.get("ok"):
                skipped.append({"platform": label, "key": c["key"], "why": verdict.get("reason", "")})
                continue
            # 2026-12-18 #49916·#49930 2트랙 검수 관문 — 공장 초안을 피클 검수 없이 바로 외부 발행하지 않는다.
            #   2026-12-20 #51621 적정품질 — 일반 트랙은 GOOD_ENOUGH_TO_SELL(85+·결함 0·판매가능)이면 90~95점을 기다리지 않는다.
            elite_ok = bool(elite_quality_pass(it))
            review_req = (not already_reviewed) and needs_pickle_review(it)
            item_status = PICKLE_REVIEW_STATUS if review_req else "대기"
            qtier = WC.quality_tier(it, score=quality_score_of(it)) if WC is not None else {}
            old[pid] = {
                "id": pid,
                "created_at": now.isoformat(timespec="seconds"),
                "status": item_status,
                "pickle_reviewed": bool(already_reviewed),
                "pickle_reviewed_at": now.isoformat(timespec="seconds") if already_reviewed else "",
                "pickle_review_required": bool(review_req),
                "elite_pass": elite_ok,
                "good_enough": bool(qtier.get("tier") == "GOOD_ENOUGH_TO_SELL") if qtier else False,
                "quality_tier": qtier.get("tier") if qtier else "",
                "quality_score": quality_score_of(it),
                "ready_at": now.isoformat(timespec="seconds") if item_status == "대기" else "",
                "platform": label,
                "platform_key": key,
                "bundle": it.get("kind") or cat,
                "category": cat,
                "field": str(it.get("field") or ""),
                # 담당 주체 — 마무리(외부 로그인·게시·제출)는 피클, 기획·검수는 캡틴, 무인 제작은 나이트.
                "actor": "피클",
                "made_by": _made_by(cat),
                "priority": 0 if (it.get("focus") is True or it.get("referral_code")) else PRIORITY.get(cat, 9),
                "urgent": bool(it.get("focus") is True or it.get("referral_code")),
                "title": title,
                "body": body_text,
                "tags": _tags(it),
                # 표준 레이아웃 산출물 — 외부 발행기가 이미지·진입로를 그대로 쓴다(2026-12-16)
                "image": str(it.get("image") or ""),
                "cta": [c for c in (it.get("cta") or []) if isinstance(c, dict)][:3],
                "link": (it.get("cta") or [{}])[0].get("url") or DEALS,
                "how": how,
                "note": note,
                "source": f"{cat}:{it.get('id')}",
                "publish_url": "",
                "done_at": "",
                "slot": slot,
                # 공모전 자격·막힘 사유와 피클 홍보 코드 버전 — quality100 이 그대로 사유로 쓴다.
                "blocked_note": it.get("blocked_note") or "",
                "deadline": it.get("deadline") or it.get("when") or "",
                "referral_version": it.get("referral_version"),
                "referral_code": it.get("referral_code") or "",
                "source_track": it.get("track") or "",
            }
            if WC is not None:
                old[pid].update(WC.contract_fields(it, day=date, source_key=f"{cat}:{it.get('id')}",
                                                  category=cat, status=item_status, job_id=""))
                # job_id 는 방금 만든 카드 id 기준으로 결정적 생성(같은 카드 = 같은 job)
                old[pid]["job_id"] = WC.job_id_for(f"{cat}:{it.get('id')}", date)
                old[pid]["next_stage"] = WC.next_stage_of(old[pid]["stage"])
            if FI is not None:
                try:
                    # 미리 보기: 실패 KB 에서 유사 패턴 사전 회피 힌트 (P11)
                    old[pid]["avoid_hints"] = (FI.failure_kb_hints(it) or {}).get("hints") or []
                    # A/B 실험군 배정 (P14) — job_id 기반 결정적 배정
                    old[pid]["ab_variant"] = FI.ab_variant_for(old[pid].get("job_id") or pid)
                    old[pid]["ab_experiment"] = FI.ab_experiment_for(it, card_id=pid)
                except Exception:                        # noqa: BLE001 - 보조 엔진 실패가 카드 생성을 막지 않는다
                    pass
            if WC is not None:
                try:
                    old[pid]["priority_score"] = WC.priority_score(old[pid]).get("score")
                except Exception:                        # noqa: BLE001
                    pass
            if auto_gate is not None:
                old[pid]["productization"] = AGATE.compact(auto_gate)
                old[pid]["note"] = (str(old[pid].get("note") or "") +
                                    " · 무승인 0원 상품화 게이트 통과(READY_TO_PUBLISH, #49434)").strip(" ·")
            if review_req:
                old[pid]["note"] = (str(old[pid].get("note") or "") +
                                    " · 피클 검수 대기 — pickle_reviewed: true(피클 검수·수정 완료) 전에는 발행 금지").strip(" ·")
            seen_key.add((key, title))
            active_per[c["key"]] = active_per.get(c["key"], 0) + 1
            made += 1
        if made >= NEW_PER_RUN:
            break

    # ── 2-3. 이미 '승인대기'로 쌓인 공모전 카드도 매 회차 1등 프리미엄 기준으로 다시 본다 ──
    #   2026-12-16 대표 지시 #43570·#43583 — 100점 미만·허접 초안은 승인대기에 두지 않는다.
    for x in list(old.values()):
        if x.get("status") != "승인대기" or str(x.get("category") or "") != "contest":
            continue
        ok, miss = _premium_ready(x)
        if not ok:
            x["status"] = "재생성"
            x["approval_state"] = "regenerate"
            x["premium_missing"] = [str(m)[:120] for m in miss[:5]]
            x["note"] = ("100점 미만·1등 프리미엄 미달 — 승인대기 해제. 배점표 1:1 대응·실제 근거·"
                         "추상적 미사여구/자리표시 0건으로 다시 쓴 뒤 승인대기로 올립니다.")

    # ── 2-3-b. 이미 '승인대기'로 묶여 있던 카드도 게이트를 다시 본다 (#49434) ──
    #   공모전이 아닌 0원·저위험 디지털 상품이 승인대기에 남아 있으면 바로 상품화(대기)로 내보낸다.
    for x in list(old.values()):
        if x.get("status") != "승인대기" or str(x.get("category") or "") == "contest":
            continue
        g = _product_gate(x)
        if g and g.get("decision") == "APPROVED_AUTO":
            x["approval_required"] = False
            x["productization"] = AGATE.compact(g)
            okay_review = x.get("pickle_reviewed") is True
            el = bool(elite_quality_pass(x))
            x["elite_pass"] = el
            x["quality_score"] = quality_score_of(x)
            if okay_review or (el and not _wants_pickle_review(x)):
                x["status"] = "대기"
                x["approval_state"] = "pickle_reviewed" if okay_review else "auto_productized"
                x["note"] = ("무승인 0원 상품화 게이트 통과(READY_TO_PUBLISH) — "
                             + ("피클 검수 완료" if okay_review else "정예 품질 통과") + " — 발행 대기열로 이동.")
            else:
                # 2026-12-18 #49916·#49930 — 정예 기준 미달·중요 트랙은 피클 직접 검수 뒤에만 발행한다.
                x["status"] = PICKLE_REVIEW_STATUS
                x["pickle_review_required"] = True
                x.setdefault("pickle_reviewed", False)
                x["note"] = ("0원 상품화 게이트는 통과했으나 정예 기준(90점+·교차검수) 미달 또는 중요 트랙 — "
                             "피클 검수·수정(pickle_reviewed: true) 뒤에 발행합니다.")
            approval_auto += 1

    # ── 2-4. 2트랙 검수 관문 재확인 (2026-12-18 #49916·#49930) ──────────────────
    #   기존 '대기' 카드도 다시 본다 — 피클 검수(pickle_reviewed)도 없고 정예 품질(90점+·교차검수)도
    #   아니면 '대기(피클검수)'로 내려 발행 경로에서 빼 둔다. 일반 트랙 정예는 대기 그대로 둔다.
    review_demoted = 0
    for x in list(old.values()):
        if x.get("status") != "대기" or x.get("pickle_reviewed") is True:
            continue
        if (x.get("elite_pass") is True or x.get("good_enough") is True) and not _wants_pickle_review(x):
            continue
        el = bool(elite_quality_pass(x))
        x["elite_pass"] = el
        x["quality_score"] = quality_score_of(x)
        ge = bool(WC is not None and WC.good_enough_pass(x)) if WC is not None else False
        x["good_enough"] = ge
        if (el or ge) and not _wants_pickle_review(x):
            continue
        x["status"] = PICKLE_REVIEW_STATUS
        x["pickle_review_required"] = True
        x.setdefault("pickle_reviewed", False)
        x["note"] = (str(x.get("note") or "") +
                     " · 피클 검수 대기 — 정예(90점+)/적정품질 미달 또는 중요 트랙: pickle_reviewed: true 뒤에 발행").strip(" ·")
        review_demoted += 1

    # ── 2-5. Work Contract 필드 보강 + ④ TARGETED_REWORK 실행 + 🧠 10대 엔진 (2026-12-20) ──
    tgt_summary = {"applied": 0, "needs_generation": 0, "dead_end_hold": 0, "reanalysis": 0}
    if WC is not None:
        for x in old.values():
            WC.ensure_contract(x, day=date)
            if str(x.get("status") or "") == "재생성":
                rtxt = " ".join(str(m) for m in (x.get("premium_missing") or [])) or str(x.get("note") or "")
                if not x.get("root_cause"):
                    rj = WC.classify_rejection(rtxt)
                    x["root_cause"] = rj["root_cause"]
                    x["rework_action"] = rj["rework_action"]
                    x["stage"] = WC.ST_REWORK
                    x["next_stage"] = WC.ST_QUALITY
                    x["targeted_rework"] = bool(rj.get("targeted"))
                # ④ P4 TARGETED_REWORK 실행 경로 — 계획이 없는 카드만 한 번 적용(전체 재생성 0 · 해당 부위만).
                if not x.get("rework_plan"):
                    try:
                        tr = WC.apply_targeted_rework(x, root_cause=x.get("root_cause"), reason=rtxt, now=now)
                        if tr.get("applied"):
                            tgt_summary["applied"] += 1
                        if tr.get("needs_generation"):
                            tgt_summary["needs_generation"] += 1
                    except Exception:                    # noqa: BLE001
                        pass
                # 🛑 Dead-End Detector (P12) — 3회 실패 → 원인 재분석 강제, 5회 실패 → 자동 보류/폐기.
                if FI is not None:
                    try:
                        de = FI.dead_end_check(x, now=now)
                        x["dead_end"] = de.get("action")
                        if de.get("retire"):
                            x["status"] = "종결"
                            x["note"] = (str(x.get("note") or "") + " · 🛑 무한 재시도 차단: 5회 실패 — 자동 보류/종결").strip(" ·")
                            tgt_summary["dead_end_hold"] += 1
                        elif de.get("force_reanalyze"):
                            x["needs_reanalysis"] = True
                            tgt_summary["reanalysis"] += 1
                    except Exception:                    # noqa: BLE001
                        pass
                # 🧾 실패 원인 지식DB (P11) — 거절·Judge 실패 원인을 누적 저장(카드당 1회).
                if FI is not None and not x.get("failure_recorded"):
                    try:
                        FI.failure_kb_add(x.get("root_cause") or "UNKNOWN", detail=rtxt[:160],
                                          category=str(x.get("category") or ""), platform=str(x.get("platform_key") or ""),
                                          title=str(x.get("title") or ""), source="rework", now=now)
                        x["failure_recorded"] = True
                    except Exception:                    # noqa: BLE001
                        pass
            # 📦 제품 수명주기 + 자동 폐기/중단 Gate (P12) + 성공기억 (P11)
            if FI is not None:
                try:
                    lc = FI.lifecycle_transition(x, now=now)
                    x["lifecycle_stage"] = lc.get("stage")
                    x["lifecycle_reason"] = lc.get("reason")
                    rg = FI.auto_retire_gate(x, now=now)
                    if rg.get("retire") and x.get("status") in WAITING_ST and not x.get("urgent"):
                        x["retired"] = True
                        x["retire_reason"] = rg.get("reason")
                    if x.get("status") == "완료" and (x.get("sales") or x.get("outcome") == "success"):
                        FI.success_memory_record(x, outcome={"sales": x.get("sales") or 1,
                                                              "platform": x.get("platform_key"),
                                                              "revenue": x.get("revenue") or 0}, now=now)
                except Exception:                        # noqa: BLE001
                    pass
            # 💰 P7 수익가중 우선도(추정) — 카드마다 점수·구성요소 저장
            try:
                ps = WC.priority_score(x)
                x["priority_score"] = ps.get("score")
                x["priority_components"] = ps.get("components")
                x["priority_estimated"] = True
            except Exception:                            # noqa: BLE001
                pass

    # ── 3. 정리 — 대기 우선순위(고수익·판매 → 마감 임박 → 최신)로 앞에, 완료는 뒤에 ──
    arr = list(old.values())
    arr.sort(key=_sort_key)
    # 활성(대기+보류)이 ACTIVE_MAX 를 넘으면 우선순위 낮은 대기부터 보관
    active_n = sum(1 for x in arr if x.get("status") in WAITING_ST)
    if active_n > ACTIVE_MAX:
        keep, over = [], active_n - ACTIVE_MAX
        for x in arr:
            if over > 0 and x.get("status") == "대기" and not x.get("urgent"):
                _archive(x, archive, f"대기 상한 초과({ACTIVE_MAX}건) — 우선순위 낮음", now)
                archived_now += 1
                over -= 1
                continue
            keep.append(x)
        arr = keep
        arr.sort(key=_sort_key)
    overflow = [x for x in arr[MAX_ITEMS:] if x.get("status") != "승인대기"]
    for x in overflow:
        _archive(x, archive, "파일 상한 초과", now)
    # 승인 대기 카드는 대표가 보기 전에 지우지 않는다(상한 밖으로 밀려도 남긴다).
    arr = arr[:MAX_ITEMS] + [x for x in arr[MAX_ITEMS:] if x.get("status") == "승인대기"]
    q["items"] = arr
    q["archive"] = archive[-ARCHIVE_MAX:]
    q["archive_total"] = int(q.get("archive_total") or 0) + archived_now
    q["archived_this_run"] = archived_now
    q["skipped_by_guard"] = skipped[:20]
    q["count"] = len(arr)
    q["pending"] = sum(1 for x in arr if x.get("status") == "대기")
    q["pickle_review_pending"] = sum(1 for x in arr if x.get("status") == PICKLE_REVIEW_STATUS)
    q["pickle_review_demoted_this_run"] = review_demoted
    q["done"] = sum(1 for x in arr if x.get("status") == "완료")
    q["new_this_run"] = made
    q["auto_direct"] = auto_direct
    q["direct_total"] = sum(1 for x in arr if x.get("platform_key") == "live_direct")
    q["blocked_login"] = sum(1 for x in arr if x.get("status") in ("대기", "보류"))
    q["approval_pending"] = sum(1 for x in arr if x.get("status") == "승인대기")
    q["approval_locked_this_run"] = approval_locked
    q["productization_auto_this_run"] = approval_auto
    q["productization_gate"] = (getattr(AGATE, "GATE_BUILD", "") if AGATE is not None else "")
    q["approval_rule"] = ("공모전 등 중요 카드는 대표 승인 전 '승인대기'로만 쌓이고 자동 발행·제출·게시 경로에 들어가지 않는다. "
                          "2트랙 검수 관문(2026-12-18 #49916·#49930): 일반 0원 디지털(가이드·제휴·블로그) 트랙은 "
                          "품질 3단 검수(90점+·교차검수 통과) 정예만 바로 발행('대기')하고, 고상금 공모전·유료/브랜드 "
                          "중요 트랙과 정예 미달 초안은 '대기(피클검수)'로 쌓아 피클 직접 검수·수정(pickle_reviewed: true) "
                          "뒤에만 대표 추가 승인 없이 발행한다.")
    if CJ is not None:
        jv = {}
        for x in arr:
            v = str(x.get("judge_verdict") or "")
            if v:
                jv[v] = jv.get(v, 0) + 1
        q["contest_judge"] = {"build": CJ.CONTEST_JUDGE_BUILD, "verdicts": jv,
                              "llm_judge_used_this_run": llm_judge_used,
                              "llm_judge_max_per_run": int(os.environ.get("NH_CONTEST_LLM_MAX", "3") or 3),
                              "thresholds": {"discard_lt": CJ.TH_DISCARD, "improve_lt": CJ.TH_IMPROVE,
                                             "final_gte": CJ.TH_FINAL},
                              "rule": "독립 심사위원(제작 AI 와 분리): 80점 미만 폐기 · 90점 미만 자동 개선 · 95점 이상 최종 후보"}
    if WC is not None:
        inv_end = WC.inventory_state(arr)
        q["inventory"] = inv_end
        q["idle_priority"] = WC.apply_idle_flags(WC.idle_priority_plan(arr))
        q["contract_build"] = WC.WC_BUILD
        q["contest_simple_track"] = {
            "count": sum(1 for x in arr if x.get("contest_simple_track")),
            "executor": getattr(WC, "CAPTAIN_FAST_LANE", "captain-fast-lane"),
            "approval_lock": "WAITING_APPROVAL",
            "rule": "간단한 고상금 공모전(텍스트·기획·아이디어 등록·양식 답변·가사 등) 1차 초안은 캡틴 fast-lane 이 직접 제작 — "
                    "최종 제출(SUBMITTED) 전 사용자 승인 잠금(WAITING_APPROVAL)은 그대로",
        }
        q["stage_counts"] = {}
        for x in arr:
            st = str(x.get("stage") or WC.ST_PRODUCED)
            q["stage_counts"][st] = q["stage_counts"].get(st, 0) + 1
        # ④ TARGETED_REWORK 실행 집계
        q["targeted_rework"] = dict(tgt_summary)
        # #51621 TIME_TO_SELL · SALES_STAGE_COUNT / PRODUCED_COUNT 효율
        eff = WC.funnel_efficiency(arr, now=now)
        q["sales_stage"] = {"sales_stage_count": eff["sales_stage_count"], "produced_count": eff["produced_count"],
                            "sales_stage_ratio": eff["sales_stage_ratio"], "listed_count": eff["listed_count"],
                            "listed_ratio": eff["listed_ratio"]}
        q["time_to_sell"] = {"avg_h": eff["time_to_sell_avg_h"], "median_h": eff["time_to_sell_median_h"],
                             "samples": eff["time_to_sell_samples"], "rule": eff["rule"]}
        # ⑤ P7 수익가중 scheduler 요약(추정치 · actual_revenue 아님)
        try:
            sr = WC.scheduler_rank(arr)
            q["scheduler"] = {"build": WC.WC_BUILD, "top_score": sr["top_score"],
                              "low_roi_floor": sr["low_roi_floor"], "suppressed": sr["suppressed"][:10],
                              "top": sr["rows"][:8], "estimated": True, "revenue_basis": "estimate_not_actual",
                              "rule": sr["rule"]}
        except Exception:                                # noqa: BLE001
            pass
        # 🚧 Blocked Job Isolation 집계 — 실패 1건이 공장 전체를 멈추지 않는다
        iso_rows = [x.get("isolation") for x in arr if isinstance(x.get("isolation"), dict)]
        q["blocked_isolation"] = {"isolated": len(iso_rows), "queue_continues": True,
                                  "by_action": {a: sum(1 for r in iso_rows if r.get("action") == a)
                                                for a in getattr(WC, "ISOLATION_ACTIONS", ())},
                                  "rule": "실패한 Job 1건만 RETRY·REWORK·HOLD·REDIRECT·ARCHIVE 로 격리 — 공장 전체·나머지 Queue 는 계속"}
    if FI is not None:
        try:
            q["factory_intelligence"] = FI.summary(arr) if hasattr(FI, "summary") else {}
        except Exception:                                # noqa: BLE001
            pass
    if OH is not None:
        try:
            q["opportunity_hunter"] = OH.status() if hasattr(OH, "status") else {}
        except Exception:                                # noqa: BLE001
            pass
    # 🧬 Captain AI ULTIMATE — 12 Brain 상태 · World Model 예측 vs 실제 매출(오늘 실제 매출: 0원) ·
    #    10대 Engine ROI · Tool Registry(구글 무료 앱·폼·시트·드라이브·검은망고·자체 앱).
    #    실제 대기열(data/pending-publish.json)일 때만 상태 파일을 갱신한다(테스트 임시 경로는 비영속).
    if UB is not None:
        try:
            _live_q = os.path.abspath(QUEUE) == os.path.abspath(os.path.join(ROOT, "data", "pending-publish.json"))
            q["ultimate"] = UB.attach(q, arr, persist=bool(_live_q and UB.persist_enabled()))
        except Exception:                                # noqa: BLE001
            pass
    q["updated_at"] = now.isoformat(timespec="seconds")
    q["note"] = ("나이트호크가 만든 카드를 '제목·본문·태그·링크·올릴 곳·방법'까지 완성해 쌓아 둡니다. "
                 "피클은 --claim 으로 가져가 올리고 --done 으로 URL 을 기록합니다. "
                 "플랫폼별 하루 상한(platform_rate_guard)을 넘는 카드는 쌓지 않고, 오래된 카드는 archive 로 옮깁니다.")
    _write(q)
    try:
        G.write_state(q)                              # 대시보드(data/platform-guard.json)도 같이 갱신
    except Exception as exc:                          # noqa: BLE001 - 화면 파일 실패로 회차를 멈추지 않는다
        print(f"[pending] 플랫폼 한도 화면 파일 갱신 실패(계속): {type(exc).__name__}: {exc}")
    return q


def _ts(v) -> float:
    try:
        return datetime.fromisoformat(str(v)).timestamp()
    except Exception:                                    # noqa: BLE001
        return 0.0


def _write(q: dict) -> None:
    os.makedirs(os.path.dirname(QUEUE), exist_ok=True)
    with open(QUEUE, "w", encoding="utf-8") as f:
        json.dump(q, f, ensure_ascii=False, indent=1)
        f.write("\n")


def mark_done(pid: str, url: str, note: str = "") -> dict:
    q = load_queue()
    hit = None
    for x in q["items"]:
        if x.get("id") == pid:
            hit = x
            break
    if not hit:
        raise SystemExit(f"대기열에 없는 id 입니다: {pid}")
    hit["status"] = "완료"
    hit["publish_url"] = url.strip()
    hit["done_at"] = _now().isoformat(timespec="seconds")
    if note:
        hit["note"] = note
    q["pending"] = sum(1 for x in q["items"] if x.get("status") == "대기")
    q["done"] = sum(1 for x in q["items"] if x.get("status") == "완료")
    q["updated_at"] = hit["done_at"]
    _write(q)
    # 플랫폼 한도 장부에 '오늘 실제로 올라간 1건'을 기록 — 다음 카드부터 상한·간격이 걸린다.
    try:
        G.record(hit.get("platform_key") or hit.get("platform") or "admin",
                 hit.get("id", ""), hit.get("title", ""), hit.get("body", ""), url,
                 source=hit.get("source", ""))
        G.write_state(q)
    except Exception as exc:                             # noqa: BLE001 - 기록 실패로 완료 처리를 되돌리지 않는다
        print(f"[pending] 플랫폼 한도 기록 실패(계속): {type(exc).__name__}: {exc}")
    _record_daily(hit)
    print(f"✅ 완료 기록 · {hit['platform']} · {hit['title'][:50]} · {url}")
    return hit


def mark_hold(pid: str, note: str = "") -> dict:
    q = load_queue()
    for x in q["items"]:
        if x.get("id") == pid:
            x["status"] = "보류"
            if note:
                x["note"] = note
            q["pending"] = sum(1 for i in q["items"] if i.get("status") == "대기")
            q["updated_at"] = _now().isoformat(timespec="seconds")
            _write(q)
            print(f"⏸ 보류 · {x['platform']} · {x['title'][:50]}")
            return x
    raise SystemExit(f"대기열에 없는 id 입니다: {pid}")


def mark_pickle_review(ids: list[str], note: str = "", title: str | None = None,
                       body: str | None = None) -> dict:
    """피클 직접 검수·수정 완료 표시 — pickle_reviewed: true (2026-12-18 #49916·#49930).

    · status 가 '대기(피클검수)' 또는 '승인대기' 면 '대기'로 올려 — 대표 추가 승인 없이 바로 발행되게 한다.
    · title / body 를 주면 검수·수정 내용을 그대로 반영한다.
    """
    q = load_queue()
    idset = set(ids or [])
    hit = []
    now_iso = _now().isoformat(timespec="seconds")
    for x in q["items"]:
        if x.get("id") not in idset:
            continue
        if title:
            x["title"] = scrub(title)
        if body:
            x["body"] = body
        x["pickle_reviewed"] = True
        x["pickle_reviewed_at"] = now_iso
        x["pickle_review_required"] = False
        if note:
            x["pickle_review_note"] = str(note)[:300]
        if x.get("status") in (PICKLE_REVIEW_STATUS, "승인대기"):
            x["status"] = "대기"
            x["approval_required"] = False
            x["approval_state"] = "pickle_reviewed"
        hit.append(x.get("id"))
    if not hit:
        raise SystemExit("대기열에 없는 id 입니다: " + ", ".join(sorted(idset)))
    q["pending"] = sum(1 for i in q["items"] if i.get("status") == "대기")
    q["pickle_review_pending"] = sum(1 for i in q["items"] if i.get("status") == PICKLE_REVIEW_STATUS)
    q["updated_at"] = now_iso
    _write(q)
    print(f"🔎 피클 검수 완료 · pickle_reviewed: true · {len(hit)}건 → 발행 대기(대표 추가 승인 불필요)")
    for h in hit:
        print("  ·", h)
    return {"ok": True, "reviewed": hit, "at": now_iso}


def _record_daily(item: dict) -> None:
    """실제 게시 완료를 오늘 업무 보고의 done 에 남긴다(색인·합계도 다시 계산)."""
    date = _now().strftime("%Y-%m-%d")
    os.makedirs(DAILY_DIR, exist_ok=True)
    path = os.path.join(DAILY_DIR, f"{date}.json")
    day = _load(path, {})
    if not isinstance(day, dict) or not day:
        day = {"schema": 2, "date": date, "updated_at": "", "runs": [], "done": [], "auto": [],
               "queue": [], "totals": {}}
    done = [d for d in (day.get("done") or []) if isinstance(d, dict)]
    entry = {
        "key": f"pending:{item['id']}",
        "at": item.get("done_at") or _now().isoformat(timespec="seconds"),
        "bundle": f"📮 실제 게시 · {item['platform']}",
        "title": f"{item['title']}",
        "status": "게시 완료",
        "link": item.get("publish_url") or "",
        "evidence": f"pending-publish {item['id']} → 실제 발행 URL 기록",
        "kind": "실행",
        "actor": item.get("actor") or "피클",
        "made_by": item.get("made_by") or _made_by(item.get("category") or ""),
    }
    done = [d for d in done if d.get("key") != entry["key"]]
    done.append(entry)
    day["done"] = done[-300:]
    day["updated_at"] = _now().isoformat(timespec="seconds")
    totals = dict(day.get("totals") or {})
    totals["done"] = len(day["done"])
    totals["done_exec"] = sum(1 for d in day["done"] if d.get("kind") != "자동")
    day["totals"] = totals
    with open(path, "w", encoding="utf-8") as f:
        json.dump(day, f, ensure_ascii=False, indent=2)
        f.write("\n")
    # 색인 갱신
    idx = _load(INDEX, {"schema": 1, "days": []})
    days = [d for d in (idx.get("days") or []) if isinstance(d, dict)]
    for d in days:
        if d.get("date") == date:
            d["done"] = totals["done"]
            d["done_exec"] = totals["done_exec"]
            d["updated_at"] = day["updated_at"]
            break
    else:
        days.append({"date": date, "done": totals["done"], "done_exec": totals["done_exec"],
                     "updated_at": day["updated_at"]})
    idx["days"] = sorted(days, key=lambda d: d.get("date") or "", reverse=True)
    idx["count"] = len(idx["days"])
    with open(INDEX, "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=2)
        f.write("\n")


def claim(n: int = 5) -> None:
    q = load_queue()
    pend = [x for x in q["items"] if x.get("status") == "대기"]
    if not pend:
        print("대기 항목이 없습니다. (python3 scripts/track_runner.py 로 회차를 돌리면 새로 쌓입니다)")
        return
    for x in pend[:n]:
        print("=" * 72)
        print(f"[{x['id']}] {x['platform']} · 우선순위 {x.get('priority')}")
        print(f"제목: {x['title']}")
        print(f"태그: {' '.join('#' + t for t in x.get('tags') or [])}")
        print(f"올리는 곳: {x['how']}")
        print(f"요령: {x.get('note', '')}")
        print("-" * 72)
        print(x["body"])
        print()


def main() -> int:
    ap = argparse.ArgumentParser(description="나이트호크 발행 대기열")
    ap.add_argument("--list", action="store_true", help="대기열 목록")
    ap.add_argument("--claim", type=int, default=0, help="다음 N건 출력")
    ap.add_argument("--done", default="", help="완료 처리할 id")
    ap.add_argument("--url", default="", help="실제 발행 URL")
    ap.add_argument("--hold", default="", help="보류 처리할 id")
    ap.add_argument("--note", default="")
    ap.add_argument("--build", action="store_true", help="현재 auto-content.json 으로 대기열 재생성")
    ap.add_argument("--pickle-review", nargs="+", default=None,
                    help="피클 검수·수정 완료 표시할 id (pickle_reviewed: true → 대표 추가 승인 없이 발행 대기)")
    ap.add_argument("--pickle-queue", action="store_true", help="피클 검수 대기('대기(피클검수)') 목록")
    ap.add_argument("--title", default="", help="--pickle-review 왁 함께: 수정한 제목")
    ap.add_argument("--body-file", default="", help="--pickle-review 왁 함께: 수정한 본문 파일")
    args = ap.parse_args()

    if args.pickle_review:
        body = None
        if args.body_file:
            with open(args.body_file, encoding="utf-8") as f:
                body = f.read()
        mark_pickle_review(args.pickle_review, args.note, title=args.title or None, body=body)
        return 0
    if args.pickle_queue:
        q = load_queue()
        rows = [x for x in q["items"] if isinstance(x, dict) and x.get("status") == PICKLE_REVIEW_STATUS]
        print(f"🔎 피클 검수 대기 {len(rows)}건 (pickle_reviewed: true 전에는 발행 금지)")
        for x in rows:
            print(f"  · [{x['id']}] {x.get('platform')} · {x.get('title', '')[:70]}")
        return 0

    if args.build:
        q = build()
        print(f"대기열 {q['count']}건(대기 {q['pending']} · 완료 {q['done']} · 이번 신규 {q['new_this_run']}"
              f" · 보관 {q.get('archived_this_run', 0)}건/누적 {q.get('archive_total', 0)}건)")
        return 0
    if args.done:
        if not args.url:
            raise SystemExit("--url 에 실제 발행 URL 을 넣어 주세요")
        mark_done(args.done, args.url, args.note)
        return 0
    if args.hold:
        mark_hold(args.hold, args.note)
        return 0
    if args.claim:
        claim(args.claim)
        return 0
    q = load_queue()
    print(f"대기열 {q.get('count', 0)}건 · 대기 {q.get('pending', 0)} · 완료 {q.get('done', 0)} · 갱신 {q.get('updated_at', '')}")
    if q.get("archived_this_run"):
        print(f"  이번 회차 보관 {q['archived_this_run']}건(누적 {q.get('archive_total', 0)}건) — 이유는 data/pending-publish.json archive")
    if q.get("skipped_by_guard"):
        print(f"  플랫폼 한도로 걸러진 카드 {len(q['skipped_by_guard'])}건 — 상한·간격·중복 문구")
    for x in q["items"][:40]:
        mark = "✅" if x.get("status") == "완료" else ("⏸" if x.get("status") == "보류" else
                                                      ("🔎" if x.get("status") == PICKLE_REVIEW_STATUS else "•"))
        print(f"{mark} [{x['id']}] {x['platform']:>8} · {x['title'][:60]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
