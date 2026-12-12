#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나이트호크 100점 품질 게이트 (2026-12-12c · 대표 지시 #31531/#31542)

4단계 협업 파이프라인
  ① 피클 지시·100점 검수  →  ② 캡틴 100점 생성  →  ③ 나이트 결과물 발행  →  ④ 처리불능·피클 돌파 대기

규칙
  · 점수는 100점 만점. 100점만 발행한다.
  · 80~99점 → 캡틴 재생성 큐(regenerate).  80점 미만 → 보류(hold).
  · 외부 로그인·캡차·본인인증·접수 사이트가 있어야만 끝나는 건은 점수와 무관하게
    blocked_for_pickle 큐로 보내고, 원인 + 해결용 1줄 복사 명령을 남긴다.
  · 처리불능은 아침 배치가 아니라 24시간 상시 감시한다 — 이 스크립트는 매 회차(5분 간격)
    돌면서 큐를 갱신하므로, 대시보드는 항상 최신 막힘 목록을 보여준다.

출력
  data/quality-gate.json       — 대시보드용 요약(단계·기준·건수)
  data/blocked-for-pickle.json — 피클이 뚫어야 할 건만 모은 큐

사용
  python3 scripts/quality100.py            # 계산해서 두 파일에 쓴다
  python3 scripts/quality100.py --report   # 콘솔 요약
  python3 scripts/quality100.py --blocked  # 막힌 건 목록
  python3 scripts/quality100.py --show ID  # 카드 원문·업로드 대상·순서 출력
  python3 scripts/quality100.py --mark-done ID
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))

PASS_LINE = 100      # 100점만 발행
REVIEW_LINE = 80     # 80점 미만은 자동 보류
REGEN_LINE = 80      # 80~99는 캡틴 재생성

EXTERNAL_KEYS = {
    "contest": "공모전 접수 사이트",
    "store": "판매 스토어",
    "coupang": "쿠팡 파트너스",
    "amazon": "아마존 어소시에이트",
    "youtube": "유튜브 스튜디오",
    "blog": "블로그 관리자",
    "sns": "SNS 계정",
}
AUTH_WORDS = ("로그인", "캡차", "본인인증", "인증번호", "2차 인증", "OTP", "접수 사이트", "심사 제출")

# 이미 끝났거나(접수완료) 실제 공고가 없어 닫은(종결) 건은 돌파 대기 큐에 다시 올리지 않는다.
# 2026-12-12 피클 검증: K-water·신용보증재단·UGREEN 접수 완료, 공공데이터(2026 예선 종료)·
# 대구·경남 생활 아이디어(공고 없음)·Devpost 생성형AI(공고 미특정) 종결.
SKIP_STATUS = {"완료", "접수완료", "게시완료", "종결", "중복", "보류"}

RUBRIC = [
    ("본문 900자 이상", 25),
    ("판매·유입 링크(CTA)", 20),
    ("태그·키워드 3개 이상", 15),
    ("업로드할 곳·순서 명시", 15),
    ("실행·점검 단계", 15),
    ("증빙(캡처·주소·기록)", 10),
]


def load(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                    # noqa: BLE001
        return default


def save(name, obj):
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def now_kst():
    return datetime.now(KST)


def text_of(it):
    parts = [str(it.get("title") or ""), str(it.get("body") or ""),
             str(it.get("note") or ""), str(it.get("guide") or "")]
    for c in (it.get("cta") or []):
        if isinstance(c, dict):
            parts.append(str(c.get("label") or "") + " " + str(c.get("url") or ""))
    for t in (it.get("tags") or []):
        parts.append(str(t))
    return "\n".join(parts)


def score100(it):
    """0~100점 + 항목별 득점/미달 사유."""
    body = str(it.get("body") or "")
    txt = text_of(it)
    got, missing = 0, []

    n = len(re.sub(r"\s+", "", body))
    if n >= 900:
        got += 25
    elif n >= 450:
        got += 15
        missing.append("본문 900자 미만")
    else:
        missing.append("본문 450자 미만")

    cta = [c for c in (it.get("cta") or []) if isinstance(c, dict) and str(c.get("url", "")).startswith("http")]
    if cta or re.search(r"https?://", txt):
        got += 20
    else:
        missing.append("판매·유입 링크 없음")

    tags = [t for t in (it.get("tags") or []) if str(t).strip()]
    if len(tags) >= 3 or len(re.findall(r"#[가-힣A-Za-z0-9]{2,}", txt)) >= 3:
        got += 15
    else:
        missing.append("태그 3개 미만")

    if it.get("platform") and (it.get("platform_url") or it.get("where") or it.get("bundle")):
        got += 15
    elif it.get("platform"):
        got += 8
        missing.append("업로드 순서 미기재")
    else:
        missing.append("업로드할 곳 없음")

    if ("실행" in txt) and ("점검" in txt or "확인" in txt):
        got += 15
    else:
        missing.append("실행·점검 단계 없음")

    if it.get("proof") or "증빙" in txt or "캡처" in txt:
        got += 10
    else:
        missing.append("증빙 없음")

    return int(got), missing


def needs_external(it):
    """사람 손(로그인·캡차·본인인증)이 있어야 끝나는 건인지."""
    if it.get("blocked_for_pickle") or it.get("blocked"):
        return True
    key = str(it.get("platform_key") or it.get("category") or "").lower()
    who = str(it.get("actor") or "")
    txt = text_of(it)
    if key in ("contest", "store", "coupang", "amazon", "youtube") and who == "피클":
        return True
    if key in ("contest", "store") and any(w in txt for w in AUTH_WORDS):
        return True
    if it.get("needs_auth") or it.get("needs_captcha"):
        return True
    return False


def reason_of(it):
    key = str(it.get("platform_key") or it.get("category") or "").lower()
    txt = text_of(it)
    hits = [w for w in AUTH_WORDS if w in txt]
    base = EXTERNAL_KEYS.get(key, "외부 사이트")
    if hits:
        return f"{base} · {'/'.join(hits[:2])} 필요"
    return f"{base} · 대표 계정으로 직접 게시/접수"


def fix_cmd(it):
    return f"python3 scripts/quality100.py --show {it.get('id')}"


def collect():
    pend = load("pending-publish.json", {})
    items = pend.get("items") if isinstance(pend, dict) else []
    items = [it for it in (items or []) if isinstance(it, dict)]
    queue, regen, hold = [], [], []
    scored = 0
    for it in items:
        sc, miss = score100(it)
        rec = {
            "id": it.get("id"), "title": it.get("title"), "platform": it.get("platform"),
            "platform_key": it.get("platform_key") or it.get("category"),
            "category": it.get("category"), "actor": it.get("actor"), "made_by": it.get("made_by"),
            "status": it.get("status"), "score": sc, "missing": miss,
            "url": it.get("platform_url") or it.get("url") or "",
        }
        scored += 1
        if str(it.get("status") or "") in SKIP_STATUS:
            continue                              # 완료·종결·중복 — 돌파 대기 아님
        if it.get("blocked_note"):
            rec["reason"] = str(it.get("blocked_note"))
        if needs_external(it):
            rec["reason"] = str(it.get("blocked_note") or reason_of(it))
            rec["fix_cmd"] = fix_cmd(it)
            rec.pop("missing", None)
            queue.append(rec)
        elif sc >= PASS_LINE:
            continue                              # 발행 대상 — 목록에 남기지 않는다
        elif sc >= REGEN_LINE:
            regen.append(rec)
        else:
            hold.append(rec)
    # 점수 높은 순, 같은 점수면 최근 것
    regen.sort(key=lambda r: (-r["score"], str(r["id"])))
    hold.sort(key=lambda r: (-r["score"], str(r["id"])))
    queue.sort(key=lambda r: (str(r.get("platform_key")), str(r["id"])))
    done = [it for it in items if str(it.get("status") or "") in ("완료", "게시완료", "접수완료")]
    published = max(0, len(items) - len(queue) - len(regen) - len(hold))
    blocked = load("blocked-for-pickle.json", {})
    prev = {str(x.get("id")): x for x in (blocked.get("items") or []) if isinstance(x, dict)}
    stamp = now_kst().isoformat(timespec="seconds")
    for r in queue:
        old = prev.get(str(r["id"]))
        r["first_seen"] = (old or {}).get("first_seen") or stamp
        r["waited_min"] = int(max(0, (now_kst() - datetime.fromisoformat(r["first_seen"])).total_seconds() // 60))
    gate = {
        "schema": 1,
        "updated_at": stamp,
        "pass_line": PASS_LINE,
        "review_line": REVIEW_LINE,
        "rubric": [{"item": a, "point": b} for a, b in RUBRIC],
        "rule": "100점만 발행 · 80~99점은 캡틴 재생성 · 80점 미만 보류 · 외부 로그인·캡차·접수 건은 blocked_for_pickle",
        "watch": "24시간 상시(회차마다) 감시 — 아침 1회 몰아서가 아니라 막힘이 생기면 바로 큐에 뜬다",
        "stages": [
            {"key": "brief", "label": "피클 지시·100점 검수", "role": "피클",
             "count": len(items), "hint": "오늘 지시·검수 대상 카드"},
            {"key": "generate", "label": "캡틴 100점 생성", "role": "캡틴",
             "count": len(regen), "hint": "80~99점 → 재생성 대기"},
            {"key": "publish", "label": "나이트 결과물 발행", "role": "나이트",
             "count": published, "hint": "100점 통과 · 무인 배포"},
            {"key": "blocked", "label": "처리불능·피클 돌파 대기", "role": "피클",
             "count": len(queue), "hint": "로그인·캡차·접수 — 24시간 상시 돌파"},
        ],
        "counts": {"scored": scored, "perfect": published, "regenerate": len(regen),
                   "hold": len(hold), "blocked": len(queue), "done": len(done)},
        "regen": regen[:20],
        "hold": hold[:20],
    }
    save("quality-gate.json", gate)
    save("blocked-for-pickle.json", {
        "schema": 1, "updated_at": stamp, "count": len(queue),
        "note": "외부 로그인·캡차·본인인증·접수 사이트 때문에 자동으로 끝낼 수 없는 건만 모읍니다. "
                "피클이 크레딧을 쓰지 않고 이 목록만 보고 바로 뚫습니다(24시간 상시).",
        "items": queue,
    })
    return gate


def main(argv=None):
    ap = argparse.ArgumentParser(description="나이트호크 100점 품질 게이트")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--blocked", action="store_true")
    ap.add_argument("--show", metavar="ID")
    ap.add_argument("--mark-done", metavar="ID")
    a = ap.parse_args(argv)

    if a.show:
        pend = load("pending-publish.json", {})
        for it in (pend.get("items") or []):
            if str(it.get("id")) == a.show:
                print(f"[{it.get('platform')}] {it.get('title')}")
                print(f"· 상태 {it.get('status')} · 담당 {it.get('actor')} · 만든이 {it.get('made_by')}")
                print(f"· 올릴 곳 {it.get('platform')} {it.get('platform_url') or ''}".rstrip())
                print("─" * 60)
                print(str(it.get("body") or "")[:4000])
                return 0
        print(f"카드를 찾지 못했습니다: {a.show}")
        return 1

    if a.mark_done:
        pend = load("pending-publish.json", {})
        hit = False
        for it in (pend.get("items") or []):
            if str(it.get("id")) == a.mark_done:
                it["status"] = "완료"
                it["done_at"] = now_kst().isoformat(timespec="seconds")
                hit = True
        if hit:
            save("pending-publish.json", pend)
            collect()
            print(f"완료 처리: {a.mark_done}")
            return 0
        print(f"카드를 찾지 못했습니다: {a.mark_done}")
        return 1

    gate = collect()
    if a.blocked:
        for r in gate["stages"]:
            print(f"{r['label']}: {r['count']}")
        q = load("blocked-for-pickle.json", {})
        for it in (q.get("items") or []):
            print(f"- [{it.get('platform')}] {it.get('title')} · {it.get('reason')} · {it.get('fix_cmd')}")
        return 0
    if a.report:
        c = gate["counts"]
        print(f"검수 {c['scored']}건 · 100점 발행 {c['perfect']} · 재생성 {c['regenerate']} · "
              f"보류 {c['hold']} · 피클 돌파 대기 {c['blocked']}")
        for it in gate["regen"][:5]:
            print(f"  ↻ 재생성 {it['score']}점 · {it['title']} ({', '.join(it['missing'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
