#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🛠️ 수리공간(Repair Room) — 보안·상태·진단·수리를 3단계로 나눠 한 파일에 남긴다.

2026-12-14 대표 지시
  \"수리가능공간 보안/상태/진단/수리 — 1차적 시스템이 직접, 2차적 그 안 관리AI가, 3차적 피클이\"
  → 1차에서 되는 것은 사람 손 없이 고친다. 1차로 안 되면 내부 관리 AI(캡틴·믿음)가 원인을 진단해
    우회안·패치안을 낸다. 그것으로도 안 되는 것(외부 인증·권한·코드 버그)만 피클에게 올린다.

1차 (시스템 직접) — 사람 없이 지금 고칠 수 있는 것
  · 깨진 JSON 복구(격리 → git HEAD 판본으로 되돌리기)
  · 플랫폼 한도 장부 중복 합치기(dedupe) — 같은 글을 두 번 세면 상한이 일찍 막힌다
  · 분담표·실적 원장·한도판 다시 만들기
  · 보안 스캔(실명·개인정보·금칙어) + 공개 URL HTTP 상태 확인
2차 (내부 관리 AI) — 1차로 안 끝난 것을 원인별로 진단하고 우회안을 낸다
  · 규칙 표에 있는 알려진 원인은 즉시 조치안을 붙인다(누가·무엇을·어디서)
3차 (피클) — 외부 인증·결제·권한·코드 버그만 blocked-for-pickle/복구 요청 큐로 올린다
  · 이 파일은 큐를 새로 만들지 않고, 이미 있는 큐(blocked-for-pickle.json)와 합쳐 보여 준다

원칙
  · 확인한 기록만 쓴다(지어내지 않는다). 고친 것과 못 고친 것을 구분해 남긴다.
  · 이 스크립트는 회차를 실패시키지 않는다 — 기록만 남긴다.
사용
    python3 scripts/repair_room.py            # 점검·1차 수리 → data/repair-room.json
    python3 scripts/repair_room.py --status   # 사람이 읽는 요약
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "repair-room.json")
QUAR = os.path.join(DATA, "repair-quarantine")
KST = timezone(timedelta(hours=9))

URLS = [
    ("새벽엔진 대시보드", "https://wewinjps.github.io/nighthawk-command/"),
    ("캡틴 AI 앱", "https://wewinjps.github.io/captain-ai/"),
    ("실적 원장", "https://wewinjps.github.io/nighthawk-command/data/performance.json"),
    ("분담표", "https://wewinjps.github.io/nighthawk-command/data/division-of-labor.json"),
]
# 개인정보 — 모든 기록에서 0건이어야 하는 것(연락처·계좌·주소)
PII = ["010-9101-3262", "349-0206-1524", "7000-1858-7209", "위즈덤 501", "서대구로8길"]
# 실명 — 내부 기록에는 남을 수 있지만 '공개 산출물'에는 0건(가명 김하늘·창작자로 바꾼다)
NAME = "장평세"
PUBLIC_FILES = ("live-published.json", "social-crosspost.json", "social-publish.json", "deals.html")
BAN = ["deepseek", "qwen", "glm-4", "kimi", "moonshot"]

# 2차(내부 AI) 진단 표 — 확인된 원인 → 조치안
RULES = [
    ("json", "JSON 파일이 깨짐", "git HEAD 판본으로 되돌리고, 다시 만드는 스크립트(division_labor·performance_ledger)를 돌린다", "1차에서 자동 복구 시도"),
    ("http", "공개 URL 이 200 이 아님", "GitHub Pages 배포 로그 확인 → 1~2분 뒤 재요청. 계속 실패면 index.html·파일 경로 확인", "1차 재확인까지 실패"),
    ("preflight", "정적 검증 실패", "preflight_check.py --summary 로 실패 항목(문법·import·스키마·보안)을 좁혀 해당 스크립트만 고친다", "코드 수정 필요"),
    ("engine", "무료 AI 엔진 한도·장애", "429·5xx 면 다른 엔진으로 폴백(이미 자동). 반복되면 키·모델 순서 조정", "1차 폴백으로 해결되는 경우가 대부분"),
    ("guard", "플랫폼 한도·중복 위반", "장부를 dedupe 하고 상한을 넘긴 채널은 다음 날로 미룬다", "1차 자동"),
    ("auth", "외부 로그인·인증·권한 필요", "피클이 세션·캡차·2차 인증을 직접 처리해야 한다(사람 손 필요)", "3차로 올림"),
    ("quality", "품질 미달(80점 미만)", "주제·문체를 바꿔 재생성. 같은 주제로 3회 실패면 주제를 교체", "2차 재생성"),
    ("storage", "저장소·파일 권한·푸시 실패", "git pull --rebase 후 재시도. 권한(PAT·App) 문제면 피클이 확인", "3차로 올림"),
    ("security", "실명·개인정보·금칙어가 기록에 섞임", "공개 산출물이면 그 항목을 폐기하고 가명(김하늘·창작자)으로 바꿔 다시 만든다", "1차 폐기·재생성"),
]


def now() -> datetime:
    return datetime.now(KST)


def _load(p, d=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return d


def _save(p, obj) -> None:
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, p)


# ── 1차: 시스템 직접 ───────────────────────────────────────────────
def check_json() -> tuple[list[dict], list[dict]]:
    """모든 data/*.json 이 읽히는지. 깨진 파일은 격리하고 git HEAD 판본으로 되돌린다."""
    bad, fixed = [], []
    for p in sorted(glob.glob(os.path.join(DATA, "*.json"))):
        name = os.path.basename(p)
        if name.startswith("repair-room") or name.startswith("platform-guard"):
            pass
        try:
            with open(p, encoding="utf-8") as f:
                json.load(f)
            continue
        except Exception as exc:                             # noqa: BLE001
            bad.append({"id": f"json:{name}", "why": f"{type(exc).__name__}: {exc}"[:160]})
        # 1차 복구: 격리 → git HEAD 판본
        try:
            os.makedirs(QUAR, exist_ok=True)
            shutil.copy2(p, os.path.join(QUAR, f"{name}.{now().strftime('%Y%m%d%H%M%S')}.bak"))
            head = subprocess.run(["git", "-C", ROOT, "show", f"HEAD:data/{name}"],
                                  capture_output=True, text=True, timeout=20)
            if head.returncode == 0 and head.stdout.strip():
                json.loads(head.stdout)                      # 유효한지 확인
                with open(p, "w", encoding="utf-8") as f:
                    f.write(head.stdout)
                fixed.append({"id": f"json:{name}", "how": "git HEAD 판본으로 복구", "ok": True})
            else:
                fixed.append({"id": f"json:{name}", "how": "HEAD 판본 없음 — 이번 회차는 건너뜀", "ok": False})
        except Exception as exc:                             # noqa: BLE001
            fixed.append({"id": f"json:{name}", "how": f"복구 실패: {type(exc).__name__}", "ok": False})
    return bad, fixed


def check_http(timeout: float = 8.0) -> list[dict]:
    out = []
    for label, url in URLS:
        try:
            req = urllib.request.Request(url, method="GET", headers={"User-Agent": "repair-room/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 - 공개 페이지만
                code = int(getattr(r, "status", 200) or 200)
        except Exception as exc:                             # noqa: BLE001
            code = int(getattr(exc, "code", 0) or 0)
        out.append({"id": f"http:{url}", "label": label, "url": url, "code": code,
                    "ok": 200 <= code < 400})
    return out


def check_security() -> list[dict]:
    """공개 산출물·최근 기록에 실명·개인정보·금칙어가 섞였는지(0건이어야 한다)."""
    hits = []
    targets = ["live-published.json", "auto-content.json", "platform-rate-guard.json", "social-crosspost.json"]
    for name in targets:
        p = os.path.join(DATA, name)
        try:
            txt = open(p, encoding="utf-8").read()
        except Exception:                                    # noqa: BLE001
            continue
        for w in PII:
            if w in txt:
                hits.append({"id": f"pii:{name}:{w}", "file": name, "kind": "개인정보", "sample": "***"})
        if name in PUBLIC_FILES and NAME in txt:
            hits.append({"id": f"name:{name}", "file": name, "kind": "실명(공개 산출물)", "sample": "실명"})
        low = txt.lower()
        for w in BAN:
            if w in low:
                hits.append({"id": f"ban:{name}:{w}", "file": name, "kind": "금칙(중국계 모델)", "sample": w})
    return hits


def check_guard() -> dict:
    """플랫폼 한도 장부 — 중복 합치기(1차 수리) 후 남은 위반만 남긴다."""
    result = {"checked": 0, "deduped": 0, "over": []}
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import platform_rate_guard as G
        d0 = G.load_ledger()
        result["deduped"] = int((G.dedupe_day() or {}).get("count") or 0)
        st = G.state()
        for row in st.get("platforms") or []:
            result["checked"] += 1
            used, cap = int(row.get("used") or 0), row.get("daily")
            # 상한에 '도달'은 정상 운영이다 — 상한을 넘겨 나간 경우만 문제로 본다
            if cap is not None and used > int(cap):
                result["over"].append({"id": f"guard:{row['key']}", "label": row.get("label"),
                                       "owner": row.get("owner_name"), "why": row.get("blocked")})
    except Exception as exc:                                 # noqa: BLE001
        result["error"] = f"{type(exc).__name__}: {exc}"[:120]
    return result


def check_division() -> dict:
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import division_labor as DL
        G = DL._guard()
        div = DL._load(DL.DIV, {}) or {}
        bad = DL.validate(div, G) if div.get("actors") else [{"rule": "missing", "why": "분담표 없음"}]
        DL._save(DL.OUT, DL.build(div, G)) if div.get("actors") else None
        return {"ok": not bad, "violations": bad[:6]}
    except Exception as exc:                                 # noqa: BLE001
        return {"ok": False, "violations": [{"rule": "error", "why": f"{type(exc).__name__}: {exc}"[:120]}]}


def check_ledger() -> dict:
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import performance_ledger as PL
        doc = PL.build(write=True)
        return {"ok": True, "total": (doc.get("total") or {}).get("total"),
                "baseline": (doc.get("baseline") or {}).get("total")}
    except Exception as exc:                                 # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:120]}


def tier2_diagnose(issues: list[dict]) -> list[dict]:
    """1차로 남은 문제를 원인별로 진단하고 우회안을 붙인다(내부 관리 AI 자리)."""
    out = []
    for it in issues:
        kind = str(it.get("kind") or "")
        rule = next((r for r in RULES if r[0] == kind), None)
        out.append({
            "id": it.get("id"), "kind": kind, "why": it.get("why") or it.get("error") or "",
            "diagnosis": (rule[1] if rule else "알려진 원인 표에 없음 — 로그를 더 봐야 함"),
            "plan": (rule[2] if rule else "이번 회차 기록을 남기고 다음 회차에 같은 증상이 반복되는지 본다"),
            "state": (rule[3] if rule else "확인 필요"),
            "by": "내부 관리 AI(캡틴 AI · 믿음 AI) · 규칙 기반 진단",
        })
    return out


def tier3_queue(tier2: list[dict], blocked: dict) -> list[dict]:
    """외부 인증·권한·코드 버그만 피클에게 올린다. 이미 있는 큐도 함께 보여 준다."""
    out = []
    for x in (blocked.get("items") or [])[:20]:
        out.append({"id": str(x.get("id") or x.get("title") or "")[:80], "title": x.get("title") or "",
                    "why": x.get("why") or x.get("needs") or "외부 로그인·인증 필요",
                    "source": "blocked-for-pickle", "at": x.get("at") or ""})
    for d in tier2:
        k = str(d.get("kind") or "")
        if k in ("auth", "storage") or "권한" in str(d.get("why")) or "인증" in str(d.get("why")):
            out.append({"id": d.get("id"), "title": d.get("id"), "why": d.get("why"),
                        "source": "2차 진단 결과", "at": now().isoformat(timespec="seconds")})
    return out


def build(write: bool = True) -> dict:
    bad_json, fixed_json = check_json()
    http = check_http()
    sec = check_security()
    guard = check_guard()
    div = check_division()
    led = check_ledger()
    pre = _load(os.path.join(DATA, "preflight.json"), {}) or {}
    eng = _load(os.path.join(DATA, "engine-health.json"), {}) or {}
    blocked = _load(os.path.join(DATA, "blocked-for-pickle.json"), {}) or {}

    issues: list[dict] = []
    for b in bad_json:
        if not any(f.get("id") == b["id"] and f.get("ok") for f in fixed_json):
            issues.append({**b, "kind": "json"})
    for h in http:
        if not h["ok"]:
            issues.append({"id": h["id"], "kind": "http", "why": f"{h['label']} HTTP {h['code'] or '—'}"})
    for s in sec:
        issues.append({"id": s["id"], "kind": "security", "why": f"{s['kind']} 의심 '{s['sample']}' · {s['file']}"})
    for o in guard.get("over") or []:
        issues.append({"id": o["id"], "kind": "guard", "why": f"{o.get('label')} — {o.get('why')}"})
    for v in (div.get("violations") or []):
        issues.append({"id": f"division:{v.get('rule')}", "kind": "preflight", "why": v.get("why")})
    if pre and not pre.get("ok", True):
        for f in (pre.get("fails") or [])[:6]:
            issues.append({"id": f"preflight:{f.get('check')}", "kind": "preflight",
                           "why": str(f.get("note") or f.get("check") or "")[:160]})
    for k in ("errors", "fail"):
        if isinstance(eng, dict) and eng.get(k):
            issues.append({"id": f"engine:{k}", "kind": "engine", "why": str(eng.get(k))[:160]})

    tier2 = tier2_diagnose(issues)
    tier3 = tier3_queue(tier2, blocked)

    checks = {
        "json": {"ok": not bad_json or all(f.get("ok") for f in fixed_json), "bad": len(bad_json), "fixed": len([f for f in fixed_json if f.get("ok")])},
        "http": {"ok": all(h["ok"] for h in http), "urls": http},
        "security": {"ok": not sec, "hits": sec},
        "guard": guard,
        "division": div,
        "ledger": led,
        "preflight": {"ok": bool(pre.get("ok", True)), "at": pre.get("generated_at") or pre.get("at") or ""},
    }
    healthy = all([checks["json"]["ok"], checks["http"]["ok"], checks["security"]["ok"],
                   bool(guard.get("error") is None), bool(div.get("ok")), bool(led.get("ok"))])
    doc = {
        "schema": 1,
        "updated_at": now().isoformat(timespec="seconds"),
        "health": {"ok": healthy, "open_issues": len(issues)},
        "checks": checks,
        "tiers": {
            "t1": {"label": "1차 — 시스템 직접(자동)", "fixed": fixed_json, "open": len(tier2),
                   "rule": "깨진 JSON 복구 · 한도 장부 dedupe · 분담표·실적 원장 재생성 · 보안/HTTP 점검"},
            "t2": {"label": "2차 — 내부 관리 AI(캡틴 AI · 믿음 AI)", "items": tier2, "open": len(tier2),
                   "rule": "1차로 남은 문제의 원인 진단과 우회안·패치안. 같은 증상 3회면 주제·경로를 바꾼다"},
            "t3": {"label": "3차 — 피클(최종 관리자)", "queue": tier3, "open": len(tier3),
                   "rule": "외부 인증·결제·권한·코드 버그만 올린다. 이력과 상태를 함께 본다"},
        },
        "security": {"rule": "실명·개인정보·금칙어 0건이어야 발행. 걸리면 그 산출물은 폐기",
                     "scanned": 4, "hits": len(sec)},
        "note": "1차에서 되는 것은 사람 손 없이 고친다. 1차로 안 되면 내부 관리 AI가 진단·우회안을 내고, 그것으로도 안 되는 것만 피클에게 올린다.",
    }
    if write:
        _save(OUT, doc)
    return doc


def status_text(doc: dict) -> str:
    c = doc.get("checks") or {}
    t = doc.get("tiers") or {}
    lines = [f"🛠️ 수리공간 — {'정상' if (doc.get('health') or {}).get('ok') else '문제 있음'} · 열린 항목 {(doc.get('health') or {}).get('open_issues', 0)}건",
             f"  1차(시스템): JSON 복구 {len((t.get('t1') or {}).get('fixed') or [])}건 · 남은 {(t.get('t1') or {}).get('open', 0)}건",
             f"  2차(관리AI): 진단·우회안 {len((t.get('t2') or {}).get('items') or [])}건",
             f"  3차(피클): 대기 {len((t.get('t3') or {}).get('queue') or [])}건"]
    for u in (c.get("http") or {}).get("urls") or []:
        lines.append(f"   {'✅' if u['ok'] else '⛔'} {u['label']} HTTP {u['code'] or '—'}")
    for h in (c.get("security") or {}).get("hits") or []:
        lines.append(f"   ⛔ {h['kind']} '{h['sample']}' · {h['file']}")
    for i in (t.get("t2") or {}).get("items") or []:
        lines.append(f"   · [{i['kind']}] {i['diagnosis']} → {i['plan']}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="수리공간 — 보안·상태·진단·수리 1·2·3차")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    doc = build(write=True)
    print(status_text(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
