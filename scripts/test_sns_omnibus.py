#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SNS 옴니버스(전 채널 분배) 자체 점검 (2026-12-21 · 네트워크 0회 · 저장소 data 무변경).

무엇을 확인하나
  · 퍼널 템플릿(data/sns-funnel.json): 링크·채널 규격·고정 CTA 템플릿 필수 키
  · 규격 변환: 9:16 숏폼 채널 vs 16:9 롱폼 채널 분기 · 채널별 해시태그 상한 · 캡션 길이 상한
  · 유입 퍼널: 유튜브=설명란 링크 / 인스타·틱톡=프로필 유도 / 제휴 대가성 고지
  · 참여형 고정 CTA: 질문형 훅 + 다음 편 예고 + 팔로우/구독 유도 (링크 0건)
  · 정직한 모드: 키가 연결된 채널만 auto, 나머지는 queue(1클릭 게시 큐)
  · 분배 실행: dry-run 은 게시 없음 · live(로컬 예외) 는 가짜 전송으로 장부·완료 처리·중복 방지
  · register_from_video: mp4 → reels/ 복사 + 대기열 등록(중복 1회만)

    python scripts/test_sns_omnibus.py
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
KST = timezone(timedelta(hours=9))
FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


class TempPaths:
    """쓰기 경로를 임시 폴더로 돌린다(저장소 data 무변경)."""

    def __init__(self, O, tmp: str):
        self.O, self.tmp = O, tmp
        self.names = ("QUEUE_PATH", "LEDGER_PATH", "OUTBOX_PATH", "STATUS_PATH", "BOARD_PATH", "REELS_DIR")

    def __enter__(self):
        self.saved = {}
        for n in self.names:
            self.saved[n] = getattr(self.O, n)
            setattr(self.O, n, os.path.join(self.tmp, os.path.basename(self.saved[n]) if n != "REELS_DIR" else "reels"))
        return self

    def __exit__(self, *exc):
        for n, v in self.saved.items():
            setattr(self.O, n, v)

    def __getattr__(self, name):
        if name in self.names:
            return getattr(self.O, name)
        raise AttributeError(name)


def _asset(**kw):
    base = {"id": "omni-test-1", "title": "하루 30분을 되찾는 3가지", "caption": "알림은 3개만 남기고 첫 30분은 메신저를 안 엽니다.",
            "hashtags": ["#생산성", "#자기계발"], "theme": "productivity", "brand": "haebom_studio",
            "aspect": "9:16", "source": "test", "source_id": "test:1", "keyword": "알림 정리"}
    base.update(kw)
    return base


def test_funnel(O) -> None:
    print("[1] 퍼널 템플릿 · 채널 규격")
    f = O.funnel()
    ok(bool(f.get("links", {}).get("linktree")) and bool(f["links"].get("gumroad")), "링크(리틀리·Gumroad) 존재")
    ok(bool(f["links"].get("captain_ai")) and bool(f["links"].get("martpop")), "자사 앱 링크(캡틴 AI·마트팝 프로) 존재")
    chs = f.get("channels") or {}
    ok(all(c in chs for c in O.ALL_CHANNELS), f"채널 규격 8종 완비 ({len(chs)})")
    ok(all(chs[c].get("aspect") in ("9:16", "16:9", "any") and chs[c].get("max_caption") for c in O.ALL_CHANNELS),
       "채널별 규격(aspect·max_caption) 완비")
    ok(chs["instagram"]["link_mode"] == "profile" and chs["tiktok"]["link_mode"] == "profile",
       "인스타·틱톡은 프로필 링크 방식")
    ok(bool((f.get("pinned_cta") or {}).get("question")) and bool((f.get("pinned_cta") or {}).get("cta")),
       "고정 CTA 질문·행동유도 템플릿 존재")
    ok("쿠팡파트너스" in str((f.get("disclosures") or {}).get("affiliate_ko")), "제휴 대가성 고지 문구 존재")


def test_spec_and_payload(O) -> None:
    print("[2] 규격 변환 · 퍼널 · 고정 CTA")
    ok(O.norm_aspect("16:9") == "16:9" and O.norm_aspect("9:16") == "9:16" and O.norm_aspect("") == "9:16", "화면비 정규화")
    ok("instagram" in O.plan_channels("9:16") and "instagram" not in O.plan_channels("16:9"), "9:16 → 인스타 포함 / 16:9 → 제외")
    ok("youtube_long" in O.plan_channels("16:9") and "youtube_long" not in O.plan_channels("9:16"),
       "16:9 → 유튜브 롱폼만 / 9:16 → 쇼츠")
    a = _asset()
    tags_ig = O.build_hashtags(a, "instagram")
    tags_x = O.build_hashtags(a, "x")
    tags_yt = O.build_hashtags(a, "youtube")
    ok(len(tags_ig) <= 15 and len(tags_x) <= 3 and len(tags_yt) <= 8, f"해시태그 상한 (ig {len(tags_ig)}·x {len(tags_x)}·yt {len(tags_yt)})")
    ok(len({t.lower() for t in tags_ig}) == len(tags_ig), "해시태그 중복 0")
    cap_yt = O.build_caption(a, "youtube")
    cap_ig = O.build_caption(a, "instagram")
    ok("live-tools" in cap_yt and "gumroad.com" in cap_yt, "유튜브 설명란에 퍼널 링크")
    ok("프로필 링크" in cap_ig and "litt.ly/moneyarchivelab" in cap_ig, "인스타 캡션은 프로필 링크 유도")
    ok(cap_yt != cap_ig, "채널별 캡션 다름(복붙 도배 방지)")
    aff = _asset(affiliate=True, theme="shopping", brand="dangahunter")
    cap_aff = O.build_caption(aff, "tiktok")
    ok("쿠팡파트너스" in cap_aff, "제휴 글에는 대가성 고지")
    long_cap = O.build_caption(_asset(caption="가" * 5000), "x")
    ok(len(long_cap) <= 280, f"X 캡션 280자 상한 ({len(long_cap)})")
    p916 = O.build_payload(_asset(), "instagram")
    p916_long = O.build_payload(_asset(aspect="16:9"), "instagram")
    ok(p916["eligible"] and not p916_long["eligible"], "16:9 자산은 인스타에서 제외")
    cta = O.pinned_cta(_asset(), "youtube")
    ok(cta["text"].startswith("Q.") and cta["teaser"] and "구독" in cta["text"], "고정 CTA = 질문 + 예고 + 구독 유도")
    ok("http" not in cta["text"] and "www." not in cta["text"], "고정 CTA 링크 0건")
    import content_policy as CP
    ok(CP.scan(cta["text"]).get("ok", True), "고정 CTA 정책 게이트(피클 홍보 0)")
    cta_ig = O.pinned_cta(_asset(), "instagram")
    ok("팔로우" in cta_ig["text"], "인스타 CTA 는 팔로우 유도")
    cta_ig_16 = O.build_payload(_asset(aspect="16:9"), "facebook")["cta"]["text"]
    ok(bool(cta_ig_16), "16:9 → 페이스북 CTA 생성")


def test_capability(O) -> None:
    print("[3] 정직한 연결 현황(자동 vs 1클릭 큐)")
    env = {"YOUTUBE_CLIENT_ID": "x", "YOUTUBE_CLIENT_SECRET": "x", "YOUTUBE_REFRESH_TOKEN": "x",
           "META_ACCESS_TOKEN": "x", "IG_USER_ID": "1"}
    ok(O.channel_auto_ready("youtube", env), "유튜브(쇼츠) 토큰 있으면 자동")
    ok(O.channel_auto_ready("instagram", env), "인스타 META+IG_USER_ID 있으면 자동")
    ok(O.channel_auto_ready("facebook", env), "페이스북 META 있으면 자동")
    ok(not O.channel_auto_ready("threads", env), "스레드 토큰 없으면 자동 아님(정직)")
    ok(not O.channel_auto_ready("tiktok", env), "틱톡 API 없으면 자동 아님(1클릭 큐)")
    ok(not O.channel_auto_ready("x", env), "X API 없으면 자동 아님(1클릭 큐)")
    ok(not O.channel_auto_ready("pinterest", env), "핀터레스트 토큰·보드 없으면 자동 아님")
    ok(not O.channel_auto_ready("youtube_long", env), "해피트리/엘리시안 롱폼 토큰 없으면 자동 아님")
    mx = O.capability_matrix(env=env)
    ok(mx["youtube"]["auto"] and not mx["tiktok"]["auto"] and "TikTok" in mx["tiktok"]["need"], "현황표에 필요한 것 명시")
    p = O.build_payload(_asset(), "tiktok")
    ok(p["mode"] == "queue", "틱톡 페이로드는 queue 모드")
    saved_cid = os.environ.pop("YOUTUBE_CLIENT_ID", None)
    try:
        ok(O.build_payload(_asset(), "youtube")["mode"] == "queue", "키 없으면 유튜브도 queue 로 표시(정직)")
    finally:
        if saved_cid is not None:
            os.environ["YOUTUBE_CLIENT_ID"] = saved_cid


def test_register_and_tick(O, tmp: str) -> None:
    print("[4] 등록 · 분배(dry-run → live) · 1클릭 큐 · 중복 방지")
    with TempPaths(O, tmp) as tp:
        # 가짜 mp4
        src = os.path.join(tmp, "made.mp4")
        with open(src, "wb") as fh:
            fh.write(b"\x00" * 1024)
        r1 = O.register_from_video(src, title="새 영상", caption="한 줄 설명", hashtags=["#팁"], theme="money",
                                   brand="moneyarchivelab", source="test", source_id="t:abc",
                                   done={"youtube": {"ok": True, "url": "https://youtu.be/x"}})
        ok(r1.get("ok") and not r1.get("duplicate"), "register_from_video 등록")
        ok(r1.get("hosted", "").startswith("reels/omni-"), f"reels/ 로 복사 ({r1.get('hosted')})")
        ok(os.path.exists(os.path.join(tp.REELS_DIR, os.path.basename(r1["hosted"]))), "복사본 파일 존재")
        r2 = O.register_from_video(src, title="새 영상", caption="한 줄 설명", hashtags=["#팁"], theme="money",
                                   brand="moneyarchivelab", source="test", source_id="t:abc")
        ok(r2.get("duplicate"), "같은 source_id 는 중복 등록 안 함")
        q = O.load(tp.QUEUE_PATH, {})
        ok(len(q.get("items") or []) == 1, "대기열 1건")
        ok("youtube" in (q["items"][0].get("done") or {}), "이미 올라간 유튜브는 done 으로 표시")

        # dry-run — 아무것도 게시되지 않고 미리보기만
        os.environ.pop("GITHUB_ACTIONS", None)
        os.environ.pop("NH_SOCIAL_ALLOW_LOCAL", None)
        real_ready = O.channel_auto_ready
        O.channel_auto_ready = lambda channel, env=None: channel in ("youtube", "facebook")   # 시험용 고정
        calls = {"auto": 0, "outbox": 0}
        real_auto, real_outbox = O._dispatch_auto, O.add_outbox
        O._dispatch_auto = lambda *a, **k: calls.__setitem__("auto", calls["auto"] + 1) or {"ok": True, "url": "u"}
        O.add_outbox = lambda *a, **k: calls.__setitem__("outbox", calls["outbox"] + 1) or {"ok": True, "id": "o"}
        res = O.tick(live=True, max_assets=2)
        ok(not res["live"], "로컬에서는 --live 도 시험 모드로 내려감")
        ok(calls["auto"] == 0 and calls["outbox"] == 0, "dry-run 에서 게시·큐 쓰기 0건")
        ok(len(res["preview"]) > 0, f"미리보기 생성 ({len(res['preview'])})")

        # live(로컬 예외) — 가짜 전송으로 흐름 검증
        os.environ["NH_SOCIAL_ALLOW_LOCAL"] = "1"
        real_guard, real_guard_rec = O._guard_check, O._guard_record
        O._guard_check = lambda *a, **k: {"ok": True, "remain": 1}
        O._guard_record = lambda *a, **k: None
        sent_calls = []

        def fake_auto(channel, asset, payload):
            sent_calls.append(channel)
            return {"ok": True, "url": f"https://example.test/{channel}/1", "via": channel}

        O._dispatch_auto = fake_auto
        outbox_calls = []

        def fake_outbox(asset, payload, why=""):
            outbox_calls.append(payload["channel"])
            return real_outbox(asset, payload, why=why)

        O.add_outbox = fake_outbox
        q_before = O.load(tp.QUEUE_PATH, {})
        q_before["items"][0]["done"] = {"youtube": {"ok": True, "url": "https://youtu.be/x"}}   # 유튜브 완료로 가정
        O.save(tp.QUEUE_PATH, q_before)
        res2 = O.tick(live=True, max_assets=2)
        ok(res2["live"], "로컬 예외에서는 live 실행")
        ok(sent_calls == ["facebook"], f"키 연결된 페이스북만 자동 전송 ({sent_calls})")
        ok("tiktok" in outbox_calls and "x" in outbox_calls and "instagram" in outbox_calls,
           f"틱톡·X·(키 없는)인스타는 1클릭 게시 큐로 ({outbox_calls})")
        sk = O._send_instagram({}, {"video_url": "", "image_url": "", "caption": "x"})
        ok(not sk.get("ok") and "공개 영상 URL 없음" in str(sk.get("skipped")), "공개 영상 URL 없으면 인스타 자동 게시 안 함")
        ob = O.load(tp.OUTBOX_PATH, {})
        ok(len(ob.get("items") or []) >= 2, "outbox 기록")
        item = next((x for x in ob.get("items") or [] if x.get("channel") == "tiktok"), None)
        ok(bool(item) and "litt.ly" in item.get("copy_text", "") and "tiktok.com" in item.get("post_url", ""),
           "틱톡 큐 문안에 프로필 링크 안내·게시 주소")
        q_after = O.load(tp.QUEUE_PATH, {})
        ok(q_after["items"][0].get("status") == "완료", "모든 채널 처리 후 자산 상태 완료")
        # 두 번째 tick — 이미 완료된 자산은 다시 집지 않는다
        res3 = O.tick(live=True, max_assets=2)
        ok(res3["assets"] == 0, "완료 자산 재처리 0건(중복 방지)")
        board = O.render_board()
        btxt = open(board, encoding="utf-8").read()
        ok(os.path.exists(board) and "TikTok" in btxt and "붙여넣으면" in btxt, "1클릭 게시 보드 생성")
        O._dispatch_auto, O.add_outbox = real_auto, real_outbox
        O._guard_check, O._guard_record = real_guard, real_guard_rec
        O.channel_auto_ready = real_ready
        os.environ.pop("NH_SOCIAL_ALLOW_LOCAL", None)


def test_pause(O, tmp: str) -> None:
    print("[5] 안전 스위치(일시중지)")
    with TempPaths(O, tmp) as tp:
        real_pause = O.PAUSE_PATH
        O.PAUSE_PATH = os.path.join(tmp, "pause.json")
        O.save(O.PAUSE_PATH, {"note": "대표 승인 전 정지"})
        os.environ["NH_SOCIAL_ALLOW_LOCAL"] = "1"
        q = {"schema": 1, "items": [{"id": "omni-p1", "status": "대기", "aspect": "9:16", "title": "t", "done": {}}]}
        O.save(tp.QUEUE_PATH, q)
        called = []
        real_auto = O._dispatch_auto
        O._dispatch_auto = lambda *a, **k: called.append(1) or {"ok": True}
        res = O.tick(live=True, max_assets=1)
        ok(len(res["sent"]) == 0 and not called, "일시중지 중 게시 0건")
        O._dispatch_auto = real_auto
        O.PAUSE_PATH = real_pause
        os.environ.pop("NH_SOCIAL_ALLOW_LOCAL", None)


def test_transient_skip_retry(O, tmp: str) -> None:
    print("[7] 일시적 사유(공개 영상 URL 미확인)는 완료로 굴히지 않고 재시도")
    with TempPaths(O, tmp) as tp:
        O.save(tp.QUEUE_PATH, {"schema": 1, "items": [
            {"id": "omni-r1", "status": "대기", "aspect": "9:16", "title": "t", "caption": "c",
             "done": {"youtube": {"ok": True, "url": "u"}}}]})
        real_ready, real_auto, real_outbox = O.channel_auto_ready, O._dispatch_auto, O.add_outbox
        real_guard, real_guard_rec = O._guard_check, O._guard_record
        O.channel_auto_ready = lambda ch, env=None: ch in ("youtube", "instagram", "facebook")
        O._guard_check = lambda *a, **k: {"ok": True, "remain": 1}
        O._guard_record = lambda *a, **k: None

        def fake_auto(ch, asset, payload):
            if ch == "instagram":
                return {"ok": False, "skipped": "공개 영상 URL 미확인(pages·raw 모두 안 열림) — reels/x.mp4"}
            return {"ok": True, "url": f"https://example.test/{ch}", "via": ch}

        O._dispatch_auto = fake_auto
        O.add_outbox = real_outbox
        os.environ["NH_SOCIAL_ALLOW_LOCAL"] = "1"
        try:
            res = O.tick(live=True, max_assets=1)
            q = O.load(tp.QUEUE_PATH, {})
            it = q["items"][0]
            ok("instagram" not in (it.get("done") or {}), "인스타 미확인은 done 에 굴히지 않는다")
            ok(it.get("status") == "대기", "자산 상태 대기 유지(다음 회차 재시도)")
            ok(len(res.get("retry") or []) == 1, "retry 목록에 기록")
        finally:
            O.channel_auto_ready, O._dispatch_auto, O.add_outbox = real_ready, real_auto, real_outbox
            O._guard_check, O._guard_record = real_guard, real_guard_rec
            os.environ.pop("NH_SOCIAL_ALLOW_LOCAL", None)


def test_instagram_url_fallback(O) -> None:
    print("[6] 인스타 릴스 URL 폴백(Pages 404 → raw)")
    import social_publish as SP
    real_ok, real_pub = O._url_ok, SP.instagram_publish_reel
    calls: dict = {}

    def fake_ok(url, timeout=15):
        return url.startswith("https://raw.githubusercontent.com")

    def fake_pub(video_url, caption, comment=""):
        calls["url"] = video_url
        return {"ok": True, "permalink": "https://www.instagram.com/reel/TEST/", "media_id": "m1"}

    O._url_ok, SP.instagram_publish_reel = fake_ok, fake_pub
    try:
        payload = {"video_url": "https://wewinjps.github.io/nighthawk-command/reels/x.mp4",
                   "video_file": "reels/x.mp4", "caption": "cap", "image_url": ""}
        r = O._send_instagram({}, payload)
        ok(bool(r.get("ok")) and calls.get("url", "").startswith(
            "https://raw.githubusercontent.com/wewinjps/nighthawk-command/main/reels/x.mp4"),
           "Pages 404 면 raw URL 로 폴백해 릴스 게시")
        O._url_ok = lambda url, timeout=15: False
        r2 = O._send_instagram({}, payload)
        ok(not r2.get("ok") and "공개 영상 URL 미확인" in str(r2.get("skipped")), "둘 다 안 열리면 게시 안 하고 사유 기록")
    finally:
        O._url_ok, SP.instagram_publish_reel = real_ok, real_pub


def main() -> int:
    import sns_omnibus as O
    tmp = tempfile.mkdtemp(prefix="omni-test-")
    try:
        test_funnel(O)
        test_spec_and_payload(O)
        test_capability(O)
        test_register_and_tick(O, tmp)
        test_pause(O, tmp)
        test_instagram_url_fallback(O)
        test_transient_skip_retry(O, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    if FAILS:
        print(f"❌ 실패 {len(FAILS)}건")
        for f in FAILS:
            print("  -", f)
        return 1
    print("✅ SNS 옴니버스 자체 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
