#!/usr/bin/env python3
"""하루 1회 자가 성능·품질·속도 점검 및 업그레이드 (2026-12-14 대표 지시).

"하루1회는 성능업글을 진행하라" — 회차(10분 간격)와 별개로, 하루에 한 번만
시스템 전체를 재고 실제로 고칠 수 있는 것은 고친 뒤 이력을 남긴다.

하는 일
  1. 측정 — 회차 진행률·품질(100점 비율)·속도(응답 ms)·엔진 성공률·라이브 상태·보류함·SEO 색인
  2. 자동 수리 — 깨진 data/*.json 은 git HEAD 판으로 되돌리고, 남은 *.tmp·빈 파일을 지운다
  3. 자동 조정 — 성공률이 아주 낮은(표본 6회 이상 · 40% 미만) 엔진을 강등 표시한다
     (data/engine-tuning.json 은 factory_engines.auto_tune 과 같은 형식만 쓴다)
  4. 기록 — data/upgrade-log.json (최근 30일) · 지휘실 '⬆️ 업그레이드' 탭에 그대로 표시
  5. 다음 업그레이드 후보 — 지금 숫자로 본 개선안을 목록으로 남긴다(지어내지 않는다)

원칙
  · 하루 1회(--if-due) — 같은 날 두 번 돌지 않는다(이미 오늘 기록이 있으면 skip).
  · 실패해도 회차를 멈추지 않는다(항상 exit 0).
  · 돈이 드는 조치·외부 계정 변경은 하지 않는다.

사용
    python scripts/daily_self_upgrade.py            # 오늘 첫 실행일 때만
    python scripts/daily_self_upgrade.py --force    # 강제 실행
    python scripts/daily_self_upgrade.py --summary "$GITHUB_STEP_SUMMARY"
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))
LOG_FILE = "upgrade-log.json"
KEEP_DAYS = 30
# ── 2026-12-29 산식 보정 (대표 승인 #75519) ───────────────────────────────────
#   ① 처리능력 분모: 200(12-14 설계 목표) → 실제 하루 생산 상한(daily_target = 24)
#   ② 자정 직후(00:00~05:59 KST)는 today.produced 가 하루를 대표하지 못한다(첫 회차가 00:01~00:34 에 돈다).
#      이 시간대에는 직전 완료일의 하루 리포트(data/daily-reports/{어제}.json) totals.produced 로 잰다 —
#      어느 날짜의 생산량을 썼는지 upgrade-log 에 produced_date·produced_value·daily_target 으로 남긴다.
EARLY_HOURS = 6
DEFAULT_DAILY_TARGET = 24          # 2026-12-18 #49916·#49930 — 분야당 6건 × 4분야 = 하루 24건 상한


def now() -> datetime:
    return datetime.now(KST)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def load(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save(name, obj):
    path = os.path.join(DATA, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def num(v, d=0):
    try:
        return float(v)
    except Exception:
        return d


def measure() -> dict:
    rs = load("runs-status.json", {}) or {}
    qg = load("quality-gate.json", {}) or {}
    tg = load("three-gate.json", {}) or {}
    rr = load("repair-room.json", {}) or {}
    ls = load("live-status.json", {}) or {}
    seo = load("seo-status.json", {}) or {}
    hold = load("pickle-hold.json", {}) or {}
    est = load("engine-stats.json", {}) or {}

    ov = rs.get("overall") or {}
    counts = qg.get("counts") or {}
    scored = int(num(counts.get("scored")))
    perfect = int(num(counts.get("perfect")))
    quality = (perfect / scored * 100) if scored else num(ov.get("quality"))

    engines = []
    for k, v in est.items():
        if not isinstance(v, dict):
            continue
        ok, fail = int(num(v.get("ok"))), int(num(v.get("fail")))
        total = ok + fail
        engines.append({
            "key": k, "ok": ok, "fail": fail, "total": total,
            "rate": num(v.get("success_rate"), (ok / total) if total else 0),
            "avg_ms": num(v.get("avg_ms")), "quality": v.get("quality") or "",
            "last_error": v.get("last_error") or "",
        })
    # 2026-12-29(#75519): 영구 격리(retired — 404/402, 다시 안 부름) 엔진은 기록을 지우지 않고
    #   누적 평균 계산에서만 분리한다(별도 분리 집계).
    #     · rate     = 실제 가동(비격리) 엔진의 누적 성공률 평균
    #     · rate_all = 격리 포함 전체 누적 성공률 평균(기존 숫자 그대로 — 비교용)
    #   엔진별 retired 표시는 m['_engines'] 에 실려 tune_engines() 가 권고 목록에서 뺀다.
    retired_keys: list[str] = []
    try:
        import factory_engines as _FE_r
        for e in engines:
            ret = bool(_FE_r.engine_retired(e["key"]))
            e["retired"] = ret
            if ret:
                retired_keys.append(e["key"])
    except Exception:                                     # noqa: BLE001
        pass
    eng_used = [e for e in engines if e["total"] > 0]
    eng_active = [e for e in eng_used if not e.get("retired")]
    eng_rate_all = (sum(e["rate"] for e in eng_used) / len(eng_used)) if eng_used else 0
    eng_rate = (sum(e["rate"] for e in eng_active) / len(eng_active)) if eng_active else eng_rate_all
    # rate_window: 최근 실제 호출 60건의 성공률 — '지금 처리능력'(점수에 쓰는 값, 기준 완화 0건: 성공/실패를 그대로 셈).
    rate_window, win_ok, win_n = 0.0, 0, 0
    holds: dict = {}
    try:
        import factory_engines as FE
        _log = FE._load(FE.LOG_FILE, {"items": []})
        _rows = [x for x in (_log.get("items") or [])
                 if isinstance(x, dict) and str(x.get("stage") or "gen") != "probe"][:60]
        if _rows:
            win_n = len(_rows)
            win_ok = sum(1 for x in _rows if x.get("ok"))
            rate_window = win_ok / win_n
        holds = FE.provider_holds()
    except Exception:                                     # noqa: BLE001
        pass
    # 2026-12-15: '지금 실제 호출'의 중앙 지연을 쓴다.
    #   전에는 누적 평균(avg_ms)의 중앙값이라, 이미 버려진 느린 엔진(gemma 24초·flash 25초)이 섞여
    #   6,371ms 라는 숫자가 나왔다 — 실제 체감 지연과 달랐다.
    med, p90, lat_samples = 0, 0, 0
    try:
        import factory_engines as FE
        rl = FE.recent_latency()
        med, p90, lat_samples = int(rl.get("median_ms") or 0), int(rl.get("p90_ms") or 0), int(rl.get("samples") or 0)
    except Exception:                                     # noqa: BLE001
        pass
    lat = sorted(e["avg_ms"] for e in eng_used if e["avg_ms"] > 0)
    if not med and lat:
        med = int(lat[len(lat) // 2])

    live = ls.get("summary") or {}
    return {
        "run": rs.get("run") or {},
        "progress": {"percent": num(ov.get("percent")), "state": ov.get("state") or "",
                     "tracks_done": num(ov.get("tracks_done")), "tracks_total": num(ov.get("tracks_total"), 8)},
        "quality": {"score": round(quality), "scored": scored, "perfect": perfect,
                    "retry": int(num((tg.get("counts") or {}).get("retry"))),
                    "hold": int(num((tg.get("counts") or {}).get("hold")) or num(hold.get("count")))},
        "speed": {"median_ms": int(med), "p90_ms": p90, "samples": lat_samples,
                  "engines_used": len(eng_used), "run_elapsed_ms": int(num(rs.get("elapsed_ms")))},
        "engines": {"rate": round(eng_rate, 3), "rate_all": round(eng_rate_all, 3),
                    "used": len(eng_used), "active": len(eng_active), "total": len(engines),
                    "retired_keys": retired_keys,
                    "rate_window": round(rate_window, 3), "window_ok": win_ok, "window_n": win_n,
                    "provider_holds": holds},
        "live": {"up": num(live.get("up")), "total": num(live.get("total")), "avg_ms": num(live.get("avg_ms"))},
        "seo": {"pages": num(seo.get("pages_scanned")), "offers": num(seo.get("offers_total")),
                "sitemap": num(seo.get("sitemap_urls"))},
        "repair": {"ok": bool((rr.get("health") or {}).get("ok")),
                   "open": num((rr.get("health") or {}).get("open_issues"))},
        "_engines": engines,
    }


def integrity_fix(actions: list) -> dict:
    """깨진 data/*.json 을 git HEAD 판으로 되돌리고 남은 .tmp 를 지운다."""
    bad, fixed = [], []
    for name in sorted(os.listdir(DATA)):
        if name.endswith(".tmp"):
            try:
                os.remove(os.path.join(DATA, name))
                actions.append({"kind": "정리", "what": name + " 임시 파일 삭제"})
            except Exception:
                pass
            continue
        if not name.endswith(".json"):
            continue
        path = os.path.join(DATA, name)
        try:
            with open(path, encoding="utf-8") as f:
                json.load(f)
        except Exception as exc:
            bad.append(name)
            try:
                head = subprocess.run(["git", "-C", ROOT, "show", "HEAD:data/" + name],
                                      capture_output=True, text=True, timeout=20)
                if head.returncode == 0 and head.stdout.strip():
                    json.loads(head.stdout)
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(head.stdout)
                    fixed.append(name)
                    actions.append({"kind": "복구", "what": name + " → git HEAD 판으로 복원"})
            except Exception:
                actions.append({"kind": "확인 필요", "what": name + " 복구 실패 — " + str(exc)[:60]})
    return {"bad": bad, "fixed": fixed}


def tune_engines(m: dict, actions: list) -> list:
    """성공률이 아주 낮은 엔진을 '권고'로만 남긴다(엔진 순위 파일은 건드리지 않는다).

    엔진 성공률은 마지막 수단으로 불릴 때의 실패까지 세므로, 이 값만으로 강등을 적용하면
    쓸 수 있는 두뇌를 스스로 지워 버릴 수 있다. 그래서 여기서는 후보만 적고,
    실제 강등·승격은 회차 안의 factory_engines.auto_tune(표본·맥락을 함께 보는 곳)에 맡긴다.
    """
    out = []
    for e in m["_engines"]:
        if e.get("retired"):
            continue                       # 영구 격리 엔진은 권고 목록에서 제외(기록은 engine-stats.json 에 그대로 남는다)
        if e["total"] < 6 or e["rate"] >= 0.4:
            continue
        out.append({"key": e["key"], "rate": round(e["rate"], 2), "ok": e["ok"], "fail": e["fail"],
                    "why": e["last_error"] or "빈 응답·지연"})
    if out:
        _ret_n = len((m.get("engines") or {}).get("retired_keys") or [])
        actions.append({"kind": "권고",
                        "what": str(len(out)) + "개 가동 엔진 성공률 40% 미만 — 순위 조정 후보로 기록(자동 강등은 회차 auto_tune 이 판단)"
                        + (" · 영구 격리 " + str(_ret_n) + "종은 집계 제외" if _ret_n else "")})
    return out


# ════════════════════════════════════════════════════════════════════════════
#  6대 축 — 매일 점수화 + 개선 후보 (2026-12-15 대표 지시)
#    "매일 1회 업글에 4종은 속도·처리능력·기능·자아발전·에이전트기능향상·그 외 전세계 최상이 되는 방법을
#     강구하고 계속 업글해라."
#  점수는 '측정된 값'으로만 낸다. 근거가 없으면 0점이 아니라 '미측정'으로 두고 후보에 적는다.
# ════════════════════════════════════════════════════════════════════════════
AXIS_LABEL = {
    "speed": "속도", "throughput": "처리능력", "function": "기능",
    "selfdev": "자아발전", "agent": "에이전트", "creative": "창작수준",
}
AXIS_WEIGHT = {"speed": 0.18, "throughput": 0.20, "function": 0.15,
               "selfdev": 0.17, "agent": 0.15, "creative": 0.15}


def measure_axes(m: dict) -> dict:
    """6대 축 점수(0~100) + 근거. 실패해도 예외를 올리지 않는다(회차 중단 0건)."""
    ax: dict[str, dict] = {}

    # ① 속도 — 최근 실제 호출 중앙 지연 + 2초 안에 온 비율(병렬 레이싱 적중률)
    med = int(m["speed"].get("median_ms") or 0)
    quick = 0
    try:
        import factory_engines as FE
        log = FE._load(FE.LOG_FILE, {"items": []})
        rows = [x for x in (log.get("items") or []) if isinstance(x, dict) and x.get("ok")
                and str(x.get("stage") or "gen") != "probe"][:40]
        if rows:
            quick = sum(1 for x in rows if int(x.get("ms") or 99999) <= 2000) / len(rows)
    except Exception:                                     # noqa: BLE001
        pass
    if not med:
        sc = 0
    else:
        sc = 100 if med < 1500 else 90 if med < 3000 else 75 if med < 6000 else 55 if med < 10000 else 30
    ax["speed"] = {"score": int(round(sc * 0.7 + quick * 100 * 0.3)), "median_ms": med,
                   "fast_ratio": round(quick, 3),
                   "why": f"중앙 {med}ms · 2초 내 응답 {quick:.0%}"}

    # ② 처리능력 — 하루 유효 생산 + 엔진 성공률 + 동시성
    #   2026-12-29 산식 보정(대표 승인 #75519):
    #     (a) 분모 200(12-14 설계 목표) → 실제 하루 생산 상한(runs-status.overall.daily_target → fields.daily_total → 24)
    #     (b) 자정~06시 실행은 today.produced 가 하루를 대표하지 못한다 → 직전 완료일 리포트 totals.produced.
    #         어떤 날짜의 생산량을 썼는지 produced_date·produced_value·daily_target 으로 upgrade-log 에 남긴다.
    try:
        rs = load("runs-status.json", {}) or {}
        produced_today = int(num((rs.get("today") or {}).get("produced")))
        done = int(num((rs.get("today") or {}).get("done")))
    except Exception:                                     # noqa: BLE001
        rs, produced_today, done = {}, 0, 0
    daily_target = int(num((rs.get("overall") or {}).get("daily_target"))
                       or num((rs.get("fields") or {}).get("daily_total")) or DEFAULT_DAILY_TARGET)
    if daily_target <= 0:
        daily_target = DEFAULT_DAILY_TARGET
    _now = now()
    produced_date = _now.date().isoformat()
    produced = produced_today
    produced_source = "runs-status.json today.produced"
    if _now.hour < EARLY_HOURS:
        y_date = (_now - timedelta(days=1)).date().isoformat()
        y_rep = load(os.path.join("daily-reports", y_date + ".json"), {}) or {}
        y_prod = (y_rep.get("totals") or {}).get("produced")
        if y_prod is not None and int(num(y_prod, -1)) >= 0:
            produced = int(num(y_prod))
            produced_date = y_date
            produced_source = f"daily-reports/{y_date}.json totals.produced"
        else:
            produced_source = "runs-status.json today.produced (직전 완료일 리포트 없음 폴백)"
    rate = min(1.0, float(m["engines"].get("rate_window") or m["engines"].get("rate") or 0))
    vol = min(1.0, produced / float(daily_target)) if produced > 0 else 0.0
    # ── 2026-12-15 추가: **병렬 실측·안정성 실측**을 점수 근거로 넣는다 ─────────────────
    #   전에는 처리능력 = 생산량 + 엔진 성공률뿐이었다. 그래서 코드를 병렬화해도 점수가 오르지 않았다.
    #   지금은 실제 벤치 결과(data/parallel-bench.json)와 안정성 테스트(data/engine-resilience.json)가
    #   있을 때만 그 자리를 배정한다(근거가 없으면 기존 배점 그대로 — 점수를 지어내지 않는다).
    bench = load("parallel-bench.json", {}) or {}
    resil = load("engine-resilience.json", {}) or {}
    speedup = float(bench.get("speedup") or 0)
    bench_leaks = int(num(bench.get("leaks")))
    r_live = int(num((resil.get("live") or {}).get("leaks")))
    r_fault = int(num((resil.get("fault") or {}).get("leaks")))
    has_bench = bool(bench.get("at")) and float(bench.get("n") or 0) > 0
    has_resil = bool(resil.get("at"))
    if not has_bench and has_resil:
        # 안정성 테스트의 6병렬이 이미 '순차 예상 vs 벽시계'를 쟀다 — 있으면 그 값을 쓴다(중복 호출 0건)
        speedup = float(((resil.get("live") or {}).get("parallel") or {}).get("speedup") or 0)
        bench_leaks = int(num((resil.get("live") or {}).get("parallel") or {}).get("leaks"))
        has_bench = speedup > 0
    par_pt = 15.0 * min(1.0, speedup / 2.5) if has_bench else 0.0
    stab_pt = 10.0 if (has_resil and r_live == 0 and r_fault == 0) else 0.0
    if has_bench or has_resil:
        # 근거가 있을 때: 생산 40 + 성공률 35 + 병렬 15 + 안정성 10 = 100
        sc2 = vol * 40 + rate * 35 + par_pt + stab_pt
    else:
        # 근거가 아직 없을 때: 기존 배점 그대로(비교 가능성 유지)
        sc2 = vol * 55 + rate * 45
    _eng = m.get("engines") or {}
    _acc_active = float(_eng.get("rate") or 0)
    _acc_all = float(_eng.get("rate_all") if _eng.get("rate_all") is not None else _acc_active)
    _ret_n = len(_eng.get("retired_keys") or [])
    _acc_txt = (f" 누적 평균: 가동 {_eng.get('active', _eng.get('used'))}종 {_acc_active:.0%}"
                + (f" · 전체 {_eng.get('used')}종(영구 격리 {_ret_n}종 포함) {_acc_all:.0%}" if _ret_n else ""))
    ax["throughput"] = {"score": int(round(sc2)), "produced": produced, "produced_value": produced,
                        "produced_date": produced_date, "produced_today": produced_today,
                        "produced_source": produced_source, "daily_target": daily_target,
                        "vol": round(vol, 4), "done": done,
                        "engine_rate": round(rate, 3),
                        "engine_rate_active": round(_acc_active, 3),
                        "engine_rate_all": round(_acc_all, 3),
                        "retired_engines": _eng.get("retired_keys") or [],
                        "window": f"{_eng.get('window_ok')}/{_eng.get('window_n')}",
                        "parallel_speedup": speedup if has_bench else None,
                        "resilience": ({"live_leaks": r_live, "fault_leaks": r_fault,
                                        "at": resil.get("at")} if has_resil else None),
                        "why": (f"{produced_date} 생산 {produced}건/하루 상한 {daily_target}건(오늘 {produced_today}건) · 완료 {done}건 · 지금 엔진 성공률 {rate:.0%}"
                                f"(최근 {_eng.get('window_n')}회 {_eng.get('window_ok')}성공 ·{_acc_txt})"
                                + (f" · 병렬 단축 x{speedup}(10/6 테스트 누락 {bench_leaks})" if has_bench else "")
                                + (f" · 안정성 누락 live {r_live}/fault {r_fault}" if has_resil else ""))}

    # ③ 기능 — 라이브 가동 + 핵심 모듈 존재(도구·연동·UI)
    feats = ["scripts/card_completion.py", "scripts/creative_director.py",
             "scripts/collision_audit.py", "scripts/three_gate.py", "scripts/quality100.py",
             "faith-lite.js", "pwa-install.js"]
    have = sum(1 for f in feats if os.path.exists(os.path.join(ROOT, f)))
    up, total = m["live"].get("up") or 0, m["live"].get("total") or 0
    uptime = (up / total) if total else 0
    ax["function"] = {"score": int(round(have / len(feats) * 45 + uptime * 55)), "modules": f"{have}/{len(feats)}",
                      "live": f"{up}/{total}", "why": f"핵심 모듈 {have}/{len(feats)} · 라이브 {up}/{total}"}

    # ④ 자아발전 — 보류 0 · 재생성 최소 · 같은 오류 반복 0건
    hold = int(m["quality"].get("hold") or 0)
    regen = int(m["quality"].get("retry") or 0)
    repeated = 0
    try:
        st = load("engine-stats.json", {}) or {}
        errs = [str(v.get("last_error") or "")[:40] for v in st.values()
                if isinstance(v, dict) and v.get("last_error")]
        repeated = max(0, len(errs) - len(set(errs)))
    except Exception:                                     # noqa: BLE001
        pass
    sc4 = 100 - min(45, hold * 3) - min(30, regen * 6) - min(25, repeated * 5)
    ax["selfdev"] = {"score": max(0, sc4), "hold": hold, "regen": regen, "repeated_errors": repeated,
                     "why": f"보류 {hold} · 재생성 {regen} · 반복 오류 {repeated}"}

    # ⑤ 에이전트 — 자율 복구·검증 루프가 **실제로 돌았는가**(2026-12-15 기능 보강 후 재설계)
    #   2026-12-15 이전: 재시도 루프가 코드에 없었으므로(재생성 대기 카드를 아무도 다시 만들지 않음)
    #     재시도 0건 → 60+10+15+15 구조에서 항상 90점이었다.
    #   지금은 scripts/agent_loop.py 가 회차마다 80~99점 카드를 다시 만들고 재채점한다.
    #   점수는 **그 루프의 실제 흔적**으로만 준다 — 흔적이 없으면 점수도 없다(기준 완화 없음).
    tg = load("three-gate.json", {}) or {}
    al = load("agent-loop.json", {}) or {}
    alc = al.get("counts") or {}
    rr = m.get("repair") or {}
    attempted = int(num(alc.get("attempted")))
    promoted = int(num(alc.get("promoted")))
    al_open = int(num(alc.get("still_open")))
    sec_blocked = int(num((tg.get("counts") or {}).get("security_blocked")))
    open_issues = int(num(rr.get("open"))) + al_open
    # ① 루프가 최근 24시간 안에 돌았는가(배선·스케줄 근거)
    ran_recent = False
    try:
        at = datetime.fromisoformat(str(al.get("updated_at") or ""))
        ran_recent = (datetime.now(at.tzinfo) - at).total_seconds() <= 86400
    except Exception:                                     # noqa: BLE001
        ran_recent = False
    rows_al = [a for a in (al.get("attempts") or []) if isinstance(a, dict)]
    # ② 시도한 건은 **재채점 결과**를 남겼는가(보완 → 재채점 → 게이트 재검증)
    rescored = sum(1 for a in rows_al if a.get("did") and a.get("after") is not None)
    loop_evidence = rescored == len([a for a in rows_al if a.get("did")])
    # ③ 세 축 점수(55 + 20 + 10 + 10 + 5 = 100)
    sc5 = 55
    if ran_recent:
        sc5 += 20                                         # 루프 배선·실행 흔적
    if loop_evidence and (rescored or int(num(alc.get("picked"))) == 0):
        sc5 += 10                                         # 재채점 없는 '보완'은 인정하지 않는다
    if not open_issues:
        sc5 += 10
    if not sec_blocked:
        sc5 += 5
    ax["agent"] = {"score": min(100, sc5), "loop_recent": ran_recent, "attempted": attempted,
                   "rescored": rescored, "promoted": promoted, "security_blocked": sec_blocked,
                   "open_issues": open_issues,
                   "why": (f"자기복구 루프 {'작동' if ran_recent else '흔적 없음'} · 보완 {attempted}건"
                           f"· 재채점 {rescored}건 · 승격 {promoted}건 · 미해결 {open_issues} · 보안차단 {sec_blocked}")}

    # ⑥ 창작 수준 — 창작물 100점 게이트 통과율
    try:
        import creative_director as CD
        items = (load("pending-publish.json", {}) or {}).get("items") or []
        marks = []
        for it in items:
            if not isinstance(it, dict) or str(it.get("status") or "") in ("종결", "폐기", "중복"):
                continue
            dom = CD.domain_of(it)
            if not dom:
                continue
            marks.append(CD.score(CD.creative_core(str(it.get("body") or "")), dom)["score"])
        passed = sum(1 for x in marks if x >= CD.CREATIVE_PASS)
        ratio = (passed / len(marks)) if marks else 0
        ax["creative"] = {"score": int(round(ratio * 100)) if marks else 0,
                          "cards": len(marks), "passed": passed, "line": CD.CREATIVE_PASS,
                          "why": f"창작 카드 {passed}/{len(marks)} 통과(기준 {CD.CREATIVE_PASS}점)"}
    except Exception as exc:                              # noqa: BLE001
        ax["creative"] = {"score": 0, "why": "측정 실패: " + type(exc).__name__}
    return ax


def axis_total(ax: dict) -> int:
    num_ = den_ = 0.0
    for k, w in AXIS_WEIGHT.items():
        if k in ax:
            num_ += float(ax[k].get("score") or 0) * w
            den_ += w
    return int(round(num_ / den_)) if den_ else 0


def axis_candidates(ax: dict) -> list:
    """축별 개선 후보 — 점수가 낮은 축부터, 실제로 할 수 있는 문장으로."""
    out = []
    low = sorted(((v.get("score") or 0, k) for k, v in ax.items()))[:3]
    for sc, k in low:
        if sc >= 90:
            continue
        if k == "speed":
            out.append(f"속도 {sc}점 — 빠른 엔진 비중·헤지 지연(1.4s)·쿨다운을 조정한다(근거: {ax[k].get('why')})")
        elif k == "throughput":
            out.append(f"처리능력 {sc}점 — 성공률 낮은 엔진 강등·라운드로빈·회차당 카드 수를 조정한다(근거: {ax[k].get('why')})")
        elif k == "function":
            out.append(f"기능 {sc}점 — 끊긴 연동·죽은 링크를 먼저 고친다(근거: {ax[k].get('why')})")
        elif k == "selfdev":
            out.append(f"자아발전 {sc}점 — 보류·재생성 사유를 생성 규칙에 반영해 같은 사유가 반복되지 않게 한다(근거: {ax[k].get('why')})")
        elif k == "agent":
            out.append(f"에이전트 {sc}점 — 미해결 수리·보안 차단 건을 자동 재시도 큐로 돌린다(근거: {ax[k].get('why')})")
        elif k == "creative":
            out.append(f"창작 {sc}점 — 창작 1회 리라이팅을 켜고 연출 지시(구도·감정선)를 생성 단계에 넣는다(근거: {ax[k].get('why')})")
    return out


def score_of(m: dict) -> int:
    q = min(100, m["quality"]["score"] or 0)
    e = int(min(1, m["engines"]["rate"]) * 100)
    s = 100 if m["speed"]["median_ms"] and m["speed"]["median_ms"] < 4000 else \
        (85 if m["speed"]["median_ms"] and m["speed"]["median_ms"] < 8000 else 70)
    l = int((m["live"]["up"] / m["live"]["total"] * 100) if m["live"]["total"] else 0)
    return int(round(q * 0.45 + e * 0.25 + s * 0.15 + l * 0.15))


def candidates(m: dict) -> list:
    out = []
    if m["quality"]["score"] < 90:
        out.append("품질 " + str(m["quality"]["score"]) + "점 — 100점 미달분의 재생성 상한·프롬프트를 다음 업그레이드에서 손본다")
    if m["speed"]["median_ms"] > 5000:
        out.append("엔진 중앙 응답 " + str(m["speed"]["median_ms"]) + "ms — 초고속 엔진을 1순위로 올린다")
    if m["engines"]["rate"] < 0.7:
        out.append("엔진 성공률 " + f"{m['engines']['rate']:.0%}" + " — 실패 엔진 교체·재시도 순서 조정")
    if m["engines"]["rate"] < 0.7:
        out.append("창작 리라이팅이 막히면 경량 폴백·창작 사슬(CREATIVE_CHAIN) 순서를 확인한다")
    if m["quality"]["hold"] > 10:
        out.append("보류 " + str(m["quality"]["hold"]) + "건 — 같은 사유가 반복되면 생성 규칙을 먼저 고친다")
    if not m["repair"]["ok"]:
        out.append("수리실 미해결 " + str(m["repair"]["open"]) + "건 — 원인부터 확인")
    if m["seo"]["offers"] and m["seo"]["sitemap"] and m["seo"]["offers"] < m["seo"]["sitemap"] * 0.3:
        out.append("상품 페이지 대비 Offer 태그가 적다 — 구매전환 규칙을 상품 페이지 전체로 넓힌다")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--if-due", action="store_true", default=True)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--summary", default="")
    args = ap.parse_args()

    log = load(LOG_FILE, {}) or {}
    days = log.get("days") or []
    today = now().date().isoformat()

    if not args.force and any(d.get("date") == today for d in days):
        print(json.dumps({"ok": True, "skipped": "오늘 이미 실행", "date": today}, ensure_ascii=False))
        return 0

    # ── 자가학습(2026-12-15) — 실제 지연·성공·반려 사유로 엔진 순위·프롬프트 규칙을 먼저 튜닝한다.
    #   측정 전에 돌려, 이번 기록이 '튜닝이 반영된 상태'를 보여 주게 한다. 실패해도 회차는 계속.
    learned: list[dict] = []
    try:
        import factory_engines as _FE
        _sl = _FE.self_learn()
        learned = _sl.get("actions") or []
        actions_learn = learned
        try:
            _FE.save_retry_stats()                        # 지수 백오프 성적을 파일로 남긴다(축 근거)
        except Exception:                                 # noqa: BLE001
            pass
    except Exception as _exc:                             # noqa: BLE001
        actions_learn = [{"kind": "자가학습", "what": "생략 — " + type(_exc).__name__}]
    m = measure()
    actions: list[dict] = list(actions_learn)
    integ = integrity_fix(actions)
    tuned = tune_engines(m, actions)
    # 6대 축 — 매일 점수화하고, 점수가 낮은 축에서 실제 개선 후보를 뽑는다(2026-12-15 대표 지시).
    axes = measure_axes(m)
    score = axis_total(axes) or score_of(m)
    for a in axis_candidates(axes):
        actions.append({"kind": "축 후보", "what": a})
    prev = days[-1]["score"] if days else None

    # ── 실측 근거 요약(2026-12-15) — 점수의 근거를 회차 기록에 같이 남긴다(나중에 캐물을 때 바로 보임) ──
    _bench = load("parallel-bench.json", {}) or {}
    _resil = load("engine-resilience.json", {}) or {}
    _retry = (load("retry-stats.json", {}) or {}).get("totals") or {}
    _dc = load("supercompute.json", {}) or {}
    evidence = {
        "parallel_bench": {"n": _bench.get("n"), "speedup": _bench.get("speedup"),
                           "serial_ms": (_bench.get("serial") or {}).get("wall_ms"),
                           "parallel_ms": (_bench.get("parallel") or {}).get("wall_ms"),
                           "leaks": _bench.get("leaks"), "at": _bench.get("at")} if _bench else {},
        "resilience": {k: {"at": v.get("at"), "done": (v.get("sequential") or {}).get("done"),
                            "seq_n": (v.get("sequential") or {}).get("n"),
                            "par_done": (v.get("parallel") or {}).get("done"),
                            "par_n": (v.get("parallel") or {}).get("n"),
                            "leaks": v.get("leaks"), "injected": v.get("injected"),
                            "profile": v.get("profile"),
                            "retries": (v.get("retry") or {}).get("attempts"),
                            "recovered": (v.get("retry") or {}).get("recovered")}
                       for k, v in (("fault", _resil.get("fault")), ("live", _resil.get("live"))) if v},
        "resilience_at": _resil.get("at"), "resilience_ok": _resil.get("ok"),
        "resilience_leaks": _resil.get("leaks"),
        "retry": _retry,
        "ensemble": {"runs": len((_dc.get("history") or [])),
                     "last_mode": ((_dc.get("history") or [{}])[0] or {}).get("mode")},
    }

    entry = {
        "date": today, "at": iso(), "score": score, "prev": prev,
        "delta": (score - prev) if prev is not None else None,
        "actions": actions or [{"kind": "유지", "what": "고칠 것이 없었습니다 — 측정값만 기록"}],
        "metrics": {
            "quality": m["quality"], "speed": m["speed"], "engines": m["engines"],
            "live": m["live"], "seo": m["seo"], "repair": m["repair"],
            "progress": m["progress"], "run_id": (m["run"] or {}).get("id") or "",
            "integrity": integ, "tuned": tuned,
            "axes": axes, "axis_total": score,
            "evidence": evidence,
        },
        "next": candidates(m) + axis_candidates(axes),
        "axes": {k: {"score": v.get("score"), "why": v.get("why")} for k, v in axes.items()},
    }
    days = [d for d in days if d.get("date") != today]
    days.append(entry)
    days = days[-KEEP_DAYS:]
    save(LOG_FILE, {
        "schema": 1,
        "updated_at": iso(),
        "rule": "하루 1회 자동 실행 · 측정 → 자동 수리 → 자동 조정 → 기록 → 다음 후보. 돈·외부계정 변경 없음.",
        "today": today,
        "latest": entry,
        "days": days,
    })

    if args.summary:
        try:
            with open(args.summary, "a", encoding="utf-8") as f:
                f.write("\n### 하루 1회 자가 업그레이드\n")
                f.write(f"- 점수 {score} (이전 {prev if prev is not None else '—'})\n")
                for k, v in axes.items():
                    f.write(f"  · {AXIS_LABEL.get(k, k)} {v.get('score')}점 — {v.get('why')}\n")
                for a in entry["actions"]:
                    f.write(f"- {a['kind']} · {a['what']}\n")
        except Exception:
            pass

    print(json.dumps({"ok": True, "date": today, "score": score, "prev": prev,
                      "actions": len(entry["actions"]), "tuned": len(tuned)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"[daily_self_upgrade] 실패 — 회차는 계속합니다: {exc}")
        sys.exit(0)
