#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""바이럴 릴스·쇼츠 무인 엔진 자체 점검 (2026-12-21 · 네트워크 0회 · 저장소 data 무변경).

무엇을 확인하나
  · 후킹 공식 라이브러리 26개(고유 id·필수 키·템플릿 자리표시자·정규식)
  · 주제 은행: 사실 항목 2개 이상 · 개인정보/금칙/피클 홍보 0건
  · 점수 게이트: 강한 훅은 통과(80+), 인사로 시작하는 약한 훅은 탈락 · 가중치 합 1.0
  · 대본 생성: 100% 자체 작성 표시 · 보안/정책/TOP50/금칙 하드 게이트 통과 · 개수 일치
  · 하드 게이트: 개인정보·금칙어가 들어가면 점수와 무관하게 탈락
  · 실적 피드백: 조회수 높은 공식의 가중치 > 낮은 공식 · 길이·시간대·상위 훅 학습
  · 주간 기획: 7일 × 2슬롯 · 같은 날 중복 주제 0 · 예약 시각 미래 · 표(MD) 생성
  · 발행 연동: social_dispatch 가 읽는 카드 형식(한 줄 소구·본문·해시태그) 통과 · 중복 대기 방지
  · 리프레시: 저조회·오래된 영상만 후보 · 공모전/음악 채널 제외 · dry-run 은 반영 안 함
  · tick 멱등: 같은 시각 두 번 돌려도 대본·대기열이 중복되지 않는다

    python scripts/test_viral_reels_engine.py
"""
from __future__ import annotations

import copy
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# 자체 점검은 네트워크 0회 — FreeHub 대본 다듬기(1순위)는 실제 회차에서만 돌린다.
os.environ["VIRAL_REELS_FREEHUB"] = "0"
KST = timezone(timedelta(hours=9))

FAILS: list[str] = []


PINNED_TOP50_THEMES = ("health", "selfhelp", "money", "ai", "business", "cooking")


def pinned_top50():
    """실시간 TOP50 상위 테마가 시간마다 바뀌어도 시험 결과는 같아야 한다.

    2026-12-21: health 가 7위로 밀려 점수 시험이 preflight 를 막음 → 고정.
    2026-12-23: TOP50 상위 6개가 fiction·health·kids 로 바뀌어 '게이트 통과 주제 6개(<7)' 로
    preflight(=오토파일럿 전체)가 또 막힘 → 주제 은행·생성 시험도 같은 고정 테마로 검사한다.
    (실제 TOP50 게이트 allowed() 코드는 그대로 돌린다 — 데이터만 고정)
    """
    import top50 as T50

    class _Pin:
        def __enter__(self):
            self._orig = T50.load
            T50.load = lambda force=False: {"themes": [{"id": t, "count": 5} for t in PINNED_TOP50_THEMES],
                                            "items": []}
            return T50

        def __exit__(self, *exc):
            T50.load = self._orig
            return False

    return _Pin()


def ok(cond: bool, msg: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        FAILS.append(msg)


class TempPaths:
    """쓰기 경로를 임시 폴더로 돌린다(저장소 data 무변경)."""

    def __init__(self, V, tmp: str):
        self.V, self.tmp = V, tmp
        self.names = ("TRENDS_PATH", "FEEDBACK_PATH", "STATS_PATH", "PLAN_PATH", "PLAN_DIR",
                      "QUEUE_PATH", "REFRESH_PATH", "STATE_PATH", "PENDING_PATH")
        self.saved: dict = {}

    def __enter__(self):
        for n in self.names:
            self.saved[n] = getattr(self.V, n)
            old = self.saved[n]
            if n == "PLAN_DIR":
                setattr(self.V, n, os.path.join(self.tmp, "viral-reels"))
            else:
                setattr(self.V, n, os.path.join(self.tmp, os.path.basename(old)))
        # 대기열 시드 — 실제 저장소 대기열을 건드리지 않도록 빈 대기열을 둔다.
        self.V.save(self.V.PENDING_PATH, {"schema": 1, "items": [], "count": 0, "pending": 0})
        return self

    def __exit__(self, *exc):
        for n, v in self.saved.items():
            setattr(self.V, n, v)


def test_library(V) -> None:
    print("[1] 후킹 공식 26 · 주제 은행")
    lib = V.load_formulas()
    fs = lib["formulas"]
    ok(len(fs) == 26, f"공식 26개 (실측 {len(fs)})")
    ok(len({f['id'] for f in fs}) == 26, "공식 id 고유 26개")
    ok(all(f.get("template") and f.get("name") and f.get("pattern") and "requires" in f for f in fs), "필수 키 완비")
    ok(len({f["group"] for f in fs}) >= 10, f"공식 그룹 다양성 {len({f['group'] for f in fs})}종")
    tdoc = V.load_topics()
    ok(len(tdoc["topics"]) >= 20, f"주제 {len(tdoc['topics'])}개 (20개 이상)")
    ok(all(len(t["facts"]) >= 2 for t in tdoc["topics"]), "모든 주제 사실 항목 2개 이상")
    ok(all(len({t["id"] for t in tdoc["topics"]}) == len(tdoc["topics"]) for _ in [0]), "주제 id 고유")
    import security_gate as SG
    import content_policy as CP
    bad = []
    for t in tdoc["topics"]:
        txt = " ".join([t["title"], *t["facts"], t.get("cta", ""), " ".join(t.get("keywords", []))])
        if not SG.scan(txt)["ok"] or not CP.promo_block(txt)[0]:
            bad.append(t["id"])
    ok(not bad, f"주제 문안 보안·정책 위반 0건 (위반 {bad})")
    with pinned_top50():
        elig = V.eligible_topics(tdoc)
    ok(len(elig) >= 7, f"TOP50 게이트 통과 주제 {len(elig)}개 (7개 이상)")


def test_score_gate(V, lib) -> None:
    print("[2] 사전 점수 게이트")
    ok(abs(sum(V.WEIGHTS.values()) - 1.0) < 1e-9, "가중치 합 1.0")
    # 점수 시험은 실시간 TOP50 순위와 무관하게 같은 결과가 나와야 한다 —
    # TOP50 상위 6개 테마가 시간마다 바뀌면 '건강·수면' 훅이 하드 게이트에서 끊겨
    # 회차 preflight 가 통째로 막힌다(2026-12-21 실측: health 가 7위로 밀려 2회 연속 차단).
    # 이 시험 동안만 테마 목록을 고정한다(실제 TOP50 게이트 자체는 그대로 동작).
    with pinned_top50():
        strong = V.score_hook_text("3가지, 수면 루틴. 마지막이 제일 중요합니다")
        weak = V.score_hook_text("안녕하세요 오늘은 수면에 대해 알아볼게요")
        ok(strong["total"] >= V.PASS_SCORE and strong["verdict"] == "pass",
           f"강한 훅 통과 ({strong['total']}점, {strong['verdict']})")
        ok(weak["total"] < V.RETRY_SCORE and weak["verdict"] == "reject",
           f"인사 도입부 약한 훅 탈락 ({weak['total']}점, {weak['verdict']})")
        keys = {c["key"] for c in strong["criteria"]}
        ok(keys == {"first3", "specificity", "curiosity", "readability", "cta", "promise", "feedback"},
           "채점 항목 7개(첫3초·구체성·호기심·가독성·행동유도·약속이행·실적)")
        ok(0 <= weak["total"] <= 100 and 0 <= strong["total"] <= 100, "점수 범위 0~100")
        # 약한 문장에 공식만 바꿔 얹어도 인사 감점이 유지되는지
        g = V.score_script(V.generate_script(V.load_topics()["by_id"]["health-01"], lib["by_id"]["HF18"],
                                             {"date": "2026-12-22", "time": "12:30", "platform": "youtube_shorts"}),
                           lib["by_id"]["HF18"], {},  "")
        ok(g["hard_ok"] and g["total"] >= V.PASS_SCORE, f"정상 생성 대본 통과 ({g['total']}점)")


def test_generation_and_hard_gates(V, lib, tmp) -> None:
    print("[3] 대본 생성 · 하드 게이트")
    tdoc = V.load_topics()
    import security_gate as SG
    import content_policy as CP
    import autopilot_sync as A
    slot = {"slot_id": "vr-test", "date": "2026-12-22", "time": "12:30", "platform": "youtube_shorts",
            "scheduled_at": "2026-12-22T12:30:00+09:00"}
    passed, generated = 0, 0
    bad = []
    with pinned_top50():
        elig = V.eligible_topics(tdoc)
        for t in elig[:6]:
            res = V.generate_for_slot(dict(slot, topic_id=t["id"]), {}, lib)
            if not res.get("ok"):
                continue
            passed += 1
            sc = res["script"]
            generated += 1
            txt = sc["full_text"]
            if not SG.scan(txt)["ok"] or not CP.promo_block(txt)[0]:
                bad.append((t["id"], "보안/정책"))
            if any(w in txt for w in A.BANNED):
                bad.append((t["id"], "금칙어"))
            if sc["hook"] not in sc["beats"][0]["line"]:
                bad.append((t["id"], "첫 비트≠훅"))
            if str(len(sc["facts"])) not in sc["promise"] and f"{len(sc['facts'])}가지" not in sc["promise"]:
                bad.append((t["id"], "개수 불일치"))
            if sc["originality"].get("copied") is not False:
                bad.append((t["id"], "복제 표시"))
            if res["gate"]["verdict"] != "pass" or res["gate"]["total"] < V.PASS_SCORE:
                bad.append((t["id"], "미달인데 채택"))
            if V._syll(sc["hook"]) > 40:
                bad.append((t["id"], "훅 40자 초과"))
        ok(passed >= 5, f"주제 6개 중 {passed}개 게이트 통과 대본 생성")
        ok(not bad, f"생성 대본 품질 위반 0건 (위반 {bad})")

        # 하드 게이트: 개인정보(근무 매장) · 금칙어 · 인사 도입부
        base = V.generate_script(tdoc["by_id"]["health-01"], lib["by_id"]["HF18"], slot)
        dirty = copy.deepcopy(base)
        dirty["full_text"] = dirty["full_text"] + "\n그린마트 점장이 알려줍니다."
        ok(not V.score_script(dirty, lib["by_id"]["HF18"], {}, "")["hard_ok"], "개인 생활 키워드(그린마트) → 하드 탈락")
        dirty2 = copy.deepcopy(base)
        dirty2["full_text"] = dirty2["full_text"] + "\n수익 보장 되는 방법"
        ok(not V.score_script(dirty2, lib["by_id"]["HF18"], {}, "")["hard_ok"], "금칙어(수익 보장) → 하드 탈락")
        dirty3 = copy.deepcopy(base)
        dirty3["hook"] = "안녕하세요 오늘은 수면 루틴 3가지 알려드릴게요"
        dirty3["full_text"] = dirty3["hook"] + "\n" + dirty3["full_text"]
        g3 = V.score_script(dirty3, lib["by_id"]["HF18"], {}, "")
        ok(g3["verdict"] != "pass", f"인사 도입부 훅 → 통과 불가 ({g3['total']}점 {g3['verdict']})")

        # 생성 결과를 임시 큐에 저장해 대기열 카드 형식 검증
        with TempPaths(V, tmp) as tp:
            res = V.generate_for_slot(dict(slot, topic_id=elig[0]["id"]), {}, lib)
            sc = res["script"]
            it = V.pending_item(sc, dict(slot, hook_score=res["gate"]["total"]))
            vok, vwhy = V.validate_pending_item(it)
            ok(vok, f"발행 대기 카드 형식 통과 — {vwhy}")
            import social_dispatch as SD
            hook, _ = SD._hook(it)
            ok(hook == sc["hook"], "social_dispatch 가 한 줄 소구(훅)를 그대로 읽음")
            cap = SD._caption(it, "youtube")
            norm = lambda x: " ".join(str(x).split())  # noqa: E731
            ok(norm(cap).startswith(norm(sc["hook"])) and sc["hashtags"][0] in cap,
               "social_dispatch 캡션 첫 줄 = 훅 · 해시태그 유지")
            ok(it["platform_key"] == "youtube" and it["status"] == "대기", "유튜브 대기 카드(platform_key=youtube)")
            e1 = V.enqueue_pending(sc, dict(slot, hook_score=res["gate"]["total"]))
            e2 = V.enqueue_pending(sc, dict(slot, hook_score=res["gate"]["total"]))
            ok(e1.get("ok") and not e2.get("ok"), "대기열 입장 1회 · 중복 입장 차단")

            # 회귀(2026-12-24): 최근 쓴 공식이 대기열에 쌓여 사용 감점으로 후보 순서가 밀려도,
            # 12회에서 잘라 '전부 미달'로 버리지 않고 통과 공식(13~16위)까지 끝까지 시도한다.
            V.save(V.QUEUE_PATH, {"schema": 1, "scripts":
                                  [{"formula_id": "HF01", "topic_id": "x"}] * 4 +
                                  [{"formula_id": "HF18", "topic_id": "y"}] * 4})
            deep = V.generate_for_slot(dict(slot, topic_id="health-01"), {}, lib)
            ok(deep.get("ok") and len(deep.get("attempts") or []) > 12,
               f"후보 끝까지 시도 — 밀린 통과 공식도 채택 (시도 {len(deep.get('attempts') or [])}회 · "
               f"{(deep.get('script') or {}).get('formula_id')} {(deep.get('gate') or {}).get('total')}점)")
            # 회귀 시험용으로 채운 대기열은 다음 시험(tick)에 새지 않게 비운다
            V.save(V.QUEUE_PATH, {"schema": 1, "scripts": []})


def test_feedback(V, lib) -> None:
    print("[4] 실적 피드백 학습")
    now = datetime(2026, 12, 21, 12, 0, tzinfo=KST)
    rows = []
    # HF18(마지막 반전) 은 조회수가 높고, HF26 은 낮음 — 같은 채널 중앙값 100 기준
    for i, v in enumerate((300, 260, 240, 210, 40, 30)):
        rows.append({"platform": "youtube", "channel": "ch1", "video_id": f"good{i}",
                     "title": f"수면 루틴 3가지 — 마지막 하나가 진짜입니다 #{i}", "description": "",
                     "published_at": "2026-12-10T12:00:00+00:00", "views": v, "duration_sec": 30, "url": ""})
    for i, v in enumerate((15, 12, 9, 8, 380, 360)):
        rows.append({"platform": "youtube", "channel": "ch1", "video_id": f"low{i}",
                     "title": f"솔직히 수면 루틴, 처음엔 저도 그냥 참았습니다 #{i}", "description": "",
                     "published_at": "2026-12-11T03:00:00+00:00", "views": v, "duration_sec": 75, "url": ""})
    fb = V.analyze_feedback(rows, lib, now)
    w = fb["formula_weights"]
    ok(fb["rows_with_views"] == 12, f"조회수 표본 {fb['rows_with_views']}건")
    ok(w.get("HF18", 0) > w.get("HF26", 9), f"고성과 공식 가중치 > 저성과 ({w.get('HF18')} > {w.get('HF26')})")
    ok(all(0.8 <= x <= 1.25 for x in w.values()), "가중치 범위 0.8~1.25")
    ok(fb["best_length"] in ("<=20s", "21-40s", "41-60s", ">60s"), f"잘 나온 길이 구간 {fb['best_length']}")
    ok(len(fb["top_hooks"]) >= 1 and fb["top_hooks"][0]["views"] >= 100, "잘 터진 첫 마디 학습")
    ok(len(fb["recommendations"]) >= 1, "다음 영상 반영 권고 생성")
    # 빈 표본에서도 안 죽고 기본 가중치
    fb0 = V.analyze_feedback([], lib, now)
    ok(all(x == 1.0 for x in fb0["formula_weights"].values()), "표본 없으면 기본 가중치 1.0")


def test_plan_and_refresh(V, lib, tmp) -> None:
    print("[5] 주간 기획 · 리프레시 후보")
    with TempPaths(V, tmp) as tp:
        now = datetime(2026, 12, 21, 10, 0, tzinfo=KST)
        plan = V.build_weekly_plan({}, {}, now)
        slots = plan["slots"]
        ok(len(slots) == 14, f"7일 × 2슬롯 = {len(slots)}")
        ok(plan["totals"]["youtube_shorts"] == 7 and plan["totals"]["instagram_reels"] == 7, "유튜브 7 · 인스타 7")
        ok(all(V._parse_dt(s["scheduled_at"]) > now for s in slots), "모든 예약 시각이 미래")
        days: dict[str, set] = {}
        for s in slots:
            days.setdefault(s["date"], set()).add(s["topic_id"])
        ok(all(len(v) == 2 for v in days.values()), "같은 날 두 슬롯은 서로 다른 주제")
        ok(len({s["formula_id"] for s in slots}) >= 5, f"공식 다양성 {len({s['formula_id'] for s in slots})}종")
        md = [f for f in os.listdir(V.PLAN_DIR) if f.endswith(".md")]
        ok(bool(md), f"주간 스케줄 표(MD) 생성 — {md[:1]}")
        text = open(os.path.join(V.PLAN_DIR, md[0]), encoding="utf-8").read()
        ok(text.count("| vr-") >= 14 or text.count("\n| 2026-") >= 14, "표에 14슬롯 기록")
        # 멱등: 같은 앵커면 계획을 새로 만들지 않는다
        plan2 = V.ensure_plan({}, {}, now)
        ok(plan2.get("generated_at") == plan.get("generated_at"), "같은 주에는 계획 재생성 안 함")

        # 리프레시 후보 — 오래된 저조회만, 공모전·음악 채널 제외
        hi = [{"platform": "youtube", "channel": "maeum", "video_id": f"hi{i}", "title": f"명저 요약 {i}",
               "description": "", "published_at": "2026-12-10T03:00:00+00:00", "views": 500, "url": ""}
              for i in range(4)]
        rows = hi + [
            {"platform": "youtube", "channel": "maeum", "video_id": "old-low", "title": "인생이 짧은 게 아닙니다 — 인생의 짧음 | On the Shortness",
             "description": "요약", "published_at": "2026-12-01T03:00:00+00:00", "views": 20, "url": ""},
            {"platform": "youtube", "channel": "maeum", "video_id": "old-high", "title": "인생이 짧은 게 아닙니다 — 세네카",
             "description": "", "published_at": "2026-12-01T03:00:00+00:00", "views": 900, "url": ""},
            {"platform": "youtube", "channel": "maeum", "video_id": "new-low", "title": "새 영상 — 제목",
             "description": "", "published_at": "2026-12-20T03:00:00+00:00", "views": 1, "url": ""},
            {"platform": "youtube", "channel": "maeum", "video_id": "contest", "title": "AI 공모전 출품작",
             "description": "", "published_at": "2026-12-01T03:00:00+00:00", "views": 0, "url": ""},
            {"platform": "youtube", "channel": "happytree_music", "video_id": "music", "title": "Rain Sounds",
             "description": "", "published_at": "2026-12-01T03:00:00+00:00", "views": 0, "url": ""},
        ]
        fb = V.analyze_feedback(rows, lib, datetime(2026, 12, 21, 10, 0, tzinfo=KST))
        rdoc = V.build_refresh_candidates(rows, fb, datetime(2026, 12, 21, 10, 0, tzinfo=KST))
        ids = [c["video_id"] for c in rdoc["candidates"]]
        ok(ids == ["old-low"], f"리프레시 후보 = 오래된 저조회만 ({ids})")
        c = rdoc["candidates"][0]
        ok(len(c["candidates"]) >= 2 and c["best_title"] and c["gain"] != 0, "A/B 후보 2개 이상 + 개선폭 계산")
        ok(all(o["hook_score"] >= 0 for o in c["candidates"]), "후보별 후킹 점수")
        r = V.apply_refresh(live=False)
        ok(not r.get("ok") and r.get("skipped"), "dry-run 은 실제 반영 안 함")


def test_tick_idempotent(V, tmp) -> None:
    print("[6] tick 멱등성(네트워크 0)")
    with TempPaths(V, tmp) as tp:
        now = datetime(2026, 12, 21, 11, 50, tzinfo=KST)   # 12:30 슬롯 40분 전 → 생성 대상
        # 고정 시각으로 tick 두 번
        orig = V.now_kst
        V.now_kst = lambda: now
        try:
            r1 = V.tick(live=False, offline=True, max_gen=1)
            r2 = V.tick(live=False, offline=True, max_gen=1)
        finally:
            V.now_kst = orig
        q = V.load(V.QUEUE_PATH, {}) or {}
        scripts = q.get("scripts") or []
        ok(len(scripts) == 1, f"첫 tick 이 슬롯 1개만 생성 · 두 번째는 중복 없음 ({len(scripts)}개)")
        pend = V.load(V.PENDING_PATH, {}) or {}
        viral = [x for x in pend.get("items") or [] if str(x.get("source", "")).startswith("viral:")]
        ok(len(viral) <= 1, f"대기열 바이럴 카드 최대 1장 ({len(viral)}장)")
        plan = V.load(V.PLAN_PATH, {}) or {}
        st = [s["status"] for s in plan.get("slots") or []][:1]
        ok(st and st[0] in ("queued", "scripted", "rejected"), f"첫 슬롯 상태 갱신 ({st})")
        ok(r1.get("ok") and r2.get("ok"), "tick 예외 없음")


def main() -> int:
    import viral_reels_engine as V
    lib = V.load_formulas()
    tmp = tempfile.mkdtemp(prefix="vr-test-")
    try:
        test_library(V)
        test_score_gate(V, lib)
        test_generation_and_hard_gates(V, lib, tmp)
        test_feedback(V, lib)
        test_plan_and_refresh(V, lib, tmp)
        test_tick_idempotent(V, tmp)
        # 오프라인 탐색 — 제목 원문 저장 0건(패턴·키워드 통계만)
        with TempPaths(V, tmp) as tp:
            d = V.discover(offline=True, now=datetime(2026, 12, 21, 12, 0, tzinfo=KST))
            ok(len(d["analysis"]["patterns"]) == 26, "구조 분석 공식 분포 26개")
            ok("items" not in d and "items" not in d["analysis"], "발견 제목 원문 저장 0건(통계만)")
            s = V.status()
            ok(s["formulas"] == 26 and s["topics"] >= 20, f"status 요약 정상 (공식 {s['formulas']} · 주제 {s['topics']})")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    if FAILS:
        print(f"❌ 실패 {len(FAILS)}건")
        for f in FAILS:
            print("  -", f)
        return 1
    print("✅ 바이럴 릴스·쇼츠 무인 엔진 자체 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
