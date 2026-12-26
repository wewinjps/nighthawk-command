#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎁 event_sweep(경품·기프티콘·후기 이벤트 자동 발굴) 회귀 검사.

2026-12-21 대표 지시 #56851 · 2026-12-26 대표 지시 #67781/#67804/#67815
  - 금액 하한 0원(무료·금액 미기재 포함), 등급 4단계, 카테고리 확대, 중복 제거, PII 0건
  - 자동 발굴(공개 목록 순차 조회)은 실패해도 원장을 깨지 않고 exit 0

사용: python3 scripts/test_event_sweep.py   (또는 python3 -m pytest scripts/test_event_sweep.py)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import event_sweep as ES  # noqa: E402

REG = ES.load_registry()
BY_ID = {it["id"]: it for it in REG["items"]}
TODAY = date(2026, 12, 26)

# 개인정보·시크릿 패턴 — 이 파일에는 실제 개인정보를 쓰지 않는다(일반 형식만 검사).
PII_PATTERNS = {
    "휴대폰": re.compile(r"(?<!\d)01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}(?!\d)"),
    "이메일": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"),
    "주민번호": re.compile(r"(?<!\d)\d{6}\s?-\s?\d{7}(?!\d)"),
    "계좌번호형": re.compile(r"(?<!\d)\d{3,4}-\d{3,4}-\d{4,6}(?!\d)"),
    "토큰": re.compile(r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}"),
}
PII_KEYS = {
    "phone", "mobile", "tel", "telephone", "email", "e-mail", "name", "realname",
    "resident", "rrn", "account", "bank_account", "address", "birthday",
}


def _pii_hits(text: str) -> list[str]:
    return [label for label, rx in PII_PATTERNS.items() if rx.search(text or "")]


def _pii_key_hits(obj, path: str = "") -> list[str]:
    out: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in PII_KEYS:
                out.append(f"{path}/{k}")
            out.extend(_pii_key_hits(v, f"{path}/{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(_pii_key_hits(v, f"{path}[{i}]"))
    return out


# ── 기존 회귀 (정책 변경에 맞춰 하한선만 0원으로) ─────────────────────────────
def test_registry_verify_passes() -> None:
    problems = ES.verify_registry(REG)
    assert problems == [], problems


def test_all_items_meet_min_value_and_official_url() -> None:
    for it in REG["items"]:
        ok, reasons = ES.qualifies(it)
        assert ok, f"{it['id']}: {reasons}"
        assert ES.to_int(it["value_krw"]) >= 0
        assert it["official_url"].startswith("https://")


def test_no_macro_bot_or_fake_review_flags() -> None:
    for it in REG["items"]:
        flags = set(it.get("risk_flags") or [])
        assert not (flags & ES.FORBIDDEN_FLAGS), f"{it['id']}: {flags}"
        if flags & ES.APPROVAL_FLAGS:
            assert it["requires_approval"] is True, it["id"]


def test_open_items_on_2026_12_21() -> None:
    items = ES.open_items(REG, date(2026, 12, 21))
    ids = [it["id"] for it in items]
    assert len(items) >= 5
    assert "daegu-shinsegae-10th-2026" in ids
    assert "mpm-national-recommendation-sentence-2026" in ids
    # 마감 오름차순 정렬
    deadlines = [ES.parse_date(it["deadline"]) for it in items]
    assert deadlines == sorted(deadlines)


def test_expired_items_leave_the_list() -> None:
    d_after_trial = [it["id"] for it in ES.open_items(REG, date(2026, 12, 24))]
    assert "damhyewon-scalp-lounge-trial-2026-12" not in d_after_trial

    d_new_year = [it["id"] for it in ES.open_items(REG, date(2027, 1, 5))]
    assert "daegu-shinsegae-10th-2026" not in d_new_year
    assert "hurom-megafesta-cart-2026" in d_new_year

    d_after_all = [it["id"] for it in ES.open_items(REG, date(2027, 1, 18))]
    assert d_after_all == []


def test_creative_draft_char_limits() -> None:
    item = BY_ID["mpm-national-recommendation-sentence-2026"]
    report = ES.draft_char_report(item)
    assert len(report) == 3
    assert all(r["ok"] for r in report), report
    # 300자 이내 · 20자 내외 기준
    by_label = {r["label"]: r for r in report}
    assert by_label["대표 문구 (20자 내외)"]["chars"] <= 25
    assert by_label["부가 문구 (50자 내외)"]["chars"] <= 60
    assert by_label["제안 사유 (300자 이내)"]["chars"] <= 300


def test_trial_review_notes_mention_disclosure() -> None:
    item = BY_ID["damhyewon-scalp-lounge-trial-2026-12"]
    assert "협찬" in item["draft"]["notes"]
    assert "실제로 써" in "".join(f["text"] for f in item["draft"]["fields"])


def test_skeleton_builder_for_creative_form() -> None:
    item = BY_ID["mpm-national-recommendation-sentence-2026"]
    sk = ES.build_skeleton(item)
    assert "대표 문구 (20자 내외)" in sk
    assert "부가 문구 (50자 내외)" in sk
    assert "제안 사유 (300자 이내)" in sk
    assert "작성 각도" in sk


def test_report_contains_drafts() -> None:
    text = ES.render_report(REG, date(2026, 12, 21))
    assert "맞춤 초안" in text
    assert "대구신세계" in text
    assert "인사혁신처" in text
    assert "담혜원" in text


def test_cli_verify_exit_code() -> None:
    r = subprocess.run(
        [sys.executable, os.path.join(HERE, "event_sweep.py"), "--today", "2026-12-21", "--verify"],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "검증 통과" in r.stdout


# ── 정책: 0원 하한선 · 4단계 등급 ─────────────────────────────────────────────
def test_policy_min_value_is_zero() -> None:
    assert ES.to_int(REG["policy"]["min_value_krw"]) == 0
    assert ES.DEFAULT_MIN_VALUE_KRW == 0
    assert [t["priority"] for t in ES.TIERS] == ["high", "medium", "normal", "low"]
    assert [t["label"] for t in ES.TIERS] == ["고액", "중액", "소액·기프티콘", "무료·금액미기재"]


def test_value_tier_four_levels() -> None:
    cases = [
        (50000, "고액", "high"),
        (120000, "고액", "high"),
        (49999, "중액", "medium"),
        (10000, "중액", "medium"),
        (9999, "소액·기프티콘", "normal"),
        (3000, "소액·기프티콘", "normal"),
        (1, "소액·기프티콘", "normal"),
        (0, "무료·금액미기재", "low"),
        (None, "무료·금액미기재", "low"),
        ("", "무료·금액미기재", "low"),
        ("5,000원", "소액·기프티콘", "normal"),
    ]
    for value, label, priority in cases:
        t = ES.value_tier(value)
        assert (t["label"], t["priority"]) == (label, priority), (value, t)


def test_zero_value_free_event_passes_with_benefit_evidence() -> None:
    base = {
        "id": "free-low-tier-test",
        "title": "무료 만족도 조사 이벤트",
        "organizer": "테스트기관",
        "category": "quiz",
        "value_krw": 0,
        "value_basis": "커피 기프티콘 100명 추첨(금액 미기재)",
        "deadline": "2026-12-31T23:59:00+09:00",
        "official_url": "https://example.com/event",
        "eligibility": "누구나",
        "how_to_enter": ["설문 참여"],
        "cost_krw": 0,
        "effort_minutes": 3,
        "risk_flags": [],
        "requires_approval": False,
        "approval_reason": "",
        "status": "open_verified",
        "verified_at": "2026-12-26",
        "verification_note": "테스트",
        "draft": {"fields": [{"label": "의견", "text": "좋았습니다."}]},
    }
    ok, reasons = ES.qualifies(base)
    assert ok, reasons
    assert ES.value_tier(base["value_krw"])["priority"] == "low"
    # 0원이지만 경품·혜택 근거가 없으면 거절
    no_benefit = {**base, "value_basis": "확인 필요"}
    ok2, reasons2 = ES.qualifies(no_benefit)
    assert not ok2 and any("혜택" in r for r in reasons2), reasons2
    # 후보도 같다 (0원 + 혜택 근거 있음 → 통과 / 없음 → 거절)
    cand = {
        "title": "무료 만족도 조사 이벤트",
        "organizer": "테스트기관",
        "url": "https://example.com/event",
        "value_krw": 0,
        "reward": "커피 기프티콘 (100명 추첨)",
        "deadline": "2026-12-31",
        "source": "nalmada",
        "source_urls": ["https://event.nalmada.net/"],
    }
    ok3, reasons3 = ES.qualify_candidate(cand, TODAY)
    assert ok3, reasons3
    ok4, reasons4 = ES.qualify_candidate({**cand, "reward": "경품 미공지"}, TODAY)
    assert not ok4 and any("혜택" in r for r in reasons4), reasons4


def test_qualify_candidate_accepts_and_rejects() -> None:
    good = {
        "title": "테스트 브랜드 연말 이벤트",
        "organizer": "테스트 브랜드",
        "official_url": "https://example.com/event",
        "value_krw": 120000,
        "deadline": "2026-12-30",
        "source_urls": ["https://news.example.com/a"],
    }
    ok, reasons = ES.qualify_candidate(good, date(2026, 12, 21))
    assert ok, reasons

    bad_cases = [
        ({**good, "official_url": "instagram.com/no-scheme"}, "URL"),
        ({**good, "entry_fee_krw": 5000}, "참가비"),
        ({**good, "shipping_fee_krw": 3000}, "배송비"),
        ({**good, "shipping_fee_required": True}, "배송비"),
        ({**good, "risk_flags": ["sensitive_info"]}, "민감정보"),
        ({**good, "sensitive_info_required": True}, "민감정보"),
        ({**good, "deadline": "2026-12-01"}, "마감"),
        ({**good, "source_urls": []}, "출처"),
        ({**good, "risk_flags": ["macro_or_bot"]}, "금지"),
        ({**good, "macro": True}, "매크로"),
        ({**good, "fake_review": True}, "허위"),
        ({**good, "review_without_use": True}, "허위"),
        ({**good, "spam": True}, "스팸"),
        ({**good, "official": False}, "공식"),
        ({**good, "value_krw": 0, "reward": ""}, "혜택"),
        ({**good, "value_krw": -1}, "미만"),
    ]
    for cand, keyword in bad_cases:
        ok2, reasons2 = ES.qualify_candidate(cand, date(2026, 12, 21))
        assert not ok2, keyword
        assert any(keyword in r for r in reasons2), (keyword, reasons2)


def test_verify_catches_zero_value_no_benefit_and_macro() -> None:
    broken = {
        "version": 2,
        "policy": {"min_value_krw": 0, "forbidden_risk_flags": ["macro_or_bot"]},
        "categories": dict(REG["categories"]),
        "items": [
            {
                **BY_ID["daegu-shinsegae-10th-2026"],
                "id": "broken-zero-no-benefit",
                "value_krw": 0,
                "value_basis": "확인 필요",
                "value_short": "",
                "prizes": [],
                "tier": "무료·금액미기재",
                "priority": "low",
                "risk_flags": ["macro_or_bot", "sns_comment"],
                "requires_approval": False,
            }
        ],
    }
    problems = ES.verify_registry(broken, date(2026, 12, 21))
    blob = "\n".join(problems)
    assert "혜택" in blob
    assert "금지 플래그" in blob
    assert "requires_approval" in blob


def test_verify_catches_paid_shipping_and_sensitive() -> None:
    base = BY_ID["daegu-shinsegae-10th-2026"]
    for patch, keyword in (
        ({"cost_krw": 1000}, "참가비"),
        ({"shipping_fee_krw": 3000}, "배송비"),
        ({"sensitive_fields": ["주민번호"]}, "민감정보"),
        ({"value_krw": -5}, "미만"),
    ):
        broken = {
            "version": 2,
            "policy": {"min_value_krw": 0},
            "categories": dict(REG["categories"]),
            "items": [{**base, "id": "broken-x", **patch}],
        }
        blob = "\n".join(ES.verify_registry(broken, date(2026, 12, 21)))
        assert keyword in blob, (patch, blob)


# ── 카테고리 분류 ─────────────────────────────────────────────────────────────
def test_category_classification() -> None:
    cases = [
        ("스타벅스 기프티콘 선착순 지급 이벤트", "free_gifticon"),
        ("올리브영 무료 쿠폰 배포", "free_gifticon"),
        ("대한LPG협회 운전자 후기 이벤트", "review_event"),
        ("신제품 구매 후기 작성 이벤트", "review_event"),
        ("화장품 체험단 모집", "trial_review"),
        ("브랜드 연말 경품 이벤트", "giveaway"),
        ("신년맞이 응모전", "giveaway"),
        ("한국은행 웹진 퀴즈 이벤트", "quiz"),
        ("시민 만족도 설문조사", "quiz"),
        ("국민투표 이벤트", "quiz"),
        ("인스타그램 댓글 이벤트", "sns_comment"),
        ("카카오톡 채널 친구 추가 이벤트", "sns_comment"),
        ("휴롬 장바구니 이벤트", "shopping_cart_event"),
        ("매장 방문 적립 이벤트", "visit_event"),
        ("앱 출석체크 이벤트", "app_event"),
        ("브랜드 캐릭터 네이밍 공모", "creative_form"),
        ("겨울 사연 공모전", "creative_form"),
    ]
    for title, expected in cases:
        assert ES.classify_category(title) == expected, (title, ES.classify_category(title))
    # 모든 분류 결과는 categories 에 등록돼 있어야 한다
    for c in REG.get("candidates") or []:
        assert c["category"] in REG["categories"], (c["id"], c["category"])
    for k in ("giveaway", "quiz", "free_gifticon", "review_event"):
        assert k in REG["categories"]


# ── 중복 제거 ────────────────────────────────────────────────────────────────
def test_normalize_url_and_title() -> None:
    assert ES.normalize_url("https://www.Example.com/event/?utm_source=x&b=2&a=1#frag") == \
        ES.normalize_url("http://example.com/event?a=1&b=2")
    assert ES.normalize_url("https://form.naver.com/response/ABC/") == ES.normalize_url("https://form.naver.com/response/ABC")
    assert ES.normalize_url("") == ""
    assert ES.normalize_title("[이벤트]  테스트 퀴즈 이벤트!") == "이벤트테스트퀴즈이벤트"
    assert "테스트퀴즈" in ES.title_keys("테스트 퀴즈 이벤트")
    assert ES.title_keys("테스트 퀴즈 이벤트") & ES.title_keys("테스트 퀴즈")


def test_dedupe_against_index_and_seen_events() -> None:
    idx = ES.build_dedupe_index(REG, TODAY)
    seen = (REG.get("seen_events") or [])
    assert len(seen) >= 20
    ev = next(e for e in seen if e.get("url"))
    # 같은 URL(추적 파라미터 붙음) → 중복
    c1 = {"title": "전혀 다른 제목", "url": ev["url"] + "?utm_source=feed", "organizer": "x", "link_kind": "official"}
    assert ES.duplicate_reason_against_index(c1, idx) == "url"
    # 같은 제목(기호·접미사 차이) → 중복
    c2 = {"title": ev["title"] + " 이벤트", "url": "https://new.example.com/other", "organizer": "x", "link_kind": "official"}
    assert ES.duplicate_reason_against_index(c2, idx) == "title"
    # 검증 원장 항목과 제목 중복 → 중복
    c3 = {"title": "대구신세계 개점 10주년 축하 댓글 이벤트", "url": "https://new.example.com/y", "organizer": "x", "link_kind": "official"}
    assert ES.duplicate_reason_against_index(c3, idx) == "title"
    # 최근(10일) 본 이벤트와 같은 주최(기관명 일치) → organizer 중복 (집계 페이지든 공식 링크든)
    c4 = {"title": "완전 새 이벤트", "url": "https://freeticket.co.kr/deal/xyz", "organizer": "진천군", "link_kind": "aggregator"}
    assert ES.duplicate_reason_against_index(c4, idx) == "organizer"
    c4b = {"title": "완전 새 이벤트2", "url": "https://fresh.example.com/official-x", "organizer": "진천군", "link_kind": "official"}
    assert ES.duplicate_reason_against_index(c4b, idx) == "organizer"
    # 새 항목 → 중복 아님
    c5 = {"title": "완전히 새로운 이벤트 999", "url": "https://fresh.example.com/new-event", "organizer": "새주최", "link_kind": "official"}
    assert ES.duplicate_reason_against_index(c5, idx) == ""


def test_seen_events_reflect_notes_12_24_to_12_26() -> None:
    seen = REG.get("seen_events") or []
    assert len(seen) >= 20
    for ev in seen:
        assert set(ev.keys()) <= {"title", "url", "status", "date"}, ev
        assert ev["status"] in ("submitted_or_seen", "excluded"), ev
        assert ES.parse_date(ev["date"]) is not None
        assert ev["date"] in ("2026-12-24", "2026-12-25", "2026-12-26"), ev["date"]
    titles = " ".join(e["title"] for e in seen)
    for must in ("한국농어촌공사", "제주관광공사", "수달코리아", "전력퀴즈", "한박웃음", "지역정보화 152호"):
        assert must in titles, must
    assert any(e["status"] == "excluded" for e in seen)
    assert any(e["status"] == "submitted_or_seen" for e in seen)


# ── 개인정보 0건 ──────────────────────────────────────────────────────────────
def test_zero_pii_in_registry_and_candidates() -> None:
    blob = json.dumps(REG, ensure_ascii=False)
    hits = _pii_hits(blob)
    assert hits == [], hits
    assert _pii_key_hits(REG) == []
    for it in REG.get("items") or []:
        assert _pii_hits(json.dumps(it, ensure_ascii=False)) == [], it.get("id")
    for c in REG.get("candidates") or []:
        assert _pii_hits(json.dumps(c, ensure_ascii=False)) == [], c.get("id")
    for ev in REG.get("seen_events") or []:
        assert _pii_hits(json.dumps(ev, ensure_ascii=False)) == [], ev.get("title")
        assert set(ev.keys()) <= set(ES.SEEN_EVENT_KEYS), ev


# ── 자동 발굴: 파서 · 필터 · 중복 · 멱등 · 오프라인 ─────────────────────────────
SSULBOX_HTML = """<html><body>
<article class="ev-card" data-deadline="2026-12-30T23:59:00+09:00" data-winners="10" data-oneclick="1">
  <h3 class="ev-card__title"><a href="https://form.naver.com/response/TESTAAA">테스트기관 연말 퀴즈 이벤트</a></h3>
  <span class="ev-host">테스트기관</span>
  <div><dt>경품</dt><dd>모바일 상품권 5,000원 10명</dd></div>
  <div><dt>준비</dt><dd>로그인 불필요</dd></div>
</article>
<article class="ev-card" data-deadline="2026-12-30T23:59:00+09:00" data-winners="5">
  <h3 class="ev-card__title"><a href="https://example.com/paid">유료 참가비 이벤트</a></h3>
  <span class="ev-host">유료브랜드</span>
  <div><dt>경품</dt><dd>참가비 5,000원 · 상품권 1만원</dd></div>
</article>
<article class="ev-card" data-deadline="2026-12-30T23:59:00+09:00" data-winners="5">
  <h3 class="ev-card__title"><a href="https://example.com/unknown">경품 미공지 설문</a></h3>
  <span class="ev-host">테스트기관2</span>
  <div><dt>경품</dt><dd>선물 품목 공지에 없음</dd></div>
</article>
<article class="ev-card" data-deadline="2026-12-30T23:59:00+09:00" data-winners="5">
  <h3 class="ev-card__title"><a href="https://form.naver.com/response/SEENX">이미 응모한 이벤트</a></h3>
  <span class="ev-host">테스트기관3</span>
  <div><dt>경품</dt><dd>네이버페이 3천원 5명</dd></div>
</article>
</body></html>"""

NALMADA_HTML = """<html><body><ul>
<li><article>
  <h2>테스트 브랜드 연말 경품 이벤트</h2>
  <p class="meta">테스트 브랜드 · 무로그인 · 마감 2026. 12. 30. 23:59</p>
  <p class="reward">경품·시상: 스타벅스 5만 원권 (3명 추첨)</p>
  <p class="tip">로그인 없이 참여 가능</p>
  <p class="answer">확인된 정답: 정답은 ②</p>
  <a href="https://example.com/brand-event">공식 공고</a>
</article></li>
<li><article>
  <h2>테스트기관 연말 퀴즈 이벤트</h2>
  <p class="meta">테스트기관 · 마감 2026. 12. 30. 23:59</p>
  <p class="reward">경품·시상: 모바일 상품권 5,000원 10명</p>
  <a href="https://form.naver.com/response/TESTAAA">공식 공고</a>
</article></li>
<li><article>
  <h2>테스트 협회 만족도 조사</h2>
  <p class="meta">테스트 협회 · 마감 2026. 12. 30. 23:59</p>
  <p class="reward">경품·시상: 커피 기프티콘 (100명 추첨)</p>
  <a href="https://example.com/survey">공식 공고</a>
</article></li>
</ul></body></html>"""

FREETICKET_HTML = """<html><body>
<article class="deal deal-row" data-deal="x" data-winners="5" data-pop="10" data-ends="2026-12-30T00:00:00+09:00">
  <p class="organizer">테스트브랜드<span class="tag new"></span></p>
  <h3 class="benefit"><a href="/deal/test-1man/">네이버페이 1만 원권</a></h3>
  <p class="row-steps">인스타그램 팔로우 후 댓글 작성</p>
  <div><dt>경품</dt><dd>네이버페이 1만 원권 5명</dd></div>
</article>
<article class="deal deal-row" data-deal="y" data-winners="5" data-pop="10" data-ends="2026-12-30T00:00:00+09:00">
  <p class="organizer">테스트브랜드2<span></span></p>
  <h3 class="benefit"><a href="/deal/test-2/">배송비 요구 이벤트</a></h3>
  <p class="row-steps">배송비 3,000원 별도</p>
  <div><dt>경품</dt><dd>사은품 1만 원</dd></div>
</article>
</body></html>"""


def _fake_fetch(mapping: dict):
    def _f(url: str):
        if url in mapping:
            return mapping[url], ""
        return "", "HTTP 403"
    return _f


def _fresh_registry() -> dict:
    return {
        "version": 2,
        "policy": {"min_value_krw": 0, "forbidden_risk_flags": ["macro_or_bot", "multi_account", "fake_review", "unverified_operator"]},
        "categories": dict(REG["categories"]),
        "items": json.loads(json.dumps(REG["items"], ensure_ascii=False)),
        "seen_events": [
            {"title": "이미 응모한 이벤트", "url": "https://form.naver.com/response/SEENX", "status": "submitted_or_seen", "date": "2026-12-25"}
        ],
        "candidates": [],
    }


def _run_with_fixtures():
    mapping = {
        "https://ssulbox.com/events/": SSULBOX_HTML,
        "https://event.nalmada.net/": NALMADA_HTML,
        "https://freeticket.co.kr/c/giftcard/": FREETICKET_HTML,
    }
    orig = ES.fetch_url
    ES.fetch_url = _fake_fetch(mapping)
    try:
        with tempfile.TemporaryDirectory() as td:
            rp = os.path.join(td, "event-opportunities.json")
            sp = os.path.join(td, "event-sweep-status.json")
            reg = _fresh_registry()
            ES.write_json(rp, reg)
            out, status = ES.run_discovery(reg, TODAY, reg_path=rp, status_path=sp)
            reloaded = json.load(open(rp, encoding="utf-8"))
            status_on_disk = json.load(open(sp, encoding="utf-8"))
            # 멱등성: 같은 상태로 한 번 더
            out2, status2 = ES.run_discovery(reloaded, TODAY, reg_path=rp, status_path=sp)
            return out, status, reloaded, status_on_disk, out2, status2
    finally:
        ES.fetch_url = orig


def test_parsers_fixtures() -> None:
    ss = ES.parse_ssulbox(SSULBOX_HTML, "https://ssulbox.com")
    assert len(ss) == 4
    assert ss[0]["title"] == "테스트기관 연말 퀴즈 이벤트"
    assert ss[0]["organizer"] == "테스트기관"
    assert ss[0]["url"] == "https://form.naver.com/response/TESTAAA"
    assert ss[0]["no_login"] is True
    assert ss[0]["deadline"].startswith("2026-12-30")

    na = ES.parse_nalmada(NALMADA_HTML, "https://event.nalmada.net")
    assert len(na) == 3
    assert na[0]["title"] == "테스트 브랜드 연말 경품 이벤트"
    assert na[0]["organizer"] == "테스트 브랜드"
    assert "5만 원권" in na[0]["reward"]
    assert "정답" in na[0]["answer"]
    assert na[0]["deadline"] == "2026-12-30"

    fr = ES.parse_freeticket(FREETICKET_HTML, "https://freeticket.co.kr")
    assert len(fr) == 2
    assert fr[0]["url"] == "https://freeticket.co.kr/deal/test-1man/"
    assert fr[0]["organizer"] == "테스트브랜드"
    assert fr[0]["title"] == "네이버페이 1만 원권"


def test_discovery_filters_dupes_classifies_and_writes() -> None:
    out, status, reloaded, status_on_disk, _, _ = _run_with_fixtures()
    assert status["status"] == "ok", status
    assert status["changed"] is True
    titles = {c["title"] for c in reloaded["candidates"]}
    # 통과: ssulbox 퀴즈 / nalmada 고액 경품 / nalmada 만족도 조사(0원·금액미기재) / freeticket 1만원권(집계 페이지)
    assert "테스트기관 연말 퀴즈 이벤트" in titles
    assert "테스트 브랜드 연말 경품 이벤트" in titles
    assert "테스트 협회 만족도 조사" in titles
    assert any("테스트브랜드" in t and "네이버페이 1만 원권" in t for t in titles)
    # 제외: 참가비·경품 미공지·이미 응모(seen)·중복(ssulbox/nalmada 같은 이벤트)·배송비
    assert "유료 참가비 이벤트" not in titles
    assert "경품 미공지 설문" not in titles
    assert "이미 응모한 이벤트" not in titles
    assert "테스트브랜드2 — 배송비 요구 이벤트" not in titles
    assert len(reloaded["candidates"]) == 4, [c["title"] for c in reloaded["candidates"]]

    by_title = {c["title"]: c for c in reloaded["candidates"]}
    quiz = by_title["테스트기관 연말 퀴즈 이벤트"]
    assert quiz["category"] == "quiz"
    assert quiz["priority"] == "normal" and quiz["value_krw"] == 5000
    assert quiz["link_kind"] == "official"
    assert quiz["requires_approval"] is True and quiz["status"] == "discovered"
    assert quiz["draft_hint"]

    high = by_title["테스트 브랜드 연말 경품 이벤트"]
    assert high["priority"] == "high" and high["value_krw"] == 50000
    assert "정답" in high["draft_hint"]          # nalmada 정답 힌트 포함
    assert high["link_kind"] == "official"

    low = by_title["테스트 협회 만족도 조사"]
    assert low["category"] == "quiz"
    assert low["priority"] == "low" and low["value_krw"] == 0
    assert low["tier"] == "무료·금액미기재"

    agg = next(c for c in reloaded["candidates"] if c["link_kind"] == "aggregator")
    assert agg["priority"] == "medium"           # 1만 원
    assert agg["source"] == "freeticket"

    # 중복·필터 카운트
    assert status["counts"]["duplicates"] >= 2   # seen 1 + ssulbox/nalmada 교차 1
    assert status["counts"]["filtered"] >= 3     # 유료·경품미공지·배송비
    assert reloaded["updated_at"] == out["updated_at"]
    assert status_on_disk["last_run_date"] == TODAY.isoformat()
    # 검증 함수도 통과해야 한다(후보 포함)
    assert ES.verify_registry(reloaded, TODAY) == []


def test_discovery_is_idempotent_and_preserves_first_seen() -> None:
    _, _, reloaded, _, out2, status2 = _run_with_fixtures()
    assert status2["changed"] is False, status2
    assert out2["candidates"] == reloaded["candidates"]
    # first_seen 보존
    assert all(c["first_seen"] == TODAY.isoformat() for c in out2["candidates"])


def test_discovery_offline_keeps_registry_intact() -> None:
    orig = ES.fetch_url
    ES.fetch_url = lambda url: ("", "URLError: offline")
    try:
        with tempfile.TemporaryDirectory() as td:
            rp = os.path.join(td, "event-opportunities.json")
            sp = os.path.join(td, "event-sweep-status.json")
            reg = _fresh_registry()
            reg["candidates"] = [{
                "id": "cand-old", "title": "기존 후보", "organizer": "기존", "category": "quiz",
                "value_krw": 5000, "tier": "소액·기프티콘", "priority": "normal", "reward": "커피 5천원",
                "deadline": "2026-12-30", "url": "https://example.com/old", "source": "ssulbox",
                "source_url": "https://ssulbox.com/events/", "link_kind": "official", "risk_flags": [],
                "requires_approval": True, "approval_reason": "x", "status": "discovered",
                "draft_hint": "x", "verification_note": "x", "first_seen": "2026-12-25",
            }]
            ES.write_json(rp, reg)
            out, status = ES.run_discovery(reg, TODAY, reg_path=rp, status_path=sp)
            assert status["status"] == "offline"
            assert status["changed"] is False
            assert out["candidates"] == reg["candidates"]      # 기존 후보 보존
            assert json.load(open(rp, encoding="utf-8")) == reg  # 원장 파일 안 건드림
            assert os.path.exists(sp)                           # 상태는 기록
    finally:
        ES.fetch_url = orig


def test_candidates_are_approval_only_with_valid_tier() -> None:
    for c in REG.get("candidates") or []:
        assert c["status"] == "discovered"
        assert c["requires_approval"] is True
        flags = set(c.get("risk_flags") or [])
        assert not (flags & ES.FORBIDDEN_FLAGS), c["id"]
        t = ES.value_tier(c["value_krw"])
        assert (c["tier"], c["priority"]) == (t["label"], t["priority"]), c["id"]
        dl = ES.parse_date(c["deadline"])
        assert dl is not None
        assert c["url"].startswith("http")
        assert c["source"] in {s["key"] for s in ES.SOURCES}


if __name__ == "__main__":
    names = [n for n in sorted(globals()) if n.startswith("test_") and callable(globals()[n])]
    failed = 0
    for n in names:
        try:
            globals()[n]()
            print(f"  ✅ {n}")
        except AssertionError as e:  # pragma: no cover
            failed += 1
            print(f"  ❌ {n}: {e}")
        except Exception as e:  # pragma: no cover
            failed += 1
            print(f"  💥 {n}: {type(e).__name__}: {e}")
    print(f"\n{len(names) - failed}/{len(names)} 통과")
    raise SystemExit(1 if failed else 0)
