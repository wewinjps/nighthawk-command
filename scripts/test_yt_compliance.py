#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""유튜브 업로드 컴플라이언스 · 채널 개편 자체 점검 (2026-12-21 · 네트워크 0회 · 저장소 data 무변경).

무엇을 확인하나
  ① AI 생성물 공개 — social_publish.youtube_upload 가 videos.insert 의 status 파트에
     `containsSyntheticMedia: True` 를 실제로 넣는가 (part=snippet,status 에 status 포함)
  ② API 가 이 필드를 400 으로 거부하면 필드만 빼고 재시도하고 `rejected_by_api` 로 기록하는가
  ③ 호출부(yt_channels.publish 경유) 가 contains_synthetic_media=True 로 부르는가(소스 확인)
  ④ 다양성 게이트 — 같은 문안 14일 쿨다운 · 같은 제목/설명/장면 유사도 0.90 차단 · 14일 지나면 재사용
     · next_script 가 막힌 문안을 건너뛰고, 쓸 문안이 없으면 {} (같은 영상 재업로드 방지)
  ⑤ 채널 개편 — happytree_music = 음악 전량 통합(song·lyric_video·주간 슬롯 7) /
     elysian = 실버버튼 도전 글로벌 AI 반전·미스터리 숏폼(7비트 · 영문 메인 + 다국어 자막 · 구독 CTA)

    python3 scripts/test_yt_compliance.py
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import shutil
from datetime import timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


def test_upload_flags_synthetic_media(tmp: str) -> None:
    print("[1] 업로드 status.containsSyntheticMedia")
    import social_publish as SP
    vid = os.path.join(tmp, "v.mp4")
    with open(vid, "wb") as f:
        f.write(b"fake-mp4-bytes")

    saved_token, saved_req = SP.youtube_access_token, SP.req
    calls: list[dict] = []

    def fake_token(token_env="YOUTUBE_REFRESH_TOKEN"):
        return "tok", ""

    def fake_req(url, *, method="GET", headers=None, body=None, timeout=60):
        calls.append({"url": url, "method": method, "body": copy.deepcopy(body)})
        if method == "POST" and "upload/youtube/v3/videos" in url:
            return 200, {}, {"Location": "https://upload.example/session-1"}
        if method == "PUT":
            return 200, {"id": "VID12345", "status": {"privacyStatus": "public",
                                                      "containsSyntheticMedia": True}}, {}
        return 200, {}, {}

    SP.youtube_access_token, SP.req = fake_token, fake_req
    try:
        res = SP.youtube_upload(vid, "테스트 영상", "설명입니다", privacy="public",
                                tags=["shorts"], token_env="YOUTUBE_REFRESH_TOKEN")
    finally:
        SP.youtube_access_token, SP.req = saved_token, saved_req

    post = next((c for c in calls if c["method"] == "POST"), None)
    ok(bool(post), "업로드 세션 POST 호출")
    ok(bool(post and "part=snippet,status" in post["url"]), "part=snippet,status 에 status 포함")
    st = ((post or {}).get("body") or {}).get("status") or {}
    ok(st.get("containsSyntheticMedia") is True, "status.containsSyntheticMedia = True 로 전송")
    ok(st.get("selfDeclaredMadeForKids") is False and st.get("privacyStatus") == "public",
       "privacyStatus · selfDeclaredMadeForKids 함께 전송")
    ok(res.get("ok") is True and res.get("contains_synthetic_media") is True
       and res.get("synthetic_media_flag") == "sent", "결과에 contains_synthetic_media=True · flag=sent 기록")

    # 기본값(명시하지 않아도 True) — social_dispatch·maeum_queue·publish_adapters 호출부 커버
    calls.clear()
    SP.youtube_access_token, SP.req = fake_token, fake_req
    try:
        res2 = SP.youtube_upload(vid, "제목", "설명", token_env="YOUTUBE_REFRESH_TOKEN")
    finally:
        SP.youtube_access_token, SP.req = saved_token, saved_req
    post2 = next((c for c in calls if c["method"] == "POST"), None)
    st2 = ((post2 or {}).get("body") or {}).get("status") or {}
    ok(st2.get("containsSyntheticMedia") is True and (res2.get("contains_synthetic_media") is True),
       "기본값만으로도 containsSyntheticMedia=True")


def test_upload_fallback_when_api_rejects_flag(tmp: str) -> None:
    print("[2] API 가 필드를 400 으로 거부하면 필드만 빼고 재시도")
    import social_publish as SP
    vid = os.path.join(tmp, "v2.mp4")
    with open(vid, "wb") as f:
        f.write(b"fake-mp4-bytes")
    saved_token, saved_req = SP.youtube_access_token, SP.req
    posts: list[dict] = []

    def fake_token(token_env="YOUTUBE_REFRESH_TOKEN"):
        return "tok", ""

    def fake_req(url, *, method="GET", headers=None, body=None, timeout=60):
        if method == "POST" and "upload/youtube/v3/videos" in url:
            posts.append(copy.deepcopy(body or {}))
            if "containsSyntheticMedia" in ((body or {}).get("status") or {}):
                return 400, {"error": {"message": "Invalid value for status.containsSyntheticMedia"}}, {}
            return 200, {}, {"Location": "https://upload.example/session-2"}
        if method == "PUT":
            return 200, {"id": "VID22222", "status": {"privacyStatus": "private"}}, {}
        return 200, {}, {}

    SP.youtube_access_token, SP.req = fake_token, fake_req
    try:
        res = SP.youtube_upload(vid, "제목", "설명", privacy="private")
    finally:
        SP.youtube_access_token, SP.req = saved_token, saved_req
    ok(len(posts) == 2, f"거부 후 1회 재시도 (POST {len(posts)}회)")
    ok(bool(posts) and "containsSyntheticMedia" in ((posts[0].get("status")) or {}), "첫 요청에는 플래그 포함")
    ok(len(posts) > 1 and "containsSyntheticMedia" not in ((posts[1].get("status")) or {}),
       "재시도 요청에서는 플래그만 제거")
    ok(res.get("ok") is True and res.get("synthetic_media_flag") == "rejected_by_api"
       and res.get("contains_synthetic_media") is False,
       "결과 기록: synthetic_media_flag=rejected_by_api (조용히 사라지지 않음)")


def test_call_sites_pass_flag() -> None:
    print("[3] 유튜브 업로드 호출부가 contains_synthetic_media=True 를 명시")
    for rel in ("scripts/yt_channels.py", "scripts/social_dispatch.py", "scripts/maeum_queue.py",
                "scripts/publish_adapters.py"):
        p = os.path.join(ROOT, rel)
        text = open(p, encoding="utf-8").read()
        ok("contains_synthetic_media" in text, f"{rel} 에 contains_synthetic_media 전달")


def test_diversity_gate(tmp: str) -> None:
    print("[4] 다양성 게이트 — 반복성/저품질(inauthentic content) 차단")
    import yt_channels as Y
    ch = Y.channels()["elysian"]
    ely = {s["id"]: s for s in ch["scripts"]}

    saved = (Y.LEDGER, Y.RENDERED)
    try:
        Y.LEDGER = os.path.join(tmp, "ledger.json")
        Y.RENDERED = os.path.join(tmp, "rendered.json")
        Y.save(Y.LEDGER, {"schema": 1, "items": [], "updated_at": ""})
        Y.save(Y.RENDERED, {"items": [], "updated_at": ""})

        ok(Y.diversity_gate("elysian", ch, ely["ely-01"]).get("ok") is True, "빈 장부 → 첫 문안 통과")
        ok(Y.next_script("elysian", ch).get("id") == "ely-01", "next_script → ely-01")

        t1 = Y._meta(ch, ely["ely-01"])["title"]
        at_now = Y._iso()
        Y.save(Y.LEDGER, {"schema": 1, "updated_at": at_now, "items": [
            {"at": at_now, "channel": "elysian", "script": "ely-01", "ok": True, "title": t1, "video_id": "v1"},
        ]})
        g = Y.diversity_gate("elysian", ch, ely["ely-01"])
        ok(g.get("ok") is False and any("같은 문안" in p for p in g["problems"]),
           "같은 문안 14일 안 재업로드 차단")
        ok(Y.next_script("elysian", ch).get("id") == "ely-02", "막힌 문안은 건너뛰고 ely-02 선택")

        # 제목만 같은 새 문안(다른 id) → 제목 유사도 차단
        dup = copy.deepcopy(ely["ely-01"])
        dup["id"] = "ely-99"
        Y.save(Y.LEDGER, {"schema": 1, "updated_at": at_now, "items": [
            {"at": Y._iso(Y.now() - timedelta(days=20)), "channel": "elysian", "script": "ely-01",
             "ok": True, "title": t1, "video_id": "v1"},
        ]})
        g2 = Y.diversity_gate("elysian", ch, dup)
        ok(g2.get("ok") is False and any("제목" in p for p in g2["problems"]),
           "쿨다운이 지났어도 같은 제목(유사도 1.0)은 차단")
        ok(Y.diversity_gate("elysian", ch, ely["ely-01"]).get("ok") is True,
           "20일 전 문안은 다시 쓸 수 있다(쿨다운 경과)")

        # 모든 문안이 방금 올라간 상태 → next_script 는 {} (같은 영상 재업로드 방지)
        items = []
        for i, sid in enumerate(("ely-01", "ely-02", "ely-03", "ely-04")):
            items.append({"at": Y._iso(Y.now() - timedelta(hours=i + 1)), "channel": "elysian",
                          "script": sid, "ok": True, "title": Y._meta(ch, ely[sid])["title"],
                          "video_id": f"v{i}"})
        Y.save(Y.LEDGER, {"schema": 1, "updated_at": at_now, "items": items})
        ok(Y.next_script("elysian", ch) == {}, "전 문안이 최근 14일 내 사용 → next_script {} (건너뜀)")
    finally:
        Y.LEDGER, Y.RENDERED = saved


def test_channel_reorg() -> None:
    print("[5] 채널 개편 — 해피트리Music(음악 통합) · Elysian(실버버튼 도전)")
    import yt_channels as Y
    import reel_style as RS
    chs = Y.channels()
    ht, el = chs["happytree_music"], chs["elysian"]

    # 해피트리Music — 음악 전량 통합
    ok("창작곡" in ht["concept"] and "리릭" in ht["concept"], "해피트리Music concept 에 창작곡·리릭 포함")
    ok(isinstance(ht.get("song"), dict) and ht["song"].get("min_seconds") == 180
       and ht["song"].get("max_seconds") == 240, "해피트리Music song 블록(3~4분 창작곡) 보유")
    ok(isinstance(ht.get("lyric_video"), dict) and ht["lyric_video"].get("preset") == "glass_soft",
       "해피트리Music lyric_video.preset=glass_soft")
    ok([s["id"] for s in ht["scripts"]] == [f"ht-{i:02d}" for i in range(1, 9)],
       "해피트리Music 문안 ht-01~ht-08 (elysian 음악 문안 4편 이동 포함)")
    ok(RS.get_style(str(ht.get("style"))) is not None, "해피트리Music style 프리셋 존재(glass_soft)")
    ok(el.get("song") is None, "Elysian 에서 song 블록 제거(역할 분리)")
    w_ok, w_prob = Y.weekly_slots_ok(ht)
    ok(w_ok, f"해피트리Music 주간 슬롯 7일 검증 {w_prob}")
    kinds = {x.get("kind") for x in (ht.get("weekly_slots") or [])}
    ok({"ambient_longform", "ambient_short", "song_longform", "lyric_video"} <= kinds,
       "해피트리Music 주간 슬롯에 앰비언트/창작곡/리릭 모두 포함")

    # Elysian — 글로벌 AI 반전·미스터리 & 임팩트 숏폼
    ok("실버버튼" in el["concept"] and "미스터리" in el["concept"] and "7비트" in el["concept"],
       "Elysian concept = 실버버튼 도전 · AI 반전·미스터리 · 7비트")
    ok(el.get("format") == "impact_mystery_7beat", "Elysian format = impact_mystery_7beat")
    ok(el.get("style") == "mystery_impact" and RS.get_style("mystery_impact") is not None,
       "Elysian style = mystery_impact 프리셋 존재")
    st = RS.get_style("mystery_impact")
    ok(st.get("pattern") == "hud" and st["rhythm"]["xfade_seconds"] <= 0.2 and st["caption"]["bar"] is True,
       "mystery_impact: HUD 패턴 · 0.18초 반전 컷 · 하단 자막 띠")
    g = el.get("global") or {}
    ok(g.get("mode") == "english" and g.get("primary") == "en"
       and set(g.get("locales") or []) >= {"ko", "ja", "es"}, "Elysian 영문 메인 + ko/ja/es 자막")
    ok((el.get("audio") or {}).get("narration") is True and (el.get("audio") or {}).get("mood"),
       "Elysian 영문 내레이션 + 고정 BGM 분위기")
    ok(el.get("growth", {}).get("target") == "silver_button_100k", "Elysian growth.target = silver_button_100k")
    w_ok2, w_prob2 = Y.weekly_slots_ok(el)
    ok(w_ok2, f"Elysian 주간 슬롯 7일 검증 {w_prob2}")
    ok(all(str(x.get("at")) == "19:00" for x in el.get("weekly_slots") or []), "Elysian 주간 슬롯 = 매일 19:00")

    scripts = el.get("scripts") or []
    ok([s["id"] for s in scripts] == ["ely-01", "ely-02", "ely-03", "ely-04"], "Elysian 새 7비트 문안 4편")
    ok(all(len(s.get("slides") or []) == 7 for s in scripts), "모든 Elysian 문안 = 7비트(7장면)")
    ok(all(str(sl.get("kind") or "") in ("hook", "twist", "cta") or sl.get("kicker", "").startswith("BEAT")
           for s in scripts for sl in s["slides"]), "7비트 = HOOK + BEAT 1~4 + TWIST + CTA")
    ok(all(25 <= sum(Y.slide_seconds(s)) <= 40 for s in scripts),
       "Elysian 문안 기본 길이 25~40초")
    ok(all(sl.get("say") and sl.get("ko") and sl.get("ja") and sl.get("es")
           for s in scripts for sl in s["slides"]), "모든 장면에 영문 내레이션 say + ko/ja/es 자막 줄")
    ok(all("Subscribe" in json.dumps(s["slides"][-1], ensure_ascii=False) for s in scripts),
       "마지막 비트에 구독 유도 CTA")
    ok(all(Y.copy_gate("elysian", el, s)[0] for s in scripts), "Elysian 새 문안 copy_gate 전부 통과")
    ok(all(Y.copy_gate("happytree_music", ht, s)[0] for s in ht["scripts"]), "해피트리Music 문안 copy_gate 전부 통과")

    m = Y._meta(el, scripts[0])
    ok("Subscribe for Part 2" in m["desc"], "Elysian 설명란에 구독 CTA(cta_i18n)")
    ok(set(m["localizations"]) >= {"ko", "ja", "es"}, "Elysian 현지화 ko/ja/es")
    ok(len(m["tags"]) >= 10 and 5 <= len(m["hashtags"]) <= 8, "Elysian 태그 10개 이상 · 해시태그 5~8개")

    import cinema_assets as CA
    ok("midnight" in " ".join(CA.MOTIFS["elysian"]).lower() or "fog" in " ".join(CA.MOTIFS["elysian"]).lower(),
       "cinema_assets Elysian 모티프 = 미스터리/임팩트")
    import platform_rate_guard as G
    ok("미스터리" in (G.PERSONA["youtube_elysian"].get("primary") or ""), "platform_rate_guard 성격표 갱신")
    import viral_reels_engine as V
    ok("elysian" in V.refresh_skip_channels() and "happytree_music" in V.refresh_skip_channels(),
       "viral_reels_engine 리프레시 제외 채널에 elysian·happytree_music")




def test_caption_upload_wraps_snippet_resource() -> None:
    print('[6] 자막 업로드(captions.insert) — 본문을 {"snippet": {...}} 리소스로 감싼다 (2026-12-22 400 원인)')
    import social_publish as SP
    saved_token, saved_req = SP.youtube_access_token, SP.req
    calls: list[dict] = []

    def fake_token(token_env="YOUTUBE_REFRESH_TOKEN"):
        return "tok", ""

    def fake_req(url, *, method="GET", headers=None, body=None, timeout=60):
        calls.append({"url": url, "method": method, "headers": dict(headers or {}), "body": body})
        return 200, {"id": "CAP-1"}, {}

    SP.youtube_access_token, SP.req = fake_token, fake_req
    try:
        res = SP.youtube_caption_upload("VID123", "1\n00:00:00,000 --> 00:00:01,000\n안녕\n",
                                        language="ko", name="한국어", is_draft=False)
    finally:
        SP.youtube_access_token, SP.req = saved_token, saved_req
    ok(bool(calls), "captions.insert 호출")
    c = calls[0] if calls else {}
    body = c.get("body") or b""
    ok(c.get("method") == "POST" and "captions" in str(c.get("url")) and "part=snippet" in str(c.get("url")),
       "captions.insert URL · part=snippet")
    ok(b'"snippet"' in body and b'"videoId": "VID123"' in body and b'"language": "ko"' in body,
       "자막 메타데이터가 {\"snippet\": {videoId, language, name}} 로 감싸져 있다")
    ok(body.count(b'name="file"') == 1 and b"caption.srt" in body, "자막 파일 파트 포함")
    ok(res.get("ok") is True and res.get("caption_id") == "CAP-1", "성공 응답 기록")


def main() -> int:
    # 시험은 결정적으로 — FreeHub 메타 다듬기(네트워크)를 끄고 템플릿 제목·설명으로 검사한다.
    os.environ["YT_FREEHUB"] = "0"
    tmp = tempfile.mkdtemp(prefix="yt-compliance-")
    try:
        test_upload_flags_synthetic_media(tmp)
        test_upload_fallback_when_api_rejects_flag(tmp)
        test_call_sites_pass_flag()
        test_diversity_gate(tmp)
        test_channel_reorg()
        test_caption_upload_wraps_snippet_resource()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    if FAILS:
        print(f"❌ 실패 {len(FAILS)}건")
        for f in FAILS:
            print("  -", f)
        return 1
    print("✅ 유튜브 업로드 컴플라이언스 · 채널 개편 자체 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
