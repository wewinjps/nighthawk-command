#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""폴백·백오프 **결정적 검증** — 네트워크를 시뮬레이션해 10연속 + 6병렬에서 누락 0건을 증명한다.

왜 필요한가 (2026-12-15 대표 지시 — "응답 안정성을 100점대로")
  실호출 테스트(`test_engine_resilience.py --mode live`)는 정직하지만, **무료 한도가 소진된 시간대**에는
  코드가 맞아도 실패한다(실측: 155회 중 152회 실패 — 모두 429/한도). 그러면 '코드가 고장났다'와
  '한도가 없다'를 구분할 수 없다. 이 스크립트는 **가짜 네트워크**로 그 둘을 분리한다:

    · 엔진마다 첫 호출은 429(분당), 두 번째는 500(서버), 세 번째부터 정상 → **지수 백오프 재시도**가 살려야 한다.
    · Gemini 제공사 전체를 영구 429 로 막는 시나리오 → **교차 엔진 폴백**이 받아야 한다.
    · 6병렬에서도 같은 조건 → **병렬 처리에서도 누락 0건**이어야 한다.

  API를 한 번도 부르지 않으므로 0원·무한 반복 가능하고, 결과는 `data/fallback-offline.json` 에 남는다.

사용
    python3 scripts/test_fallback_offline.py
    python3 scripts/test_fallback_offline.py --sequential 10 --parallel 6
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))
sys.path.insert(0, HERE)
OUT = os.path.join(DATA, "fallback-offline.json")

# 품질 게이트(min_chars=120)를 통과하는 본문 — 문장이 서로 다르게(4어절 반복 없이) 쓴다.
BODY = (
    "첫째, 오늘 바로 할 수 있는 한 가지를 정한다. 크게 잡지 말고 다섯 분이면 끝나는 일로 고른다. "
    "둘째, 그 일을 하는 동안 방해가 되는 것을 치운다. 손이 닿는 곳에 필요한 것만 남긴다. "
    "셋째, 끝난 뒤에 무엇이 달라졌는지 한 줄로 적는다. 적어 두면 다음에 같은 상황에서 망설이지 않는다. "
    "이 세 가지를 일주일 반복하면 습관이 되고, 습관이 되면 의지에 기대지 않아도 된다. "
    "중요한 것은 완벽이 아니라 계속이다. 오늘 한 번이면 충분하다."
)


def _isolate(FE) -> str:
    tmp = tempfile.mkdtemp(prefix="nh-offline-")
    for name in ("REGISTRY_FILE", "STATS_FILE", "LOG_FILE", "STATUS_FILE", "SUPER_FILE", "HEALTH_FILE",
                 "TUNE_FILE", "SELF_LEARN_FILE", "PROMPT_WEIGHTS_FILE", "ARCHIVE_FILE", "RETRY_FILE"):
        cur = getattr(FE, name, "")
        if cur:
            setattr(FE, name, os.path.join(tmp, os.path.basename(cur)))
    try:
        FE._MEM_CACHE.clear()
    except Exception:                                     # noqa: BLE001
        pass
    return tmp


def fake_network(FE, gemini_blocked: bool = False, fail_first: int = 2) -> dict:
    """가짜 네트워크 — 호스트별 실패 패턴을 세고, 통과할 때는 진짜 형식의 응답을 돌려준다."""
    lock = threading.Lock()
    seen: dict[str, int] = {}
    stat = {"calls": 0, "429": 0, "500": 0, "ok": 0}

    def _resp(url: str, payload: dict):
        if "generativelanguage" in url:
            return 200, {"candidates": [{"content": {"parts": [{"text": BODY}]}}]}
        return 200, {"choices": [{"message": {"content": BODY}}]}

    def fake(url, payload, headers, timeout=20):
        host = urlsplit(url).netloc
        with lock:
            stat["calls"] += 1
            seen[host] = seen.get(host, 0) + 1
            n = seen[host]
            if gemini_blocked and "googleapis" in host:
                stat["429"] += 1
                return 429, {"error": {"message": "rate limit reached for requests per minute (simulated)"}}
            if n <= fail_first - 1:
                stat["429"] += 1
                return 429, {"error": {"message": "rate limit reached for requests per minute (simulated)"}}
            if n == fail_first:
                stat["500"] += 1
                return 500, {"error": {"message": "internal server error (simulated)"}}
            stat["ok"] += 1
        return _resp(url, payload)

    FE._post_json = fake
    return stat


def run_batch(FE, n_seq: int, n_par: int, label: str) -> dict:
    prev = os.environ.get("NH_MOA")
    os.environ["NH_MOA"] = "0"                            # 단일 대형 + 교차검증 경로를 검증 대상으로
    try:
        seq = []
        t0 = time.time()
        for i in range(n_seq):
            s = time.time()
            r = FE.ask_verified("질문 %d — 오늘 할 수 있는 일 세 가지를 적어라." % (i + 1),
                                min_chars=120, pass_line=75, attempts=2)
            eng = r.get("engine")
            seq.append({"i": i + 1, "ok": bool(r.get("ok")),
                        "engine": (eng or {}).get("key") if isinstance(eng, dict) else eng,
                        "ms": int((time.time() - s) * 1000), "note": str(r.get("note") or "")[:120]})
        seq_wall = int((time.time() - t0) * 1000)
        par = FE.ask_many(["질문 P%d — 오늘 할 수 있는 일 세 가지를 적어라." % (i + 1) for i in range(n_par)],
                          workers=n_par, min_chars=120, max_tokens=900, mode="verified")
    finally:
        if prev is None:
            os.environ.pop("NH_MOA", None)
        else:
            os.environ["NH_MOA"] = prev
    leaks = [x for x in seq if not x["ok"]] + [x for x in (par.get("results") or []) if not x.get("ok")]
    return {"label": label,
            "sequential": {"n": len(seq), "done": len(seq) - len([x for x in seq if not x["ok"]]),
                           "wall_ms": seq_wall, "rows": seq},
            "parallel": {"n": int(par.get("n") or 0), "done": int(par.get("done") or 0),
                         "wall_ms": int(par.get("wall_ms") or 0), "speedup": par.get("speedup"),
                         "rows": par.get("results") or []},
            "leaks": len(leaks), "ok": not leaks, "leak_detail": leaks[:5]}


def main() -> int:
    ap = argparse.ArgumentParser(description="폴백·백오프 결정적 검증(네트워크 시뮬레이션 · API 호출 0회)")
    ap.add_argument("--sequential", type=int, default=10)
    ap.add_argument("--parallel", type=int, default=6)
    a = ap.parse_args()

    import factory_engines as FE
    tmp = _isolate(FE)
    out: dict = {"schema": 1, "at": datetime.now(KST).isoformat(timespec="seconds"),
                 "rule": ("엔진별 첫 호출 429 → 둘째 500 → 셋째 정상. 10연속 + 6병렬에서 누락 0건이면 "
                          "지수 백오프·교차 엔진 폴백이 실제로 동작한다는 뜻(API 호출 0회).")}
    try:
        stat = fake_network(FE, gemini_blocked=False)
        out["transient"] = run_batch(FE, a.sequential, a.parallel, "일시 장애(429→500→정상)")
        out["transient"]["network"] = dict(stat)
        out["transient"]["retry"] = json.loads(json.dumps(FE._RETRY_STATS))
        print(f"[transient] 연속 {out['transient']['sequential']['done']}/{a.sequential} · "
              f"병렬 {out['transient']['parallel']['done']}/{a.parallel} · 누락 {out['transient']['leaks']} · "
              f"모의 호출 {stat['calls']}회(429 {stat['429']}/500 {stat['500']}/정상 {stat['ok']})")

        # 제공사 하나를 완전히 막아도 다른 제공사로 답해야 한다
        shutil.rmtree(tmp, ignore_errors=True)
        tmp = _isolate(FE)
        stat2 = fake_network(FE, gemini_blocked=True)
        out["provider_down"] = run_batch(FE, a.sequential, a.parallel, "Gemini 전면 차단")
        out["provider_down"]["network"] = dict(stat2)
        out["provider_down"]["retry"] = json.loads(json.dumps(FE._RETRY_STATS))
        print(f"[provider-down] 연속 {out['provider_down']['sequential']['done']}/{a.sequential} · "
              f"병렬 {out['provider_down']['parallel']['done']}/{a.parallel} · 누락 {out['provider_down']['leaks']} · "
              f"엔진 {sorted({r.get('engine') for r in out['provider_down']['sequential']['rows'] if r.get('engine')})}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    out["leaks"] = int(out["transient"]["leaks"]) + int(out["provider_down"]["leaks"])
    out["ok"] = out["leaks"] == 0
    os.makedirs(DATA, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps({"ok": out["ok"], "leaks": out["leaks"], "file": OUT}, ensure_ascii=False))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
