#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🔥 쿠팡 수익공장 V2 — ACTUAL COMMISSION 엔진 자체 점검 (2026-12-22 #58293 · #58309 · #58334).

네트워크 0회 · 저장소 data 무변경 (임시 폴더에서만 CSV 임포트·Winner 추출 검증).
  · 콘텐츠 원본 18종 × 10앵글 = 180개 (A-01 문제해결형 ~ A-10 실사용형)
  · 15초 5비트 스토리보드 (0~1.5s 훅 / 2~5s 사용 장면 / 5~8s 문제 공감 / 8~12s 해결 / 12~15s 번호 CTA)
  · CTA 👆<N번>검색👆 · [광고] · AI 생성 미디어 포함 · 공정위 고지 · content_id 06-01 형식(1000 이상 4자리)
  · QA: 금지어 0 · 개인정보 0 · 고지 누락 0 · 동일 상품 내 앵글 간 유사도 < 임계값(0.55)
  · 정직: 실측 0원(orders 0 · commission_krw 0) · winners cold_start (추정으로 승자 만들기 0)
  · 인기순(#58334): popularity_rank · sort_basis · estimated_popularity → 실판매 시 actual_sales_popularity
  · CSV/JSON 임포트: content_id 귀속 · 앵글 미상은 상품 롤업만 · Winner 추출 · 증폭 큐 생성

    python3 scripts/test_coupang_revenue_engine.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
ENGINE = os.path.join(HERE, "coupang_revenue_engine.py")
BOARD = os.path.join(DATA, "coupang-v2-board.json")
DB = os.path.join(DATA, "coupang-revenue-db.json")
CONTENT = os.path.join(DATA, "coupang-v2-content.json")
WINNERS = os.path.join(DATA, "coupang-winners.json")

FAILS: list[str] = []


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


def main() -> int:
    print("🔥 coupang_revenue_engine 자체 점검 (2026-12-22)")

    # 1) 엔진 파일 존재 + 문법(실제 실행은 selftest 서브프로세스)
    ok(os.path.exists(ENGINE), "scripts/coupang_revenue_engine.py 존재")

    # 2) 저장소 산출물 (data/)
    ok(os.path.exists(CONTENT), "data/coupang-v2-content.json 존재")
    ok(os.path.exists(DB), "data/coupang-revenue-db.json 존재")
    ok(os.path.exists(WINNERS), "data/coupang-winners.json 존재")
    ok(os.path.exists(BOARD), "data/coupang-v2-board.json 존재")
    if not all(os.path.exists(p) for p in (CONTENT, DB, WINNERS, BOARD)):
        print("\n❌ 실패 %d건: %s" % (len(FAILS), "; ".join(FAILS)))
        return 1

    content_doc = json.load(open(CONTENT, encoding="utf-8"))
    db = json.load(open(DB, encoding="utf-8"))
    winners = json.load(open(WINNERS, encoding="utf-8"))
    board = json.load(open(BOARD, encoding="utf-8"))
    contents = content_doc.get("contents") or []

    # 3) 180개 원본 · 10앵글 · 5비트 · 고지
    ok(len(contents) == 180, f"콘텐츠 원본 180개 ({len(contents)})")
    ok(len({c.get("angle") for c in contents}) == 10, "앵글 10종 (A-01~A-10)")
    ok(len({c.get("product_id") for c in contents}) == 18, "상품 18종")
    beats = ["hook", "use_scene", "problem", "solution", "cta"]
    ok(all([b.get("beat") for b in (c.get("storyboard") or [])] == beats for c in contents),
       "모든 콘텐츠 15초 5비트 스토리보드")
    ok(all("👆<" in c.get("cta", "") and ">검색👆" in c.get("cta", "") for c in contents),
       "모든 콘텐츠 CTA 👆<N번>검색👆")
    ok(all("[광고]" in c.get("caption", "") and "AI 생성 미디어 포함" in c.get("caption", "")
           for c in contents), "모든 캡션 [광고] · AI 생성 미디어 포함")
    ok(all(c.get("disclosure", "").startswith("이 포스팅은 쿠팡 파트너스") for c in contents),
       "모든 콘텐츠 공정위 쿠팡파트너스 고지")
    ok(all(len(c.get("points") or []) == 3 for c in contents), "모든 콘텐츠 3줄 포인트")
    ok(all("-" in c.get("content_id", "") and c.get("content_alt_id", "").startswith("P")
           for c in contents), "content_id 06-01 형식 + 보조 id P06-A01")
    ok(any(c["content_id"] == "06-01" for c in contents), "06-01 content_id 존재 (직관적 번호)")

    # 4) QA · 정직(실측 0원)
    qa = board.get("qa") or {}
    ok(qa.get("checked") == 180 and qa.get("passed") == 180, f"QA 통과 180/180 ({qa.get('passed')})")
    ok(qa.get("dup_flagged") == 0 and float(qa.get("max_similarity") or 0) < float(qa.get("threshold") or 0.55),
       f"중복 플래그 0 · 최대 유사도 {qa.get('max_similarity')} < 임계 {qa.get('threshold')}")
    ok(qa.get("banned_hits") == 0 and qa.get("pii_hits") == 0 and qa.get("missing_disclosure") == 0,
       "금지어 0 · 개인정보 0 · 고지 누락 0")
    k = board.get("kpi") or {}
    ok(k.get("generated_contents") == 180 and k.get("passed_qa") == 180,
       f"보드 KPI 생성 {k.get('generated_contents')} · 검수 통과 {k.get('passed_qa')}")
    ok(k.get("render_queued") == 12, f"렌더 큐 12건 (상위 6종×2앵글) — {k.get('render_queued')}")
    ok(k.get("commission_krw") == 0 and k.get("orders") == 0 and k.get("coupang_clicks") == 0,
       "실측 커미션·주문·쿠팡클릭 0원 유지(추정치 채우기 0)")
    t = db.get("totals") or {}
    ok(t.get("commission_krw") == 0 and t.get("orders") == 0 and t.get("sales_krw") == 0,
       "DB 실측 합계 0원 (actual_only)")
    ok(db.get("actual_only") is True and len(db.get("contents") or []) == 180, "DB content_id 180행 · actual_only")
    row0 = (db.get("contents") or [{}])[0]
    for f in ("product_id", "content_id", "angle", "platform", "views", "link_clicks", "hub_visits",
              "number_searches", "coupang_clicks", "orders", "sales_krw", "commission_krw",
              "rating_stars", "status", "actual_clicks", "actual_orders", "actual_commission_krw",
              "actual_refund_krw", "net_revenue_krw", "quality_score", "quality_status",
              "failure_class"):
        if f not in row0:
            ok(False, f"DB 행 필수 필드 누락: {f}")
            break
    else:
        ok(True, "DB 행 스키마 필드 완비(Failure·Quality·Attribution 포함)")
    ok(all(r.get("status") in ("queued", "approved", "published") for r in db.get("contents") or []),
       "DB status 값 유효(queued|approved|published)")

    # 4-b) 2026-12-22 #58387 — Failure Hunter · Quality Gate · Revenue Attribution
    fh = board.get("failure_hunter") or {}
    ok(set(fh.get("classes") or []) == {"HOOK_PROBLEM", "CTA_PRODUCT_PROBLEM",
                                        "PRICE_COMPETITIVENESS_PROBLEM", "WINNER", "NO_DATA_YET"},
       "Failure Hunter 5분류 클래스")
    ok((fh.get("counts") or {}).get("NO_DATA_YET") == 180 and
       sum((fh.get("counts") or {}).values()) == 180,
       f"Failure Hunter 초기 NO_DATA_YET 180 — {fh.get('counts')}")
    ok("views" in str(fh.get("rules", {})) and "link_clicks" in str(fh.get("rules", {})) and
       "orders" in str(fh.get("rules", {})), "Failure Hunter 규칙 4종 문서화")
    qg = board.get("quality_gate") or {}
    qc = qg.get("counts") or {}
    ok(all(k in qc for k in ("DISCARD", "REWORK", "PUBLISH_QUEUE", "WINNER")) and
       sum(qc.values()) == 180, f"Quality Gate 3단 집계 — {qc}")
    ok(qg.get("thresholds") == {"discard_below": 70, "publish_from": 85},
       "Quality Gate 임계값 — <70 DISCARD · 70~85 REWORK · ≥85 PUBLISH_QUEUE · orders>0 WINNER")
    ok(k.get("discarded") == qc.get("DISCARD") and k.get("rework") == qc.get("REWORK") and
       k.get("publish_queue") == qc.get("PUBLISH_QUEUE") and k.get("winners") == qc.get("WINNER"),
       f"kpi 상태별 개수 — discarded {k.get('discarded')} · rework {k.get('rework')} · publish_queue {k.get('publish_queue')} · winners {k.get('winners')}")
    ra = board.get("revenue_attribution") or {}
    ok(all(ra.get(f) == 0 for f in ("actual_clicks", "actual_orders", "actual_commission_krw",
                                     "actual_refund_krw", "net_revenue_krw")) and
       ra.get("expected_revenue_krw") == 0 and ra.get("actual_only") is True,
       "Revenue Attribution 초기 0원(actual_* 5필드 · expected 별도 분리)")
    ok(k.get("actual_clicks") == 0 and k.get("actual_orders") == 0 and k.get("actual_commission_krw") == 0
       and k.get("actual_refund_krw") == 0 and k.get("net_revenue_krw") == 0,
       "kpi actual_* · net_revenue_krw 0원 유지")

    # 5) Winner Replication (cold_start 정직 표기)
    ok(winners.get("status") == "cold_start", f"winners cold_start ({winners.get('status')})")
    ok("실제 클릭·주문 데이터 축적 대기" in str(winners.get("notice", "")), "cold_start 정직 문구")
    ok(not (winners.get("winner_angles") or []) and not (winners.get("replication_queue") or []),
       "실데이터 0건 — 승자·증폭 큐 0 (추정 생성 0)")
    bw = board.get("winners") or {}
    ok(bw.get("status") == "cold_start", "보드 winners cold_start")

    # 6) 인기순(#58334) · ECO 1~10 매핑
    ok(board.get("sort_mode") in ("estimated_popularity", "actual_sales_popularity"),
       f"정렬 모드 {board.get('sort_mode')}")
    ok(bool(board.get("sort_basis")), "sort_basis(초기 추정 인기순 정직 표기) 존재")
    tops = board.get("top_products") or []
    ok([p.get("popularity_rank") for p in tops] == list(range(1, len(tops) + 1)) and len(tops) == 10,
       "top_products 인기순 1~10 정렬")
    ok(all(p.get("popularity_score") is not None for p in tops), "각 상품 popularity_score 존재")
    ok(len(board.get("popularity_ranking") or []) == 18, "popularity_ranking 18종 전체")
    ok(len(board.get("pipeline_10_steps") or []) == 10, "pipeline_10_steps 10단계(ECO 1~10 매핑)")
    ok(all(s.get("eco_no") and s.get("eco_name") for s in board.get("pipeline_10_steps") or []),
       "pipeline 단계별 eco_no·eco_name")
    ok(len(board.get("angle_summary") or []) == 10, "angle_summary 10앵글")
    ok(len(board.get("render_queue") or []) == 12, "render_queue 12건")

    # 7) 셀프테스트(임시 DB) — CSV 임포트·Winner 추출·실판매 인기순 승격
    r = subprocess.run([sys.executable, ENGINE, "--selftest"], capture_output=True, text=True, timeout=240)
    if r.returncode == 0:
        n = sum(1 for ln in (r.stdout or "").splitlines() if "✅" in ln)
        ok(True, f"selftest 통과 — temp CSV→귀속→Winner 추출→인기순 승격 {n}항목")
    else:
        tail = (r.stdout or "")[-400:] + (r.stderr or "")[-300:]
        ok(False, "selftest 실패: " + tail.replace("\n", " ")[:300])

    # 8) selftest 후에도 실제 DB 가 0원 깨끗한지 재확인
    db_after = json.load(open(DB, encoding="utf-8"))
    ta = db_after.get("totals") or {}
    ok(ta.get("commission_krw") == 0 and ta.get("orders") == 0 and
       all(int(ta.get(f) or 0) == 0 for f in ("actual_clicks", "actual_orders", "actual_commission_krw",
                                              "actual_refund_krw", "net_revenue_krw")),
       "selftest 후 실제 DB 실측·순수익 0원 유지")

    print("\n" + ("✅ 통과" if not FAILS else "❌ 실패 %d건: %s" % (len(FAILS), "; ".join(FAILS))))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
