#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쌀먹 레이더 — 매일 0원으로 참여 가능한 '돈 되는 이벤트'를 공개 목록에서 자동 수집한다.

왜 필요한가
  설문 패널·기프티콘·현금성 이벤트는 하루이틀 안에 마감이 지나간다. 사람이 매일
  5~6개 사이트를 돌아보지 않으면 '당첨 1,000명' 같은 알짜 공고를 그냥 흘려보낸다.
  이 파일은 공개 목록(로그인 없이 열리는 페이지)만 읽어, 오늘 응모 가능한 것만
  마감·당첨 인원·경쟁률·필요 정보로 정렬해 한 장으로 남긴다.

원칙 (2026-12-13 대표 지시)
  · 0원 — 참가비·배송비·유료 결제 0건. 돈을 요구하는 공고는 목록에서 버린다.
  · 합법 — 본인 1계정·1인 1회. 매크로·다계정·자동 반복 제출 없음. 이 파일은
    '수집·정렬'까지만 하고, 제출은 사람(또는 피클이 브라우저로 1건씩)이 한다.
  · 개인정보 — 주민등록번호·계좌번호·상세 주소를 요구하는 공고는 '주의'로 표시한다.
  · 조용한 실패 없음 — 출처가 막히면 그 사실을 status 에 남긴다(추측으로 채우지 않는다).

출처 (2026-12-13 실측)
  freeticket.co.kr/c/giftcard/   — data-ends·data-winners·data-pop(참여자 수)까지 구조화
  ssulbox.com/events/            — data-deadline·data-winners·data-oneclick(로그인 불필요)
  event.nalmada.net/             — 마감·경품·정답(확인된 것)까지
  확인용(수집 안 함): moapick24.com/p/voucher/ · naongnabi.github.io/quiz/

사용
    python3 scripts/survey_radar.py --daily      # 수집 → data/survey-radar*.json + 오늘 목록 Markdown
    python3 scripts/survey_radar.py --status     # 출처 응답 상태만
    python3 scripts/survey_radar.py --panels     # 설문 패널 실측표(가입·출금 조건)
    python3 scripts/survey_radar.py --top 10     # 상위 N건만 출력
"""
from __future__ import annotations

import argparse
import html as HTML
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT_FULL = os.path.join(DATA, "survey-radar.json")
OUT_TODAY = os.path.join(DATA, "survey-radar-today.json")
OUT_DIR = os.path.join(DATA, "survey-radar")
SUB_FILE = os.path.join(DATA, "survey-radar-submitted.json")   # 이미 응모한 건(1인 1회 — 다시 권하지 않는다)
UA = "Mozilla/5.0 (compatible; NighthawkAutopilot/1.0; +https://wewinjps.github.io/nighthawk-command/)"

# ── 설문 패널 실측표 (2026-12-13 공식 안내·헬프센터·스토어 설명 기준) ────────────
#  숫자는 '확인된 값'만 넣는다. 확인 못 한 값은 "확인 필요"로 비워 둔다(추측 금지).
PANELS = [
    {
        "name": "엠브레인 패널파워", "site": "https://www.panel.co.kr", "operator": "엠브레인",
        "point": "1P=1원", "signup_bonus": "가입 후 3일 이내 2,000원 지급(스토어 표기)",
        "per_survey": "짧은 설문 50~200원 · 긴 설문 500~3,000원",
        "high_ticket": "온라인 인터뷰·좌담회 3만~40만원(모집 공고 선정자)",
        "cash_out": "현금 10,000원부터 · 월 2회(1~15일분은 15일 기준 5영업일, 16~말일분은 말일 기준 5영업일)",
        "other_out": "네이버페이 5,000원 · 모바일상품권 3,000원 · 마트/백화점 상품권 5,000원 · 1일 최대 5만원",
        "expire": "확인 필요", "effort": "설문 1건 3~10분",
        "note": "좌담회·인터뷰 공고가 상시 올라온다. 2026-12-13 사이트에 10만~40만원 인터뷰 6건 게시 확인. 직업·연령 조건이 맞아야 응모 가능.",
    },
    {
        "name": "패널나우", "site": "https://www.panelnow.co.kr", "operator": "dataSpring",
        "point": "1P=1원", "signup_bonus": "확인 필요(앱 이벤트 별도)",
        "per_survey": "설문 1건 0~10,000P(최대치는 완주 기준) · 대상 아님 중단 시 보통 50P",
        "high_ticket": "1회 최대 10,000P",
        "cash_out": "현금 2,000원 단위 · 월~일 신청분 다음 주 월~수 입금(본인 명의 계좌만)",
        "other_out": "기프티콘 최소 금액 없음(1일 5만원·월 10만원 한도) · 기부 100원 단위",
        "expire": "6개월 로그인·적립 활동 없으면 소멸", "effort": "한 달 평균 약 20건 · 1건 2~5분",
        "note": "퀵폴(짧은 투표)이 매일 올라와 자투리 시간에 적립하기 좋다. 기본조사를 채워야 설문이 배정된다.",
    },
    {
        "name": "오베이", "site": "https://www.ovey.io", "operator": "오픈서베이",
        "point": "오베이머니 1:1", "signup_bonus": "확인 필요",
        "per_survey": "설문 100원~ · 적립률 100%→최대 130%(100원 초과 설문 10회마다 +1%p)",
        "high_ticket": "인터뷰·제품 체험·시사회 초대(응답 내용으로 선정)",
        "cash_out": "현금 1만원 단위 · 주 최대 5만원 · 월~일 신청분 다음 주 수요일 일괄",
        "other_out": "네이버페이 전환 수수료 6%(1만원→4,400원 아님, 9,400원 충전) · 기프티콘",
        "expire": "적립일로부터 3년(2025-09-01 이후 적립분)", "effort": "1건 1~3분",
        "note": "광고 없는 설문 전용 앱. 적립률이 올라갈수록 같은 설문의 실수령액이 커진다.",
    },
    {
        "name": "서베이링크", "site": "https://www.surveylink.co.kr", "operator": "마켓링크",
        "point": "1P=1원", "signup_bonus": "확인 필요",
        "per_survey": "설문 길이·난이도별 차등(참여 전 포인트 표시)",
        "high_ticket": "블라인드 시사회·좌담회·체험단",
        "cash_out": "현금 5,000원 이상 1,000원 단위 · 월 최대 5만원 · 다음 달 10일 입금",
        "other_out": "네이버페이 쿠폰·모바일상품권 월 10만원 · 아파트관리비 1,000P부터",
        "expire": "적립일로부터 1년", "effort": "월 3,000~15,000원 규모 · 1건 3~10분",
        "note": "현금 환급 문턱이 5,000원으로 낮은 편이라 소액 회수가 빠르다. 단 입금은 다음 달 10일.",
    },
    {
        "name": "헤이폴", "site": "https://www.heypoll.co.kr", "operator": "SM C&C(구 틸리언)",
        "point": "전용 포인트", "signup_bonus": "확인 필요",
        "per_survey": "서베이 10~100P · 퀵서베이 2배 적립 · 더블퀴즈·출석체크",
        "high_ticket": "확인 필요",
        "cash_out": "계좌 현금 출금 없음",
        "other_out": "네이버페이·CJ ONE·OK캐쉬백·L.POINT·해피포인트 전환(100P부터) · 기프티콘",
        "expire": "적립월로부터 5년", "effort": "1건 30초~2분",
        "note": "짧은 퀵서베이 위주. 현금화는 포인트 전환으로만 되니 '현금' 목적이면 우선순위가 낮다.",
    },
]

_SRC = [
    {"key": "freeticket", "label": "프리티켓(상품권·포인트 무료응모)",
     "url": "https://freeticket.co.kr/c/giftcard/", "base": "https://freeticket.co.kr", "parser": "freeticket"},
    {"key": "ssulbox", "label": "썰박스(무료 경품·설문·퀴즈)",
     "url": "https://ssulbox.com/events/", "base": "https://ssulbox.com", "parser": "ssulbox"},
    {"key": "nalmada", "label": "날마다(무로그인 설문·퀴즈)",
     "url": "https://event.nalmada.net/", "base": "https://event.nalmada.net", "parser": "nalmada"},
]
_WATCH = [
    {"key": "moapick", "label": "모아픽(12월 무료 이벤트 248건)", "url": "https://moapick24.com/p/voucher/"},
    {"key": "naongnabi", "label": "오늘도득템(퀴즈 정답 모음)", "url": "https://naongnabi.github.io/quiz/"},
]

# 2026-12-14 대표 지시: "0원 경품·이벤트·설문 — 지인 공유·추천인 미션·불법 매크로 0건"
#   → 돈·번호를 요구하는 공고에 더해, 지인 공유·추천인 미션을 조건으로 거는 공고도 목록에서 뺀다
#     (내 계정이 스팸 신호를 만들고, 당첨돼도 관계에 부담이 된다).
BAD_WORDS = ("주민등록번호", "주민번호", "계좌번호를 입력", "카드번호", "비밀번호를 입력", "입금 후", "참가비",
             "배송비", "선입금", "유료", "결제가 필요",
             "추천인", "친구 추천", "지인에게 공유", "지인 공유", "공유 필수", "리그램", "리포스트",
             "친구 태그", "단톡방", "매크로")
LOGIN_HINT = ("로그인 불필요", "로그인 없이", "로그인이 필요 없", "비회원")


# ── 공통 유틸 ────────────────────────────────────────────────────────────────
def fetch(url: str, timeout: int = 25) -> tuple[str, str]:
    """(본문, 오류). 실패해도 예외를 던지지 않는다 — 출처 상태에 남기기 위해서."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
        for enc in ("utf-8", "cp949", "euc-kr"):
            try:
                return raw.decode(enc), ""
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", "ignore"), ""
    except urllib.error.HTTPError as e:
        return "", f"HTTP {e.code}"
    except Exception as exc:                                   # noqa: BLE001
        return "", f"{type(exc).__name__}: {exc}"[:160]


def text_of(s: str) -> str:
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", HTML.unescape(s)).strip()


def parse_dt(s: str) -> datetime | None:
    """'2026-12-14T00:00:00+09:00' · '2026. 12. 14. 오후 11:00' · '12월 13일 마감' → datetime(KST)."""
    s = (s or "").strip()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})", s)
    if m:
        y, mo, d, hh, mm = (int(x) for x in m.groups())
        return datetime(y, mo, d, hh, mm, tzinfo=KST)
    m = re.search(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.?\s*(오전|오후)?\s*(\d{1,2})?:?(\d{2})?", s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hh, mm = 23, 59
        if m.group(5):
            hh = int(m.group(5)) % 24
            if m.group(4) == "오후" and hh < 12:
                hh += 12
            if m.group(4) == "오전" and hh == 12:
                hh = 0
            mm = int(m.group(6) or 0)
        try:
            return datetime(y, mo, d, hh, mm, tzinfo=KST)
        except ValueError:
            return None
    return None


def prize_value(*texts: str) -> int:
    """경품 문구에서 1인당 금액(원) 추정 — '네이버페이 1만원권', '5천원권', '3,000원', '아이패드'."""
    best = 0
    for t in texts:
        t = t or ""
        for m in re.finditer(r"(\d[\d,]*)\s*만\s*원", t):
            best = max(best, int(m.group(1).replace(",", "")) * 10000)
        for m in re.finditer(r"(\d[\d,]*)\s*천\s*원", t):
            best = max(best, int(m.group(1).replace(",", "")) * 1000)
        for m in re.finditer(r"(\d{1,3}(?:,\d{3})+|\d{3,})\s*원", t):
            best = max(best, int(m.group(1).replace(",", "")))
    return best


def winners_of(*texts: str) -> int:
    for t in texts:
        t = t or ""
        for m in re.finditer(r"(\d{1,3}(?:,\d{3})+|\d+)\s*명", t):
            n = int(m.group(1).replace(",", ""))
            if n >= 5:
                return n
    return 0


# ── 출처별 파서 ──────────────────────────────────────────────────────────────
def parse_freeticket(html: str, base: str) -> list[dict]:
    out = []
    for blk in re.split(r'<article class="deal ', html)[1:]:
        head = blk[:1200]
        d = {
            "id": (re.search(r'data-deal="([^"]*)"', head) or [None, ""])[1] if re.search(r'data-deal="([^"]*)"', head) else "",
            "ends": (re.search(r'data-ends="([^"]*)"', head).group(1) if re.search(r'data-ends="([^"]*)"', head) else ""),
            "winners": int((re.search(r'data-winners="(\d+)"', head) or [0, 0])[1]) if re.search(r'data-winners="(\d+)"', head) else 0,
            "participants": int(re.search(r'data-pop="(\d+)"', head).group(1)) if re.search(r'data-pop="(\d+)"', head) else 0,
            "difficulty": (re.search(r'data-difficulty="([^"]*)"', head).group(1) if re.search(r'data-difficulty="([^"]*)"', head) else ""),
            "method": (re.search(r'data-method="([^"]*)"', head).group(1) if re.search(r'data-method="([^"]*)"', head) else ""),
        }
        title = re.search(r'<h3 class="benefit"><a href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S)
        org = re.search(r'<p class="organizer">(.*?)<', blk, re.S)
        steps = re.search(r'<p class="row-steps">(.*?)</p>', blk, re.S)
        facts = re.search(r'<dl class="facts">(.*?)</dl>', blk, re.S)
        facts_html = facts.group(1) if facts else ""
        facts_txt = text_of(facts_html)
        reward = text_of(steps.group(1)) if steps else ""
        m_reward = re.search(r"<div><dt>경품</dt><dd>(.*?)</dd>", facts_html, re.S)
        if m_reward:
            reward = text_of(m_reward.group(1))
        warn = any(w in facts_txt for w in ("주민", "계좌번호", "개인정보"))
        if not title:
            continue
        link = title.group(1)
        if link.startswith("/"):
            link = base + link
        out.append({
            "source": "freeticket", "title": text_of(title.group(2)), "host": text_of(org.group(1)) if org else "",
            "reward": reward,
            "deadline": d["ends"], "winners": d["winners"], "participants": d["participants"],
            "no_login": "로그인 불필요" in (reward + facts_txt + text_of(blk)) or "비회원" in text_of(blk),
            "difficulty": d["difficulty"], "method": d["method"], "url": link,
            "note": text_of(re.search(r'<div class="warn"><dt>주의</dt><dd>(.*?)</dd>', blk, re.S).group(1))
                    if re.search(r'<div class="warn"><dt>주의</dt><dd>(.*?)</dd>', blk, re.S) else "",
            "answer": "", "risk_flag": warn,
        })
    return out


def parse_ssulbox(html: str, base: str) -> list[dict]:
    out = []
    for blk in re.split(r'<article class="ev-card"', html)[1:]:
        attrs = re.search(r'data-deadline="([^"]*)"', blk)
        title = re.search(r'<h3 class="ev-card__title"><a href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S)
        host = re.search(r'<span class="ev-host">(.*?)</span>', blk, re.S)
        reward = re.search(r'<div><dt>경품</dt><dd>(.*?)</dd>', blk, re.S)
        prep = re.search(r'<div><dt>준비</dt><dd>(.*?)</dd>', blk, re.S)
        oneclick = re.search(r'data-oneclick="(\d)"', blk)
        winners = re.search(r'data-winners="(\d+)"', blk)
        if not title:
            continue
        link = title.group(1)
        if link.startswith("/"):
            link = base + link
        out.append({
            "source": "ssulbox", "title": text_of(title.group(2)), "host": text_of(host.group(1)) if host else "",
            "reward": text_of(reward.group(1)) if reward else "", "deadline": attrs.group(1) if attrs else "",
            "winners": int(winners.group(1)) if winners else 0, "participants": 0,
            "no_login": (oneclick.group(1) == "1") if oneclick else ("로그인 불필요" in text_of(blk)),
            "difficulty": (re.search(r'data-difficulty="([^"]*)"', blk).group(1)
                           if re.search(r'data-difficulty="([^"]*)"', blk) else ""),
            "method": (re.search(r'data-type="([^"]*)"', blk).group(1) if re.search(r'data-type="([^"]*)"', blk) else ""),
            "url": link, "note": text_of(prep.group(1)) if prep else "", "answer": "", "risk_flag": False,
        })
    return out


def parse_nalmada(html: str, base: str) -> list[dict]:
    out = []
    for blk in re.split(r"<li>\s*<article>", html)[1:]:
        h2 = re.search(r"<h2>(.*?)</h2>", blk, re.S)
        meta = re.search(r'<p class="meta">(.*?)</p>', blk, re.S)
        reward = re.search(r'<p class="reward">(.*?)</p>', blk, re.S)
        tip = re.search(r'<p class="tip">(.*?)</p>', blk, re.S)
        link = re.search(r'<a href="([^"]+)"[^>]*>공식 공고</a>', blk)
        ans = re.search(r'<p class="answer"[^>]*>(.*?)</p>', blk, re.S)
        tags = " ".join(re.findall(r'<span class="[^"]*">(.*?)</span>', blk, re.S))
        if not h2:
            continue
        meta_txt = text_of(meta.group(1)) if meta else ""
        m = re.search(r"마감\s*([0-9]{4}\.\s*[0-9]{1,2}\.\s*[0-9]{1,2}\.[^·]*)", meta_txt)
        dl = parse_dt(m.group(1)) if m else None
        reward_txt = text_of(reward.group(1)) if reward else ""
        reward_txt = re.sub(r"^경품·시상\s*:\s*", "", reward_txt)
        out.append({
            "source": "nalmada", "title": text_of(h2.group(1)),
            "host": meta_txt.split("·")[0].strip() if meta_txt else "",
            "reward": reward_txt, "deadline": dl.isoformat() if dl else "",
            "winners": winners_of(reward_txt), "participants": 0,
            "no_login": "무로그인" in text_of(tags), "difficulty": "", "method": "",
            "url": (base + link.group(1)) if link and link.group(1).startswith("/") else (link.group(1) if link else ""),
            "note": text_of(tip.group(1)) if tip else "", "answer": text_of(ans.group(1)) if ans else "",
            "risk_flag": False,
        })
    return out


PARSERS = {"freeticket": parse_freeticket, "ssulbox": parse_ssulbox, "nalmada": parse_nalmada}


def _norm_key(e: dict) -> str:
    """응모 이력 대조용 키 — 주최+제목을 공백·기호 없이."""
    raw = f"{e.get('host', '')}|{e.get('title', '')}"
    return re.sub(r"[\s\W]+", "", raw).lower()[:80]


def load_submitted() -> set[str]:
    try:
        with open(SUB_FILE, encoding="utf-8") as f:
            d = json.load(f)
        return {x.get("key", "") for x in (d.get("items") or []) if isinstance(x, dict)}
    except Exception:                                          # noqa: BLE001
        return set()


def mark_submitted(host: str, title: str, *, channel: str = "구글폼", result: str = "", at: str = "") -> dict:
    """이미 응모한 건을 기록한다. 레이더는 이 건을 '오늘 넣을 목록'에서 빼고 다시 권하지 않는다."""
    at = at or datetime.now(KST).strftime("%Y-%m-%dT%H:%M:%S+09:00")
    key = _norm_key({"host": host, "title": title})
    try:
        with open(SUB_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:                                          # noqa: BLE001
        d = {"schema": 1, "items": []}
    items = [x for x in (d.get("items") or []) if isinstance(x, dict) and x.get("key") != key]
    items.append({"key": key, "host": host, "title": title, "channel": channel, "result": result, "at": at})
    d.update({"schema": 1, "updated_at": at, "items": items[-200:]})
    with open(SUB_FILE, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return {"key": key, "count": len(d["items"])}


# ── 수집·정렬 ────────────────────────────────────────────────────────────────
def collect(now: datetime | None = None) -> dict:
    now = now or datetime.now(KST)
    events, sources = [], []
    for src in _SRC:
        body, err = fetch(src["url"])
        st = {"key": src["key"], "label": src["label"], "url": src["url"], "ok": bool(body), "error": err, "found": 0}
        if body:
            try:
                items = PARSERS[src["parser"]](body, src["base"])
            except Exception as exc:                            # noqa: BLE001 - 파서가 깨져도 다른 출처는 살린다
                items, st["error"] = [], f"parser {type(exc).__name__}: {exc}"[:160]
            for it in items:
                it["fetched_from"] = src["key"]
            events.extend(items)
            st["found"] = len(items)
        sources.append(st)
    for w in _WATCH:
        body, err = fetch(w["url"])
        sources.append({"key": w["key"], "label": w["label"], "url": w["url"], "ok": bool(body),
                        "error": err, "found": 0, "watch_only": True})

    # 마감 지난 것·중복·위험 공고·이미 응모한 건 정리
    done_keys = load_submitted()
    seen, keep, already = set(), [], []
    for e in events:
        dl = parse_dt(e.get("deadline", "")) if e.get("deadline") else None
        if dl and dl < now:
            continue
        key = re.sub(r"\s+", "", (e.get("title") or ""))[:40]
        if not key or key in seen:
            continue
        txt = " ".join(str(e.get(k, "")) for k in ("title", "reward", "note"))
        e["risk_flag"] = bool(e.get("risk_flag")) or any(w in txt for w in BAD_WORDS)
        if e["risk_flag"]:
            continue                                            # 돈·번호를 요구하는 공고는 목록에서 제외
        e["deadline"] = dl.isoformat() if dl else e.get("deadline", "")
        e["days_left"] = (dl.date() - now.date()).days if dl else None
        e["prize_value"] = prize_value(e.get("reward", ""), e.get("title", ""))
        if _norm_key(e) in done_keys:
            e["submitted"] = True
            already.append(e)
            seen.add(key)
            continue                                            # 1인 1회 — 이미 응모한 건은 다시 넣지 않는다
        wr = (e["winners"] / e["participants"]) if (e.get("winners") and e.get("participants")
                                                     and e["participants"] >= e["winners"] > 0) else 0.0
        e["win_rate"] = round(min(1.0, wr), 4)
        ev = (wr * e["prize_value"]) if wr else 0.0
        e["expected_value"] = int(ev)
        # 우선순위: ① 마감 임박(가중) ② 로그인 불필요 ③ 기대값 ④ 당첨 인원
        dl_w = {0: 6.0, 1: 4.0, 2: 2.5, 3: 1.5}.get(e["days_left"], 0.6 if e["days_left"] is not None else 0.2)
        e["score"] = round(
            dl_w * 10
            + (8 if e.get("no_login") else 0)
            + min(30.0, math.log1p(max(0, e["expected_value"])) * 4)
            + min(6.0, math.log1p(e.get("winners") or 0) * 1.6)
            + (3 if e.get("answer") else 0), 2)
        seen.add(key)
        keep.append(e)
    keep.sort(key=lambda x: (-x["score"], x.get("days_left", 99)))

    stamp = now.strftime("%Y-%m-%dT%H:%M:%S%:z").replace("%:z", "+09:00")
    return {
        "schema": 1, "updated_at": stamp, "day": now.strftime("%Y-%m-%d"),
        "rule": "0원·본인 1계정·1인 1회. 수집·정렬까지만 — 제출은 사람 또는 피클이 1건씩. 매크로·다계정 금지.",
        "sources": sources,
        "panels": PANELS,
        "events": keep,
        "submitted": already,
        "stats": {
            "total_open": len(keep),
            "no_login": sum(1 for e in keep if e.get("no_login")),
            "due_today": sum(1 for e in keep if e.get("days_left") == 0),
            "due_2days": sum(1 for e in keep if e.get("days_left") is not None and e["days_left"] <= 2),
            "with_answer": sum(1 for e in keep if e.get("answer")),
            "high_win": sum(1 for e in keep if (e.get("win_rate") or 0) >= 0.3),
            "sum_winners": sum(e.get("winners") or 0 for e in keep),
        },
    }


def write_markdown(radar: dict, top: int = 15) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"{radar['day']}.md")
    st = radar["stats"]
    lines = [
        f"# 오늘의 쌀먹 레이더 — {radar['day']}",
        "",
        f"열린 이벤트 **{st['total_open']}건** · 로그인 불필요 **{st['no_login']}건** · 오늘 마감 **{st['due_today']}건** "
        f"· 2일 내 마감 **{st['due_2days']}건** · 정답 확인 **{st['with_answer']}건** · 당첨 인원 합계 **{st['sum_winners']:,}명**",
        "",
        "> 0원 · 본인 1계정 · 1인 1회. 매크로·다계정·유료 결제 금지. 주민등록번호·계좌번호를 요구하는 공고는 자동 제외.",
        "",
        "## 오늘 넣을 만한 순서",
        "",
        "| # | 마감 | 주최 · 이벤트 | 경품 | 당첨/참여 | 로그인 | 링크 |",
        "|---|---|---|---|---|---|---|",
    ]
    for i, e in enumerate(radar["events"][:top], 1):
        dl = e.get("deadline", "")[:10]
        d = e.get("days_left")
        dday = "오늘" if d == 0 else (f"D-{d}" if isinstance(d, int) else "-")
        wr = f"{e['winners']}/{e['participants']}" if e.get("participants") else (f"{e['winners']}명" if e.get("winners") else "-")
        lines.append(f"| {i} | {dl} ({dday}) | {e.get('host','')} · {e.get('title','')[:44]} | "
                     f"{e.get('reward','')[:34]} | {wr} | {'불필요' if e.get('no_login') else '필요/확인'} | "
                     f"[열기]({e.get('url','')}) |")
    answered = [e for e in radar["events"] if e.get("answer")][:5]
    if answered:
        lines += ["", "## 정답 확인된 퀴즈(그대로 쓰면 됨)", ""]
        for e in answered:
            lines.append(f"- **{e['title'][:50]}** — {e['answer']} ([공고]({e.get('url','')}))")
    lines += ["", "## 설문 패널(오늘 확인한 조건)", "", "| 패널 | 1건 단가 | 현금 출금 | 그 밖 |", "|---|---|---|---|"]
    for p in radar["panels"]:
        lines.append(f"| [{p['name']}]({p['site']}) | {p['per_survey'][:40]} | {p['cash_out'][:46]} | {p['other_out'][:40]} |")
    lines += ["", "## 출처 상태", ""]
    for s in radar["sources"]:
        lines.append(f"- {s['label']} — {'OK' if s['ok'] else '실패: ' + (s.get('error') or '')}"
                     f"{' · ' + str(s['found']) + '건' if s.get('found') else ''}")
    md = "\n".join(lines) + "\n"
    with open(path, "w", encoding="utf-8") as f:
        f.write(md)
    return path


def save(radar: dict) -> tuple[str, str, str]:
    os.makedirs(DATA, exist_ok=True)
    with open(OUT_FULL, "w", encoding="utf-8") as f:
        json.dump(radar, f, ensure_ascii=False, indent=2)
        f.write("\n")
    today = {"schema": 1, "date": radar["day"], "updated_at": radar["updated_at"],
             "stats": radar["stats"], "rule": radar["rule"],
             "top": radar["events"][:15], "panels": radar["panels"]}
    with open(OUT_TODAY, "w", encoding="utf-8") as f:
        json.dump(today, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return OUT_FULL, OUT_TODAY, write_markdown(radar)


def main() -> int:
    ap = argparse.ArgumentParser(description="쌀먹 레이더 — 0원 이벤트·설문 패널 자동 수집")
    ap.add_argument("--daily", action="store_true", help="수집 → data/survey-radar*.json + 오늘 목록 Markdown")
    ap.add_argument("--status", action="store_true", help="출처 응답 상태만")
    ap.add_argument("--panels", action="store_true", help="설문 패널 실측표")
    ap.add_argument("--top", type=int, default=10, help="상위 N건 출력")
    a = ap.parse_args()

    if a.panels:
        for p in PANELS:
            print(f"■ {p['name']} ({p['operator']}) {p['site']}")
            for k, v in p.items():
                if k not in ("name", "operator", "site"):
                    print(f"   {k}: {v}")
        return 0

    if a.status:
        for src in _SRC + _WATCH:
            body, err = fetch(src["url"])
            print(f"{'OK ' if body else 'ERR'} {src['key']:<11} {src['url']} {err}")
        return 0

    radar = collect()
    if a.daily:
        full, today, md = save(radar)
        st = radar["stats"]
        print(f"[radar] {radar['day']} 열린 {st['total_open']}건 · 무로그인 {st['no_login']} · 오늘마감 {st['due_today']} "
              f"· 2일내 {st['due_2days']} · 정답 {st['with_answer']}")
        for s in radar["sources"]:
            print(f"[src] {s['key']:<11} {'ok' if s['ok'] else 'fail ' + str(s.get('error'))[:60]} {s.get('found', 0)}건")
        print(f"[out] {os.path.relpath(full, ROOT)} · {os.path.relpath(today, ROOT)} · {os.path.relpath(md, ROOT)}")

    for i, e in enumerate(radar["events"][:max(1, a.top)], 1):
        d = e.get("days_left")
        wr = f"{e['winners']}/{e['participants']}" if e.get("participants") else (e.get("winners") or "-")
        print(f"{i:>2}. [{'오늘' if d == 0 else 'D-' + str(d) if isinstance(d, int) else '-'}] {e.get('host','')[:14]} | "
              f"{e.get('title','')[:52]} | {e.get('reward','')[:30]} | 당첨 {wr} | "
              f"{'무로그인' if e.get('no_login') else '로그인확인'} | 점수 {e.get('score')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
