#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎁 event_sweep(고액 경품·공식 이벤트·실사용 체험단) 회귀 검사 — 2026-12-21 대표 지시 #56851.

사용: python3 scripts/test_event_sweep.py   (또는 python3 -m pytest scripts/test_event_sweep.py)
"""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import event_sweep as ES  # noqa: E402

REG = ES.load_registry()
BY_ID = {it["id"]: it for it in REG["items"]}


def test_registry_verify_passes() -> None:
    problems = ES.verify_registry(REG)
    assert problems == [], problems


def test_all_items_meet_min_value_and_official_url() -> None:
    for it in REG["items"]:
        ok, reasons = ES.qualifies(it)
        assert ok, f"{it['id']}: {reasons}"
        assert it["value_krw"] >= 50000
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
        ({**good, "value_krw": 3000}, "미만"),
        ({**good, "official_url": "instagram.com/no-scheme"}, "URL"),
        ({**good, "entry_fee_krw": 5000}, "참가비"),
        ({**good, "deadline": "2026-12-01"}, "마감"),
        ({**good, "source_urls": []}, "출처"),
        ({**good, "risk_flags": ["macro_or_bot"]}, "금지"),
        ({**good, "fake_review": True}, "허위"),
        ({**good, "spam": True}, "스팸"),
    ]
    for cand, keyword in bad_cases:
        ok2, reasons2 = ES.qualify_candidate(cand, date(2026, 12, 21))
        assert not ok2, keyword
        assert any(keyword in r for r in reasons2), (keyword, reasons2)


def test_verify_catches_low_value_and_macro() -> None:
    broken = {
        "version": 1,
        "policy": {"min_value_krw": 50000, "forbidden_risk_flags": ["macro_or_bot"]},
        "categories": dict(REG["categories"]),
        "items": [
            {
                **BY_ID["daegu-shinsegae-10th-2026"],
                "id": "broken-low-value",
                "value_krw": 1000,
                "risk_flags": ["macro_or_bot", "sns_comment"],
                "requires_approval": False,
            }
        ],
    }
    problems = ES.verify_registry(broken)
    blob = "\n".join(problems)
    assert "미만" in blob
    assert "금지 플래그" in blob
    assert "requires_approval" in blob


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
