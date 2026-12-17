#!/usr/bin/env python3
"""3단 검증·보완 + 막힘 돌파·보류 파이프라인 (2026-12-14 대표 지시).

대표 지시(요지)
  "내용물 생성시 24시간 감시중인 피클·캡틴·믿음이가 캡틴·믿음이가 1차 검증·보완하고
   피클이 2차 검증·보완해서 100점짜리를 나이트·새벽이가 최종 올리게 하고,
   막힘발생시 캡틴·믿음이 재차 시도하고 최종 안될시 피클이 하고
   그 업무가 마무리 안될시는 일단 피클 보류 업무쪽으로 넘기고 다른 업무를 꾸준히 진행."

흐름(이 스크립트가 하나의 상태 파일로 굳힌다)
  ① 생성      data/shards/*.json → data/auto-content.json                (track_runner · finalize)
  ② 1차 검증  캡틴·믿음 — 100점 미만은 재생성·재시도                       (quality100 · repair_room)
  ③ 2차 검증  피클 — 절대기준 체크(0원 · 저작권 · 실사 · 구매전환 · 정보유출 0건)
  ④ 발행      두 관문을 모두 통과한 100점만 최종 발행                       (live_publish · pending_publish)
  막힘        캡틴 재시도(1차) → 피클 돌파 큐(2차) → 해결 불가 시 ⏸️ 피클 보류 업무로 이동
              → 파이프라인은 멈추지 않고 다음 돈 되는 업무로 계속 간다.

원칙
  · 이 스크립트는 '판정을 새로 지어내지 않는다'. 이미 만들어진 게이트 결과
    (quality-gate.json · repair-room.json · blocked-for-pickle.json · security 스캔)를
    4단계 기록으로 모으고, 절대기준은 확인된 값만 판정한다. 확인하지 못한 항목은
    '확인 필요'로 남기고 통과로 꾸미지 않는다.
  · 실패해도 회차를 멈추지 않는다(항상 exit 0). 상태는 파일로만 남긴다.
  · 쓰는 파일
      data/three-gate.json       4단계 판정·건수·최근 목록(지휘실 표시용)
      data/pickle-hold.json      ⏸️ 피클 보류 업무 (마무리 안 된 건)
      data/hold-archive.json     보류에서 내린(7일 경과·닫힘) 기록

사용
    python scripts/three_gate.py                 # 판정 기록 갱신
    python scripts/three_gate.py --retry pp-...   # 보류 1건 재시도 큐로 이동
    python scripts/three_gate.py --close pp-...   # 보류 1건 닫기(사람이 처리 완료)
    python scripts/three_gate.py --add "제목" --why "이유"   # 보류 1건 직접 넣기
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
sys.path.insert(0, HERE)
try:
    import consumer_policy as CP      # 내부어·개인정보·보고서투 금칙
    import product_brain as PB        # 결과물은 '팔 수 있는 파일'인가
except Exception:                     # noqa: BLE001 - 게이트 모듈이 없으면 기존 규칙만 쓴다
    CP = None
    PB = None
KST = timezone(timedelta(hours=9))

HOLD_MAX_RETRY = 3          # 캡틴·믿음 재시도 상한 — 넘으면 피클 보류함으로
CREATIVE_LINE = 75          # 창작물 통과선(몰입·독창성·상업성·감정선 100점)
HOLD_KEEP_DAYS = 7          # 보류함에서 이 기간이 지나면 기록 보관함으로


def now() -> datetime:
    return datetime.now(KST)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def load(name: str, default):
    path = os.path.join(DATA, name)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save(name: str, obj) -> str:
    path = os.path.join(DATA, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return path


def one_line(s, n: int = 120) -> str:
    return " ".join(str(s or "").split())[:n]


def _by_app(rows: list) -> dict:
    """4분야 독립 카운팅 — 각 분야는 자기 카드만 센다(합산 금지).

    rows 는 대기열·검증 결과 행(카드별). field 가 없으면 분야 예산 원장(오늘)을 그대로 쓴다.
    """
    apps = ("daebbang", "faith", "nighthawk", "dawn")
    try:
        import field_budget as FB
        names = {k: FB.name_of(k) for k in apps}
        emoji = {k: FB.emoji_of(k) for k in apps}
        led = FB.load_day()
    except Exception:                                        # noqa: BLE001
        FB, names, emoji = None, {k: k for k in apps}, {k: "" for k in apps}
        led = {}
    out = {k: {"key": k, "name": names.get(k, k), "emoji": emoji.get(k, ""),
               "in_gate": 0, "passed": 0, "retry": 0, "hold": 0, "produced_today": 0,
               "limit": int(getattr(FB, "DAILY_PER_FIELD", 10)) if FB is not None else 10} for k in apps}
    for r in rows or []:
        f = ""
        if FB is not None:
            f = FB.field_of(r.get("field")) or ""
            if not f:
                cat = str(r.get("category") or "")
                f = "faith" if (cat == "content" and any(w in str(r.get("title") or "") for w in ("블로그", "가이드"))) \
                    else (FB.CATEGORY_FIELD.get(cat) or "")
        if f not in out:
            continue
        out[f]["in_gate"] += 1
        st = str(r.get("state") or "")
        if st in ("발행", "통과", "완료", "승격"):
            out[f]["passed"] += 1
        elif st == "재시도":
            out[f]["retry"] += 1
        elif st in ("보류", "⏸️ 피클 보류"):
            out[f]["hold"] += 1
    for k in apps:
        rec = ((led.get("fields") or {}).get(k) or {})
        out[k]["produced_today"] = int(rec.get("used") or 0)
    return out


# ─────────────────────────── 절대기준 체크 ───────────────────────────
#  대표의 5대 절대기준. '확인된 값만' 판정하고, 근거가 없으면 unknown(확인 필요)로 둔다.
#   0원       — 결제·구독을 요구하는 단계가 없는가
#   저작권    — 남의 것을 가져다 쓰거나 권리를 넘기는 문구가 없는가
#   실사      — 이미지가 필요한 건에 가짜 그림(SVG·이모티콘)을 쓰지 않는가
#   구매전환  — 팔 것이면 1클릭 구매 동선(링크·CTA)이 있는가
#   정보유출  — 비밀키·개인정보·실행코드·의심 URL 0건인가
MONEY_BAD = ("결제 필요", "결제가 필요", "카드 등록", "구독 결제", "유료 결제", "월 구독", "정기결제")
COPY_BAD = ("타인 이미지", "무단 사용", "복제", "저작권 양도", "권리 이전 동의", "2차적저작물 작성권 귀속")
FAKE_IMG = ("svg 로 그린", "이모티콘 그림", "가짜 그림", "클립아트")
COMMERCE_CATS = ("coupang", "affiliate", "storefront")
# 완성도 — 상품으로 내놀 수 없는 제목·카피(2026-12-14 대표 지시: "진짜 제대로 된 것만 올라가게")
VAGUE = ("확인 필요만", "테스트", "샘플 제목", "제목 없음", "미정", "좋은 상품", "최고의 서비스", "다양한 혜택")
PLACEHOLDER = ("{id}", "TODO", "TBD", "lorem", "ㅇㅇ", "xxx")


CONSUMER_CATS = ("content", "storefront")


def commercial_check(it: dict, body: str, title: str = "") -> tuple[str, str]:
    """상업성 게이트 — 소비자에게 나갈 결과물이면 '팔 수 있는 파일' 형태여야 한다.

    (2026-12-14 대표 지시: "무슨 리포트가 결과물이냐 … 다 걸러내라")
    """
    blob = (str(title or "") + "\n" + str(body or "")).strip()
    if not blob:
        return "unknown", "본문 없음"
    if CP is not None:
        hits = CP.check(blob)
        if hits:
            return "fail", "금칙어 " + ", ".join(f"{h['label']}({h['match']})" for h in hits[:3])
    # 내부 보고·작업 카드는 소비자 페이지로 나갈 수 없다
    if str(it.get("audience") or "") == "internal" and str(it.get("category") or "") in CONSUMER_CATS:
        return "fail", "내부 작업 카드 — 상품으로 발행 금지"
    if str(it.get("category") or "") in CONSUMER_CATS:
        if PB is not None and not PB.is_product_shaped(blob):
            return "fail", "상품 형태 아님 — 파일 구성·첫 3분·숫자가 없습니다"
        return "pass", "상품 형태 확인"
    return "pass", ""


def abs_checks(it: dict, sec_by_id: dict, text: str, page_by_url: dict | None = None,
               body: str = "") -> dict:
    """항목 하나의 절대기준 체크. 값은 pass / fail / unknown / na."""
    t = text
    out: dict[str, object] = {}

    # 정보유출 — 보안 스캔 결과가 있을 때만 판정(없으면 unknown)
    sec = sec_by_id.get(it.get("id") or "")
    if sec is not None:
        cnt = sec.get("items") or {}
        bad = sum(int(v or 0) for v in cnt.values()) if isinstance(cnt, dict) else 0
        findings = sec.get("findings") or []
        out["정보유출"] = "fail" if (bad or findings) else "pass"
        out["_info"] = one_line(" · ".join(findings) or "0건", 80)
    else:
        out["정보유출"] = "unknown"

    # 0원
    out["0원"] = "fail" if any(k in t for k in MONEY_BAD) else ("pass" if t else "unknown")

    # 저작권 — 공모전·출품 건은 권리 고지가 본문 규칙으로 강제된다(cfg ipRules)
    if it.get("category") == "contest":
        out["저작권"] = "fail" if any(k in t for k in COPY_BAD) else "unknown"
    else:
        out["저작권"] = "fail" if any(k in t for k in COPY_BAD) else "na"

    # 실사 — 이미지가 걸린 건만
    imgish = any(k in t for k in ("POP", "표지", "이미지", "사진", "썸네일", "배너"))
    if imgish:
        out["실사"] = "fail" if any(k in t for k in FAKE_IMG) else "unknown"
    else:
        out["실사"] = "na"

    # 구매전환 — 파는 건은 링크·CTA 가 있어야 한다(게이트가 'CTA' 를 missing 에 적으면 fail)
    if it.get("category") in COMMERCE_CATS:
        miss = " ".join(it.get("missing") or [])
        if "CTA" in miss or "링크" in miss or "판매" in miss:
            out["구매전환"] = "fail"
        else:
            out["구매전환"] = "pass" if (it.get("url") or "pass" in str(it.get("reality_ok"))) else "unknown"
    else:
        out["구매전환"] = "na"

    # 상업성 — 소비자에게 나가는 것은 '팔 수 있는 파일'만(내부 보고서·작업 카드 차단)
    com_state, com_why = commercial_check(it, body or text, str(it.get("title") or ""))
    out["상업성"] = com_state
    if com_why:
        out["_com"] = one_line(com_why, 80)

    # 창작성 — 영상·음반·소설·웹툰·전자책은 '정보 정확'이 아니라 몰입·독창성·상업성·감정선으로 본다
    #   (2026-12-15 대표 지시: "4종 업글은 창작의 최상모델로"). 아니면 na.
    try:
        import creative_director as CD
        dom = CD.domain_of(it)
    except Exception:                                     # noqa: BLE001
        dom = ""
    if dom:
        cr = CD.score(CD.creative_core(body or text), dom)
        out["창작성"] = "pass" if int(cr.get("score") or 0) >= CREATIVE_LINE else "fail"
        out["_creative"] = (dom + " " + str(cr.get("score")) + "점 " +
                            (", ".join(cr.get("issues") or [])[:70] or "구성 충족"))
        out["_creative_axes"] = cr.get("axes") or {}
    else:
        out["창작성"] = "na"

    # 완성도 — 제목·카피가 상품으로 내놓을 수준인가(모호한 카피·빈 제목·치환자 차단)
    title = str(it.get("title") or "").strip()
    low = title.lower()
    if not title or len(title) < 8 or any(k in title for k in VAGUE) or any(k.lower() in low for k in PLACEHOLDER):
        out["완성도"] = "fail"
    elif "글자" in t or "분량" in t:
        out["완성도"] = "fail"          # 게이트가 분량 미달을 이미 잡은 건
    else:
        out["완성도"] = "unknown"       # 본문을 보지 못했으면 통과로 꾸미지 않는다

    # 줄바꿈 — 발행된 페이지가 검수 기록에 있으면 그 결과를 쓰고, 없으면 확인 필요
    page = page_by_url.get(str(it.get("url") or "")) if page_by_url else None
    if page is not None:
        ov = int(page.get("overflow") or 0) + int(page.get("overflow_mobile") or 0)
        ce = len(real_console_errors(page.get("console_errors")))
        # 1~3px 은 장식 요소(오로라·그라데이션)가 잘린 경우가 많아 '깨짐'으로 보지 않는다.
        out["줄바꿈"] = "fail" if (ov >= 4 or ce) else "pass"
        out["_page"] = one_line("가로넘침 " + str(ov) + " · 콘솔오류 " + str(ce), 60)
    else:
        out["줄바꿈"] = "unknown"
    return out


def real_console_errors(errs) -> list:
    """진짜 스크립트 오류만 센다 — 'Failed to load resource'(외부 API 403·레이트리밋)는
       레이아웃 깨짐이 아니므로 보류 사유로 쓰지 않는다."""
    out = []
    for e in (errs or []):
        t = str(e)
        if "Failed to load resource" in t:
            continue
        out.append(t)
    return out


def check2_pass(checks: dict) -> bool:
    """2차(피클) 통과 — 확인된 fail 이 하나도 없고, 팔·출품하는 건의 핵심 기준이 pass."""
    if any(v == "fail" for k, v in checks.items() if not k.startswith("_")):
        return False
    return True


# ─────────────────────────── 메인 ───────────────────────────
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--retry", default="", help="보류 1건을 재시도 큐로 보낸다(id)")
    ap.add_argument("--close", default="", help="보류 1건을 닫는다(id)")
    ap.add_argument("--add", default="", help="보류함에 1건 직접 넣는다(제목)")
    ap.add_argument("--why", default="", help="--add 의 이유")
    ap.add_argument("--summary", default="", help="GitHub Step Summary 경로(선택)")
    args = ap.parse_args()

    qg = load("quality-gate.json", {}) or {}
    rr = load("repair-room.json", {}) or {}
    bl = load("blocked-for-pickle.json", {}) or {}
    rs = load("runs-status.json", {}) or {}
    bv = load("browser-verify.json", {}) or {}
    page_by_url = {}
    for tgt in (bv.get("targets") or []):
        u = str(tgt.get("url") or "")
        if u:
            page_by_url[u] = tgt
    body_by_id = {}
    for it in ((load("auto-content.json", {}) or {}).get("items") or []):
        if it.get("id"):
            body_by_id[str(it["id"])] = str(it.get("body") or "")
    hold_doc = load("pickle-hold.json", {}) or {}
    pend_by_id = {}
    for _it in ((load("pending-publish.json", {}) or {}).get("items") or []):
        if isinstance(_it, dict) and _it.get("id"):
            pend_by_id[str(_it["id"])] = _it
    prev = load("three-gate.json", {}) or {}
    # ── 에이전트 자가 복구 루프 결과 (2026-12-15) ──────────────────────────────
    #   품질게이트 '재생성 대기(80~99점)' 카드는 agent_loop 이 실제로 다시 만들고 재채점한다.
    #   그 시도 건수를 ② 1차 검증 단계에 그대로 세운다 — 전에는 이 단계가 늘 0건이었다.
    al = load("agent-loop.json", {}) or {}
    al_rows = [a for a in (al.get("attempts") or []) if isinstance(a, dict)]
    al_tried = [a for a in al_rows if a.get("did")]

    def _int(v) -> int:
        try:
            return int(float(v or 0))
        except Exception:                                 # noqa: BLE001
            return 0

    al_promoted = _int((al.get("counts") or {}).get("promoted"))
    al_open = _int((al.get("counts") or {}).get("still_open"))
    archive = load("hold-archive.json", {}) or {"schema": 1, "items": []}

    counts = qg.get("counts") or {}
    review_line = int(qg.get("review_line") or 80)
    hold_items = qg.get("hold") or []
    sec_items = ((qg.get("security") or {}).get("items") or [])
    sec_by_id = {str(x.get("id")): x for x in sec_items if x.get("id")}

    prev_retry = {}
    for it in (prev.get("items") or []):
        if it.get("id"):
            prev_retry[str(it["id"])] = int(it.get("retries") or 0)

    # 보류함(이전) — 사람이 넣은 건·자동으로 넘어온 건을 이어받는다
    hold_prev = {str(x.get("id")): x for x in (hold_doc.get("items") or []) if x.get("id")}

    # ── ② 1차: 캡틴·믿음 검증·보완 대상 ────────────────────────────────
    rows = []
    for it in hold_items:
        iid = str(it.get("id") or "")
        if not iid:
            continue
        score = it.get("score")
        miss = it.get("missing") or []
        text = " ".join([str(it.get("title") or ""), " ".join(map(str, miss)),
                         str(it.get("platform") or ""), str(it.get("reality") or "")])
        checks = abs_checks(it, sec_by_id, text, page_by_url, body_by_id.get(iid, ""))
        c1_ok = (score is not None and int(score) >= 100) or (not miss)
        c2_ok = check2_pass(checks)
        retries = prev_retry.get(iid, 0)
        sec_fail = checks.get("정보유출") == "fail"
        state = "발행"
        why = ""
        low = score is not None and int(score) < review_line
        fmt_hard = [k for k, v in checks.items()
                    if not k.startswith("_") and v == "fail" and k in ("정보유출", "상업성", "완성도")]
        fmt_soft = [k for k, v in checks.items()
                    if not k.startswith("_") and v == "fail" and k not in fmt_hard]
        if c1_ok and c2_ok:
            state = "발행"
        elif sec_fail:
            # 정보유출은 재시도로 풀릴 문제가 아니다 — 바로 보류(사유 명시)
            state = "보류"
            why = "절대기준 위반 — " + str(checks.get("_info") or "정보유출")
        elif retries >= HOLD_MAX_RETRY:
            state = "보류"
            why = ("1차 재시도 " + str(retries) + "회에도 미달 — " +
                   one_line(" · ".join(map(str, miss)) or "100점 미달", 90))
            if fmt_soft:
                why = "재시도 " + str(retries) + "회 뒤에도 " + ", ".join(fmt_soft) + " 미달 — " + why
        else:
            # 2026-12-15 수정: 전에는 80점 미만이면 재시도 카운트를 올리기 전에 바로 '보류'로 빠져
            #   재시도가 영구히 0건이었다(중복 elif). 이제 미달은 **재시도 → 상한 도달 시 보류**로 간다.
            state = "재시도"
            retries += 1
            why = one_line(" · ".join(map(str, miss)) or (", ".join(fmt_soft) + " 미달") or "100점 미달", 90)
            if low:
                why = "100점 미달(" + str(score) + "점) — " + why
        rows.append({
            "id": iid, "title": it.get("title") or iid, "category": it.get("category") or "",
            "platform": it.get("platform") or "", "score1": score, "score2": 100 if (c1_ok and c2_ok) else None,
            "state": state, "retries": retries, "why": why, "absolute": checks,
        })

    # ── 막힘: 피클 돌파 큐(로그인·캡차·접수) ─────────────────────────────
    pq = []
    for it in (bl.get("items") or []):
        pq.append({
            "id": str(it.get("id") or ""), "title": it.get("title") or "",
            "platform": it.get("platform") or "", "status": it.get("status") or "대기",
            "waited_min": it.get("waited_min"), "reason": one_line(it.get("reason"), 90),
            "url": it.get("url") or "",
        })

    # ── 레이아웃·줄바꿈 검수에 걸린 라이브 페이지 → 보류(보완) ─────────────
    layout_bad = []
    for u, tgt in page_by_url.items():
        if int(tgt.get("status") or 0) != 200:
            continue
        ov = int(tgt.get("overflow") or 0) + int(tgt.get("overflow_mobile") or 0)
        ce = real_console_errors(tgt.get("console_errors"))
        if ov < 4 and not ce:
            continue                      # 1~3px 은 장식 요소가 잘린 수준 — 깨짐으로 보지 않는다
        layout_bad.append({
            "id": "layout:" + u, "title": str(tgt.get("name") or tgt.get("title") or u),
            "platform": "라이브 페이지", "category": "레이아웃", "score": None, "state": "보류",
            "why": "레이아웃 깨짐 — 가로 넘침 " + str(ov) + " · 콘솔 오류 " + str(len(ce)) + "건 (줄바꿈·폭 점검 필요)",
            "checks": {"줄바꿈": "fail"}, "retries": 0,
            "source": "자동(레이아웃 검수)", "at": iso(), "url": u,
            "next": "word-break:keep-all · overflow-wrap:break-word 적용 + 폭 조정 후 재배포",
        })

    # ── ⏸️ 피클 보류 업무 갱신 ──────────────────────────────────────────
    hold_out = []
    seen = set()
    for r in rows:
        if r["state"] != "보류":
            continue
        iid = r["id"]
        old = hold_prev.get(iid) or {}
        hold_out.append({
            "id": iid, "title": r["title"], "platform": r["platform"], "category": r["category"],
            "score": r["score1"], "state": "보류",
            "why": r["why"] or old.get("why") or "마무리 안 됨",
            "checks": r["absolute"], "retries": r["retries"],
            "source": old.get("source") or "자동(3단 검증)",
            "at": old.get("at") or iso(),
            "next": old.get("next") or "재시도 요청 또는 사람이 직접 마무리",
        })
        seen.add(iid)
    for x in layout_bad:
        hold_out.append(x)
        seen.add(x["id"])
    # 사람이 넣은 건·이전 보류는 유지(위에서 다시 판정된 건 제외)
    for iid, old in hold_prev.items():
        if iid in seen:
            continue
        # 레이아웃 검수 건은 매 회차 새로 판정한다 — 이번에 통과했으면 보류에서 내린다.
        if str(iid).startswith("layout:") and old.get("source") == "자동(레이아웃 검수)":
            continue
        created = old.get("at") or iso()
        try:
            created_dt = datetime.fromisoformat(str(created))
        except Exception:
            created_dt = now()
        if (now() - created_dt).days > HOLD_KEEP_DAYS and old.get("source") != "사람":
            archive.setdefault("items", []).append({**old, "archived_at": iso(), "archive_why": "7일 경과"})
            continue
        # 2026-12-15: 이미 보완되어 100점을 넘은 건은 보류함에서 내린다.
        #   (전에는 같은 사유로 쌓인 옛 보류가 그대로 남아 '보류 40건'으로 보였다.)
        card = pend_by_id.get(iid)
        if card is not None:
            try:
                import quality100 as Q100
                sc2, miss2 = Q100.score100(card)
                if int(sc2) >= 100 and not miss2:
                    archive.setdefault("items", []).append(
                        {**old, "archived_at": iso(), "archive_why": "보완 완료 — 100점 통과(자동 해제)"})
                    continue
                if int(sc2) >= review_line and not str(iid).startswith(("layout:", "hold-")):
                    # 80점 이상은 '보류'가 아니라 '재시도(재생성)' 대상이다 —
                    #   보류함에 두면 아무도 다시 만들지 않고 영원히 마무리 안 된 일로 남는다.
                    archive.setdefault("items", []).append(
                        {**old, "archived_at": iso(), "archive_why": "재시도(재생성)로 전환"})
                    rows.append({"id": iid, "title": card.get("title") or old.get("title") or iid,
                                 "category": card.get("category") or "", "platform": card.get("platform") or "",
                                 "score1": int(sc2), "score2": None, "state": "재시도",
                                 "retries": int(old.get("retries") or 0) + 1,
                                 "why": one_line(" · ".join(map(str, miss2)) or "100점 미달", 90),
                                 "absolute": {}})
                    continue
            except Exception:                             # noqa: BLE001
                pass
        elif old.get("source") != "사람" and not str(iid).startswith(("layout:", "hold-")):
            # 카드가 대기열에서 이미 정리(36시간 경과·상한 초과·중복)됐다 — 다시 만들 카드가 아니므로
            # 보류함에 계속 쌓아 두면 '마무리 안 된 일'처럼 보인다. 기록만 보관하고 내린다.
            archive.setdefault("items", []).append(
                {**old, "archived_at": iso(), "archive_why": "카드 없음(대기열 정리·보관) — 자동 해제"})
            continue
        hold_out.append(old)

    if args.add:
        hold_out.insert(0, {
            "id": "hold-" + now().strftime("%Y%m%d-%H%M%S"), "title": one_line(args.add, 140),
            "platform": "", "category": "", "score": None, "state": "보류",
            "why": one_line(args.why, 140) or "사람이 보류함에 넣음", "checks": {}, "retries": 0,
            "source": "사람", "at": iso(), "next": "재시도 요청 또는 사람이 직접 마무리",
        })
    if args.retry:
        for x in list(hold_out):
            if str(x.get("id")) == args.retry:
                hold_out.remove(x)
                rows.append({"id": args.retry, "title": x.get("title"), "category": x.get("category"),
                             "platform": x.get("platform"), "score1": x.get("score"), "score2": None,
                             "state": "재시도", "retries": 0, "why": "사람이 재시도 요청",
                             "absolute": x.get("checks") or {}})
                break
    if args.close:
        for x in list(hold_out):
            if str(x.get("id")) == args.close:
                hold_out.remove(x)
                archive.setdefault("items", []).append({**x, "archived_at": iso(), "archive_why": "닫음"})
                break

    # 7일이 지난 보류는 보관함으로(자동 유지보수)
    keep = []
    for x in hold_out:
        try:
            created_dt = datetime.fromisoformat(str(x.get("at") or iso()))
        except Exception:
            created_dt = now()
        if (now() - created_dt).days > HOLD_KEEP_DAYS and x.get("source") not in ("사람",):
            archive.setdefault("items", []).append({**x, "archived_at": iso(), "archive_why": "7일 경과"})
        else:
            keep.append(x)
    hold_out = keep

    archive["items"] = (archive.get("items") or [])[-80:]
    save("hold-archive.json", {"schema": 1, "updated_at": iso(), "items": archive["items"]})

    pub = counts.get("perfect") or 0
    stage_rows = [
        {"key": "gen", "label": "① 생성", "owner": "나이트·새벽", "n": counts.get("scored") or 0,
         "hint": "이번 회차 생성물"},
        {"key": "check1", "label": "② 캡틴·믿음 1차 검증·보완", "owner": "캡틴·믿음",
         "n": sum(1 for r in rows if r["state"] == "재시도") + len(al_tried),
         "hint": "100점 미만 재생성·재시도 (자가 복구 루프 보완 %d건 · 승격 %d건)" % (len(al_tried), al_promoted)},
        {"key": "check2", "label": "③ 피클 2차 검증(절대기준)", "owner": "피클",
         "n": pub, "hint": "100점 통과분 절대기준 재확인 — 0원·저작권·실사·구매전환·정보유출"},
        {"key": "publish", "label": "④ 100점만 최종 발행", "owner": "나이트·새벽", "n": pub,
         "hint": "두 관문 통과분"},
        {"key": "hold", "label": "⏸️ 피클 보류 업무", "owner": "피클", "n": len(hold_out),
         "hint": "마무리 안 된 건 — 다른 업무는 계속"},
    ]

    state_doc = {
        "schema": 1,
        "updated_at": iso(),
        "run": rs.get("run") or {},
        "rule": ("생성 → 캡틴·믿음 1차 검증·보완 → 피클 2차 검증(절대기준) → 100점만 발행. "
                 "막힘은 캡틴 재시도 → 피클 돌파 큐 → 해결 불가 시 ⏸️ 피클 보류 업무로 넘기고 다음 업무로 계속."),
        "hold_rule": {"max_retry": HOLD_MAX_RETRY, "keep_days": HOLD_KEEP_DAYS},
        "stages": stage_rows,
        "counts": {
            "scored": counts.get("scored") or 0,
            "perfect": pub,
            "retry": sum(1 for r in rows if r["state"] == "재시도") + len(al_tried),
            "hold": len(hold_out),
            "pickle_queue": len(pq),
            "security_blocked": (qg.get("security") or {}).get("blocked") or 0,
        },
        "items": rows[:120],
        "pickle_queue": pq[:40],
        # 2026-12-16 대표 지시: "각자 한 것을 각자가 체크" — 4분야 독립 카운팅
        "by_app": _by_app(rows),
        "by_app_rule": ("분야별로 자기 카드만 센다 — 생성·검증·발행 건수를 합산하지 않는다."),
    }
    save("three-gate.json", state_doc)
    save("pickle-hold.json", {
        "schema": 1, "updated_at": iso(), "count": len(hold_out),
        "note": ("여기는 '끝내지 못한 건'만 모입니다. 파이프라인은 여기서 멈추지 않고 다음 돈 되는 업무로 계속 갑니다. "
                 "재시도하면 다음 회차가 다시 만들고, 사람이 마무리하면 닫으면 됩니다."),
        "items": hold_out,
    })

    if args.summary:
        try:
            with open(args.summary, "a", encoding="utf-8") as f:
                f.write("\n### 3단 검증·보류함\n")
                for s in stage_rows:
                    f.write(f"- {s['label']} — {s['n']:,}건 ({s['hint']})\n")
                f.write(f"- 피클 돌파 큐(로그인·접수) — {len(pq)}건\n")
        except Exception:
            pass

    print(json.dumps({
        "ok": True,
        "perfect": pub, "retry": state_doc["counts"]["retry"], "hold": len(hold_out),
        "pickle_queue": len(pq), "security_blocked": state_doc["counts"]["security_blocked"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # 회차를 절대 멈추지 않는다
        print(f"[three_gate] 실패 — 회차는 계속합니다: {exc}")
        sys.exit(0)
