#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""바이럴 릴스·쇼츠 무인 엔진 — 탐색 → 구조 분석 → 26 후킹 공식 → 점수 게이트 → 주간 기획 → 발행 연결.

2026-12-21 대표 지시 (#56667 · 추가 지시 @doovis_ai 릴스)
  "바이럴 릴스·쇼츠를 AI가 자동으로 찾고, 왜 터졌는지 분석해서, 검증된 후킹 공식과
   사전 점수 게이트를 거쳐 우리 채널 톤으로 대본·주간 기획·자동 발행까지 돌리는 무인 자동화."

무엇을 하나 (전부 0원 · 무키 우선 · 키가 있으면 자동 승격)
  ① 탐색      Google Trends KR RSS · Google News RSS(우리 5분야) · YouTube 인기 차트(토큰 있을 때)
              → `data/viral-reels-trends.json` (제목 복제 0 — 패턴·키워드 통계만 저장)
  ② 구조 분석  발견한 제목을 26개 후킹 공식으로 분류 → 어떤 공식·니치·키워드가 뜨는지 집계
  ③ 대본 생성  100% 자체 작성: `data/viral-reels-topics.json`(우리 사실 항목) × `data/hook-formulas-26.json`
              → 훅(첫 3초) · 약속 · 팩트 3 · 핵심 · CTA · 캡션 · 해시태그 · 고정 댓글
              → FreeHub(독립 무료 AI 허브 · 1순위 · X-Hub-Privacy: public)로 훅·제목·캡션·해시태그·
                사실 문장을 다듬고, 게이트·점수가 떨어지지 않을 때만 채택(실패 시 템플릿 그대로).
  ④ 점수 게이트 첫 3초 흡입력·구체성·호기심 갭·모바일 가독성·행동유도·약속이행·실적적합 + 하드 게이트
              (보안·금칙·TOP50·인사 도입부 0) → 80점 이상만 통과. 미달은 공식 바꿔 재생성, 계속 미달이면 탈락.
  ⑤ 실적 피드백 우리 유튜브 채널 RSS(무키)·YouTube Data API(토큰)·인스타 Graph(토큰)·발행 장부에서
              영상 목록·조회수·반응을 읽어 공식별 가중치·잘 터진 첫 마디·길이·시간대를 학습
              → 다음 영상의 첫 마디·캡션·설명·주간 배치에 자동 반영 (`data/viral-reels-feedback.json`)
              (2026-12-21 개편: 유튜브 4채널 = haebom_studio · happytree_music(음악 통합) ·
               elysian(글로벌 AI 미스터리 숏폼) · maeum — 채널별 지표를 그대로 비교·학습한다)
  ⑥ 주간 기획  7일 × 2슬롯(12:30 유튜브 쇼츠 / 19:00 인스타 릴스) 예약 스케줄 표
              → `data/viral-reels-weekly-plan.json` + `data/viral-reels/weekly-plan-*.md`
  ⑦ 발행 연동  통과 대본을 기존 `data/pending-publish.json` 에 넣어 finalize 의 social_dispatch 가
              실제 유튜브 쇼츠로 제작·업로드(한도·일시중지·보안 게이트 그대로). 인스타 대본·캡션은 준비 완료.
  ⑧ 리프레시   조회수가 낮은 오래된 유튜브 영상의 제목·설명·태그를 터지는 공식으로 A/B 후보 추출
              → `data/viral-reels-refresh.json` · Actions 에서만 YouTube Data API videos.update 반영(하루 1건).

원칙
  · 0원 — 유료 API·구독 0. 키는 환경변수(Secrets)에만 있고 저장소·로그에 값 0건.
  · 남의 영상 복제 0 — 저장하는 것은 키워드·패턴 통계뿐. 대본은 우리 주제 파일에서만 만든다.
  · 개인 생활 상업화 0 · 피클 홍보 0 · 실명/개인정보 0 (security_gate · content_policy · top50 통과).
  · 숫자를 지어내지 않는다 — 개수(가지)·단계는 실제 항목 수와 일치, 금액·효과 주장 0.

사용
    python3 scripts/viral_reels_engine.py --status
    python3 scripts/viral_reels_engine.py --tick                 # 회차용: 할 일만 골라 실행(멱등)
    python3 scripts/viral_reels_engine.py --discover             # 탐색·구조 분석 지금 실행
    python3 scripts/viral_reels_engine.py --feedback             # 실적 읽기·학습 지금 실행
    python3 scripts/viral_reels_engine.py --plan --force         # 주간 기획 강제 재생성
    python3 scripts/viral_reels_engine.py --generate 3           # 지금 대본 3편 생성(게이트 포함)
    python3 scripts/viral_reels_engine.py --score "3가지, 수면 루틴. 마지막이 제일 중요합니다"
    python3 scripts/viral_reels_engine.py --refresh-scan         # 저조회 영상 리프레시 후보 추출
    python3 scripts/viral_reels_engine.py --apply-refresh --live # 후보 1건 실제 반영(Actions 에서만)
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import random
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
if HERE not in sys.path:
    sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
SITE = "https://wewinjps.github.io/nighthawk-command"
TOOLS_URL = SITE + "/live-tools/index.html"
GUMROAD = "https://moneyarchivelab.gumroad.com"
LINKTREE = "https://litt.ly/moneyarchivelab"

FORMULAS_PATH = os.path.join(DATA, "hook-formulas-26.json")
TOPICS_PATH = os.path.join(DATA, "viral-reels-topics.json")
TRENDS_PATH = os.path.join(DATA, "viral-reels-trends.json")
FEEDBACK_PATH = os.path.join(DATA, "viral-reels-feedback.json")
STATS_PATH = os.path.join(DATA, "viral-reels-channel-stats.json")
PLAN_PATH = os.path.join(DATA, "viral-reels-weekly-plan.json")
PLAN_DIR = os.path.join(DATA, "viral-reels")
QUEUE_PATH = os.path.join(DATA, "viral-reels-queue.json")
REFRESH_PATH = os.path.join(DATA, "viral-reels-refresh.json")
STATE_PATH = os.path.join(DATA, "viral-reels-state.json")
PENDING_PATH = os.path.join(DATA, "pending-publish.json")
YT_CHANNELS_PATH = os.path.join(DATA, "youtube-channels.json")
PAUSE_PATH = os.path.join(DATA, "social-upload-pause.json")
YT_OFF_PATH = os.path.join(DATA, "yt4-live.off")

UA = "Mozilla/5.0 (X11; Linux x86_64) nighthawk-viral-reels/1.0 (+https://wewinjps.github.io/nighthawk-command)"

# ── 점수 게이트 기준 ────────────────────────────────────────────────────────────
PASS_SCORE = 80.0
RETRY_SCORE = 62.0
WEIGHTS = {
    "first3": 0.28, "specificity": 0.16, "curiosity": 0.18, "readability": 0.12,
    "cta": 0.10, "promise": 0.08, "feedback": 0.08,
}
OPENER_WORDS = (
    "이제", "아직도", "왜", "진짜", "솔직히", "만약", "하수", "끝까지", "남들은", "아무도",
    "정부지원금", "수면", "집밥", "고정비", "연말정산", "비상금", "산책", "물", "냉장고", "현관",
    "주방", "아침", "환절기", "화면", "매장", "AI", "챗GPT", "챗지피티", "무료",
)
GREETING_RX = re.compile(r"^(안녕하세요|안녕|반갑|오늘은|오늘의|여러분|저는|제가 소개|소개합니다)")
LOSS_RX = re.compile(r"손해|새는|놓칩|날리|큰일|후회|반려|버리|밀립|사라|무너|흔들|축 처|뻑뻑|두통|고민|실수|안 됩니다|하지 마세요")
CONTRAST_RX = re.compile(r"줄 알았는데|사실|반대|의외|아니라|→|vs|달랐|문제였습니다")
SECRET_RX = re.compile(r"아무도|모르는|숨겨진|비밀|나만|남들은 이미")
QUESTION_RX = re.compile(r"\?|까요|일까|맞을까")
VAGUE_WORDS = ("그것", "뭔가", "조금", "여러", "많이", "대충", "아무거나")
CTA_WORDS = ("저장", "두세요", "팔로우", "구독", "댓글", "보내", "해보세요", "확인", "골라", "기억하세요", "적어 보세요")
DIGIT_RX = re.compile(r"\d+\s*(?:가지|개|단계|초|분|시간|일|주|달|개월|원|%)?")

SITE_TAGS = ("#Shorts", "#꿀팁", "#생활정보")


# ── 공통 유틸 ───────────────────────────────────────────────────────────────────
def now_kst() -> datetime:
    return datetime.now(KST)


def iso(dt: datetime | None = None) -> str:
    return (dt or now_kst()).isoformat(timespec="seconds")


def load(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def save(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _hidden(path: str) -> bool:
    return os.path.exists(path)


def clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def _syll(s: str) -> int:
    return len(re.sub(r"[^가-힣A-Za-z0-9]", "", str(s or "")))


def http_get(url: str, timeout: int = 15, headers: dict | None = None) -> str:
    h = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        h.update(headers)
    for i in range(2):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception:  # noqa: BLE001
            if i:
                return ""
            time.sleep(1.2)
    return ""


def http_json(url: str, *, method: str = "GET", headers: dict | None = None,
              body: dict | None = None, timeout: int = 25) -> tuple[int, object]:
    h = {"User-Agent": UA, "Accept": "application/json"}
    if headers:
        h.update(headers)
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        h.setdefault("Content-Type", "application/json; charset=UTF-8")
    try:
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "ignore")
            try:
                return r.status, json.loads(raw)
            except Exception:  # noqa: BLE001
                return r.status, raw[:300]
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read().decode("utf-8", "ignore")[:300]
        except Exception:  # noqa: BLE001
            return exc.code, ""
    except Exception as exc:  # noqa: BLE001
        return 0, f"{type(exc).__name__}: {exc}"


# ── 공식 라이브러리 · 주제 은행 ─────────────────────────────────────────────────
def load_formulas() -> dict:
    doc = load(FORMULAS_PATH, {}) or {}
    fs = [f for f in (doc.get("formulas") or []) if isinstance(f, dict)]
    ids = [f.get("id") for f in fs]
    if len(fs) != 26 or len(set(ids)) != 26:
        raise RuntimeError(f"후킹 공식 라이브러리 손상: {len(fs)}개 / 고유 id {len(set(ids))}개 (26개 필요)")
    for f in fs:
        for k in ("id", "name", "template", "pattern", "requires"):
            if k not in f:
                raise RuntimeError(f"후킹 공식 {f.get('id')} 필수 키 없음: {k}")
    return {"doc": doc, "formulas": fs, "by_id": {f["id"]: f for f in fs},
            "patterns": [(f["id"], re.compile(f["pattern"], re.I)) for f in fs]}


def load_topics() -> dict:
    doc = load(TOPICS_PATH, {}) or {}
    topics = [t for t in (doc.get("topics") or []) if isinstance(t, dict)]
    return {"doc": doc, "topics": topics, "by_id": {t["id"]: t for t in topics},
            "niches": doc.get("niches") or {}}


_NICHE_KW = {
    "gov_support": ["지원금", "지원사업", "보조금", "정책자금", "공고", "소상공인 지원", "신청"],
    "money": ["재테크", "저축", "적금", "가계부", "고정비", "구독료", "절약", "연말정산", "환급", "비상금", "대출", "카드"],
    "ai_tools": ["AI", "챗GPT", "chatgpt", "프롬프트", "무료 도구", "자동화", "인공지능"],
    "life_tips": ["생활", "꿀팁", "정리", "청소", "냉장고", "현관", "살림"],
    "pop_biz": ["매장", "POP", "가격표", "진열", "소상공인", "마케팅", "리뷰", "판매"],
    "health": ["수면", "숙면", "건강", "운동", "스트레칭", "산책", "걷기", "피로", "환절기", "눈", "물"],
    "cooking": ["레시피", "요리", "집밥", "반찬", "식단", "주방", "아침 식사", "장보기"],
    "productivity": ["생산성", "루틴", "시간관리", "집중", "노션", "습관", "할 일"],
}


def niche_of(text: str) -> str:
    hay = str(text or "").lower()
    best, hit = "", 0
    for k, kws in _NICHE_KW.items():
        n = sum(1 for w in kws if w.lower() in hay)
        if n > hit:
            best, hit = k, n
    return best


def classify_formula(text: str, lib: dict | None = None) -> str:
    """제목·훅 한 줄을 26개 공식 중 하나로 분류(패턴 우선, 없으면 신호 점수)."""
    lib = lib or load_formulas()
    t = str(text or "")
    # 뒤쪽(더 구체적인) 공식부터 본다 — '3가지 — 마지막이 진짜입니다' 는 HF01(숫자)보다 HF18(마지막 반전)이다.
    for fid, rx in reversed(lib["patterns"]):
        if rx.search(t):
            return fid
    best, score = "", 0
    for f in lib["formulas"]:
        s = sum(1 for w in (f.get("signals") or []) if w.lower() in t.lower())
        if s > score:
            best, score = f["id"], s
    return best


# ── ① 탐색: 무료 트렌드·바이럴 소스 ─────────────────────────────────────────────
NEWS_QUERIES = [
    ("gov_support", "정부지원금 신청"),
    ("money", "재테크 절약 고정비"),
    ("ai_tools", "AI 무료 도구 활용"),
    ("life_tips", "생활 꿀팁 정리"),
    ("pop_biz", "소상공인 매장 마케팅"),
    ("health", "수면 건강 습관"),
    ("cooking", "집밥 레시피"),
]
YT_POPULAR_CATS = ("26", "27", "28", "22")   # Howto · Education · SciTech · People


def _strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(s or ""))).strip()


def _fetch_google_trends() -> list[dict]:
    raw = http_get("https://trends.google.com/trending/rss?geo=KR", timeout=15)
    if not raw:
        return []
    out = []
    try:
        root = ET.fromstring(raw)
    except Exception:  # noqa: BLE001
        return []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        if not title:
            continue
        traffic = ""
        for ch in it:
            if ch.tag.endswith("approx_traffic"):
                traffic = (ch.text or "").strip()
        out.append({"source": "google_trends_kr", "title": title, "traffic": traffic,
                    "link": (it.findtext("link") or "").strip(),
                    "published": (it.findtext("pubDate") or "").strip()})
    return out[:25]


def _fetch_google_news(niche: str, query: str, limit: int = 8) -> list[dict]:
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(query)
           + "&hl=ko&gl=KR&ceid=KR:ko")
    raw = http_get(url, timeout=15)
    if not raw:
        return []
    out = []
    try:
        root = ET.fromstring(raw)
    except Exception:  # noqa: BLE001
        return []
    for it in list(root.iter("item"))[:limit]:
        title = _strip_tags(it.findtext("title") or "")
        if not title:
            continue
        out.append({"source": f"google_news:{niche}", "title": title, "niche_hint": niche,
                    "link": (it.findtext("link") or "").strip(),
                    "published": (it.findtext("pubDate") or "").strip()})
    return out


def _youtube_access_token() -> tuple[str, str]:
    """유튜브 인기 차트 조회용 토큰. 키가 없으면 ('', 이유) — 차단 아님."""
    try:
        import social_publish as SP
        return SP.youtube_access_token("YOUTUBE_REFRESH_TOKEN")
    except Exception as exc:  # noqa: BLE001
        return "", f"토큰 모듈 불가({type(exc).__name__})"


def _fetch_youtube_popular() -> tuple[list[dict], str]:
    tok, err = _youtube_access_token()
    if not tok:
        return [], err or "키 없음(YOUTUBE_REFRESH_TOKEN)"
    out: list[dict] = []
    for cat in YT_POPULAR_CATS:
        url = ("https://www.googleapis.com/youtube/v3/videos?part=snippet,statistics"
               f"&chart=mostPopular&regionCode=KR&videoCategoryId={cat}&maxResults=10")
        st, body = http_json(url, headers={"Authorization": "Bearer " + tok})
        if st != 200 or not isinstance(body, dict):
            continue
        for v in body.get("items") or []:
            sn = v.get("snippet") or {}
            stt = v.get("statistics") or {}
            title = str(sn.get("title") or "").strip()
            if not title:
                continue
            out.append({"source": f"youtube_popular_kr:{cat}", "title": title,
                        "views": int(stt.get("viewCount") or 0),
                        "channel_title": sn.get("channelTitle") or "",
                        "published": sn.get("publishedAt") or "",
                        "link": "https://www.youtube.com/watch?v=" + str(v.get("id") or "")})
    return out, ("" if out else "YouTube 인기 차트 응답 없음")


def _fallback_trends() -> list[dict]:
    """네트워크·키가 전부 없을 때: 우리 TOP50 레이더·발행 대기열 제목을 재료로 쓴다(복제 아님)."""
    out = []
    t50 = load(os.path.join(DATA, "top50.json"), {}) or {}
    for it in (t50.get("items") or [])[:30]:
        title = str(it.get("title") or "").strip()
        if title:
            out.append({"source": "fallback:top50", "title": title, "traffic": "", "link": ""})
    pend = load(PENDING_PATH, {}) or {}
    for it in (pend.get("items") or [])[:20]:
        title = str(it.get("title") or "").strip()
        if title:
            out.append({"source": "fallback:pending", "title": title, "traffic": "", "link": ""})
    return out


def analyze_structure(items: list[dict], lib: dict, topics_doc: dict, now: datetime) -> dict:
    """발견한 제목들 → 후킹 공식 분포 · 니치별 키워드 · 우리 주제와의 접점 (제목 원문은 저장하지 않는다)."""
    stop = {"그리고", "하지만", "그래서", "이번", "오늘", "내일", "이런", "저런", "것이", "있다", "한다",
            "하는", "위해", "위한", "대한", "때문", "에서", "으로", "라고", "한다", "있는", "없는", "된다",
            "the", "and", "for", "with", "this", "that", "from", "your", "you", "how", "why"}
    fcount: dict[str, int] = {f["id"]: 0 for f in lib["formulas"]}
    niche_count: dict[str, int] = {}
    kw_count: dict[str, int] = {}
    src_count: dict[str, int] = {}
    for it in items:
        title = str(it.get("title") or "")
        if not title:
            continue
        src = str(it.get("source") or "unknown")
        src_count[src.split(":")[0]] = src_count.get(src.split(":")[0], 0) + 1
        fid = classify_formula(title, lib)
        if fid:
            fcount[fid] = fcount.get(fid, 0) + 1
        nc = it.get("niche_hint") or niche_of(title)
        if nc:
            niche_count[nc] = niche_count.get(nc, 0) + 1
        for w in re.findall(r"[가-힣]{2,}|[A-Za-z]{3,}", title):
            lw = w.lower()
            if lw in stop or len(lw) < 2:
                continue
            kw_count[w] = kw_count.get(w, 0) + 1
    total = max(1, sum(fcount.values()))
    patterns = []
    for f in lib["formulas"]:
        c = fcount.get(f["id"], 0)
        patterns.append({"formula_id": f["id"], "name": f["name"], "group": f.get("group", ""),
                         "count": c, "share": round(c / total, 4)})
    patterns.sort(key=lambda x: (-x["count"], x["formula_id"]))
    top_kw = sorted(kw_count.items(), key=lambda kv: (-kv[1], kv[0]))[:30]
    niches = []
    for k, v in sorted(niche_count.items(), key=lambda kv: -kv[1]):
        niches.append({"category": k, "ko": (topics_doc.get("niches") or {}).get(k, {}).get("ko", k),
                       "count": v})
    return {
        "analyzed_at": iso(now), "item_count": len(items), "sources": src_count,
        "patterns": patterns, "hot_formulas": [p for p in patterns if p["count"] > 0][:10],
        "niches": niches, "keywords": [{"k": k, "n": v} for k, v in top_kw],
        "rule": "제목 원문은 저장하지 않는다(남의 영상 복제 금지) — 공식 분포·키워드 통계만 남긴다.",
    }


def discover(offline: bool = False, now: datetime | None = None) -> dict:
    now = now or now_kst()
    lib, tdoc = load_formulas(), load_topics()
    src_status: dict[str, object] = {}
    items: list[dict] = []
    if not offline:
        gt = _fetch_google_trends()
        src_status["google_trends_kr"] = len(gt)
        items += gt
        for niche, q in NEWS_QUERIES:
            rows = _fetch_google_news(niche, q)
            src_status[f"google_news_{niche}"] = len(rows)
            items += rows
        ytp, yt_note = _fetch_youtube_popular()
        src_status["youtube_popular_kr"] = len(ytp) if ytp else yt_note
        items += ytp
    if not items:
        items = _fallback_trends()
        src_status["fallback"] = len(items)
    analysis = analyze_structure(items, lib, tdoc["doc"], now)
    doc = {"schema": 1, "generated_at": iso(now), "offline": bool(offline),
           "source_status": src_status, "total": len(items), "analysis": analysis}
    doc["analysis"]["niche_trends"] = _niche_keyword_map(items)
    save(TRENDS_PATH, doc)
    return doc


def _niche_keyword_map(items: list[dict]) -> list[dict]:
    """발견된 제목에서 우리 니치 키워드와 겹치는 말만 추린다(다음 주제 후보 힌트)."""
    hits: dict[str, dict[str, int]] = {}
    for it in items:
        title = str(it.get("title") or "")
        nc = it.get("niche_hint") or niche_of(title)
        if not nc:
            continue
        for kws in _NICHE_KW.values():
            for k in kws:
                if k.lower() in title.lower():
                    hits.setdefault(nc, {})[k] = hits.get(nc, {}).get(k, 0) + 1
    return [{"category": nc, "keywords": sorted(d.items(), key=lambda kv: -kv[1])[:6]} for nc, d in hits.items()]


# ── ⑤ 실적 피드백: 내 채널 영상·조회수 직접 읽기 ─────────────────────────────────
def _yt_ns(tag: str) -> str:
    return tag.split("}")[-1]


def fetch_youtube_rss(channel_id: str, channel_key: str = "", channel_name: str = "") -> list[dict]:
    """유튜브 채널 RSS(무키·0원) — 최근 영상 제목·설명·공개일·조회수."""
    if not channel_id:
        return []
    raw = http_get("https://www.youtube.com/feeds/videos.xml?channel_id=" + channel_id, timeout=15)
    if not raw:
        return []
    out: list[dict] = []
    try:
        root = ET.fromstring(raw)
    except Exception:  # noqa: BLE001
        return []
    for e in root:
        if _yt_ns(e.tag) != "entry":
            continue
        vid = title = published = desc = views = ""
        for ch in e:
            nm = _yt_ns(ch.tag)
            if nm == "videoId":
                vid = (ch.text or "").strip()
            elif nm == "title":
                title = (ch.text or "").strip()
            elif nm == "published":
                published = (ch.text or "").strip()
            elif nm == "group":
                for g in ch:
                    gnm = _yt_ns(g.tag)
                    if gnm == "description":
                        desc = (g.text or "").strip()
                    elif gnm == "community":
                        for c in g:
                            if _yt_ns(c.tag) == "statistics":
                                views = c.get("views") or ""
        if not vid or not title:
            continue
        out.append({"platform": "youtube", "channel": channel_key, "channel_name": channel_name,
                    "video_id": vid, "title": title, "description": desc[:600],
                    "published_at": published, "views": int(views) if str(views).isdigit() else 0,
                    "likes": None, "comments": None, "duration_sec": None,
                    "url": "https://www.youtube.com/shorts/" + vid, "source": "youtube_rss"})
    return out


def fetch_youtube_api(token_env: str, channel_key: str, channel_name: str = "") -> tuple[list[dict], str]:
    """YouTube Data API — 좋아요·댓글·길이까지 richer (토큰 있을 때만)."""
    try:
        import social_publish as SP
        tok, err = SP.youtube_access_token(token_env)
    except Exception as exc:  # noqa: BLE001
        return [], f"모듈 불가({type(exc).__name__})"
    if not tok:
        return [], err or "키 없음"
    h = {"Authorization": "Bearer " + tok}
    st, body = http_json("https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true", headers=h)
    if st != 200 or not isinstance(body, dict) or not body.get("items"):
        return [], f"channels HTTP {st}"
    uploads = (((body["items"][0].get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads") or "")
    if not uploads:
        return [], "uploads 재생목록 없음"
    st2, pl = http_json("https://www.googleapis.com/youtube/v3/playlistItems?part=contentDetails&maxResults=25"
                        f"&playlistId={uploads}", headers=h)
    if st2 != 200 or not isinstance(pl, dict):
        return [], f"playlistItems HTTP {st2}"
    vids = [((x.get("contentDetails") or {}).get("videoId")) for x in (pl.get("items") or [])]
    vids = [v for v in vids if v]
    if not vids:
        return [], "영상 없음"
    st3, vv = http_json("https://www.googleapis.com/youtube/v3/videos?part=snippet,statistics,contentDetails&id="
                        + ",".join(vids[:25]), headers=h)
    if st3 != 200 or not isinstance(vv, dict):
        return [], f"videos HTTP {st3}"
    out = []
    for v in vv.get("items") or []:
        sn = v.get("snippet") or {}
        stt = v.get("statistics") or {}
        out.append({"platform": "youtube", "channel": channel_key, "channel_name": channel_name,
                    "video_id": v.get("id") or "", "title": sn.get("title") or "",
                    "description": (sn.get("description") or "")[:600],
                    "published_at": sn.get("publishedAt") or "",
                    "views": int(stt.get("viewCount") or 0),
                    "likes": int(stt.get("likeCount") or 0) if str(stt.get("likeCount") or "").isdigit() else None,
                    "comments": int(stt.get("commentCount") or 0) if str(stt.get("commentCount") or "").isdigit() else None,
                    "duration_sec": _iso8601_seconds((v.get("contentDetails") or {}).get("duration") or ""),
                    "tags": sn.get("tags") or [],
                    "url": "https://www.youtube.com/shorts/" + str(v.get("id") or ""),
                    "source": "youtube_api"})
    return out, ""


def _iso8601_seconds(s: str) -> float | None:
    m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?$", str(s or ""))
    if not m:
        return None
    h, mi, se = int(m.group(1) or 0), int(m.group(2) or 0), float(m.group(3) or 0)
    return round(h * 3600 + mi * 60 + se, 1)


def fetch_instagram_graph() -> tuple[list[dict], str]:
    """인스타그램 Graph — 내 릴스 목록·좋아요·댓글·재생/도달 지표(토큰 있을 때만)."""
    tok = os.environ.get("META_ACCESS_TOKEN") or os.environ.get("IG_ACCESS_TOKEN") or ""
    ig = os.environ.get("IG_USER_ID") or os.environ.get("INSTAGRAM_USER_ID") or ""
    if not (tok and ig):
        return [], "키 없음(META_ACCESS_TOKEN·IG_USER_ID)"
    graph = "https://graph.facebook.com/v21.0"
    fields = "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count"
    st, body = http_json(f"{graph}/{ig}/media?fields={fields}&limit=25&access_token={urllib.parse.quote(tok)}")
    if st != 200 or not isinstance(body, dict):
        return [], f"media HTTP {st}"
    out = []
    for m in body.get("data") or []:
        row = {"platform": "instagram", "channel": "instagram", "channel_name": "Instagram",
               "video_id": str(m.get("id") or ""), "title": (str(m.get("caption") or "").splitlines() or [""])[0][:120],
               "description": str(m.get("caption") or "")[:600], "published_at": m.get("timestamp") or "",
               "views": None, "likes": m.get("like_count"), "comments": m.get("comments_count"),
               "duration_sec": None, "url": m.get("permalink") or "", "source": "instagram_graph",
               "media_product_type": m.get("media_product_type") or m.get("media_type") or ""}
        if row["media_product_type"] == "REELS" and len(out) < 8:
            st2, ins = http_json(f"{graph}/{m.get('id')}/insights?metric=plays,reach,saved,shares"
                                 f"&access_token={urllib.parse.quote(tok)}")
            if st2 == 200 and isinstance(ins, dict):
                for d in ins.get("data") or []:
                    val = ((d.get("values") or [{}])[0]).get("value")
                    if d.get("name") == "plays" and isinstance(val, int):
                        row["views"] = val
                    elif d.get("name") == "reach" and isinstance(val, int):
                        row["reach"] = val
                    elif d.get("name") == "saved" and isinstance(val, int):
                        row["saves"] = val
                    elif d.get("name") == "shares" and isinstance(val, int):
                        row["shares"] = val
        out.append(row)
    return out, ""


def ledger_rows() -> list[dict]:
    """키가 없어도 쌓여 있는 우리 발행 장부(유튜브 4채널·SNS·인스타 릴스)를 실적 재료로 읽는다."""
    rows: list[dict] = []
    yt = load(os.path.join(DATA, "yt-channels-publish.json"), {}) or {}
    for it in (yt.get("items") or [])[-80:]:
        if not isinstance(it, dict) or not it.get("ok"):
            continue
        rows.append({"platform": "youtube", "channel": it.get("channel") or "", "channel_name": "",
                     "video_id": it.get("video_id") or "", "title": it.get("title") or "",
                     "description": "", "published_at": it.get("at") or "", "views": None,
                     "likes": None, "comments": None, "duration_sec": it.get("seconds"),
                     "url": it.get("url") or "", "source": "ledger:yt4"})
    sp = load(os.path.join(DATA, "social-publish.json"), {}) or {}
    for it in (sp.get("items") or [])[-80:]:
        if not isinstance(it, dict) or not it.get("ok") or it.get("channel") != "youtube":
            continue
        vid = ""
        m = re.search(r"(?:youtu\.be/|v=)([A-Za-z0-9_-]{6,})", str(it.get("url") or ""))
        if m:
            vid = m.group(1)
        if any(r.get("video_id") == vid and vid for r in rows):
            continue
        rows.append({"platform": "youtube", "channel": "youtube", "channel_name": "",
                     "video_id": vid, "title": it.get("title") or "", "description": "",
                     "published_at": it.get("at") or "", "views": None, "likes": None, "comments": None,
                     "duration_sec": None, "url": it.get("url") or "", "source": "ledger:social"})
    ig = load(os.path.join(DATA, "ig-reels-queue.json"), {}) or {}
    for it in (ig.get("items") or [])[-40:]:
        if not isinstance(it, dict):
            continue
        rows.append({"platform": "instagram", "channel": "instagram", "channel_name": "Instagram",
                     "video_id": "", "title": it.get("caption") or it.get("product") or "",
                     "description": "", "published_at": it.get("publish_at") or it.get("created_at") or "",
                     "views": None, "likes": None, "comments": None, "duration_sec": None,
                     "url": it.get("url") or "", "source": "ledger:ig_reels"})
    return rows


def _hook_of_title(title: str) -> str:
    t = str(title or "").strip()
    t = re.split(r"\s*[|｜]\s*|\s+[—–]\s+|\s+-\s+", t)[0].strip()
    return t[:60] or str(title or "")[:60]


def _parse_dt(s: str) -> datetime | None:
    try:
        t = str(s or "").strip().replace("Z", "+00:00")
        if not t:
            return None
        if len(t) == 10:
            t += "T00:00:00+00:00"
        d = datetime.fromisoformat(t)
        return d.astimezone(KST) if d.tzinfo else d.replace(tzinfo=KST)
    except Exception:  # noqa: BLE001
        return None


def analyze_feedback(rows: list[dict], lib: dict, now: datetime) -> dict:
    """조회수·반응을 공식/길이/시간대/키워드별로 학습 → 다음 영상 첫 마디·캡션·배치에 반영할 가중치."""
    view_rows = []
    for r in rows:
        v = r.get("views")
        if r.get("platform") == "youtube" and isinstance(v, (int, float)) and v >= 0:
            view_rows.append(dict(r))
    by_ch: dict[str, list[float]] = {}
    for r in view_rows:
        by_ch.setdefault(str(r.get("channel") or ""), []).append(float(r["views"]))
    medians = {k: (statistics.median(v) if v else 0.0) for k, v in by_ch.items()}
    for r in view_rows:
        med = medians.get(str(r.get("channel") or ""), 0.0)
        if med > 0:
            # 채널 중앙값 대비 '배수'를 로그로 눌러 한 편의 폭발이 가중치를 독점하지 않게 한다(0~4배).
            r["norm"] = round(clamp(1.0 + math.log2((float(r["views"]) + 1.0) / (med + 1.0)), 0.0, 4.0), 3)
        else:
            r["norm"] = 1.0 if r["views"] > 0 else 0.0
        r["formula_id"] = classify_formula(r.get("title") or "", lib) or "UNCLASSIFIED"
        r["hook"] = _hook_of_title(r.get("title") or "")
        r["category"] = niche_of(f"{r.get('title') or ''} {r.get('description') or ''[:200]}")
        r["hour"] = (_parse_dt(r.get("published_at") or "") or now).hour

    fstat: dict[str, dict] = {}
    for r in view_rows:
        fid = r["formula_id"]
        s = fstat.setdefault(fid, {"n": 0, "views": [], "norms": [], "wins": 0})
        s["n"] += 1
        s["views"].append(float(r["views"]))
        s["norms"].append(float(r["norm"]))
        if r["norm"] >= 1.3:
            s["wins"] += 1
    formula_stats, weights = [], {}
    for f in lib["formulas"]:
        fid = f["id"]
        s = fstat.get(fid)
        if not s:
            weights[fid] = 1.0
            continue
        avg_norm = sum(s["norms"]) / max(1, len(s["norms"]))
        win_rate = s["wins"] / max(1, s["n"])
        w = round(clamp(1.0 + 0.12 * (avg_norm - 1.0) + 0.25 * (win_rate - 0.35), 0.80, 1.25), 3)
        weights[fid] = w
        formula_stats.append({"formula_id": fid, "name": f["name"], "n": s["n"],
                              "avg_views": round(sum(s["views"]) / len(s["views"]), 1),
                              "avg_norm": round(avg_norm, 3), "win_rate": round(win_rate, 3), "weight": w})
    formula_stats.sort(key=lambda x: (-x["avg_norm"], -x["n"]))

    # 길이 구간
    buckets: dict[str, list[float]] = {}
    for r in view_rows:
        dur = r.get("duration_sec")
        if dur is None:
            continue
        b = "<=20s" if dur <= 20 else "21-40s" if dur <= 40 else "41-60s" if dur <= 60 else ">60s"
        buckets.setdefault(b, []).append(float(r["norm"]))
    length_stats = [{"bucket": b, "n": len(v), "avg_norm": round(sum(v) / len(v), 3)}
                    for b, v in sorted(buckets.items())]
    length_stats.sort(key=lambda x: -x["avg_norm"])
    best_length = length_stats[0]["bucket"] if length_stats else "21-40s"

    # 시간대
    hours: dict[int, list[float]] = {}
    for r in view_rows:
        hours.setdefault(int(r["hour"]), []).append(float(r["norm"]))
    hour_stats = [{"hour": h, "n": len(v), "avg_norm": round(sum(v) / len(v), 3)}
                  for h, v in hours.items() if len(v) >= 1]
    hour_stats.sort(key=lambda x: -x["avg_norm"])
    best_hours = [h["hour"] for h in hour_stats[:3]]

    # 주제 카테고리
    cats: dict[str, list[float]] = {}
    for r in view_rows:
        if r.get("category"):
            cats.setdefault(r["category"], []).append(float(r["norm"]))
    category_stats = [{"category": c, "n": len(v), "avg_norm": round(sum(v) / len(v), 3)}
                      for c, v in cats.items()]
    category_stats.sort(key=lambda x: -x["avg_norm"])

    # 잘 터진 우리 영상 첫 마디(상위 5)
    top = sorted(view_rows, key=lambda r: (-float(r.get("norm") or 0), -float(r.get("views") or 0)))[:5]
    top_hooks = [{"video_id": r.get("video_id"), "channel": r.get("channel"), "title": r.get("title"),
                  "hook": r.get("hook"), "views": r.get("views"), "norm": r.get("norm"),
                  "formula_id": r.get("formula_id"), "url": r.get("url"), "published_at": r.get("published_at")}
                 for r in top if r.get("views")]

    recs = []
    if formula_stats:
        best_f = formula_stats[0]
        recs.append(f"우리 채널에서 '{best_f['name']}'(HF 최상위) 공식이 평균 {best_f['avg_norm']}배 — 다음 기획 가중치 상향")
    if length_stats:
        recs.append(f"잘 나온 길이 구간은 {best_length} — 대본 길이를 이 구간에 맞춘다")
    if best_hours:
        recs.append("잘 나온 게시 시간대(KST): " + ", ".join(f"{h}시" for h in best_hours))
    if top_hooks:
        recs.append("상위 첫 마디: " + " / ".join(str(h["hook"])[:28] for h in top_hooks[:3]))
    if not view_rows:
        recs.append("조회수 있는 실적 표본이 아직 없다 — 공식 가중치는 기본값 1.0, 장부 제목만 학습에 사용")

    return {
        "schema": 1, "generated_at": iso(now),
        "channels": {k: {"median_views": round(v, 1), "sample": len(by_ch[k])} for k, v in medians.items()},
        "rows_with_views": len(view_rows), "rows_total": len(rows),
        "formula_weights": weights, "formula_stats": formula_stats,
        "length_stats": length_stats, "best_length": best_length,
        "hour_stats": hour_stats, "best_hours": best_hours,
        "category_stats": category_stats, "top_hooks": top_hooks, "recommendations": recs,
        "rule": "우리 채널 영상의 실제 조회수·반응만 학습한다. 남의 영상 지표는 가져오지 않는다.",
    }


def collect_feedback(offline: bool = False, now: datetime | None = None) -> dict:
    now = now or now_kst()
    lib = load_formulas()
    rows: list[dict] = []
    src_status: dict[str, object] = {}
    if not offline:
        cfg = load(YT_CHANNELS_PATH, {}) or {}
        for key, ch in (cfg.get("channels") or {}).items():
            if not isinstance(ch, dict) or ch.get("enabled") is False:
                continue
            cid = ch.get("channel_id") or ""
            rss = fetch_youtube_rss(cid, key, ch.get("name") or key)
            src_status[f"youtube_rss:{key}"] = len(rss)
            api_rows, api_note = fetch_youtube_api(ch.get("token_env") or "YOUTUBE_REFRESH_TOKEN", key,
                                                   ch.get("name") or key)
            src_status[f"youtube_api:{key}"] = len(api_rows) if api_rows else api_note
            base = api_rows or rss
            # API 에 없는 영상은 RSS 로 보완(제목·조회수)
            seen = {r["video_id"] for r in base}
            base += [r for r in rss if r["video_id"] not in seen]
            rows += base
        ig_rows, ig_note = fetch_instagram_graph()
        src_status["instagram_graph"] = len(ig_rows) if ig_rows else ig_note
        rows += ig_rows
    else:
        src_status["offline"] = "건너뜀"
    led = ledger_rows()
    src_status["ledger"] = len(led)
    seen = {(r.get("platform"), r.get("video_id") or r.get("url") or r.get("title")) for r in rows}
    for r in led:
        k = (r.get("platform"), r.get("video_id") or r.get("url") or r.get("title"))
        if k not in seen:
            rows.append(r)
    stats_doc = {"schema": 1, "updated_at": iso(now), "source_status": src_status, "rows": rows[-200:]}
    save(STATS_PATH, stats_doc)
    fb = analyze_feedback(rows, lib, now)
    fb["source_status"] = src_status
    save(FEEDBACK_PATH, fb)
    return fb


def formula_weights(fb: dict | None = None) -> dict[str, float]:
    fb = fb if isinstance(fb, dict) else (load(FEEDBACK_PATH, {}) or {})
    w = fb.get("formula_weights") or {}
    return {k: float(v) for k, v in w.items() if isinstance(v, (int, float))}


# ── ③ 대본 생성 (100% 자체 작성) ─────────────────────────────────────────────────
DEFAULT_SLOTS = {
    "time": "10분", "period": "한 달", "result": "{target}", "wrong": "{target} 대충 하기",
    "loss": "효과를 못 봅니다", "old_action": "{target} 옛날 방식", "twist": "순서가 반대였습니다",
    "pain": "헛수고", "job": "현직 전문가", "cost": "돈 0원", "before": "{target} 전",
    "after": "{target} 후", "event": "오늘 바로 필요해진다면", "common": "어렵다고",
    "mistake": "그냥 넘겼습니다",
}
CTA_SUFFIXES = [
    "필요할 때 다시 볼 수 있게 저장해 두세요.",
    "다음에 찾기 쉽게 저장해 두세요.",
]
PROMISE_VARIANTS = [
    "{n}가지, 순서대로 바로 갑니다.",
    "방금 말한 {n}가지, 하나씩 짚어드릴게요.",
    "{n}가지, 지금 바로 보여드립니다.",
]


class _SafeDict(dict):
    def __missing__(self, key):  # noqa: D401
        return "{" + key + "}"


def build_slots(topic: dict) -> dict:
    sl = dict(DEFAULT_SLOTS)
    sl.update({k: v for k, v in (topic.get("slots") or {}).items() if isinstance(v, str)})
    sl["target"] = topic.get("target") or topic.get("title") or ""
    sl["n"] = str(len(topic.get("facts") or []))
    if topic.get("tool"):
        sl["tool"] = topic["tool"]
        sl["ai"] = topic.get("ai") or topic["tool"]
        sl["request"] = topic.get("request") or "정리해달라고"
    for k in list(sl):
        if isinstance(sl[k], str) and "{target}" in sl[k]:
            sl[k] = sl[k].replace("{target}", sl["target"])
    return sl


def formula_fits(topic: dict, formula: dict, slots: dict) -> bool:
    need = list(formula.get("requires") or [])
    flags = list(formula.get("flags") or [])
    for k in need:
        if not str(slots.get(k) or "").strip():
            return False
    if "tool" in flags and not topic.get("tool"):
        return False
    if "money" in flags and not (topic.get("money_angle") or (topic.get("slots") or {}).get("money")):
        return False
    cat = topic.get("category") or ""
    bf = formula.get("best_for") or []
    if bf and cat and cat not in bf:
        return False
    return True


def _fill(template: str, slots: dict) -> str:
    out = template.format_map(_SafeDict(slots))
    out = re.sub(r"\s+", " ", out).strip()
    return out


def _hashtags(topic: dict, extra: list[str] | None = None) -> list[str]:
    tags = list(topic.get("hashtags") or [])
    for t in (extra or []) + list(SITE_TAGS):
        if t not in tags:
            tags.append(t)
    return tags[:8]


def generate_script(topic: dict, formula: dict, slot: dict, variant: int = 0) -> dict:
    """우리 주제 사실 항목 × 공식 → 100% 새 대본. [variant] 로 표현만 바꿔 재생성한다."""
    slots = build_slots(topic)
    if variant % 2 == 1 and formula.get("alt_templates"):
        tmpls = list(formula["alt_templates"])
    else:
        tmpls = [formula["template"]]
    hook = _fill(tmpls[(variant // 2) % len(tmpls)], slots)
    facts = list(topic.get("facts") or [])
    heads = list(topic.get("headlines") or [f[:14] for f in facts])
    while len(heads) < len(facts):
        heads.append(f"핵심 {len(heads) + 1}")
    n = len(facts)
    promise = _fill(PROMISE_VARIANTS[variant % len(PROMISE_VARIANTS)], slots)
    base_cta = str(topic.get("cta") or "오늘 하나만 골라 해보세요.").strip()
    suffix = CTA_SUFFIXES[variant % len(CTA_SUFFIXES)]
    cta_line = f"{base_cta} {suffix}"
    twist = str(slots.get("twist", "")).strip().rstrip(".")
    why_line = f"핵심은 안내한 순서를 지키는 것입니다. {twist}." if twist else "핵심은 안내한 순서를 지키는 것입니다."
    why_head = "핵심은 순서"

    beats = [{"sec": 0.0, "dur": 3.0, "kicker": "HOOK", "head": hook, "line": hook},
             {"sec": 3.0, "dur": 4.0, "kicker": "약속", "head": f"{n}가지, 순서대로", "line": promise}]
    t = 7.0
    for i, fact in enumerate(facts):
        beats.append({"sec": t, "dur": 5.0, "kicker": f"{i + 1} / {n}", "head": heads[i], "line": fact})
        t += 5.0
    beats.append({"sec": t, "dur": 4.0, "kicker": "핵심", "head": why_head, "line": why_line})
    beats.append({"sec": t + 4.0, "dur": 4.0, "kicker": "마무리", "head": "저장해두고 하나씩", "line": cta_line})
    duration = round(t + 8.0, 1)

    tags = _hashtags(topic)
    caption = " ".join([
        hook,
        " / ".join(f"{i + 1}. {heads[i]}" for i in range(n)),
        topic.get("cta") or cta_line,
        " ".join(tags),
    ])
    caption = re.sub(r"\s+", " ", caption).strip()[:900]
    desc_yt = "\n".join([
        hook, "",
        *[f"{i + 1}. {facts[i]}" for i in range(n)], "",
        topic.get("cta") or cta_line,
        "더 자세한 정리는 고정 댓글에 있어요.",
        f"무료 계산기·자료: {TOOLS_URL}",
        f"{GUMROAD} · {LINKTREE}", "",
        " ".join(tags),
    ])
    title_yt = f"{hook} #Shorts"
    pinned = f"{hook} — 자세한 정리와 무료 도구는 고정 댓글에 있어요. {TOOLS_URL}"
    sid = f"vr-{slot.get('date', '')}-{str(slot.get('time', '')).replace(':', '')}-{topic['id']}-{formula['id']}-v{variant}"
    full_text = "\n".join([hook, promise, *facts, why_line, cta_line, caption, desc_yt, pinned])
    return {
        "schema": 1, "id": sid, "slot_id": slot.get("slot_id") or "",
        "created_at": iso(), "brand": topic.get("brand") or "", "platform": slot.get("platform") or "youtube_shorts",
        "category": topic.get("category") or "", "theme": topic.get("theme") or "",
        "topic_id": topic["id"], "topic_title": topic.get("title") or "",
        "formula_id": formula["id"], "formula_name": formula["name"], "formula_group": formula.get("group") or "",
        "variant": variant, "hook": hook, "promise": promise, "beats": beats, "duration_sec": duration,
        "facts": facts, "cta": cta_line, "caption": caption, "caption_oneline": caption,
        "title_yt": title_yt, "desc_yt": desc_yt, "hashtags": tags, "pinned_comment": pinned,
        "keywords": list(topic.get("keywords") or []), "full_text": full_text,
        "scheduled_at": slot.get("scheduled_at") or "",
        "originality": {"copied": False, "source": "100% 자체 작성(우리 주제 사실 항목 × 자체 후킹 공식)",
                        "topic_file": "data/viral-reels-topics.json", "formula_file": "data/hook-formulas-26.json"},
    }


# ── ③-b FreeHub 바이럴 공장 연결 — 대본·후킹·제목·캡션·해시태그 1순위 (2026-12-21 #56917) ──
#   유튜브·릴스·쇼츠·SNS 는 전부 공개 콘텐츠 → 허브에 X-Hub-Privacy: public 으로 보낸다.
#   템플릿 대본이 먼저 게이트를 통과하면, 허브가 표현만 다듬고 — 보안·정책·TOP50·금칙·길이 게이트를
#   다시 통과하고 점수가 떨어지지 않을 때만 교체한다. 비설정·실패·게이트 미달이면 템플릿 그대로.
FACTORY_ROLE = "youtube-sns-viral-factory"

REFINE_SYSTEM = """너는 한국어 유튜브 쇼츠·인스타 릴스 바이럴 대본 편집자다.
주어진 사실 항목만 쓴다 — 없는 숫자·효과·경험을 지어내지 않는다.
인사말(안녕하세요·오늘은·여러분)로 시작하지 않는다. 금칙 표현(수익 보장·100% 보장·최고)을 쓰지 않는다.
출력은 JSON 하나:
{"hook": "첫 3초 후킹 한 줄(24자 안팎, 40자 이내 — 주어진 공식의 패턴과 틀을 살린다)",
 "title": "유튜브 제목(95자 이내, #Shorts 금지)",
 "caption": "캡션 2~3문장 — 첫 문장은 hook 으로 시작",
 "hashtags": ["#해시태그", "5~8개, #Shorts 포함"],
 "lines": ["사실 항목 1을 말하는 1문장", "..."]}"""


def free_hub_llm_enabled() -> bool:
    """FreeHub 로 대본을 다듬어도 되는가 — VIRAL_REELS_FREEHUB=0 이면 끔(오프라인 시험)."""
    if str(os.environ.get("VIRAL_REELS_FREEHUB", "1")).strip() == "0":
        return False
    try:
        import free_hub_client as FH
        return FH.enabled()
    except Exception:                                     # noqa: BLE001
        return False


def _free_hub_refine_prompt(topic: dict, formula: dict, script: dict) -> str:
    facts = list(topic.get("facts") or [])
    return (
        f"주제: {topic.get('title') or ''}\n분야: {topic.get('category') or ''}\n"
        f"후킹 공식: {formula.get('name')} — 패턴 {formula.get('pattern')} · 틀 {formula.get('template')}\n"
        f"기존 훅(틀을 지켜 더 세게 다듬어라): {script.get('hook')}\n"
        f"기존 제목: {script.get('title_yt')}\n기존 캡션: {script.get('caption')}\n"
        f"기존 해시태그: {' '.join(script.get('hashtags') or [])}\n"
        f"사실 항목 {len(facts)}개:\n" + "\n".join(f"{i + 1}. {f}" for i, f in enumerate(facts)) + "\n\n"
        "위 주제의 바이럴 쇼츠 대본 JSON 을 출력해라. lines 는 사실 항목과 같은 개수·같은 순서다."
    )


def _clean_tags(raw, base: list[str] | None = None, limit: int = 8) -> list[str]:
    out: list[str] = []
    for t in list(raw or []) + list(base or []):
        s = re.sub(r"\s+", "", str(t or "")).strip()
        if not s:
            continue
        if not s.startswith("#"):
            s = "#" + s
        if len(s) < 2 or s.lower() in {x.lower() for x in out}:
            continue
        out.append(s)
    if not any(x.lower() == "#shorts" for x in out) and len(out) < limit:
        out.append("#Shorts")
    return out[:limit]


def free_hub_refine_script(script: dict, topic: dict, formula: dict, *, weights: dict | None = None,
                           best_len: str = "", timeout: int = 30) -> dict:
    """FreeHub 1순위로 훅·제목·캡션·해시태그·사실 문장을 다듬는다.

    반환: {used, script, reason, routed_via}. 게이트 미달·점수 하락·오류면 원본 script 그대로(폴백).
    """
    if not free_hub_llm_enabled():
        return {"used": False, "script": script, "reason": "freehub_off"}
    try:
        import free_hub_client as FH
    except Exception:                                     # noqa: BLE001
        return {"used": False, "script": script, "reason": "client_missing"}
    r = FH.chat_json(_free_hub_refine_prompt(topic, formula, script), system=REFINE_SYSTEM,
                     max_tokens=900, temperature=0.6, timeout=timeout)
    routed = str(r.get("routed_via") or "")
    if not r.get("ok"):
        return {"used": False, "script": script, "reason": "hub_error:" + str(r.get("error") or "")[:60],
                "routed_via": routed}
    d = r.get("data") or {}
    hook = re.sub(r"\s+", " ", str(d.get("hook") or "")).strip().strip('\"')
    title = re.sub(r"\s+", " ", str(d.get("title") or "")).strip().strip('\"')
    caption = str(d.get("caption") or "").strip().strip('\"')
    if not hook or _syll(hook) > 40 or not caption:
        return {"used": False, "script": script, "reason": "hub_bad_fields", "routed_via": routed}

    cand = copy.deepcopy(script)
    cand["hook"] = hook
    beats = cand.get("beats") or []
    if beats:
        beats[0]["line"] = hook
        beats[0]["head"] = hook
    facts = list(cand.get("facts") or [])
    lines = d.get("lines")
    if isinstance(lines, list) and len(lines) == len(facts):
        new_facts = [re.sub(r"\s+", " ", str(x)).strip() for x in lines]
        if all(len(x) >= 6 for x in new_facts):
            for i, nf in enumerate(new_facts):
                facts[i] = nf
                if len(beats) > 2 + i:
                    beats[2 + i]["line"] = nf
            cand["facts"] = facts

    tags = _clean_tags(d.get("hashtags"), script.get("hashtags") or [])
    cand["hashtags"] = tags
    base_title = (title or hook).strip()
    cand["title_yt"] = (base_title if "#shorts" in base_title.lower()
                        else (base_title[:84].rstrip() + " #Shorts"))[:95]
    cap_core = re.sub(r"\s+", " ", caption).strip()
    if not cap_core.startswith(hook):
        cap_core = f"{hook} {cap_core}".strip()
    cand["caption"] = (cap_core + " " + " ".join(tags)).strip()[:900]
    cand["caption_oneline"] = cand["caption"]
    cta_line = str(cand.get("cta") or (beats[-1].get("line") if beats else ""))
    why_line = str(beats[-2].get("line") if len(beats) >= 2 else "")
    cand["desc_yt"] = "\n".join([
        hook, "", *[f"{i + 1}. {facts[i]}" for i in range(len(facts))], "",
        str(topic.get("cta") or cta_line), "더 자세한 정리는 고정 댓글에 있어요.",
        f"무료 계산기·자료: {TOOLS_URL}", f"{GUMROAD} · {LINKTREE}", "", " ".join(tags),
    ])
    cand["pinned_comment"] = f"{hook} — 자세한 정리와 무료 도구는 고정 댓글에 있어요. {TOOLS_URL}"
    cand["full_text"] = "\n".join([hook, str(cand.get("promise") or ""), *facts, why_line, cta_line,
                                    cand["caption"], cand["desc_yt"], cand["pinned_comment"]])

    base_gate = score_script(script, formula, weights or {}, best_len)
    new_gate = score_script(cand, formula, weights or {}, best_len)
    if (not new_gate["hard_ok"]) or new_gate["total"] < max(base_gate["total"], PASS_SCORE):
        return {"used": False, "script": script, "reason": "gate_rejected", "routed_via": routed,
                "score": new_gate["total"], "base_score": base_gate["total"]}
    cand["llm"] = {"engine": "freehub", "via": FACTORY_ROLE, "routed_via": routed,
                   "model": FH.routed_label(r) or "freehub:auto",
                   "score_before": base_gate["total"], "score_after": new_gate["total"]}
    return {"used": True, "script": cand, "routed_via": routed, "score": new_gate["total"]}


# ── ④ 후킹 점수 게이트 ──────────────────────────────────────────────────────────
def _hard_gates(script: dict) -> tuple[bool, list[str]]:
    """통과/탈락 하드 게이트 — 하나라도 걸리면 점수와 무관하게 탈락."""
    reasons: list[str] = []
    text = script.get("full_text") or ""
    try:
        import security_gate as SG
        sec = SG.scan(text)
        if not sec.get("ok"):
            reasons += ["보안: " + str(f.get("kind")) for f in (sec.get("findings") or [])[:3]]
    except Exception as exc:  # noqa: BLE001
        reasons.append(f"보안 게이트 오류({type(exc).__name__})")
    try:
        import content_policy as CP
        ok, why = CP.promo_block(text)
        if not ok:
            reasons.append("정책: " + why)
    except Exception:  # noqa: BLE001
        pass
    try:
        import autopilot_sync as A
        hits = [w for w in (getattr(A, "BANNED", []) or []) if w and w in text]
        if hits:
            reasons.append("금칙 표현: " + ", ".join(hits[:3]))
    except Exception:  # noqa: BLE001
        pass
    try:
        import top50 as T50
        ok, why = T50.allowed(f"{script.get('hook', '')} {script.get('caption', '')} "
                              f"{' '.join(script.get('keywords') or [])} {script.get('full_text', '')[:600]}")
        if not ok:
            reasons.append("TOP50: " + why)
    except Exception:  # noqa: BLE001
        pass
    if _syll(script.get("hook") or "") > 40:
        reasons.append("훅이 너무 김(40자 초과) — 첫 3초에 안 읽힘")
    if len(script.get("title_yt") or "") > 95:
        reasons.append("유튜브 제목 95자 초과")
    return (not reasons), reasons


def score_script(script: dict, formula: dict, weights: dict[str, float] | None = None,
                 best_length: str = "") -> dict:
    """사전 점수 게이트 — 발행 전에 후킹을 채점한다(100점 만점 · 80점 이상 통과)."""
    hook = script.get("hook") or ""
    weights = weights or {}
    crit: list[dict] = []

    # 1) 첫 3초 흡입력
    pts, why = 35.0, []
    if re.search(formula.get("pattern") or r"(?!)", hook, re.I):
        pts += 20; why.append("공식 패턴 일치")
    if any(hook.startswith(w) for w in OPENER_WORDS):
        pts += 10; why.append("첫 단어 강함")
    hlen = _syll(hook)
    if hlen <= 20:
        pts += 15; why.append("3초 안에 읽는 길이")
    elif hlen <= 26:
        pts += 10
    elif hlen <= 32:
        pts += 4
    if DIGIT_RX.search(hook):
        pts += 8; why.append("숫자·개수")
    if any(w in hook for w in ("마지막", "진짜", "아무도", "아직도", "이제", "왜")):
        pts += 7
    if GREETING_RX.search(hook):
        pts -= 45; why.append("인사·도입부로 시작(감점)")
    crit.append({"key": "first3", "label": "첫 3초 흡입력", "score": round(clamp(pts), 1),
                 "weight": WEIGHTS["first3"], "why": ", ".join(why) or "신호 약함"})

    # 2) 구체성
    pts, why = 30.0, []
    if any(w in hook for w in _NICHE_KW.get(str(script.get("category") or ""), [])) or \
            any(w in hook for w in (script.get("topic_title") or "").split()):
        pts += 25; why.append("주제 명사")
    if DIGIT_RX.search(hook):
        pts += 18; why.append("숫자·개수")
    if re.search(r"\d+\s*(?:분|초|시간|일|주|달|원)", hook):
        pts += 12; why.append("시간·비용")
    if any(w in hook for w in ("이 기능", "방법", "순서", "체크", "실수", "공고", "루틴", "레시피", "습관")):
        pts += 15; why.append("행동이 보임")
    vague = sum(1 for w in VAGUE_WORDS if w in hook)
    if vague:
        pts -= 12 * vague; why.append("모호한 말(감점)")
    crit.append({"key": "specificity", "label": "구체성", "score": round(clamp(pts), 1),
                 "weight": WEIGHTS["specificity"], "why": ", ".join(why) or "구체어 부족"})

    # 3) 호기심 갭
    pts, why = 25.0, []
    if QUESTION_RX.search(hook):
        pts += 22; why.append("질문")
    if "…" in hook or "..." in hook:
        pts += 15; why.append("말줄임")
    if LOSS_RX.search(hook):
        pts += 22; why.append("손실·경고")
    if CONTRAST_RX.search(hook):
        pts += 20; why.append("반전·대비")
    if SECRET_RX.search(hook):
        pts += 20; why.append("비밀·뒤처짐")
    if any(w in hook for w in ("마지막", "끝까지", "진짜", "제일 중요")):
        pts += 20; why.append("결말 기대")
    if any(w in hook for w in (formula.get("signals") or [])):
        pts += 10; why.append("공식 신호")
    if "→" in hook:
        pts += 10
    crit.append({"key": "curiosity", "label": "호기심 갭", "score": round(clamp(pts), 1),
                 "weight": WEIGHTS["curiosity"], "why": ", ".join(why) or "궁금증 장치 약함"})

    # 4) 모바일 가독성 (화면 상단 첫 자막 2줄 이내)
    words = hook.split()
    line1, line2 = "", ""
    for w in words:
        trial = (line1 + " " + w).strip()
        if _syll(trial) <= 16 and not line2:
            line1 = trial
        else:
            line2 = (line2 + " " + w).strip()
    lines = [ln for ln in (line1, line2) if ln]
    longest = max([_syll(ln) for ln in lines] or [99])
    if len(lines) <= 2 and longest <= 16:
        pts, why = 100.0, ["2줄 이내 · 짧은 줄"]
    elif len(lines) <= 2 and longest <= 20:
        pts, why = 82.0, ["2줄 · 줄 길이 보통"]
    elif len(lines) <= 3 and longest <= 22:
        pts, why = 62.0, ["줄이 김"]
    else:
        pts, why = 35.0, ["자막이 길어 첫 화면에서 안 읽힘"]
    if hlen > 28:
        pts = min(pts, 58.0); why.append(f"전체 {hlen}자 — 3초에 읽기 김")
    elif hlen > 24:
        pts = min(pts, 80.0); why.append(f"전체 {hlen}자")
    if re.search(r"[ㅋㅎ]{2,}|!{2,}", hook):
        pts -= 15; why.append("과한 자모·느낌표(감점)")
    crit.append({"key": "readability", "label": "모바일 가독성", "score": round(clamp(pts), 1),
                 "weight": WEIGHTS["readability"], "why": ", ".join(why)})

    # 5) 행동 유도
    cta_text = " ".join([str(b.get("line") or "") for b in (script.get("beats") or [])[-2:]] + [str(script.get("cta") or "")])
    hits = sum(1 for w in CTA_WORDS if w in cta_text)
    pts = 100.0 if hits >= 2 else 70.0 if hits == 1 else 30.0
    crit.append({"key": "cta", "label": "행동 유도", "score": pts, "weight": WEIGHTS["cta"],
                 "why": "저장·실행 유도" if hits >= 2 else "약함"})

    # 6) 약속 이행
    n = len(script.get("facts") or [])
    tpl = formula.get("template") or ""
    if "{n}" in tpl:
        pts = 100.0 if str(n) in (hook or "") or f"{n}가지" in (script.get("promise") or "") else 20.0
        why = "개수 일치" if pts >= 100 else "개수 불일치"
    else:
        pts, why = 88.0, "약속 없음(감점 없음)"
    crit.append({"key": "promise", "label": "약속 이행", "score": pts, "weight": WEIGHTS["promise"], "why": why})

    # 7) 실적 적합 (학습 가중치 + 길이)
    w = float(weights.get(formula.get("id") or "", 1.0))
    pts = clamp(50.0 + (w - 1.0) * 120.0, 30.0, 100.0)
    why = f"실적 가중치 {w:.2f}"
    dur = float(script.get("duration_sec") or 0)
    if best_length:
        b = "<=20s" if dur <= 20 else "21-40s" if dur <= 40 else "41-60s" if dur <= 60 else ">60s"
        if b == best_length:
            pts = clamp(pts + 10, 0, 100); why += f" · 잘 나온 길이({b})"
    crit.append({"key": "feedback", "label": "실적 적합", "score": round(pts, 1),
                 "weight": WEIGHTS["feedback"], "why": why})

    total = round(sum(c["score"] * c["weight"] for c in crit), 1)
    hard_ok, hard_reasons = _hard_gates(script)
    verdict = "pass" if (hard_ok and total >= PASS_SCORE) else ("retry" if (hard_ok and total >= RETRY_SCORE) else "reject")
    return {"total": total, "verdict": verdict, "pass": verdict == "pass", "hard_ok": hard_ok,
            "hard_reasons": hard_reasons, "criteria": crit,
            "thresholds": {"pass": PASS_SCORE, "retry": RETRY_SCORE}}


def score_hook_text(hook: str, formula: dict | None = None, weights: dict | None = None) -> dict:
    """제목·첫 문장 한 줄만 채점(리프레시 후보 비교용)."""
    lib = load_formulas()
    formula = formula or lib["by_id"].get(classify_formula(hook, lib) or "HF01") or lib["formulas"][0]
    fake = {"hook": hook, "promise": hook, "facts": ["a", "b", "c"], "cta": "저장해두고 해보세요",
            "beats": [{"line": "저장해두고 하나씩 해보세요"}], "topic_title": hook, "category": niche_of(hook),
            "title_yt": hook[:95], "caption": hook, "full_text": hook, "duration_sec": 30}
    r = score_script(fake, formula, weights or {})
    return {"total": r["total"], "verdict": r["verdict"], "formula_id": formula["id"],
            "formula_name": formula["name"], "criteria": r["criteria"], "hard_reasons": r["hard_reasons"]}


def ordered_formulas(topic: dict, fb: dict | None, lib: dict, seed: str = "",
                     usage: dict | None = None) -> list[dict]:
    """주제에 맞는 공식 순서 — 실적 가중치 높은 것 우선, 최근 많이 쓴 공식은 뒤로(문구 반복 방지)."""
    slots = build_slots(topic)
    weights = formula_weights(fb)
    usage = usage or {}
    h = int(hashlib.sha1((seed or topic["id"]).encode("utf-8")).hexdigest()[:8], 16)
    rnd = random.Random(h)
    cands = []
    for f in lib["formulas"]:
        if not formula_fits(topic, f, slots):
            continue
        w = weights.get(f["id"], 1.0) - 0.08 * min(4, int(usage.get(f["id"], 0)))
        cands.append((-(w + rnd.random() * 0.05), f["id"], f))
    cands.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in cands]


def generate_for_slot(slot: dict, fb: dict | None, lib: dict, max_tries: int | None = None,
                      use_llm: bool | None = None) -> dict:
    """슬롯 1개 → 공식 바꿔가며 재생성, 80점 이상 첫 통과작 채택. 전부 미달이면 탈락 기록.

    통과작은 FreeHub(1순위)로 훅·제목·캡션·해시태그·사실 문장을 다듬는다(use_llm=None 이면 FreeHub 설정 시 자동).

    2026-12-24: 기본 12회 상한이 후보(주제에 따라 14~20개)를 다 시도하지 않고 '전부 미달'로 잘라
    버렸다 — 대기열에 최근 쓴 공식이 쌓이면 사용 감점으로 후보 순서가 밀려, 통과하는 공식(HF01·HF18 등)이
    13~16위에 있어도 시도하지 못했다(health-01~03 탈락 → preflight 차단). 기본은 후보 전부 시도,
    max_tries 를 명시할 때만 그 횟수로 자른다. 점수 기준(80)·하드 게이트는 그대로다.
    """
    tdoc = load_topics()
    topic = tdoc["by_id"].get(slot.get("topic_id") or "")
    if not topic:
        return {"ok": False, "error": f"주제 없음: {slot.get('topic_id')}", "attempts": []}
    weights = formula_weights(fb)
    best_len = str((fb or {}).get("best_length") or "")
    usage: dict[str, int] = {}
    for q in (load(QUEUE_PATH, {}) or {}).get("scripts") or []:
        if isinstance(q, dict) and q.get("formula_id"):
            usage[q["formula_id"]] = usage.get(q["formula_id"], 0) + 1
    pref = [lib["by_id"][slot["formula_id"]]] if slot.get("formula_id") in lib["by_id"] else []
    rest = [f for f in ordered_formulas(topic, fb, lib, slot.get("slot_id") or topic["id"], usage) if f not in pref]
    attempts, best = [], None
    cands = pref + rest
    if max_tries is not None:
        cands = cands[:max(1, int(max_tries))]
    for i, f in enumerate(cands):
        script = generate_script(topic, f, slot, variant=i)
        gate = score_script(script, f, weights, best_len)
        attempts.append({"try": i + 1, "formula_id": f["id"], "formula_name": f["name"],
                         "script_id": script["id"], "score": gate["total"], "verdict": gate["verdict"],
                         "hard_ok": gate["hard_ok"], "hard_reasons": gate["hard_reasons"][:2]})
        rec = {"script": script, "gate": gate}
        if gate["pass"]:
            # FreeHub 1순위 — 통과한 템플릿 대본을 훅·제목·캡션·해시태그·사실 문장까지 다듬는다.
            #   게이트를 다시 통과하고 점수가 떨어지지 않을 때만 교체, 실패하면 템플릿 그대로(무중단).
            v_llm = free_hub_llm_enabled() if use_llm is None else bool(use_llm)
            if v_llm:
                ref = free_hub_refine_script(script, topic, f, weights=weights, best_len=best_len)
                if ref.get("used"):
                    script, gate = ref["script"], score_script(ref["script"], f, weights, best_len)
                    attempts[-1]["llm"] = ref.get("routed_via") or "freehub"
                else:
                    attempts[-1]["llm_skipped"] = str(ref.get("reason") or "")[:60]
            return {"ok": True, "script": script, "gate": gate, "attempts": attempts}
        if best is None or gate["total"] > best["gate"]["total"]:
            best = rec
    return {"ok": False, "script": best["script"] if best else None, "gate": best["gate"] if best else {},
            "attempts": attempts, "error": "기준 점수 미달 — 탈락"}


# ── ⑥ 주간 콘텐츠 기획·예약 스케줄 ──────────────────────────────────────────────
SLOT_TIMES = (("12:30", "youtube_shorts"), ("19:00", "instagram_reels"))
WEEKDAY_KO = ("월", "화", "수", "목", "금", "토", "일")


def eligible_topics(topics_doc: dict) -> list[dict]:
    try:
        import top50 as T50
        data = T50.load()
    except Exception:  # noqa: BLE001
        T50, data = None, None
    out = []
    for t in topics_doc["topics"]:
        hay = f"{t.get('title', '')} {' '.join(t.get('facts') or [])} {' '.join(t.get('keywords') or [])}"
        if T50 is not None:
            ok, why = T50.allowed(hay, data)
            if not ok:
                continue
        out.append(t)
    return out


def plan_anchor(now: datetime) -> date:
    return now.date() if now.hour < 19 else (now + timedelta(days=1)).date()


def build_weekly_plan(fb: dict | None, trends: dict | None, now: datetime | None = None) -> dict:
    now = now or now_kst()
    lib, tdoc = load_formulas(), load_topics()
    anchor = plan_anchor(now)
    weights = formula_weights(fb)
    topics = eligible_topics(tdoc)
    if not topics:
        topics = tdoc["topics"]
    hist = load(QUEUE_PATH, {}) or {}
    used_topic: dict[str, int] = {}
    used_formula: dict[str, int] = {}
    for s in hist.get("scripts") or []:
        used_topic[s.get("topic_id")] = used_topic.get(s.get("topic_id"), 0) + 1
        used_formula[s.get("formula_id")] = used_formula.get(s.get("formula_id"), 0) + 1
    niche_hits = {n.get("category"): n.get("count", 0) for n in ((trends or {}).get("analysis") or {}).get("niches") or []}

    slots: list[dict] = []
    day_topic: dict[str, str] = {}
    prev_formula = ""
    for d in range(7):
        day = anchor + timedelta(days=d)
        for ti, (hhmm, platform) in enumerate(SLOT_TIMES):
            hh, mm = [int(x) for x in hhmm.split(":")]
            sched = datetime(day.year, day.month, day.day, hh, mm, tzinfo=KST)
            if sched <= now + timedelta(minutes=15):
                continue
            seed = f"{day.isoformat()}-{hhmm}"
            rnd = random.Random(int(hashlib.sha1(seed.encode()).hexdigest()[:8], 16))
            # 주제: 같은 날 두 슬롯은 다른 주제 · 덜 쓴 주제 · 트렌드 니치 가점
            pool = []
            for t in topics:
                if day_topic.get(day.isoformat()) == t["id"]:
                    continue
                sc = (used_topic.get(t["id"], 0) * 1.2 - min(3, niche_hits.get(t.get("category"), 0)) * 0.25
                      - (weights.get("", 1.0)) + rnd.random())
                pool.append((sc, t["id"], t))
            pool.sort(key=lambda x: (x[0], x[1]))
            _, _, topic = pool[0]
            used_topic[topic["id"]] = used_topic.get(topic["id"], 0) + 1
            day_topic[day.isoformat()] = topic["id"]
            # 공식: 실적 가중치 + 덜 쓴 공식 + 직전 슬롯과 다른 공식
            fpool = []
            for f in lib["formulas"]:
                if not formula_fits(topic, f, build_slots(topic)):
                    continue
                if f["id"] == prev_formula:
                    continue
                sc = (weights.get(f["id"], 1.0) * 2.0 - used_formula.get(f["id"], 0) * 0.35
                      - (0.25 if platform == "instagram_reels" and f.get("group") == "판바뀜" else 0)
                      + rnd.random() * 0.3)
                fpool.append((-sc, f["id"], f))
            fpool.sort(key=lambda x: (x[0], x[1]))
            formula = (fpool[0][2] if fpool else lib["formulas"][0])
            used_formula[formula["id"]] = used_formula.get(formula["id"], 0) + 1
            prev_formula = formula["id"]
            slots.append({
                "slot_id": f"vr-{day.strftime('%Y%m%d')}-{hhmm.replace(':', '')}",
                "date": day.isoformat(), "weekday": WEEKDAY_KO[day.weekday()], "time": hhmm,
                "scheduled_at": sched.isoformat(timespec="seconds"),
                "platform": platform, "brand": topic.get("brand") or "",
                "category": topic.get("category") or "", "topic_id": topic["id"],
                "topic_title": topic.get("title") or "", "formula_id": formula["id"],
                "formula_name": formula["name"], "status": "planned", "script_id": "",
                "hook_score": None, "verdict": "", "pending_id": "", "note": "",
            })
    doc = {
        "schema": 1, "generated_at": iso(now), "anchor": anchor.isoformat(),
        "week_label": f"{anchor.isoformat()}~{(anchor + timedelta(days=6)).isoformat()}",
        "slots": slots, "totals": {"slots": len(slots),
                                   "youtube_shorts": sum(1 for s in slots if s["platform"] == "youtube_shorts"),
                                   "instagram_reels": sum(1 for s in slots if s["platform"] == "instagram_reels")},
        "feedback_weights_used": {k: round(v, 3) for k, v in sorted(weights.items()) if abs(v - 1.0) > 1e-6},
        "best_hours_from_feedback": (fb or {}).get("best_hours") or [],
        "eligible_topics": len(topics), "topic_pool_total": len(tdoc["topics"]),
        "rule": ("발행 전 score_script() 게이트 80점 이상만 통과. 유튜브 쇼츠 슬롯은 통과 대본을 기존 "
                 "pending-publish 대기열에 넣어 finalize social_dispatch 가 실제 업로드한다(하루 한도·일시중지 준수). "
                 "인스타 슬롯은 대본·캡션 준비까지 — 부계정은 제휴 전용 규칙이라 일반 정보성 자동 게시는 보류."),
    }
    save(PLAN_PATH, doc)
    save_plan_md(doc)
    return doc


def save_plan_md(plan: dict) -> str:
    os.makedirs(PLAN_DIR, exist_ok=True)
    name = f"weekly-plan-{(plan.get('anchor') or 'plan').replace('-', '')}.md"
    path = os.path.join(PLAN_DIR, name)
    lines = [
        f"# 주간 콘텐츠 기획 · 예약 스케줄 ({plan.get('week_label')})", "",
        f"- 생성: {plan.get('generated_at')} · 슬롯 {plan['totals']['slots']}개 "
        f"(유튜브 쇼츠 {plan['totals']['youtube_shorts']} · 인스타 릴스 {plan['totals']['instagram_reels']})",
        f"- 학습 반영 공식 가중치: {len(plan.get('feedback_weights_used') or {})}개 · "
        f"잘 나온 시간대: {plan.get('best_hours_from_feedback') or '표본 없음'}",
        f"- 주제 풀: TOP50 게이트 통과 {plan.get('eligible_topics')}/{plan.get('topic_pool_total')}개", "",
        "| 날짜 | 요일 | 시간 | 플랫폼 | 브랜드 | 주제 | 후킹 공식 | 예약(KST) | 상태 | 점수 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in plan.get("slots") or []:
        lines.append(f"| {s['date']} | {s['weekday']} | {s['time']} | {s['platform']} | {s['brand']} | "
                     f"{s['topic_title']} | {s['formula_id']} {s['formula_name']} | {s['scheduled_at']} | "
                     f"{s['status']} | {s.get('hook_score') if s.get('hook_score') is not None else ''} |")
    lines += ["", "## 규칙", "", plan.get("rule", ""), ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


def ensure_plan(fb: dict | None, trends: dict | None, now: datetime, force: bool = False) -> dict:
    plan = load(PLAN_PATH, {}) or {}
    anchor = plan_anchor(now).isoformat()
    if force or not plan.get("slots") or plan.get("anchor") != anchor:
        return build_weekly_plan(fb, trends, now)
    return plan


# ── ⑦ 기존 발행 파이프라인 연결 ─────────────────────────────────────────────────
def pending_item(script: dict, slot: dict) -> dict:
    """기존 social_dispatch(유튜브 쇼츠) 가 그대로 읽는 대기열 카드 형식."""
    hook = script["hook"]
    facts = script.get("facts") or []
    heads = [b.get("head") for b in script.get("beats") or [] if "/" in str(b.get("kicker") or "")]
    bullets = [f"· {str(h)[:40]}" for h in heads[:3] if h] or [f"· {str(f)[:32]}" for f in facts[:3]]
    caption1 = script.get("caption_oneline") or script.get("caption") or hook
    caption1 = caption1.replace('"', "'").replace("\n", " ").strip()
    body = "\n".join([
        "한 줄 소구",
        f'"{hook}"',
        "",
        "본문(캡션/설명):",
        f'"{caption1}"',
        "",
        f"핵심 {len(facts)}가지",
        *bullets,
        "",
        "해시태그: " + " ".join(script.get("hashtags") or []),
        "",
        f"후킹 공식: {script.get('formula_id')} {script.get('formula_name')} · 사전 점수 {slot.get('hook_score')}점 · "
        f"100% 자체 작성(우리 주제 사실 항목)",
        "형식: 9:16 세로 1080×1920 · 약 20초 · 첫 3초 큰 자막(훅) → 핵심 3줄 → 저장 유도",
    ])
    hhmm = str(slot.get("time") or "00:00").replace(":", "")
    return {
        "id": f"pp-vr-{str(slot.get('date') or '').replace('-', '')}-{hhmm}",
        "created_at": iso(), "status": "대기",
        "platform": "유튜브 업로드(바이럴 쇼츠)", "platform_key": "youtube", "bundle": "바이럴 릴스·쇼츠",
        "category": "youtube", "actor": "피클", "made_by": "나이트호크", "priority": 4, "urgent": False,
        "title": f"유튜브 쇼츠: {hook}"[:95], "body": body, "tags": [t.lstrip("#") for t in script.get("hashtags") or []][:8],
        "link": TOOLS_URL, "how": "자동: finalize → social_dispatch 가 쇼츠 영상으로 만들어 유튜브 API 업로드",
        "note": ("바이럴 후킹 엔진 통과작(80점 이상) — 제목·설명·고정 댓글·해시태그는 대본에서 그대로 생성됨"),
        "source": f"viral:{script['id']}", "publish_url": "", "done_at": "",
        "slot": int(hhmm) if hhmm.isdigit() else 0, "deadline": slot.get("scheduled_at") or "",
        "stage": "발행", "badge": f"[나이트] 바이럴 후킹 {script.get('formula_id')} · {slot.get('hook_score')}점",
        "viral": {"script_id": script["id"], "slot_id": slot.get("slot_id"),
                  "formula_id": script.get("formula_id"), "hook_score": slot.get("hook_score"),
                  "topic_id": script.get("topic_id")},
    }


def validate_pending_item(item: dict) -> tuple[bool, str]:
    """기존 social_dispatch 가 실제로 집어 갈 수 있는 카드인지 미리 검사한다(부작용 없음)."""
    try:
        import social_dispatch as SD
        ok, why = SD._public_ready(item)
        if not ok:
            return False, why
        hook, _ = SD._hook(item)
        if not hook:
            return False, "한 줄 소구 추출 실패"
        if len(hook) > 60:
            return False, f"한 줄 소구 60자 초과({len(hook)})"
        cap = SD._caption(item, "youtube")
        if not cap or len(cap) < 20:
            return False, "캡션 추출 실패"
        return True, "social_dispatch 형식 통과"
    except Exception as exc:  # noqa: BLE001
        return False, f"검증 오류({type(exc).__name__}: {exc})"[:160]


def active_viral_pending() -> list[dict]:
    pend = load(PENDING_PATH, {}) or {}
    out = []
    for it in pend.get("items") or []:
        if not isinstance(it, dict):
            continue
        if str(it.get("source") or "").startswith("viral:") and it.get("status") == "대기":
            out.append(it)
    return out


def enqueue_pending(script: dict, slot: dict) -> dict:
    """통과 대본 → data/pending-publish.json 대기열(기존 파이프라인이 다음 회차에 실제 발행)."""
    if active_viral_pending():
        return {"ok": False, "skipped": "이미 발행 대기 중인 바이럴 카드가 있음 — 다음 회차에"}
    item = pending_item(script, slot)
    vok, vwhy = validate_pending_item(item)
    if not vok:
        return {"ok": False, "skipped": "형식 미달: " + vwhy}
    pend = load(PENDING_PATH, {"schema": 1, "items": []}) or {"schema": 1, "items": []}
    items = pend.get("items") or []
    if any((isinstance(x, dict) and (x.get("id") == item["id"] or x.get("source") == item["source"])) for x in items):
        return {"ok": False, "skipped": "같은 카드가 이미 대기열에 있음"}
    items.insert(0, item)
    pend["items"] = items
    pend["count"] = len(items)
    pend["pending"] = sum(1 for x in items if isinstance(x, dict) and x.get("status") == "대기")
    pend["updated_at"] = iso()
    save(PENDING_PATH, pend)
    return {"ok": True, "id": item["id"], "pending": pend["pending"], "source": item["source"]}


# ── ⑧ 저조회 옛 영상 제목·설명·태그 리프레시 ────────────────────────────────────
REFRESH_MIN_AGE_DAYS = 3     # 쇼츠는 48시간 안에 조회가 대부분 끝난다 — 3일 지난 저조회 영상이 리프레시 대상
REFRESH_MIN_SCORE = 80.0
REFRESH_MIN_GAIN = 5.0
# 2026-12-21 개편(#56929·#56952) — happytree_music = 음악 전량 통합(수면·앰비언트 + 3~4분 창작곡 + 리릭),
#   elysian = 실버버튼 도전 글로벌 AI 반전·미스터리 숏폼(영문 메인 + 다국어 자막).
#   두 채널은 100% 영문·음악/미스터리 톤이라 한국어 훅 공식(refresh)을 얹으면 오히려 어색하다 — 리프레시 대상에서 뺀다.
REFRESH_SKIP_CHANNELS = ("happytree_music", "elysian")


def refresh_skip_channels() -> tuple[str, ...]:
    """리프레시(한국어 훅 공식 제목 A/B)를 적용하지 않는 채널 — 기본 목록 + 영문 전용·음악 채널을 자동 포함.

    채널 설정(data/youtube-channels.json)의 primary 언어가 한국어가 아니거나 song 블록이 있으면
    (해피트리Music · Elysian) 한국어 훅 공식을 얹지 않는다 — 채널 설정이 단일 출처다.
    """
    skip = set(REFRESH_SKIP_CHANNELS)
    cfg = (load(YT_CHANNELS_PATH, {}) or {}).get("channels") or {}
    for key, ch in cfg.items():
        if not isinstance(ch, dict):
            continue
        primary = str(((ch.get("global") or {}).get("primary")) or ch.get("language") or "ko")
        if primary != "ko" or ch.get("song"):
            skip.add(str(key))
    return tuple(sorted(skip))


def _clean_old_title(title: str) -> str:
    """제목에서 훅(앞 절)만 남긴다 — 영문 병기(|)·책 제목(—)은 떼어 낸다."""
    t = re.split(r"\s*[|｜]\s*", str(title or ""))[0]
    t = re.split(r"\s+[—–]\s+", t)[0]
    t = re.sub(r"#\w+", "", t)
    t = re.sub(r"\s+", " ", t).strip(" .-—–")
    return t[:30] or str(title or "")[:30]


def _refresh_formulas(topic_stub: dict, fb: dict | None, lib: dict, limit: int = 3) -> list[dict]:
    """훅만으로 완성되는 공식(대상·개수·시간 정도만 필요) 중 실적 가중치 상위."""
    weights = formula_weights(fb)
    # 시간·개수·결과를 약속하는 공식(HF04·HF14·HF01·HF18 등)은 옛 제목의 내용을 모르는 상태에서 쓰면
    # 거짓 약속이 된다 — 리프레시는 대상·궁금증·경고·공감 계열 공식만 쓴다.
    ok_ids = {"HF02", "HF06", "HF08", "HF10", "HF11", "HF13", "HF16", "HF19", "HF20", "HF24", "HF26"}
    cands = [f for f in lib["formulas"] if f["id"] in ok_ids and formula_fits(topic_stub, f, build_slots(topic_stub))]
    cands.sort(key=lambda f: (-weights.get(f["id"], 1.0), f["id"]))
    return cands[:limit]


def build_refresh_candidates(rows: list[dict], fb: dict | None, now: datetime | None = None,
                             limit: int = 10) -> dict:
    now = now or now_kst()
    lib = load_formulas()
    weights = formula_weights(fb)
    medians = {k: v.get("median_views", 0) for k, v in ((fb or {}).get("channels") or {}).items()
               if isinstance(v, dict)}
    prev = load(REFRESH_PATH, {}) or {}
    done_ids = {c.get("video_id"): c for c in prev.get("candidates") or [] if c.get("status") == "applied"}
    cands: list[dict] = []
    skip_channels = refresh_skip_channels()
    for r in rows:
        if r.get("platform") != "youtube" or not r.get("video_id") or r.get("views") is None:
            continue
        if str(r.get("channel") or "") in skip_channels:
            continue
        if "공모전" in str(r.get("title") or "") or "수상" in str(r.get("title") or ""):
            continue        # 공모전 출품작은 제목을 바꾸면 출품 조건과 어긋날 수 있다 — 건드리지 않는다
        pub = _parse_dt(r.get("published_at") or "")
        if not pub or (now - pub).days < REFRESH_MIN_AGE_DAYS:
            continue
        med = float(medians.get(str(r.get("channel") or "")) or 0)
        views = float(r.get("views") or 0)
        if med > 0 and views >= med * 0.5:
            continue
        if med <= 0 and views > 20:
            continue
        if r["video_id"] in done_ids and done_ids[r["video_id"]].get("applied_title"):
            continue
        old_title = str(r.get("title") or "")
        old_formula = classify_formula(old_title, lib) or "UNCLASSIFIED"
        old_score = score_hook_text(old_title, lib["by_id"].get(old_formula), weights)
        target = _clean_old_title(old_title)
        stub = {"id": "refresh-" + r["video_id"], "category": niche_of(old_title + " " + str(r.get("description") or "")[:200]),
                "target": target, "facts": ["a", "b", "c"], "title": target,
                "slots": {"time": "10분", "period": "2주", "cost": "돈 0원", "result": target,
                          "twist": "순서가 반대였습니다", "wrong": target + " 대충 하기",
                          "loss": "효과를 못 봅니다", "common": "어렵다고", "before": target + " 전",
                          "after": target + " 후", "event": "오늘 바로 필요해진다면",
                          "pain": "헛수고", "mistake": "그냥 넘겼습니다"}}
        forms = _refresh_formulas(stub, fb, lib, limit=3)
        opts = []
        for i, f in enumerate(forms):
            sc = generate_script(stub, f, {"slot_id": "refresh", "platform": "youtube_shorts"}, variant=0)
            title = sc["hook"][:95]
            hs = score_hook_text(title, f, weights)
            desc_lines = [
                sc["hook"], "",
                (str(r.get("description") or "").split("\n\n")[0][:180] or f"{target} — 핵심만 짧게 정리했습니다."),
                "",
                "저장해두고 하나씩 확인해 보세요.",
                f"무료 도구·자료: {TOOLS_URL}",
                f"{GUMROAD} · {LINKTREE}",
                " ".join(_hashtags({"hashtags": []}, extra=[f"#{target.replace(' ', '')}", "#꿀팁", "#Shorts"])),
            ]
            opts.append({"label": chr(65 + i), "formula_id": f["id"], "formula_name": f["name"],
                         "title": title, "description": "\n".join(desc_lines)[:4500],
                         "tags": [target.replace(" ", ""), "꿀팁", "Shorts"], "hook_score": hs["total"],
                         "verdict": hs["verdict"]})
        opts.sort(key=lambda x: -x["hook_score"])
        best = opts[0] if opts else {}
        cands.append({
            "video_id": r["video_id"], "channel": r.get("channel"), "url": r.get("url"),
            "published_at": r.get("published_at"), "age_days": (now - pub).days, "views": int(views),
            "channel_median": med, "old": {"title": old_title, "formula_id": old_formula,
                                           "hook_score": old_score["total"], "verdict": old_score["verdict"]},
            "candidates": opts, "best_label": best.get("label", ""), "best_title": best.get("title", ""),
            "best_score": best.get("hook_score", 0), "best_formula_id": best.get("formula_id", ""),
            "gain": round(float(best.get("hook_score", 0)) - float(old_score["total"]), 1),
            "status": "candidate", "applied_at": "", "applied_title": "", "apply_error": "",
        })
        if len(cands) >= limit:
            break
    doc = {"schema": 1, "generated_at": iso(now), "min_age_days": REFRESH_MIN_AGE_DAYS,
           "min_score": REFRESH_MIN_SCORE, "min_gain": REFRESH_MIN_GAIN,
           "count": len(cands), "candidates": cands,
           "rule": ("조회수가 채널 중앙값의 절반 미만이고 올린 지 3일 이상 지난 유튜브 영상만 후보로 본다(공모전 출품작·음악·영문 채널 제외). "
                    "제목·설명·태그는 우리 주제·공식으로 새로 만든 A/B 후보이며, --live 로 실행해도 "
                    "Actions 러너에서·일시중지 스위치가 없을 때·하루 1건만 실제 반영한다.")}
    save(REFRESH_PATH, doc)
    return doc


def apply_refresh(live: bool = False, now: datetime | None = None, max_apply: int = 1) -> dict:
    now = now or now_kst()
    doc = load(REFRESH_PATH, {}) or {}
    out = {"ok": False, "applied": [], "skipped": [], "at": iso(now)}
    if not live:
        out["skipped"].append({"why": "dry-run — --live 를 주면 Actions 러너에서만 반영"})
        return out
    if _hidden(PAUSE_PATH):
        out["skipped"].append({"why": "업로드 일시중지(data/social-upload-pause.json)"})
        return out
    if _hidden(YT_OFF_PATH):
        out["skipped"].append({"why": "유튜브 정지 스위치(data/yt4-live.off)"})
        return out
    if os.environ.get("GITHUB_ACTIONS") != "true" and os.environ.get("NH_SOCIAL_ALLOW_LOCAL") != "1":
        out["skipped"].append({"why": "로컬 실행 — 실제 반영은 GitHub Actions 에서만"})
        return out
    state = load(STATE_PATH, {}) or {}
    today = now.date().isoformat()
    if state.get("last_refresh_apply_date") == today:
        out["skipped"].append({"why": "오늘 이미 1건 반영(하루 1건 상한)"})
        return out
    cfg = (load(YT_CHANNELS_PATH, {}) or {}).get("channels") or {}
    applied = 0
    doc_changed = False
    for c in doc.get("candidates") or []:
        if applied >= max_apply:
            break
        if c.get("status") != "candidate":
            continue
        if float(c.get("best_score") or 0) < REFRESH_MIN_SCORE or float(c.get("gain") or 0) < REFRESH_MIN_GAIN:
            out["skipped"].append({"video_id": c.get("video_id"), "why": f"점수·개선폭 미달({c.get('best_score')} / +{c.get('gain')})"})
            continue
        best = next((o for o in c.get("candidates") or [] if o.get("label") == c.get("best_label")), None)
        if not best:
            continue
        ch = cfg.get(str(c.get("channel") or "")) or {}
        token_env = ch.get("token_env") or "YOUTUBE_REFRESH_TOKEN"
        try:
            import social_publish as SP
            tok, err = SP.youtube_access_token(token_env)
        except Exception as exc:  # noqa: BLE001
            tok, err = "", f"모듈 오류({type(exc).__name__})"
        if not tok:
            msg = f"토큰 없음/실패({token_env}): {err}"[:180]
            if c.get("apply_error") != msg:
                c["apply_error"] = msg
                doc_changed = True
            out["skipped"].append({"video_id": c.get("video_id"), "why": msg})
            continue
        st, body = http_json("https://www.googleapis.com/youtube/v3/videos?part=snippet&id=" + str(c["video_id"]),
                             headers={"Authorization": "Bearer " + tok})
        if st != 200 or not isinstance(body, dict) or not (body.get("items") or []):
            msg = f"snippet 조회 HTTP {st}"
            if c.get("apply_error") != msg:
                c["apply_error"] = msg
                doc_changed = True
            out["skipped"].append({"video_id": c.get("video_id"), "why": msg})
            continue
        sn = dict((body["items"][0] or {}).get("snippet") or {})
        sn["title"] = str(best.get("title") or sn.get("title") or "")[:100]
        sn["description"] = str(best.get("description") or sn.get("description") or "")[:4900]
        sn["tags"] = [str(t) for t in (best.get("tags") or sn.get("tags") or [])][:15]
        sn.pop("localized", None)
        st2, body2 = http_json("https://www.googleapis.com/youtube/v3/videos?part=snippet", method="PUT",
                               headers={"Authorization": "Bearer " + tok}, body={"id": c["video_id"], "snippet": sn})
        if st2 == 200:
            c["status"] = "applied"
            c["applied_at"] = iso(now)
            c["applied_title"] = sn["title"]
            c["apply_error"] = ""
            applied += 1
            doc_changed = True
            out["applied"].append({"video_id": c["video_id"], "old_title": c["old"]["title"], "new_title": sn["title"],
                                   "old_score": c["old"]["hook_score"], "new_score": c["best_score"],
                                   "formula_id": best.get("formula_id")})
        elif st2 == 403:
            # 대부분 OAuth 토큰에 youtube 쓰기 스코프(youtube.force-ssl)가 없는 경우 — 같은 토큰으로는 반복해도 소용없다.
            txt = str(body2)
            if "insufficient authentication scopes" in txt or "insufficientPermissions" in txt:
                c["status"] = "needs_scope"
                c["apply_error"] = ("videos.update 403 — 현재 YouTube OAuth 토큰에 영상 수정 스코프(youtube.force-ssl)가 없다 "
                                    "— 토큰 재동의 1회 필요(사람). 후보·대안 제목·설명은 그대로 보관")
            else:
                c["apply_error"] = f"videos.update HTTP 403 {txt[:120]}"
            doc_changed = True
            out["skipped"].append({"video_id": c.get("video_id"), "why": c["apply_error"]})
        else:
            msg = f"videos.update HTTP {st2} {str(body2)[:120]}"
            if c.get("apply_error") != msg:
                c["apply_error"] = msg
                doc_changed = True
            out["skipped"].append({"video_id": c.get("video_id"), "why": msg})
    if doc_changed:
        doc["updated_at"] = iso(now)
        save(REFRESH_PATH, doc)
    if applied:
        state["last_refresh_apply_date"] = today
        state["updated_at"] = iso(now)
        save(STATE_PATH, state)
    out["ok"] = bool(applied)
    return out


# ── 회차 오케스트레이션 (멱등 tick) ──────────────────────────────────────────────
def _due(last_iso: str | None, hours: float, now: datetime) -> bool:
    t = _parse_dt(last_iso or "")
    return (t is None) or ((now - t).total_seconds() >= hours * 3600)


def _gen_due_slots(plan: dict, fb: dict | None, lib: dict, now: datetime, limit: int = 2,
                   force: bool = False, allow_enqueue: bool = True) -> list[dict]:
    """예약 시각이 다가온(90분 전) 슬롯의 대본을 생성하고, 통과분은 대기열로 연결한다."""
    out = []
    queue = load(QUEUE_PATH, {"schema": 1, "scripts": []}) or {"schema": 1, "scripts": []}
    scripts: list[dict] = queue.get("scripts") or []
    by_slot = {s.get("slot_id"): s for s in scripts if isinstance(s, dict)}
    done = 0
    changed = False
    for slot in plan.get("slots") or []:
        if done >= limit:
            break
        if slot.get("status") != "planned":
            continue
        sched = _parse_dt(slot.get("scheduled_at") or "")
        if not sched:
            continue
        if not force and sched > now + timedelta(minutes=90):
            continue
        res = generate_for_slot(slot, fb, lib)
        attempts = res.get("attempts") or []
        slot["attempts"] = attempts[-6:]
        changed = True
        if res.get("ok"):
            sc, gate = res["script"], res["gate"]
            slot["hook_score"] = gate["total"]
            slot["script_id"] = sc["id"]
            slot["formula_id"] = sc["formula_id"]
            slot["formula_name"] = sc["formula_name"]
            slot["verdict"] = "pass"
            rec = dict(sc, status="scripted", gate=gate, enqueued=None)
            enq = {"ok": False, "skipped": "인스타 슬롯 — 대본·캡션 준비 완료(자동 게시는 유튜브 슬롯만)"}
            if slot.get("platform") == "youtube_shorts" and allow_enqueue:
                enq = enqueue_pending(sc, slot)
                rec["enqueued"] = enq
                if enq.get("ok"):
                    slot["status"] = "queued"
                    slot["pending_id"] = enq.get("id")
                    rec["status"] = "queued"
                else:
                    slot["status"] = "scripted"
                    slot["note"] = enq.get("skipped") or "대기열 연결 보류"
            elif slot.get("platform") == "youtube_shorts":
                slot["status"] = "scripted"
                slot["note"] = "대본 준비 완료 — 예약 시각 90분 전부터 발행 대기열에 자동 입장"
            else:
                slot["status"] = "scripted"
                slot["note"] = "인스타 릴스 대본·캡션 준비 완료(부계정 제휴 전용 규칙상 자동 게시 보류)"
            by_slot[slot["slot_id"]] = rec
            out.append({"slot_id": slot["slot_id"], "ok": True, "score": gate["total"],
                        "formula_id": sc["formula_id"], "script_id": sc["id"], "status": slot["status"]})
        else:
            slot["status"] = "rejected"
            slot["verdict"] = "reject"
            slot["note"] = res.get("error") or "기준 점수 미달"
            if res.get("script"):
                slot["hook_score"] = (res.get("gate") or {}).get("total")
                rec = dict(res["script"], status="rejected", gate=res.get("gate"), enqueued=None)
                by_slot[slot["slot_id"]] = rec
            out.append({"slot_id": slot["slot_id"], "ok": False, "error": res.get("error"),
                        "best_score": (res.get("gate") or {}).get("total"),
                        "attempts": [(a["formula_id"], a["score"], a["verdict"]) for a in attempts]})
        done += 1
    # 오래 지난 planned 슬롯 정리
    for slot in plan.get("slots") or []:
        if slot.get("status") == "planned":
            sched = _parse_dt(slot.get("scheduled_at") or "")
            if sched and (now - sched) > timedelta(hours=24):
                slot["status"] = "missed"
                slot["note"] = "예약 시각 24시간 경과 — 건너뜀"
                changed = True
    if changed:
        keep = sorted(by_slot.values(), key=lambda s: str(s.get("created_at") or ""))[-60:]
        queue["scripts"] = keep
        queue["updated_at"] = iso(now)
        save(QUEUE_PATH, queue)
        save(PLAN_PATH, plan)
        save_plan_md(plan)
    return out


def tick(live: bool = False, offline: bool = False, max_gen: int = 2, force: bool = False) -> dict:
    now = now_kst()
    lib = load_formulas()
    state = load(STATE_PATH, {}) or {}
    actions: dict = {}

    # 1) 실적 피드백 (6시간 주기)
    fb = load(FEEDBACK_PATH, {}) or {}
    if force or offline or _due(state.get("last_feedback_at"), 6, now) or not fb.get("generated_at"):
        fb = collect_feedback(offline=offline, now=now)
        state["last_feedback_at"] = iso(now)
        actions["feedback"] = {"rows_with_views": fb.get("rows_with_views"), "rows": fb.get("rows_total"),
                               "top": (fb.get("formula_stats") or [{}])[:1]}
    # 2) 트렌드 탐색·구조 분석 (12시간 주기)
    trends = load(TRENDS_PATH, {}) or {}
    if force or offline or _due(state.get("last_discover_at"), 12, now) or not trends.get("analysis"):
        trends = discover(offline=offline, now=now)
        state["last_discover_at"] = iso(now)
        actions["discover"] = {"items": trends.get("total"), "hot": (trends.get("analysis") or {}).get("hot_formulas", [])[:3]}
    # 3) 주간 기획 (주·앵커 바뀌면 자동 재생성) — 새로 만들어진 회차만 기록한다
    prev_gen = (load(PLAN_PATH, {}) or {}).get("generated_at")
    plan = ensure_plan(fb, trends, now, force=force)
    if plan.get("generated_at") != prev_gen:
        actions["plan"] = {"anchor": plan.get("anchor"), "slots": len(plan.get("slots") or [])}
    # 4) 예약 슬롯 대본 생성 + 대기열 연결
    actions["generate"] = _gen_due_slots(plan, fb, lib, now, limit=max_gen, force=force)
    # 5) 리프레시 후보 추출 (24시간 주기) + 반영
    if force or _due(state.get("last_refresh_scan_at"), 24, now):
        stats = load(STATS_PATH, {}) or {}
        rdoc = build_refresh_candidates(stats.get("rows") or [], fb, now)
        state["last_refresh_scan_at"] = iso(now)
        actions["refresh_scan"] = {"candidates": rdoc.get("count"), "best": (rdoc.get("candidates") or [{}])[:1]}
    if live or force:
        r_apply = apply_refresh(live=live, now=now)
        if r_apply.get("applied") or force:
            actions["refresh_apply"] = r_apply
            # apply_refresh 가 STATE_PATH 에 적어 둔 '오늘 반영일'을, tick 이 처음 읽어 둔 state 로 다시 저장하며
            # 지워 버리면 '하루 1건' 상한이 풀린다(2026-12-21 실측: 반영 직후 같은 회차에서 값이 사라짐).
            # 저장 직전에 다시 읽어 반영일만 합친다.
            _st_after = load(STATE_PATH, {}) or {}
            if _st_after.get("last_refresh_apply_date"):
                state["last_refresh_apply_date"] = _st_after["last_refresh_apply_date"]
        # 반영 0건(스코프 부족·점수 미달)은 회차 '변경'으로 세지 않는다 — 매 회차 불필요한 커밋 방지

    did_something = force or any(bool(v) for v in actions.values())
    if did_something:
        state["ticks"] = int(state.get("ticks") or 0) + 1
        state["updated_at"] = iso(now)
        state["last_tick_at"] = iso(now)
        state["last_summary"] = {"at": iso(now), "actions": {k: (v if not isinstance(v, list) else len(v))
                                                             for k, v in actions.items()}}
        save(STATE_PATH, state)
    return {"ok": True, "at": iso(now), "actions": actions, "changed": did_something,
            "state": state.get("last_summary") or {}}


# ── 상태 요약 ───────────────────────────────────────────────────────────────────
def status() -> dict:
    lib = load_formulas()
    tdoc = load_topics()
    fb = load(FEEDBACK_PATH, {}) or {}
    plan = load(PLAN_PATH, {}) or {}
    queue = load(QUEUE_PATH, {}) or {}
    trends = load(TRENDS_PATH, {}) or {}
    refresh = load(REFRESH_PATH, {}) or {}
    state = load(STATE_PATH, {}) or {}
    slots = plan.get("slots") or []
    return {
        "ok": True, "at": iso(),
        "formulas": len(lib["formulas"]), "topics": len(tdoc["topics"]),
        "thresholds": {"pass": PASS_SCORE, "retry": RETRY_SCORE},
        "trends": {"at": trends.get("generated_at"), "items": trends.get("total"),
                   "hot": [f"{p['formula_id']} {p['name']}×{p['count']}"
                           for p in ((trends.get("analysis") or {}).get("hot_formulas") or [])[:5]]},
        "feedback": {"at": fb.get("generated_at"), "rows_with_views": fb.get("rows_with_views"),
                     "channels": fb.get("channels"), "top": [(f["formula_id"], f["weight"]) for f in (fb.get("formula_stats") or [])[:4]],
                     "best_length": fb.get("best_length"), "best_hours": fb.get("best_hours"),
                     "recommendations": fb.get("recommendations") or []},
        "plan": {"anchor": plan.get("anchor"), "week": plan.get("week_label"), "slots": len(slots),
                 "by_status": {s: sum(1 for x in slots if x.get("status") == s) for s in sorted({x.get("status") for x in slots})},
                 "next": next(({k: x.get(k) for k in ("slot_id", "scheduled_at", "platform", "topic_title", "formula_id", "status")}
                               for x in slots if x.get("status") in ("planned", "scripted", "queued")), None)},
        "queue": {"scripts": len(queue.get("scripts") or []),
                  "passed": sum(1 for s in queue.get("scripts") or [] if s.get("status") in ("queued", "scripted", "published")),
                  "rejected": sum(1 for s in queue.get("scripts") or [] if s.get("status") == "rejected")},
        "pending_viral": len(active_viral_pending()),
        "refresh": {"at": refresh.get("generated_at"), "candidates": refresh.get("count"),
                    "applied": sum(1 for c in refresh.get("candidates") or [] if c.get("status") == "applied"),
                    "needs_scope": sum(1 for c in refresh.get("candidates") or [] if c.get("status") == "needs_scope"),
                    "statuses": sorted({str(c.get("status")) for c in refresh.get("candidates") or []})},
        "state": state.get("last_summary") or {},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="바이럴 릴스·쇼츠 무인 엔진 (탐색 → 분석 → 26 후킹 → 점수 게이트 → 주간 기획 → 발행)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--tick", action="store_true", help="회차용: 할 일만 골라 멱등 실행")
    ap.add_argument("--discover", action="store_true")
    ap.add_argument("--feedback", action="store_true")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--generate", type=int, default=0, help="지금 대본 N편 생성(예약 시각 무시)")
    ap.add_argument("--score", default="", help="훅 한 줄 점수 미리보기")
    ap.add_argument("--refresh-scan", action="store_true")
    ap.add_argument("--apply-refresh", action="store_true")
    ap.add_argument("--live", action="store_true", help="실제 외부 반영(리프레시) 허용 — Actions 에서만 동작")
    ap.add_argument("--offline", action="store_true", help="네트워크 없이 저장본·내장 재료로만")
    ap.add_argument("--max-generate", type=int, default=2)
    a = ap.parse_args()

    if a.score:
        print(json.dumps(score_hook_text(a.score), ensure_ascii=False, indent=1))
        return 0
    if a.status:
        print(json.dumps(status(), ensure_ascii=False, indent=1))
        return 0
    if a.discover:
        d = discover(offline=a.offline)
        print(json.dumps({"ok": True, "total": d["total"], "source_status": d["source_status"],
                          "hot": d["analysis"]["hot_formulas"][:5], "niches": d["analysis"]["niches"][:5]},
                         ensure_ascii=False, indent=1))
        return 0
    if a.feedback:
        fb = collect_feedback(offline=a.offline)
        print(json.dumps({k: fb.get(k) for k in ("rows_total", "rows_with_views", "channels", "formula_stats",
                                                 "best_length", "best_hours", "top_hooks", "recommendations")},
                         ensure_ascii=False, indent=1)[:4000])
        return 0
    if a.plan:
        fb = load(FEEDBACK_PATH, {}) or {}
        trends = load(TRENDS_PATH, {}) or {}
        plan = build_weekly_plan(fb, trends) if (a.force or not (load(PLAN_PATH, {}) or {}).get("slots")) \
            else ensure_plan(fb, trends, now_kst(), force=a.force)
        print(json.dumps({"ok": True, "anchor": plan["anchor"], "totals": plan["totals"],
                          "slots": [{k: s.get(k) for k in ("slot_id", "scheduled_at", "platform", "topic_title",
                                                           "formula_id", "status")} for s in plan["slots"]]},
                         ensure_ascii=False, indent=1)[:4000])
        return 0
    if a.generate:
        lib = load_formulas()
        fb = load(FEEDBACK_PATH, {}) or {}
        plan = load(PLAN_PATH, {}) or {}
        if not plan.get("slots"):
            plan = build_weekly_plan(fb, load(TRENDS_PATH, {}) or {}, now_kst())
        out = _gen_due_slots(plan, fb, lib, now_kst(), limit=a.generate, force=True, allow_enqueue=False)
        q = load(QUEUE_PATH, {}) or {}
        last = (q.get("scripts") or [])[-1] if q.get("scripts") else {}
        print(json.dumps({"ok": True, "generated": out, "sample": {k: last.get(k) for k in (
            "id", "hook", "formula_id", "formula_name", "beats", "caption", "pinned_comment", "duration_sec", "gate")}},
            ensure_ascii=False, indent=1)[:6000])
        return 0
    if a.refresh_scan:
        fb = load(FEEDBACK_PATH, {}) or {}
        stats = load(STATS_PATH, {}) or {}
        rows = stats.get("rows") or []
        if not rows and not a.offline:
            fb = collect_feedback(offline=False)
            rows = (load(STATS_PATH, {}) or {}).get("rows") or []
        rdoc = build_refresh_candidates(rows, fb)
        print(json.dumps({"ok": True, "count": rdoc["count"],
                          "candidates": [{k: c.get(k) for k in ("video_id", "channel", "views", "channel_median",
                                                                "old", "best_title", "best_score", "gain", "status")}
                                         for c in rdoc["candidates"][:6]]}, ensure_ascii=False, indent=1)[:4000])
        return 0
    if a.apply_refresh:
        r = apply_refresh(live=a.live)
        print(json.dumps(r, ensure_ascii=False, indent=1)[:3000])
        return 0 if r.get("ok") or r.get("skipped") is not None else 1
    if a.tick:
        r = tick(live=a.live, offline=a.offline, max_gen=a.max_generate, force=a.force)
        print(json.dumps(r, ensure_ascii=False, indent=1)[:5000])
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
