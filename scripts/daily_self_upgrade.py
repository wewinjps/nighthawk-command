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
    eng_used = [e for e in engines if e["total"] > 0]
    eng_rate = (sum(e["rate"] for e in eng_used) / len(eng_used)) if eng_used else 0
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
        "engines": {"rate": round(eng_rate, 3), "used": len(eng_used), "total": len(engines)},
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
        if e["total"] < 6 or e["rate"] >= 0.4:
            continue
        out.append({"key": e["key"], "rate": round(e["rate"], 2), "ok": e["ok"], "fail": e["fail"],
                    "why": e["last_error"] or "빈 응답·지연"})
    if out:
        actions.append({"kind": "권고",
                        "what": str(len(out)) + "개 엔진 성공률 40% 미만 — 순위 조정 후보로 기록(자동 강등은 회차 auto_tune 이 판단)"})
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

    m = measure()
    actions: list[dict] = []
    integ = integrity_fix(actions)
    tuned = tune_engines(m, actions)
    score = score_of(m)
    prev = days[-1]["score"] if days else None

    entry = {
        "date": today, "at": iso(), "score": score, "prev": prev,
        "delta": (score - prev) if prev is not None else None,
        "actions": actions or [{"kind": "유지", "what": "고칠 것이 없었습니다 — 측정값만 기록"}],
        "metrics": {
            "quality": m["quality"], "speed": m["speed"], "engines": m["engines"],
            "live": m["live"], "seo": m["seo"], "repair": m["repair"],
            "progress": m["progress"], "run_id": (m["run"] or {}).get("id") or "",
            "integrity": integ, "tuned": tuned,
        },
        "next": candidates(m),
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
