#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""대기열 재검증 — 발행 한도로 '대기' 중인 카드를 슈퍼컴 2단계로 다시 검수해 완성도를 올린다.

2026-12-13 대표 지시
  "그렇게 올린걸 대기탈시간에 똑똑한 두뇌셋팅해둔걸로 재차 검증2단계 더해서 문제점 걸러내고 상품화시켜"

왜 필요한가
  나이트호크는 회차마다 정해진 발행 수만 내보낸다. 한도를 넘은 카드는 `data/pending-publish.json`
  에 '대기'로 쌓이는데, 그 시간 동안 본문은 그대로다. 그 사이 값싼 초안이 그대로 공개되거나,
  구매자·전환 경로가 빠진 카드가 발행되는 일이 생긴다.

무엇을 하나 (카드 1건당)
  ① 1차 재검증 — 현실성·시장성: 실제 구매자·수요 근거·전환 경로·상품 적합성·과장/허구 제거
  ② 2차 재검증 — 판매 전환: 첫 3줄 후킹·혜택 3개·가격/CTA·제휴 고지·리틀리/스토어 링크·가독성
  ③ 통과분만 본문을 교체하고 상태를 `ready` 로 승격(나이트 발행 대기열의 최우선 후보).
     미달·엔진 없음·게이트 차단이면 본문을 건드리지 않고 `대기`로 둔다(거짓 승격 금지).

지키는 것
  · 0원 무료 엔진만 쓴다(factory_engines.supercompute — pool < 2면 아무 것도 바꾸지 않는다).
  · 보안 게이트·현실성 게이트를 다시 통과한 결과만 반영한다.
  · 원본은 `original_body` 로 보존하고 `reverify` 기록(점수·엔진·시각)을 남긴다.

사용
    python3 scripts/queue_reverify.py --report        # 대상·상태만 본다
    python3 scripts/queue_reverify.py --dry-run       # 엔진 호출 없이 프롬프트만 확인
    python3 scripts/queue_reverify.py --limit 2       # 회차당 2건 승격 시도
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
sys.path.insert(0, HERE)
KST = timezone(timedelta(hours=9))

PENDING = os.path.join(DATA, "pending-publish.json")
OUT = os.path.join(DATA, "queue-reverify.json")
PASS_LINE = 85


# ── 1차: 현실성·시장성 ────────────────────────────────────────────────────────
S1_SYS = (
    "너는 '팔리는 상품'을 만드는 편집자다. 아래 초안을 실제 구매자가 돈을 낼 수 있는 글로 다시 쓴다.\n"
    "규칙:\n"
    "1) 첫 문단에 '누가(구매자) · 무엇이 불편해서 · 이 상품을 사면 무엇이 해결되는지'를 한 문장씩 쓴다.\n"
    "2) 수요 근거는 확인된 것만 쓴다(베스트셀러 순위·판매 화면·검색·조회). 모르면 '확인 필요'로 남긴다.\n"
    "3) 확인되지 않은 숫자·수익·보장 표현은 넣지 않는다. 과장하면 상품이 아니라 사기다.\n"
    "4) 우리가 파는 상품군(재테크 전자책·엑셀/노션 트래커·AI 프롬프트·번역 고전·쿠팡/K-뷰티 제휴)과 무관한 주제는 다루지 않는다.\n"
    "5) 실행 순서는 돈 0원·지금 있는 계정으로 그대로 할 수 있게 쓴다.\n"
    "6) 결과물 본문만 출력한다(인사·설명·코드펜스 없음). 표는 꼭 필요한 곳에만."
)
# ── 2차: 판매 전환 ────────────────────────────────────────────────────────────
S2_SYS = (
    "너는 전환율을 올리는 카피라이터다. 아래 글을 '구매 또는 제휴 클릭'이 일어나는 글로 다듬는다.\n"
    "규칙:\n"
    "1) 첫 3줄: 독자가 겪는 문제 → 이 상품이 바꾸는 결과(숫자는 확인된 것만) → 누구에게 맞는지.\n"
    "2) 혜택 3개를 짧은 문장으로. 기능 나열이 아니라 '무엇이 달라지는지'로 쓴다.\n"
    "3) 가격과 다음 행동(구매·다운로드·제휴 링크)을 한 곳에 모은다. 링크는 1개만, 실제 주소만.\n"
    "4) 제휴 상품이면 공정위 고지 문구를 넣는다. 없는 링크·없는 상품을 만들지 않는다.\n"
    "5) 문장은 짧게, 소제목은 3~6개, 표는 1~2개까지만. 같은 말 반복 금지.\n"
    "6) 결과물 본문만 출력한다."
)


def _now() -> datetime:
    return datetime.now(KST)


def load() -> dict:
    with open(PENDING, encoding="utf-8") as f:
        return json.load(f)


def save(pend: dict) -> None:
    tmp = PENDING + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(pend, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, PENDING)


def candidates(pend: dict, limit: int, min_age_min: int = 10) -> list[dict]:
    """발행 한도 때문에 '대기' 중인 카드 — 최근에 이미 재검증한 건 제외."""
    out = []
    now = _now()
    for it in pend.get("items") or []:
        if not isinstance(it, dict) or it.get("status") != "대기":
            continue
        # 공모전(contest)은 정확성 심사 대상이라 판매 카피 재검증에서 제외한다.
        if (it.get("category") or "") not in ("content", "storefront", "growth", "coupang", "affiliate", "youtube"):
            continue
        rv = it.get("reverify") or {}
        if rv.get("at"):
            try:
                if (now - datetime.fromisoformat(rv["at"])).total_seconds() < 24 * 3600:
                    continue
            except Exception:                              # noqa: BLE001
                pass
        try:
            made = datetime.fromisoformat(str(it.get("created_at") or ""))
            if (now - made).total_seconds() < min_age_min * 60:
                continue
        except Exception:                                  # noqa: BLE001
            pass
        out.append(it)
    out.sort(key=lambda x: (str(x.get("category")), str(x.get("id"))))
    return out[:max(0, limit)]


def prompt_for(item: dict, stage: int, prev: str = "") -> str:
    head = (f"[카드] {item.get('platform') or ''} · {item.get('kind') or ''} · {item.get('title') or ''}\n"
            f"[분야] {item.get('track') or item.get('bundle') or ''}\n")
    # 기억 가드(2026-12-15) — 지난 회차에 떨어진 이유를 프롬프트에 넣어 같은 실수를 막는다.
    try:
        import context_memory as CM
        head = CM.avoid_block() + head
    except Exception:                                     # noqa: BLE001 - 기억이 없어도 생성은 한다
        pass
    body = prev or str(item.get("body") or "")
    if stage == 1:
        return (head + "\n[초안]\n" + body[:6000] +
                "\n\n[지시] 위 초안을 '실제 구매자가 있는 상품 글'로 다시 써라. "
                "구매자·수요 근거·실행 순서를 넣고, 확인되지 않은 수치와 과장은 삭제한다.")
    return (head + "\n[1차 재검증 결과]\n" + body[:6000] +
            "\n\n[지시] 위 글을 '구매 전환'이 일어나는 최종 카드로 다듬어라. "
            "첫 3줄 후킹·혜택 3개·가격과 다음 행동 1개를 넣고, 링크는 실제 주소 1개만 남긴다.")


def _accept(item: dict, text: str) -> tuple[bool, str]:
    """반영 전 마지막 관문 — 보안·현실성 게이트 + 형식."""
    import security_gate as SG
    import reality_gate as RG
    if len(re.sub(r"\s+", "", text)) < 600:
        return False, "너무 짧음(<600자)"
    sec = SG.scan(text)
    if not sec["ok"]:
        return False, "보안:" + ",".join(f["kind"] for f in sec["findings"][:3])
    rt = RG.check_text(str(item.get("title") or ""), text, kind=str(item.get("kind") or ""),
                       category=str(item.get("category") or ""))
    if not rt["ok"]:
        return False, "현실성:" + ",".join(f["code"] for f in rt["findings"] if f["severity"] == "block")
    return True, "ok"


# 시간 예산 — 무료 엔진은 4두뇌×2단계면 6분까지 걸린다. finalize(8분) 안에서 끝나도록
#   회차당 예산을 넘기면 '다음 회차'로 넘긴다(2026-12-13: 이 단계가 잡을 붙잡아 회차가 멈춘 사례).
BUDGET_S = int(os.environ.get("QR_BUDGET_S", "150"))


def _bounded(fn, timeout_s: float, default: dict) -> dict:
    """한 번의 엔진 호출에 **벽시계 상한**을 건다.

    무료 엔진은 4두뇌 융합이 한 번에 3분까지 걸린다(내부 타임아웃 45~60초 × 단계).
    스크립트가 그 한 호출에 붙잡히면 finalize(8분) 전체가 멈춘다 — 데몬 스레드로 띄우고
    제한 시간이 지나면 그 호출은 버린 채 다음으로 넘어간다(프로세스가 끝나면 함께 정리된다).
    """
    box: dict = {}
    def run():
        try:
            box["v"] = fn()
        except BaseException as exc:                     # noqa: BLE001
            box["e"] = f"{type(exc).__name__}: {exc}"
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout_s)
    if t.is_alive():
        return {"ok": False, "text": "", "note": f"시간 초과({int(timeout_s)}초) — 다음 회차"}
    if "e" in box:
        return {"ok": False, "text": "", "note": f"오류: {box['e']}"[:160]}
    return box.get("v") or default


def reverify(pend: dict, limit: int = 2, dry: bool = False) -> dict:
    rows = []
    picked = candidates(pend, limit)
    if dry:
        return {"dry": True, "picked": [{"id": x.get("id"), "title": x.get("title"),
                                          "s1_chars": len(prompt_for(x, 1)), "s2_chars": len(prompt_for(x, 2))}
                                         for x in picked]}
    if not picked:
        return {"picked": 0, "rows": [], "note": "재검증할 대기 카드 없음"}
    try:
        import factory_engines as FE
    except Exception as exc:                               # noqa: BLE001
        return {"picked": len(picked), "rows": [], "note": f"엔진 모듈 로드 실패: {type(exc).__name__}"}
    deadline = time.monotonic() + BUDGET_S
    skipped_by_budget = 0
    for it in picked:
        row = {"id": it.get("id"), "title": str(it.get("title") or "")[:80], "ok": False, "why": "", "at": _now().isoformat(timespec="seconds")}
        if time.monotonic() > deadline:
            skipped_by_budget += 1
            row["why"] = "시간 예산 초과 — 다음 회차에 다시 검증"
            rows.append(row)
            continue
        s1 = _bounded(lambda: FE.supercompute(prompt_for(it, 1), system=S1_SYS, task="content",
                                              min_chars=600, pass_line=PASS_LINE, brains=2),
                      min(90, max(20, deadline - time.monotonic())), {"ok": False, "text": "", "note": "엔진 없음"})
        if not s1.get("ok") or not s1.get("text"):
            row["why"] = f"1차 미달 — {str(s1.get('note') or '엔진 없음')[:120]}"
            rows.append(row)
            continue
        if time.monotonic() > deadline:
            row["why"] = "시간 예산 초과(1차까지만) — 다음 회차에 마무리"
            rows.append(row)
            skipped_by_budget += 1
            continue
        s2 = _bounded(lambda: FE.supercompute(prompt_for(it, 2, s1["text"]), system=S2_SYS, task="content",
                                              min_chars=600, pass_line=PASS_LINE, brains=2),
                      min(90, max(20, deadline - time.monotonic())), {"ok": False, "text": "", "note": "엔진 없음"})
        final = s2.get("text") if s2.get("ok") and s2.get("text") else s1["text"]
        ok, why = _accept(it, final)
        row.update({"stage1": {"score": (s1.get("verify") or {}).get("score"),
                               "reality": s1.get("reality_score")},
                    "stage2": {"score": (s2.get("verify") or {}).get("score"),
                               "reality": s2.get("reality_score")},
                    "chars": len(re.sub(r"\s+", "", final))})
        if not ok:
            row["why"] = f"최종 게이트 미달 — {why}"
            rows.append(row)
            continue
        it.setdefault("original_body", str(it.get("body") or ""))
        it["body"] = final
        it["status"] = "ready"                              # 발행 대기열 최우선 후보
        it["reverify"] = {"at": row["at"], "stage1": row["stage1"], "stage2": row["stage2"],
                          "engines": {"s1": (s1.get("fused_by") or {}).get("provider"),
                                      "s2": (s2.get("fused_by") or {}).get("provider")},
                          "rule": "현실성(1차)→전환 카피(2차)→보안·현실성 재통과→ready"}
        row.update({"ok": True, "why": "ready 승격"})
        rows.append(row)
    promoted = sum(1 for r in rows if r["ok"])
    hist = []
    try:
        with open(OUT, encoding="utf-8") as f:
            hist = (json.load(f) or {}).get("history") or []
    except Exception:                                      # noqa: BLE001
        hist = []
    hist.insert(0, {"at": _now().isoformat(timespec="seconds"), "picked": len(picked),
                    "promoted": promoted, "rows": rows})
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "updated_at": _now().isoformat(timespec="seconds"),
                   "rule": "대기 카드를 슈퍼컴 2단계(현실성→전환 카피)로 재검증, 통과분만 ready 승격",
                   "history": hist[:20]}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return {"picked": len(picked), "promoted": promoted, "rows": rows}


def main() -> int:
    ap = argparse.ArgumentParser(description="대기열 2단계 재검증(슈퍼컴)")
    ap.add_argument("--limit", type=int, default=2)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    pend = load()
    if a.report:
        cand = candidates(pend, 50)
        ready = [x for x in (pend.get("items") or []) if x.get("status") == "ready"]
        print(f"대기 재검증 대상 {len(cand)}건 · ready 승격 대기 {len(ready)}건")
        for x in cand[:10]:
            print(f"  · [{x.get('category')}] {str(x.get('title'))[:60]}")
        return 0
    res = reverify(pend, limit=a.limit, dry=a.dry_run)
    if not a.dry_run:
        save(pend)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
