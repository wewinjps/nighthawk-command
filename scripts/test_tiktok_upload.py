#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TikTok 공식 Inbox Draft 초안 전송 어댑터 자체 점검 (2026-12-24 · 네트워크 0회 · 저장소 data 무변경).

무엇을 확인하나
  · 청크 계산(공식 Transfer Media Files 규칙: 5MB~64MB/청크 · 마지막 ≤128MB · 64MB 이하 1청크)
  · OAuth 토큰 리프레시 모킹(요청 형식 · 회전 refresh_token · 토큰 값 비노출)
  · 회전 토큰의 GitHub Secret 저장 경로(성공/미설정 경고)
  · AI 라벨: is_aigc True 만 캡션 표시(중복 0) · False 는 라벨 금지 · Inbox API 에 is_aigc 필드 없음 확인
  · 안전 가드: 중복(자산 ID · SHA256) 차단 · 하루 상한 3편(상한 3 고정)
  · dry-run 모드(네트워크 0회) · 러너 밖 live 차단
  · 업로드 성공 흐름: init(요청 본문 source_info 뿐) → 청크 PUT(Content-Range) → status 폴링
  · 에러 핸들링: spam_risk · 401 · 416 · FAILED · 파일 없음 · 확장자 · 모드 거부 · 토큰 실패
  · sns_omnibus 연결: TIKTOK_AUTO_DRAFT=1 일 때만 auto, 기본은 1클릭 큐 유지

    python3 scripts/test_tiktok_upload.py
"""
from __future__ import annotations

import contextlib
import io
import json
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


@contextlib.contextmanager
def temp_ledger(TU, tmp: str):
    saved = (TU.LEDGER_PATH, TU.QUEUE_PATH, TU.YT_PUBLISH_PATH)
    TU.LEDGER_PATH = os.path.join(tmp, "tiktok-draft-ledger.json")
    TU.QUEUE_PATH = os.path.join(tmp, "sns-omnibus-queue.json")
    TU.YT_PUBLISH_PATH = os.path.join(tmp, "yt-channels-publish.json")
    try:
        yield
    finally:
        TU.LEDGER_PATH, TU.QUEUE_PATH, TU.YT_PUBLISH_PATH = saved


@contextlib.contextmanager
def fake_http(TU, handler):
    """TU._http 를 갈아 끼우고 호출 기록을 돌려준다."""
    calls: list[dict] = []
    real = TU._http

    def _fake(url, *, method="GET", headers=None, data=None, timeout=60):
        rec = {"url": url, "method": method, "headers": dict(headers or {}), "data": data}
        calls.append(rec)
        res = handler(rec, len(calls) - 1)
        if res is None:
            raise AssertionError(f"예상치 못한 HTTP 호출: {method} {url}")
        return res

    TU._http = _fake
    try:
        yield calls
    finally:
        TU._http = real


def _env(**kw):
    base = {"TIKTOK_MODE": "inbox_draft", "TIKTOK_SANDBOX": "1",
            "TIKTOK_SANDBOX_CLIENT_KEY": "sbaww5vspdskyybst5",
            "TIKTOK_SANDBOX_CLIENT_SECRET": "test-secret-not-real",
            "TIKTOK_REFRESH_TOKEN": "refresh-old-not-real", "TIKTOK_ACCESS_TOKEN": "access-old-not-real"}
    base.update(kw)
    return base


def _video(tmp: str, name: str = "v.mp4", size: int = 6_402_042) -> str:
    p = os.path.join(tmp, name)
    with open(p, "wb") as f:
        f.write(b"\x00" * size)
    return p


TOKEN_BODY = {"access_token": "access-new-not-real", "expires_in": 7200,
              "open_id": "open-id-test", "refresh_expires_in": 15552000,
              "refresh_token": "refresh-new-not-real",
              "scope": "user.info.basic,video.upload,video.publish", "token_type": "Bearer"}


# ─────────────────────────────────────────────────────────────────────────────
def test_chunks(TU) -> None:
    print("[1] 청크 계산 (공식 Transfer Media Files 규칙)")
    m = TU.compute_chunks(4_194_304)
    ok(m["chunk_size"] == 4_194_304 and m["total_chunk_count"] == 1, "4MB → 통째 1청크(chunk_size=size)")
    m = TU.compute_chunks(6_402_042)
    ok(m["chunk_size"] == 6_402_042 and m["total_chunk_count"] == 1, "6.4MB → 1청크(64MB 이하)")
    m = TU.compute_chunks(64_000_000)
    ok(m["total_chunk_count"] == 1, "정확히 64MB → 1청크")
    m = TU.compute_chunks(64_000_001)
    ok(m["total_chunk_count"] == 2 and m["chunk_size"] <= 64_000_000 and m["last_chunk_size"] <= 128_000_000,
       f"64MB 초과 → 2청크 (chunk {m['chunk_size']}, last {m['last_chunk_size']})")
    m = TU.compute_chunks(50_000_123, 10_000_000)
    plans = TU.plan_chunks(m)
    ok(m["total_chunk_count"] == 5 and plans[4]["length"] == 10_000_123
       and plans[4]["content_range"] == "bytes 40000000-50000122/50000123",
       "문서 예제(50,000,123 / 10MB) → 5청크, 마지막 10,000,123바이트에 나머지 포함")
    ok(plans[0]["content_range"] == "bytes 0-9999999/50000123", "첫 청크 Content-Range = bytes 0-9999999/50000123")
    m = TU.compute_chunks(500_000_000)
    plans = TU.plan_chunks(m)
    ok(m["total_chunk_count"] == 500_000_000 // m["chunk_size"], "total_chunk_count = floor(video_size/chunk_size)")
    ok(sum(p["length"] for p in plans) == 500_000_000 and all(
        plans[i]["last_byte"] + 1 == plans[i + 1]["first_byte"] for i in range(len(plans) - 1)),
       "청크 범위가 빈틈·겹침 없이 전체를 덮음")
    ok(all(p["length"] >= TU.MIN_CHUNK or len(plans) == 1 for p in plans) and
       all(p["length"] <= 128_000_000 for p in plans), "각 청크 ≥5MB(1청크 예외) · 마지막 ≤128MB")
    for bad, label in ((0, "0바이트"), (TU.MAX_VIDEO_BYTES + 1, "4GB 초과")):
        try:
            TU.compute_chunks(bad)
            ok(False, f"{label} 거부")
        except ValueError:
            ok(True, f"{label} 거부")
    try:
        TU.compute_chunks(3_000_000, 2_000_000)
        ok(False, "5MB 미만인데 chunk_size 를 나눈 경우 거부")
    except ValueError:
        ok(True, "5MB 미만은 통째 1청크가 아니면 거부")


def test_token_refresh(TU, tmp: str) -> None:
    print("[2] OAuth 토큰 리프레시 모킹 · 회전 토큰 저장")
    cfg = TU.resolve_config(_env())

    def handler(rec, i):
        if rec["url"] == TU.TOKEN_URL:
            return 200, dict(TOKEN_BODY), {}
        return None

    with fake_http(TU, handler) as calls:
        r = TU.refresh_access_token(cfg)
    ok(r["ok"] and r["access_token"] == "access-new-not-real" and r["refresh_token"] == "refresh-new-not-real",
       "refresh 성공 — 새 access·회전 refresh 수신")
    ok(len(calls) == 1 and calls[0]["method"] == "POST" and calls[0]["url"] == TU.TOKEN_URL,
       "POST https://open.tiktokapis.com/v2/oauth/token/")
    form = dict(x.split("=", 1) for x in calls[0]["data"].decode().split("&"))
    ok(form.get("grant_type") == "refresh_token" and form.get("client_key") == "sbaww5vspdskyybst5"
       and form.get("refresh_token") == "refresh-old-not-real" and form.get("client_secret"),
       "form 본문: grant_type=refresh_token · client_key · client_secret · refresh_token")
    ok("application/x-www-form-urlencoded" in calls[0]["headers"].get("Content-Type", ""),
       "Content-Type = application/x-www-form-urlencoded")
    pub = TU.refresh_public_meta(r)
    dump = json.dumps(pub, ensure_ascii=False)
    ok(pub["ok"] and "refresh-new-not-real" not in dump and "access-new-not-real" not in dump
       and "refresh-old-not-real" not in dump, "공개 요약에 토큰 값 0건")
    ok(pub["rotated_refresh_token"] and pub["expires_in"] == 7200 and pub["refresh_expires_in"] == 15552000,
       "공개 요약: rotated·expires_in·refresh_expires_in")

    with fake_http(TU, lambda rec, i: (400, {"error": "invalid_grant", "error_description": "expired",
                                              "log_id": "L1"}, {})):
        bad = TU.refresh_access_token(cfg)
    ok(not bad["ok"] and bad["error"] == "invalid_grant" and bad["http_status"] == 400,
       "실패(400 invalid_grant) → ok=False · error 보존")
    ok(TU.refresh_access_token({})["ok"] is False and TU.refresh_access_token({})["error"] == "missing_credentials",
       "자격 없음 → missing_credentials")

    # 회전 토큰 저장: PAT 없으면 경고만(값 0건), 있으면 put_secret 호출
    p0 = TU.persist_rotated_tokens("refresh-new-not-real", "access-new-not-real", env={})
    ok(not p0["ok"] and any("PAT 없음" in w for w in p0["warnings"]) and "refresh-new-not-real" not in json.dumps(p0),
       "PAT 없음 → 저장 안 함 · 경고만(토큰 값 0건)")
    captured = []
    real_put = TU._github_put_secret
    TU._github_put_secret = lambda repo, name, val: captured.append((repo, name, len(val))) or (True, "ok")
    try:
        p1 = TU.persist_rotated_tokens("refresh-new-not-real", "access-new-not-real",
                                       env={"NIGHTHAWK_CI_PAT": "pat", "GITHUB_REPOSITORY": "wewinjps/nighthawk-command"})
    finally:
        TU._github_put_secret = real_put
    ok(p1["ok"] and [c[1] for c in captured] == ["TIKTOK_REFRESH_TOKEN", "TIKTOK_ACCESS_TOKEN"],
       "회전 토큰 → GitHub Secret TIKTOK_REFRESH_TOKEN · TIKTOK_ACCESS_TOKEN 저장 호출")
    ok("refresh-new-not-real" not in json.dumps(p1), "저장 결과에도 토큰 값 0건")

    # refresh_and_persist — 화면용 dict 에 토큰이 없고, 메모리 키에만 있다
    TU._github_put_secret = lambda repo, name, val: (True, "ok")
    try:
        with fake_http(TU, handler):
            rp = TU.refresh_and_persist(cfg, env={"NIGHTHAWK_CI_PAT": "pat"})
    finally:
        TU._github_put_secret = real_put
    safe = {k: v for k, v in rp.items() if not k.startswith("_")}
    ok(rp["ok"] and rp["_access_token"] == "access-new-not-real" and rp["persist"]["ok"],
       "refresh_and_persist — 성공 · 저장 ok")
    ok("access-new-not-real" not in json.dumps(safe) and "refresh-new-not-real" not in json.dumps(safe),
       "refresh_and_persist 공개 부분에 토큰 값 0건")

    # 로컬 1회 조치용 토큰 임시 파일(저장소 밖 · 0600) — 저장소 안 경로는 거부
    out_path = os.path.join(tmp, "tok.json")
    TU._github_put_secret = lambda repo, name, val: (True, "ok")
    try:
        with fake_http(TU, handler):
            rp2 = TU.refresh_and_persist(cfg, env={"NIGHTHAWK_CI_PAT": "pat", "TIKTOK_TOKEN_OUT_FILE": out_path})
    finally:
        TU._github_put_secret = real_put
    ok(os.path.exists(out_path) and (os.stat(out_path).st_mode & 0o777) == 0o600, "토큰 임시 파일 0600 생성")
    try:
        TU._write_token_out_file(os.path.join(TU.ROOT, "data", "bad.json"), "x", "y")
        ok(False, "저장소 안 토큰 파일 쓰기 거부")
    except ValueError:
        ok(True, "저장소 안 토큰 파일 쓰기 거부")
    os.remove(out_path)


def test_ai_label(TU, tmp: str) -> None:
    print("[3] is_aigc 판정 · AI 라벨 분기 (Inbox API 에 is_aigc 필드 없음)")
    ok(TU.INBOX_HAS_AIGC_FIELD is False, "Inbox Draft API is_aigc 필드 미지원(공식 문서: source_info 뿐)")
    ok(TU.is_ai_generated({"is_aigc": True}) is True, "명시 is_aigc=True → AI")
    ok(TU.is_ai_generated({"contains_synthetic_media": "true"}) is True, "contains_synthetic_media=true → AI")
    ok(TU.is_ai_generated({"caption": "[광고] AI 생성 미디어 포함"}) is True, "캡션에 'AI 생성 미디어 포함' → AI")
    ok(TU.is_ai_generated({"title": "평범한 영상", "caption": "일상 기록"}) is False, "신호 없는 원본 → 비-AI")
    led = {"items": [{"video_id": "zdXb1mgIH8c", "contains_synthetic_media": True},
                     {"video_id": "human000001", "contains_synthetic_media": False}]}
    ok(TU.is_ai_generated({"source_id": "ytc:happytree_music:ht-02:zdXb1mgIH8c"}, yt_ledger=led) is True,
       "유튜브 원장 contains_synthetic_media=True → AI (대기열 자산에 플래그가 없어도)")
    ok(TU.is_ai_generated({"source_id": "ytc:maeum:mb-x:human000001"}, yt_ledger=led) is False,
       "유튜브 원장 contains_synthetic_media=False → 비-AI")
    c_ai = TU.prepare_caption("오늘의 팁 #커피", True)
    ok("AI 생성 미디어 포함" in c_ai and c_ai.count("AI 생성 미디어 포함") == 1, "is_aigc=True → 캡션에 AI 표시 1회")
    ok(TU.prepare_caption(c_ai, True) == c_ai, "이미 표시된 캡션은 중복으로 붙이지 않음")
    ok(TU.prepare_caption("오늘의 팁 #커피", False) == "오늘의 팁 #커피", "is_aigc=False → 캡션 원문 그대로(라벨 금지)")
    g1 = TU.ai_label_guidance(True, c_ai)
    g0 = TU.ai_label_guidance(False, "원문")
    ok(g1["is_aigc"] and not g1["api_field_supported"] and g1["caption_has_label"] and "라벨" in g1["note"],
       "AI 안내: API 필드 없음 + 캡션 표시 + 앱 라벨 ON 안내")
    ok((not g0["is_aigc"]) and (not g0["caption_has_label"]) and "비-AI" in g0["note"],
       "비-AI 안내: 라벨 붙이지 않음(오라벨 금지)")
    long_cap = TU.prepare_caption("가" * 3000, True)
    ok(len(long_cap) <= 2200 and "AI 생성 미디어 포함" in long_cap, "캡션 2200자 상한 유지")


def test_guards(TU, tmp: str) -> None:
    print("[4] 안전 가드 — 중복(자산 ID · SHA256) · 하루 상한 3편")
    day = datetime(2026, 12, 24, 10, 0, tzinfo=KST)
    with temp_ledger(TU, tmp):
        led = {"schema": 1, "items": []}
        g = TU.ledger_check(led, asset_id="a1", sha="s1", env={}, now_dt=day)
        ok(g["ok"] and g["used"] == 0 and g["cap"] == 3, "빈 장부 → 통과 (상한 3)")
        for i in range(3):
            led["items"].append({"at": day.isoformat(), "asset_id": f"x{i}", "sha256": f"h{i}", "ok": True})
        g = TU.ledger_check(led, asset_id="a1", sha="s1", env={}, now_dt=day)
        ok(not g["ok"] and "상한" in g["why"] and g["retryable"], "오늘 3편 → 4번째 차단(상한 3)")
        g2 = TU.ledger_check(led, asset_id="a1", sha="s1", env={"TIKTOK_DAILY_CAP": "99"}, now_dt=day)
        ok(TU.daily_cap({"TIKTOK_DAILY_CAP": "99"}) == 3 and not g2["ok"], "TIKTOK_DAILY_CAP 으로 3 초과 불가")
        g3 = TU.ledger_check(led, asset_id="a1", sha="s1", env={"TIKTOK_DAILY_CAP": "2"}, now_dt=day)
        ok(not g3["ok"] and g3["cap"] == 2, "TIKTOK_DAILY_CAP=2 로 낮추기 가능")
        tomorrow = day + timedelta(days=1)
        ok(TU.ledger_check(led, asset_id="a1", sha="s1", env={}, now_dt=tomorrow)["ok"], "다음 날 → 다시 가능")

        led2 = {"schema": 1, "items": [{"at": day.isoformat(), "asset_id": "a1", "sha256": "sha-a1", "ok": True,
                                         "publish_id": "p1"}]}
        g = TU.ledger_check(led2, asset_id="a1", sha="other", env={}, now_dt=day)
        ok(not g["ok"] and g.get("duplicate") and "중복" in g["why"], "같은 자산 ID → 중복 차단")
        g = TU.ledger_check(led2, asset_id="b2", sha="sha-a1", env={}, now_dt=day)
        ok(not g["ok"] and "SHA256" in g["why"], "같은 SHA256 → 중복 차단")
        led3 = {"schema": 1, "items": [{"at": day.isoformat(), "asset_id": "a1", "sha256": "sha-a1", "ok": False,
                                        "error": "init failed"}]}
        g = TU.ledger_check(led3, asset_id="a1", sha="sha-a1", env={}, now_dt=day)
        ok(g["ok"] and g["used"] == 0, "실패한 시도는 상한·중복에 세지 않음(재시도 가능)")


def test_dry_run_and_gate(TU, tmp: str) -> None:
    print("[5] dry-run 모드 · 러너 밖 live 차단")
    v = _video(tmp, "dry.mp4")
    env = _env()
    with temp_ledger(TU, tmp):
        asset = {"id": "omni-dry-1", "title": "테스트", "caption": "오늘의 팁", "video_file": v,
                 "is_aigc": True, "source_id": "test:dry"}
        payload = {"video_file": v, "caption": "오늘의 팁", "title": "테스트"}
        with fake_http(TU, lambda rec, i: (_ for _ in ()).throw(AssertionError("dry-run 에서 HTTP 호출 0회"))):
            plan = TU.plan_asset(asset, payload, env=env, now_dt=datetime(2026, 12, 24, 10, 0, tzinfo=KST))
        ok(plan["ok"] and plan["dry_run"] and plan["chunks"]["total_chunk_count"] == 1
           and plan["chunks"]["video_size"] == 6_402_042, "plan_asset — 네트워크 0회 · 청크 계획(1청크)")
        ok(plan["is_aigc"] and "AI 생성 미디어 포함" in plan["caption"] and not plan["ai_label"]["api_field_supported"],
           "dry-run 계획에 AI 표시 캡션·라벨 안내 포함")
        ok(bool(plan["sha256"]) and plan["guard"]["ok"], "dry-run 계획에 SHA256·가드 통과")
        # 러너 밖 --live → 실제 업로드 안 함
        buf = io.StringIO()
        old_env = {k: os.environ.get(k) for k in ("GITHUB_ACTIONS", "NH_TIKTOK_ALLOW_LOCAL", "TIKTOK_SANDBOX")}
        for k in ("GITHUB_ACTIONS", "NH_TIKTOK_ALLOW_LOCAL"):
            os.environ.pop(k, None)
        try:
            with contextlib.redirect_stdout(buf):
                rc = TU.main(["--live", "--video", v, "--asset-id", "gate-1", "--title", "t", "--caption", "c"])
        finally:
            for k, vv in old_env.items():
                if vv is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = vv
        ok("러너 밖" in buf.getvalue() and rc == 0, "--live 라도 러너 밖에서는 계획만(업로드 0건)")


def test_upload_success(TU, tmp: str) -> None:
    print("[6] 업로드 성공 흐름(init → 청크 PUT → status 폴링) · 중복 차단")
    v = _video(tmp, "up.mp4")
    env = _env()
    state = {"status_calls": 0}

    def handler(rec, i):
        if rec["url"] == TU.TOKEN_URL:
            return 200, dict(TOKEN_BODY), {}
        if rec["url"] == TU.INBOX_INIT_URL:
            return 200, {"data": {"publish_id": "v_inbox_file~v2.test1",
                                  "upload_url": "https://open-upload.tiktokapis.com/video/?upload_id=1&upload_token=t"},
                         "error": {"code": "ok", "message": "", "log_id": "L0"}}, {}
        if rec["url"].startswith("https://open-upload.tiktokapis.com/video/"):
            # 마지막 청크 → 201, 이전 → 206
            st = 201 if rec["headers"].get("Content-Range", "").endswith(f"/{6_402_042}") and \
                rec["headers"]["Content-Range"].startswith("bytes 0-") else 206
            return st, "", {"content-range": rec["headers"]["Content-Range"].replace("bytes", "bytes")}
        if rec["url"] == TU.STATUS_URL:
            state["status_calls"] += 1
            if state["status_calls"] == 1:
                return 200, {"data": {"status": "PROCESSING_UPLOAD", "uploaded_bytes": 6_402_042},
                             "error": {"code": "ok"}}, {}
            return 200, {"data": {"status": "SEND_TO_USER_INBOX", "uploaded_bytes": 6_402_042},
                         "error": {"code": "ok"}}, {}
        return None

    with temp_ledger(TU, tmp):
        with fake_http(TU, handler) as calls:
            res = TU.upload_inbox_draft(v, caption="오늘의 꿀팁", is_aigc=True, env=env,
                                        poll_tries=4, poll_interval=0, sleep_fn=lambda s: None,
                                        now_dt=datetime(2026, 12, 24, 10, 0, tzinfo=KST))
        ok(res["ok"] and res["status"] == "SEND_TO_USER_INBOX" and res["publish_id"] == "v_inbox_file~v2.test1",
           "SEND_TO_USER_INBOX 도착 확인 · publish_id 기록")
        init_calls = [c for c in calls if c["url"] == TU.INBOX_INIT_URL]
        body = json.loads(init_calls[0]["data"].decode()) if init_calls else {}
        ok(list(body.keys()) == ["source_info"] and "post_info" not in body and "is_aigc" not in body,
           "init 요청 본문은 source_info 하나뿐(post_info·is_aigc 없음)")
        si = body.get("source_info") or {}
        ok(si.get("source") == "FILE_UPLOAD" and si.get("video_size") == 6_402_042
           and si.get("chunk_size") == 6_402_042 and si.get("total_chunk_count") == 1,
           "source_info: FILE_UPLOAD · video_size · chunk_size · total_chunk_count")
        ok(init_calls[0]["headers"].get("Authorization", "").startswith("Bearer access-new-not-real"),
           "init Authorization = 새 access_token(Bearer)")
        put_calls = [c for c in calls if c["method"] == "PUT"]
        ok(len(put_calls) == 1 and put_calls[0]["headers"]["Content-Range"] == "bytes 0-6402041/6402042"
           and put_calls[0]["headers"]["Content-Type"] == "video/mp4"
           and put_calls[0]["headers"]["Content-Length"] == "6402042" and len(put_calls[0]["data"]) == 6_402_042,
           "청크 PUT: Content-Range·Content-Length·Content-Type·본문 길이")
        ok(len(res["polls"]) == 2 and res["polls"][0]["status"] == "PROCESSING_UPLOAD"
           and res["polls"][1]["status"] == "SEND_TO_USER_INBOX", "status 폴링(처리중 → 도착)")
        ok("AI 생성 미디어 포함" in res["caption"] and res["synthetic_media_flag"] == "caption+app_toggle_required",
           "AI 영상: 캡션 표시 + synthetic_media_flag")
        all_dump = json.dumps(res, ensure_ascii=False)
        ok("access-new-not-real" not in all_dump and "refresh-new-not-real" not in all_dump,
           "업로드 결과 JSON 에 토큰 값 0건")

        # 옴니버스 자산 단위 — 장부 기록 · 재호출 중복 차단
        asset = {"id": "omni-up-1", "title": "테스트", "caption": "오늘의 꿀팁", "video_file": v,
                 "is_aigc": True, "source_id": "test:up"}
        payload = {"video_file": v, "caption": "오늘의 꿀팁", "title": "테스트"}
        state["status_calls"] = 0
        with fake_http(TU, handler) as calls2:
            r1 = TU.upload_asset_draft(asset, payload, env=env, sleep_fn=lambda s: None,
                                       now_dt=datetime(2026, 12, 24, 10, 0, tzinfo=KST))
            led = TU.load_ledger()
            ok(r1["ok"] and len(led.get("items") or []) == 1 and led["items"][0]["publish_id"] == "v_inbox_file~v2.test1"
               and led["items"][0]["sha256"] == TU.sha256_file(v) and led["items"][0]["is_aigc"] is True
               and "AI 생성 미디어 포함" in led["items"][0]["caption"], "장부 기록: 자산 ID · SHA256 · publish_id · AI 표시")
            before = len(calls2)
            r2 = TU.upload_asset_draft(asset, payload, env=env, now_dt=datetime(2026, 12, 24, 10, 5, tzinfo=KST))
            ok(not r2["ok"] and "중복" in str(r2.get("skipped")) and len(calls2) == before,
               "같은 자산 재호출 → 중복 차단(HTTP 0회)")
            ok("refresh-new-not-real" not in json.dumps(led), "장부에 토큰 값 0건")


def test_upload_errors(TU, tmp: str) -> None:
    print("[7] 에러 핸들링")
    v = _video(tmp, "err.mp4")
    env = _env()
    with temp_ledger(TU, tmp):
        # init 403 spam_risk_too_many_pending_share
        def h_spam(rec, i):
            if rec["url"] == TU.TOKEN_URL:
                return 200, dict(TOKEN_BODY), {}
            if rec["url"] == TU.INBOX_INIT_URL:
                return 403, {"error": {"code": "spam_risk_too_many_pending_share", "message": "cap", "log_id": "L2"}}, {}
            return None
        with fake_http(TU, h_spam):
            r = TU.upload_inbox_draft(v, caption="c", is_aigc=False, env=env, poll_tries=1, poll_interval=0)
        ok(not r["ok"] and r["step"] == "init" and r["error_code"] == "spam_risk_too_many_pending_share"
           and r["retryable"], "init 403 spam_risk_too_many_pending_share → retryable · error_code 보존")

        def h_scope(rec, i):
            if rec["url"] == TU.TOKEN_URL:
                return 200, dict(TOKEN_BODY), {}
            if rec["url"] == TU.INBOX_INIT_URL:
                return 401, {"error": {"code": "access_token_invalid", "message": "expired", "log_id": "L3"}}, {}
            return None
        with fake_http(TU, h_scope):
            r = TU.upload_inbox_draft(v, caption="c", is_aigc=False, env=env, poll_tries=1, poll_interval=0)
        ok(not r["ok"] and r["error_code"] == "access_token_invalid" and not r["retryable"],
           "init 401 access_token_invalid → error_code · 비재시도")

        # PUT 416
        def h_416(rec, i):
            if rec["url"] == TU.TOKEN_URL:
                return 200, dict(TOKEN_BODY), {}
            if rec["url"] == TU.INBOX_INIT_URL:
                return 200, {"data": {"publish_id": "p2", "upload_url": "https://up.test/x"}, "error": {"code": "ok"}}, {}
            if rec["method"] == "PUT":
                return 416, "", {}
            return None
        with fake_http(TU, h_416):
            r = TU.upload_inbox_draft(v, caption="c", is_aigc=False, env=env, poll_tries=1, poll_interval=0)
        ok(not r["ok"] and r["step"] == "upload" and "416" in r["error"] and r["retryable"],
           "청크 PUT 416 → step=upload · retryable")

        # status FAILED
        def h_fail(rec, i):
            if rec["url"] == TU.TOKEN_URL:
                return 200, dict(TOKEN_BODY), {}
            if rec["url"] == TU.INBOX_INIT_URL:
                return 200, {"data": {"publish_id": "p3", "upload_url": "https://up.test/x"}, "error": {"code": "ok"}}, {}
            if rec["method"] == "PUT":
                return 201, "", {}
            if rec["url"] == TU.STATUS_URL:
                return 200, {"data": {"status": "FAILED", "fail_reason": "duration_check_failed"},
                             "error": {"code": "ok"}}, {}
            return None
        with fake_http(TU, h_fail):
            r = TU.upload_inbox_draft(v, caption="c", is_aigc=False, env=env, poll_tries=1, poll_interval=0)
        ok(not r["ok"] and r["status"] == "FAILED" and r["fail_reason"] == "duration_check_failed",
           "status FAILED → fail_reason 보존")

        # 토큰 갱신 실패
        with fake_http(TU, lambda rec, i: (400, {"error": "invalid_grant", "error_description": "x"}, {})):
            r = TU.upload_inbox_draft(v, caption="c", is_aigc=False, env=env, poll_tries=1, poll_interval=0)
        ok(not r["ok"] and r["step"] == "refresh" and "토큰 갱신 실패" in r["error"], "토큰 갱신 실패 → step=refresh")

        # 파일 없음 · 확장자 · 모드 거부 (HTTP 0회)
        with fake_http(TU, lambda rec, i: None):
            r = TU.upload_inbox_draft(os.path.join(tmp, "nope.mp4"), caption="c", env=env)
            ok(not r["ok"] and "영상 파일 없음" in r["skipped"], "영상 파일 없음 → skipped")
            bad = os.path.join(tmp, "a.txt")
            open(bad, "w").write("x")
            r = TU.upload_inbox_draft(bad, caption="c", env=env)
            ok(not r["ok"] and "지원하지 않는 형식" in r["skipped"], "MP4·MOV·WebM 외 확장자 → skipped")
            r = TU.upload_inbox_draft(v, caption="c", env=_env(TIKTOK_MODE="direct_post"))
            ok(not r["ok"] and "거부" in r["skipped"] and "PUBLIC_TO_EVERYONE" in r["skipped"],
               "TIKTOK_MODE=direct_post(공개 게시) → 즉시 거부")


def test_omnibus_wiring(TU, tmp: str) -> None:
    print("[8] sns_omnibus 연결 — TIKTOK_AUTO_DRAFT=1 일 때만 초안 자동 전송")
    import sns_omnibus as O
    e_off = {"TIKTOK_REFRESH_TOKEN": "r", "TIKTOK_SANDBOX_CLIENT_SECRET": "s"}
    ok(O.tiktok_draft_ready(e_off) is False, "TIKTOK_AUTO_DRAFT 없음 → 초안 자동 전송 꺼짐(1클릭 큐 유지)")
    e_on = dict(e_off, TIKTOK_AUTO_DRAFT="1")
    ok(O.tiktok_draft_ready(e_on) is True, "TIKTOK_AUTO_DRAFT=1 + refresh·secret → 초안 자동 전송 켜짐")
    ok(O.tiktok_draft_ready(dict(e_on, TIKTOK_MODE="direct_post")) is False, "모드가 inbox_draft 가 아니면 꺼짐")
    ok(O.tiktok_draft_ready(dict(e_on, TIKTOK_REFRESH_TOKEN="")) is False, "refresh_token 없으면 꺼짐")
    ok(O.channel_auto_ready("tiktok", e_on) is True and O.channel_auto_ready("tiktok", e_off) is False,
       "channel_auto_ready(tiktok) — 초안 모드만 auto")
    mx_on = O.capability_matrix(env=e_on)
    mx_off = O.capability_matrix(env={})
    ok(mx_on["tiktok"]["auto"] and "Inbox Draft" in mx_on["tiktok"]["exec"], "현황표: Inbox Draft 자동(초안함)")
    ok((not mx_off["tiktok"]["auto"]) and "TikTok" in mx_off["tiktok"]["need"], "현황표: 기본은 1클릭 큐 · 필요 안내에 TikTok")

    # _dispatch_auto('tiktok') → tiktok_upload.upload_asset_draft 호출
    captured = []
    real = TU.upload_asset_draft
    TU.upload_asset_draft = lambda asset, payload, **kw: captured.append(asset.get("id")) or {
        "ok": True, "publish_id": "v_inbox_file~v2.abc", "status": "SEND_TO_USER_INBOX", "is_aigc": True,
        "caption": "cap", "note": "앱에서 1초 게시"}
    try:
        r = O._send_tiktok_draft({"id": "omni-1"}, {"caption": "cap"})
    finally:
        TU.upload_asset_draft = real
    ok(r["ok"] and r["via"] == "tiktok_inbox_draft" and r["publish_id"] == "v_inbox_file~v2.abc"
       and captured == ["omni-1"], "_dispatch_auto(tiktok) → 공식 Inbox Draft 어댑터 연결")

    real = TU.upload_asset_draft
    TU.upload_asset_draft = lambda asset, payload, **kw: {
        "ok": False, "error": "틱톡 초안 하루 상한 도달(3/3)", "skipped": "", "retryable": True}
    try:
        r = O._send_tiktok_draft({"id": "omni-2"}, {"caption": "cap"})
    finally:
        TU.upload_asset_draft = real
    ok((not r["ok"]) and r["retryable"] and "상한" in r["error"], "일시적 실패는 retryable → 완료로 굳히지 않음")

    # build_payload mode auto 는 env(TIKTOK_AUTO_DRAFT=1) 가 있을 때만
    keys = ("TIKTOK_AUTO_DRAFT", "TIKTOK_REFRESH_TOKEN", "TIKTOK_SANDBOX_CLIENT_SECRET", "TIKTOK_ACCESS_TOKEN",
            "TIKTOK_AUDIT_OK")
    saved = {k: os.environ.get(k) for k in keys}
    try:
        for k in keys:
            os.environ.pop(k, None)
        os.environ.update({"TIKTOK_AUTO_DRAFT": "1", "TIKTOK_REFRESH_TOKEN": "r",
                           "TIKTOK_SANDBOX_CLIENT_SECRET": "s"})
        p = O.build_payload({"id": "omni-3", "title": "t", "caption": "c", "aspect": "9:16", "hashtags": [],
                             "theme": "money"}, "tiktok")
        ok(p["mode"] == "auto", "build_payload(tiktok) — 초안 자동 전송 켜지면 mode=auto")
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    p0 = O.build_payload({"id": "omni-4", "title": "t", "caption": "c", "aspect": "9:16", "hashtags": [],
                          "theme": "money"}, "tiktok")
    ok(p0["mode"] == "queue", "초안 자동 전송 꺼짐(기본) → tiktok 은 1클릭 큐")


def main() -> int:
    import tiktok_upload as TU
    tmp = tempfile.mkdtemp(prefix="tiktok-test-")
    try:
        test_chunks(TU)
        test_token_refresh(TU, tmp)
        test_ai_label(TU, tmp)
        test_guards(TU, tmp)
        test_dry_run_and_gate(TU, tmp)
        test_upload_success(TU, tmp)
        test_upload_errors(TU, tmp)
        test_omnibus_wiring(TU, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    if FAILS:
        print(f"❌ 실패 {len(FAILS)}건")
        for f in FAILS:
            print("  -", f)
        return 1
    print("✅ TikTok Inbox Draft 어댑터 자체 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
