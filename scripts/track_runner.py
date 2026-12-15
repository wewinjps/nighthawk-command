#!/usr/bin/env python3
"""나이트호크 병렬 트랙 실행기 — 잡 하나가 트랙 하나만 만들고, 자기 샤드 파일 하나에만 쓴다.

왜 이렇게 하나
  · GitHub Actions 무료 한도 안에서 트랙을 동시에 굴리면 회차 시간이 가장 느린 트랙 하나로 줄어든다.
  · 여러 잡이 같은 파일(data/auto-content.json)을 동시에 쓰면 마지막에 쓴 잡 것만 남아 서로를 덮어쓴다.
    그래서 각 잡은 data/shards/{track}.json 하나만 쓰고, 합치기는 finalize 잡 한 곳에서만 한다(충돌 0건).

트랙
  monitor   앱·채널 15곳 응답 점검            → data/live-status.json 재료
  content   콘텐츠·블로그·스토어 입구          (content 6 · storefront 3)
  brief     오늘의 계산 브리핑                 (brief 2, 환율·블로그 실측)
  affiliate 쿠팡 2트랙 · 해외 제휴              (coupang 8 · affiliate 2)
  youtube   유튜브 3채널                       (youtube 3)
  contests  고상금 공모전 패키지                (contest 4)
  discovery 신규 수익·영업 발굴                 (growth 5)
  pop       마트 POP 틀 (주 1회 3종)             (pop_templates 3)

사용
    python scripts/track_runner.py --track content
    python scripts/track_runner.py --track monitor --out data/shards/monitor.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import autopilot_sync as A  # noqa: E402 - 같은 폴더의 함수·상수를 그대로 쓴다
import nh_selfheal as SH  # noqa: E402 - 항목 1건 격리·대체(8/8 유지)
import context_memory as CM  # noqa: E402 - 지난 회차 기억(중복 회피·가중치)

KST = A.KST
SHARD_DIR = os.path.join(ROOT, "data", "shards")

# 카테고리 표시 순서(합칠 때도 이 순서를 지킨다)
CATEGORY_ORDER = ["brief", "content", "storefront", "contest", "growth",
                  "youtube", "coupang", "affiliate"]

# 트랙 정의 — max_parallel 입력은 이 순서(idx)대로 앞에서부터 켠다.
TRACKS = {
    "monitor":   {"idx": 1, "name": "앱·채널 점검", "categories": []},
    "content":   {"idx": 2, "name": "콘텐츠·블로그", "categories": ["content", "storefront"]},
    "brief":     {"idx": 3, "name": "일일 브리핑", "categories": ["brief"]},
    "affiliate": {"idx": 4, "name": "쿠팡·해외제휴", "categories": ["coupang", "affiliate"]},
    "youtube":   {"idx": 5, "name": "유튜브 3채널", "categories": ["youtube"]},
    "contests":  {"idx": 6, "name": "공모전 패키지", "categories": ["contest"]},
    "discovery": {"idx": 7, "name": "수익 발굴", "categories": ["growth"]},
    "pop":       {"idx": 8, "name": "POP 틀", "categories": []},
}
TRACK_ORDER = [k for k, v in sorted(TRACKS.items(), key=lambda kv: kv[1]["idx"])]


def target_of(track: str) -> int:
    """트랙 목표 건수 — 생산 모듈의 CATEGORY_COUNT 를 그대로 쓴다."""
    if track == "monitor":
        return len(getattr(A, "TARGETS", []) or [])
    if track == "pop":
        return int(getattr(A, "POP_PER_RUN", 3) or 3)
    cat = TRACKS[track]["categories"]
    counts = getattr(A, "CATEGORY_COUNT", {}) or {}
    return sum(int(counts.get(c, 0)) for c in cat)


def _build(real_market: bool, slot_shift: int = 0) -> dict:
    """생산 모듈을 한 번 돌려 이번 회차 결과 전체를 받는다(트랙별로 필요한 조각만 샤드에 담는다).

    slot_shift>0 은 '예비 주제'다 — 같은 회차가 실패했을 때 다른 슬롯의 카드로 다시 만든다.
    """
    if not getattr(A, "PRODUCTION_READY", False):
        raise RuntimeError("production_bank 를 불러오지 못했습니다")
    if real_market:
        blog = A.check_blogspot()
        with ThreadPoolExecutor(max_workers=2) as pool:
            fx_f = pool.submit(A.check_fx)
            ts_f = pool.submit(A.check_tistory)
            fx, ts = fx_f.result(), ts_f.result()
    else:
        fx = blog = ts = {"ok": False, "note": "이 트랙은 시장 데이터가 필요 없어 조회하지 않았습니다"}
    return A.build_content(fx, blog, ts, A.load_pop_signatures(), slot_shift=slot_shift)


def build_with_fallback(real_market: bool) -> tuple[dict, int, list]:
    """생산을 끝까지 시도한다 — 실패하면 예비 슬롯(1·2)으로 다시 만든다(자가 복구).

    반환: (content, 사용한 slot_shift, 시도 기록)
    """
    tries = []
    for shift in (0, 1, 2):
        try:
            content = _build(real_market=real_market, slot_shift=shift)
            tries.append({"slot_shift": shift, "ok": True})
            return content, shift, tries
        except BaseException as exc:                   # noqa: BLE001 - 다음 슬롯으로 넘어간다
            tries.append({"slot_shift": shift, "ok": False, "error": f"{type(exc).__name__}: {exc}"[:200]})
            print(f"[track] 생산 실패(slot+{shift}) → 예비 슬롯 시도: {tries[-1]['error']}")
            time.sleep(0.5)
    raise RuntimeError("생산 3회(기본+예비2) 모두 실패: " + str(tries[-1].get("error"))[:200])


def prev_items() -> list:
    """이전 회차 카드(대체 재료). 없으면 빈 목록."""
    try:
        with open(os.path.join(ROOT, "data", "auto-content.json"), encoding="utf-8") as f:
            return [x for x in (json.load(f).get("items") or []) if isinstance(x, dict)]
    except Exception:                                  # noqa: BLE001
        return []


def counts_cfg() -> dict:
    return dict(getattr(A, "CATEGORY_COUNT", {}) or {})


def monitor_payload() -> dict:
    """앱·채널 15곳 헬스체크 — data/live-status.json 과 같은 모양으로 만든다."""
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=6) as pool:
        blog = A.check_blogspot()
        rows = list(pool.map(lambda it: A.check_target(it, blog), A.TARGETS))
        fx_f = pool.submit(A.check_fx)
        ts_f = pool.submit(A.check_tistory)
        fx, ts = fx_f.result(), ts_f.result()

    up = [r for r in rows if r["ok"]]
    ms_values = [r["ms"] for r in rows if r["ok"]]
    down = [r["name"] for r in rows if not r["ok"]]
    run_id = os.environ.get("GITHUB_RUN_ID")
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "wewinjps/nighthawk-command")
    return {
        "schema": 1,
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "runner": "github-actions" if run_id else "manual",
        "run": {"id": run_id, "url": f"{server}/{repo}/actions/runs/{run_id}" if run_id else ""},
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "summary": {
            "total": len(rows), "up": len(up), "down": len(down),
            "down_names": down,
            "avg_ms": round(sum(ms_values) / len(ms_values)) if ms_values else 0,
        },
        "targets": rows,
        "metrics": {"fx": fx, "blog": blog, "tistory": ts},
    }


def run_track(track: str) -> dict:
    t0 = time.perf_counter()
    started_at = datetime.now(KST).isoformat(timespec="seconds")
    shard = {
        "schema": 1, "track": track, "name": TRACKS[track]["name"],
        "idx": TRACKS[track]["idx"], "target": target_of(track),
        "ok": False, "fallback": False, "error": "",
        "started_at": started_at, "finished_at": "",
        "elapsed_ms": 0, "run_id": os.environ.get("GITHUB_RUN_ID") or "",
        "items": [], "pop_templates": [], "monitor": None, "meta": None,
        "counts": {}, "done": 0,
    }
    try:
        if track == "monitor":
            payload = monitor_payload()
            shard["monitor"] = payload
            shard["done"] = payload["summary"]["up"]
            shard["target"] = payload["summary"]["total"] or shard["target"]
        elif track == "pop":
            content, _shift, tries = build_with_fallback(real_market=False)
            shard["recovery"] = tries
            pops = content.get("pop_templates") or []
            cad = content.get("pop") or {}
            shard["pop_templates"] = pops
            shard["cadence"] = {k: cad.get(k) for k in ("interval_hours", "last_pop_gen_at", "next_pop_gen_at", "cadence")}
            if pops:
                shard["done"] = len(pops)
                shard["note"] = "이번 회차에 새 틀 %d종 생성" % len(pops)
            else:
                # 주 1회 주기 — 만드는 회차가 아니면 창고를 그대로 쓰므로 목표를 채운 것으로 본다.
                shard["done"] = shard["target"]
                shard["note"] = "주 1회 생성 주기 — 새로 만들지 않음 (다음 생성 %s)" % (cad.get("next_pop_gen_at") or "미정")
        else:
            # 2026-12-16: 분야 예산이 0인 회차는 만들지 않는다(0건이 정상) — 빈 샤드를 정상으로 남긴다.
            if target_of(track) <= 0:
                shard["ok"] = True
                shard["target"] = 0
                shard["done"] = 0
                shard["note"] = "오늘 분야 목표 달성 — 이 트랙은 새로 만들지 않음(예산 0)"
                shard["finished_at"] = datetime.now(KST).isoformat(timespec="seconds")
                shard["elapsed_ms"] = round((time.perf_counter() - t0) * 1000)
                os.makedirs(SHARD_DIR, exist_ok=True)
                with open(os.path.join(SHARD_DIR, f"{track}.json"), "w", encoding="utf-8") as f:
                    json.dump(shard, f, ensure_ascii=False, separators=(",", ":"))
                    f.write("\n")
                print(f"[track] {track}({TRACKS[track]['name']}) 예산 0 — 생성 생략")
                return shard
            # 브리핑은 환율·블로그·티스토리 실측이 필요하다. 나머지는 정적 자료에서 나온다.
            content, shift, tries = build_with_fallback(real_market=(track == "brief"))
            cats = TRACKS[track]["categories"]
            items = [it for it in (content.get("items") or []) if it.get("category") in cats]
            # ── 자가 복구 1단계: 항목별 정적 검사(보안·금칙·개인정보·중복·분량) → 걸린 1건만 격리
            banned = list(getattr(A, "BANNED", []) or [])
            ledger = SH.load()
            clean, rejected = SH.scan(items, banned=banned, doc=ledger)
            # ── 자가 복구 2단계: 모자란 카테고리만 이전 회차 → 예비 슬롯 순으로 채워 목표 건수 유지
            healed = SH.heal_categories(clean, cats, counts=counts_cfg(), prev_items=prev_items(),
                                        banned=banned, doc=ledger)
            # ── 기억: 이미 발행한 주제는 뒤로, 잘 되는 분야·새 주제를 앞으로(같은 카테고리 안에서만)
            mem = CM.load()
            items = sorted(healed["items"], key=lambda it: (
                CATEGORY_ORDER.index(it.get("category")) if it.get("category") in CATEGORY_ORDER else 99,
                -CM.freshness(it, mem), -CM.sector_weight(str(it.get("category") or ""), mem)))
            shard["items"] = items
            shard["done"] = len(items)
            shard["selfheal"] = {
                "rejected": rejected[:12], "rejected_count": len(rejected),
                "filled": healed["filled"], "short": healed["short"],
                "slot_shift": shift, "tries": tries,
            }
            if rejected or healed["filled"] or shift:
                shard["note"] = (f"자가 복구 — 격리 {len(rejected)}건 · "
                                 f"대체 {sum(f['from_prev'] + f['from_reserve'] for f in healed['filled'])}건 · "
                                 f"예비 슬롯 {shift}")
            counts = {}
            for it in items:
                counts[it.get("category")] = counts.get(it.get("category"), 0) + 1
            shard["counts"] = counts
            if track == "content":
                # 합치기 담당(finalize)이 쓸 골격 — 라벨·번들·정책 문구는 생산 모듈이 만든 것을 그대로 넘긴다.
                meta = {k: v for k, v in content.items() if k not in ("items", "pop_templates")}
                shard["meta"] = meta
            # 라이브 발행 후보 — finalize 가 이 카드들을 실제 HTML 페이지(가이드)로 배포한다.
            shard["live_candidates"] = [
                {"id": it.get("id"), "title": it.get("title"), "category": it.get("category"),
                 "chars": len(str(it.get("body") or ""))}
                for it in items if len(str(it.get("body") or "")) >= 400
            ]
        shard["ok"] = True
    except BaseException as exc:                       # noqa: BLE001 - 어떤 실패든 샤드는 남긴다
        shard["ok"] = False
        shard["fallback"] = True
        shard["error"] = f"{type(exc).__name__}: {exc}"[:400]
        print(f"[track] {track} 실패 → finalize 가 이전 결과로 이어받습니다: {shard['error']}")
    shard["elapsed_ms"] = round((time.perf_counter() - t0) * 1000)
    shard["finished_at"] = datetime.now(KST).isoformat(timespec="seconds")

    os.makedirs(SHARD_DIR, exist_ok=True)
    out = os.path.join(SHARD_DIR, f"{track}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(shard, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(f"[track] {track}({TRACKS[track]['name']}) {'완료' if shard['ok'] else '폴백'} · "
          f"{shard['done']}/{shard['target']}건 · {shard['elapsed_ms']}ms → data/shards/{track}.json")
    return shard


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--track", required=True, choices=list(TRACKS))
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    shard = run_track(args.track)
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(shard, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")
    # 폴백이어도 잡은 성공으로 끝낸다 — 남은 트랙·finalize 가 계속 돌아야 하기 때문.
    return 0


if __name__ == "__main__":
    sys.exit(main())
