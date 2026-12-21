#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🏢 10개 무인수익센터 · 1,000개 업무 파이프라인 회귀 시험 — 네트워크 0회.

실행
    python3 scripts/test_revenue_centers.py
    python3 -m unittest scripts/test_revenue_centers.py -v

무엇을 보는가
  1. 1,000개 업무 카탈로그(10센터 × 100) · 가중치 합 100 · 판정/게이트 경계
  2. 수익성 Scoring 가중합·순이익/시간·수익성 지수 공식
  3. 로컬 실데이터(공모전 카드·쇼츠/릴스 큐)가 점수화돼 정예 Queue·승인함에 올라온다
  4. 다중 검수 → 90/95 게이트 · 권리 불명은 반려
  5. 승인/보완/반려 · verified만 actual_revenue 합산 · 공개 저장 파일에 내부 메모 0건
  6. 통합 품질 게이트가 기존 노하우(contest_echo·marketing_audit·viral_reels_engine·yt_channels)와 연결된다
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import revenue_centers as RC          # noqa: E402


class RevenueCentersTest(unittest.TestCase):
    def test_catalog_1000(self):
        cat = RC.catalog()
        self.assertEqual(len(cat["centers"]), 10)
        self.assertEqual(sum(c["task_count"] for c in cat["centers"]), 1000)
        self.assertTrue(all(c["task_count"] == 100 for c in cat["centers"]))
        self.assertEqual(RC.task_of(2, 101), "나라장터 물품입찰")
        self.assertEqual(RC.task_of(1, 100), "고상금 국제공모전")
        self.assertEqual(sum(RC.WEIGHTS.values()), 100)
        hubs = {c["no"]: c["echo_hub"] for c in cat["centers"]}
        self.assertEqual(hubs, {1: 2, 2: 6, 3: 5, 4: 1, 5: 10, 6: 9, 7: 7, 8: 3, 9: 8, 10: 4})

    def test_scoring_and_boundaries(self):
        s = RC.score_opportunity({"expected_revenue": 10_000_000, "success_probability": 0.5, "repeatability": 0.5,
                                  "ai_cost": 0, "human_minutes": 60, "competition": 0.5, "sellability": 0.5,
                                  "automation": 0.5, "market": 0.5, "scalability": 0.5})
        self.assertEqual(s["subscores"]["expected_revenue"], 87.5)
        self.assertEqual(s["subscores"]["production_cost"], 100.0)
        self.assertEqual(s["os"], round((87.5 * 25 + 50 * 20 + 50 * 10 + 100 * 10 + 50 * 10 + 50 * 10 + 50 * 5 + 50 * 5 + 50 * 5) / 100, 1))
        self.assertEqual(s["expected_profit"], 5_000_000)
        self.assertEqual(s["net_profit_per_hour"], 5_000_000)
        self.assertEqual(s["formula_index"], 2_500_000.0)
        self.assertEqual(RC.verdict_of(90)["key"], "execute_now")
        self.assertEqual(RC.verdict_of(79.9)["key"], "queued")
        self.assertEqual(RC.verdict_of(59.9)["key"], "discard")
        self.assertTrue(RC.gate_of(95)["passed"] and RC.gate_of(90)["passed"] and not RC.gate_of(89.9)["passed"])
        bad = RC.score_opportunity({"expected_revenue": 1000, "success_probability": 0.5, "production_cost": 5000})
        self.assertEqual(bad["subscores"]["production_cost"], 0.0)
        self.assertLess(bad["expected_profit"], 0)

    def test_local_scan_review_inbox(self):
        st = RC.empty_state()
        rc = RC.scan_local_contests(st)
        self.assertGreaterEqual(rc["fetched"], 1)
        rc2 = RC.scan_local_content(st)
        self.assertGreaterEqual(rc2["fetched"], 1)
        RC.seed_catalog(st)
        RC.select_elite(st)
        n = RC.auto_review(st)
        self.assertGreaterEqual(n, 1)
        inbox = [o for o in st["opportunities"].values() if o.get("status") == "awaiting_approval"]
        self.assertGreaterEqual(len(inbox), 1)
        self.assertTrue(any(o["center"] == 1 for o in inbox))
        self.assertTrue(any(o["center"] == 2 and o.get("human_required") for o in inbox))
        top_c1 = sorted([o for o in st["opportunities"].values() if o["center"] == 1], key=lambda o: -o["os"])[0]
        self.assertGreaterEqual(top_c1["gate_score"], 80)
        self.assertEqual(top_c1["verify_basis"], "verified_source")
        self.assertGreaterEqual(len(top_c1["review"]["critics"]), 4)
        self.assertLessEqual(len(st["elite_ids"]), 30)

    def test_bad_rights_rejected(self):
        st = RC.empty_state()
        opp, _ = RC.upsert(st, {"id": "bad", "center": 1, "task_no": 1, "title": "권리 양도형", "expected_revenue": 5_000_000,
                                "success_probability": 0.5, "repeatability": 0.4, "human_minutes": 60, "competition": 0.5,
                                "sellability": 0.5, "automation": 0.6, "market": 0.5, "scalability": 0.5,
                                "rights_ok": False, "fee_krw": 10000, "source_url": "https://example.test"})
        res = RC.review(st, opp["id"])
        self.assertEqual(res["review"]["decision"], "rejected")
        self.assertFalse(res["review"]["critics"][2]["pass"])

    def test_decision_revenue_and_public_state(self):
        st = RC.empty_state()
        RC.scan_local_contests(st)
        RC.scan_local_content(st)
        RC.seed_catalog(st)
        RC.select_elite(st)
        RC.auto_review(st)
        tmp = tempfile.mkdtemp(prefix="rc_nh_test_")
        path = os.path.join(tmp, "revenue-centers.json")
        RC.save_state(st, path)
        state = RC.load_state(path)
        inbox = [o for o in state["opportunities"].values() if o.get("status") == "awaiting_approval"]
        a, b, c = inbox[0]["id"], inbox[1]["id"], inbox[2]["id"]
        self.assertEqual(RC.decide(a, "승인", path=path)["status"], "approved")
        self.assertEqual(RC.decide(b, "보완", path=path)["status"], "revise_requested")
        self.assertEqual(RC.decide(c, "반려", path=path)["status"], "rejected")
        self.assertFalse(RC.decide(a, "??", path=path)["ok"])
        r1 = RC.record_revenue(a, 500000, verified=False, path=path)
        self.assertEqual(r1["actual_revenue"], 0)
        self.assertEqual(r1["pending_revenue"], 500000)
        r2 = RC.record_revenue(a, 1200000, verified=True, path=path)
        self.assertEqual(r2["actual_revenue"], 1200000)
        self.assertFalse(RC.record_revenue(a, -1, path=path)["ok"])
        saved = RC.load_state(path)
        self.assertNotIn("note", saved["opportunities"][a])
        k = RC.kpi(saved)
        self.assertEqual(k["actual_revenue"], 1200000)
        self.assertEqual(k["pending_revenue"], 500000)
        self.assertGreaterEqual(k["approved"], 1)
        self.assertEqual(k["revenue_realized"], 1)
        snap = RC.snapshot(saved)
        self.assertEqual(len(snap["centers"]), 10)
        self.assertEqual(snap["kpi"]["tasks_total"], 1000)

    def test_unified_quality_gate_links(self):
        """기존 4대 품질 노하우가 한 게이트로 호출된다(모듈 부재 시에도 경고로 통과)."""
        for kind, payload in (("text", {"text": "지금 확인하세요. " * 12}),
                              ("contest", {"title": "테스트", "body": "본문 " * 200}),
                              ("reels", {"script": {"hook": "3초 안에 바뀌는 이유", "lines": ["a", "b"]}}),
                              ("yt", {"ch_key": "maeum", "ch": {}, "script": {"title": "테스트"}})):
            g = RC.quality_gate(kind, payload)
            self.assertEqual(g["kind"], kind)
            self.assertGreaterEqual(len(g["checks"]), 1)
            self.assertIn("ok", g)


if __name__ == "__main__":
    unittest.main(verbosity=2)
