#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""엔진 응답 안정성 통합 테스트 — 10연속 + 6병렬, 장애 주입과 실호출 두 모드.

왜 이 파일이 필요한가 (2026-12-15 대표 지시)
  "응답 안정성·한도 방어(78점)를 100점대로" — 지수 백오프와 교차 엔진 폴백을 **코드에 넣었다**는 것과
  "실제로 0건 누락으로 돈다"는 것은 다르다. 이 스크립트는 후자를 잰다.

두 모드
  ① --mode fault : 네트워크 계층에 장애를 **주입**한다(3회마다 429 분당한도 · 5회마다 500 · 7회마다 타임아웃).
     · data/ 를 임시 폴더로 격리해 실제 엔진 상태·통계를 오염시키지 않는다.
     · 그래도 16건이 모두 결과를 받아야 통과다(백오프 재시도 + 교차 엔진 폴백 + 쿨다운 재개가 전부 돌아야 0건).
  ② --mode live  : 실제 무료 엔진으로 10연속 + 6병렬을 돌린다(비용 0원, 무료 티어만).
     · 누락 0건, 엔진 분산, 병렬 단축(serial_ms/wall_ms)을 기록한다.

기록
  data/engine-resilience.json — 회차별 결과. daily_self_upgrade 의 '처리능력·안정성' 축 근거로 쓰인다.
  (테스트용으로만 min_chars·pass_line 을 낮춘다 — 발행 경로의 게이트는 그대로다.)

사용
    python3 scripts/test_engine_resilience.py --mode both
    python3 scripts/test_engine_resilience.py --mode fault --sequential 10 --parallel 6
    python3 scripts/test_engine_resilience.py --mode live  --summary "$GITHUB_STEP_SUMMARY"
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

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))
sys.path.insert(0, HERE)

OUT_FILE = os.path.join(DATA, "engine-resilience.json")

PROMPTS = [
    "비 오는 날 우산을 안 가져왔을 때 할 수 있는 일 세 가지를 한 문장씩 적어라.",
    "냉장고에 달걀·양파·밥만 있을 때 10분 안에 만드는 요리 하나를 순서대로 적어라.",
    "중학생에게 이자를 설명하는 두 문장을 써라.",
    "가계부를 종이로 쓰는 장점 두 가지를 적어라.",
    "택배가 하루 늦어질 때 고객에게 보낼 짧은 사과 문자를 써라.",
    "사무실 책상을 정리하는 3단계를 적어라.",
    "여름철 전기요금을 줄이는 방법 세 가지를 적어라.",
    "처음 만난 사람과 대화를 시작하는 질문 두 개를 적어라.",
    "스마트폰 배터리를 오래 쓰는 습관 세 가지를 적어라.",
    "장보기 목록을 효율적으로 쓰는 방법 두 가지를 적어라.",
    "비 오는 날 아이와 집에서 할 수 있는 놀이 하나를 설명해라.",
    "회의가 길어질 때 정리하는 한 문장을 적어라.",
    "책을 빨리 읽는 방법 두 가지를 적어라.",
    "고양이가 밥을 안 먹을 때 확인할 것 두 가지를 적어라.",
    "감기 기운이 있을 때 집에서 할 수 있는 일 세 가지를 적어라.",
    "이사할 때 깨지기 쉬운 물건을 싸는 요령 두 가지를 적어라.",
]


def now_kst() -> datetime:
    return datetime.now(KST)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


def save(path, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def isolate(FE) -> str:
    """장애 주입 테스트가 실제 엔진 상태·통계를 더럽히지 않게 data/ 를 임시 폴더로 돌린다."""
    tmp = tempfile.mkdtemp(prefix="nh-resilience-")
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


def inject_faults(FE, profile: str = "provider") -> dict:
    """네트워크 계층에 장애를 주입한다(실제 호출은 통과). 프로파일별로 재현하는 상황이 다르다.

    · provider : **현실에서 가장 잃은 상황** — Gemini 무료 한도가 분당 한도(429)로 잡혀 있고,
                 Groq 은 가끔 타임이웃, 나머지는 가끔 5xx. → 다른 제제공사가 받아서 누락 0건이어야 한다.
    · first    : 호스트별 **첫 호출만** 실패(429→500→timeout 순환). → 같은 엔진의 지수 백오프 재시도가
                 실제로 회복하는지 본다(재시도 0회면 누락이 날 수밖에 없는 상황).
    · storm    : 모든 호출의 약 50% 를 무작위로 실패시키는 **극단** 스트레스(가용성 한계 측정용).
    """
    from urllib.parse import urlsplit
    orig = FE._post_json
    lock = threading.Lock()
    state: dict = {"n": 0, "injected": {"429": 0, "500": 0, "timeout": 0, "pass": 0}, "host": {}}

    def _count(kind: str) -> None:
        state["injected"][kind] += 1

    def flaky(url, payload, headers, timeout=20):
        host = urlsplit(url).netloc
        with lock:
            state["n"] += 1
            n = state["n"]
            h = state["host"].setdefault(host, {"n": 0})
            h["n"] += 1
            hn = h["n"]
        if profile == "key":
            # 프로젝트 키 하나가 일일/분당 한도로 막힌 현실 — 나머지 키·다른 제공사가 받아야 한다.
            q = urlsplit(url).query
            keyv = ""
            for part in q.split("&"):
                if part.startswith("key="):
                    keyv = part[4:]
            if keyv:
                with lock:
                    idx = state.setdefault("keys", {}).setdefault(keyv, len(state["keys"]))
                if idx == 0:                              # 첫 번째 프로젝트 키만 한도 소진 상태로 만든다
                    _count("429")
                    return 429, {"error": {"message": "Resource has been exhausted (e.g. check quota). (injected key)"}}
            if "groq" in host and hn % 8 == 0:
                _count("timeout")
                return 0, "TimeoutError: injected timeout"
            _count("pass")
            return orig(url, payload, headers, timeout)
        if profile == "provider":
            if "googleapis" in host:
                _count("429")
                return 429, {"error": {"message": "rate limit reached for requests per minute (injected)"}}
            if "groq" in host and hn % 6 == 0:
                _count("timeout")
                return 0, "TimeoutError: injected timeout"
            if hn % 10 == 0:
                _count("500")
                return 500, {"error": {"message": "injected internal server error"}}
            _count("pass")
            return orig(url, payload, headers, timeout)
        if profile == "first":
            if hn == 1:
                kind = ("429", "500", "timeout")[(abs(hash(host)) // 7) % 3]
                _count(kind)
                if kind == "429":
                    return 429, {"error": {"message": "rate limit reached for requests per minute (injected)"}}
                if kind == "500":
                    return 500, {"error": {"message": "injected internal server error"}}
                return 0, "TimeoutError: injected timeout"
            _count("pass")
            return orig(url, payload, headers, timeout)
        # storm — 극단 스트레스
        if n % 7 == 0:
            _count("timeout")
            return 0, "TimeoutError: injected timeout"
        if n % 5 == 0:
            _count("500")
            return 500, {"error": {"message": "injected internal server error"}}
        if n % 3 == 0:
            _count("429")
            return 429, {"error": {"message": "rate limit reached for requests per minute (injected)"}}
        _count("pass")
        return orig(url, payload, headers, timeout)

    FE._post_json = flaky
    return state


def run_batch(FE, n_seq: int, n_par: int, min_chars: int, pass_line: int, label: str,
              gap: float = 0.0) -> dict:
    """10연속 + 6병렬 — 누락(ok=False) 0건이 통과 조건. 시간·엔진 분산을 함께 남긴다.

    · 검증 대상은 **백오프 재시도 + 교차 엔진 폴백 + 쿨다운 재개** 경로다. 슈퍼컴 앙상블(NH_MOA=0)을
      끄고 단일 대형 + 교차검증 경로로 돌린다 — 앙상블을 켜면 두뇌 4개가 동시에 장애를 맞아
      '안정성'이 아니라 '몇 번 더 부르는가'를 재게 된다(그건 별도 축이다).
    """
    prev_moa = os.environ.get("NH_MOA")
    os.environ["NH_MOA"] = "0"
    seq_prompts = PROMPTS[:n_seq]
    par_prompts = PROMPTS[n_seq:n_seq + n_par] or PROMPTS[-n_par:]
    seq_rows: list[dict] = []
    t0 = time.time()
    try:
        for i, p in enumerate(seq_prompts):
            s = time.time()
            try:
                r = FE.ask_verified(p, system="한국어로 짧게 답한다.", max_tokens=900, min_chars=min_chars,
                                    pass_line=pass_line, attempts=2)
            except Exception as exc:                      # noqa: BLE001
                r = {"ok": False, "text": "", "note": f"{type(exc).__name__}: {exc}"}
            eng = r.get("engine")
            row = {"i": i + 1, "ok": bool(r.get("ok")), "chars": len(str(r.get("text") or "")),
                   "engine": (eng or {}).get("key") if isinstance(eng, dict) else eng,
                   "mode": r.get("mode") or "", "note": str(r.get("note") or "")[:140],
                   "ms": int((time.time() - s) * 1000)}
            seq_rows.append(row)
            print(f"  [{label}] 연속 {i + 1}/{len(seq_prompts)} {'O' if row['ok'] else 'X'} "
                  f"{row['engine'] or '-'} {row['ms']}ms {row['note'][:60]}", flush=True)
            if gap and i + 1 < len(seq_prompts):
                time.sleep(gap)
        seq_wall = int((time.time() - t0) * 1000)
        pdoc = FE.ask_many(par_prompts, workers=max(1, len(par_prompts)), min_chars=min_chars,
                           max_tokens=900, mode="verified") if par_prompts else {}
    finally:
        if prev_moa is None:
            os.environ.pop("NH_MOA", None)
        else:
            os.environ["NH_MOA"] = prev_moa
    seq_leak = [x for x in seq_rows if not x["ok"]]
    par_leak = [x for x in (pdoc.get("results") or []) if not x.get("ok")]
    sheet = {
        "label": label,
        "at": now_kst().isoformat(timespec="seconds"),
        "sequential": {"n": len(seq_rows), "done": len(seq_rows) - len(seq_leak), "leaks": len(seq_leak),
                       "wall_ms": seq_wall, "median_ms": sorted(x["ms"] for x in seq_rows)[len(seq_rows) // 2] if seq_rows else 0,
                       "engines": sorted({x["engine"] for x in seq_rows if x.get("engine")}),
                       "leak_detail": seq_leak[:5], "rows": seq_rows},
        "parallel": {"n": len(pdoc.get("results") or []), "done": int(pdoc.get("done") or 0),
                     "leaks": len(par_leak), "wall_ms": int(pdoc.get("wall_ms") or 0),
                     "serial_est_ms": int(pdoc.get("serial_est_ms") or 0),
                     "speedup": pdoc.get("speedup"), "leak_detail": par_leak[:5],
                     "rows": pdoc.get("results") or []},
    }
    sheet["leaks"] = sheet["sequential"]["leaks"] + sheet["parallel"]["leaks"]
    sheet["ok"] = sheet["leaks"] == 0
    return sheet


def main() -> int:
    ap = argparse.ArgumentParser(description="엔진 응답 안정성 통합 테스트(10연속 + 6병렬)")
    ap.add_argument("--mode", choices=("fault", "live", "both"), default="both")
    ap.add_argument("--profile", choices=("key", "provider", "first", "storm"), default="key",
                    help="fault 프로파일: key(키 하나 소진·현실) / provider(제공사 하나 전면 차단) / first(호스트 첫 호출 실패) / storm(극단 50%)")
    ap.add_argument("--sequential", type=int, default=10)
    ap.add_argument("--parallel", type=int, default=6)
    ap.add_argument("--min-chars", type=int, default=120, help="테스트용 최소 길이(발행 경로는 그대로)")
    ap.add_argument("--pass-line", type=int, default=75, help="테스트용 검증 통과선")
    ap.add_argument("--gap", type=float, default=1.0, help="연속 요청 사이 간격(초) — 분당 한도를 스스로 터뜨리지 않게")
    ap.add_argument("--summary", default="")
    a = ap.parse_args()

    import factory_engines as FE
    doc = load(OUT_FILE, {}) or {}
    runs = [r for r in (doc.get("runs") or []) if isinstance(r, dict)][:9]
    out: dict = {"schema": 1, "rule": ("장애 주입(fault)과 실호출(live) 모두 10연속+6병렬에서 누락 0건이 통과 조건. "
                                       "게이트는 발행 경로 그대로, 테스트는 min_chars·pass_line 만 낮춘다."),
                 "at": now_kst().isoformat(timespec="seconds")}
    # 한 모드만 돌렸을 때 다른 모드의 직전 결과를 지우지 않는다(둘을 합쳐서 판단해야 하므로)
    for _m in ("fault", "live"):
        if (_m == "fault" and a.mode == "live") or (_m == "live" and a.mode == "fault"):
            if doc.get(_m):
                out[_m] = doc[_m]

    # 테스트는 **모든 모드에서 data/ 를 임시 폴더로 돌린다** — 테스트가 엔진 상태·성공률·쿨다운을
    # 오염시키면 다음 무인 회차의 순서가 망가진다(2026-12-15 실측: 테스트 반복으로 Health 점수가
    # -200 까지 내려가 프로덕션 라우팅이 흔들렸다). 결과 파일만 진짜 data/ 에 남긴다.
    tmp = isolate(FE)

    if a.mode in ("fault", "both"):
        counter = inject_faults(FE, a.profile)
        try:
            sheet = run_batch(FE, a.sequential, a.parallel, a.min_chars, a.pass_line, "fault", gap=a.gap)
            sheet["profile"] = a.profile
            sheet["injected"] = dict(counter["injected"])
            sheet["calls"] = counter["n"]
            sheet["retry"] = json.loads(json.dumps(FE._RETRY_STATS))
        finally:
            pass
        out["fault"] = sheet
        print(f"[fault:{a.profile}] 연속 {sheet['sequential']['done']}/{sheet['sequential']['n']} · 병렬 "
              f"{sheet['parallel']['done']}/{sheet['parallel']['n']} · 누락 {sheet['leaks']}건 · "
              f"주입 429/500/timeout {counter['injected']} · 재시도 {sheet['retry'].get('attempts')}회 "
              f"(회복 {sheet['retry'].get('recovered')})")

    if a.mode in ("live", "both"):
        if a.mode == "both":
            import importlib
            importlib.reload(FE)                          # 장애 주입 해제(원래 네트워크 계층으로)
            tmp2 = isolate(FE)  # reload 후에도 테스트는 격리된 상태로
        sheet = run_batch(FE, a.sequential, a.parallel, a.min_chars, a.pass_line, "live", gap=a.gap)
        sheet["retry"] = json.loads(json.dumps(FE._RETRY_STATS))
        out["live"] = sheet
        print(f"[live ] 연속 {sheet['sequential']['done']}/{sheet['sequential']['n']} · 병렬 "
              f"{sheet['parallel']['done']}/{sheet['parallel']['n']} · 누락 {sheet['leaks']}건 · "
              f"연속 {sheet['sequential']['wall_ms']}ms · 병렬 {sheet['parallel']['wall_ms']}ms "
              f"(단축 x{sheet['parallel'].get('speedup')})")

    out["leaks"] = int((out.get("fault") or {}).get("leaks") or 0) + int((out.get("live") or {}).get("leaks") or 0)
    out["ok"] = out["leaks"] == 0 and bool(out.get("live") or out.get("fault"))
    try:
        out["retry_totals"] = (FE.save_retry_stats() or {}).get("totals") or {}
    except Exception:                                     # noqa: BLE001
        out["retry_totals"] = {}
    shutil.rmtree(tmp, ignore_errors=True)
    runs.insert(0, {k: out.get(k) for k in ("at", "ok", "leaks", "retry_totals")})
    out["runs"] = runs
    save(OUT_FILE, out)

    if a.summary:
        try:
            with open(a.summary, "a", encoding="utf-8") as f:
                f.write("\n### 🛡 엔진 응답 안정성 (10연속 + 6병렬)\n")
                for mode in ("fault", "live"):
                    s = out.get(mode)
                    if not s:
                        continue
                    f.write(f"- {mode}: 연속 {s['sequential']['done']}/{s['sequential']['n']} · "
                            f"병렬 {s['parallel']['done']}/{s['parallel']['n']} · 누락 {s['leaks']}건 · "
                            f"{s['sequential']['wall_ms']}ms/{s['parallel']['wall_ms']}ms\n")
        except Exception:                                 # noqa: BLE001
            pass
    print(json.dumps({"ok": out["ok"], "leaks": out["leaks"], "file": OUT_FILE}, ensure_ascii=False))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
