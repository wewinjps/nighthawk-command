#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-12-19 — 429·지속실패 라우팅 정비 자체 점검 (네트워크 0회).

무엇을 확인하나
  1) 키 슬롯은 결정적(sha1) — 회차(프로세스)가 바뀌어도 키 쿨다운이 이어진다
  2) Gemini 키 한도는 키×모델 단위로만 재운다(같은 키의 다른 모델은 계속)
  3) 429 는 첫 실패부터 지터 쿨다운(force) · _call 재시도 0회 → 즉시 다음 제공사
  4) 400(반복)·413 은 자동 하단 격리, 402/404/410 은 영구 격리
  5) 강등은 6시간 뒤 자동 해제 · 성공률 15% 미만은 자동 격리(6시간 뒤 재시험)
  6) 429 일일한도는 제공사 전체가 아니라 계정 단위 한도(OpenRouter·Cloudflare)만 휴식
  7) Aurora 게이트웨이 엔진이 등록되고 올바른 헤더로 호출된다

    python scripts/test_engine_routing_429.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
KST = timezone(timedelta(hours=9))

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="nh-routing-429-")
    # 실제 data/ 를 건드리지 않는다 — 복사본으로 격리
    os.environ.setdefault("GEMINI_API_KEY", "k" * 30)
    os.environ.setdefault("GEMINI_API_KEY_2", "j" * 30)
    os.environ.setdefault("GEMINI_API_KEY_3", "i" * 30)
    os.environ.setdefault("GROQ_API_KEY", "g" * 30)
    os.environ.setdefault("OPENROUTER_API_KEY", "o" * 30)
    import factory_engines as FE

    for name, fname in (("REGISTRY_FILE", "engines.json"), ("STATS_FILE", "engine-stats.json"),
                        ("LOG_FILE", "engine-log.json"), ("STATUS_FILE", "engines-status.json"),
                        ("SUPER_FILE", "supercompute.json"), ("HEALTH_FILE", "engine-health.json"),
                        ("TUNE_FILE", "engine-tuning.json"), ("SELF_LEARN_FILE", "self-learning.json"),
                        ("PROMPT_WEIGHTS_FILE", "prompt-weights.json"), ("ARCHIVE_FILE", "engine-archive.json"),
                        ("RETRY_FILE", "retry-stats.json")):
        src = os.path.join(os.path.dirname(HERE), "data", fname)
        dst = os.path.join(tmp, fname)
        if os.path.exists(src):
            shutil.copy(src, dst)
        setattr(FE, name, dst)
    FE._MEM_CACHE.clear()

    # 매 테스트 전 상태 초기화(임시 폴더 안에서만)
    def reset_health():
        FE._save(FE.HEALTH_FILE, {})
        FE._save(FE.TUNE_FILE, {})
        FE._save(FE.LOG_FILE, {"schema": 1, "items": []})
        FE._save(FE.ARCHIVE_FILE, {})

    print("[1] 키 슬롯 — 결정적 해시 + 모델별 분리")
    reset_health()
    k1, k2 = "a" * 30, "b" * 30
    ok(FE._key_slot(k1) == FE._key_slot(k1), "같은 키 → 같은 슬롯(프로세스가 바뀌어도 이어진다)")
    ok(FE._key_slot(k1) != FE._key_slot(k2), "다른 키 → 다른 슬롯")
    ok(FE._key_slot(k1, "gemini-35-flash-lite") != FE._key_slot(k1, "gemini-31-flash-lite"),
       "키×모델 슬롯이 모델마다 갈린다")

    print("[2] Gemini 키 한도 — 키×모델 단위로만 재운다")
    reset_health()
    keys = FE._gemini_keys()
    k1 = keys[0]
    ok(len(keys) >= 2, f"키가 2개 이상 준비됨({len(keys)}개)")
    other = next(k for k in FE.AI_ENGINES if k["key"] == "gemini-31-flash-lite")["model"]
    blocked = next(k for k in FE.AI_ENGINES if k["key"] == "gemini-35-flash-lite")["model"]
    FE._hold_key(k1, "이 프로젝트 키 한도 소진(429)", model=blocked)
    ok(FE._key_held(k1, blocked) is True, "막힌 모델은 그 키로 안 부른다")
    ok(FE._key_held(k1, other) is False, "같은 키의 다른 모델은 계속 쓴다")
    ok(k1 not in FE.gemini_key_order(blocked), "키 순서에서 막힌 키를 뺀다")
    ok(k1 in FE.gemini_key_order(other) and len(FE.gemini_key_order(other)) == len(keys),
       "다른 모델은 막힌 키도 다시 쓴다")

    print("[3] 429 — 첫 실패부터 지터 쿨다운 + 재시도 0회")
    reset_health()
    FE._mark_cooldown("groq-gptoss-20b", 300, force=True)
    row = FE._health_row("groq-gptoss-20b")
    left = row.get("cooldown_until", 0) - time.time()
    ok(255 <= left <= 345, f"force 쿨다운에 지터가 들어간다({left:.0f}s)")
    reset_health()
    FE._mark_cooldown("groq-gptoss-20b", 300)
    ok(FE._health_row("groq-gptoss-20b").get("cooldown_until", 0) <= time.time(),
       "force 없이는 첫 실패에 재우지 않는다(기존 동작 유지)")

    calls = {"n": 0}
    orig_raw = FE._call_raw
    FE._call_raw = lambda e, p, s, m: (calls.__setitem__("n", calls["n"] + 1) or ("", "HTTP 429 rate limit reached"))
    try:
        eng = {"key": "groq-gptoss-20b", "style": "openai", "provider": "Groq", "model": "x", "env": ["GROQ_API_KEY"]}
        FE._call(eng, "프롬프트 429 테스트", "sys", 100, retry=2)
    finally:
        FE._call_raw = orig_raw
    ok(calls["n"] == 1, f"429 는 같은 엔진을 재시도하지 않는다(호출 {calls['n']}회)")

    print("[4] 400·413 자동 격리 · 402 영구 격리")
    reset_health()
    e413 = {"key": "groq-gptoss-120b", "provider": "Groq", "model": "m", "env": ["GROQ_API_KEY"]}
    FE._fail_note(e413, 413, {"error": "Request too large"})
    ok(FE._health_row("groq-gptoss-120b").get("cooldown_until", 0) - time.time() > 3600, "413 → 6시간 재움")
    reset_health()
    FE._fail_note(e413, 400, {"error": "invalid"})
    ok(FE._health_row("groq-gptoss-120b").get("cooldown_until", 0) > time.time(), "첫 400 → 5분 재움")
    FE._fail_note(e413, 400, {"error": "invalid"})
    ok(FE.engine_quarantined("groq-gptoss-120b")["quarantined"] is True, "두 번째 400 → 자동 격리")
    e402 = {"key": "hf-router-llama70b", "provider": "HuggingFace", "model": "m", "env": ["HF_TOKEN"]}
    FE._fail_note(e402, 402, {"error": "payment required"})
    ok(FE.engine_retired("hf-router-llama70b").get("retired") is True, "402 → 영구 격리(다시 안 두드림)")

    print("[5] 강등 유효기간 6시간 · 성공률 15% 미만 자동 격리")
    reset_health()
    old_at = (datetime.now(KST) - timedelta(hours=20)).isoformat(timespec="seconds")
    new_at = datetime.now(KST).isoformat(timespec="seconds")
    FE._save(FE.TUNE_FILE, {"gemini-35-flash-lite": {"demoted": True, "why": "old", "at": old_at},
                            "groq-gptoss-20b": {"demoted": True, "why": "fresh", "at": new_at}})
    ok(FE._demotion_active("gemini-35-flash-lite") is False, "20시간 전 강등은 해제(재검증 복귀)")
    ok(FE._demotion_active("groq-gptoss-20b") is True, "방금 강등은 유효")
    g35 = next(e for e in FE.AI_ENGINES if e["key"] == "gemini-35-flash-lite")
    ok(FE.engine_class(g35) == "light" and FE._fast_content_ok("gemini-35-flash-lite") is True,
       "해제된 fast_content 엔진이 본문 후보로 돌아온다")
    reset_health()
    now_iso = datetime.now(KST).isoformat(timespec="seconds")
    items = []
    for i in range(20):
        items.append({"at": now_iso, "engine": "gemini-36-flash", "ok": i == 0, "ms": 5000,
                      "err": "" if i == 0 else "HTTP 400 bad request", "quality": "", "stage": "gen"})
    FE._save(FE.LOG_FILE, {"schema": 1, "updated_at": now_iso, "items": items})
    tune = FE.auto_tune()
    ok(FE.engine_quarantined("gemini-36-flash")["quarantined"] is True,
       f"최근 20회 성공률 5%(<15%) → 자동 격리({bool(tune.get('quarantined'))})")
    ok(all(e["key"] != "gemini-36-flash" for e in FE.order_engines(purpose="content")),
       "격리된 엔진은 순서에서 빠진다")
    # 기간이 지나면 다시 후보로
    h = FE._health()
    h["gemini-36-flash"]["quarantine_until"] = time.time() - 1
    FE._save(FE.HEALTH_FILE, h)
    ok(FE.engine_quarantined("gemini-36-flash")["quarantined"] is False, "6시간 뒤에는 재시험 기회를 준다")

    print("[6] 429 일일한도 — 제공사 전체 휴식은 계정 단위 한도만")
    reset_health()
    e_groq = {"key": "groq-gptoss-120b", "provider": "Groq", "model": "openai/gpt-oss-120b", "env": ["GROQ_API_KEY"]}
    FE._fail_note(e_groq, 429, "Rate limit reached ... tokens per day (TPD)")
    ok(FE.provider_held("Groq") is False, "Groq 일일 429 는 제공사 전체를 재우지 않는다(모델별 쿨다운)")
    ok(FE._health_row("groq-gptoss-120b").get("cooldown_until", 0) > time.time(), "그 모델만 쿨다운")
    e_or = {"key": "openrouter-nemotron3-ultra", "provider": "OpenRouter", "model": "nvidia/x:free",
            "env": ["OPENROUTER_API_KEY"]}
    FE._fail_note(e_or, 429, "free-models-per-day limit reached")
    ok(FE.provider_held("OpenRouter") is True, "OpenRouter free-models-per-day 는 계정 단위 → 제공사 휴식")

    print("[7] Aurora 게이트웨이 엔진 — 등록·헤더")
    gw = next((e for e in FE.AI_ENGINES if e["key"] == "aurora-gateway"), None)
    ok(gw is not None and gw.get("style") == "gateway", "aurora-gateway 엔진이 AI_ENGINES 에 있다")
    seen = {}
    orig_post = FE._post_json

    def fake_post(url, payload, headers, timeout=20):
        seen.update({"url": url, "payload": payload, "headers": headers, "timeout": timeout})
        return 200, {"choices": [{"message": {"content": "게이트웨이 응답"}}], "provider": "cloudflare"}

    FE._post_json = fake_post
    try:
        txt, err = FE._call_raw(gw, "프롬프트", "시스템", 500)
    finally:
        FE._post_json = orig_post
    ok(txt == "게이트웨이 응답" and not err, "gateway 응답을 파싱한다")
    ok(seen.get("url") == gw["endpoint"] and seen.get("headers", {}).get("X-Proxy-Token"), "게이트웨이 주소·토큰 헤더로 부른다")
    ok(seen.get("payload", {}).get("surface") == "factory" and seen.get("payload", {}).get("model") == "auto",
       "surface=factory · model=auto 로 Universal Router 에 맡긴다")

    shutil.rmtree(tmp, ignore_errors=True)
    print()
    if FAILS:
        print(f"❌ 실패 {len(FAILS)}건: " + " | ".join(FAILS))
        return 1
    print("✅ 429·지속실패 라우팅 정비 자체 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
