#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🧵 Threads 제휴마케팅 파이프라인 자체 점검 (네트워크 0회 · 저장소 data 무변경).

무엇을 확인하나
  · 데이터 원천: 쿠팡파트너스 단축 링크(DK_PRODUCTS) · Gumroad 게시 상품 URL · 자사 무료 도구 URL
  · 그날의 5세트 구성: 쿠팡 2 + Gumroad 고서 오디오북 + 돈줄/마트팝 + 무료 웹툴 · 날마다 다른 상품
  · 해외 바이럴 스레드 구조: ① 1줄 훅(첫 줄) → ② 비교·실사용 팁 → ③ 첫 댓글에 링크 + 대가성 고지
  · 500자 상한 · https 링크 · 쿠팡파트너스 고지 문구 · 허위·과장 0건 · 체험 사칭 0건 · 개인정보 0건
  · 주식분석기: '투자 권유가 아닙니다' + 매수·매도 0건
  · 큐 생성(멱등) · data/threads-affiliate-queue.md · data/sns-omnibus-board.md 섹션 병합(중복 0)
  · 정직한 모드: 토큰 없으면 1클릭 큐만(게시 0) · dry-run 게시 0 · live(로컬 예외) 가짜 API 로 게시·댓글 기록
  · 안전 스위치: 일시중지 · 가드(하루 상한) 차단 · 실패 3회 → 실패 상태

    python3 scripts/test_threads_affiliate.py
"""
from __future__ import annotations

import copy
import os
import shutil
import sys
import tempfile
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


class TempPaths:
    """쓰기 경로를 임시 폴더로 돌린다(저장소 data 무변경)."""

    def __init__(self, T, tmp: str):
        self.T, self.tmp = T, tmp
        self.names = ("QUEUE_PATH", "QUEUE_MD", "OMNIBUS_BOARD", "PAUSE_PATH")

    def __enter__(self):
        self.saved = {}
        for n in self.names:
            self.saved[n] = getattr(self.T, n)
            new_path = os.path.join(self.tmp, os.path.basename(self.saved[n]))
            setattr(self.T, n, new_path)
            setattr(self, n, new_path)
        return self

    def __exit__(self, *exc):
        for n, v in self.saved.items():
            setattr(self.T, n, v)


def _iter_items(T, day: str):
    ordinal = date.fromisoformat(day).toordinal()
    for spec in T.pick_specs(day):
        yield T.build_item(day, spec, ordinal)


def test_sources(T) -> None:
    print("[1] 데이터 원천 — 쿠팡파트너스 · Gumroad · 무료 도구")
    dk = T.dk_products()
    ok(len(dk) >= 10, f"쿠팡파트너스 DK_PRODUCTS {len(dk)}종")
    ok(all(str(p.get("link", "")).startswith("https://link.coupang.com/") for p in dk),
       "모든 쿠팡 링크가 link.coupang.com 단축 링크")
    ok(all(p.get("hook") and p.get("crit") and p.get("price") for p in dk),
       "상품마다 훅·비교 기준·표기 가격 존재")
    books = T.gumroad_books()
    ok(len(books) >= 1, f"Gumroad 게시 고서 오디오북 {len(books)}종")
    ok(all(str(b.get("url", "")).startswith("https://moneyarchivelab.gumroad.com/") for b in books),
       "Gumroad URL 이 실제 게시 도메인")
    ok(all(b.get("audiobook") for b in books), "Gumroad 후보 전부 오디오북 포함 상품")
    L = T.links()
    ok(all(str(L.get(k, "")).startswith("https://") for k in
           ("donjul", "moneytools", "tools", "martpop", "gumroad", "linktree", "site")),
       "자사 도구·허브 링크 7종 https")
    ok("donjul-scanner" in str(L.get("donjul")) and "moneytools" in str(L.get("moneytools")),
       "돈줄스캐너 · 무료 계산기 URL")
    f = T._funnel()
    ok("쿠팡파트너스" in str((f.get("disclosures") or {}).get("affiliate_ko")), "퍼널에 제휴 고지 문구 존재")
    ok(len(T.WEBTOOLS) >= 12, f"무료 웹툴 아이디어 {len(T.WEBTOOLS)}종")


def test_pick_variety(T) -> None:
    print("[2] 그날의 5세트 — 구성 · 날짜별 회전")
    p = T.pick_specs("2026-12-22")
    ok(len(p) == 5, f"5세트 ({len(p)})")
    kinds = [x["kind"] for x in p]
    ok(kinds[:2] == ["coupang", "coupang"], "1~2번 쿠팡파트너스 2건")
    ok(kinds[2] == "gumroad", "3번 Gumroad 고서 오디오북")
    ok(kinds[3] in ("donjul", "martpop"), "4번 돈줄스캐너/마트팝 프로")
    ok(kinds[4] == "webtools", "5번 무료 웹툴")
    ok(p[0]["source"]["id"] != p[1]["source"]["id"], "쿠팡 두 상품은 서로 다름")
    ok(len({x["source"].get("id") for x in p}) == 5, "같은 날 5세트 전부 다른 소재")
    seen = set()
    for d in ("2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25", "2026-12-26"):
        ids = tuple(x["source"].get("id") for x in T.pick_specs(d))
        ok(ids not in seen, f"{d} 세트가 이전 날과 다름")
        seen.add(ids)
    ok([x["kind"] for x in T.pick_specs("2026-12-22")][3] != [x["kind"] for x in T.pick_specs("2026-12-23")][3],
       "4번 슬롯 돈줄↔마트팝 날짜 교대")


def test_build_and_validate(T) -> None:
    print("[3] 생성물 검사 — 훅 → 비교 팁 → 첫 댓글 링크 + 대가성 고지")
    days = ("2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27")
    total = 0
    for d in days:
        for it in _iter_items(T, d):
            total += 1
            full = it["text"] + "\n" + it["comment"]
            ok(not it.get("problems"), f"{it['id']} 자동 검사 통과 {it.get('problems') or ''}")
            ok(len(it["text"]) <= 500 and len(it["comment"]) <= 500,
               f"{it['id']} 500자 상한 (본문 {len(it['text'])} · 댓글 {len(it['comment'])})")
            ok(it["text"].splitlines()[0].strip() == it["hook"].strip(), f"{it['id']} 첫 줄 = 1줄 훅")
            ok(len(it["text"].split("\n\n")) >= 3, f"{it['id']} 훅→팁→마무리 문단 구조")
            ok(it["link"] in it["comment"] and it["comment"].count("https://") >= 1,
               f"{it['id']} 첫 댓글에 링크")
            ok("·" in it["text"], f"{it['id']} 불릿 비교·팁 포함")
            ok(not any(w in full for w in T.EXAGGERATIONS), f"{it['id']} 허위·과장 문구 0건")
            ok(not any(w in full for w in T.EXPERIENCE_CLAIMS), f"{it['id']} 체험 사칭 0건")
            kind = it["kind"]
            if kind == "coupang":
                ok(T.COUPANG_DISCLOSURE in it["comment"], f"{it['id']} 쿠팡파트너스 대가성 고지 문구")
                ok("#광고" in it["text"], f"{it['id']} 본문 #광고 표기")
                ok("link.coupang.com" in it["link"], f"{it['id']} 쿠팡 제휴 링크")
            elif kind == "gumroad":
                ok("광고" in it["comment"] and "판매 링크" in it["comment"], f"{it['id']} 자사 상품 광고 표기")
                ok("#광고" in it["text"], f"{it['id']} 본문 #광고 표기")
                ok("gumroad.com" in it["link"], f"{it['id']} Gumroad 링크")
            else:
                ok("대가성" in it["comment"], f"{it['id']} 자사 도구 대가성 고지")
            if kind == "donjul":
                ok("투자 권유가 아닙니다" in full, f"{it['id']} 투자 권유 아님 면책")
                ok("매수" not in full and "매도" not in full, f"{it['id']} 매수·매도 금지어 0건")
                ok("빨강" in full and "파랑" in full, f"{it['id']} 빨강·파랑 표시 설명")
            if kind == "martpop":
                ok("mart-pop-studio" in it["link"], f"{it['id']} 마트팝 프로 링크")
            if kind == "webtools":
                ok(("moneytools" in it["link"]) or ("live-tools" in it["link"]), f"{it['id']} 무료 웹툴 링크")
    ok(total == 30, f"6일 × 5세트 = {total}건 전부 검사")
    # 모든 쿠팡 상품 · 모든 Gumroad 상품 · 모든 웹툴 · 모든 훅 변형이 검사를 통과해야 한다
    bad = []
    for i, p in enumerate(T.dk_products()):
        it = T.build_coupang(p, i)
        it["problems"] = T.validate_item(it)
        if it["problems"]:
            bad.append((p.get("id"), it["problems"]))
    ok(not bad, f"쿠팡 전체 {len(T.dk_products())}종 생성·검사 통과 {bad[:2]}")
    bad = []
    for i, b in enumerate(T.gumroad_books()):
        it = T.build_gumroad(b, i)
        if T.validate_item(it):
            bad.append((b.get("id"), T.validate_item(it)))
    ok(not bad, f"Gumroad 전체 {len(T.gumroad_books())}종 생성·검사 통과 {bad[:2]}")
    bad = []
    for i, w in enumerate(T.WEBTOOLS):
        for o in (i, i + 1):
            it = T.build_webtools(w, o)
            if T.validate_item(it):
                bad.append((w.get("id"), T.validate_item(it)))
    ok(not bad, f"무료 웹툴 {len(T.WEBTOOLS)}종 × 훅 변형 전부 통과 {bad[:2]}")
    bad = []
    for o in range(3):
        for it in (T.build_donjul(o), T.build_martpop(o)):
            if T.validate_item(it):
                bad.append((it["kind"], T.validate_item(it)))
    ok(not bad, f"돈줄·마트팝 훅 변형 3×2 통과 {bad[:2]}")
    # dk15 '무조건' 같은 데이터 훅도 과장 문구로 남지 않는다
    dk15 = next((p for p in T.dk_products() if p.get("id") == "dk15"), None)
    if dk15:
        it = T.build_coupang(dk15, 0)
        ok("무조건" not in it["text"] and "무작정" in it["text"], "과장 단어가 든 훅은 자연스럽게 다듬어 생성")
    # 광고 링크가 아닌 안내 링크(무료 웹툴)에도 같은 형식의 첫 댓글이 붙는다
    wt = next(it for it in _iter_items(T, "2026-12-22") if it["kind"] == "webtools")
    ok(wt["comment"].splitlines()[0].startswith("🔗"), "첫 댓글 첫 줄 = 링크")


def test_validate_catches(T) -> None:
    print("[4] 검사기 — 고의 위반을 실제로 잡는가")
    good = next(it for it in _iter_items(T, "2026-12-22") if it["kind"] == "coupang")
    bad = copy.deepcopy(good)
    bad["comment"] = bad["comment"].replace(T.COUPANG_DISCLOSURE, "")
    ok(any("대가성" in p for p in T.validate_item(bad)), "대가성 고지 누락 → 차단")
    bad = copy.deepcopy(good)
    bad["text"] = bad["text"] + "\n완벽한 100% 상품"
    ok(any("과장" in p for p in T.validate_item(bad)), "허위·과장 문구 → 차단")
    bad = copy.deepcopy(good)
    bad["text"] = bad["text"] + "\n문의 010-9101-3262"
    ok(any("개인정보" in p for p in T.validate_item(bad)), "개인정보 → 차단")
    bad = copy.deepcopy(good)
    bad["link"] = "https://evil.example/a/1"
    bad["comment"] = "🔗 " + bad["link"] + "\n" + T.COUPANG_DISCLOSURE
    ok(any("호스트" in p for p in T.validate_item(bad)), "허용 밖 링크 호스트 → 차단")
    bad = copy.deepcopy(good)
    bad["text"] = bad["text"] * 5
    ok(any("500자" in p or "자 >" in p for p in T.validate_item(bad)), "500자 초과 → 차단")
    dj = next(it for it in _iter_items(T, "2026-12-22") if it["kind"] == "donjul")
    bad = copy.deepcopy(dj)
    bad["text"] = bad["text"] + "\n오늘 매수 추천"
    ok(any("매수" in p for p in T.validate_item(bad)), "주식분석기 매수·매도 금지어 → 차단")
    bad = copy.deepcopy(dj)
    bad["text"] = bad["text"].replace("투자 권유가 아닙니다", "참고용")
    bad["comment"] = bad["comment"].replace("투자 권유가 아닙니다", "참고용")
    ok(any("면책" in p for p in T.validate_item(bad)), "투자 권유 아님 면책 누락 → 차단")


def test_queue_and_board(T, tmp: str) -> None:
    print("[5] 큐 생성(멱등) · 큐 md · 옴니버스 보드 섹션 병합")
    with TempPaths(T, tmp) as tp:
        with open(tp.OMNIBUS_BOARD, "w", encoding="utf-8") as f:
            f.write("# 📋 SNS 옴니버스 1클릭 게시 보드\n\n## TikTok(9:16)\n\n### 기존 영상\n- 게시 화면: https://www.tiktok.com/\n")
        q = T.ensure_day("2026-12-22")
        ok(len(q.get("items") or []) == 5, "ensure_day → 오늘 5세트")
        ok(os.path.exists(tp.QUEUE_PATH) and os.path.exists(tp.QUEUE_MD), "queue.json · queue.md 생성")
        md = open(tp.QUEUE_MD, encoding="utf-8").read()
        ok("Threads 제휴 1클릭 큐 — 2026-12-22" in md and "[본문]" in md and "[첫 댓글]" in md,
           "1클릭 큐 md: 본문·첫 댓글 블록")
        ok("https://www.threads.net/" in md and "쿠팡 파트너스 활동" in md, "게시 화면·대가성 고지 포함")
        ok("1클릭 모드" in md, "토큰 없으면 1클릭 모드로 정직하게 표시")
        ids0 = [x["id"] for x in q["items"]]
        q2 = T.ensure_day("2026-12-22")
        ok([x["id"] for x in q2["items"]] == ids0, "같은 날 다시 불러도 같은 세트(중복 생성 0)")
        saved = T.load(tp.QUEUE_PATH, {})
        ok(len(saved.get("items") or []) == 5, "queue.json 에도 5건")
        board = open(tp.OMNIBUS_BOARD, encoding="utf-8").read()
        ok("Threads 제휴 1클릭 큐" in board and "🧵" in board, "옴니버스 보드에 Threads 제휴 섹션")
        ok("# 📋 SNS 옴니버스" in board and "TikTok(9:16)" in board, "기존 옴니버스 내용 보존")
        ok(board.count(T.MARK_START) == 1 and board.count(T.MARK_END) == 1, "섹션 마커 1쌍")
        T.sync_omnibus_board()
        T.sync_omnibus_board()
        board2 = open(tp.OMNIBUS_BOARD, encoding="utf-8").read()
        ok(board2.count(T.MARK_START) == 1 and board2.count("Threads 제휴 1클릭 큐") == 1, "다시 동기화해도 중복 0")
        q3 = T.ensure_day("2026-12-23")
        ok(q3.get("day") == "2026-12-23" and len(q3.get("items") or []) == 5, "다음 날 → 새 5세트")
        ok(len(q3.get("archive") or []) == 5, "전날 세트는 archive 로 보존")
        ok("2026-12-23" in open(tp.QUEUE_MD, encoding="utf-8").read(), "큐 md 도 새 날짜로 갱신")
        q4 = T.ensure_day("2026-12-23", force=True)
        ok(len(q4.get("items") or []) == 5 and len(q4.get("archive") or []) == 10, "force 재생성 시 기존 세트 archive")
        ok(T.board_section({"items": []}) == "", "세트 없으면 빈 섹션")


def test_queue_mode_and_dryrun(T, tmp: str) -> None:
    print("[6] 정직한 모드 — 토큰 없으면 게시 0 · dry-run 게시 0")
    saved_env = {k: os.environ.pop(k, None) for k in
                 ("THREADS_ACCESS_TOKEN", "THREADS_USER_ID", "NH_SOCIAL_ALLOW_LOCAL", "GITHUB_ACTIONS")}
    try:
        with TempPaths(T, tmp):
            ok(not T.threads_ready(), "토큰 없음 → threads_ready False")
            res = T.publish_pending(live=True, max_n=1, day="2026-12-22")
            ok(res["mode"] == "queue" and not res["published"], "토큰 없으면 live 라도 게시 0 · 1클릭 큐")
            ok("미연결" in res.get("reason", ""), "사유에 토큰 미연결 명시")
            ok(len(T.load(T.QUEUE_PATH, {}).get("items") or []) == 5, "큐 5세트는 생성됨")
            doc = T.status("2026-12-22")
            ok(doc["auto_ready"] is False and doc["total"] == 5 and doc["counts"]["대기"] == 5, "status: 1클릭·대기 5")
            ok("1클릭 큐" in T.status_text(doc), "status_text 표시")
            # 토큰이 있어도 dry-run 은 게시하지 않는다
            os.environ["THREADS_ACCESS_TOKEN"] = "fake-token"
            os.environ["THREADS_USER_ID"] = "12345"
            res2 = T.publish_pending(live=False, max_n=1, day="2026-12-22")
            ok(res2["mode"] == "auto" and res2["live"] is False, "토큰 있음 → auto 모드(시험)")
            ok(not res2["published"] and len(res2["preview"]) == 1, "dry-run 미리보기 1건 · 게시 0")
            ok(all(x["status"] == "대기" for x in T.load(T.QUEUE_PATH, {}).get("items") or []), "dry-run 후에도 전부 대기")
            # 러너 밖에서는 --live 도 게시하지 않는다
            res3 = T.publish_pending(live=True, max_n=1, day="2026-12-22")
            ok(res3["live"] is False and not res3["published"], "러너 밖 --live → 게시 0")
    finally:
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_live_publish_with_fake_api(T, tmp: str) -> None:
    print("[7] 무인 게시(가짜 API) — 본문 + 첫 댓글 제휴 링크 · 가드 · 일시중지 · 실패 처리")
    saved_env = {k: os.environ.pop(k, None) for k in
                 ("THREADS_ACCESS_TOKEN", "THREADS_USER_ID", "NH_SOCIAL_ALLOW_LOCAL", "GITHUB_ACTIONS")}
    import social_publish as SP
    real_pub = SP.threads_publish
    real_gc, real_gr = T._guard_check, T._guard_record
    try:
        os.environ["THREADS_ACCESS_TOKEN"] = "fake-token"
        os.environ["THREADS_USER_ID"] = "12345"
        os.environ["NH_SOCIAL_ALLOW_LOCAL"] = "1"
        calls: list = []

        def fake_pub(text, image="", reply=""):
            calls.append({"text": text, "image": image, "reply": reply})
            n = len(calls)
            return {"ok": True, "media_id": f"m{n}", "url": f"https://www.threads.net/@me/post/m{n}",
                    "reply": {"ok": True, "reply_id": f"r{n}"}}

        guard_calls = {"check": 0, "record": 0}
        guard_state = {"ok": True}

        def fake_gc(item):
            guard_calls["check"] += 1
            return {"ok": guard_state["ok"], "remain": 4 if guard_state["ok"] else 0,
                    "reason": "" if guard_state["ok"] else "오늘 상한 도달(4/4건) — 내일 다시"}

        def fake_gr(item, url):
            guard_calls["record"] += 1

        SP.threads_publish = fake_pub
        T._guard_check, T._guard_record = fake_gc, fake_gr
        with TempPaths(T, tempfile.mkdtemp(prefix="b1-", dir=tmp)):
            q = T.ensure_day("2026-12-22")
            ok(len(q["items"]) == 5, "시작: 5세트 대기")
            res = T.publish_pending(live=True, max_n=1, day="2026-12-22")
            ok(res["live"] is True and len(res["published"]) == 1, "1회차 — 1건 게시")
            c0 = calls[0]
            ok(c0["text"] == q["items"][0]["text"] and c0["reply"] == q["items"][0]["comment"],
               "본문 게시 + 첫 댓글(제휴 링크·대가성 고지) 자동")
            ok(("https://link.coupang.com/" in c0["reply"]) and (T.COUPANG_DISCLOSURE in c0["reply"]),
               "첫 댓글에 쿠팡 링크 + 대가성 문구")
            saved = T.load(T.QUEUE_PATH, {})
            it0 = saved["items"][0]
            ok(it0["status"] == "게시됨" and it0["media_id"] == "m1" and it0["reply_id"] == "r1"
               and it0["posted_url"].endswith("/m1"), "게시 장부: 상태·media_id·reply_id·url")
            ok(guard_calls["record"] == 1, "rate guard 에 1건 기록")
            ok("게시됨" in open(T.QUEUE_MD, encoding="utf-8").read(), "큐 md 상태 갱신")
            res2 = T.publish_pending(live=True, max_n=1, day="2026-12-22")
            ok(len(res2["published"]) == 1 and calls[1]["text"] == q["items"][1]["text"],
               "2회차 — 다음 대기 1건 게시(중복 0)")
            # 하루 상한 → 게시하지 않고 사유 기록
            guard_state["ok"] = False
            res3 = T.publish_pending(live=True, max_n=1, day="2026-12-22")
            ok(not res3["published"] and any("상한" in str(s.get("why")) for s in res3["skipped"]),
               "가드 차단 시 게시 0 · 사유 기록")
            ok(len(calls) == 2, "차단 회차에 API 호출 0")
            # 일시중지 파일
            guard_state["ok"] = True
            T.save(T.PAUSE_PATH, {"note": "대표 승인 전 정지"})
            res4 = T.publish_pending(live=True, max_n=1, day="2026-12-22")
            ok(res4["ok"] is False and not res4["published"] and "일시중지" in res4.get("reason", ""),
               "일시중지 중 게시 0")

        # 첫 댓글 실패는 게시 성공으로 남기되 수동 안내
        with TempPaths(T, tempfile.mkdtemp(prefix="b2-", dir=tmp)):
            def fake_pub_reply_fail(text, image="", reply=""):
                return {"ok": True, "media_id": "m9", "url": "https://www.threads.net/@me/post/m9",
                        "reply": {"ok": False, "error": "답글 게시 HTTP 500"}}

            SP.threads_publish = fake_pub_reply_fail
            T.ensure_day("2026-12-22")
            res5 = T.publish_pending(live=True, max_n=1, day="2026-12-22")
            it = T.load(T.QUEUE_PATH, {})["items"][0]
            ok(len(res5["published"]) == 1 and it["status"] == "게시됨" and "첫 댓글" in it["error"],
               "첫 댓글 실패 → 게시됨 + 수동 댓글 안내 기록")

        # 게시 자체 실패 → 대기 유지, 3회째 실패 확정
        with TempPaths(T, tempfile.mkdtemp(prefix="b3-", dir=tmp)):
            def fake_pub_fail(text, image="", reply=""):
                return {"ok": False, "error": "컨테이너 생성 HTTP 400 bad token"}

            SP.threads_publish = fake_pub_fail
            T.ensure_day("2026-12-22")
            for i in range(1, 4):
                T.publish_pending(live=True, max_n=1, day="2026-12-22")
                it = T.load(T.QUEUE_PATH, {})["items"][0]
            ok(it["status"] == "실패" and it["attempts"] == 3 and "bad token" in it["error"],
               "실패 3회 → 실패 상태 확정(무한 재시도 방지)")
    finally:
        SP.threads_publish = real_pub
        T._guard_check, T._guard_record = real_gc, real_gr
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_omnibus_render_keeps_threads_section(T, tmp: str) -> None:
    print("[8] 옴니버스 보드 재생성에도 Threads 제휴 섹션 유지")
    import sns_omnibus as O
    real_board = O.BOARD_PATH
    try:
        with TempPaths(T, tmp) as tp:
            O.BOARD_PATH = tp.OMNIBUS_BOARD
            T.ensure_day("2026-12-22")
            ob = {"schema": 1, "items": [{"id": "x:tiktok", "channel": "tiktok", "label": "TikTok(9:16)",
                                          "title": "기존 영상", "copy_text": "문안", "video_url": "u",
                                          "post_url": "https://www.tiktok.com/", "how": "붙여넣기"}]}
            O.render_board(ob)
            b = open(tp.OMNIBUS_BOARD, encoding="utf-8").read()
            ok("SNS 옴니버스 1클릭 게시 보드" in b and "TikTok(9:16)" in b, "옴니버스 원래 섹션 유지")
            ok("Threads 제휴 1클릭 큐" in b and b.count(T.MARK_START) >= 1, "재생성 후에도 Threads 제휴 섹션")
            T.sync_omnibus_board()
            b2 = open(tp.OMNIBUS_BOARD, encoding="utf-8").read()
            ok(b2.count(T.MARK_START) == 1, "재생성 + sync 후 마커 1쌍")
            ok("TikTok(9:16)" in b2, "TikTok 섹션도 그대로")
    finally:
        O.BOARD_PATH = real_board


def main() -> int:
    import threads_affiliate as T
    tmp = tempfile.mkdtemp(prefix="threads-affiliate-test-")
    try:
        test_sources(T)
        test_pick_variety(T)
        test_build_and_validate(T)
        test_validate_catches(T)
        test_queue_and_board(T, tmp)
        test_queue_mode_and_dryrun(T, tmp)
        test_live_publish_with_fake_api(T, tmp)
        test_omnibus_render_keeps_threads_section(T, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    if FAILS:
        print(f"❌ 실패 {len(FAILS)}건")
        for f in FAILS:
            print("  -", f)
        return 1
    print("✅ Threads 제휴마케팅 파이프라인 자체 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
