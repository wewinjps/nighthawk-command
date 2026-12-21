#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FreeHub 직결 자체 점검 — 유튜브·릴스·쇼츠·SNS 바이럴 공장 1순위 호출 (2026-12-21 #56917).

네트워크 0회 · 저장소 data 무변경.
  · free_hub_client: UA(CaptainFreeHubClient/1.0) · X-Hub-Privacy: public · Bearer · JSON 추출 · 토큰 비노출
  · viral_reels_engine: FreeHub 응답으로 훅·제목·캡션·해시태그·사실 문장이 바뀌고, 게이트 미달이면 템플릿 유지
  · reel_style: 스타일 문서 문장이 FreeHub 1순위(→ 실패 시 빈 dict 폴백)
  · brand_kit: 마케팅 문안이 FreeHub 1순위(→ 실패 시 템플릿 폴백)
  · yt_channels: 제목·캡션·해시태그·검색 태그가 FreeHub 1순위(→ 실패 시 템플릿)
  · lyric_video: 리릭 비디오 제목·후킹·캡션·해시태그가 FreeHub 1순위(→ 실패 시 가사 템플릿)

    python3 scripts/test_free_hub_wiring.py
"""
from __future__ import annotations

import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

FAILS: list[str] = []
ENV_KEYS = ("FREE_HUB_TOKEN", "CAPTAIN_FREE_HUB_TOKEN", "FREE_HUB_URL", "CAPTAIN_FREE_HUB_URL",
            "FREE_HUB_DISABLED", "VIRAL_REELS_FREEHUB", "YT_FREEHUB", "LYRIC_FREEHUB",
            "GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS", "REEL_NO_GEMINI")


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


def _fake_json(data: dict, routed: str = "gemini/gemini-3.5-flash-lite") -> dict:
    return {"ok": True, "data": data, "text": json.dumps(data, ensure_ascii=False),
            "routed_via": routed, "provider": routed.split("/")[0], "model": routed.split("/", 1)[-1],
            "status": 200, "error": "", "latency_ms": 12, "via": "freehub"}


class FakeHub:
    """free_hub_client.chat_json 을 가짜 응답으로 바꿔 끼운다(네트워크 0)."""

    def __init__(self, result: dict):
        self.result = result
        self.calls = 0

    def __enter__(self):
        import free_hub_client as FH
        self.FH = FH
        self.saved = FH.chat_json
        fake = self

        def _patched(*_a, **_kw):
            fake.calls += 1
            return copy.deepcopy(fake.result)

        FH.chat_json = _patched
        return self

    def __exit__(self, *exc):
        self.FH.chat_json = self.saved
        return False


def test_client() -> None:
    print("[1] FreeHub 클라이언트 규격")
    import free_hub_client as FH
    ok(FH.selftest() == 0, "free_hub_client selftest 16항목 통과")
    ok(FH.FACTORY_ROLE == "youtube-sns-viral-factory", "공장 역할 상수 = youtube-sns-viral-factory")
    cfg = {"url": "https://hub.test", "token": "tok"}
    req = FH.build_request(cfg, {"model": "auto", "messages": [], "_privacy": "public"})
    hd = {k.lower(): v for k, v in req.header_items()}
    ok(hd.get("user-agent") == "CaptainFreeHubClient/1.0", "User-Agent: CaptainFreeHubClient/1.0")
    ok(hd.get("x-hub-privacy") == "public", "X-Hub-Privacy: public")
    ok(hd.get("authorization") == "Bearer tok", "Authorization: Bearer <토큰>")
    ok(FH.extract_json('설명 {"hook":"a", } 끝') == {"hook": "a"}, "붙은 쉼표 JSON 복구")
    ok(FH.extract_json('{"a":1} 잡문 {"b":2}') == {"a": 1}, "객체 2개 섞여도 첫 객체만 추출")


def test_viral_reels() -> None:
    print("[2] viral_reels_engine — 대본·후킹·제목·캡션·해시태그")
    import viral_reels_engine as V
    lib = V.load_formulas()
    tdoc = V.load_topics()
    topic = tdoc["by_id"]["health-01"]
    formula = lib["by_id"]["HF18"]
    slot = {"slot_id": "vr-test", "date": "2026-12-22", "time": "12:30", "platform": "youtube_shorts",
            "scheduled_at": "2026-12-22T12:30:00+09:00"}
    base = V.generate_script(topic, formula, slot)
    data = {"hook": f"{base['hook']}", "title": "잠들기 전 10분 수면 루틴 3가지",
            "caption": "잠들기 전 10분, 순서대로 해보세요. 오늘 밤 하나만 골라도 달라집니다.",
            "hashtags": ["#수면루틴", "#숙면", "#Shorts"],
            "lines": [f[:40] for f in base["facts"]]}
    with FakeHub(_fake_json(data)) as fh:
        res = V.free_hub_refine_script(base, topic, formula, weights={}, best_len="")
    ok(fh.calls == 1, "FreeHub 1회 호출")
    ok(res.get("used") is True, f"FreeHub 다듬기 채택 ({res.get('reason')})")
    if res.get("used"):
        sc = res["script"]
        ok(sc["title_yt"].startswith("잠들기 전 10분 수면 루틴 3가지") and len(sc["title_yt"]) <= 95,
           "제목 반영 + 95자 이내")
        ok(sc["caption"].startswith(sc["hook"]) and "#수면루틴" in sc["caption"], "캡션 = 훅 시작 + 해시태그")
        ok(sc["hook"] in sc["beats"][0]["line"] and sc["hook"] in sc["full_text"], "훅이 첫 비트·전문에 반영")
        ok(len(sc["facts"]) == len(base["facts"]), "사실 항목 개수 유지")
        ok(sc["llm"]["routed_via"] == "gemini/gemini-3.5-flash-lite"
           and sc["llm"]["model"] == "freehub:gemini/gemini-3.5-flash-lite", "llm 기록에 X-Routed-Via")
        g = V.score_script(sc, formula, {}, "")
        ok(g["hard_ok"] and g["total"] >= V.PASS_SCORE, f"다듬은 대본도 게이트 통과 ({g['total']}점)")
    # 실패하면 템플릿 그대로
    with FakeHub({"ok": False, "data": {}, "error": "daily_cap", "routed_via": "", "text": ""}):
        res2 = V.free_hub_refine_script(base, topic, formula, weights={}, best_len="")
    ok(res2.get("used") is False and res2["script"]["hook"] == base["hook"], "FreeHub 실패 → 템플릿 폴백")
    # 인사 도입부 훅은 게이트 거부 → 템플릿 유지
    bad = dict(data, hook="안녕하세요 오늘은 수면 루틴 3가지 알려드릴게요")
    with FakeHub(_fake_json(bad)):
        res3 = V.free_hub_refine_script(base, topic, formula, weights={}, best_len="")
    ok(res3.get("used") is False and res3.get("reason") == "gate_rejected", "게이트 미달 훅 → 거부·템플릿 유지")
    # 토큰 없으면 네트워크 0
    for k in ("FREE_HUB_TOKEN", "CAPTAIN_FREE_HUB_TOKEN"):
        os.environ.pop(k, None)
    with FakeHub(_fake_json(data)) as fh2:
        res4 = V.free_hub_refine_script(base, topic, formula, weights={}, best_len="")
    ok(fh2.calls == 0 and res4.get("used") is False and res4.get("reason") == "freehub_off",
       "토큰 없으면 호출 0 · freehub_off 폴백")
    os.environ["FREE_HUB_TOKEN"] = "test-token"


def test_reel_style() -> None:
    print("[3] reel_style — 스타일 문서 문장")
    import reel_style as RS
    metrics = [{"file": "ref.mp4", "duration": 12.0, "cuts": 5, "cuts_per_10s": 4.2, "avg_shot_seconds": 2.4}]
    data = {"summary": "빠른 컷과 낮은 무빙의 루틴 숏폼 스타일.", "rules": ["10초에 컷 4번", "하단 띠 자막"],
            "hooks": ["아침 5분, 이 순서대로"]}
    with FakeHub(_fake_json(data)):
        notes = RS.gemini_style_notes(metrics, "아침 루틴")
    ok(notes.get("model") == "freehub:gemini/gemini-3.5-flash-lite" and len(notes.get("rules") or []) == 2,
       "FreeHub 1순위 스타일 규칙 생성")
    ok(notes.get("routed_via") == "gemini/gemini-3.5-flash-lite", "routed_via 기록")
    with FakeHub({"ok": False, "data": {}, "error": "no_engine", "text": "", "routed_via": ""}):
        notes0 = RS.gemini_style_notes(metrics, "")
    ok(notes0 == {}, "FreeHub 실패 + Gemini 키 없음 → {} (규칙 폴백)")


def test_brand_kit() -> None:
    print("[4] brand_kit — 후킹·캡션·광고 문구·해시태그")
    import brand_kit as BK
    sample = ('<html><head><title>테스트 브랜드 — 생활 도구</title>'
              '<meta name="description" content="생활 꿀팁을 정리합니다."></head><body></body></html>')
    dna = BK.build_dna(BK.extract_brand(sample, "https://example.com"))
    data = {"hook": "10초 만에 끝내는 아침 정리", "caption": "바쁜 아침, 이 순서로 정리하세요.\n2. 둘째 줄",
            "ad_copy": ["a", "b", "c"], "blog_intro": "도입.", "hashtags": ["#정리", "#아침"],
            "cta": "지금 확인"}
    with FakeHub(_fake_json(data)):
        copy1 = BK.marketing_copy(dna, "아침 정리")
    ok(str(copy1.get("_model") or "").startswith("freehub:"), f"FreeHub 1순위 ({copy1.get('_model')})")
    ok(copy1.get("hook") == "10초 만에 끝내는 아침 정리", "후킹 반영")
    with FakeHub({"ok": False, "data": {}, "error": "no_engine", "text": "", "routed_via": ""}):
        copy2 = BK.marketing_copy(dna, "아침 정리")
    ok(copy2.get("_model") == "template" and bool(copy2.get("caption")), "FreeHub 실패 → 템플릿 폴백")


def test_yt_channels() -> None:
    print("[5] yt_channels — 제목·캡션·해시태그·검색 태그")
    import yt_channels as Y
    ch = Y.channels()["haebom_studio"]
    script = ch["scripts"][0]
    data = {"title": "하루 30분을 되찾는 3가지 방법", "title_en": "3 Ways to Reclaim 30 Minutes a Day",
            "caption": "하루 30분, 이 3가지만 바꿔보세요.", "caption_en": "Reclaim 30 minutes a day.",
            "hashtags": ["#생산성", "#시간관리", "#Shorts"], "tags": ["productivity", "시간관리"]}
    with FakeHub(_fake_json(data)):
        fm = Y.free_hub_meta(ch, script)
    ok(fm.get("meta_model") == "freehub:gemini/gemini-3.5-flash-lite", "FreeHub 1순위 메타")
    ok(fm.get("title") == "하루 30분을 되찾는 3가지 방법", "제목 반영")
    with FakeHub(_fake_json(data)):
        meta = Y._meta(ch, script)
    ok("하루 30분을 되찾는 3가지 방법" in meta["title"] and meta.get("meta_model", "").startswith("freehub:"),
       "_meta 제목·모델에 FreeHub 반영")
    ok("#생산성" in meta["hashtags"] and "#Shorts" in meta["hashtags"], "해시태그 병합 + #Shorts 유지")
    ok("productivity" in meta["tags"] and len(meta["tags"]) <= 15, "검색 태그 병합(15개 이하)")
    ok("하루 30분, 이 3가지만" in meta["desc"], "설명란에 FreeHub 캡션 반영")
    with FakeHub({"ok": False, "data": {}, "error": "no_engine", "text": "", "routed_via": ""}):
        meta0 = Y._meta(ch, script)
    ok(meta0.get("meta_model") == "template" and bool(meta0.get("title")), "FreeHub 실패 → 기존 템플릿 메타")


def test_lyric_video() -> None:
    print("[6] lyric_video — 리릭 비디오 제목·후킹·캡션·해시태그")
    import lyric_video as LV
    lyrics = "[00:00.60] 숨을 크게 쉬어 봐\n[00:03.40] 오늘 하루도 수고했어"
    data = {"title": "Good Night", "hook": "오늘 하루도 수고했어",
            "caption": "오늘 하루도 정말 수고 많았어요.", "hashtags": ["#GoodNight", "#Shorts"]}
    with FakeHub(_fake_json(data)):
        lm = LV.lyric_meta(lyrics, channel="happytree_music")
    ok(lm.get("meta_model") == "freehub:gemini/gemini-3.5-flash-lite" and lm.get("title") == "Good Night",
       "FreeHub 1순위 리릭 메타")
    ok(lm.get("caption", "").startswith("오늘 하루도 수고했어") and "#GoodNight" in lm.get("caption", ""),
       "캡션 = 훅 시작 + 해시태그")
    with FakeHub({"ok": False, "data": {}, "error": "no_engine", "text": "", "routed_via": ""}):
        lm0 = LV.lyric_meta(lyrics, channel="happytree_music")
    ok(lm0.get("meta_model") == "template" and lm0.get("title", "").startswith("숨을 크게 쉬어 봐"),
       "FreeHub 실패 → 가사 첫 줄 템플릿 폴백")


def main() -> int:
    saved = {k: os.environ.get(k) for k in ENV_KEYS}
    try:
        # 네트워크 없이 가짜 응답만 쓰도록 — 실제 토큰/Gemini 키를 잠시 내린다
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        os.environ["FREE_HUB_TOKEN"] = "test-token"
        os.environ["FREE_HUB_URL"] = "https://hub.test"
        test_client()
        # test_viral_reels 안에서 토큰 인자를 잠시 뺐다가 복구하므로 매번 다시 세팅
        os.environ["FREE_HUB_TOKEN"] = "test-token"
        test_viral_reels()
        test_reel_style()
        test_brand_kit()
        test_yt_channels()
        test_lyric_video()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    print()
    if FAILS:
        print(f"❌ 실패 {len(FAILS)}건")
        for f in FAILS:
            print("  -", f)
        return 1
    print("✅ FreeHub 직결(5개 모듈 · 네트워크 0) 자체 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
