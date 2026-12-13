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
sys.path.insert(0, HERE)
import security_gate as SG  # noqa: E402 - 보안 게이트(필수 통과 항목)
import reality_gate as RG  # noqa: E402 - 현실성 게이트(2·3차 교차검수)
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
SKIP_STATUS = {"완료", "접수완료", "게시완료", "종결", "중복", "보류", "폐기"}

# 2026-12-13 대표 지시("이미 끝난 건 큐 정리")로 닫은 공모전.
# production_bank.py가 다음 회차에 같은 공모전을 새 ID로 다시 만들기 때문에,
# 카드 status만 고치면 큐에 되살아난다. 그래서 제목으로 한 번 더 막는다.
# 다시 도전할 회차가 오면 이 목록에서 그 줄만 지우면 된다.
CLOSED_CONTESTS = [
    {"match": "K-water AI 경진대회", "why": "접수 완료 — 2026-12-12 최종 ZIP 2건 제출(증빙 deliverables/contests/k-water-2026-12-12)"},
    {"match": "신용보증재단 캐릭터", "why": "접수 완료 — 2026-12-04 캐릭터 3종 기접수(발표 12/18)"},
    {"match": "AladdinX", "why": "접수 완료 — 매경 AladdinX 신청(2026-12-10 대기자 84번)"},
    {"match": "Open Agentic Web", "why": "접수 완료 — 「NeighborCover」 기출품(마감 2027-01-11)"},
    {"match": "Codegeist", "why": "접수 완료 — 출품 완료, ECOHELP-193628 보안 설문만 별도 일정으로 관리"},
    {"match": "해양안전 마일리지앱", "why": "자격 불가 — 부산지역 대학 재학생 3인 이내 팀 한정(대표 단독 접수 불가)"},
    {"match": "대구 리빙랩", "why": "종결 — 대표 2026-12-11 \"4번은 패쓰하자\" + 3인 전원 오프라인 필수"},
    {"match": "국가유산 재난안전", "why": "출품 불가 — 요강이 AI 전적 활용 작품 불가 + 수상 시 ai/psd 원본 필수"},
    {"match": "테크포임팩트", "why": "모집 종료 — 26-2학기 사회혁신가 모집 마감 2026-07-19, 9~12월 진행 중(2026-12-13 확인)"},
    {"match": "공공데이터 활용 창업경진대회", "why": "기간 종료 — 행안부 제14회 통합공고 예선 ~2026-08(2027 예선은 4월경)"},
    {"match": "대구·경남 생활 아이디어", "why": "공고 없음 — 해당 명칭 실제 공고 미확인"},
    {"match": "천안시 AI 기본사회", "why": "자격 불가 — 전국 대학(원)생 2~4인 팀 + 전원 재학증명서·본선 오프라인 필수"},
    {"match": "아르콘의 AI디어", "why": "접수 완료 — 2026-12-13 팬아트 게시판 게시(캐릭터 까망중, [응모] 남는 30분) https://zeus.com2us.com/p/d0db2d33-2286-498b-b71d-e4b80ae0382a · 발표 2027-01-07"},
]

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
    closed = []
    sec_blocked: list = []
    reality_blocked: list = []
    for it in items:
        sc, miss = score100(it)
        # ── 보안 게이트(필수) — 2026-12-13 대표 지시: 하나라도 걸리면 점수 0 · 즉시 폐기 ──
        sec_text = "\n".join([str(it.get("title") or ""), str(it.get("body") or ""),
                              " ".join(str(t) for t in (it.get("tags") or [])),
                              " ".join(str((c or {}).get("url") or "") for c in (it.get("cta") or []))])
        sec = SG.scan(sec_text)
        if not sec["ok"]:
            sc = 0
            miss = ["보안:" + f["kind"] for f in sec["findings"]][:4]
            it["status"] = "폐기"
            it["security_blocked"] = sec["items"]
            sec_blocked.append({"id": it.get("id"), "title": str(it.get("title") or "")[:80],
                                "platform": it.get("platform"), "items": sec["items"],
                                "findings": [f["kind"] for f in sec["findings"]][:4]})
        # ── 현실성 게이트(필수) — 엉뚱한 주제·구매자 없는 상품·과장은 폐기(2026-12-13 대표 지시) ──
        terminal = str(it.get("status") or "") in SKIP_STATUS
        rt = RG.check(it)
        if not rt["ok"] and not terminal:
            sc = 0
            codes = [f["code"] for f in rt["findings"] if f["severity"] == "block"]
            miss = ["현실성:" + c for c in codes][:4]
            it["status"] = "폐기"
            it["reality_blocked"] = codes
            reality_blocked.append({"id": it.get("id"), "title": str(it.get("title") or "")[:80],
                                    "platform": it.get("platform"), "codes": codes,
                                    "why": [f["why"] for f in rt["findings"] if f["severity"] == "block"][:3]})
        rec = {
            "id": it.get("id"), "title": it.get("title"), "platform": it.get("platform"),
            "platform_key": it.get("platform_key") or it.get("category"),
            "category": it.get("category"), "actor": it.get("actor"), "made_by": it.get("made_by"),
            "status": it.get("status"), "score": sc, "missing": miss,
            "security_ok": bool(sec["ok"]), "security": sec["items"],
            "reality_ok": bool(rt["ok"]), "reality": rt["level"],
            "reality_findings": [f["code"] for f in rt["findings"]],
            # 실행 주체 배지 — 검수/필터 내역에도 누가 했는지 남긴다
            "actor": it.get("actor") or ("피클" if needs_external(it) else "나이트"),
            "stage": "필터",
            "badge": "[%s] 두뇌→필터%s" % (it.get("actor") or ("피클" if needs_external(it) else "나이트"),
                                          " · 보안차단" if not sec["ok"] else ""),
            "url": it.get("platform_url") or it.get("url") or "",
        }
        scored += 1
        if not sec["ok"] or (not rt["ok"] and not terminal):
            continue                              # 보안·현실성 폐기 — 발행·재생성 대상 아님(점수 0)
        if str(it.get("status") or "") in SKIP_STATUS:
            continue                              # 완료·종결·중복 — 돌파 대기 아님
        cm = next((c for c in CLOSED_CONTESTS if c["match"] in str(it.get("title") or "")), None)
        if cm:
            closed.append({"id": it.get("id"), "title": it.get("title"), "why": cm["why"]})
            continue                              # 이미 닫은 공모전 — 새 ID로 다시 만들어져도 큐 제외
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
    published = max(0, len(items) - len(queue) - len(regen) - len(hold) - len(closed))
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
        "cross_gate": [
            "2차 현실성 — 우리 상품군 적합·구매자/수요 근거·실행 가능·과장/허구 없음(reality_gate 규칙)",
            "3차 교차검수 — 다른 두뇌가 실제 구매 수요·적합성·전환 경로·허구 여부를 재판정(factory_engines·captain-ai)",
        ],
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
                   "hold": len(hold), "blocked": len(queue), "done": len(done), "closed": len(closed)},
        "closed": closed[:20],
        "regen": regen[:20],
        "hold": hold[:20],
        "security": {
            "rule": "필수 통과 — 비밀키·개인정보·XSS·의심 URL 중 하나라도 있으면 점수 0 · 폐기(발행 0건)",
            "scanned": scored, "blocked": len(sec_blocked), "items": sec_blocked[:20],
        },
        "reality": {
            "rule": "필수 통과(2·3차) — 껍데기·제목/본문 불일치·복붙 템플릿·상품군 밖 주제·구매자 없음·"
                    "수요 근거 없음·전환 경로 없음·과장/보증은 점수 0 · 폐기",
            "scanned": scored, "blocked": len(reality_blocked), "items": reality_blocked[:20],
            "codes": {"shell": "본문 450자 미만 껍데기", "title_body_mismatch": "제목·본문 다른 주제",
                      "template_mismatch": "온라인 주제에 매장 영업 복붙", "off_catalog": "우리 상품군 밖 상품 기획",
                      "no_buyer": "구매자 미확인", "no_demand": "수요 근거 없음", "no_conversion": "전환 경로 없음",
                      "overpromise": "과장·보증 표현", "broken_text": "깨진 문자", "internal_only": "내부 운영 문구"},
        },
    }
    if sec_blocked or reality_blocked:
        # 보안·현실성 폐기 카드는 다시 발행되지 않도록 상태를 남긴다(본문은 그대로 두고 상태만).
        try:
            pend2 = load("pending-publish.json", {})
            changed = False
            sec_ids = {b.get("id") for b in sec_blocked}
            real_ids = {b.get("id") for b in reality_blocked}
            for x in (pend2.get("items") or []):
                if str(x.get("status") or "") == "폐기":
                    continue
                if x.get("id") in sec_ids or x.get("id") in real_ids:
                    x["status"] = "폐기"
                    x["security_blocked" if x.get("id") in sec_ids else "reality_blocked"] = "게이트"
                    changed = True
            if changed:
                save("pending-publish.json", pend2)
        except Exception:                                 # noqa: BLE001
            pass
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
        print(f"  현실성 폐기 {gate['reality']['blocked']}건 · 보안 폐기 {gate['security']['blocked']}건")
        for it in gate["regen"][:5]:
            print(f"  ↻ 재생성 {it['score']}점 · {it['title']} ({', '.join(it['missing'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
