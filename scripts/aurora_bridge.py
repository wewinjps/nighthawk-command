#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🌌 Aurora 24시간 자동 최적화·복구 브리지 (nighthawk-command → donjul-api)

2026-12-18 대표 지시 #49603 — "암튼 최대한 안 멈추게 잘 분배하고 24시간 가동에 문제없게하고 일시켜라 지금"

회차마다 donjul-api 의 오로라 컨트롤센터를 가볍게 두드려 24시간 무중단 가동을 유지한다.
  · POST /api/aurora/tick      — 복구 기한이 된 Provider 자동 복구 + Free Optimizer 가중치 재분배
  · POST /api/aurora/selftest  — 8항목 자체 점검(API · Router · Brain · Browser · DB · Cache · RLS · Factory)
  · GET  /api/aurora/health    — 공개 최소 헬스(비밀값 없음)
  · GET  /api/ai/warm          — 무료 AI 엔진 워밍(Render 슬립 방지 겸용)

관리자 인증
  · GitHub Actions Secret(`AURORA_ADMIN_PIN`) → 환경변수 `AURORA_ADMIN_PIN` 으로만 받는다.
    PIN/키는 코드·워크플로·기록 어디에도 남기지 않는다(출력·JSON 0건).
  · PIN 이 없으면 공개 헬스(`/api/aurora/health` · `/api/ai/warm`)만 기록하고 조용히 끝난다.
  · PIN 이 틀렸거나(401) 서버가 잠시 실패하면 그 사실만 남기고 회차를 막지 않는다(항상 exit 0).

결과는 data/aurora-heartbeat.json 에 남긴다(최근 40회 이력 · 마지막 가중치 스냅샷).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data", "aurora-heartbeat.json")
KST = timezone(timedelta(hours=9))
BRIDGE_BUILD = "2026-12-18-nh-aurora-bridge-1"
MAX_HISTORY = 40


def _now() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def _base() -> str:
    return str(os.environ.get("AURORA_BASE_URL") or "https://donjul-api.onrender.com").rstrip("/")


def _pin() -> str:
    return str(os.environ.get("AURORA_ADMIN_PIN") or "").strip()


def _http(method: str, path: str, headers: dict | None = None, body: dict | None = None,
          timeout: float = 25.0) -> dict:
    url = _base() + path
    h = {"Accept": "application/json", "User-Agent": "NighthawkAuroraBridge/1.0"}
    if headers:
        h.update(headers)
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(524288)
            try:
                js = json.loads(raw or b"{}")
            except Exception:                            # noqa: BLE001
                js = {"raw": raw[:200].decode("utf-8", "replace")}
            return {"ok": 200 <= int(resp.status) < 300, "status": int(resp.status),
                    "ms": int((time.time() - t0) * 1000), "data": js if isinstance(js, dict) else {}}
    except urllib.error.HTTPError as exc:
        try:
            js = json.loads(exc.read() or b"{}")
        except Exception:                                # noqa: BLE001
            js = {}
        return {"ok": False, "status": int(exc.code), "ms": int((time.time() - t0) * 1000),
                "data": js if isinstance(js, dict) else {}, "error": "HTTP %d" % exc.code}
    except Exception as exc:                             # noqa: BLE001
        return {"ok": False, "status": 0, "ms": int((time.time() - t0) * 1000),
                "error": (type(exc).__name__ + ": " + str(exc))[:200]}


def _pick(d: dict, keys) -> dict:
    src = d.get("data") if isinstance(d.get("data"), dict) else {}
    out = {"ok": bool(d.get("ok")), "status": d.get("status"), "ms": d.get("ms")}
    for k in keys:
        if k in src:
            out[k] = src[k]
    if d.get("error"):
        out["error"] = d["error"]
    return out


def _load() -> dict:
    try:
        with open(OUT, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:                                    # noqa: BLE001
        return {}


def _save(doc: dict) -> None:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, OUT)


def beat(include_selftest: bool = True) -> dict:
    """오로라 1회 틱 — 공개 헬스 2종 + (PIN 있으면) tick · selftest."""
    pin = _pin()
    at = _now()

    health = _http("GET", "/api/aurora/health", timeout=20)
    warm = _http("GET", "/api/ai/warm", timeout=20)
    h_out = _pick(health, ("build", "os_build", "router_version", "baseline", "at", "hard_budget",
                           "paid_calls_allowed", "paid_provider", "factories", "factories_available",
                           "apps", "providers", "models", "public_apis"))
    w_out = _pick(warm, ("warm", "err", "at", "build", "prewarm"))
    # 응답이 커질 수 있는 prewarm 은 요약만 남긴다.
    if isinstance(w_out.get("prewarm"), dict):
        pw = w_out["prewarm"]
        w_out["prewarm"] = {"ok": pw.get("ok"), "err": pw.get("err"), "hosts": len(pw.get("hosts") or [])}

    result = {"at": at, "health": h_out, "warm": w_out}
    auth = "missing" if not pin else "unknown"
    tick = selftest = None

    if pin:
        tick = _http("POST", "/api/aurora/tick", headers={"X-Admin-Pin": pin}, body={}, timeout=30)
        if tick.get("status") == 401:
            auth = "rejected"
        elif tick.get("ok"):
            auth = "secret"
        else:
            auth = "error"
        tdata = tick.get("data") if isinstance(tick.get("data"), dict) else {}
        opt = tdata.get("optimizer") if isinstance(tdata.get("optimizer"), dict) else {}
        w = opt.get("weights") if isinstance(opt.get("weights"), dict) else {}
        recovered = tdata.get("recovered")
        t_out = {"ok": bool(tick.get("ok")), "status": tick.get("status"), "ms": tick.get("ms"),
                 "recovered": len(recovered) if isinstance(recovered, list) else 0,
                 "optimizer_at": opt.get("at"), "optimizer_runs": opt.get("runs"),
                 "providers_weighted": len(w.get("providers") or {})}
        if tick.get("error"):
            t_out["error"] = tick["error"]
        result["tick"] = t_out

        if auth == "secret":
            if include_selftest:
                selftest = _http("POST", "/api/aurora/selftest", headers={"X-Admin-Pin": pin},
                                 body={"include_browser": True}, timeout=40)
                sdata = selftest.get("data") if isinstance(selftest.get("data"), dict) else {}
                sm = sdata.get("summary") if isinstance(sdata.get("summary"), dict) else {}
                s_out = {"ok": bool(selftest.get("ok")) and (sdata.get("ok") is not False),
                         "status": selftest.get("status"), "ms": selftest.get("ms"),
                         "pass": sm.get("pass"), "fail": sm.get("fail"), "skip": sm.get("skip"),
                         "failed": list(sdata.get("failed") or [])[:8],
                         "isolated": list(sdata.get("isolated") or [])[:8],
                         "took_ms": sdata.get("took_ms")}
                if selftest.get("error"):
                    s_out["error"] = selftest["error"]
                result["selftest"] = s_out
    else:
        result["tick"] = {"ok": False, "skipped": "admin_pin_missing"}
        result["selftest"] = {"ok": False, "skipped": "admin_pin_missing"}

    weights = None
    if tick is not None and tick.get("ok"):
        tdata = tick.get("data") if isinstance(tick.get("data"), dict) else {}
        opt = tdata.get("optimizer") if isinstance(tdata.get("optimizer"), dict) else {}
        if opt:
            weights = {"at": opt.get("at"), "runs": opt.get("runs"),
                       "weights": opt.get("weights") or {},
                       "note": "Free Optimizer — 성공률·속도·Cache Hit 기반 가중치(추정치)"}

    doc = _load()
    hist = list(doc.get("history") or []) if isinstance(doc.get("history"), list) else []
    hist.append({
        "at": at,
        "auth": auth,
        "health_ok": bool(h_out.get("ok")),
        "warm_ok": bool(w_out.get("ok") and w_out.get("warm") is not False),
        "tick_ok": (None if (result.get("tick") or {}).get("skipped") else bool((result.get("tick") or {}).get("ok"))),
        "recovered": (result.get("tick") or {}).get("recovered", 0),
        "selftest_ok": (None if (result.get("selftest") or {}).get("skipped")
                        else (result.get("selftest") or {}).get("ok")),
        "selftest_failed": list((result.get("selftest") or {}).get("failed") or [])[:6],
    })
    hist = hist[-MAX_HISTORY:]

    doc.update({
        "schema": 1, "build": BRIDGE_BUILD, "updated_at": at, "base": _base(),
        "admin_auth": auth, "auth_rule": "관리자 PIN 은 GitHub Actions Secret(AURORA_ADMIN_PIN) → 환경변수로만. 기록·출력 0건.",
        "last": result,
        "history": hist,
    })
    if weights:
        doc["weights"] = weights
    if auth == "missing":
        # PIN 이 없을 때는 공개 감시만 이어 간다는 사실을 남긴다(기존 가중치 스냅샷은 지우지 않음).
        doc["mode"] = "public_only"
    else:
        doc["mode"] = "full_tick" if auth == "secret" else "public_only"
    _save(doc)
    return doc


def _summary_lines(doc: dict) -> list:
    last = doc.get("last") or {}
    h = last.get("health") or {}
    w = last.get("warm") or {}
    t = last.get("tick") or {}
    s = last.get("selftest") or {}
    lines = ["### 🌌 오로라 24시간 자동 최적화·복구 (aurora_bridge)"]
    lines.append(f"- 시각: {doc.get('updated_at')} · 관리자 인증: `{doc.get('admin_auth')}` · 모드: `{doc.get('mode')}`")
    lines.append(f"- 공개 헬스 `/api/aurora/health`: ok={h.get('ok')} · build={h.get('build')} · "
                 f"router={h.get('router_version')} · providers={h.get('providers')} · "
                 f"factories={h.get('factories_available')}/{h.get('factories')} · hard_budget={h.get('hard_budget')}")
    lines.append(f"- 워밍 `/api/ai/warm`: ok={w.get('ok')} · warm={w.get('warm')} · err={w.get('err')}")
    if t.get("skipped"):
        lines.append(f"- tick: 건너뜀({t.get('skipped')}) — 공개 헬스만 감시")
    else:
        lines.append(f"- tick: ok={t.get('ok')} · 복구 {t.get('recovered', 0)}건 · 가중치 적용 Provider "
                     f"{t.get('providers_weighted', 0)}개 · optimizer_runs={t.get('optimizer_runs')}")
    if s.get("skipped"):
        lines.append(f"- selftest: 건너뜀({s.get('skipped')})")
    elif s:
        lines.append(f"- selftest: ok={s.get('ok')} · pass {s.get('pass')} / fail {s.get('fail')} / skip {s.get('skip')}"
                     + (f" · failed {s.get('failed')}" if s.get("failed") else ""))
    return lines


def main() -> int:
    ap = argparse.ArgumentParser(description="Aurora 24h tick bridge")
    ap.add_argument("--summary", default="", help="GITHUB_STEP_SUMMARY 경로")
    ap.add_argument("--skip-selftest", action="store_true")
    ap.add_argument("--print", action="store_true", help="결과 요약을 표준출력으로")
    args = ap.parse_args()
    try:
        doc = beat(include_selftest=not args.skip_selftest)
    except Exception as exc:                             # noqa: BLE001 - 브리지 실패가 회차를 막지 않는다
        print(f"[aurora] 브리지 오류(회차는 계속): {type(exc).__name__}: {exc}")
        return 0
    lines = _summary_lines(doc)
    print("\n".join(lines))
    if args.print:
        print(json.dumps(doc.get("last") or {}, ensure_ascii=False))
    if args.summary:
        try:
            with open(args.summary, "a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        except Exception:                                # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
