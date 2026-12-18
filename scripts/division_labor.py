#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""4대 주체 업무 분담 검증기(Division of Labor) — '누가 무엇을 맡는가'를 한 장으로 만들고 검사한다.

2026-12-14 대표 지시
  \"그애들 일을 동종카테고리별로 나눠서 업무분담 시키고 그쪽분야로 실적이 최대한 잘 나오게하라.
   제재없도록 각사이트맞게 잘 분배하고 그외 추가적으로 개별섹터별로 업무를 추가하라\"

무엇을 하나
  ① data/division.json(업무 분담 원본) 을 읽어 **네 주체 × 카테고리 × 채널**을 한 장으로 만든다.
  ② 채널 소유권이 겹치지 않는지 검사한다 — platform_rate_guard.OWNER 와 division.json 의
     platforms 가 정확히 같아야 한다(두 곳이 어긋나면 그 채널에 두 주체가 올리게 된다).
  ③ 사이트별 상한이 대표가 정한 안전선(brief_limits)을 넘지 않는지 검사한다.
  ④ 오늘 실제 사용량(platform_rate_guard 장부)과 남은 여력을 붙여 data/division-of-labor.json 으로 쓴다.
     (대시보드 guard.js 가 이 파일을 읽어 '담당 주체' 칸과 분담 카드를 그린다)

원칙
  · 숫자를 지어내지 않는다 — 상한은 코드(CAPS), 사용량은 장부(platform-rate-guard.json)에서만.
  · 검사 실패는 조용히 넘기지 않는다 — --validate 는 위반이 있으면 종료코드 1(preflight 가 잡는다).

사용
    python3 scripts/division_labor.py --status     # 주체별 분담·상한 표
    python3 scripts/division_labor.py --json       # data/division-of-labor.json 갱신
    python3 scripts/division_labor.py --validate   # 위반 검사(위반 시 exit 1)
    python3 scripts/division_labor.py --owner blogger   # 이 채널 담당 주체
    python3 scripts/division_labor.py --export-captain ../captain-ai/division.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
DIV = os.path.join(DATA, "division.json")
OUT = os.path.join(DATA, "division-of-labor.json")
KST = timezone(timedelta(hours=9))
CHAIN_KEYS = ["content", "store", "contest", "affiliate", "youtube", "sns", "funding"]


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def _save(path, obj) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _guard():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import platform_rate_guard as G
    return G


def validate(div: dict, G) -> list[dict]:
    """분담표의 구멍을 찾는다. 돌려주는 위반이 0건이어야 preflight 가 통과한다."""
    bad: list[dict] = []
    actors = [a for a in (div.get("actors") or []) if isinstance(a, dict)]
    keys = [str(a.get("key") or "") for a in actors]
    known = {k for k in (G.OWNER or {})}

    # 1) 주체 키
    for k in keys:
        if k not in G.OWNER_NAME:
            bad.append({"rule": "actor_key", "why": f"알 수 없는 주체 키 '{k}'"})
    if len(set(keys)) != len(keys):
        bad.append({"rule": "actor_dup", "why": "주체 키가 중복되었습니다"})

    # 2) 채널 소유권 — 겹침 0, 빠짐 0, 코드와 일치
    listed: dict[str, str] = {}
    for a in actors:
        for p in (a.get("platforms") or []):
            p = str(p)
            if p in listed:
                bad.append({"rule": "platform_dup", "why": f"'{p}' 채널을 {listed[p]}와 {a.get('key')}가 같이 맡음"})
            listed[p] = str(a.get("key"))
    for p, owner in (G.OWNER or {}).items():
        if p not in listed:
            bad.append({"rule": "platform_missing", "why": f"'{p}' 채널 담당이 분담표에 없음(코드 담당 {owner})"})
        elif listed[p] != owner:
            bad.append({"rule": "platform_owner_mismatch",
                        "why": f"'{p}' 담당이 분담표({listed[p]})와 코드({owner})에서 다름"})
    for p in listed:
        if p not in known:
            bad.append({"rule": "platform_unknown", "why": f"'{p}' 채널이 안전 한도표(CAPS)에 없음"})

    # 3) 사이트별 상한이 대표 안전선을 넘지 않는가
    for key, lim in (div.get("brief_limits") or {}).items():
        cap = (G.CAPS or {}).get(key)
        if not cap:
            bad.append({"rule": "limit_unknown", "why": f"안전선에 적힌 '{key}' 채널이 한도표에 없음"})
            continue
        want = lim.get("daily")
        have = cap.get("daily")
        if want is not None and have is not None and int(have) > int(want):
            bad.append({"rule": "limit_exceeded", "why": f"{key} 하루 상한 {have} > 안전선 {want}"})
        gwant = lim.get("gap_min")
        ghave = cap.get("gap_min") or 0
        if gwant is not None and int(ghave) < int(gwant):
            bad.append({"rule": "gap_too_short", "why": f"{key} 간격 {ghave}분 < 안전선 {gwant}분"})
        if lim.get("daily_per_channel") and cap.get("daily") is not None and int(cap["daily"]) > int(lim["daily_per_channel"]):
            bad.append({"rule": "limit_channel", "why": f"{key} 채널당 상한 {cap['daily']} > 안전선 {lim['daily_per_channel']}"})

    # 4) 24시간 연쇄 7분야 담당
    chain = div.get("chain_sectors") or {}
    for k in CHAIN_KEYS:
        if k not in chain:
            bad.append({"rule": "chain_missing", "why": f"연쇄 분야 '{k}' 담당이 없음"})
        elif str(chain[k]) not in keys:
            bad.append({"rule": "chain_owner", "why": f"연쇄 분야 '{k}' 담당 '{chain[k]}' 이 주체 목록에 없음"})

    # 5) 주체별 최소 구성 — 카테고리·지표가 비면 '실적 최대화'가 안 된다
    for a in actors:
        if len(a.get("sectors") or []) < 3:
            bad.append({"rule": "sectors_thin", "why": f"{a.get('key')} 카테고리가 {len(a.get('sectors') or [])}개(3개 이상 필요)"})
        for s in (a.get("sectors") or []):
            if not s.get("kpi"):
                bad.append({"rule": "kpi_missing", "why": f"{a.get('key')}/{s.get('key')} 에 실적 기준(kpi)이 없음"})

    # 6) 신규 섹터 업무
    subs = [s for s in (div.get("subsectors") or []) if isinstance(s, dict)]
    if len(subs) < 5:
        bad.append({"rule": "subsectors_thin", "why": f"추가 섹터 업무가 {len(subs)}개(5개 이상 필요)"})
    seen = set()
    for s in subs:
        if s.get("key") in seen:
            bad.append({"rule": "subsector_dup", "why": f"추가 섹터 키 중복 '{s.get('key')}'"})
        seen.add(s.get("key"))
        if str(s.get("owner")) not in keys:
            bad.append({"rule": "subsector_owner", "why": f"추가 섹터 '{s.get('key')}' 담당 '{s.get('owner')}' 이 주체 목록에 없음"})
        if not s.get("kpi"):
            bad.append({"rule": "subsector_kpi", "why": f"추가 섹터 '{s.get('key')}' 에 실적 기준(kpi)이 없음"})

    # 7) 유튜브 4채널 성격 분리
    personas = div.get("youtube_personas") or {}
    for key in ("youtube", "youtube_happytree_music", "youtube_elysian", "youtube_maeum"):
        if key not in personas:
            bad.append({"rule": "persona_missing", "why": f"유튜브 채널 '{key}' 성격이 정해지지 않음"})

    # 7-b) 하루 40건 예산 — 분야는 정확히 4개, 각 10건, 합계 40건(2026-12-16 대표 지시)
    try:
        import field_budget as FBmod
        want_keys = set(FBmod.FIELDS)
        if set(keys) != want_keys:
            bad.append({"rule": "field_set",
                        "why": f"분업 주체가 4분야({sorted(want_keys)})와 다름 — 현재 {sorted(keys)}"})
        total = 0
        for a in actors:
            daily = a.get("daily")
            if daily is None:
                bad.append({"rule": "field_daily_missing", "why": f"{a.get('key')} 하루 목표가 없음"})
            elif int(daily) != int(FBmod.DAILY_PER_FIELD):
                bad.append({"rule": "field_daily",
                            "why": f"{a.get('key')} 하루 목표 {daily} != {FBmod.DAILY_PER_FIELD}"})
            else:
                total += int(daily)
        if total != int(FBmod.FIELDS_TOTAL):
            bad.append({"rule": "field_total", "why": f"분야 합계 {total} != {FBmod.FIELDS_TOTAL}(40)"})
    except Exception as exc:                                   # noqa: BLE001
        bad.append({"rule": "field_budget", "why": f"예산 모듈 확인 실패: {type(exc).__name__}: {exc}"})

    # 8) 5개 화면 구분 — 캡틴(상용) · 나이트(잠금) · 새벽엔진(무인) · 믿음①(관리) · 믿음②(앱 내장 경량)
    surfaces = {str(s.get("key")): s for s in (div.get("surfaces") or []) if isinstance(s, dict)}
    for key in ("captain", "night", "dawn", "faith_engine", "faith_lite"):
        if key not in surfaces:
            bad.append({"rule": "surface_missing", "why": f"화면 구분 '{key}' 이(가) 없음"})
    fl = surfaces.get("faith_lite") or {}
    if fl and fl.get("kind") and ("에이전트 루프 없음" not in str(fl.get("kind"))):
        bad.append({"rule": "faith_lite_kind", "why": "믿음②(앱 내장)는 에이전트 루프 없는 경량·고속으로 명시해야 함"})
    if surfaces.get("night") and ("관리자 PIN" not in json.dumps(surfaces.get("night"), ensure_ascii=False) and "관리자 코드" not in json.dumps(surfaces.get("night"), ensure_ascii=False)):
        bad.append({"rule": "night_lock", "why": "나이트 잠금 공간은 관리자 코드(해시 검증) 표기가 있어야 함"})
    return bad


def build(div: dict, G, now: datetime | None = None) -> dict:
    now = now or datetime.now(KST)
    day = now.strftime("%Y-%m-%d")
    ledger = G.load_ledger()
    try:
        import field_budget as FBmod
        budget = FBmod.summary(now)
        field_used = FBmod.load_day(day)
    except Exception:                                        # noqa: BLE001
        FBmod, budget, field_used = None, {}, {}
    rows = []
    for a in (div.get("actors") or []):
        key = str(a.get("key"))
        plats = []
        daily_total, used_total = 0, 0
        for p in (a.get("platforms") or []):
            c = G.cap(p)
            u = G.usage(ledger, p, day)
            verdict = G.check(p, d=ledger)
            plats.append({
                "key": c["key"], "label": c["label"], "daily": c["daily"], "gap_min": c.get("gap_min") or 0,
                "exec": (G.EXEC or {}).get(c["key"], ""), "used": u["count"], "remain": verdict.get("remain"),
                "blocked": "" if verdict.get("ok") else verdict.get("reason", ""),
                "why": c.get("why", ""),
            })
            if c["daily"] is not None:
                daily_total += int(c["daily"])
                used_total += int(u["count"])
        rows.append({
            "key": key, "name": a.get("name"), "emoji": a.get("emoji"),
            "system": a.get("system"), "role": a.get("role"), "lane": a.get("lane"),
            "daily_target": int(a.get("daily") or 0),
            "produced_today": int((((field_used.get("fields") or {}).get(key) or {}).get("used")) or 0),
            "sectors": [{"key": s.get("key"), "name": s.get("name"), "do": s.get("do"),
                         "kpi": s.get("kpi"), "cadence": s.get("cadence")} for s in (a.get("sectors") or [])],
            "platforms": plats,
            "capacity": {"daily": daily_total, "used": used_total, "remain": max(0, daily_total - used_total)},
            "prompt": a.get("prompt"),
        })

    chain = div.get("chain_sectors") or {}
    owner_name = dict(G.OWNER_NAME)
    subs = []
    for s in (div.get("subsectors") or []):
        o = str(s.get("owner") or "")
        subs.append({**{k: s.get(k) for k in ("key", "name", "do", "why", "cadence", "kpi", "started")},
                     "owner": o, "owner_name": owner_name.get(o, o), "owner_emoji": (G.OWNER_EMOJI or {}).get(o, "")})

    violations = validate(div, G)
    doc = {
        "schema": 1,
        "updated_at": now.isoformat(timespec="seconds"),
        "day": day,
        "title": div.get("title"),
        "principles": div.get("principles") or [],
        "surfaces": div.get("surfaces") or [],
        "owners": {k: {"name": v, "emoji": (G.OWNER_EMOJI or {}).get(k, "")} for k, v in owner_name.items()},
        "actors": rows,
        "chain_sectors": [{"key": k, "owner": str(chain.get(k) or ""),
                           "owner_name": owner_name.get(str(chain.get(k) or ""), "")} for k in CHAIN_KEYS],
        "subsectors": subs,
        "youtube_personas": div.get("youtube_personas") or {},
        "brief_limits": div.get("brief_limits") or {},
        "checks": {"ok": not violations, "violations": violations,
                   "rule": ("4분야 대빵·믿음·나이트호크·새벽엔진(캡틴 상용화 제외) · 채널 소유권 겹침 0 · "
                            "하루 10건×4=40건 · 안전 상한 초과 0 · 연쇄 7분야 담당 누락 0")},
        "field_budget": budget,
        "totals": {"actors": len(rows), "platforms": len(G.OWNER or {}),
                   "daily_target": sum(r["daily_target"] for r in rows),
                   "produced_today": sum(r["produced_today"] for r in rows),
                   "daily_capacity": sum(r["capacity"]["daily"] for r in rows),
                   "used_today": sum(r["capacity"]["used"] for r in rows),
                   "subsectors": len(subs)},
        "note": ("이 파일은 data/division.json + scripts/platform_rate_guard.py 에서만 만든다(손으로 고치지 않는다). "
                 "채널 소유권이 겹치면 check(actor=...) 가 발행을 막고, preflight 가 이 검사를 매 회차 돌린다."),
    }
    return doc


def status_text(doc: dict) -> str:
    tot = doc.get("totals") or {}
    lines = [f"👥 4종 분야별 전담 — {doc.get('day')} · 채널 {tot.get('platforms')}곳 · "
             f"하루 목표 {tot.get('daily_target', 40)}건"
             f"(오늘 생산 {tot.get('produced_today', 0)}건) · 채널 상한 합계 {tot.get('daily_capacity')}건"]
    for a in doc.get("actors") or []:
        caps = " · ".join(f"{p['label']} {p['used']}/{p['daily'] if p['daily'] is not None else '공고별'}"
                          for p in a["platforms"][:5])
        lines.append(f"  {a['emoji']} {a['name']} — {a['role']}  "
                     f"(오늘 생산 {a.get('produced_today', 0)}/{a.get('daily_target', 0)} · "
                     f"채널 발행 {a['capacity']['used']})")
        for s in a["sectors"]:
            lines.append(f"      · {s['name']}")
        lines.append(f"      채널: {caps}{' …' if len(a['platforms']) > 5 else ''}")
    for s in doc.get("subsectors") or []:
        lines.append(f"  ＋ {s['owner_emoji']} {s['owner_name']} — {s['name']} ({s['cadence']})")
    chk = doc.get("checks") or {}
    lines.append(("  ✅ 검사 통과 — 채널 중복 0 · 상한 초과 0" if chk.get("ok")
                  else f"  ⛔ 검사 위반 {len(chk.get('violations') or [])}건"))
    for v in (chk.get("violations") or [])[:8]:
        lines.append(f"      - [{v['rule']}] {v['why']}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="4대 주체 업무 분담 검증·생성")
    ap.add_argument("--json", action="store_true", help="data/division-of-labor.json 갱신")
    ap.add_argument("--status", action="store_true", help="분담·상한 표")
    ap.add_argument("--validate", action="store_true", help="위반 검사(위반 시 exit 1)")
    ap.add_argument("--owner", default="", help="채널 키로 담당 주체 조회")
    ap.add_argument("--export-captain", default="", help="captain-ai 쪽 분담표 복사 경로")
    a = ap.parse_args()
    G = _guard()
    div = _load(DIV, {}) or {}
    if not div.get("actors"):
        print(f"[division] {DIV} 를 읽지 못했습니다")
        return 2
    if a.owner:
        k = G.norm_key(a.owner)
        print(json.dumps({"channel": k, "owner": (G.OWNER or {}).get(k, ""),
                          "owner_name": (G.OWNER_NAME or {}).get((G.OWNER or {}).get(k, ""), ""),
                          "exec": (G.EXEC or {}).get(k, ""),
                          "daily": G.cap(k).get("daily"), "gap_min": G.cap(k).get("gap_min")},
                         ensure_ascii=False, indent=1))
        return 0
    if a.export_captain:
        cap_div = {
            "schema": 1, "updated_at": datetime.now(KST).isoformat(timespec="seconds"),
            "note": "nighthawk-command/scripts/division_labor.py --export-captain 으로 만들어진 사본. 원본은 nighthawk-command/data/division.json.",
            "actors": div.get("actors"), "chain_sectors": div.get("chain_sectors"),
            "youtube_personas": div.get("youtube_personas"), "subsectors": div.get("subsectors"),
            "brief_limits": div.get("brief_limits"), "principles": div.get("principles"),
        }
        _save(a.export_captain, cap_div)
        print(f"[division] captain-ai 분담표 복사 → {a.export_captain}")
        return 0
    doc = build(div, G)
    if a.json or not (a.status or a.validate):
        _save(OUT, doc)
    if a.validate:
        v = doc["checks"]["violations"]
        print(json.dumps({"ok": not v, "violations": v}, ensure_ascii=False, indent=1))
        return 0 if not v else 1
    print(status_text(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
