#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""8대 수익 사냥꾼 데스크 회귀 시험 — 네트워크 0회.

실행
    python3 scripts/test_revenue_desk.py
    python3 -m unittest scripts/test_revenue_desk.py -v

무엇을 보는가 (데스크가 '빈 목록 보고'로 무너지지 않는지)
  1. 역할 8개·달러 채널 7곳이 하나도 빠지지 않는다.
  2. 채널은 회차마다 3곳씩 돌고, 7회차면 7곳이 모두 나온다(같은 곳만 반복하지 않는다).
  3. 카드마다 '사람이 눌러야 하는 것'과 '위험·금지'가 붙는다(지갑·계정을 자동으로 만들지 않는다).
  4. 확정 액션은 최대 5건이고, 차단 사유가 있는 액션은 확정으로 올라가지 않는다.
  5. 금칙 문구(보장형 수익 표현)와 대표 개인정보가 검사에서 실제로 걸린다.
  6. 같은 회차를 두 번 만들면 같은 결과가 나온다(재현 가능).
"""
from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import revenue_desk as RD          # noqa: E402


class DeskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.now = datetime(2026, 12, 15, 6, 40, tzinfo=RD.KST)
        cls.doc = RD.build(slot=42, now=cls.now)

    # 1) 구성
    def test_roles_eight(self) -> None:
        self.assertEqual(len(self.doc["roles"]), 8)
        self.assertEqual([r["key"] for r in self.doc["roles"]], RD.ROLE_KEYS)

    def test_venues_seven(self) -> None:
        self.assertEqual(len(self.doc["venues"]), 7)
        self.assertEqual([v["key"] for v in self.doc["venues"]], RD.VENUE_KEYS)
        for v in self.doc["venues"]:
            self.assertTrue(v["url"].startswith("https://"))
            self.assertTrue(v["verified_at"])
            self.assertTrue(v["first_step"])
            self.assertTrue(v["source"].startswith("https://"))

    def test_checks_pass(self) -> None:
        self.assertTrue(self.doc["checks"]["ok"], self.doc["checks"]["violations"])

    # 2) 회차 회전
    def test_cards_rotate(self) -> None:
        seen = []
        for slot in range(7):
            cards = RD.build_venue_cards(slot, self.now)
            self.assertEqual(len(cards), RD.CARDS_PER_RUN)
            seen.extend(c["venue_key"] for c in cards)
        self.assertEqual(set(seen), set(RD.VENUE_KEYS), "7회차 안에 7곳이 다 나와야 한다")

    def test_cards_have_human_and_risk(self) -> None:
        for c in RD.build_venue_cards(0, self.now):
            self.assertTrue(c["needs_human"], c["title"])
            self.assertTrue(c["risk"], c["title"])
            self.assertIn("사람이 눌러야 하는 것", c["body"])
            self.assertIn("위험·금지", c["body"])
            self.assertTrue(c["cta"][0]["url"].startswith("https://"))

    # 3) 0원 원칙
    def test_join_is_free(self) -> None:
        for v in RD.VENUES:
            joined = str(v["join"])
            self.assertNotRegex(joined, r"가입비|등록비\s*\d", v["name"])
            self.assertTrue(v["fee"], v["name"])

    # 4) HEAD — 확정은 최대 5건, 차단된 것은 확정 아님
    def test_head_cap(self) -> None:
        h = self.doc["head"]
        self.assertLessEqual(len(h["confirmed"]), 5)
        for a in h["confirmed"]:
            self.assertFalse(a["blocked_by"], a["action"])
            self.assertTrue(a["next"])
            self.assertTrue(a["who"])
        for a in h["waiting_human"]:
            self.assertTrue(a["blocked_by"], a["action"])

    def test_head_catches_fake_confirm(self) -> None:
        doc = RD.build(slot=42, now=self.now)
        doc["head"]["confirmed"] = [{"venue": "x", "action": "제출", "who": "자동",
                                     "next": "제출", "blocked_by": "지갑 없음"}]
        bad = RD.validate_doc(doc)
        self.assertTrue([b for b in bad if b["rule"] == "head_fake_ok"], bad)

    # 5) 금칙·개인정보 검사가 실제로 작동하는가
    def test_banned_claim_detected(self) -> None:
        doc = RD.build(slot=42, now=self.now)
        doc["note"] = "이 채널은 수익 보장입니다"
        bad = RD.validate_doc(doc)
        self.assertTrue([b for b in bad if b["rule"] == "banned_claim"], bad)

    def test_personal_info_detected(self) -> None:
        doc = RD.build(slot=42, now=self.now)
        doc["note"] = "문의 010-9101-3262"
        bad = RD.validate_doc(doc)
        self.assertTrue([b for b in bad if b["rule"] == "banned_content"], bad)

    def test_missing_venue_detected(self) -> None:
        doc = RD.build(slot=42, now=self.now)
        doc["venues"] = doc["venues"][:-1]
        bad = RD.validate_doc(doc)
        self.assertTrue([b for b in bad if b["rule"] == "venues_count"], bad)

    # 6) 재현성
    def test_deterministic(self) -> None:
        a = RD.build(slot=7, now=self.now)
        b = RD.build(slot=7, now=self.now)
        self.assertEqual(a["totals"], b["totals"])
        self.assertEqual([c["venue_key"] for c in a["cards"]], [c["venue_key"] for c in b["cards"]])

    # 7) 화면이 읽는 필드
    def test_ui_fields(self) -> None:
        for r in self.doc["roles"]:
            for f in ("key", "name", "emoji", "now", "state", "rule", "kpi"):
                self.assertIn(f, r)
            self.assertIn(r["state"], ("ok", "warn"))
        for v in self.doc["venues"]:
            self.assertIn("this_run", v)
        self.assertEqual(sum(1 for v in self.doc["venues"] if v["this_run"]), RD.CARDS_PER_RUN)


if __name__ == "__main__":
    unittest.main(verbosity=2)
