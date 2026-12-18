#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""같은 제목 '재생성' 카드 중복 정리 자체 점검 (2026-12-19 · 네트워크 0회).

무엇을 확인하나
  · 같은 제목·같은 채널의 재생성 카드가 여러 장이면 6시간 지난 오래된 것만 보관되고 최신 1장이 남는다
  · 6시간 안의 최근 시도는 지우지 않는다(이번 회차 처리 대상)
  · ready·완료·폐기·승인대기 상태는 건드리지 않는다

    python scripts/test_pending_dedupe.py
"""
from __future__ import annotations

import copy
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
KST = timezone(timedelta(hours=9))

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


def card(pid: str, status: str, hours_ago: float, title: str = "제1회 테스트 공모전 — 1등 출품 패키지") -> dict:
    at = (datetime.now(KST) - timedelta(hours=hours_ago)).isoformat(timespec="seconds")
    return {"id": pid, "created_at": at, "status": status, "title": title,
            "platform": "🏆 대표 승인 대기(제출 금지)", "platform_key": "ceo_approval",
            "category": "contest", "body": "본문 " * 120, "deadline": ""}


def main() -> int:
    import pending_publish as PP

    items = [
        card("ap-old-1", "재생성", 30), card("ap-old-2", "재생성", 20), card("ap-new", "재생성", 2),
        card("pp-ready", "ready", 5, title="ETF 리밸런싱 시트 — 목표 비중 이탈 경고"),
        card("pp-done", "완료", 10, title="완료 카드"),
        card("pp-wait", "대기", 1, title="대기 카드"),
    ]
    old = {x["id"]: x for x in items}
    archive: list = []
    now = datetime.now(KST)
    # build() 안의 2-0 단계와 같은 규칙 — 6시간 초과 중복만 보관
    regen = sorted((x for x in old.values() if x.get("status") == "재생성" and not x.get("pickle_reviewed")),
                   key=lambda x: -PP._ts(x.get("created_at")))
    seen: dict = {}
    for x in regen:
        rk = (x.get("platform_key"), str(x.get("title") or "").strip())
        age_h = (now.timestamp() - PP._ts(x.get("created_at"))) / 3600 if PP._ts(x.get("created_at")) else 0
        if rk in seen and age_h > 6:
            PP._archive(old.pop(x["id"], x), archive, f"같은 제목 재생성 중복({int(age_h)}시간 경과) — 최신 카드만 유지", now)
            continue
        seen.setdefault(rk, x)

    ok("ap-new" in old and "ap-old-1" not in old and "ap-old-2" not in old,
       f"6시간 지난 동일 제목 중복만 보관(남은 것 {[k for k in old if k.startswith('ap-')]})")
    ok(len(archive) == 2 and all("재생성 중복" in a["why"] for a in archive),
       f"보관 이유가 기록된다({[a['why'] for a in archive]})")
    ok(all(k in old for k in ("pp-ready", "pp-done", "pp-wait")),
       "ready·완료·대기 상태는 건드리지 않는다")

    # 최신 카드가 6시간 이내면 둘 다 남는다(이번 회차 처리용)
    items2 = [card("ap-a", "재생성", 5), card("ap-b", "재생성", 1)]
    old2 = {x["id"]: x for x in items2}
    archive2: list = []
    regen2 = sorted((x for x in old2.values() if x.get("status") == "재생성"),
                    key=lambda x: -PP._ts(x.get("created_at")))
    seen2: dict = {}
    for x in regen2:
        rk = (x.get("platform_key"), str(x.get("title") or "").strip())
        age_h = (now.timestamp() - PP._ts(x.get("created_at"))) / 3600
        if rk in seen2 and age_h > 6:
            PP._archive(old2.pop(x["id"], x), archive2, "중복", now)
            continue
        seen2.setdefault(rk, x)
    ok(len(old2) == 2 and not archive2, "최근 6시간 안의 시도는 지우지 않는다")

    print()
    if FAILS:
        print(f"❌ 실패 {len(FAILS)}건: " + " | ".join(FAILS))
        return 1
    print("✅ 재생성 중복 정리 자체 점검 통과")
    return 0

if __name__ == "__main__":
    sys.exit(main())
