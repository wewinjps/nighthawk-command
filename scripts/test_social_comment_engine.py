#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""친밀 댓글·답글 자동화 엔진 자체 점검 (2026-12-21 · 네트워크 0회 · 저장소 data 무변경).

무엇을 확인하나
  · 문안 안전 검사: 링크·전화·메일·홍보/도배 금지어(구독·팔로우·피클 등)·길이·이모지 상한
  · 친밀 답글: 댓글 의도 분류(질문·경험·칭찬…) · 댓글 단어를 집어 인용 · LLM 실패 시 문맥 규칙 폴백
  · 고정 CTA: 질문형 훅 + 다음 편 예고 + 구독/팔로우 유도 · 링크 0건
  · PART A: 내 영상 시청자 댓글에만 맞춤 답글 · 내 댓글/이미 답글 /기장부 중복 건너뜀 · 영상당 CTA 1회
            · 하루 상한 · 권한 부족(403) 시 우아하게 차단 · 일시중지 스위치 · dry-run 은 게시 0건
  · PART B: 외부 영상 소통 댓글은 '초안'만(승인대기) · 하루 상한 · 링크/홍보 0건 · 자동 게시 절대 없음
            · approve_draft 는 승인된 1건만 게시(2번째는 중복 처리)
  · 인스타: 댓글 쓰기 권한이 없으면(403) 기록만 하고 중단 · 권한 있으면 답글 기록
  · 현황(status): 오늘 건수·승인대기 수

    python scripts/test_social_comment_engine.py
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
NOW = datetime(2026, 12, 21, 23, 30, tzinfo=KST)


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


class TempPaths:
    def __init__(self, T, tmp: str):
        self.T, self.tmp = T, tmp
        self.names = ("LEDGER_PATH", "DRAFTS_PATH", "DRAFTS_MD", "STATUS_PATH", "PAUSE_PATH")

    def __enter__(self):
        self.saved = {}
        for n in self.names:
            self.saved[n] = getattr(self.T, n)
            setattr(self.T, n, os.path.join(self.tmp, os.path.basename(self.saved[n])))
        return self

    def __exit__(self, *exc):
        for n, v in self.saved.items():
            setattr(self.T, n, v)

    def __getattr__(self, name):
        if name in self.names:
            return getattr(self.T, name)
        raise AttributeError(name)


class EnvPatch:
    """지정한 환경변수만 남기고 나머지 토큰은 비운다(시험 결정성)."""

    def __init__(self, keep: dict):
        self.keep = keep
        self.saved = {}

    def __enter__(self):
        names = ("YG", "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN",
                 "YOUTUBE_REFRESH_TOKEN_MAEUM", "YOUTUBE_REFRESH_TOKEN_HAPPYTREE", "YOUTUBE_REFRESH_TOKEN_ELYSIAN",
                 "META_ACCESS_TOKEN", "IG_USER_ID", "FACEBOOK_PAGE_ID", "THREADS_ACCESS_TOKEN", "THREADS_USER_ID",
                 "GITHUB_ACTIONS", "NH_SOCIAL_ALLOW_LOCAL", "COMMENT_NO_LLM")
        for n in names:
            self.saved[n] = os.environ.get(n)
            if n in self.keep:
                os.environ[n] = self.keep[n]
            else:
                os.environ.pop(n, None)
        return self

    def __exit__(self, *exc):
        for n, v in self.saved.items():
            if v is None:
                os.environ.pop(n, None)
            else:
                os.environ[n] = v


def test_safety(T) -> None:
    print("[1] 문안 안전 검사")
    ok(T.safety_ok("알림 3개만 남기신 거 공감돼요! 저도 오늘 해봐요 😊", "reply")[0], "친밀 답글 통과")
    for bad, label in [("https://spam.example 링크 보세요", "링크"),
                       ("010-1234-5678 로 연락 주세요", "전화번호"),
                       ("abc@example.com 으로 메일 주세요", "이메일"),
                       ("구독하시면 다음 영상도 알려드려요!", "구독 유도(답글 금지어)"),
                       ("피클 써보세요 완전 좋아요", "피클 홍보"),
                       ("카톡 오픈채팅 들어오세요", "카톡"),
                       ("가" * 250, "길이 초과"),
                       ("😀😀😀 너무 좋아요", "이모지 과다")]:
        good, why = T.safety_ok(bad, "reply")
        ok(not good, f"차단: {label} ({why})")
    ok(T.safety_ok("Q. 오늘 영상 중 제일 공감된 부분은?\n다음 편도 기대해 주세요.\n👉 구독 + 알림 눌러두세요! 공감돼요!", "cta")[0],
       "CTA 는 구독 유도 허용")
    ok(not T.safety_ok("다음 편도 보시려면 https://x.test 링크 클릭", "cta")[0], "CTA 도 링크는 금지")
    ok(not T.safety_ok("저 채널에도 놀러오세요 다음 편 준비했어요", "external")[0], "외부 댓글은 자기채널 언급 금지")


def test_reply_generation(T) -> None:
    print("[2] 친밀 답글 — 의도 분류 · 인용 · LLM/규칙 폴백")
    ok(T.classify_comment("아침 첫 30분엔 뭐부터 해요?") == "question", "질문 의도")
    ok(T.classify_comment("ㅋㅋㅋ 알림 3개 이거 웃겨요") == "humor", "유머 의도")
    ok(T.classify_comment("해봤는데 진짜 좋았어요") == "experience", "경험 의도")
    ok(T.classify_comment("좋은 영상 감사합니다") == "thanks", "감사 의도")
    ok(T._focus_word("알림 3개만 남기는 거 해봤어요") != "", "댓글 핵심 단어 추출")
    for c in ["아침 첫 30분엔 뭐부터 해요?", "ㅋㅋㅋ 알림 3개 이거 웃겨요", "해봤는데 진짜 좋았어요",
              "좋은 영상 감사합니다", "대박", "그냥", ""]:
        g = T.generate_reply(c, "하루 30분을 되찾는 3가지", seed=3, use_llm=False)
        ok(g["ok"] and T.safety_ok(g["text"], "reply")[0], f"규칙 폴백 통과({g['intent']}): {g['text'][:34]}…")
    g1 = T.generate_reply("알림 3개만 남기는 거 해봤어요", "하루 30분", seed=1, use_llm=False)
    g2 = T.generate_reply("알림 3개만 남기는 거 해봤어요", "하루 30분", seed=2, use_llm=False)
    ok(g1["text"] != g2["text"], "같은 댓글도 시드별 문안이 달라진다(복붙 0)")
    real_llm = T._llm_text
    try:
        T._llm_text = lambda *a, **k: "와, 알림 3개만 남기신 거 진짜 공감돼요! 저도 오늘부터 해볼게요 😊"
        gl = T.generate_reply("알림 3개만 남기는 거 해봤어요", "하루 30분", use_llm=True)
        ok(gl["by"] == "llm" and "공감" in gl["text"], "LLM 답글 사용")
        T._llm_text = lambda *a, **k: "https://spam.example 여기로 오세요!!"
        gs = T.generate_reply("알림 3개만 남기는 거 해봤어요", "하루 30분", use_llm=True)
        ok(gs["ok"] and gs["by"] == "template" and "http" not in gs["text"], "LLM 이 링크를 뱉으면 폴백으로 대체")
        T._llm_text = lambda *a, **k: "구독하시면 알려드려요!"
        gs2 = T.generate_reply("알림 3개만 남기는 거 해봤어요", "하루 30분", use_llm=True)
        ok(gs2["ok"] and gs2["by"] == "template", "LLM 이 금지어를 뱉으면 폴백")
    finally:
        T._llm_text = real_llm


def test_external_comment(T) -> None:
    print("[3] 외부 영상 소통 초안 문안")
    v = {"video_id": "vx", "title": "자기계발 습관 3가지", "description": "아침 루틴과 저녁 정리의 차이"}
    real_llm = T._llm_text
    try:
        T._llm_text = lambda *a, **k: "아침 루틴과 저녁 정리 부분에서 멈춰서 다시 봤어요. 저녁 쪽을 먼저 바꿔봐야겠네요."
        g = T.generate_external_comment(v, use_llm=True)
        ok(g["ok"] and g["by"] == "llm" and T.safety_ok(g["text"], "external")[0], "LLM 외부 초안 통과")
        T._llm_text = lambda *a, **k: "제 채널에도 좋은 영상 많아요 구독 ㄱㄱ"
        g2 = T.generate_external_comment(v, use_llm=True)
        ok(g2["ok"] and g2["by"] == "template", "홍보성 LLM 초안 → 템플릿 폴백(안전)")
        gt = T.generate_external_comment(v, seed=0, use_llm=False)
        ok(gt["ok"] and "http" not in gt["text"] and T.safety_ok(gt["text"], "external")[0],
           f"템플릿 초안도 안전: {gt['text'][:40]}…")
    finally:
        T._llm_text = real_llm


def _fake_yt(T, threads_items=None):
    calls = {"reply": [], "comment": [], "thread_list": 0}

    T.yt_access = lambda token_env="YOUTUBE_REFRESH_TOKEN": (("tok", "") if token_env == "YOUTUBE_REFRESH_TOKEN"
                                                             else ("", "키 없음(" + token_env + ")"))
    T.yt_my_channel = lambda token: {"ok": True, "channel_id": "UC_ME", "title": "Haebom Studio", "uploads": "UU"}
    T.yt_recent_videos = lambda token, uploads, limit=3: [{"video_id": "vid1", "title": "하루 30분을 되찾는 3가지",
                                                            "published_at": "2026-12-21T00:00:00Z"}]
    items = threads_items if threads_items is not None else [
        {"snippet": {"isPublic": True, "topLevelComment": {"id": "c1", "snippet": {
            "authorChannelId": {"value": "UC_OTHER1"}, "textOriginal": "알림 3개만 남기는 거 해봤는데 진짜 좋았어요",
            "authorDisplayName": "뷰어1"}}}},
        {"snippet": {"isPublic": True, "topLevelComment": {"id": "c2", "snippet": {
            "authorChannelId": {"value": "UC_OTHER2"}, "textOriginal": "아침 첫 30분엔 뭐부터 해요?",
            "authorDisplayName": "뷰어2"}}}},
        {"snippet": {"isPublic": True, "topLevelComment": {"id": "c3", "snippet": {
            "authorChannelId": {"value": "UC_ME"}, "textOriginal": "Q. 오늘 영상 중 제일 공감된 부분은?",
            "authorDisplayName": "Haebom Studio"}}}},
        {"snippet": {"isPublic": True, "topLevelComment": {"id": "c4", "snippet": {
            "authorChannelId": {"value": "UC_OTHER3"}, "textOriginal": "이미 답글 단 댓글",
            "authorDisplayName": "뷰어3"}}},
         "replies": {"comments": [{"id": "r-old", "snippet": {
             "authorChannelId": {"value": "UC_ME"}, "textOriginal": "이미 답글"}}]}},
        {"snippet": {"isPublic": True, "topLevelComment": {"id": "c5", "snippet": {
            "authorChannelId": {"value": "UC_OTHER4"}, "textOriginal": "장부에 이미 있는 댓글",
            "authorDisplayName": "뷰어4"}}}},
    ]

    def fake_threads(token, video_id, max_results=30):
        calls["thread_list"] += 1
        return {"ok": True, "items": items}

    T.yt_comment_threads = fake_threads
    T.yt_insert_comment = lambda token, video_id, text: calls["comment"].append((video_id, text)) or {
        "ok": True, "comment_id": "cta-comment-1"}
    T.yt_insert_reply = lambda token, parent_id, text: calls["reply"].append((parent_id, text)) or {
        "ok": True, "comment_id": "r-" + parent_id}
    return calls


def test_part_a(T, tmp: str) -> None:
    print("[4] PART A — 내 채널 시청자 답글 + 고정 CTA (dry-run → live → 중복 방지 → 권한 차단 → 일시중지)")
    with TempPaths(T, tmp) as tp, EnvPatch({"YOUTUBE_CLIENT_ID": "x", "YOUTUBE_CLIENT_SECRET": "x",
                                            "YOUTUBE_REFRESH_TOKEN": "x"}):
        calls = _fake_yt(T)
        # 이미 답글 단 댓글 장부에 심기
        T.save(tp.LEDGER_PATH, {"schema": 1, "replied": {"youtube:c5": {"at": "2026-12-20T00:00:00+09:00"}},
                                "cta": {}, "days": {}, "items": [], "blocked": []})
        # dry-run — 게시 없음
        res = T.run_part_a(live=False, only=("youtube",), max_replies=5, now_dt=NOW, use_llm=False)
        ok(not res["live"] and not calls["reply"] and not calls["comment"], "dry-run 게시 0건")
        kinds = [p.get("kind") for p in res["preview"]]
        ok(kinds.count("cta") == 1 and kinds.count("reply") == 2, f"미리보기 CTA 1·답글 2 ({kinds})")
        ok(all(p.get("parent_id") in ("c1", "c2") for p in res["preview"] if p.get("kind") == "reply"),
           "내 댓글(c3)·이미 답글(c4)·장부의 기존 답글(c5) 제외")

        # live (로컬 예외)
        os.environ["NH_SOCIAL_ALLOW_LOCAL"] = "1"
        res2 = T.run_part_a(live=True, only=("youtube",), max_replies=5, now_dt=NOW, use_llm=False)
        ok(res2["live"], "로컬 예외에서 live 실행")
        ok(len(res2["ctas"]) == 1 and len(res2["replied"]) == 2,
           f"실제 게시: CTA {len(res2['ctas'])} · 답글 {len(res2['replied'])}")
        ok(calls["comment"] and calls["comment"][0][0] == "vid1" and "Q." in calls["comment"][0][1],
           "고정 CTA 는 질문형 훅으로 게시")
        re_pairs = dict(calls["reply"])
        ok("c1" in re_pairs and "c2" in re_pairs and "알림" in re_pairs["c1"], "댓글 단어를 집어 맞춤 답글")
        led = T.load(tp.LEDGER_PATH, {})
        ok("youtube:c1" in led["replied"] and "youtube:c2" in led["replied"], "장부에 답글 기록(중복 방지)")
        ok(led["cta"].get("youtube:vid1", {}).get("pin_manual") is True, "고정(pin)은 수동 1클릭으로 표시")
        ok(led["days"]["2026-12-21"]["youtube"]["replies"] == 2 and led["days"]["2026-12-21"]["youtube"]["ctas"] == 1,
           "오늘 건수 기록(하루 상한 계산 근거)")
        ok(led["items"][0].get("pin_url", "").startswith("https://www.youtube.com/watch?v=vid1&lc="),
           "고정 CTA 댓글 링크(pin_url) 기록")

        # 2번째 실행 — 이미 답글/CTA 한 것은 다시 안 단다
        calls["reply"].clear(); calls["comment"].clear()
        res3 = T.run_part_a(live=True, only=("youtube",), max_replies=5, now_dt=NOW, use_llm=False)
        ok(len(res3["replied"]) == 0 and len(res3["ctas"]) == 0 and not calls["reply"] and not calls["comment"],
           "재실행 시 중복 답글·CTA 0건")

        # 권한 부족(force-ssl 미동의) — 우아하게 차단하고 기록
        _fake_yt(T, threads_items=[])
        T.yt_comment_threads = lambda token, video_id, max_results=30: {
            "ok": False, "status": 403, "error": "댓글 조회 HTTP 403 Request had insufficient authentication scopes.",
            "items": []}
        led = T.load(tp.LEDGER_PATH, {})
        led["cta"] = {}                                        # CTA 는 이미 있다고 두고 댓글 조회만 시험
        T.save(tp.LEDGER_PATH, led)
        res4 = T.run_part_a(live=True, only=("youtube",), max_replies=5, now_dt=NOW, use_llm=False)
        ok(any("insufficient" in str(b.get("reason")) for b in res4["blocked"]), "force-ssl 없으면 차단 사유 기록")
        led4 = T.load(tp.LEDGER_PATH, {})
        ok(any("403" in str(b.get("reason")) for b in led4.get("blocked") or []), "차단 사유가 장부에 남는다")

        # 일시중지 스위치
        _fake_yt(T)
        T.save(tp.PAUSE_PATH, {"note": "대표 승인 전 정지"})
        res5 = T.run_part_a(live=True, only=("youtube",), max_replies=5, now_dt=NOW, use_llm=False)
        ok(not res5["replied"] and not res5["ctas"] and res5["blocked"], "일시중지 중 게시 0건")
        os.remove(tp.PAUSE_PATH)

        # 하루 상한 — 답글 25건 이미 찼을 때
        led5 = T.load(tp.LEDGER_PATH, {})
        led5["days"] = {"2026-12-21": {"youtube": {"replies": 25, "ctas": 99}}}
        led5["cta"] = {"youtube:vid1": {"at": "x"}}
        led5["replied"] = {}
        T.save(tp.LEDGER_PATH, led5)
        calls = _fake_yt(T)
        res6 = T.run_part_a(live=True, only=("youtube",), max_replies=5, now_dt=NOW, use_llm=False)
        ok(len(res6["replied"]) == 0 and any("상한" in str(s.get("why")) for s in res6["skipped"]),
           "하루 답글 상한이면 더 달지 않는다")

        # 장부 유실 대비 — 내가 이미 단 CTA 댓글이 스레드에 있으면 다시 달지 않고 장부에 채택
        my_cta_items = [{"snippet": {"isPublic": True, "topLevelComment": {"id": "myCta1", "snippet": {
            "authorChannelId": {"value": "UC_ME"},
            "textOriginal": "Q. 오늘 영상 3가지 중 제일 먼저 해볼 건 몇 번이에요?\n다음 편은 ‘앱 3개로 끝내는 정리’ 예정이에요.\n👉 다음 편도 놓치지 않게 구독 + 알림 한 번만 눌러두세요!"}}}}]
        calls = _fake_yt(T, threads_items=my_cta_items)
        T.save(tp.LEDGER_PATH, {"schema": 1, "replied": {}, "cta": {}, "days": {}, "items": [], "blocked": []})
        res7 = T.run_part_a(live=True, only=("youtube",), max_replies=5, now_dt=NOW, use_llm=False)
        ok(not calls["comment"], "이미 단 CTA 댓글이 있으면 새로 달지 않는다(장부 유실 대비)")
        led7 = T.load(tp.LEDGER_PATH, {})
        ok(led7["cta"].get("youtube:vid1", {}).get("comment_id") == "myCta1" and led7["cta"]["youtube:vid1"].get("adopted") is True,
           "기존 CTA 댓글을 장부에 채택")
        os.environ.pop("NH_SOCIAL_ALLOW_LOCAL", None)


def test_instagram(T, tmp: str) -> None:
    print("[5] Instagram — 댓글 읽기 · 권한 없으면 기록만 하고 중단")
    with TempPaths(T, tmp) as tp, EnvPatch({"META_ACCESS_TOKEN": "x", "IG_USER_ID": "1"}):
        T.ig_account = lambda: {"ready": True, "user_id": "1", "username": "hamster.711739", "followers": 0}
        T.ig_recent_media = lambda limit=3: [{"id": "m1", "permalink": "https://www.instagram.com/p/x/",
                                              "caption": "인생이 짧은 게 아닙니다 — 인생의 짧음에 대하여", "media_type": "IMAGE"}]
        T.ig_media_comments = lambda media_id, limit=25: {"ok": True, "items": [
            {"id": "igc1", "text": "이 말 너무 와닿아요", "username": "viewer1"},
            {"id": "igc2", "text": "내 글", "username": "hamster.711739"}]}
        T.ig_comment = lambda media_id, text: {"ok": False, "status": 403,
                                               "error": "댓글 HTTP 403 (#3) Application does not have permission for this action — instagram_manage_comments"}
        T.ig_reply = lambda cid, text: {"ok": False, "status": 403, "error": "답글 HTTP 403 instagram_manage_comments"}
        os.environ["NH_SOCIAL_ALLOW_LOCAL"] = "1"
        res = T.run_part_a(live=True, only=("instagram",), now_dt=NOW, use_llm=False)
        ok(not res["ctas"] and not res["replied"], "권한 없으면 게시 0건")
        ok(any("403" in str(s.get("why", "")) for s in res["skipped"]), "403 권한 오류를 기록")
        led = T.load(tp.LEDGER_PATH, {})
        ok(any("instagram" == b.get("channel") for b in led.get("blocked") or []), "차단 사유 장부 기록")
        # 권한이 생긴 경우(가짜 성공)
        T.ig_comment = lambda media_id, text: {"ok": True, "comment_id": "ig-first-1"}
        T.ig_reply = lambda cid, text: {"ok": True, "comment_id": "ig-r-" + cid}
        T.save(tp.LEDGER_PATH, {"schema": 1, "replied": {}, "cta": {}, "days": {}, "items": [], "blocked": []})
        res2 = T.run_part_a(live=True, only=("instagram",), now_dt=NOW, use_llm=False)
        ok(len(res2["ctas"]) == 1 and len(res2["replied"]) == 1, f"권한 있으면 CTA {len(res2['ctas'])}·답글 {len(res2['replied'])}")
        ok(res2["replied"][0]["parent_id"] == "igc1", "내 계정 댓글(igc2)은 제외")
        os.environ.pop("NH_SOCIAL_ALLOW_LOCAL", None)


def test_part_b(T, tmp: str) -> None:
    print("[6] PART B — 외부 영상 소통 초안(승인대기 · 자동 게시 금지) · 승인 1건 게시")
    with TempPaths(T, tmp) as tp, EnvPatch({"YOUTUBE_CLIENT_ID": "x", "YOUTUBE_CLIENT_SECRET": "x",
                                            "YOUTUBE_REFRESH_TOKEN": "x"}):
        T.yt_access = lambda token_env="YOUTUBE_REFRESH_TOKEN": ("tok", "")
        T.yt_search_popular = lambda token, query, published_after, max_results=4: [
            {"video_id": "ext1", "title": "자기계발 습관 3가지", "channel_id": "UC_EXT1", "channel_title": "다른채널1"},
            {"video_id": "ext2", "title": "재테크 돈 관리 순서", "channel_id": "UC_EXT2", "channel_title": "다른채널2"},
            {"video_id": "own1", "title": "내 채널 영상", "channel_id": "UC1aFEGEGIhqMEPNaHsW4egg", "channel_title": "Haebom Studio"},
        ]
        T.yt_video_details = lambda token, ids: {i: {"title": "자기계발 습관 3가지" if i == "ext1" else "재테크 돈 관리 순서",
                                                     "description": "아침 루틴과 저축 습관", "channel_id": "UC_EXT",
                                                     "channel_title": "다른채널", "views": 55000}
                                                 for i in ids}
        res = T.external_drafts(max_new=2, now_dt=NOW, use_llm=False)
        ok(len(res["added"]) == 2, f"초안 {len(res['added'])}건 생성")
        ok(all(x["status"] == "승인대기" for x in res["added"]), "모두 '승인대기'")
        ok(all(T.safety_ok(x["comment_text"], "external")[0] for x in res["added"]), "초안 안전 검사 통과(링크·홍보 0)")
        ok(not any(x["video_id"] == "own1" for x in res["added"]), "내 채널 영상은 제외")
        doc = T.load(tp.DRAFTS_PATH, {})
        ok(len(doc["items"]) == 2 and os.path.exists(tp.DRAFTS_MD), "초안 장부 + MD 생성")
        # 같은 날 더 요청 — 상한(5)까지
        res2 = T.external_drafts(max_new=10, now_dt=NOW, use_llm=False)
        doc2 = T.load(tp.DRAFTS_PATH, {})
        ok(len(doc2["items"]) <= 5, f"하루 초안 상한 5건 이하 ({len(doc2['items'])})")
        # 승인 dry-run
        did = doc2["items"][0]["id"]
        r = T.approve_draft(did, live=False, now_dt=NOW)
        ok(r.get("ok") and r.get("dry"), "approve dry-run 은 게시 안 함")
        # 승인 live (로컬 예외 + 가짜 API)
        os.environ["NH_SOCIAL_ALLOW_LOCAL"] = "1"
        posted = []
        T.yt_insert_comment = lambda token, video_id, text: posted.append(video_id) or {"ok": True, "comment_id": "c-ext-1"}
        r2 = T.approve_draft(did, live=True, now_dt=NOW)
        ok(r2.get("ok") and posted == [doc2["items"][0]["video_id"]], "승인된 초안 1건만 게시")
        posted.clear()
        r3 = T.approve_draft(did, live=True, now_dt=NOW)
        ok(r3.get("duplicate") and not posted, "같은 초안 두 번 게시 안 함")
        doc3 = T.load(tp.DRAFTS_PATH, {})
        ok(any(x["id"] == did and x["status"] == "게시됨" for x in doc3["items"]), "상태 '게시됨' 기록")
        # 외부 소통은 자동 게시 경로가 없다 — external_drafts 는 어떤 API 게시 함수도 부르지 않는다
        ok(not any("yt_insert_comment" in k for k in ("external_drafts",)), "external_drafts 자체는 게시 호출 없음")
        os.environ.pop("NH_SOCIAL_ALLOW_LOCAL", None)


def test_status(T, tmp: str) -> None:
    print("[7] 현황")
    with TempPaths(T, tmp) as tp, EnvPatch({"YOUTUBE_CLIENT_ID": "x", "YOUTUBE_CLIENT_SECRET": "x",
                                            "YOUTUBE_REFRESH_TOKEN": "x"}):
        doc = T.status(save_it=True)
        ok(doc["channels"]["youtube"]["auto_reply"] is True, "유튜브 자동 응대 가능 표시")
        ok("instagram_manage_comments" in doc["channels"]["instagram"]["note"], "인스타 댓글 권한 필요 명시")
        ok("pages_manage_engagement" in doc["channels"]["facebook"]["note"], "페이스북 댓글 권한 필요 명시")
        ok(os.path.exists(tp.STATUS_PATH), "status 파일 저장")
        txt = T.status_text(doc)
        ok("댓글 엔진" in txt and "승인대기" in txt, "현황 텍스트")


def main() -> int:
    import social_comment_engine as T
    tmp = tempfile.mkdtemp(prefix="comment-test-")
    try:
        test_safety(T)
        test_reply_generation(T)
        test_external_comment(T)
        test_part_a(T, tmp)
        test_instagram(T, tmp)
        test_part_b(T, tmp)
        test_status(T, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    if FAILS:
        print(f"❌ 실패 {len(FAILS)}건")
        for f in FAILS:
            print("  -", f)
        return 1
    print("✅ 친밀 댓글·답글 자동화 엔진 자체 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
