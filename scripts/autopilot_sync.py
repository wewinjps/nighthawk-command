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
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; NighthawkAutopilot/1.0; +https://wewinjps.github.io/nighthawk-command/)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT = os.path.join(ROOT, "data", "live-status.json")
THENUS_MODULE_ID = "m-thenus-revival"   # 「그때우리」 리뉴얼·기부 모델 연구 숙제 카드

# (id, 보이는 이름, 주소, 묶음, 타임아웃초)
TARGETS = [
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

# 다분야 발굴 카드 — 6시간마다 3개씩 돌아가며 제안한다(사실이 아니라 '각도'임을 밝힌다).
OPPORTUNITIES = [
    {
        "domain": "디지털 상품",
        "angle": "이미 만든 전자책 5종을 주제별로 묶어 2권 번들(12,900원)로 재구성",
        "first_step": "전자책 목차 5개를 나란히 놓고 겹치는 장을 합칠 1개를 고른다(20분)",
        "why_free": "이미 있는 PDF를 합쳐 표지만 새로 만들면 되므로 제작비 0원",
        "where": "https://ctee.kr/place/moneyarchivelab",
    },
    {
        "domain": "AI 마이크로 웹툴",
        "angle": "마트·가게 사장을 위한 '발주·폐기 손실 계산기' 정적 페이지 1장",
        "first_step": "지금 매장에서 실제로 쓰는 계산 3가지를 적고 그중 하나를 화면으로 정한다(15분)",
        "why_free": "HTML 한 장로 동작하고 서버·API가 필요 없다",
        "where": "https://wewinjps.github.io/moneytools/",
    },
    {
        "domain": "B2B 외주",
        "angle": "소상공인 정부지원 신청서 작성 대행(신청서+사업계획서 10쪽)",
        "first_step": "최근 공고 1건을 골라 요구 서류 목록만 뽑아 둔다(25분)",
        "why_free": "서류 작업만으로 거래되며 사업자 없이 외주 플랫폼에서 시작 가능",
        "where": "https://dolpagu.com",
    },
    {
        "domain": "글로벌 공모전",
        "angle": "이미 만든 동네 앱에 다른 나라 언어 1개를 더 붙여 해외 해커톤에 다시 제출",
        "first_step": "제출했던 앱 중 조건이 살아 있는 공모전 1건을 골라 마감만 다시 확인(10분)",
        "why_free": "이미 있는 소스·영상을 재사용하고 참가비가 없는 곳만 골라한다",
        "where": "https://wewinjps.github.io/sunhaeng/",
    },
    {
        "domain": "국내 공모전·지원사업",
        "angle": "지자체 상금 공모전 중 서류만으로 끝나는(발표 없는) 곳을 골라 사업계획서 재활용",
        "first_step": "마감 30일 이상 남은 공고 3건을 추려 제출 서류를 비교한다(20분)",
        "why_free": "이미 쓴 사업계획서를 배점표에 맞춰 고치는 방식이라 비용 0원",
        "where": "https://wewinjps.github.io/nighthawk-command/#view-contests",
    },
    {
        "domain": "SEO·제휴 틈새",
        "angle": "영문 블로그 20편에 '무료 계산기' 내부 링크를 2개씩 다시 붙여 체류·전환 올리기",
        "first_step": "글 3편을 골라 어울리는 계산기 1개와 상품 링크를 정한다(25분)",
        "why_free": "이미 발행된 글을 수정하는 것이라 비용도 위험도 없다",
        "where": "https://moneyarchivelab.blogspot.com",
    },
    {
        "domain": "소상공인·실생활 자동화",
        "angle": "부모님 국수집 리뷰·키워드 모니터링을 매일 아침 자동 수집해 문자용 요약 만들기",
        "first_step": "리뷰가 올라오는 곳 2곳을 정해 주소와 점검 항목을 적는다(15분)",
        "why_free": "공개 페이지를 읽는 것만으로 되고 서버는 무료 정적 호스팅으로 충분",
        "where": "https://wewinjps.github.io/nighthawk-command/",
    },
]


# 글로벌 발굴 카드 — 2시간마다 2개씩 돌아가며 제안한다(사실이 아니라 '각도'임을 밝힌다).
# 전부 0원으로 시작할 수 있고, 남의 저작물을 쓰지 않는 방식만 담는다.
GLOBAL_OPPORTUNITIES = [
    {
        "domain": "글로벌 마이크로 SaaS",
        "angle": "영어권 프리랜서용 '클라이언트 견적·세금 계산기' 정적 웹앱 1장 (Cloudflare Pages 무료)",
        "first_step": "Upwork·Reddit r/freelance에서 반복되는 계산 질문 5개를 모아 1개만 화면으로 만든다(30분)",
        "why_free": "서버·DB 없이 정적 호스팅 + 브라우저 계산으로 동작해 비용 0원",
        "where": "https://wewinjps.github.io/moneytools/",
    },
    {
        "domain": "영문 전자책·템플릿",
        "angle": "Gumroad용 'Notion Budget OS' 템플릿(영문) 1종 — 표지·설명·가격 $9",
        "first_step": "기존 국문 가계부 목차를 영문으로 옮겨 Notion 페이지 1개로 만든다(40분)",
        "why_free": "이미 만든 구조를 번역·재구성하는 방식이라 제작비 0원",
        "where": "https://moneyarchivelab.gumroad.com",
    },
    {
        "domain": "글로벌 AI 공모전",
        "angle": "참가비 0원 해외 AI 해커톤 중 '제출물 = 데모 영상 + GitHub'인 곳만 골라 기존 앱 재제출",
        "first_step": "Devpost에서 마감 30일 이상·참가비 0 조건으로 3건을 추린다(20분)",
        "why_free": "이미 있는 소스·영상을 재사용하고 참가비 없는 곳만 고른다",
        "where": "https://devpost.com/hackathons",
    },
    {
        "domain": "해외 디지털 템플릿",
        "angle": "Etsy·Creative Market용 영문 PPT/Canva 템플릿 3종을 직접 그려 업로드",
        "first_step": "잘 팔리는 카테고리 1개를 골라 썸네일 규격과 태그 구조를 적어 둔다(20분)",
        "why_free": "직접 만든 디자인만 올리면 되고 등록비가 없는 마켓을 고른다",
        "where": "https://creativemarket.com",
    },
    {
        "domain": "다국어 SEO 웹툴",
        "angle": "무료 계산기 10종에 스페인어·일본어 UI를 붙여 다국어 검색 유입 만들기",
        "first_step": "계산기 1개를 골라 화면 문구 20개를 번역 목록으로 뽑는다(25분)",
        "why_free": "정적 파일에 언어 스위치만 추가하면 되고 번역은 직접 한다",
        "where": "https://wewinjps.github.io/moneytools/",
    },
    {
        "domain": "제휴 틈새",
        "angle": "영문 블로그 글에 해외 SaaS 무료 체험 제휴 링크를 주제당 1개씩 붙이기",
        "first_step": "이미 쓴 글 3편과 어울리는 제휴 프로그램 3곳을 골라 조건을 적는다(25분)",
        "why_free": "가입비가 없는 제휴 프로그램만 쓰고, 이미 쓴 글을 수정하는 방식",
        "where": "https://moneyarchivelab.blogspot.com",
    },
    {
        "domain": "글로벌 B2B 외주",
        "angle": "Fiverr·Upwork에 '한국어→영어 번역 + SEO 교정' 고정가 상품 1개 등록",
        "first_step": "샘플 원고 300단어를 직접 번역해 포트폴리오 1장을 만든다(30분)",
        "why_free": "등록비 없이 시작하고, 샘플은 직접 쓴 것만 사용한다",
        "where": "https://www.fiverr.com",
    },
    {
        "domain": "글로벌 강의·가이드",
        "angle": "영문 'Korean market entry checklist' PDF 12쪽을 만들어 $12로 판매",
        "first_step": "기존 사업계획서 목차에서 해외 판매자에게 필요한 항목 12개를 뽑는다(30분)",
        "why_free": "이미 가진 문서를 영문으로 재구성하는 방식이라 비용 0원",
        "where": "https://moneyarchivelab.gumroad.com",
    },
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


def build_content(rows: list, fx: dict, blog: dict, tistory: dict) -> dict:
    """무인 자동 수익 콘텐츠 — 계산·공개 데이터만으로 만드는 일일 브리핑.

    법적 위험을 줄이라: 사실(환율·수수료·응답시간)만 쓰고, 전망·추천·보장은 쓰지 않는다.
    모든 항목 끝에 실제 판매 중인 상품·도구 링크(CTA)를 붙인다.
    """
    now = datetime.now(KST)
    day = now.timetuple().tm_yday
    items = []

    # 1) 환율·해외 정산
    if fx.get("ok") and fx.get("usd_krw"):
        usd = fx["usd_krw"]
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
        items.append({
            "id": "fx",
            "kind": "환율·정산",
            "title": f"$1 = {usd:,.0f}원 — 해외 판매 가격 원화 환산",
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

    # 4) 수익 통로 생존 점검
    ok_rows = [r for r in rows if r["ok"]]
    slow = max(ok_rows, key=lambda r: r["ms"]) if ok_rows else None
    fast = min(ok_rows, key=lambda r: r["ms"]) if ok_rows else None
    lines = [f"점검한 {len(rows)}곳 중 {len(ok_rows)}곳이 정상 응답했습니다."]
    if slow:
        lines.append(f"가장 느린 곳은 {slow['name']}({slow['ms']}ms), 가장 빠른 곳은 {fast['name']}({fast['ms']}ms)입니다.")
    down = [r["name"] for r in rows if not r["ok"]]
    lines.append("응답이 없던 곳: " + (", ".join(down) if down else "없음"))
    if blog.get("posts"):
        lines.append(f"영문 블로그 글 {blog['posts']}편이 검색에 올라가 있습니다.")
    if tistory.get("posts"):
        lines.append(f"티스토리 {tistory['posts']}편이 발행 상태입니다.")
    lines += ["", "글이 쌓일수록 검색으로 들어오는 사람이 늘고, 그 글이 상품 페이지로 이어집니다."]
    items.append({
        "id": "health",
        "kind": "수익 통로",
        "title": "판매로 이어지는 길이 다 열려 있는지",
        "body": "\n".join(lines),
        "cta": [
            {"label": "영문 블로그", "url": "https://moneyarchivelab.blogspot.com"},
            {"label": "티스토리", "url": "https://view78561.tistory.com"},
            {"label": "돌파구 외주", "url": STORE_LINKS[2][1]},
        ],
    })

    # 5) 연말 D-day
    end = datetime(now.year, 12, 31, 23, 59, tzinfo=KST)
    left = (end - now).days
    items.append({
        "id": "yearend",
        "kind": "D-day",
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

    # 6) 다분야 발굴 카드 — 2시간 단위로 국내 3개 + 글로벌 2개를 돌아가며
    slot = (now.timetuple().tm_yday * 12) + (now.hour // 2)
    picked = [OPPORTUNITIES[(slot + i) % len(OPPORTUNITIES)] for i in range(3)]
    gpicked = [GLOBAL_OPPORTUNITIES[(slot + i) % len(GLOBAL_OPPORTUNITIES)] for i in range(2)]
    opportunities = []
    for o in picked:
        opportunities.append({
            "scope": "KR",
            "domain": o["domain"],
            "angle": o["angle"],
            "first_step": o["first_step"],
            "why_free": o["why_free"],
            "where": o["where"],
        })
    for o in gpicked:
        opportunities.append({
            "scope": "GLOBAL",
            "domain": o["domain"],
            "angle": o["angle"],
            "first_step": o["first_step"],
            "why_free": o["why_free"],
            "where": o["where"],
        })

    payload = {
        "schema": 1,
        "generated_at": now.isoformat(timespec="seconds"),
        "edition": now.strftime("%Y-%m-%d"),
        "runner": "github-actions" if os.environ.get("GITHUB_RUN_ID") else "manual",
        "how": "계산과 공개 데이터만으로 만듭니다. 외부 AI·유료 API·남의 글을 쓰지 않습니다.",
        "notice": "참고용 정보입니다. 투자·세무 판단은 전문가 상담이 필요하고, 실제 금액은 각 서비스 화면이 우선입니다.",
        "items": items,
        "opportunities": opportunities,
        "legal": {"banned_words": BANNED, "hits": []},
    }

    # 금칙어는 실제 문구에만 검사한다(금칙어 목록 자체는 제외).
    body_text = json.dumps(payload["items"], ensure_ascii=False) + json.dumps(payload["opportunities"], ensure_ascii=False) + payload["notice"] + payload["how"]
    hits = [w for w in BANNED if w in body_text]
    if hits:
        raise SystemExit(f"[autopilot] 금칙어가 생성문에 들어갔습니다: {hits}")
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
        f"- 오늘의 무인 콘텐츠 {len(content['items'])}건 · 발굴 각도 {len(content['opportunities'])}건",
        "",
        "| 채널 | 코드 | 응답 |",
        "|---|---|---|",
    ]
    for t in payload["targets"]:
        lines.append(f"| {t['name']} | {t['status'] or '-'} | {t['ms']}ms |")
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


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
    content = build_content(rows, fx, blog, tistory)
    ctext = json.dumps(content, ensure_ascii=False, indent=2) + "\n"
    print(f"[autopilot] {payload['summary']['up']}/{payload['summary']['total']} 정상 · "
          f"평균 {payload['summary']['avg_ms']}ms · {payload['generated_at']}")
    print(f"[autopilot] 오늘의 콘텐츠 {len(content['items'])}건 생성 (금칙어 0건 확인)")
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
    seen = {str(x.get("angle", "")) for x in radar["items"]}
    for o in content.get("opportunities", []):
        if o.get("scope") != "GLOBAL":
            continue
        if o["angle"] in seen:
            continue
        seen.add(o["angle"])
        radar["items"].append({
            "at": content["generated_at"], "domain": o["domain"], "angle": o["angle"],
            "first_step": o["first_step"], "why_free": o["why_free"], "where": o["where"],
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
        os.makedirs(os.path.dirname(args.out), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        with open(args.content_out, "w", encoding="utf-8") as f:
            # 글로벌 누적(global_radar)까지 들어간 최신 객체를 그대로 쓴다.
            f.write(json.dumps(content, ensure_ascii=False, indent=2) + "\n")
        print(f"[autopilot] 저장 → {os.path.relpath(args.out, ROOT)}, {os.path.relpath(args.content_out, ROOT)}")
    else:
        print(text[:800])
        print(ctext[:800])
    return 0


if __name__ == "__main__":
    sys.exit(main())
