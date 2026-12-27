#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FB/IG 크로스포스트 중복 게시 수리 회귀 시험 — 네트워크 0회.

실행
    python3 scripts/test_social_crosspost.py
    python3 -m unittest scripts/test_social_crosspost.py -v

무엇을 보는가 (2026-12-27 사고: 같은 카드를 6~8분 간격으로 두 번 올림)
  1. 정규화 콘텐츠 해시 — 띄어쓰기·문장부호·해시태그·URL 차이를 무시하고 같은 글로 판정.
  2. 최근 7일 중복 게시 차단 — 같은 카드(카드 id·스크립트 토큰·제목)면 막고, 8일 전 기록은 통과.
  3. 게시 직전 '시도' 기록을 장부에 먼저 남기고(ok=None·state=posting), 게시 후 즉시 결과로 갱신(기록 1건).
  4. idempotency 잠금 — 같은 채널·같은 카드를 두 번 동시에 잡지 못하고, 오래된 잠금은 회수한다.
  5. run() 이 중복 카드를 만나면 게시하지 않고 'duplicate' 기록을 남겨 다음 카드로 넘어간다.
  6. FB 해시태그 상한 ≤ 8개 · 중복 제거 · 주제 무관 태그(#sleepmusic 등) 차단.
  7. 플랫폼 가드 최근 7일 중복 차단(다른 레인·다른 날 포함).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import social_crosspost as X            # noqa: E402
import global_social as GS              # noqa: E402
import platform_rate_guard as G         # noqa: E402

KST = timezone(timedelta(hours=9))


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write(path: str, obj) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)


class _TmpData(unittest.TestCase):
    """모든 장부·저널·잠금을 임시 폴더로 돌린다 — 실제 data/ 는 건드리지 않는다."""

    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="xpost-test-")
        self._orig = (X.LEDGER, X.JOURNAL, X.LOCK_DIR, X.PAUSE, G.GUARD, G.write_state)
        X.LEDGER = os.path.join(self.tmp, "social-crosspost.json")
        X.JOURNAL = os.path.join(self.tmp, "social-crosspost-journal.json")
        X.LOCK_DIR = os.path.join(self.tmp, "locks")
        X.PAUSE = os.path.join(self.tmp, "social-upload-pause.json")
        G.GUARD = os.path.join(self.tmp, "platform-rate-guard.json")
        G.write_state = lambda *a, **k: {}

    def tearDown(self) -> None:
        (X.LEDGER, X.JOURNAL, X.LOCK_DIR, X.PAUSE, G.GUARD, G.write_state) = self._orig


class DupKeyTest(_TmpData):
    def test_content_key_normalizes(self) -> None:
        a = X._content_key("Say less, mean more", "Pause before you answer.\n\n#confidence #calm https://x.test/a")
        b = X._content_key("say less   mean more", "pause before you answer!")
        self.assertTrue(a and a == b, f"정규화 실패 {a} != {b}")
        c = X._content_key("Say more, mean less", "Pause before you answer.")
        self.assertNotEqual(a, c)

    def test_recent_duplicate_blocks_within_7_days_only(self) -> None:
        now = X.now()
        ledger = {"items": [
            {"at": _iso(now - timedelta(days=1)), "channel": "facebook",
             "concept": "happytree_music:ht-07", "title": "Say less, mean more", "ok": True},
        ]}
        k = X._keys_for_concept("happytree_music", {}, {"id": "ht-07", "title": "Say less, mean more", "caption": "x"})
        self.assertIsNotNone(X.recent_duplicate("facebook", ledger, k), "어제 올린 같은 카드를 못 잡음")
        self.assertIsNone(X.recent_duplicate("instagram", ledger, k), "다른 채널인데 막힘")
        old = {"items": [dict(ledger["items"][0], at=_iso(now - timedelta(days=8)))]}
        self.assertIsNone(X.recent_duplicate("facebook", old, k), "8일 전 기록인데 막힘")

    def test_recent_duplicate_matches_other_lane_token(self) -> None:
        now = X.now()
        ledger = {"items": [
            {"at": _iso(now - timedelta(hours=8)), "channel": "facebook",
             "concept": "omni-ytc-happytree-music-ht-07-oog5sdabev8", "title": "덜 말하고 더 의미 있게", "ok": True},
        ]}
        k = X._keys_for_concept("happytree_music", {}, {"id": "ht-07", "title": "Say less, mean more", "caption": "x"})
        self.assertIsNotNone(X.recent_duplicate("facebook", ledger, k), "옴니버스가 올린 같은 카드(ht-07)를 못 잡음")

    def test_posting_attempt_counts_as_duplicate(self) -> None:
        now = X.now()
        ledger = {"items": [
            {"at": _iso(now - timedelta(minutes=3)), "channel": "instagram",
             "concept": "maeum:mb-nvc-1214-43", "title": "비폭력대화", "ok": None, "state": "posting"},
        ]}
        k = X._keys_for_concept("maeum", {}, {"id": "mb-nvc-1214-43", "title": "비폭력대화", "caption": "x"})
        self.assertIsNotNone(X.recent_duplicate("instagram", ledger, k), "게시 중(posting) 기록을 중복으로 안 봄")


class BeginFinishTest(_TmpData):
    def test_attempt_is_written_before_result(self) -> None:
        rec = {"at": _iso(X.now()), "channel": "facebook", "concept": "happytree_music:ht-08",
               "title": "Small rooms, big calm", "ck": "abc", "ok": None, "state": "posting",
               "url": "", "error": ""}
        X._begin(rec)
        led = _read(X.LEDGER)
        self.assertEqual(len(led["items"]), 1)
        self.assertIsNone(led["items"][0]["ok"])
        self.assertEqual(led["items"][0]["state"], "posting")
        X._finish(rec, {"ok": True, "url": "https://facebook.test/1"})
        led = _read(X.LEDGER)
        self.assertEqual(len(led["items"]), 1, "결과 갱신이 새 기록을 하나 더 만들었다")
        self.assertTrue(led["items"][0]["ok"])
        self.assertEqual(led["items"][0]["state"], "posted")
        self.assertEqual(led["items"][0]["url"], "https://facebook.test/1")

    def test_finish_keeps_newer_records_from_other_lane(self) -> None:
        rec = {"at": _iso(X.now()), "channel": "facebook", "concept": "happytree_music:ht-08",
               "title": "t", "ok": None, "state": "posting", "url": "", "error": ""}
        X._begin(rec)
        # 게시 중 다른 레인이 장부에 한 줄을 더했다고 가정(디스크 최신 장부)
        led = _read(X.LEDGER)
        led["items"].append({"at": _iso(X.now()), "channel": "instagram", "id": "other-lane-1", "ok": True})
        _write(X.LEDGER, led)
        X._finish(rec, {"ok": True, "url": "u"})
        led = _read(X.LEDGER)
        ids = [i.get("concept") or i.get("id") for i in led["items"]]
        self.assertIn("other-lane-1", ids, "다른 레인이 남긴 기록이 덮어써졌다")
        self.assertIn("happytree_music:ht-08", ids)

    def test_reconcile_journal_replays_into_fresh_ledger(self) -> None:
        rec = {"at": _iso(X.now()), "channel": "facebook", "concept": "haebom_studio:hb-01",
               "title": "하루 30분", "text": "본문", "ok": True, "state": "posted",
               "url": "https://facebook.test/9", "error": ""}
        X._journal_add(rec)
        # 최신 main 장부에는 이 기록이 없는 상태(원격이 앞서 reset --hard 된 상황)
        json.dump({"schema": 1, "items": []}, open(X.LEDGER, "w", encoding="utf-8"))
        res = X.reconcile_journal()
        self.assertEqual(res["added"], 1)
        led = _read(X.LEDGER)
        self.assertEqual(led["items"][0]["concept"], "haebom_studio:hb-01")
        # 두 번째 부름은 중복으로 안 센다
        self.assertEqual(X.reconcile_journal()["added"], 0)


class LockTest(_TmpData):
    def test_lock_blocks_second_holder_and_releases(self) -> None:
        ok1, p1 = X._lock_acquire("facebook", "concept-happytree_music:ht-07")
        self.assertTrue(ok1)
        ok2, _ = X._lock_acquire("facebook", "concept-happytree_music:ht-07")
        self.assertFalse(ok2, "같은 카드에 두 번째 잠금이 잡혔다")
        ok3, _ = X._lock_acquire("instagram", "concept-happytree_music:ht-07")
        self.assertTrue(ok3, "다른 채널인데 막혔다")
        X._lock_release(p1)
        X._lock_release(X._lock_acquire("instagram", "x")[1])
        ok4, _ = X._lock_acquire("facebook", "concept-happytree_music:ht-07")
        self.assertTrue(ok4)

    def test_stale_lock_is_reclaimed(self) -> None:
        ok, path = X._lock_acquire("facebook", "concept-old")
        self.assertTrue(ok)
        old = X.now().timestamp() - (X.LOCK_TTL_MIN + 5) * 60
        os.utime(path, (old, old))
        ok2, _ = X._lock_acquire("facebook", "concept-old")
        self.assertTrue(ok2, "오래된 잠금을 회수하지 못했다")


class RunFlowTest(_TmpData):
    """run() 이 중복 카드를 게시하지 않고 다음 카드로 넘어가는지 — 실제 API 호출 0회."""

    def setUp(self) -> None:
        super().setUp()
        self._env = os.environ.get("GITHUB_ACTIONS")
        os.environ["GITHUB_ACTIONS"] = "true"
        self._orig_fn = (X._key_ready, X._lane_candidates, X._next_concept, X.publish_concept)
        X._key_ready = lambda ch: (True, "")
        X._lane_candidates = lambda ch, ledger: []
        self.calls: list[str] = []

        def fake_publish(ch, key, c, script, dry=False):
            self.calls.append(f"{ch}:{key}:{script['id']}")
            return {"ok": True, "url": "https://facebook.test/x", "concept": f"{key}:{script['id']}"}

        X.publish_concept = fake_publish

    def tearDown(self) -> None:
        (X._key_ready, X._lane_candidates, X._next_concept, X.publish_concept) = self._orig_fn
        if self._env is None:
            os.environ.pop("GITHUB_ACTIONS", None)
        else:
            os.environ["GITHUB_ACTIONS"] = self._env
        super().tearDown()

    def test_next_concept_skips_cards_posted_within_7_days(self) -> None:
        now = X.now()
        led = {"items": [
            {"at": _iso(now - timedelta(days=1)), "channel": "facebook", "concept": "haebom_studio:hb-01", "ok": True},
            {"at": _iso(now - timedelta(days=8)), "channel": "facebook", "concept": "haebom_studio:hb-02", "ok": True},
        ]}
        nxt = X._next_concept("facebook", led)
        self.assertIsNotNone(nxt)
        cid = f"{nxt[0]}:{nxt[2].get('id')}"
        self.assertNotIn(cid, ("haebom_studio:hb-01",), "어제 올린 카드를 또 골랐다")
        # 8일 지난 카드는 다시 후보가 된다(done 은 7일 창)
        led2 = {"items": [
            {"at": _iso(now - timedelta(days=1)), "channel": "facebook", "concept": f"{k}:{s['id']}", "ok": True}
            for k, _ch, s in X._concept_cards() if not (k == "haebom_studio" and s.get("id") == "hb-02")]}
        nxt2 = X._next_concept("facebook", led2)
        self.assertEqual(f"{nxt2[0]}:{nxt2[2].get('id')}", "haebom_studio:hb-02")

    def test_duplicate_concept_is_skipped_and_marked(self) -> None:
        # 어제 같은 카드를 올린 장부
        led = {"schema": 1, "items": [
            {"at": _iso(X.now() - timedelta(days=1)), "channel": "facebook", "concept": "happytree_music:ht-07",
             "title": "Say less, mean more", "ok": True, "url": "https://facebook.test/old"}]}
        _write(X.LEDGER, led)
        card = ("happytree_music", {"hashtags": ["#calm"]},
                {"id": "ht-07", "title": "Say less, mean more", "caption": "Pause before you answer.\n\n#confidence"})
        X._next_concept = lambda ch, ledger: card
        res = X.run(only=("facebook",), live=True, max_items=1)
        self.assertEqual(self.calls, [], "최근 7일 같은 카드를 다시 게시했다")
        self.assertTrue(any("중복" in str(s.get("why")) for s in res["skipped"]))
        led = _read(X.LEDGER)
        last = led["items"][-1]
        self.assertEqual(last["state"], "duplicate")
        self.assertFalse(last["ok"], "중복 건너뜀이 ok 로 기록되면 다음에 이 카드를 다신 안 고른다")

    def test_posted_concept_recorded_with_state(self) -> None:
        card = ("happytree_music", {"hashtags": ["#calm"]},
                {"id": "ht-08", "title": "Small rooms, big calm", "caption": "Clear one surface."})
        X._next_concept = lambda ch, ledger: card
        res = X.run(only=("facebook",), live=True, max_items=1)
        self.assertEqual(self.calls, ["facebook:happytree_music:ht-08"])
        led = _read(X.LEDGER)
        last = led["items"][-1]
        self.assertTrue(last["ok"])
        self.assertEqual(last["state"], "posted")
        self.assertEqual(last["url"], "https://facebook.test/x")
        self.assertTrue(res["sent"])


class HashtagTest(unittest.TestCase):
    def _tags(self, caption: str) -> list[str]:
        import re
        return re.findall(r"#[0-9A-Za-z가-힣_]+", caption)

    def test_facebook_cap_dedupe_and_topic_filter(self) -> None:
        # 자기계발 카드(ht-07)에 happytree_music 채널 해시태그(#sleepmusic…)가 붙던 문제
        cap = GS.caption("facebook", title="Say less, mean more",
                         body="Pause before you answer. Ask one real question.\n\n#confidence #calm #relationships",
                         link="https://x.test", extra_tags=["#sleepmusic", "#ambient", "#calmmusic",
                                                           "#focusmusic", "#healing", "#shorts"])
        tags = self._tags(cap)
        self.assertLessEqual(len(tags), GS.CAP["facebook"], f"FB 해시태그 상한 초과: {len(tags)} {tags}")
        self.assertEqual(len(tags), len({t.lower() for t in tags}), f"중복 태그: {tags}")
        for off in ("#sleepmusic", "#ambient", "#calmmusic", "#focusmusic", "#healing"):
            self.assertNotIn(off, [t.lower() for t in tags], f"주제 무관 태그가 남음: {off}")
        self.assertIn("#confidence", tags)          # 본문 작성자 태그는 유지
        self.assertIn("#calm", tags)

    def test_health_content_keeps_sleep_tags(self) -> None:
        cap = GS.caption("facebook", title="3 a.m. — When Sleep Won't Come",
                         body="Lights off. Four slow breaths. Sleep will come.\n\n#sleepmusic #ambient #calm #night",
                         link="https://x.test", extra_tags=["#sleepmusic", "#ambient", "#calmmusic",
                                                           "#focusmusic", "#healing", "#shorts"])
        tags = self._tags(cap)
        self.assertLessEqual(len(tags), 8)
        self.assertEqual(len(tags), len({t.lower() for t in tags}))
        self.assertIn("#sleepmusic", tags)          # 수면 카드에는 그대로

    def test_threads_and_instagram_caps(self) -> None:
        cap = GS.caption("threads", title="제목",
                         body="첫 문장입니다. 둘째 문장입니다.\n\n#a1 #a2 #a3", link="https://x.test",
                         extra_tags=["#b1", "#b2", "#b3", "#b4", "#b5", "#b6"])
        self.assertLessEqual(len(self._tags(cap)), GS.CAP["threads"])
        cap = GS.caption("instagram", title="안 쓰는 구독 정리", body="구독료 새는 곳 점검.\n\n#구독 #고정비",
                         link="https://x.test", extra_tags=["#x%d" % i for i in range(20)])
        self.assertLessEqual(len(self._tags(cap)), GS.CAP["instagram"])
        self.assertEqual(len(self._tags(cap)), len({t.lower() for t in self._tags(cap)}))


class GitSyncTest(unittest.TestCase):
    def test_sync_and_commit_do_nothing_outside_runner(self) -> None:
        old = os.environ.pop("GITHUB_ACTIONS", None)
        try:
            self.assertIn("러너 밖", X.sync_latest_main().get("skipped", ""))
            self.assertIn("러너 밖", X.commit_state().get("skipped", ""))
        finally:
            if old is not None:
                os.environ["GITHUB_ACTIONS"] = old


class GuardRecentDupTest(_TmpData):
    def test_guard_blocks_same_fp_next_day(self) -> None:
        f = G.fp("Say less, mean more", "Pause before you answer.")
        yday = (X.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        G._save(G.GUARD, {"schema": 1, "days": {yday: {"facebook": {"count": 1, "items": [
            {"at": _iso(X.now() - timedelta(days=1)), "id": "happytree_music:ht-07",
             "title": "Say less, mean more", "fp": f, "url": "https://facebook.test/1", "lane": "crosspost"}]}}},
            "log": [], "blocked": []})
        v = G.check("facebook", "Say less, mean more", "Pause before you answer.", source="happytree_music:ht-07")
        self.assertFalse(v["ok"])
        self.assertEqual(v["reason"][:20].find("최근 7일"), 0, v["reason"])

    def test_guard_blocks_other_lane_same_card_same_day(self) -> None:
        G.record("facebook", "happytree_music:ht-07", "Say less, mean more", "Pause before you answer.",
                 url="https://facebook.test/1", lane="crosspost")
        v = G.check("facebook", "덜 말하고 더 의미 있게", "본문이 조금 달라도 같은 카드",
                    source="omni-ytc-happytree-music-ht-07-oog5sdabev8")
        self.assertFalse(v["ok"], "같은 카드(ht-07)를 다른 레인이 같은 날 다시 올리려는데 통과됨")

    def test_guard_allows_different_card(self) -> None:
        G.record("facebook", "happytree_music:ht-06", "The quiet hour", "Wake up 20 minutes early.")
        d = G.load_ledger()
        for i in d["days"][G.today()]["facebook"]["items"]:      # 간격(2시간)을 피해 3시간 전으로
            i["at"] = (X.now() - timedelta(hours=3)).isoformat(timespec="seconds")
        G.save_ledger(d)
        v = G.check("facebook", "Small rooms, big calm", "Clear one surface.", source="happytree_music:ht-08")
        self.assertTrue(v["ok"], v.get("reason"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
