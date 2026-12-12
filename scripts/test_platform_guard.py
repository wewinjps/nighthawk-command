#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""플랫폼 안전 한도(Platform Rate Guard) 회귀 시험 — 네트워크 0회.

실행
    python3 scripts/test_platform_guard.py      # 전체
    python3 -m unittest scripts/test_platform_guard.py -v

무엇을 보는가 (제재 방지의 핵심 4가지)
  1. 채널별 하루 상한을 넘으면 막는다.
  2. 같은 문구는 같은 채널에도, 같은 날 다른 채널에도 그대로 못 올린다.
  3. 같은 공고·같은 상품은 하루 1회만.
  4. 대기열은 플랫폼별 '하루 상한 × 2일치'까지만 쌓고, 초과·중복은 archive 로 이유와 함께 옮긴다.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import platform_rate_guard as G          # noqa: E402


class GuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".json")
        self.tmp.close()
        os.remove(self.tmp.name)
        self._orig = G.GUARD
        G.GUARD = self.tmp.name
        # 화면 파일(data/platform-guard.json)은 시험 중에 건드리지 않는다
        self._orig_write = G.write_state
        G.write_state = lambda *a, **k: {}

    def tearDown(self) -> None:
        G.GUARD = self._orig
        G.write_state = self._orig_write
        if os.path.exists(self.tmp.name):
            os.remove(self.tmp.name)

    # 1) 하루 상한 (간격이 없는 공모전 채널로 상한만 본다)
    def test_daily_cap(self) -> None:
        cap = int(G.cap("contest")["daily"])
        for i in range(cap):
            self.assertTrue(G.check("contest", f"제목 {i}", f"본문 {i}")["ok"])
            G.record("contest", f"p{i}", f"제목 {i}", f"본문 {i}")
        verdict = G.check("contest", "새 제목", "새 본문")
        self.assertFalse(verdict["ok"])
        self.assertIn("상한", verdict["reason"])

    # 2) 같은 문구(같은 채널·다른 채널)
    def test_same_text_blocked(self) -> None:
        G.record("naver_blog", "p1", "가계부 3칸", "본문 그대로")
        same = G.check("naver_blog", "가계부 3칸", "본문 그대로")
        self.assertFalse(same["ok"])
        self.assertIn("같은 문구", same["reason"])
        other = G.check("tistory", "가계부 3칸", "본문 그대로")
        self.assertFalse(other["ok"])
        self.assertIn("이미 올라감", other["reason"])

    # 3) 같은 공고·상품 1회
    def test_per_source_once(self) -> None:
        G.record("contest", "p1", "천안 AI", "본문", "https://x", source="contest:k26-cheonan-ai")
        v = G.check("contest", "천안 AI 2차", "본문2", source="contest:k26-cheonan-ai")
        self.assertFalse(v["ok"])
        self.assertIn("중복 금지", v["reason"])

    # 4) 간격
    def test_gap(self) -> None:
        G.record("pinterest", "p1", "핀 1", "본문 1")
        v = G.check("pinterest", "핀 2", "본문 2")
        self.assertFalse(v["ok"])
        self.assertIn("간격", v["reason"])
        self.assertTrue(v["next_at"])

    # 5) 대기열 상한·보관 — 실제 큐를 임시 파일로 돌려 본다
    def test_queue_archive(self) -> None:
        import pending_publish as PP

        orig_queue = PP.QUEUE
        orig_content = PP.CONTENT
        qpath = os.path.join(os.path.dirname(self.tmp.name), "queue_test.json")
        cpath = os.path.join(os.path.dirname(self.tmp.name), "content_test.json")
        PP.QUEUE, PP.CONTENT = qpath, cpath
        try:
            now = datetime.now(PP.KST)
            body = "본문 " * 200
            items = [{"id": f"c-test-{i}", "category": "content", "track": "번역 명저",
                      "kind": "번역·해설 장", "title": f"테스트 카드 {i}", "body": body,
                      "tags": ["번역", "전자책", "테스트"], "cta": [{"label": "x", "url": "https://wewinjps.github.io/"}]}
                     for i in range(30)]
            content = {"slot": 9001, "edition": now.strftime("%Y-%m-%d"), "items": items}
            q1 = PP.build(content)
            store_cap = int(G.cap("store")["daily"]) * G.QUEUE_DAYS
            queued = [x for x in q1["items"] if x.get("platform_key") == "store"]
            self.assertLessEqual(len(queued), store_cap)
            # 상한을 넘는 카드는 쌓지 않고 이유를 남긴다
            self.assertTrue(q1.get("skipped_by_guard"))
            self.assertTrue(all(s.get("why") for s in q1["skipped_by_guard"]))
            # 36시간 지난 대기 카드는 다음 회차에서 보관된다
            old_at = (now - timedelta(hours=40)).isoformat(timespec="seconds")
            with open(qpath, encoding="utf-8") as f:
                q = json.load(f)
            for x in q["items"]:
                x["created_at"] = old_at
            with open(qpath, "w", encoding="utf-8") as f:
                json.dump(q, f, ensure_ascii=False)
            q2 = PP.build({"slot": 9002, "edition": now.strftime("%Y-%m-%d"), "items": []})
            self.assertTrue(any("오래된 대기" in (a.get("why") or "") for a in q2["archive"]))
            self.assertLessEqual(q2["pending"], G.cap("store")["daily"] * G.QUEUE_DAYS)
        finally:
            PP.QUEUE, PP.CONTENT = orig_queue, orig_content
            for p in (qpath, cpath):
                if os.path.exists(p):
                    os.remove(p)


if __name__ == "__main__":
    unittest.main(verbosity=2)
