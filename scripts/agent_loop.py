#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""에이전트 자가 복구 루프 — 80~99점 '재생성' 카드를 실제로 다시 만들고 재채점한다.

왜 이 파일이 필요한가 (2026-12-15 대표 지시 "에이전트 기능을 100%로 끌어올려라")
  품질 게이트(quality100)는 80~99점 카드를 `regen`(캡틴 재생성 대기)에 쌓아 두기만 하고,
  그 카드를 **다시 만들어 재채점하는 주체가 없었다**. 그래서 3단 검증 상태판의
  '② 1차 검증·보완' 건수와 daily_self_upgrade 의 '에이전트' 축 재시도 루프가 늘 0건이었고,
  측정 점수는 90점에서 멈춰 있었다(60 + 10 재시도 0 + 15 미해결 0 + 15 보안 0).

  이 스크립트는 그 빈 자리를 채운다.
    ① 미달 카드를 꺼내 **실제로 보완**한다(card_completion 으로 실행·점검·증빙 채우기,
       창작물이면 creative_director 로 1회 리라이팅).
    ② 보완 뒤 **다시 채점**하고(quality100.score100), 보안·현실성 게이트를 **다시 통과**시킨다.
       100점 + 두 게이트 통과만 `ready` 로 승격한다(기준을 낮추지 않는다).
    ③ 미달이면 재시도 횟수를 올려 다음 회차로 넘기고, 상한(3회)에 닿으면 보류로 내린다.
    ④ 실패 사유를 **기억**해 다음 생성이 같은 이유로 떨어지지 않게 `avoid` 목록으로 남긴다.
       (context_memory 가 이 파일의 실패 패턴을 읽어 조언·정렬에 반영한다.)

원칙
  · 지어내지 않는다 — 채점은 quality100, 보안은 security_gate, 현실성은 reality_gate 그대로 쓴다.
  · 실패해도 회차를 멈추지 않는다(항상 exit 0). 결과는 data/agent-loop.json 에만 남긴다.
  · 엔진이 없어 리라이팅을 못 하면 '시도하지 않음'으로 정직하게 남긴다.

사용
    python scripts/agent_loop.py                    # 기본 3건 · 시간예산 120초
    python scripts/agent_loop.py --limit 5 --budget 180
    python scripts/agent_loop.py --status           # 현재 상태만 출력
    python scripts/agent_loop.py --dry              # 대상만 보기(아무것도 쓰지 않는다)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))

sys.path.insert(0, HERE)                      # scripts/ 를 import 경로에 둔다

PASS_LINE = 100                                # 발행 기준 — 낮추지 않는다
MAX_RETRY = 3                                  # 보류로 내리기 전 재시도 상한
TERMINAL = {"완료", "접수완료", "게시완료", "종결", "중복", "폐기", "보류"}


def now() -> datetime:
    return datetime.now(KST)


def iso() -> str:
    return now().isoformat(timespec="seconds")


def load(name: str, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


def save(name: str, doc) -> None:
    path = os.path.join(DATA, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def one_line(text, limit: int = 120) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _score(it: dict) -> tuple[int, list]:
    import quality100 as Q100
    return Q100.score100(it)


def _gates(it: dict) -> tuple[bool, list]:
    """보안·현실성 재검사 — 승격 직전에 반드시 다시 본다(점수만 보고 승격하지 않는다)."""
    import security_gate as SG
    import reality_gate as RG
    sec_text = "\n".join([str(it.get("title") or ""), str(it.get("body") or ""),
                          " ".join(str(t) for t in (it.get("tags") or [])),
                          " ".join(str((c or {}).get("url") or "") for c in (it.get("cta") or []))])
    sec = SG.scan(sec_text)
    rt = RG.check(it)
    why = []
    if not sec.get("ok"):
        why += ["보안:" + str((f or {}).get("kind")) for f in (sec.get("findings") or [])[:3]]
    if not rt.get("ok"):
        why += ["현실성:" + str(f.get("code")) for f in (rt.get("findings") or [])
                if f.get("severity") == "block"][:3]
    return (bool(sec.get("ok")) and bool(rt.get("ok"))), why


TAIL_MARKS = ("▸ 필수 고지", "**필수 고지", "▸ 구매 동선", "▸ 자료·가격 링크", "▸ 올리는 요령",
              "▸ 초대 링크", "▸ 올린 뒤", "▸ 증빙", "※ 대가성")            # 리라이팅이 지워선 안 되는 꼬리


def _split_tail(body: str) -> tuple[str, str]:
    """본문을 (작품 본체, 반드시 보존할 꼬리)로 나눈다 — 고지·링크·올리는 요령."""
    t = str(body or "")
    cut = len(t)
    for mark in TAIL_MARKS:
        i = t.find(mark)
        if 0 <= i < cut:
            cut = i
    return t[:cut], t[cut:]


def _ai_rewrite(it: dict, missing: list, timeout: float) -> str:
    """미달 항목을 겨냥해 본문을 다시 쓴다(사실은 늘리지 않고, 꼬리 고지는 보존).

    엔진이 없으면 빈 문자열을 돌려준다 — '했다'고 꾸미지 않는다.
    """
    if timeout <= 5:
        return ""
    try:
        import factory_engines as FE
    except Exception:                                     # noqa: BLE001
        return ""
    body, tail = _split_tail(it.get("body"))
    if len(re.sub(r"\s+", "", body)) < 120:
        return ""
    need = "; ".join(str(m) for m in (missing or [])[:5])
    prompt = (
        "아래 글을 고쳐 다시 써라. 고칠 점: %s\n\n"
        "규칙: ① 새 사실·가격·링크를 만들지 않는다(원문에 있는 것만) ② 같은 말 반복 금지 "
        "③ 문장마다 구체적 장면·행동·수치로 바꾼다 ④ 한국어 700자 이상 ⑤ 설명 없이 본문만 출력.\n\n"
        "[원문]\n%s" % (need or "완성도·실행 단계 보강", body[:6000]))
    try:
        res = FE.supercompute(prompt, system="너는 한국어 상품·콘텐츠 편집자다. 원문 사실을 지키며 문장을 살린다.",
                              task="content", min_chars=600, pass_line=70, brains=2)
    except Exception:                                     # noqa: BLE001
        return ""
    text = str((res or {}).get("text") or "").strip()
    if not (res or {}).get("ok") or len(re.sub(r"\s+", "", text)) < 600:
        return ""
    return (text + ("\n\n" + tail if tail else "")).strip()


def _repair(it: dict, budget: float, missing: list | None = None) -> tuple[bool, list]:
    """실제 보완 — 무엇을 했는지 정직하게 돌려준다(시도하지 않은 것은 시도로 치지 않는다)."""
    did: list[str] = []
    changed = False
    t_end = time.time() + budget
    try:
        import card_completion as CC
        if CC.complete(it):
            did.append("카드 보완(실행·점검·증빙·업로드 순서)")
            changed = True
    except Exception as exc:                              # noqa: BLE001
        did.append("카드 보완 실패:" + type(exc).__name__)
    # 창작물(영상·음반·소설·웹툰·전자책)은 한 번 다시 쓴다 — 엔진이 있어야 한다.
    if time.time() < t_end:
        try:
            import creative_director as CD
            dom = CD.domain_of(it)
            if dom:
                before = int(CD.score(CD.creative_core(str(it.get("body") or "")), dom)["score"])
                if before < int(getattr(CD, "CREATIVE_PASS", 75)):
                    rw = CD.apply_rewrite(it)
                    if rw and int(rw.get("after") or 0) > before:
                        did.append("창작 리라이팅(%s→%s)" % (rw.get("before"), rw.get("after")))
                        changed = True
                    else:
                        did.append("창작 리라이팅 시도(%s점) — 개선 없음/엔진 대기" % before)
        except Exception as exc:                          # noqa: BLE001
            did.append("창작 리라이팅 생략:" + type(exc).__name__)
    # 그래도 바뀐 것이 없으면 미달 항목을 겨냥해 한 번 더 쓴다(엔진이 있을 때만).
    if not changed and time.time() < t_end:
        left = max(0.0, min(75.0, t_end - time.time()))
        new_body = _ai_rewrite(it, missing or [], left)
        if new_body:
            it["body_before_agent"] = str(it.get("body") or "")[:8000]
            it["body"] = new_body
            did.append("AI 재작성(미달 항목 겨냥)")
            changed = True
        else:
            did.append("AI 재작성 시도 — 엔진 응답 없음/키 없음")
    return changed, did


def _avoid(memory: dict, why_list: list) -> dict:
    """실패 사유를 종류별로 세어 '다음 생성에서 피할 것'으로 남긴다."""
    buckets = memory.get("avoid") or {}
    for why in why_list:
        key = one_line(why, 60)
        if not key:
            continue
        row = buckets.get(key) or {"count": 0, "first": iso(), "last": ""}
        row["count"] = int(row.get("count") or 0) + 1
        row["last"] = iso()
        buckets[key] = row
    top = sorted(buckets.items(), key=lambda kv: -int((kv[1] or {}).get("count") or 0))[:12]
    return dict(top)


def candidates(gate: dict, pend_by_id: dict, prev: dict, limit: int) -> list[dict]:
    """이번 회차에 다시 만들어 볼 카드 — ① 품질게이트 regen ② 지난 회차에 남은 재시도."""
    out: list[dict] = []
    seen: set[str] = set()
    for r in (gate.get("regen") or []):
        iid = str(r.get("id") or "")
        if iid and iid in pend_by_id and iid not in seen:
            seen.add(iid)
            out.append({"id": iid, "score": r.get("score"), "missing": r.get("missing") or [],
                        "from": "quality-gate/재생성"})
    for r in (prev.get("open") or []):
        iid = str(r.get("id") or "")
        if iid and iid in pend_by_id and iid not in seen:
            seen.add(iid)
            out.append({"id": iid, "score": r.get("after"), "missing": r.get("missing") or [],
                        "from": "지난 회차 재시도"})
    return out[:max(1, limit)]


def run(limit: int = 3, budget: int = 120, dry: bool = False) -> dict:
    t0 = time.time()
    gate = load("quality-gate.json", {}) or {}
    pend = load("pending-publish.json", {}) or {}
    items = [it for it in (pend.get("items") or []) if isinstance(it, dict) and it.get("id")]
    pend_by_id = {str(it["id"]): it for it in items}
    prev = load("agent-loop.json", {}) or {}
    memory = {"avoid": dict(prev.get("avoid") or {})}

    picked = candidates(gate, pend_by_id, prev, limit)
    if dry:
        return {"dry": True, "picked": [{"id": p["id"], "score": p["score"], "from": p["from"]}
                                        for p in picked]}

    attempts: list[dict] = []
    repaired = promoted = 0
    open_rows: list[dict] = []
    why_all: list[str] = []
    changed = False

    for p in picked:
        if time.time() - t0 > budget:
            open_rows.append({"id": p["id"], "after": p["score"], "retries": 0,
                              "missing": p["missing"], "why": "시간 예산 초과 — 다음 회차"})
            continue
        it = pend_by_id[p["id"]]
        if str(it.get("status") or "") in TERMINAL:
            continue
        before, miss_before = _score(it)
        if before >= PASS_LINE:
            attempts.append({"id": p["id"], "title": one_line(it.get("title"), 80), "before": before,
                             "after": before, "outcome": "이미 통과", "did": [], "missing": []})
            continue
        did, did_list = _repair(it, budget=max(20.0, budget - (time.time() - t0)),
                                missing=miss_before)
        after, miss_after = _score(it)
        ok, gate_why = _gates(it) if after >= PASS_LINE else (False, [])
        retries = int((prev.get("retries") or {}).get(p["id"]) or 0) + 1
        if after >= PASS_LINE and ok:
            it["status"] = "ready"                        # 발행 대기열 최우선 후보
            it["agent_loop"] = {"at": iso(), "before": before, "after": after,
                                "did": did_list, "retries": retries}
            promoted += 1
            outcome = "승격(100점)"
            changed = True
        elif after >= PASS_LINE and not ok:
            outcome = "100점이나 게이트 미통과 — " + ", ".join(gate_why)[:100]
            why_all += gate_why
        elif retries >= MAX_RETRY:
            outcome = "재시도 상한(%d회) — 보류" % MAX_RETRY
            why_all += miss_after[:2]
        else:
            outcome = "미달 — 다음 회차 재시도"
            why_all += miss_after[:2]
            open_rows.append({"id": p["id"], "after": after, "retries": retries,
                              "missing": miss_after[:4], "why": one_line(", ".join(miss_after), 100)})
        if did:
            repaired += 1
        attempts.append({"id": p["id"], "title": one_line(it.get("title"), 80),
                         "before": before, "after": after, "retries": retries,
                         "outcome": outcome, "did": did_list, "missing": miss_after[:4],
                         "from": p["from"]})
        if retries >= MAX_RETRY and outcome.endswith("보류"):
            prev.setdefault("closed", []).append({"id": p["id"], "at": iso(), "after": after,
                                                  "why": one_line(", ".join(miss_after), 100)})

    retries_map = dict(prev.get("retries") or {})
    for a in attempts:
        if a.get("retries"):
            retries_map[a["id"]] = int(a["retries"])
    memory["avoid"] = _avoid(memory, why_all)

    doc = {
        "schema": 1,
        "updated_at": iso(),
        "run": (load("runs-status.json", {}) or {}).get("run") or {},
        "rule": ("80~99점은 다시 만들고 **다시 채점**한다. 100점 + 보안·현실성 게이트 통과만 승격. "
                 "3회에도 미달이면 보류. 실패 사유는 avoid 로 남겨 다음 생성이 같은 이유로 떨어지지 않게 한다."),
        "max_retry": MAX_RETRY,
        "pass_line": PASS_LINE,
        "counts": {"picked": len(picked), "attempted": len([a for a in attempts if a.get("did")]),
                   "repaired": repaired, "promoted": promoted,
                   "still_open": len(open_rows), "closed": len(prev.get("closed") or [])},
        "attempts": attempts[:40],
        "open": open_rows[:40],
        "closed": (prev.get("closed") or [])[-40:],
        "retries": {k: retries_map[k] for k in list(retries_map)[:200]},
        "avoid": memory["avoid"],
        "secs": round(time.time() - t0, 1),
    }
    if not dry:
        save("agent-loop.json", doc)
        if changed:
            save("pending-publish.json", pend)
    return doc


def main() -> int:
    ap = argparse.ArgumentParser(description="에이전트 자가 복구·검증 루프")
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--budget", type=int, default=120, help="이 루프에 쓸 시간 상한(초)")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--summary", default="")
    a = ap.parse_args()

    if a.status:
        doc = load("agent-loop.json", {}) or {}
        print(json.dumps({k: doc.get(k) for k in ("updated_at", "counts", "avoid")},
                         ensure_ascii=False, indent=1))
        return 0

    doc = run(limit=a.limit, budget=a.budget, dry=a.dry)
    if a.dry:
        print(json.dumps(doc, ensure_ascii=False, indent=1))
        return 0
    c = doc["counts"]
    line = ("에이전트 루프 — 대상 %d · 실제 보완 %d · 승격 %d · 미해결 %d (%.1f초)"
            % (c["picked"], c["attempted"], c["promoted"], c["still_open"], doc["secs"]))
    print(line)
    for arow in doc["attempts"][:5]:
        print("  · [%s→%s] %s — %s" % (arow.get("before"), arow.get("after"),
                                      arow.get("title"), arow.get("outcome")))
    if a.summary:
        try:
            with open(a.summary, "a", encoding="utf-8") as f:
                f.write("\n### 🛠 에이전트 자가 복구 루프\n" + line + "\n")
                for arow in doc["attempts"][:10]:
                    f.write("- [%s→%s] %s — %s\n" % (arow.get("before"), arow.get("after"),
                                                     arow.get("title"), arow.get("outcome")))
        except Exception:                                 # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
