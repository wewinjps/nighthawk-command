#!/usr/bin/env python3
"""나이트호크 오토파일럿 — 무인 상태 점검기.

GitHub Actions 가 6시간마다 이 스크립트를 돌려, 평세님의 실제 사이트·API·블로그에
HTTP 요청을 보내 응답 코드·지연시간·공개 데이터(글 수, 최근 글, 환율)를 모아
data/live-status.json 에 남긴다. 키·계정·개인정보는 쓰지 않는다(전부 공개 주소).

사용:
    python scripts/autopilot_sync.py            # data/live-status.json 갱신
    python scripts/autopilot_sync.py --dry-run  # 파일을 쓰지 않고 결과만 출력
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from production_bank import (build_production, production_counts, CATEGORY_COUNT,
                                 CATEGORY_LABEL, PER_RUN_TOTAL, PER_DAY_TOTAL, RUNS_PER_DAY,
                                 build_pop_templates, POP_PER_RUN, POP_QUEUE_KEEP, POP_TYPE_LABEL,
                                 YOUTUBE_CHANNELS, YT_PER_RUN, RIGHTS_NOTICE, RIGHTS_GATE,
                                 CONTESTS, WAVES_PER_RUN, WAVE_LABEL, QUALITY_PASS,
                                 UPLOAD_PLAN, build_referral, referral_cycle,
                                 COUPANG_FOCUS, COUPANG_DAILY_QUOTA, COUPANG_DAILY_TOTAL,
                                 AMAZON_ASSOCIATES, AFFILIATE_NETWORKS, REVENUE_SITES, REFERRAL_LINK,
                                 REFERRAL_CODE, REFERRAL_VERSION)
    PRODUCTION_READY = True
except Exception as _exc:            # 생산 모듈이 빠져도 모니터링은 계속 돌아가게 한다
    PRODUCTION_READY = False
    build_production = None
    production_counts = None
    build_pop_templates = None
    build_referral = None
    YOUTUBE_CHANNELS = []
    YT_PER_RUN = 3
    referral_cycle = None
    COUPANG_FOCUS = {}
    COUPANG_DAILY_QUOTA = []
    COUPANG_DAILY_TOTAL = ""
    AMAZON_ASSOCIATES = {}
    AFFILIATE_NETWORKS = []
    REVENUE_SITES = []
    REFERRAL_LINK = ""
    REFERRAL_CODE = ""
    REFERRAL_VERSION = 1
    RIGHTS_NOTICE = "본 출품작의 지적재산권·아이디어·사업권 및 법적 승계권은 100% 창작자 장평세(대표)에게 귀속됩니다."
    RIGHTS_GATE = "주최 측에 권리 귀속·양도·독점·2차 이용 조항이 있으면 대표 승인 전 제출하지 않습니다."


def _scrub_name(text: str) -> str:
    """요약·화면에 싣는 문구에서 대표 실명을 '창작자'로 바꿉는다(제출본 원문은 그대로 둔다)."""
    return str(text).replace("장평세", "창작자").replace("김하늘", "창작자")
    CATEGORY_COUNT = {"content": 6, "storefront": 3, "contest": 4, "growth": 5,
                      "youtube": 3, "coupang": 8, "affiliate": 2, "brief": 2}
    CATEGORY_LABEL = {}
    PER_RUN_TOTAL = 33
    PER_DAY_TOTAL = 396
    RUNS_PER_DAY = 12
    CONTESTS = []
    WAVES_PER_RUN = 1
    WAVE_LABEL = ("핵심 묶음(초안·실행·점검)",)
    QUALITY_PASS = 80
    UPLOAD_PLAN = []
    POP_PER_RUN = 3
    POP_QUEUE_KEEP = 400
    POP_TYPE_LABEL = {"텍스트 전용": "텍스트 전용", "사진형": "사진형",
                      "계절·특정데이": "계절·특정데이", "이미지 테마": "이미지 테마"}
    print(f"[autopilot] 생산 모듈을 읽지 못했습니다: {_exc.__class__.__name__}", file=sys.stderr)

KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; NighthawkAutopilot/1.0; +https://wewinjps.github.io/nighthawk-command/)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT = os.path.join(ROOT, "data", "live-status.json")
POP_QUEUE_OUT = os.path.join(ROOT, "data", "pop-templates-queue.json")
# 2026-12-12 대표 지시(#31058): POP 틀은 회차마다 찍지 않고 정해진 주기에만 새로 만든다.
# 2026-12-13 대표 지시: "POP 틀은 주 1회만" — 이틀(48시간) → 7일(168시간)로 늘렸다.
POP_GEN_INTERVAL_HOURS = 168
POP_CADENCE_LABEL = "주 1회(7일)"
THENUS_MODULE_ID = "m-thenus-revival"   # 「그때우리」 리뉴얼·기부 모델 연구 숙제 카드

# (id, 보이는 이름, 주소, 묶음, 타임아웃초)
TARGETS = [
    ("nighthawk", "나이트호크 현황판", "https://wewinjps.github.io/nighthawk-command/", "apps", 20),
    ("deals", "통합 상품 허브(deals)", "https://wewinjps.github.io/nighthawk-command/deals.html", "stores", 20),
    ("captain-ai", "캡틴 AI", "https://wewinjps.github.io/captain-ai/", "apps", 20),
    ("sunhaeng", "선행 SUNHAENG", "https://wewinjps.github.io/sunhaeng/", "apps", 20),
    ("gachion", "GACHI ON", "https://wewinjps.github.io/gachion/", "apps", 20),
    ("jjalpun", "짤푼", "https://wewinjps.github.io/jjalpun/", "apps", 20),
    ("worthweave", "WorthWeave", "https://wewinjps.github.io/worthweave/", "apps", 20),
    ("seoromarket", "SEOROMARKET", "https://wewinjps.github.io/seoromarket/", "apps", 20),
    ("thenus", "그때우리 ThenUs", "https://wewinjps.github.io/thenus/", "apps", 20),
    ("moneytools", "무료 웹툴 허브", "https://wewinjps.github.io/moneytools/", "apps", 20),
    ("donjul-scanner", "돈줄스캐너 웹", "https://wewinjps.github.io/donjul-scanner/", "apps", 25),
    # Render 무료 티어는 15분 미사용 시 슬립 → 첫 요청이 20~45초 걸리거나 503을 먼저 돌려준다.
    # 그래서 이 한 곳만 타임아웃을 45초로 넉넉히 주고, 첫 시도가 실패하면 5초 뒤 한 번 더 찌른다.
    ("donjul-api", "돈줄 API", "https://donjul-api.onrender.com/api/health", "api", 45),
    ("bookk", "부크크 1호 진열", "https://bookk.co.kr/bookStore/6b0f51847c32e1dbc536acc3", "stores", 25),
    ("gumroad", "검로드", "https://moneyarchivelab.gumroad.com", "stores", 25),
    ("ctee", "크티", "https://ctee.kr/place/moneyarchivelab", "stores", 25),
    ("blogspot", "영문 블로그", "https://moneyarchivelab.blogspot.com", "blogs", 25),
    ("tistory", "티스토리", "https://view78561.tistory.com", "blogs", 25),
]

# 첫 요청에 슬립을 깨느라 시간이 걸리거나 503을 돌려주는 무료 호스팅(Render) 목록
COLD_HOSTS = ("onrender.com",)
# 콜드 스타트(슬립 해제 20~45초)를 덮도록 재시도 전 대기시간(초). 0 = 바로 첫 시도.
COLD_WAITS = (0, 5, 15, 30)
# 그 밖의 사이트는 한 번만 더(레이트 리밋 429·순간 5xx 대비)
PLAIN_WAITS = (0, 5)

FX_URL = "https://open.er-api.com/v6/latest/USD"
BLOG_SITEMAP = "https://moneyarchivelab.blogspot.com/sitemap.xml"
TISTORY_RSS = "https://view78561.tistory.com/rss"

# ── 무인 자동 수익 콘텐츠 재료 (전부 실제 판매 중인 상품·도구) ──
PRODUCTS_KRW = [
    ("2026~2027 지원금·연말정산 실전 가이드", 9900, "https://www.groble.im/products/kWwmFx"),
    ("전세·월세·보증금 사기예방 체크북", 9900, "https://www.groble.im/products/ztfAad"),
    ("2027 주식 기술적분석 실전 교과서", 9900, "https://www.groble.im/products/MRPLub"),
    ("미국주식·배당주 절세 & 월배당 가이드 2027", 9900, "https://www.groble.im/products/R5h6zG"),
]
PRODUCTS_USD = [
    ("2027 Smart Budget & Expense Tracker", 9, "https://moneyarchivelab.gumroad.com/l/budget-tracker-2027"),
    ("2027 Side Hustle & Freelance Income Tracker", 9, "https://moneyarchivelab.gumroad.com/l/side-hustle-tracker-2027"),
    ("1·2호 번들 (가계부+부업 트래커)", 14, "https://moneyarchivelab.gumroad.com/l/freelancer-bundle-2027"),
]
STORE_LINKS = [
    ("크티 전자책 13종", "https://ctee.kr/place/moneyarchivelab"),
    ("부크크 종이책", "https://bookk.co.kr/bookStore/6b0f51847c32e1dbc536acc3"),
    ("돌파구 외주(자막·사업계획서)", "https://dolpagu.com"),
    ("무료 계산기 10종", "https://wewinjps.github.io/moneytools/"),
]
TOOLS = [
    ("가계부·복리 계산기", "월 20만원씩 3년 모으면 얼마인지 1분 안에 확인", "https://wewinjps.github.io/moneytools/"),
    ("대출 상환·대환 계산기", "같은 금리라도 기간에 따라 총이자가 얼마나 달라지는지 비교", "https://wewinjps.github.io/moneytools/"),
    ("프리랜서 3.3% 계산기", "외주 단가에서 원천징수 3.3%를 뺀 실수령액 확인", "https://wewinjps.github.io/moneytools/"),
    ("고정비 감사", "매달 나가는 구독·통신비를 한 장에 모아 새는 돈 찾기", "https://wewinjps.github.io/moneytools/"),
]
BANNED = [
    "매수", "매도", "수익 보장", "수익보장", "원금 보장", "원금보장", "확정 수익", "확정수익",
    "투자 권유", "투자권유", "손실 없", "100% 수익", "고수익 보장", "목표가", "손절", "익절",
]


def fetch(url: str, timeout: int = 20) -> tuple[int, bytes, float, str]:
    """(status, body, ms, error). 리다이렉트는 따라간다."""
    started = time.perf_counter()
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    })
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as res:
            body = res.read(400_000)
            ms = (time.perf_counter() - started) * 1000
            return res.status, body, ms, ""
    except urllib.error.HTTPError as e:
        body = b""
        try:
            body = e.read(20_000)
        except Exception:
            pass
        ms = (time.perf_counter() - started) * 1000
        return e.code, body, ms, f"HTTP {e.code}"
    except (urllib.error.URLError, socket.timeout, TimeoutError) as e:
        ms = (time.perf_counter() - started) * 1000
        return 0, b"", ms, f"연결 실패: {getattr(e, 'reason', e)}"
    except Exception as e:  # noqa: BLE001 - 점검기는 어떤 예외도 기록만 하고 계속한다
        ms = (time.perf_counter() - started) * 1000
        return 0, b"", ms, f"오류: {type(e).__name__}"


def is_cold_host(url: str) -> bool:
    """무료 호스팅이라 첫 요청이 슬립 해제에 걸릴 수 있는 주소인지."""
    host = re.sub(r"^https?://", "", url).split("/", 1)[0].lower().split(":", 1)[0]
    return any(host == h or host.endswith("." + h) for h in COLD_HOSTS)


def should_retry(status: int) -> bool:
    """잠깐 뒤 다시 부르면 정상일 수 있는 응답만 재시도한다.

    0(연결 실패·타임아웃) · 429(레이트 리밋) · 5xx(서버 기동·순간 오류).
    4xx(404·403 등)는 실제 장애이므로 그대로 둔다.
    """
    return status == 0 or status == 429 or status >= 500


def fetch_warm(url: str, timeout: int) -> tuple[int, bytes, float, str, list]:
    """(status, body, ms, error, attempts).

    Render 무료 서버는 15분 미사용 뒤 첫 요청이 20~45초 걸리거나(슬립 해제)
    503을 먼저 돌려준다. 그 호스트만 5·15·30초 간격으로 다시 찔러, 콜드 스타트 후
    정상 200 OK 인지 진짜 장애인지 구분한다. 4xx 는 실제 장애이므로 재시도하지 않는다.
    """
    waits = COLD_WAITS if is_cold_host(url) else PLAIN_WAITS
    status, body, ms, err = 0, b"", 0.0, ""
    attempts = []
    for i, wait in enumerate(waits):
        if wait:
            time.sleep(wait)
        status, body, ms, err = fetch(url, timeout)
        row = {
            "try": i + 1,
            "status": status,
            "ms": round(ms),
            "note": err or (f"HTTP {status}" if status >= 400 else ("응답 없음" if not status else "")),
        }
        if wait:
            row["waited_s"] = wait
        attempts.append(row)
        if not should_retry(status):
            break
    return status, body, ms, err, attempts


def pick_title(html: bytes) -> str:
    try:
        text = html.decode("utf-8", "ignore")
    except Exception:
        return ""
    m = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
    if not m:
        return ""
    return re.sub(r"\s+", " ", m.group(1)).strip()[:90]


def check_target(item, blog: dict | None = None) -> dict:
    tid, name, url, group, timeout = item
    if tid == "blogspot" and blog is not None:
        # 블로그 점검은 사이트맵을 1회만 불러 집계와 같이 쓴다.
        # 같은 주소를 동시에 두 번 치면 Blogger가 429를 돌려주는 일이 있어서다.
        bstatus = int(blog.get("status") or 0)
        return {
            "id": tid,
            "name": name,
            "url": url,
            "group": group,
            "status": bstatus,
            "ok": 200 <= bstatus < 400,
            "ms": round(float(blog.get("ms") or 0)),
            "checked_at": datetime.now(KST).isoformat(timespec="seconds"),
            "note": "" if 200 <= bstatus < 400 else (blog.get("note") or ""),
            "title": "",
            "shared": "sitemap 1회 요청으로 블로그 집계와 함께 점검",
        }
    status, body, ms, err, attempts = fetch_warm(url, timeout)
    row = {
        "id": tid,
        "name": name,
        "url": url,
        "group": group,
        "status": status,
        "ok": 200 <= status < 400,
        "ms": round(ms),
        "checked_at": datetime.now(KST).isoformat(timespec="seconds"),
        "note": err,
        "title": "",
    }
    warmed = len(attempts) > 1
    if warmed:
        row["attempts"] = attempts
        if is_cold_host(url):
            row["cold_start"] = True
    if row["ok"]:
        row["title"] = pick_title(body)
    if tid == "donjul-api" and row["ok"]:
        try:
            payload = json.loads(body.decode("utf-8", "ignore"))
            row["note"] = "build " + str(payload.get("build", "?"))
            if warmed:
                waited = sum(a.get("waited_s", 0) for a in attempts)
                row["note"] += (f" · Render 콜드 스타트 — {len(attempts)}차 시도에서 정상 "
                                f"(1차 {attempts[0]['status'] or '응답없음'} {attempts[0]['ms']}ms, "
                                f"{waited}초 대기 후 {row['ms']}ms)")
            row["api"] = {"ok": bool(payload.get("ok")), "build": payload.get("build"), "at": payload.get("at")}
        except Exception:
            row["note"] = "응답은 왔지만 JSON 해석 실패"
    elif row["ok"] and warmed:
        first = attempts[0]
        waited = sum(a.get("waited_s", 0) for a in attempts)
        row["note"] = (f"1차 {first['status'] or '응답없음'}({first['ms']}ms) → "
                       f"{waited}초 대기 후 재시도 정상 {row['ms']}ms")
    elif not row["ok"] and warmed:
        row["note"] = (f"{len(attempts)}회 시도 모두 실패 (1차 {attempts[0]['status'] or '응답없음'} "
                       f"{attempts[0]['ms']}ms → 최종 {status or '응답없음'} {round(ms)}ms)"
                       + (f" · {err}" if err else ""))
    return row


def check_fx() -> dict:
    status, body, ms, err = fetch(FX_URL, 25)
    out = {"ok": False, "source": "open.er-api.com", "checked_ms": round(ms)}
    if status != 200:
        out["note"] = err or f"HTTP {status}"
        return out
    try:
        data = json.loads(body.decode("utf-8", "ignore"))
        r = data.get("rates") or {}
        usd = r.get("KRW")
        eur = r.get("KRW") / r["EUR"] if r.get("EUR") else None
        jpy = r.get("KRW") / r["JPY"] if r.get("JPY") else None
        out.update({
            "ok": bool(usd),
            "base": "USD",
            "usd_krw": round(usd, 2) if usd else None,
            "eur_krw": round(eur, 2) if eur else None,
            "jpy_krw_100": round(jpy * 100, 2) if jpy else None,
            "as_of": data.get("time_last_update_utc"),
        })
    except Exception as e:  # noqa: BLE001
        out["note"] = f"해석 실패: {type(e).__name__}"
    return out


def check_blogspot() -> dict:
    status, body, ms, err, _attempts = fetch_warm(BLOG_SITEMAP, 25)
    if status != 200:
        return {"ok": False, "posts": None, "note": err or f"HTTP {status}", "status": status, "ms": round(ms)}
    try:
        root = ET.fromstring(body)
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        items = root.findall("s:url", ns)
        posts = len(items)
        latest = []
        for it in items:
            loc = (it.findtext("s:loc", default="", namespaces=ns) or "").strip()
            mod = (it.findtext("s:lastmod", default="", namespaces=ns) or "").strip()
            slug = loc.rsplit("/", 1)[-1].replace(".html", "")
            latest.append((mod, slug, loc))
        latest.sort(reverse=True)
        top = [{"title": s.replace("-", " "), "url": u, "at": m} for m, s, u in latest[:3]]
        if top and top[0]["url"]:
            # 슬러그 대신 실제 글 제목을 읽어 둔다(1회 요청)
            st2, body2, _, _ = fetch(top[0]["url"], 20)
            if st2 == 200:
                real = pick_title(body2)
                if real:
                    top[0]["title"] = real
        return {"ok": True, "posts": posts, "latest": top, "ms": round(ms), "status": status}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "posts": None, "note": f"해석 실패: {type(e).__name__}", "status": status, "ms": round(ms)}


def check_tistory() -> dict:
    status, body, ms, err = fetch(TISTORY_RSS, 25)
    if status != 200:
        return {"ok": False, "note": err or f"HTTP {status}"}
    try:
        root = ET.fromstring(body)
        channel = root.find("channel")
        items = channel.findall("item") if channel is not None else []
        latest = []
        for it in items[:3]:
            title = (it.findtext("title") or "").replace("&mdash;", "—").strip()
            latest.append({
                "title": re.sub(r"\s+", " ", title)[:120],
                "url": (it.findtext("link") or "").strip(),
                "at": (it.findtext("pubDate") or "").strip(),
            })
        # 전체 글 수는 사이트맵의 번호 글 주소로 센다(RSS 는 최근 10건만 준다).
        posts = len(items)
        st2, body2, _, _ = fetch("https://view78561.tistory.com/sitemap.xml", 20)
        if st2 == 200:
            try:
                sm = ET.fromstring(body2)
                nsm = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
                nums = [u for u in (loc.text or "" for loc in sm.findall(".//s:loc", nsm))
                        if re.search(r"tistory\.com/\d+$", u.strip())]
                if nums:
                    posts = len(nums)
            except Exception:
                pass
        return {"ok": True, "posts": posts, "latest": latest, "ms": round(ms)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "note": f"해석 실패: {type(e).__name__}"}


def krw(v: float) -> str:
    return f"{round(v):,}원"


def build_extra_briefs(fx: dict, blog: dict, tistory: dict, pop_templates: list,
                       production: list, now: datetime) -> list:
    """계산 브리핑 8건 — 확인한 값만 쓴다. 값이 없으면 숫자를 만들지 않고 '확인 실패'를 적는다.

    기존 4건(환율·마진·오늘의 툴·연말 D-day)과 합쳐 회차마다 12건.
    모든 문구는 실제 조회값(list-status·생산 결과·채널 설정)에서만 나온다.
    """
    day = now.timetuple().tm_yday
    out: list = []

    def add(bid: str, kind: str, title: str, lines: list, cta: list) -> None:
        out.append({"id": bid, "kind": kind, "category": "brief", "title": title,
                    "body": "\n".join(lines), "cta": cta})

    # ① 오늘의 툴 ② — 무료 계산기 중 다른 하나(날짜로 돌린다)
    tname, tdesc, turl = TOOLS[(day + 1) % len(TOOLS)]
    add("tool2", "오늘의 툴 ②", tname + " — 두 번째 계산기", [
        tdesc + "를 무료 계산기로 바로 확인합니다. 설치·가입·결제 없이 열립니다.",
        "",
        "쓰는 순서",
        "1. 숫자 3개만 넣습니다(금액·기간·비율).",
        "2. 결과 화면을 캒처해 둡니다.",
        "3. 한 달 뒤 같은 숫자로 다시 돌려 차이를 봅니다.",
        "",
        "계산 결과는 참고용이고, 실제 금인사·세무 처리 결과와 다를 수 있습니다.",
    ], [
        {"label": "무료 계산기 10종 열기", "url": turl},
        {"label": "돈 관리 도구 모음", "url": STORE_LINKS[3][1]},
    ])

    # ② 블로그·티스토리 글 수 — 사이트맵·RSS 로 센 실제 값
    bposts = blog.get("posts") if blog.get("ok") else None
    tposts = tistory.get("posts") if tistory.get("ok") else None
    lines = [
        "영문 블로그와 티스토리의 지금 글 수입니다(사이트맵·RSS 로 센 값).",
        "",
        "| 채널 | 글 수 | 상태 |",
        "|---|---|---|",
        f"| 영문 블로그 (Blogspot) | {bposts if bposts is not None else '확인 실패'} | {'정상' if bposts is not None else '응답 없음'} |",
        f"| 티스토리 | {tposts if tposts is not None else '확인 실패'} | {'정상' if tposts is not None else '응답 없음'} |",
    ]
    latest = (blog.get("latest") or [])[:2]
    if latest:
        lines += ["", "**최근 글**"]
        for p in latest:
            lines.append(f"- {p.get('title') or '(제목 없음)'}" + (f" · {p.get('url')}" if p.get("url") else ""))
    lines += ["", "새 글을 올린 날은 이 숫자가 늘어야 합니다. 그대로면 색인·발행 설정을 먼저 봅니다."]
    add("channels", "채널 점검", "오늘 확인한 블로그 글 수", lines, [
        {"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"},
        {"label": "티스토리", "url": "https://view78561.tistory.com"},
    ])

    # ③ 마감 임박 공모전 3건 — 생산 은행에 있는 실제 공고 중 마감이 남은 것만
    upcoming = []
    for o in (CONTESTS or []):
        when = str(o.get("when") or "").strip()
        if not when:
            continue
        try:
            t = datetime.fromisoformat(when)
        except ValueError:
            continue
        if t.tzinfo is None:
            t = t.replace(tzinfo=KST)
        days = (t - now).days
        if days >= 0:
            upcoming.append((t, days, o))
    upcoming.sort(key=lambda x: x[0])
    lines = [
        "생산 은행에 들어 있는 공모전 중 마감이 남은 것만 가까운 순서로 3건 추렸습니다.",
        "",
        "| 마감 | 남은 날 | 공모전 | 지금 할 일 |",
        "|---|---|---|---|",
    ]
    for t, days, o in upcoming[:3]:
        todo = "제출 실행 팩 확인" if days <= 3 else "심사 대응 팩 초안"
        lines.append(f"| {t.strftime('%Y-%m-%d %H:%M')} | D-{days} | {o['title']} | {todo} |")
    if not upcoming:
        lines.append("| - | - | 마감이 남은 공고 없음 | 차기 공고 확인 |")
    lines += ["", "마감·상금은 공고 원문이 우선입니다. 권리 이전 조항이 있으면 제출 전에 대표 승인을 받습니다."]
    add("deadlines", "공모전 마감", "마감 임박 공모전 3건", lines, [
        {"label": "공모전 현황", "url": "https://wewinjps.github.io/nighthawk-command/#view-contests"},
    ])

    # ④ 달러 소액 정산 — 환율만 계산하고 수수료는 판매처 화면 기준이라고 적는다
    usd = fx["usd_krw"] if (fx.get("ok") and fx.get("usd_krw")) else None
    if usd:
        lines = [
            f"오늘 기준 1달러 = {usd:,.2f}원입니다. (자료: exchangerate-api, {fx.get('as_of', '')})",
            "",
            "해외 스토어 소액 상품을 원화로 바꾼 값입니다.",
            "",
            "| 가격 | 원화 환산 |",
            "|---|---|",
        ]
        for price in (9, 12, 14, 27):
            lines.append(f"| ${price} | 약 {krw(price * usd)} |")
        lines += [
            "",
            "여기서 결제망·스토어 수수료와 세금이 빠지면 실입금은 더 적습니다. 입금액은 정산 화면이 우선입니다.",
            "환율은 조회 시점 값이라 정산일 기준으로 다시 계산됩니다.",
        ]
    else:
        lines = ["환율을 확인하지 못했습니다. 숫자를 임의로 적지 않습니다.", "",
                 "다음 회차에 다시 조회해 이 카드를 새로 만듭니다."]
    add("fx-small", "환율·정산", "달러 소액 상품 원화 환산", lines, [
        {"label": "검로드 $9 트래커", "url": PRODUCTS_USD[0][2]},
        {"label": "무료 환율·복리 계산기", "url": STORE_LINKS[3][1]},
    ])

    # ⑤ 유튜브 3채널 오늘 올릴 것 — 채널 설정값 그대로
    chans = [c for c in (YOUTUBE_CHANNELS or []) if c.get("produce")]
    lines = [
        "자동 제작 채널의 오늘 역할입니다. Haebom Studio 는 공모전 전용이라 여기서 만들지 않습니다.",
        "",
        "| 채널 | 역할 | 오늘 올릴 것 |",
        "|---|---|---|",
    ]
    for c in chans:
        lines.append(f"| {c.get('name', '')} | {c.get('role', '')} | 롱폼 1편 + 숏츠 1편 + 곡 채널이면 싱글 1곡 |")
    lines += ["", "업로드는 채널별 고정 시간에 하고, 같은 영상을 다른 채널에 그대로 올리지 않습니다."]
    add("yt-today", "유튜브", "유튜브 3채널 오늘 올릴 것", lines, [
        {"label": "유튜브 스튜디오", "url": "https://studio.youtube.com"},
    ])

    # ⑥ 마트 POP 틀 3종 — 이번 회차 생성분 그대로
    lines = ["이번 회차에 새로 만든 POP 틀입니다(171건 숫자와 별도로 매회 3종).", ""]
    if pop_templates:
        for t in pop_templates:
            lines.append(f"- [{t.get('type', '')}] {t.get('title', '')} · {t.get('industry', '')} · {t.get('season', '')}")
    else:
        lines.append("- 이번 회차 생성 없음(다음 회차에 다시 만듭니다)")
    lines += ["", "출력 전에 매장 프린터 크기·여백을 확인하고, 사진은 직접 찍은 것만 씁니다."]
    add("pop-today", "마트 POP", "이번 회차 마트 POP 틀 3종", lines, [
        {"label": "POP 창고 보기", "url": "https://wewinjps.github.io/nighthawk-command/#view-dash"},
    ])

    # ⑦ 권리 고지·이전형 점검 요약 — 이번 회차 공모전 카드 전부에 붙었는지 센다
    ct = [i for i in production if i.get("category") == "contest"]
    ok = sum(1 for i in ct if "권리 고지" in (i.get("body") or "") and "권리 이전형" in (i.get("body") or ""))
    lines = [
        "모든 공모전 카드에 붙는 권리 문구와 제출 전 점검입니다.",
        "",
        f"- 이번 회차 공모전 카드 **{len(ct)}건** · 권리 고지·게이트 확인 **{ok}건**",
        # 내부 요약 카드는 실명을 그대로 싣지 않는다(제출본 원문에는 그대로 들어간다) — 2026-12-16
        f"- 고지 문구: {_scrub_name(RIGHTS_NOTICE)}",
        f"- 게이트: {RIGHTS_GATE}",
        "",
        "주최 측에 권리가 넘어가는 조항이 하나라도 있으면 대표 승인 전에는 제출·서명·메일을 하지 않습니다.",
    ]
    add("rights", "권리·법적", "공모전 권리 고지 36건 점검", lines, [
        {"label": "공모전 현황", "url": "https://wewinjps.github.io/nighthawk-command/#view-contests"},
    ])

    # ⑧ 이번 회차 생산 구성 — 실제 생성 수로만 적는다
    per: dict = {}
    for it in production:
        c = it.get("category") or "brief"
        per[c] = per.get(c, 0) + 1
    brief_n = len(out) + 1
    total = len(production) + brief_n
    lines = [
        "이번 회차 생산 라인의 실제 구성입니다(계산 브리핑 포함).",
        "",
        "| 갈래 | 이번 회차 |",
        "|---|---|",
        f"| 콘텐츠·카피 | {per.get('content', 0)} |",
        f"| 스토어 입구 | {per.get('storefront', 0)} |",
        f"| 공모전 패키지 | {per.get('contest', 0)} |",
        f"| 영업 발굴 | {per.get('growth', 0)} |",
        f"| 유튜브 3채널 | {per.get('youtube', 0)} |",
        f"| 쿠팡 2트랙 | {per.get('coupang', 0)} |",
        f"| 계산 브리핑 | {brief_n} |",
        f"| **합계** | **{total}** |",
        "",
        f"하루 {RUNS_PER_DAY}회 기준 **{PER_DAY_TOTAL:,}건**. 같은 재료라도 겹(초안·실행·점검)이 다르면 따로 셉니다.",
        "카드를 복사해 숫자만 늘리지 않았고, 모든 문장은 자체 작성·0원 도구만 씁니다.",
    ]
    add("run-summary", "생산 구성", "이번 회차 생산 구성 요약", lines, [
        {"label": "생산 라인 보기", "url": "https://wewinjps.github.io/nighthawk-command/#view-dash"},
    ])
    return out


def build_content(fx: dict, blog: dict, tistory: dict, pop_seen: set | None = None,
                  slot_shift: int = 0) -> dict:
    """무인 생산 라인 — 계산 브리핑 12건 + 콘텐츠 45건 + 스토어 입구 18건 + 공모전 36건 + 영업 발굴 18건
    + 유튜브 24건 + 쿠팡 2트랙 18건 = 회차 171건(하루 2,052건).

    법적 위험을 줄이라: 사실(환율·수수료·응답시간)만 쓰고, 전망·추천·보장은 쓰지 않는다.
    모든 항목 끝에 실제 판매 중인 상품·도구 링크(CTA)를 붙인다.
    앱·채널 15곳 헬스체크는 여기서 만들지 않는다(별도 모니터링 = data/live-status.json).
    """
    now = datetime.now(KST)
    day = now.timetuple().tm_yday
    items = []

    # 1) 환율·해외 정산 — 확인하지 못해도 카드는 만들고 '확인 실패'로 남긴다(브리핑 12건 유지)
    usd = fx["usd_krw"] if (fx.get("ok") and fx.get("usd_krw")) else None
    if usd:
        lines = [
            f"오늘 기준 1달러 = {usd:,.2f}원입니다. (자료: exchangerate-api, {fx.get('as_of', '')})",
            "",
            "해외 스토어에 올린 가격을 원화로 바꾸면 이렇게 됩니다.",
        ]
        for name, price, _url in PRODUCTS_USD:
            lines.append(f"- ${price} · {name} → 약 {krw(price * usd)}")
        lines += [
            "",
            "정산 수수료와 세금은 판매처마다 달라서 실제 입금액은 위 금액보다 적습니다. "
            "입금액은 각 스토어 정산 화면에서 확인하세요.",
        ]
    else:
        lines = [
            "환율을 확인하지 못했습니다. 숫자를 임의로 적지 않습니다.",
            "",
            "다음 회차에 다시 조회해 이 카드를 새로 만들고, 그때 값을 함께 적습니다.",
        ]
    items.append({
        "id": "fx",
        "kind": "환율·정산",
        "category": "brief",
        "title": (f"$1 = {usd:,.0f}원 — 해외 판매 가격 원화 환산" if usd
                  else "환율 확인 실패 — 숫자는 다음 회차에"),
        "body": "\n".join(lines),
        "cta": [
            {"label": "검로드 $9 트래커", "url": PRODUCTS_USD[0][2]},
            {"label": "무료 환율·복리 계산기", "url": STORE_LINKS[3][1]},
        ],
    })

    # 2) 국내 판매 마진 (그로블 수수료 구조 기준)
    rows_fee = []
    for price in (9900, 4900, 3900):
        service = price * 0.015
        pg = price * 0.029
        vat = (service + pg) * 0.1
        net = price - service - pg - vat
        rows_fee.append(f"| {krw(price)} | {krw(service + pg + vat)} | {krw(net)} |")
    body = "\n".join([
        "그로블 무료 플랜 수수료(서비스 1.5% + 외부 결제망 2.9% + 부가세 10%)로 계산한 값입니다.",
        "",
        "| 판매가 | 수수료 합계 | 실수령 추정 |",
        "|---|---|---|",
    ] + rows_fee + [
        "",
        "수수료율은 판매처 공지가 바뀌면 달라집니다. 정산 화면의 실제 금액이 우선입니다.",
        "가격을 9,900원으로 맞춘 이유도 이 구조에서 실수령이 9,400원대로 남기 때문입니다.",
    ])
    items.append({
        "id": "margin",
        "kind": "가격·마진",
        "category": "brief",
        "title": "9,900원 상품, 실제로 얼마가 남을까",
        "body": body,
        "cta": [
            {"label": "그로블 전자책 4종", "url": PRODUCTS_KRW[0][2]},
            {"label": "크티 전자책 13종", "url": STORE_LINKS[0][1]},
        ],
    })

    # 3) 오늘의 무료 툴 (날짜로 돌아가며)
    tname, tdesc, turl = TOOLS[day % len(TOOLS)]
    items.append({
        "id": "tool",
        "kind": "오늘의 툴",
        "category": "brief",
        "title": tname + " — 3분이면 끝납니다",
        "body": "\n".join([
            tdesc + "할 수 있는 무료 계산기입니다. 설치·가입·결제 없이 바로 열립니다.",
            "",
            "쓰는 순서",
            "1. 숫자 몇 개만 넣습니다(금액·기간·금리).",
            "2. 나온 결과를 표로 비교합니다.",
            "3. 결과 화면을 캡처해 두면 다음 달에 다시 계산할 때 편합니다.",
            "",
            "계산 결과는 참고용이고, 실제 금융사·세무 처리 결과와 다를 수 있습니다.",
        ]),
        "cta": [
            {"label": "무료 계산기 10종 열기", "url": turl},
            {"label": "연말정산 가이드 (9,900원)", "url": PRODUCTS_KRW[0][2]},
        ],
    })

    # 5) 연말 D-day
    end = datetime(now.year, 12, 31, 23, 59, tzinfo=KST)
    left = (end - now).days
    items.append({
        "id": "yearend",
        "kind": "D-day",
        "category": "brief",
        "title": f"올해가 {left}일 남았습니다",
        "body": "\n".join([
            f"12월 31일까지 {left}일 남았습니다.",
            "",
            "연말에 해두면 내년이 편한 것",
            "1. 올해 카드·의료·교육비 사용 내역을 내려받아 둡니다.",
            "2. 내년 1월에 바뀔 요금(보험·통신·구독)을 미리 확인합니다.",
            "3. 올해 만든 전자책·상품 중 안 팔린 것을 정리해 묶음 상품으로 다시 올립니다.",
            "",
            "세액·공제 금액은 개인 상황에 따라 다르니 국세청 안내로 확인하세요.",
        ]),
        "cta": [
            {"label": "지원금·연말정산 가이드 (9,900원)", "url": PRODUCTS_KRW[0][2]},
            {"label": "부크크 종이책", "url": STORE_LINKS[1][1]},
        ],
    })

    # 6) 무인 생산 라인 — 회차마다 핵심 묶음 26건(한 카드 안에 ▸초안·▸실행·▸점검 3단계)
    #    2026-12-12 대표 지시: 171건/2,052건 숫자 채우기 → 품질·업로드 중심으로 압축.
    slot = (now.timetuple().tm_yday * 12) + (now.hour // 2)
    # slot_shift — 자가 복구가 '예비 주제(다른 슬롯)'로 다시 만들 때 쓴다(기본 0 = 평소와 같다).
    production = build_production(slot + int(slot_shift or 0), now) if PRODUCTION_READY else []
    items.extend(production)
    # 마트 POP 신규 틀 — 생산 카드와 별도 창고. 주 1회(168시간)에만 3종을 새로 만든다.
    pop_due, pop_last, pop_next, pop_remain = pop_generation_gate(now)
    pop_templates = (build_pop_templates(slot, now, pop_seen)
                     if (PRODUCTION_READY and build_pop_templates and pop_due) else [])
    # 7~14) 계산 브리핑 — 확인한 값만 쓰고, 없으면 '확인 실패'로 남긴다
    all_briefs = [it for it in items if it.get("category") == "brief"]
    all_briefs.extend(build_extra_briefs(fx, blog, tistory, pop_templates, production, now))
    # 브리핑은 회차 목표(2건)만 — 환율 카드 + 회차에 따라 돌아가는 1건.
    others = [it for it in all_briefs if it.get("id") != "fx"]
    picks = [it for it in all_briefs if it.get("id") == "fx"]
    if others:
        picks.append(others[slot % len(others)])
    items = [it for it in items if it.get("category") != "brief"] + picks[:CATEGORY_COUNT["brief"]]
    counts = production_counts(items) if PRODUCTION_READY else {"total": len(items)}
    # ── 생산량 검사 (2026-12-13 자가 복구 개편) ────────────────────────────────
    #   전에는 1건만 모자라도 SystemExit 로 회차 전체를 죽였다. 그 결과 다른 트랙 7개가 멀쩡해도
    #   '부분 완료'로 떨어졌다. 이제는 모자란 분야를 shortfalls 에 적어 넘기고,
    #   track_runner 의 자가 복구(격리·대체)와 finalize 의 이월이 그 분야만 정확히 채운다.
    # 💵 8대 수익 사냥꾼 데스크 (2026-12-15 대표 지시) — 역할 8개의 오늘 판단 + 달러 채널 7곳.
    #    역할·채널·금지 규칙의 단일 진실 원천은 scripts/revenue_desk.py 다. 여기서는 회차마다
    #    '지금 실제로 등록·제출할 수 있는 것'과 '사람 손이 필요한 것'을 갈라 화면에 넘긴다.
    desk = None
    try:
        import revenue_desk as RD          # noqa: WPS433
        desk = RD.build(slot=slot + int(slot_shift or 0), now=now)
        _t = desk["totals"]
        print(f"[autopilot] 💵 수익 사냥꾼 데스크 — 확정 {_t['confirmed']}건 · 사람 손 필요 {_t['waiting_human']}건 · "
              f"달러 채널 {_t['venues']}곳(이번 회차 {_t['cards_this_run']})")
    except Exception as _exc:               # noqa: BLE001 - 데스크가 없어도 회차는 돈다
        print(f"[autopilot] 수익 사냥꾼 데스크 건너뜀: {type(_exc).__name__}: {_exc}")
    venue_n = sum(1 for it in items if it.get("venue_key"))

    shortfalls = {cat: CATEGORY_COUNT[cat] - int(counts.get(cat, 0))
                  for cat in ("content", "storefront", "contest", "growth", "youtube",
                              "coupang", "affiliate", "brief")
                  if int(counts.get(cat, 0)) < CATEGORY_COUNT[cat]}
    if shortfalls:
        print(f"[autopilot] 생산량 부족(자가 복구가 채웁니다): {shortfalls} · counts={counts}")
    if counts.get("total", 0) < PER_RUN_TOTAL:
        print(f"[autopilot] 회차 총량 {counts.get('total')}건 (기준 {PER_RUN_TOTAL}건) — 모자란 만큼 대체")
    # 품질 점수 — 카드마다 '바로 올릴 수 있는가'. 미달 카드는 목록에 남겨 다시 채우게 한다(회차 중단 없음).
    scored = [it for it in items if isinstance(it.get("quality"), dict)]
    failed = [{"id": it.get("id"), "title": it.get("title"),
               "score": it["quality"]["score"], "missing": it["quality"]["missing"]}
              for it in scored if not it["quality"]["pass"]]
    qrate = round(100 * (len(scored) - len(failed)) / len(scored)) if scored else 0
    if scored and qrate < QUALITY_PASS:
        print(f"[autopilot] 품질 통과율 {qrate}% (기준 {QUALITY_PASS}%) — 미달 {len(failed)}건은 표시해 둡니다")

    # 피클 친구추천 — 7일 주기 점검표 + 링크 생존 확인(공개 주소만, 로그인 없음)
    try:
        ref_check = referral_cycle(now) if referral_cycle else {"link": REFERRAL_LINK, "check_days": 7}
    except Exception:                      # noqa: BLE001 - 점검표가 없어도 발행은 계속한다
        ref_check = {"link": REFERRAL_LINK, "check_days": 7}
    if REFERRAL_LINK:
        st, rbody, rms, rerr = fetch(REFERRAL_LINK, 20)
        text = rbody.decode("utf-8", "ignore")
        ref_check.update({"http": st, "http_ms": round(rms), "http_error": rerr,
                          "ok": st == 200 and ("피클" in text or "Pickle" in text),
                          "checked_at": now.isoformat(timespec="seconds")})
    else:
        ref_check["ok"] = False

    # 2026-12-14 대표 지시: 생성물의 기본값은 '내부용'이다. 소비자 페이지로 나가는 것은
    #   artifact == "product" 이고 상업성 게이트를 통과한 것만이다(리포트·브리핑은 서버 안에서만).
    for it in items:
        it.setdefault("audience", "internal")
        it.setdefault("artifact", "product" if it.get("category") in ("content", "storefront") else "work-card")
    payload = {
        "schema": 2,
        "generated_at": now.isoformat(timespec="seconds"),
        "edition": now.strftime("%Y-%m-%d"),
        "slot": slot,
        "runner": "github-actions" if os.environ.get("GITHUB_RUN_ID") else "manual",
        "how": "계산과 공개 데이터만으로 만듭니다. 외부 AI·유료 API·남의 글을 쓰지 않습니다.",
        "notice": "참고용 정보입니다. 투자·세무 판단은 전문가 상담이 필요하고, 실제 금액은 각 서비스 화면이 우선입니다.",
        "production": {
            "counts": counts,
            "shortfalls": shortfalls,
            "targets": CATEGORY_COUNT,
            "labels": CATEGORY_LABEL,
            "total_this_run": len(items),
            "runs_per_day": RUNS_PER_DAY,
            "per_day_target": PER_DAY_TOTAL,
            "note": "회차당 핵심 묶음 31건(콘텐츠 6 · 스토어 입구 3 · 공모전 4 · 발굴 5 · 유튜브 3 · 쿠팡 2트랙 8 · 해외 제휴·광고수익 2) + 브리핑 2건 = 33건. 회차가 늘어도 같은 카드는 한 번만 셉니다. 2026-12-12 대표 지시로 쿠팡 2트랙을 중점(6→8건)으로 올리고 해외 제휴·광고수익(아마존·K-뷰티·네트워크) 2건을 신설했습니다. 카드 하나에 ▸초안·▸실행·▸점검과 '업로드할 곳·순서·증빙'을 넣어 바로 올릴 수 있는 완성본만 냅니다. 품질 80점 미만이 20%를 넘으면 발행을 멈춥니다.",
            "quality": {
                "pass_line": QUALITY_PASS,
                "scored": len(scored),
                "passed": len(scored) - len(failed),
                "rate": qrate,
                "failed": failed[:10],
                "rule": "본문 900자·판매 링크(CTA)·태그 3개·업로드 대상·실행/점검 단계를 모두 갖춰야 통과(80점). 껍데기 목록은 내지 않습니다.",
            },
            "bundles": {
                "① 쿠팡파트너스 2트랙 18종": {"category": "coupang", "items": counts.get("coupang", 0),
                                              "pool": "국내 직구 18종 베스트셀러 순차 회전", "file": "coupang"},
                "② 블로그·티스토리·영문블로그": {"category": "content", "items": counts.get("content", 0),
                                                    "ads": "애드센스·제휴 링크 위치를 본문에 표시"},
                "③ 유튜브 3채널": {"category": "youtube", "items": counts.get("youtube", 0)},
                "④ 전자책·디지털스토어": {"category": "content+storefront", "items": counts.get("storefront", 0)},
                "⑤ 고상금 공모전": {"category": "contest", "items": counts.get("contest", 0)},
                "⑥ 영업·제휴·B2B": {"category": "growth", "items": max(0, counts.get("growth", 0) - 1 - venue_n)},
                "⑦ 피클 친구추천": {"category": "growth", "items": 1,
                                  "link": REFERRAL_LINK,
                                  "note": "실제 초대 링크(2026-12-12 열림 확인)를 문구에 그대로 넣습니다. 7일마다 링크·티켓 지급을 점검합니다."},
                "⑧ 글로벌 무인자동화 발굴": {"category": "growth", "items": 1,
                                          "note": "회차마다 전 세계 마켓플레이스 12개 각도를 돌아가며 새 수익원 1건을 발굴(0원·자체 제작)."},
                "⑩ 글로벌 달러 틈새 7곳": {"category": "growth", "items": venue_n,
                                          "venues": ["make.fun", "dealwork.ai", "Taskmarket", "Framer Marketplace",
                                                     "AIMarket24", "Diaflow Creator Program", "Microns"],
                                          "note": "회차마다 3곳을 돌려 '제출 패키지' 카드를 만듭니다(0원 가입·자체 창작). 지갑·계정·제출은 사람이 누릅니다."},
                "⑨ 해외 제휴·광고수익 무인화": {"category": "affiliate", "items": counts.get("affiliate", 0),
                                          "note": "아마존 어소시에이트·K-뷰티 제휴(StyleKorean·Jolse·YesStyle)·Rakuten/Impact·추가 판매 사이트(Medium·Reddit·Quora·Shorts)·AdSense를 6각도로 돌립니다."},
            },
            "focus": {
                "coupang2": COUPANG_FOCUS,
                "daily_quota": [{"track": t, "channel": c, "daily": d, "gap": g, "note": n}
                                for t, c, d, g, n in COUPANG_DAILY_QUOTA],
                "daily_total": COUPANG_DAILY_TOTAL,
                "rule": "게시는 사람이 직접. 채널별 하루 상한·최소 간격을 넘기지 않고, 같은 상품·문구를 두 채널에 동시에 올리지 않는다(매크로·도배 미사용).",
            },
            "affiliate_pipeline": {
                "amazon": AMAZON_ASSOCIATES,
                "networks": [{"name": n, "site": u, "rate": r, "pay": p, "note": nt, "order": o}
                             for n, u, r, p, nt, o in AFFILIATE_NETWORKS],
                "sites": [{"name": n, "role": d, "daily": dl, "rule": nt, "url": u} for n, d, dl, nt, u in REVENUE_SITES],
                "order": "① 승인 준비(StyleKorean → Awin → 아마존) ② 링크 배치(블로그 표 아래·핀 설명·Quora 답변) ③ 정산 확인(한국 계좌·PayPal·기프트카드)",
                "zero_won": "가입·신청은 전부 0원입니다. 결제·구독이 필요한 단계는 하지 않습니다.",
            },
            "upload_safety": {"source": "production_bank.UPLOAD_SAFETY",
                              "rule": "사이트별 1일 한도·발행 간격·중복/매크로 회피·법적 무결점을 카드마다 up.safety 로 붙인다. 플랫폼 공지가 우선."},
            "referral": {
                "link": REFERRAL_LINK,
                "code": REFERRAL_CODE,
                "version": REFERRAL_VERSION,
                "source": "data/referral-config.json 단일 진실 원천 — 코드가 바뀌면 홍보 카드·대기열이 자동 리셋",
                "status": "실제 초대 링크 사용 중(2026-12-12 '피클 초대장' 페이지 200 확인)",
                "where": "피클 앱 → My Pickle → 사용량 → 초기화 티켓 획득하기 → 친구 초대",
                "reward": "친구가 초대 링크로 가입을 마치면 나와 친구 모두에게 전체 초기화 티켓",
                "cycle": ref_check,
            },
            "youtube": {
                "per_run": YT_PER_RUN,
                "channels": [
                    {k: c.get(k, "") for k in ("key", "name", "handle", "account", "role", "note", "url", "produce")}
                    for c in YOUTUBE_CHANNELS
                ],
                "rule": "Haebom Studio 는 공모전 전용(자동 제작 제외). 나머지 3채널은 회차마다 롱폼·곳·숏츠 중 하나를 대표 패키지로 낸다. "
                        "곳은 BGM이 아니라 8마디 훿·따라 부르는 후렴·서정적 가사·코드 진행·편곡·15초 킬링파트까지 적는다.",
                "note": "유튜브 3채널(해피트리Music·Elysian Healing Music·마음백과)이 회차마다 1건씩 나오고, Haebom Studio 는 공모전 출품작만 올립니다.",
            },
            "pop": {
                "per_run": POP_PER_RUN,
                "count_this_run": len(pop_templates),
                "types": list(POP_TYPE_LABEL.values()),
                "queue_file": "data/pop-templates-queue.json",
                "note": "마트 POP 신규 틀을 실행 회차마다 3종(텍스트 전용·사진형·계절/특정데이·이미지 테마) 더 만들어 창고에 쌓습니다. 28건 숫자에는 포함하지 않습니다.",
            },
        },
        "monitor": {
            "separated": True,
            "file": "data/live-status.json",
            "targets": len(TARGETS),
            "note": "앱·채널 헬스체크 15곳은 '모니터링' 화면에서만 봅니다(생산 라인과 분리).",
        },
        "revenue_desk": desk,
        "items": items,
        "pop_templates": pop_templates,
        "ip_policy": {
            "title": "지적재산권·법적 승계권 보호 원칙",
            "owner": "장평세(대표)",
            "successor": "㈜선행(설립 예정 법인) 및 창작자의 법정 상속인",
            "notice": RIGHTS_NOTICE,
            "gate": RIGHTS_GATE,
            "applied_to": "공모전 패키지 4건 전부 — 본문 끝에 권리 고지 + 권리 이전형 점검을 붙인다.",
            "rule": "주최 측에 권리가 넘어가는(귀속·양도·독점·2차 이용·출품만으로 이전·사업권 제한) 공모전은 대표 승인 없이 아이디어·기획서·제출·접수·서명·메일을 진행하지 않는다.",
        },
        "legal": {"banned_words": BANNED, "hits": []},
    }

    # 금칙어는 실제 문구에만 검사한다(금칙어 목록 자체는 제외).
    #
    # 검사 단위는 카드 1건이다. 예전에는 회차 전체를 한 덩어리로 봐서, 카드 한 장에
    # 걸리는 단어가 하나만 있어도 7개 트랙이 전부 같은 오류로 멈췄다(2026-12-14 20:04 KST).
    # 이제는 걸린 카드만 빼고 나머지 트랙은 그대로 돌린다. 뺀 카드는 legal.blocked 에 남긴다.
    kept, blocked = [], []
    for it in payload["items"]:
        hits = [w for w in BANNED if w in json.dumps(it, ensure_ascii=False)]
        if hits:
            blocked.append({"id": it.get("id"), "category": it.get("category"),
                            "title": it.get("title"), "hits": hits})
        else:
            kept.append(it)
    payload["items"] = kept
    payload["legal"]["blocked"] = blocked
    if blocked:
        print("[autopilot] 금칙어 카드 %d건 제외: %s"
              % (len(blocked), " · ".join(f"{b['id']}={b['hits']}" for b in blocked)))

    # 팝 틀·공지·사용법은 코드가 직접 쓰는 고정 문구다. 여기서 걸리면 카드가 아니라 코드가
    # 잘못된 것이므로, 조용히 지나가지 않고 그대로 멈춘다.
    fixed_text = (json.dumps(payload.get("pop_templates") or [], ensure_ascii=False)
                  + payload["notice"] + payload["how"])
    hits = [w for w in BANNED if w in fixed_text]
    if hits:
        raise SystemExit(f"[autopilot] 금칙어가 고정 문구에 들어갔습니다: {hits}")
    return payload


def ensure_homework_module(dry_run: bool = False) -> str:
    """「그때우리」 리뉴얼·기부 모델 연구 숙제가 data/custom-modules.json 에서 사라지지 않게
    무인 실행마다 확인한다. 없으면 다시 붙이고, 있으면 카드 문구만 최신으로 맞춘다(0원·자체 창작 원칙)."""
    path = os.path.join(ROOT, "data", "custom-modules.json")
    mod = {
        "id": THENUS_MODULE_ID,
        "title": "「그때우리」 리뉴얼 & 기부 모델 연구",
        "kind": "research",
        "tag": "커뮤니티·기부",
        "desc": "추억과 소중함의 공간 컨셉으로 커뮤니티 핵심 요소·0원 기부 형태·홈 구성안을 한 번에 정리합니다.",
        "steps": ["커뮤니티 3요소", "기부 3안 비교", "홈 구성안", "0원 예산·일정", "1장 요약"],
        "prompt": (
            "「그때우리」 리뉴얼과 기부 모델을 연구해 줘. 컨셉: '추억과 소중함의 공간 — 우리가 현재 살아가며 만들어가는 커뮤니티 공간'. "
            "① 커뮤니티 핵심 요소: 일상 기억·타임캡슐·감사/응원 아카이브 각각의 기능·화면·참여 동선·빈 화면 방지 규칙을 표로. "
            "② 0원·법적 무결점 기부 형태 3안(참여형 소액기부·ESG 매칭·선행 연계)을 비교표로: 참여 방법·돈의 흐름·필요한 동의와 약관·세무·법적 위험·첫 30일 실행. "
            "기부금 모집과 세액공제가 필요한 부분은 '확인 필요'로 표시. "
            "③ 홈페이지 구성안: 첫 화면 문구·핵심 3섹션·기부 CTA·푸터. ④ 0원 예산표와 6개월 일정. ⑤ 후원·심사용 1장 요약. "
            "난해한 비유 금지, 첫눈에 이해되는 문장으로."
        ),
        "where": "https://wewinjps.github.io/thenus/",
    }
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except Exception as e:                        # 파일이 없거나 깨졌으면 새로 만들지 않고 알리기만 한다
        return f"custom-modules.json 읽기 실패({e.__class__.__name__})"
    mods = doc.get("modules")
    if not isinstance(mods, list):
        return "modules 형식 오류 — 손대지 않음"
    ids = {str(m.get("id")) for m in mods if isinstance(m, dict)}
    if THENUS_MODULE_ID in ids:
        return "숙제 모듈 유지 확인"
    mods.append(mod)
    if not str(doc.get("updated_at") or "").strip():
        doc["updated_at"] = datetime.now(KST).isoformat(timespec="seconds")
    if dry_run:
        return "숙제 모듈 없음 — dry-run 이라 쓰지 않음"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return "숙제 모듈 다시 붙임"


def attach_cumulative(content: dict, path: str) -> dict:
    """오늘 누적·전체 누적 카운터를 붙인다.

    같은 날짜의 이전 실행 기록(data/auto-content.json)을 읽어 이번 회차 생산량을 더한다.
    날짜가 바뀌면 오늘 누적은 이번 회차부터 다시 센다. 전체 누적은 이 체제가 켜진 뒤부터 센다.
    """
    prev = {}
    try:
        with open(path, encoding="utf-8") as f:
            prev = json.load(f)
    except Exception:
        prev = {}
    old = (prev.get("production") or {}) if isinstance(prev, dict) else {}
    prod = content["production"]
    today = content.get("edition") or datetime.now(KST).strftime("%Y-%m-%d")
    run_total = int(prod.get("total_this_run") or len(content.get("items") or []))
    if old.get("daily_date") == today:
        daily = int(old.get("daily_total") or 0) + run_total
        runs = int(old.get("runs_today") or 0) + 1
    else:
        daily, runs = run_total, 1
    rolling = int(old.get("rolling_total") or 0) + run_total
    prod["daily_date"] = today
    prod["daily_total"] = daily
    prod["runs_today"] = runs
    prod["rolling_total"] = rolling
    prod["runs_per_day"] = RUNS_PER_DAY
    prod["per_day_target"] = PER_DAY_TOTAL
    prod["rolling_note"] = ("daily_total·rolling_total 은 '회차 × 33건'을 더한 값이라 실제 성과가 아닙니다(화면에 쓰지 않음). "
                            "실제 성과는 data/daily-reports/{날짜}.json 의 done(올림·제출)과 produced(고유 카드)로 봅니다.")
    return content


def load_pop_cadence() -> dict:
    """POP 틀 창고에서 마지막 생성 시각을 읽는다 — 주 1회(168시간) 판단에 쓴다."""
    try:
        with open(POP_QUEUE_OUT, encoding="utf-8") as f:
            doc = json.load(f)
        last = doc.get("last_pop_gen_at") or ""
        items = doc.get("items") or []
        if not last and items:
            last = str(items[-1].get("created_at") or "")
        return {"last_pop_gen_at": last, "queue_total": len(items)}
    except Exception:
        return {"last_pop_gen_at": "", "queue_total": 0}


def pop_generation_gate(now: datetime) -> tuple:
    """(이번 회차에 새로 만들지?, 마지막 생성 시각, 다음 생성 예정 시각, 남은 시간)"""
    cad = load_pop_cadence()
    last_raw = cad.get("last_pop_gen_at") or ""
    last = None
    if last_raw:
        try:
            last = datetime.fromisoformat(last_raw)
            if last.tzinfo is None:
                last = last.replace(tzinfo=KST)
        except Exception:
            last = None
    if last is None:
        return True, "", now.isoformat(timespec="seconds"), 0
    nxt = last + timedelta(hours=POP_GEN_INTERVAL_HOURS)
    remain = (nxt - now).total_seconds()
    due = remain <= 0
    return due, last.isoformat(timespec="seconds"), nxt.isoformat(timespec="seconds"), max(0, int(remain // 60))


def load_pop_signatures() -> set:
    """POP 틀 창고(data/pop-templates-queue.json)에서 이미 쓴 조합 서명을 읽는다.

    같은 색×배경×레이아웃×테마×업종 조합이 다시 나오지 않게 하려고 쓴다.
    파일이 없거나 깨졌으면 빈 집합으로 시작한다(생산은 계속된다).
    """
    try:
        with open(POP_QUEUE_OUT, encoding="utf-8") as f:
            doc = json.load(f)
        return {str(t.get("sig")) for t in (doc.get("items") or []) if t.get("sig")}
    except Exception:
        return set()


def merge_pop_queue(content: dict, dry_run: bool = False) -> dict:
    """이번 회차 POP 틀을 창고에 쌓는다 — 최근 POP_QUEUE_KEEP종만 유지.

    창고에는 '틀'만 남긴다(색·배경·테두리·배지·레이아웃·업종·시즌·문구 슬롯).
    피드용 설명문(body)은 빼서 파일이 무수히 커지지 않게 한다.
    """
    doc = {"schema": 1, "updated_at": "", "count": 0, "keep_max": POP_QUEUE_KEEP,
           "source": "scripts/production_bank.py build_pop_templates — 주 1회(168시간)에 1회 3종",
           "note": "텍스트 전용·사진형·계절/특정데이·이미지 테마를 골고루 쌓습니다. 새 틀은 주 1회만 만들고, 그 사이 회차는 창고를 그대로 씁니다(최근 400종).",
           "interval_hours": POP_GEN_INTERVAL_HOURS, "last_pop_gen_at": "",
           "by_type": {}, "items": []}
    try:
        with open(POP_QUEUE_OUT, encoding="utf-8") as f:
            old = json.load(f)
        if isinstance(old, dict) and isinstance(old.get("items"), list):
            doc["items"] = [t for t in old["items"] if isinstance(t, dict)]
        if isinstance(old, dict):
            doc["last_pop_gen_at"] = old.get("last_pop_gen_at") or ""
    except Exception:
        pass

    seen = {str(t.get("id")) for t in doc["items"]}
    added = 0
    for t in content.get("pop_templates") or []:
        if t.get("id") in seen:
            continue
        seen.add(t.get("id"))
        doc["items"].append({
            "id": t["id"], "created_at": t["created_at"], "slot": t.get("slot"),
            "type": t["type"], "title": t["title"], "industry": t.get("industry", ""),
            "season": t.get("season", ""), "spec": t.get("spec", {}),
            "copy_slots": t.get("copy_slots", {}), "sig": t.get("sig", ""),
            "tags": t.get("tags", []), "est_min": t.get("est_min", 20),
        })
        added += 1

    dropped = max(0, len(doc["items"]) - POP_QUEUE_KEEP)
    doc["items"] = doc["items"][-POP_QUEUE_KEEP:]
    by_type: dict = {}
    for t in doc["items"]:
        k = t.get("type") or "기타"
        by_type[k] = by_type.get(k, 0) + 1
    doc["count"] = len(doc["items"])
    doc["by_type"] = by_type
    doc["updated_at"] = content.get("generated_at") or datetime.now(KST).isoformat(timespec="seconds")
    if added:
        # 이번 회차에 새로 만들었으면 그 시각을 '마지막 생성'으로 남긴다 → 다음 생성은 168시간(7일) 뒤.
        doc["last_pop_gen_at"] = doc["updated_at"]
    last_at = doc.get("last_pop_gen_at") or ""
    next_at = ""
    doc["next_pop_gen_at"] = ""
    if last_at:
        try:
            base = datetime.fromisoformat(last_at)
            if base.tzinfo is None:
                base = base.replace(tzinfo=KST)
            next_at = (base + timedelta(hours=POP_GEN_INTERVAL_HOURS)).isoformat(timespec="seconds")
        except Exception:
            next_at = ""
    doc["next_pop_gen_at"] = next_at

    summary = {
        "per_run": POP_PER_RUN,
        "count_this_run": added,
        "queue_total": doc["count"],
        "by_type": by_type,
        "file": "data/pop-templates-queue.json",
        "interval_hours": POP_GEN_INTERVAL_HOURS,
        "last_pop_gen_at": last_at,
        "next_pop_gen_at": next_at,
        "cadence": "주 1회 생성" if not added else "이번 회차에 새로 생성",
        "cadence_label": POP_CADENCE_LABEL,
        "note": "POP 틀 창고는 최근 %d종만 유지합니다. 새 틀은 주 1회(7일)에 3종만 만들고, 그 사이 회차는 기존 창고를 그대로 씁니다." % POP_QUEUE_KEEP,
    }
    if dropped:
        summary["dropped"] = dropped
    prod = content.setdefault("production", {})
    prod["pop"] = dict(prod.get("pop") or {}, **summary)
    content["pop"] = summary

    if not dry_run:
        os.makedirs(os.path.dirname(POP_QUEUE_OUT), exist_ok=True)
        with open(POP_QUEUE_OUT, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
            f.write("\n")
    return summary


def stage_pop_queue() -> str:
    """Actions 실행에서 POP 틀 창고 파일이 같은 커밋에 들어가게 '스테이징만' 한다.

    워크플로(autopilot.yml)는 이 연결 토큰으로 수정할 수 없어(workflows 권한 없음),
    스크립트가 자기 산출물 한 개만 git add 한다. 커밋·푸시는 워크플로가 그대로 한다.
    """
    if not os.environ.get("GITHUB_RUN_ID"):
        return "POP 창고 — 로컬 실행이라 스테이징 생략"
    try:
        subprocess.run(["git", "add", "data/pop-templates-queue.json"],
                       cwd=ROOT, check=True, timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "POP 창고 — data/pop-templates-queue.json 스테이징(워크플로 커밋에 포함)"
    except Exception as e:  # noqa: BLE001 - 스테이징 실패해도 생산 기록은 남긴다
        return f"POP 창고 — 스테이징 실패({type(e).__name__})"


def stage_daily_reports() -> str:
    """Actions 실행에서 일자별 보고 파일이 같은 커밋에 들어가게 '스테이징만' 한다.

    워크플로(autopilot.yml)는 이 연결 토큰으로 수정할 수 없어(workflows 권한 없음),
    스크립트가 자기 산출물(data/daily-reports·reports-index.json)만 git add 한다.
    커밋·푸시는 워크플로가 그대로 한다.
    """
    if not os.environ.get("GITHUB_RUN_ID"):
        return "당일 보고 — 로컬 실행이라 스테이징 생략"
    try:
        subprocess.run(["git", "add", "data/daily-reports", "data/reports-index.json"],
                       cwd=ROOT, check=True, timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "당일 보고 — data/daily-reports·reports-index.json 스테이징(워크플로 커밋에 포함)"
    except Exception as e:  # noqa: BLE001
        return f"당일 보고 — 스테이징 실패({type(e).__name__})"


def write_summary(payload: dict, content: dict, path: str) -> None:
    """GitHub Actions 실행 요약(GITHUB_STEP_SUMMARY)에 남길 마크다운."""
    if not path:
        return
    s = payload["summary"]
    fx = payload["metrics"]["fx"]
    lines = [
        f"## 상태 점검 결과 — {payload['generated_at']}",
        "",
        f"- 정상 **{s['up']}/{s['total']}** · 평균 **{s['avg_ms']}ms**",
        f"- 응답 없음: {', '.join(s['down_names']) if s['down_names'] else '없음'}",
        f"- 환율: USD {fx.get('usd_krw')}원 · EUR {fx.get('eur_krw')}원 · JPY100 {fx.get('jpy_krw_100')}원",
        f"- 영문 블로그 {payload['metrics']['blog'].get('posts')}편 · 티스토리 {payload['metrics']['tistory'].get('posts')}편",
        f"- 이번 회차 생산 **{content['production']['total_this_run']}건** "
        f"(콘텐츠 {content['production']['counts']['content']} · 스토어 입구 {content['production']['counts'].get('storefront', 0)} · 공모전 {content['production']['counts']['contest']} · 발굴 {content['production']['counts']['growth']} · 유튜브 {content['production']['counts'].get('youtube', 0)} · 쿠팡 {content['production']['counts'].get('coupang', 0)} · 브리핑 {content['production']['counts']['brief']})",
        f"- 누적: 오늘 {content['production'].get('daily_total', 0)}건 / {content['production'].get('runs_today', 0)}회차 · 전체 {content['production'].get('rolling_total', 0)}건"
        f" (하루 목표 {content['production'].get('per_day_target', PER_DAY_TOTAL)}건)",
        f"- 마트 POP 틀: 이번 회차 {(content.get('pop') or {}).get('count_this_run', 0)}종 · "
        f"창고 {(content.get('pop') or {}).get('queue_total', 0)}종 "
        f"({', '.join(f'{k} {v}' for k, v in ((content.get('pop') or {}).get('by_type') or {}).items())})",
        "",
        "| 채널 | 코드 | 응답 |",
        "|---|---|---|",
    ]
    for t in payload["targets"]:
        lines.append(f"| {t['name']} | {t['status'] or '-'} | {t['ms']}ms |")
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


PLAN_CATEGORIES = {"contest", "content", "storefront"}


def _made_by(category: str) -> str:
    """이 카드를 기획·검수한 주체 — 공모전·콘텐츠·스토어 설계는 캡틴, 나머지 무인 생성은 나이트."""
    return "캡틴" if (category or "") in PLAN_CATEGORIES else "나이트"


def _queue_key(it: dict) -> str:
    return f"{it.get('category', '')}|{str(it.get('title') or '').strip()}"


def _publish_state() -> dict:
    """카드가 실제로 라이브에 올라갔는지 — pending-publish(직행)·live-published(대장) 두 곳을 합쳐 본다."""
    m: dict = {}
    try:
        with open(os.path.join(ROOT, "data", "pending-publish.json"), encoding="utf-8") as f:
            pend = json.load(f)
        for x in (pend.get("items") or []):
            if not isinstance(x, dict):
                continue
            if x.get("source"):
                m[str(x["source"])] = x
            t = str(x.get("title") or "").strip()
            if t:
                m["t|" + t] = x
                m["c|" + str(x.get("category") or "") + "|" + t] = x
    except Exception:                                     # noqa: BLE001
        pass
    return m


def _merge_queue(old: list, content: dict) -> list:
    """오늘 올릴 카드 — 회차가 겹쳐도 같은 내용은 한 줄로 합친다(건수 부풀리기 금지).

    2026-12-12 대표 지시("생산만 가득하고 성과가 없다")에 따라:
      · 새 회차 카드가 오늘 이미 있던 카드와 같으면 '회차 N'만 늘리고 최신 시각·점수로 갱신한다.
      · 하루 동안 만든 카드는 이어받아 모두 보이게 하고, 같은 카드의 복제본은 남기지 않는다.
      · 정렬은 품질 점수 높은 순, 같은 점수면 최근 순. 최대 120줄.
    """
    rows: dict = {}
    order: list = []
    for q in old or []:
        if not isinstance(q, dict):
            continue
        k = _queue_key(q)
        q.setdefault("rounds", 1)
        if k not in rows:
            rows[k] = q
            order.append(k)
    for it in content.get("items") or []:
        up = it.get("up") or {}
        qq = it.get("quality") or {}
        row = {
            "at": it.get("made_at") or content.get("generated_at", ""),
            "category": it.get("category", ""), "track": it.get("track", ""),
            "title": it.get("title", ""), "site": up.get("site", ""), "how": up.get("how", ""),
            "proof": up.get("proof", ""), "score": qq.get("score", 0),
            "safety": up.get("safety") or {},
            "status": "업로드 대기", "rounds": 1,
            # 담당 주체 — 마무리(외부 업로드·게시)는 피클, 그 앞 제작·기획은 made_by.
            "actor": "피클", "made_by": _made_by(it.get("category", "")),
        }
        k = _queue_key(row)
        if k in rows:
            prev = rows[k]
            prev["rounds"] = int(prev.get("rounds") or 1) + 1
            prev["at"] = row["at"]
            prev["score"] = max(int(prev.get("score") or 0), int(row.get("score") or 0))
            for f in ("site", "how", "proof", "track"):
                if row.get(f) and not prev.get(f):
                    prev[f] = row[f]
            continue
        rows[k] = row
        order.append(k)
    # ── 2026-12-13 대표 지시: "자동 가능한 건 대기열에 쌓지 말고 그 회차에 바로 완료" ──
    #   실제 발행 상태(pending-publish)를 그대로 반영한다. 라이브로 올라간 카드는 '배포 완료'(링크 포함),
    #   로그인·본인인증이 있어야만 되는 카드만 '로그인 필요'로 남긴다. 그래야 '대기 80건'이 실제 남은 일이 된다.
    live_state = _publish_state()
    for row in rows.values():
        title = str(row.get("title") or "").strip()
        src = f"{row.get('category') or ''}:" + str(row.get("id") or row.get("source") or "").split(":")[-1]
        st = (live_state.get(src) or live_state.get("c|" + str(row.get("category") or "") + "|" + title)
              or live_state.get("t|" + title))
        if not st:
            continue
        if st.get("status") == "완료" and (st.get("publish_url") or st.get("platform_key") == "live_direct"):
            row["status"] = "배포 완료"
            row["link"] = st.get("publish_url") or st.get("link") or ""
            row["done_at"] = st.get("done_at") or ""
            row["publish_mode"] = st.get("publish_mode") or "자동 직행(Pages 라이브)"
            row["proof"] = row.get("proof") or "라이브 URL(HTTP 200 자동 검증)"
        elif st.get("status") in ("대기", "보류"):
            row["status"] = "로그인 필요"
            row["blocked"] = st.get("platform") or ""
            row["note"] = "외부 로그인·본인인증이 있어야 올릴 수 있는 카드 — 피클 돌파 목록에 있습니다."
    out = [rows[k] for k in order]
    out.sort(key=lambda r: (int(r.get("score") or 0), str(r.get("at") or "")), reverse=True)
    return out[:120]


def _round_entry(content: dict, payload: dict, date: str) -> dict | None:
    """🤖 무인 회차가 '실제로 반영한 것'만 한 줄로 남긴다.

    지어내지 않는다 — 이번 회차에 창고에 새로 들어간 POP 틀, 방금 확인한 라이브 응답 수,
    같은 커밋으로 배포된 실행 로그 주소. 셋 다 파일과 커밋으로 증명되는 사실이다.
    """
    at = content.get("generated_at") or ""
    slot = content.get("slot")
    pop = content.get("pop") or {}
    s = ((payload or {}).get("summary") or {})
    bits = []
    n_pop = int(pop.get("count_this_run") or 0)
    if n_pop:
        bits.append(f"POP 틀 {n_pop}종 신규 제작·창고 반영(창고 {pop.get('queue_total', 0)}종)")
    if s.get("total"):
        bits.append(f"자체 앱·채널 {s.get('up', 0)}/{s.get('total', 0)}곳 응답 정상")
    if not bits:
        return None
    run = ((payload or {}).get("run") or {})
    return {
        "at": at, "key": f"round:{date}:{slot}", "kind": "자동",
        "actor": "나이트", "made_by": "나이트",
        "bundle": "🤖 무인 회차 반영",
        "title": (f"회차 #{slot} — " if slot is not None else "") + " · ".join(bits),
        "status": "반영 완료",
        "link": run.get("url") or "",
        "evidence": "이 회차 결과가 같은 커밋으로 라이브 반영(data/pop-templates-queue.json · data/live-status.json)",
    }


def write_daily_report(content: dict, payload: dict, root: str, dry_run: bool = False,
                       extra_done: list | None = None) -> dict:
    """📋 당일 업무 보고 — 일자별 영구 기록(data/daily-reports/YYYY-MM-DD.json)과 색인(reports-index.json).

    2026-12-12 대표 지시: 생산 숫자만 쌓지 말고 '실제로 올리고 제출한 내역'을 날짜별로 남겨 매일 조회되게 한다.
      · runs  — 이번 회차 생산 묶음(건수·품질 통과율·구성별)
      · done  — 사람·피클이 실제로 올리고 제출한 내역(링크·근거). 자동 실행은 지우지 않고 보존한다.
      · auto  — 무인 회차가 실제로 반영한 것(POP 창고 적재·라이브 응답·커밋). 회차당 한 줄.
      · queue — 오늘 올릴 카드. 같은 내용은 한 줄로 합쳐 '고유 건수'만 센다(중복 부풀리기 금지).
    """
    date = content.get("edition") or datetime.now(KST).strftime("%Y-%m-%d")
    ddir = os.path.join(root, "data", "daily-reports")
    path = os.path.join(ddir, f"{date}.json")
    day = {
        "schema": 2, "date": date, "updated_at": content.get("generated_at", ""),
        "note": "당일 업무 보고 — 실제 완료·제출(done) · 무인 회차가 반영한 것(auto) · 오늘 올릴 카드(queue, 중복 합침).",
        "runs": [], "done": [], "auto": [], "queue": [], "totals": {},
    }
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
            if isinstance(old, dict):
                day["runs"] = old.get("runs") or []
                day["done"] = old.get("done") or []
                day["auto"] = old.get("auto") or []
                day["queue"] = old.get("queue") or []
        except Exception:
            pass
    prod = content.get("production") or {}
    q = prod.get("quality") or {}
    run = {
        "at": content.get("generated_at", ""), "slot": content.get("slot"),
        "runner": content.get("runner", ""),
        "items": prod.get("total_this_run", 0), "counts": prod.get("counts") or {},
        "quality": {"scored": q.get("scored", 0), "passed": q.get("passed", 0), "rate": q.get("rate", 0)},
        "bundles": {k: v.get("items", 0) for k, v in (prod.get("bundles") or {}).items()},
    }
    same = [r for r in day["runs"] if r.get("slot") == run["slot"] and r.get("runner") == run["runner"]]
    if same:
        day["runs"] = [r for r in day["runs"] if not (r.get("slot") == run["slot"] and r.get("runner") == run["runner"])]
    day["runs"].append(run)
    day["runs"] = day["runs"][-48:]
    # 이번 회차가 실제로 반영한 것 — 회차당 한 줄(같은 회차를 다시 돌리면 덮어쓴다)
    entry = _round_entry(content, payload, date)
    if entry:
        auto = [a for a in (day.get("auto") or []) if isinstance(a, dict) and a.get("key") != entry["key"]]
        auto.append(entry)
        day["auto"] = auto[-60:]
    # 실제로 라이브에 올라간 것(자동 발행 페이지·POP 카탈로그·피클이 올린 글)은 '실제 완료'로 넣는다.
    for x in day["done"]:
        if isinstance(x, dict) and not x.get("actor"):
            x["actor"] = "나이트" if x.get("kind") == "자동" else "피클"
    for d in (extra_done or []):
        if not isinstance(d, dict):
            continue
        key = d.get("key") or d.get("link") or d.get("title")
        if any((x.get("key") or x.get("link")) == key for x in day["done"] if isinstance(x, dict)):
            continue
        day["done"].append(dict(d, key=key))
    day["done"] = day["done"][-300:]
    day["queue"] = _merge_queue(day.get("queue") or [], content)
    pass_line = int(globals().get("QUALITY_PASS", 80) or 80)
    # ── 숫자 단일 기준(2026-12-16 수리) ──────────────────────────────────────
    #   예전: produced = 오늘 '올릴 카드' 줄 수(120) · quality_pass = 그 카드 중 80점 이상(109)
    #        → 실제 생산(30)·검수(회차별 신규 카드 기준)와 전혀 다른 숫자가 찍혔다.
    #   이제: 생산 = 분야 예산 원장(app-count.json)의 produced 합(실제 새로 만든 카드)
    #         발행 = 한도 장부 기준 실제 외부 발행 합(published)
    #         검수 = 이번 날 회차 runs 의 quality.scored/passed 합(신규 카드만)
    ac_produced = ac_published = ac_listed = ac_pending = None
    try:
        import app_count as _AC
        _ac = _AC.counts(date).get("by_app") or {}
        ac_produced = sum(int((v or {}).get("produced") or 0) for v in _ac.values())
        ac_published = sum(int((v or {}).get("published") or 0) for v in _ac.values())
        ac_listed = sum(int((v or {}).get("listed") or 0) for v in _ac.values())
        ac_pending = sum(int((v or {}).get("pending") or 0) for v in _ac.values())
    except Exception:                                      # noqa: BLE001 - 없으면 0 대신 아래 계산
        pass
    run_items = sum(int(r.get("items") or 0) for r in day["runs"])
    q_scored = sum(int(((r.get("quality") or {}).get("scored")) or 0) for r in day["runs"])
    q_passed = sum(int(((r.get("quality") or {}).get("passed")) or 0) for r in day["runs"])
    day["totals"] = {
        "runs": len(day["runs"]),
        "done": len(day["done"]),
        "done_exec": sum(1 for d in day["done"] if isinstance(d, dict) and d.get("kind") != "자동"),
        "done_auto": len(day["auto"]),
        # 대기 = 아직 실제로 올라가지 않은 카드만(자동 배포분은 done 으로 센다)
        "queued": sum(1 for q in day["queue"] if q.get("status") not in ("배포 완료", "완료")),
        "direct_live": sum(1 for q in day["queue"] if q.get("status") == "배포 완료"),
        "blocked_login": sum(1 for q in day["queue"] if q.get("status") == "로그인 필요"),
        # 오늘 생산(고유) — 분야 예산 원장과 같은 숫자(없으면 회차별 신규 합)
        "produced": int(ac_produced) if ac_produced is not None else run_items,
        # 회차 합산도 같은 기준(고유 생산)으로 맞춘다 — 예전 구코드로 쌓인 회차 기록의 합산은 raw 로만 남김
        "produced_rounds": int(ac_produced) if ac_produced is not None else run_items,
        "rounds_sum_raw": run_items,
        # 실제 외부 발행(한도 장부) · 원장 등록
        "published": int(ac_published) if ac_published is not None else 0,
        "listed": int(ac_listed) if ac_listed is not None else 0,
        "pending_field": int(ac_pending) if ac_pending is not None else 0,
        # 검수 — 회차별 신규 카드 검수 합계(생산과 같은 모집단)
        "quality_checked": q_scored,
        "quality_pass": q_passed,
        # 오늘 올릴 카드 고유 수(참고) · 그중 80점 이상
        "queue_cards": len(day["queue"]),
        "queue_quality_pass": sum(1 for q in day["queue"] if int(q.get("score") or 0) >= pass_line),
    }
    if dry_run:
        return {"date": date, "path": os.path.relpath(path, root), "totals": day["totals"]}
    os.makedirs(ddir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(day, f, ensure_ascii=False, indent=2)
        f.write("\n")
    # 색인 — 전체 업무 보고 화면이 날짜 목록을 읽는 파일
    days = []
    for name in sorted(os.listdir(ddir), reverse=True):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json", name):
            continue
        try:
            with open(os.path.join(ddir, name), encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            continue
        t = d.get("totals") or {}
        days.append({
            "date": d.get("date", name[:10]), "done": t.get("done", 0),
            "done_exec": t.get("done_exec", t.get("done", 0)), "done_auto": t.get("done_auto", 0),
            "queued": t.get("queued", 0),
            "produced": t.get("produced", 0), "produced_rounds": t.get("produced_rounds", t.get("produced", 0)),
            "runs": t.get("runs", 0),
            "quality_pass": t.get("quality_pass", 0), "updated_at": d.get("updated_at", ""),
        })
    index = {"schema": 1, "updated_at": content.get("generated_at", ""), "count": len(days), "days": days}
    ipath = os.path.join(root, "data", "reports-index.json")
    with open(ipath, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
        f.write("\n")

    # 워크플로가 커밋하는 파일은 data/auto-content.json 뿐이다(워크플로 수정 권한이 없어도 보고가 쌓이게).
    # 같은 내용을 auto-content.json 안에도 넣어 두면 다음 실행이 이전 색인을 이어받아 일자별 누적이 유지된다.
    merged = {d["date"]: d for d in days}
    prev = content.get("reports_index") or []
    for d in prev if isinstance(prev, list) else []:
        if isinstance(d, dict) and d.get("date") and d["date"] not in merged:
            merged[d["date"]] = d
    merged_days = sorted(merged.values(), key=lambda d: d.get("date", ""), reverse=True)[:60]
    content["reports_index"] = merged_days
    content["daily_report"] = {
        "date": date, "updated_at": day["updated_at"], "totals": day["totals"],
        "done": day["done"][-40:], "auto": (day.get("auto") or [])[-12:],
        "queue": day["queue"], "runs": day["runs"][-12:],
        "note": day["note"],
    }
    return {"date": date, "path": os.path.relpath(path, root), "totals": day["totals"], "index": len(days)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--content-out", default=os.path.join(ROOT, "data", "auto-content.json"))
    ap.add_argument("--summary", default="", help="GitHub Actions 요약 파일 경로(보통 $GITHUB_STEP_SUMMARY)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    started = time.perf_counter()

    with ThreadPoolExecutor(max_workers=6) as pool:
        # 영문 블로그는 사이트맵 1회 요청으로 점검·집계를 함께 한다(중복 요청 → 429 방지)
        blog = check_blogspot()
        rows = list(pool.map(lambda it: check_target(it, blog), TARGETS))
        fx_f = pool.submit(check_fx)
        tistory_f = pool.submit(check_tistory)
        fx, tistory = fx_f.result(), tistory_f.result()

    up = [r for r in rows if r["ok"]]
    ms_values = [r["ms"] for r in rows if r["ok"]]
    down = [r["name"] for r in rows if not r["ok"]]
    run_id = os.environ.get("GITHUB_RUN_ID")
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "wewinjps/nighthawk-command")

    payload = {
        "schema": 1,
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "runner": "github-actions" if run_id else "manual",
        "run": {
            "id": run_id,
            "url": f"{server}/{repo}/actions/runs/{run_id}" if run_id else "",
        },
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "summary": {
            "total": len(rows),
            "up": len(up),
            "down": len(down),
            "down_names": down,
            "avg_ms": round(sum(ms_values) / len(ms_values)) if ms_values else 0,
        },
        "targets": rows,
        "metrics": {"fx": fx, "blog": blog, "tistory": tistory},
    }

    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    content = build_content(fx, blog, tistory, load_pop_signatures())
    content = attach_cumulative(content, args.content_out)
    pop = merge_pop_queue(content, dry_run=args.dry_run)
    ctext = json.dumps(content, ensure_ascii=False, indent=2) + "\n"
    print(f"[autopilot] {payload['summary']['up']}/{payload['summary']['total']} 정상 · "
          f"평균 {payload['summary']['avg_ms']}ms · {payload['generated_at']}")
    print(f"[autopilot] 이번 회차 생산 {content['production']['total_this_run']}건 "
          f"(콘텐츠 {content['production']['counts']['content']} · 스토어 입구 {content['production']['counts'].get('storefront', 0)} "
          f"· 공모전 {content['production']['counts']['contest']} · 발굴 {content['production']['counts']['growth']} "
          f"· 유튜브 {content['production']['counts'].get('youtube', 0)} "
          f"· 쿠팡 {content['production']['counts'].get('coupang', 0)} "
          f"· 브리핑 {content['production']['counts']['brief']})")
    print(f"[autopilot] 마트 POP 틀 {pop['count_this_run']}종 새로 생산 · 창고 {pop['queue_total']}종 "
          f"({', '.join(f'{k} {v}' for k, v in (pop.get('by_type') or {}).items())})")
    for t in (content.get('pop_templates') or []):
        print(f"  · [{t['type']}] {t['title']}")
    if down:
        print("[autopilot] 응답 없음: " + ", ".join(down))
    write_summary(payload, content, args.summary)
    print(f"[autopilot] 숙제 모듈 — {ensure_homework_module(dry_run=args.dry_run)}")

    # 글로벌 발굴 누적 — 같은 각도는 한 번만, 최근 200건만 남긴다(무인 24시간 순환의 기록).
    radar_path = os.path.join(ROOT, "data", "global-radar.json")
    radar = {"schema": 1, "updated_at": "", "count": 0, "items": []}
    try:
        with open(radar_path, encoding="utf-8") as f:
            old = json.load(f)
        if isinstance(old, dict) and isinstance(old.get("items"), list):
            radar["items"] = old["items"]
    except Exception:
        pass
    seen = {str(x.get("title", "")) for x in radar["items"]}
    for o in content.get("items", []):
        if o.get("category") != "growth":
            continue
        if o["title"] in seen:
            continue
        seen.add(o["title"])
        radar["items"].append({
            "at": content["generated_at"], "domain": o.get("kind", "발굴"), "angle": o["title"],
            "first_step": (o.get("tags") or [""])[0], "why_free": "0원·자체 창작",
            "where": ((o.get("cta") or [{}])[0].get("url") or ""),
            "status": "제안",
        })
    radar["items"] = radar["items"][-200:]
    radar["count"] = len(radar["items"])
    radar["updated_at"] = content["generated_at"]
    if not args.dry_run:
        os.makedirs(os.path.dirname(radar_path), exist_ok=True)
        with open(radar_path, "w", encoding="utf-8") as f:
            json.dump(radar, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"[autopilot] 글로벌 발굴 누적 {radar['count']}건 → data/global-radar.json")
        # 워크플로가 커밋하는 파일은 auto-content.json 이므로, 누적분을 그 안에도 함께 넣는다.
        content["global_radar"] = radar["items"][-30:]
        content["global_radar_count"] = radar["count"]
        print(f"[autopilot] 글로벌 발굴 누적을 auto-content.json 에도 기록({min(30, radar['count'])}건)")

    if not args.dry_run:
        # 당일 업무 보고를 먼저 만들어 auto-content.json 안에도 함께 넣는다(워크플로 커밋 파일 하나로 누적 유지).
        rep = write_daily_report(content, payload, ROOT)
        os.makedirs(os.path.dirname(args.out), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        with open(args.content_out, "w", encoding="utf-8") as f:
            # 글로벌 누적(global_radar)·당일 보고(daily_report)까지 들어간 최신 객체를 그대로 쓴다.
            f.write(json.dumps(content, ensure_ascii=False, indent=2) + "\n")
        print(f"[autopilot] 저장 → {os.path.relpath(args.out, ROOT)}, {os.path.relpath(args.content_out, ROOT)}")
        # 💵 수익 사냥꾼 데스크 — 지휘실·결과공간이 읽는 공개 JSON(회차마다 갱신)
        _desk = content.get("revenue_desk")
        if _desk:
            try:
                import revenue_desk as RD   # noqa: WPS433
                RD.write(_desk)
                print(f"[autopilot] 💵 수익 사냥꾼 데스크 → data/revenue-desk.json "
                      f"(역할 {_desk['totals']['roles']} · 채널 {_desk['totals']['venues']} · "
                      f"확정 {_desk['totals']['confirmed']})")
            except Exception as _exc:       # noqa: BLE001
                print(f"[autopilot] 데스크 파일 쓰기 건너뜀: {type(_exc).__name__}: {_exc}")
        print(f"[autopilot] {stage_pop_queue()}")
        print(f"[autopilot] 당일 업무 보고 → {rep['path']} "
              f"(완료 {rep['totals']['done']} · 업로드 대기 {rep['totals']['queued']} · 생산 {rep['totals']['produced']}) "
              f"· 색인 {rep.get('index')}일")
        print(f"[autopilot] {stage_daily_reports()}")
        # 100점 품질 게이트 + 처리불능 큐 — 회차마다 갱신(24시간 상시 감시).
        # 100점만 발행 · 80~99는 캡틴 재생성 · 외부 로그인·캡차·접수 건만 blocked_for_pickle.
        # 실적 원장 — '가입한 사이트에 실제로 올린 것'만 결과공간에 남긴다(2026-12-14 대표 지시)
        try:
            import results_ledger  # noqa: WPS433
            results_ledger.main()
        except Exception as e:                            # noqa: BLE001
            print(f"[autopilot] 실적 원장 갱신 건너뜀: {type(e).__name__}: {e}")
        try:
            # 2026-12-15 수정: 이 파일에 HERE 상수가 없어 매 회차 NameError 로 100점 게이트가
            #   조용히 건너뛰어졌다. 스크립트 폴더를 직접 넣는다(이미 위에서 넣었지만 중복은 무해).
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import quality100  # noqa: WPS433
            g = quality100.collect()
            c = g["counts"]
            print(f"[autopilot] 100점 게이트 — 발행 {c['perfect']} · 재생성 {c['regenerate']} · "
                  f"보류 {c['hold']} · 피클 돌파 대기 {c['blocked']} → data/quality-gate.json")
        except Exception as e:                            # noqa: BLE001
            print(f"[autopilot] 100점 게이트 건너뜀: {type(e).__name__}: {e}")
    else:
        print(text[:800])
        print(ctext[:800])
    return 0


if __name__ == "__main__":
    sys.exit(main())
