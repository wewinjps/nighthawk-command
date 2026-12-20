#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""파이프 상태 지표 — '멈췄는지'를 한 파일에서 바로 보이게 한다.

왜 필요한가(2026-12-15 대표 지적)
  회차는 48회 돌고 품질 게이트도 97%였는데, 실제로 외부에 올라간 양은 거의 늘지 않았고
  `data/results-ledger.json` 은 06:47 이후 갱신이 멈춰 있었다. 그런데도 화면·보고에는
  '정상 가동'으로 보였다. 숫자가 도는 것과 물건이 나가는 것은 다르므로,
  **발행 파이프가 실제로 돌았는지**를 시간(신선도)으로 재서 한 파일에 남긴다.

쓰는 곳
  · data/pipeline-health.json  → 관제판·1시간 감시(check.sh)·보고가 읽는다
  · python3 scripts/pipeline_health.py                 # 파일 갱신
  · python3 scripts/pipeline_health.py --summary 파일   # GitHub Step Summary 에도 한 줄 요약

규칙
  · 네트워크 요청 0건(0원·빠름) — 저장소 안의 기록만 읽는다.
  · 키·토큰 값은 읽지도 쓰지도 않는다(채널 '준비 여부'만 publish_adapters 의 판정을 쓴다).
  · 임계값(thresholds)을 파일에 함께 남겨, 감시 쪽이 숫자를 하드코딩하지 않게 한다.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "pipeline-health.json")
KST = timezone(timedelta(hours=9))

# 외부 발행 파이프가 '살아 있다'고 볼 신선도 기준(분)
FRESH = {
    "results_ledger": 90,      # 회차마다(약 10분) 갱신돼야 한다
    "publish_adapters": 90,
    "external_publish": 90,
    "live_published": 90,
}
# 가동 중인 채널이 이 시각(KST)을 넘기고도 오늘 0건이면 경보
ZERO_AFTER_HOUR = 12


def now() -> datetime:
    return datetime.now(KST)


def load(name: str, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


def _dt(value) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return d.astimezone(KST)
    except Exception:                                     # noqa: BLE001
        return None


def _age_min(value) -> int | None:
    d = _dt(value)
    if not d:
        return None
    return max(0, int((now() - d).total_seconds() // 60))


def _file_health(name: str, rel: str, field: str, limit_min: int) -> dict:
    doc = load(name, {})
    stamp = doc.get(field) if isinstance(doc, dict) else ""
    age = _age_min(stamp)
    row = {"path": rel, "field": field, "updated_at": stamp or "", "age_min": age,
           "stale_after_min": limit_min,
           "stale": (age is None or age > limit_min)}
    return row


def channel_report() -> dict:
    """채널별 준비 여부·오늘 발행량·마지막 성공/실패 — 전부 저장소 기록에서만."""
    try:
        import publish_adapters as PA                        # noqa: E402
        adapters = PA.status().get("adapters", [])
    except Exception:                                        # noqa: BLE001
        adapters = []
    log = load("external-publish.json", {}) or {}
    days = log.get("days") or {}
    today = now().strftime("%Y-%m-%d")
    sent_today = days.get(today) or {}
    # 실제 발행량의 기준 장부는 platform_rate_guard 다(SNS·유튜브까지 같은 곳에 기록된다).
    guard = load("platform-rate-guard.json", {}) or {}
    guard_today = ((guard.get("days") or {}).get(today) or {})
    items = [i for i in (log.get("items") or []) if isinstance(i, dict)]
    out = {}
    for a in adapters:
        key = a.get("key", "")
        mine = [i for i in items if i.get("channel") == key]
        last_ok = next((i for i in mine if i.get("ok")), None)
        last_any = mine[0] if mine else None
        try:
            import platform_rate_guard as G                  # noqa: E402
            cap = G.cap(key).get("daily") if key in G.CAPS else None
        except Exception:                                    # noqa: BLE001
            cap = None
        g = guard_today.get(key) or {}
        out[key] = {
            "ready": bool(a.get("ready")),
            "auto": bool(a.get("auto")),
            "state": a.get("state", ""),
            "cap": cap,
            "sent_today": int(g.get("count", sent_today.get(key, 0)) or 0),
            "last_ok_at": (last_ok or {}).get("at", ""),
            "last_ok_url": (last_ok or {}).get("url", ""),
            "last_try_at": (last_any or {}).get("at", ""),
            "last_error": "" if (last_any or {}).get("ok") else ((last_any or {}).get("error") or "")[:160],
            # 2026-12-20: RSS 자동수입형(DEV.to)은 '차례 대기 중(note)'라 실패가 아니다 — 경보 제외에 쓴다.
            "last_note": str((last_any or {}).get("note") or "")[:160],
        }
    return out


def build() -> dict:
    files = {
        "results_ledger": _file_health("results-ledger.json", "data/results-ledger.json", "updated_at",
                                       FRESH["results_ledger"]),
        "publish_adapters": _file_health("publish-adapters.json", "data/publish-adapters.json", "updated_at",
                                         FRESH["publish_adapters"]),
        "external_publish": _file_health("external-publish.json", "data/external-publish.json", "updated_at",
                                         FRESH["external_publish"]),
        "live_published": _file_health("live-published.json", "data/live-published.json", "updated_at",
                                       FRESH["live_published"]),
    }
    ledger = load("results-ledger.json", {}) or {}
    files["results_ledger"].update({
        "today_count": int(ledger.get("today_count") or 0),
        "today": ledger.get("today", ""),
        "recent_count": int(ledger.get("recent_count") or 0),
        "by_platform": ledger.get("by_platform") or {},
    })
    adapters = load("publish-adapters.json", {}) or {}
    files["publish_adapters"].update({"ready": adapters.get("ready"), "count": adapters.get("count")})

    chans = channel_report()
    sent_total = sum(c.get("sent_today", 0) for c in chans.values())
    # '자동 업로드가 되는 발행 채널'만 감시 대상 — 우리 사이트·피드·메일 확인은 발행 채널이 아니다.
    ready = [k for k, c in chans.items() if c["ready"] and c.get("auto")]
    alerts = []

    for key in ("results_ledger", "publish_adapters", "external_publish"):
        f = files[key]
        if f["stale"]:
            alerts.append({"key": f"{key}_stale", "level": "high",
                           "why": (f"'{f['path']}' 의 {f['field']} 가 "
                                   f"{f['age_min'] if f['age_min'] is not None else '값 없음'}분 전 — "
                                   f"기준 {f['stale_after_min']}분 초과(자동 갱신이 멈춤)"),
                           "path": f["path"], "field": f["field"], "updated_at": f["updated_at"]})

    if now().hour >= ZERO_AFTER_HOUR:
        zero = [k for k in ready if chans[k].get("sent_today", 0) == 0]
        # '준비(ready) + 자동 업로드' 인데 오늘 한 건도 못 나간 채널 = 파이프가 붙었는데 안 도는 상태
        #   단, RSS 자동수입 대기형(DEV.to)은 우리가 보내는 게 아니라 상대가 가져가는 구조라
        #   '대기 중' 메모가 붙어 있는 오늘의 시도는 경보하지 않는다(2026-12-20).
        pending_rss = (lambda k: str(chans[k].get("last_note") or "").startswith("RSS 자동수입 대기")
                       and str(chans[k].get("last_try_at") or "").startswith(now().strftime("%Y-%m-%d")))
        real = [k for k in zero if chans[k].get("cap") and not pending_rss(k)]     # 하루 상한이 있는 실제 발행 채널만
        if real:
            alerts.append({"key": "ready_but_zero_today", "level": "high",
                           "why": f"키가 연결된 채널인데 오늘 0건: {', '.join(real)} — "
                                  f"secrets·env 도달·품질 게이트 확인",
                           "channels": real, "path": "data/external-publish.json",
                           "field": f"days.{now().strftime('%Y-%m-%d')}"})
    if sent_total == 0 and now().hour >= ZERO_AFTER_HOUR:
        alerts.append({"key": "no_external_send_today", "level": "high",
                       "why": "오늘 외부 채널 실제 발행 0건", "path": "data/external-publish.json",
                       "field": f"days.{now().strftime('%Y-%m-%d')}"})

    for k, c in chans.items():
        if c["ready"] and c.get("auto") and c["last_error"] and c["last_try_at"].startswith(now().strftime("%Y-%m-%d")):
            alerts.append({"key": f"{k}_last_error", "level": "medium",
                           "why": f"{k} 마지막 시도 실패: {c['last_error']}",
                           "path": "data/external-publish.json", "field": "items[0].error"})

    # 🏆 공모전 승인 대기 큐 (2026-12-16 #43292) — 완성본이 늘면 1시간 감시가 피클을 깨운다.
    #    값은 data/dawn-contests-board.json 하나만 본다(보드는 dawn_contests.py --json 이 쓴다).
    contest = {"available": False, "awaiting": 0, "queue": 0, "items": [], "focus": None}
    try:
        board = load("dawn-contests-board.json", {}) or {}
        q = board.get("approval_queue") or []
        contest = {
            "available": bool(board),
            "awaiting": int((board.get("counts") or {}).get("awaiting_approval") or 0),
            "queue": len(q),
            "ids": [x.get("id") for x in q if isinstance(x, dict)],
            "items": [{"id": x.get("id"), "title": x.get("title"), "status": x.get("status"),
                       "assigned_to": x.get("assigned_to"), "d_day": x.get("d_day"),
                       "packet": x.get("packet"), "next_action": x.get("next_action")}
                      for x in q[:12] if isinstance(x, dict)],
            "focus": (board.get("focus") or {}).get("contest_only"),
            "banner": (board.get("focus") or {}).get("banner", ""),
            "updated_at": board.get("updated_at") or board.get("generated_at") or "",
            "path": "data/dawn-contests-board.json",
        }
        if not q and contest["focus"]:
            alerts.append({"key": "contest_queue_empty", "level": "medium",
                           "why": "공모전 집중 모드인데 대표 확인 대기 큐가 0건 — 제작·검수 파이프 확인",
                           "path": "data/dawn-contests-board.json", "field": "approval_queue"})
    except Exception as exc:                                   # noqa: BLE001 - 보드가 없어도 헬스는 돈다
        contest["error"] = f"{type(exc).__name__}: {exc}"[:120]

    doc = {
        "schema": 1,
        "updated_at": now().isoformat(timespec="seconds"),
        "today": now().strftime("%Y-%m-%d"),
        "ok": not alerts,
        "alert_count": len(alerts),
        "alerts": alerts,
        "thresholds": FRESH,
        "zero_alert_after_hour_kst": ZERO_AFTER_HOUR,
        "external": {"ready_channels": ready, "ready_count": len(ready),
                     "total_channels": len(chans), "sent_today_total": sent_total},
        "channels": chans,
        "contests": contest,
        "files": files,
        "note": ("외부 발행 파이프 신선도 지표. alerts 가 비어 있지 않으면 파이프가 멈췄거나 "
                 "연결됐는데 안 도는 채널이 있다는 뜻이다. 1시간 감시는 이 파일의 alerts 를 본다."),
    }
    os.makedirs(DATA, exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, OUT)
    return doc


def summary_line(doc: dict) -> str:
    e = doc["external"]
    return (f"🩺 파이프 상태 — 외부 발행 {e['sent_today_total']}건(준비 {e['ready_count']}/{e['total_channels']}) · "
            f"원장 {doc['files']['results_ledger'].get('today_count', 0)}건 · "
            f"경보 {doc['alert_count']}건" + ("" if doc["ok"] else " · " + "; ".join(a["why"] for a in doc["alerts"][:3])))


def main() -> int:
    ap = argparse.ArgumentParser(description="외부 발행 파이프 신선도 지표")
    ap.add_argument("--summary", default="", help="이 경로(GITHUB_STEP_SUMMARY)에 한 줄 요약 추가")
    a = ap.parse_args()
    doc = build()
    line = summary_line(doc)
    print(line)
    if a.summary:
        try:
            with open(a.summary, "a", encoding="utf-8") as f:
                f.write(f"\n### {line}\n")
                for al in doc["alerts"]:
                    f.write(f"- [{al['level']}] {al['key']}: {al['why']}\n")
        except Exception as exc:                          # noqa: BLE001
            print(f"[health] 요약 기록 실패(계속): {type(exc).__name__}: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
