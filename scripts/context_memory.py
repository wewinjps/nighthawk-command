#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나이트호크 성과·중복 맥락 기억(Smart Context Memory) — 지난 회차를 '학습 데이터'로 쓴다.

무엇을 기억하나
  ① 이미 실제로 발행된 제목·주제(live-published.json) — 같은 것을 또 만들지 않는다.
  ② 분야별 성과(발행 수·HTTP 검증 통과 수) — 잘 되는 분야에 가중치를 준다.
  ③ 실패 원인(runs-status·selfheal 원장) — 같은 원인이 반복되면 먼저 보이게 한다.
  ④ TOP50 테마별 성과 — top50.ideas() 가 이 가중치를 읽어 순서를 바꾼다.

쓰는 곳
  · track_runner — 트랙 결과를 '새 주제 우선'으로 정렬(라이브 발행이 중복을 피한다)
  · finalize — 회차 끝에 이 파일을 갱신(status.memory)
  · top50.ideas — 테마 가중치로 아이디어 순서를 조정

원칙: 기억은 **확인된 사실만** 담는다(발행 URL·검증 코드·실패 사유). 추정 점수를 만들지 않는다.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
MEM_PATH = os.path.join(DATA, "context-memory.json")
KST = timezone(timedelta(hours=9))

STOP = {"the", "and", "for", "of", "to", "in", "a", "an", "with", "your", "you", "how", "why",
        "that", "this", "from", "on", "is", "are", "it", "be", "by", "at", "as", "or",
        "무료", "방법", "정리", "가이드", "체크리스트", "완성", "패키지", "카드", "오늘"}


def _now() -> datetime:
    return datetime.now(KST)


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                    # noqa: BLE001
        return default


def tokens(text: str) -> list[str]:
    """제목 → 비교용 토큰(한글·영문·숫자, 2자 이상, 불용어 제외)."""
    raw = re.findall(r"[A-Za-z가-힣0-9]{2,}", str(text or "").lower())
    return [t for t in raw if t not in STOP]


def key_of(title: str) -> str:
    return "".join(tokens(title))[:160]


def overlap(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / max(1, min(len(a), len(b)))


# ── 기억 본체 ────────────────────────────────────────────────────────────────
def load(path: str = MEM_PATH) -> dict:
    doc = _load(path, {})
    if not isinstance(doc, dict):
        doc = {}
    doc.setdefault("schema", 1)
    doc.setdefault("published", {"titles": [], "topics": {}, "by_type": {}, "verified": 0})
    doc.setdefault("sectors", {})
    doc.setdefault("failures", [])
    doc.setdefault("themes", {})
    doc.setdefault("runs", {})
    return doc


def _published_rows() -> list[dict]:
    """실제로 인터넷에 올라간 것만(초안 JSON 은 세지 않는다)."""
    rows = []
    live = _load(os.path.join(DATA, "live-published.json"), {})
    for it in (live.get("items") or []):
        if isinstance(it, dict) and it.get("title"):
            rows.append({"title": str(it["title"]), "type": str(it.get("type") or ""),
                         "url": it.get("url") or "", "at": it.get("at") or "",
                         "verified": str(it.get("verified") or "")})
    return rows


def _content_rows() -> list[dict]:
    doc = _load(os.path.join(DATA, "auto-content.json"), {})
    return [x for x in (doc.get("items") or []) if isinstance(x, dict)]


def _theme_of(title: str) -> str:
    try:
        import top50
        th = top50.topic_themes(title)
        return th[0] if th else "other"
    except Exception:                                    # noqa: BLE001
        return "other"


def build(mem: dict | None = None) -> dict:
    """지금 데이터로 기억을 다시 계산한다(쓰지는 않는다)."""
    mem = mem or {}
    pubs = _published_rows()
    items = _content_rows()
    runs = _load(os.path.join(DATA, "runs-status.json"), {})
    heal = _load(os.path.join(DATA, "selfheal.json"), {})

    titles = [p["title"] for p in pubs][-800:]
    topics: dict[str, int] = {}
    by_type: dict[str, int] = {}
    themes: dict[str, dict] = {}
    for p in pubs:
        for t in set(tokens(p["title"])):
            topics[t] = topics.get(t, 0) + 1
        by_type[p["type"] or "기타"] = by_type.get(p["type"] or "기타", 0) + 1
        th = _theme_of(p["title"])
        row = themes.setdefault(th, {"published": 0, "verified": 0, "weight": 1.0})
        row["published"] += 1
        if p["verified"].startswith("2"):
            row["verified"] += 1

    # 분야(카테고리)별 성과 — 실제 발행 중 검증 통과 비율로 가중치를 정한다(0.6~1.6).
    sectors: dict[str, dict] = {}
    cat_of = {str(x.get("title") or ""): str(x.get("category") or "") for x in items}
    for p in pubs:
        cat = cat_of.get(p["title"], "") or p["type"] or "기타"
        row = sectors.setdefault(cat, {"published": 0, "verified": 0, "weight": 1.0})
        row["published"] += 1
        if p["verified"].startswith("2"):
            row["verified"] += 1
    for row in sectors.values():
        n = max(1, row["published"])
        row["weight"] = round(min(1.6, max(0.6, 0.6 + 1.0 * row["verified"] / n)), 2)

    # 실패 원인 — selfheal 원장 + runs-status 트랙 오류를 원인 문자열로 묶는다.
    buckets: dict[str, dict] = {}
    for rec in (heal.get("items") or {}).values():
        if not isinstance(rec, dict):
            continue
        reason = re.sub(r"\d+", "N", str(rec.get("reason") or "원인 미기록"))[:60]
        b = buckets.setdefault(reason, {"reason": reason, "count": 0, "last_at": "",
                                        "tracks": [], "status": rec.get("status")})
        b["count"] += int(rec.get("count") or 1)
        b["last_at"] = max(b["last_at"], str(rec.get("last_at") or ""))
        tr = str(rec.get("track") or "")
        if tr and tr not in b["tracks"]:
            b["tracks"].append(tr)
    for t in (runs.get("tracks") or []):
        if t.get("error"):
            reason = re.sub(r"\d+", "N", str(t["error"]))[:60]
            b = buckets.setdefault(reason, {"reason": reason, "count": 0, "last_at": "",
                                            "tracks": [], "status": "track"})
            b["count"] += 1
            b["last_at"] = max(b["last_at"], str(runs.get("generated_at") or ""))

    # ── 생성 미달 사유(에이전트 자가 복구 루프 기억) — 2026-12-15 ─────────────────
    #   agent_loop 이 80~99점 카드를 다시 만들며 남긴 '왜 떨어졌는지'를 같은 실패 원장에 합친다.
    #   이렇게 해야 다음 생성이 같은 이유로 또 떨어지는 일을 줄인다(회피 목록·조언에 그대로 나온다).
    al = _load(os.path.join(DATA, "agent-loop.json"), {})
    for why, row in (al.get("avoid") or {}).items():
        reason = re.sub(r"\d+", "N", str(why))[:60]
        if not reason:
            continue
        b = buckets.setdefault(reason, {"reason": reason, "count": 0, "last_at": "",
                                        "tracks": [], "status": "agent-loop"})
        b["count"] += int((row or {}).get("count") or 1)
        b["last_at"] = max(b["last_at"], str((row or {}).get("last") or ""))
        if "agent-loop" not in b["tracks"]:
            b["tracks"].append("agent-loop")

    hist = [h for h in (runs.get("history") or []) if isinstance(h, dict)][-12:]
    mem.update({
        "schema": 1,
        "updated_at": _now().isoformat(timespec="seconds"),
        "published": {"titles": titles, "topics": topics, "by_type": by_type,
                      "verified": sum(1 for p in pubs if p["verified"].startswith("2")),
                      "total": len(pubs)},
        "sectors": sectors,
        "themes": themes,
        "failures": sorted(buckets.values(), key=lambda x: -x["count"])[:12],
        "runs": {
            "count": len(runs.get("history") or []),
            "avg_quality": round(sum(int(h.get("quality") or 0) for h in hist) / len(hist)) if hist else 0,
            "avg_success": round(sum(int(h.get("success_rate") or 0) for h in hist) / len(hist)) if hist else 0,
            "last": hist[-1] if hist else {},
        },
        "excludes": ["부동산", "국수", "국시집", "진주면사무소"],
        "note": "확인된 발행물·검증 코드·실패 원인만 담습니다(추정 점수 없음).",
    })
    return mem


def save(mem: dict, path: str = MEM_PATH) -> dict:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(mem, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    return mem


def update(path: str = MEM_PATH) -> dict:
    mem = build(load(path))
    return save(mem, path)


# ── 쓰는 쪽 API ──────────────────────────────────────────────────────────────
def published_sets(mem: dict | None = None) -> tuple[set, list]:
    mem = mem or load()
    titles = [str(t) for t in ((mem.get("published") or {}).get("titles") or [])]
    return {key_of(t) for t in titles}, [set(tokens(t)) for t in titles]


def seen(title: str, mem: dict | None = None, threshold: float = 0.72) -> bool:
    """이미 발행한 제목과 사실상 같은가(정확 일치 + 토큰 겹침 72%)."""
    keys, sets = published_sets(mem)
    k = key_of(title)
    if not k:
        return False
    if k in keys:
        return True
    mine = set(tokens(title))
    return any(overlap(mine, s) >= threshold for s in sets[-400:])


def freshness(item: dict, mem: dict | None = None) -> float:
    """1.0 = 새 주제, 0.0 = 이미 발행한 주제."""
    keys, sets = published_sets(mem)
    k = key_of(str(item.get("title") or ""))
    if k and k in keys:
        return 0.0
    mine = set(tokens(str(item.get("title") or "")))
    worst = max((overlap(mine, s) for s in sets[-400:]), default=0.0)
    return round(max(0.0, 1.0 - worst), 3)


def sector_weight(category: str, mem: dict | None = None) -> float:
    mem = mem or load()
    row = (mem.get("sectors") or {}).get(category) or {}
    return float(row.get("weight") or 1.0)


def theme_weight(theme: str, mem: dict | None = None) -> float:
    mem = mem or load()
    row = (mem.get("themes") or {}).get(theme) or {}
    n = max(1, int(row.get("published") or 0))
    return round(min(1.6, max(0.6, 0.6 + 1.0 * int(row.get("verified") or 0) / n)), 2)


def rank(items: list, mem: dict | None = None) -> list:
    """새 주제 먼저, 같은 신선도면 분야 가중치가 높은 것 먼저(안정 정렬)."""
    mem = mem or load()
    def key(it):
        try:
            return (freshness(it, mem), sector_weight(str(it.get("category") or ""), mem))
        except Exception:                                # noqa: BLE001
            return (0.5, 1.0)
    return sorted([x for x in items if isinstance(x, dict)], key=key, reverse=True)


def skip_published(items: list, mem: dict | None = None) -> tuple[list, list]:
    """이미 발행한 제목은 뒤로 보낸다(버리지 않는다 — 모자라면 그대로 쓴다)."""
    mem = mem or load()
    fresh, old = [], []
    for it in (items or []):
        (old if seen(str(it.get("title") or ""), mem) else fresh).append(it)
    return fresh, old


def avoid_block(mem: dict | None = None, limit: int = 4) -> str:
    """생성 프롬프트에 넣는 '이번엔 피할 것' 블록(2026-12-15).

    지난 회차에 이 카드들이 왜 떨어졌는지를 짧게 넣어, 같은 이유로 또 미달하는 일을 줄인다.
    기억이 없으면 빈 문자열을 돌려준다(지어내지 않는다).
    """
    mem = mem or load()
    rows = [f for f in (mem.get("failures") or []) if f.get("reason")][:max(1, limit)]
    if not rows:
        return ""
    lines = ["- " + str(f.get("reason")) for f in rows]
    return "[지난 회차에 떨어진 이유 — 이번엔 같은 실수를 반복하지 마라]\n" + "\n".join(lines) + "\n\n"


def advice(mem: dict | None = None) -> list[str]:
    mem = mem or load()
    pub = mem.get("published") or {}
    lines = [f"기억한 발행물 {pub.get('total', 0)}건(검증 통과 {pub.get('verified', 0)}건)"]
    sec = sorted((mem.get("sectors") or {}).items(), key=lambda kv: -float(kv[1].get("weight") or 1))
    if sec:
        lines.append("분야 가중치: " + ", ".join(f"{k} ×{v.get('weight')}" for k, v in sec[:5]))
    for f in (mem.get("failures") or [])[:3]:
        lines.append(f"반복 원인: {f.get('reason')} ×{f.get('count')}")
    return lines


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="나이트호크 성과·중복 맥락 기억")
    ap.add_argument("--update", action="store_true", help="지금 데이터로 기억을 다시 쓴다")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    m = update() if a.update else load()
    if a.json:
        print(json.dumps({k: m.get(k) for k in ("updated_at", "published", "sectors", "failures", "runs")},
                         ensure_ascii=False, indent=1)[:6000])
    else:
        print("\n".join(advice(m)))
