#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""⚖️ 제작=발매 균형 · 백프레셔 · 2트랙 검수 관문 자체 점검 (2026-12-18 #49916·#49930)

실행: python3 scripts/test_balance_gate.py
네트워크 호출 없음 — 임시 파일로만 검사한다(실제 data/ 원장은 건드리지 않는다).

검사 항목
  [1] 생산 상한 — 분야당 6건(총 24건) 정예 소량 · quota 합계 일치
  [2] 백프레셔 — 대기열 미발행 15건 이상이면 새 생산 0건, 14건이면 계속 생산
  [3] 2트랙 검수 관문 — 일반 정예(90점+·교차검수)는 바로 발행, 공모전·유료/중요·정예 미달은 피클 검수 대기
  [4] 대기열 build — 정예는 '대기', 미달·중요는 '대기(피클검수)', 피클 검수(pickle_reviewed: true) 뒤 '대기' 승격
  [5] external_publish — 공장 초안을 피클 검수 없이 외부 발행 후보로 올리지 않는다
  [6] live_publish — 적체 발행 후보도 같은 관문을 지킨다
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.pop("AURORA_ADMIN_PIN", None)

import field_budget as FB          # noqa: E402
import pending_publish as PP       # noqa: E402
import external_publish as EP      # noqa: E402
import live_publish as LP          # noqa: E402
import platform_rate_guard as G    # noqa: E402

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


# 일반 트랙 정예 카드 — 본문 1,200자+ · 현실성 게이트 block 0건 · 보안 0건
BODY = (
    "## 왜 지금 이 표가 필요한가\n"
    "연말정산 준비는 1월에 몰아서 하는 일이 아니라 12월에 재료를 모아 두는 일입니다. "
    "카드 사용 내역과 의료비 영수증을 한 폴더에 정리하면 1월에 서류를 다시 찾지 않아도 됩니다.\n\n"
    "## 3단계 체크리스트\n"
    "1. 카드 사용 내역을 월별로 내려받아 표에 붙입니다. https://wewinjps.github.io/nighthawk-command/deals.html 에서 양식을 내려받습니다.\n"
    "2. 의료비·지출내역은 항목별로 정리해 100만원 기준 같은 숫자를 함께 적습니다.\n"
    "3. 12월 31일 전에 마지막 점검을 실행하고 확인 내용을 캡처로 남깁니다.\n\n"
    "## 표로 비교하기\n"
    "| 항목 | 기준 | 준비 |\n| --- | --- | --- |\n| 카드 | 100만원 | 내역 |\n| 의료 | 100만원 | 영수증 |\n\n"
    "독자·직장인·사회초년생이 실제로 구매하고 다시 찾는 기준입니다. 검색량과 베스트셀러 순위를 확인했고, "
    "판매 페이지에서 다운로드합니다. 확인과 점검을 마치면 캡처를 남깁니다. "
    "추가 자료는 https://wewinjps.github.io/moneytools/ 에서 확인합니다.\n"
) * 3

ELITE = {
    "id": "pr-test-elite", "category": "content", "kind": "상품", "track": "연말정산 가이드",
    "title": "2027 연말정산 준비 — 12월에 끝내는 7가지 체크리스트",
    "body": BODY, "tags": ["연말정산", "절약", "가이드"],
    "cta": [{"label": "전체 상품", "url": "https://wewinjps.github.io/nighthawk-command/shop.html"}],
    "quality": {"score": 95, "pass": True, "missing": []},
    "up": {"site": "네이버 블로그", "how": "글쓰기 → 발행"},
    "artifact": "product",
    "made_at": "2026-12-18T23:00:00+09:00",
}
LOWQ = dict(ELITE, id="pr-test-lowq", title="2027 연말정산 메모 — 짧은 초안",
            quality={"score": 85, "pass": True, "missing": ["판매·게시 링크(CTA)"]})
CONTEST = dict(ELITE, id="pr-test-contest", category="contest", kind="공모전 패키지",
               track="🏆 공모전 · 대빵", title="제1회 테스트 공모전 — 1등 출품 패키지",
               approval_required=True, approval_state="awaiting_ceo")
PAID = dict(ELITE, id="pr-test-paid", title="유료 결제 포함 테스트", paid_payment=True)
IMPORTANT = dict(ELITE, id="pr-test-venue", category="growth", kind="달러 틈새",
                 track="💵 달러 틈새 · test", title="달러 틈새 테스트 카드")


def main() -> int:
    print("[1] 생산 상한 — 정예 소량(실제 발행 가능량)")
    ok(0 < FB.DAILY_PER_FIELD <= 10, f"분야당 하루 {FB.DAILY_PER_FIELD}건 ≤ 10건")
    ok(FB.FIELDS_TOTAL <= 40, f"하루 합계 {FB.FIELDS_TOTAL}건 ≤ 40건")
    ok(all(sum((f.get("quota") or {}).values()) == FB.DAILY_PER_FIELD for f in FB.FIELDS.values()),
       "분야별 quota 합계 = 분야당 상한")

    print("[2] 백프레셔 — 대기열 15건 이상이면 새 생산 0건")
    tmp = tempfile.mkdtemp(prefix="balance-")
    orig_out, orig_pend = FB.OUT, FB.PENDING_PATH
    try:
        FB.OUT = os.path.join(tmp, "field-budget.json")
        FB.PENDING_PATH = os.path.join(tmp, "pending-publish.json")
        FB._save(FB._blank(FB.today()), FB.OUT)
        json.dump({"items": [{"status": "대기"} for _ in range(14)]},
                  open(FB.PENDING_PATH, "w", encoding="utf-8"))
        ok(FB.plan()["total"] > 0, f"대기 14건 → 생산 계속({FB.plan()['total']}건)")
        json.dump({"items": ([{"status": "대기"}] * 10) + ([{"status": "대기(피클검수)"}] * 4)
                   + [{"status": "승인대기"}]}, open(FB.PENDING_PATH, "w", encoding="utf-8"))
        bp, plan = FB.backpressure(), FB.plan()
        ok(bp["limited"] and bp["pending"] == 15, f"대기 15건 → 백프레셔 발동({bp['by_status']})")
        ok(plan["total"] == 0 and not plan["slots"], "백프레셔 회차 생산 0건")
    finally:
        FB.OUT, FB.PENDING_PATH = orig_out, orig_pend

    print("[3] 2트랙 검수 관문 — 일반 정예 vs 공모전·중요·미달")
    ok(PP.elite_quality_pass(ELITE), "일반 정예 카드(95점·교차검수 통과) = elite")
    ok(PP.needs_pickle_review(ELITE) is False and PP.publish_allowed(ELITE) is True,
       "일반 정예 → 피클 검수 없이 바로 발행 가능")
    ok(PP.needs_pickle_review(LOWQ) is True and PP.publish_allowed(LOWQ) is False,
       "일반 85점 초안 → 피클 검수 전 발행 불가")
    ok(PP.needs_pickle_review(CONTEST) is True and PP.publish_allowed(CONTEST) is False,
       "고상금 공모전 → 피클 검수·승인 잠금 유지")
    ok(PP.needs_pickle_review(PAID) is True and PP.publish_allowed(PAID) is False,
       "유료 결제 포함 → 피클 검수 필요")
    ok(PP.needs_pickle_review(IMPORTANT) is True and PP.publish_allowed(IMPORTANT) is False,
       "달러 틈새·중요 트랙 → 피클 검수 필요")
    reviewed = dict(LOWQ, pickle_reviewed=True)
    ok(PP.needs_pickle_review(reviewed) is False and PP.publish_allowed(reviewed) is True,
       "pickle_reviewed: true → 대표 추가 승인 없이 바로 발행 가능")

    print("[4] 대기열 build — '대기' / '대기(피클검수)' 구분과 피클 검수 승격")
    # 2026-12-20: build 가 지능 엔진(실패KB·성공기억·A/B·hunter)을 쓰므로 실제 data/ 대신 임시 경로로 돌린다.
    import factory_intelligence as _FI
    import opportunity_hunter as _OH
    _tmp_fi = tempfile.mkdtemp(prefix="bg-fi-")
    _fi_orig = (_FI.FAILURE_KB, _FI.SUCCESS_MEM, _FI.AB_FILE, _OH.OH_FILE)
    _FI.FAILURE_KB = os.path.join(_tmp_fi, "failure-kb.json")
    _FI.SUCCESS_MEM = os.path.join(_tmp_fi, "success-memory.json")
    _FI.AB_FILE = os.path.join(_tmp_fi, "ab.json")
    _OH.OH_FILE = os.path.join(_tmp_fi, "hunter.json")
    orig_q, orig_daily, orig_idx, orig_live = PP.QUEUE, PP.DAILY_DIR, PP.INDEX, PP.LIVE_REG
    orig_guard, orig_ws = G.GUARD, G.write_state
    try:
        PP.QUEUE = os.path.join(tmp, "q.json")
        PP.DAILY_DIR = os.path.join(tmp, "daily")
        PP.INDEX = os.path.join(tmp, "idx.json")
        PP.LIVE_REG = os.path.join(tmp, "live.json")
        json.dump({"items": []}, open(PP.LIVE_REG, "w", encoding="utf-8"))
        G.GUARD = os.path.join(tmp, "guard.json")
        G.write_state = lambda *a, **k: {}                      # 실제 data/platform-guard.json 은 건드리지 않는다
        content = {"slot": 2345, "edition": "2026-12-18", "items": [ELITE, LOWQ, CONTEST, IMPORTANT]}
        q = PP.build(content)
        e = next((x for x in q["items"] if "pr-test-elite" in str(x.get("source") or "")), None)
        lw = next((x for x in q["items"] if "pr-test-lowq" in str(x.get("source") or "")), None)
        im = next((x for x in q["items"] if "pr-test-venue" in str(x.get("source") or "")), None)
        ok(bool(e) and e.get("status") == "대기" and e.get("elite_pass") is True,
           f"일반 정예 카드 → '대기' (실제: {e and e.get('status')})")
        ok(bool(lw) and lw.get("status") == "대기(피클검수)" and lw.get("pickle_reviewed") is False,
           f"85점 초안 → '대기(피클검수)' (실제: {lw and lw.get('status')})")
        ok(bool(im) and im.get("status") == "대기(피클검수)",
           f"달러 틈새 중요 트랙 → '대기(피클검수)' (실제: {im and im.get('status')})")
        ok(q.get("pickle_review_pending", 0) >= 2, f"pickle_review_pending = {q.get('pickle_review_pending')}")
        # 피클 검수 완료 표시 → '대기' 로 승격
        if lw:
            PP.mark_pickle_review([lw["id"]], note="테스트 검수")
            after = PP.load_queue()
            row = next((x for x in after["items"] if x.get("id") == lw["id"]), {})
            ok(row.get("pickle_reviewed") is True and row.get("status") == "대기",
               f"pickle_reviewed: true → '대기' 승격 (실제: {row.get('status')})")
    finally:
        PP.QUEUE, PP.DAILY_DIR, PP.INDEX, PP.LIVE_REG = orig_q, orig_daily, orig_idx, orig_live
        G.GUARD, G.write_state = orig_guard, orig_ws
        _FI.FAILURE_KB, _FI.SUCCESS_MEM, _FI.AB_FILE, _OH.OH_FILE = _fi_orig

    print("[5] external_publish — 공장 초안을 피클 검수 없이 내보내지 않는다")
    orig_eq, orig_ec, orig_el = EP.QUEUE, EP.CONTENT, EP.LOG
    try:
        EP.QUEUE = os.path.join(tmp, "eq.json")
        EP.CONTENT = os.path.join(tmp, "ec.json")
        EP.LOG = os.path.join(tmp, "elog.json")
        queue = {"items": [
            dict(ELITE, id="pp-reviewed", status="대기", platform="네이버 블로그", platform_key="blog",
                 pickle_reviewed=True, title="피클 검수 완료 글"),
            dict(LOWQ, id="pp-unreviewed", status="대기", platform="네이버 블로그", platform_key="blog",
                 pickle_reviewed=False, elite_pass=False, quality_score=70, title="피클 검수 안 한 초안"),
            dict(LOWQ, id="pp-waiting", status="대기(피클검수)", platform="네이버 블로그", platform_key="blog",
                 title="피클 검수 대기 글"),
        ]}
        json.dump(queue, open(EP.QUEUE, "w", encoding="utf-8"), ensure_ascii=False)
        json.dump({"items": [dict(ELITE, body=BODY + " "), dict(LOWQ, body=BODY + "  ")]},
                  open(EP.CONTENT, "w", encoding="utf-8"), ensure_ascii=False)
        cands = EP.candidates()
        ids = {c["id"] for c in cands}
        ok("pp-reviewed" in ids, "pickle_reviewed 큐 카드 → 후보 포함")
        ok("pp-unreviewed" not in ids, "검수 안 된 큐 초안 → 후보 제외")
        ok("pp-waiting" not in ids, "'대기(피클검수)' → 후보 제외")
        ok("pr-test-elite" in ids, "일반 정예 생산 카드(95점) → 후보 포함")
        ok("pr-test-lowq" not in ids, "일반 85점 공장 초안 → 후보 제외")
    finally:
        EP.QUEUE, EP.CONTENT, EP.LOG = orig_eq, orig_ec, orig_el

    print("[6] live_publish — 적체 발행 후보도 같은 관문")
    orig_lp = LP.PENDING
    try:
        LP.PENDING = os.path.join(tmp, "lp.json")
        json.dump({"items": [
            dict(ELITE, id="pp-live-ok", status="대기", platform="네이버 블로그", platform_key="blog",
                 pickle_reviewed=True, title="피클 검수 완료 라이브 글", created_at="2026-12-18T23:00:00+09:00"),
            dict(LOWQ, id="pp-live-no", status="대기", platform="네이버 블로그", platform_key="blog",
                 pickle_reviewed=False, elite_pass=False, quality_score=70,
                 title="검수 안 된 라이브 초안", created_at="2026-12-18T23:00:00+09:00"),
            dict(LOWQ, id="pp-live-wait", status="대기(피클검수)", platform="네이버 블로그", platform_key="blog",
                 title="검수 대기 라이브 글", created_at="2026-12-18T23:00:00+09:00"),
        ]}, open(LP.PENDING, "w", encoding="utf-8"), ensure_ascii=False)
        rows = LP._backlog_candidates({"items": []}, 10)
        lids = {r["id"] for r in rows}
        ok("pp-live-ok" in lids, "pickle_reviewed 카드 → 적체 후보 포함")
        ok("pp-live-no" not in lids, "검수 안 된 초안 → 적체 후보 제외")
        ok("pp-live-wait" not in lids, "'대기(피클검수)' → 적체 후보 제외")
    finally:
        LP.PENDING = orig_lp

    print()
    if FAILS:
        print(f"❌ 제작=발매 균형·검수 관문 자체 점검 실패 {len(FAILS)}건: " + " | ".join(FAILS[:5]))
        return 1
    print(f"✅ 제작=발매 균형·검수 관문 자체 점검 통과 — 분야당 {FB.DAILY_PER_FIELD}건·백프레셔 15건·"
          "일반 정예 직접 발행 / 중요 트랙 피클 검수")
    return 0


if __name__ == "__main__":
    sys.exit(main())
