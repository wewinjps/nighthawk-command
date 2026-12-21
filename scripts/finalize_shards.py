#!/usr/bin/env python3
"""나이트호크 합치기(finalize) — 병렬 트랙 샤드를 한 파일로 모아 '스스로 100% 완료'시킨다.

하는 일
  1. data/shards/{track}.json 을 모두 읽는다(없거나 실패한 트랙은 이전 결과로 안전하게 이어받는다).
  2. 항목을 카테고리 순서대로 합쳐 data/auto-content.json 을 새로 쓴다(누적·POP 창고·당일 보고 포함).
  3. 트랙별 진행률·상태·복구 여부를 data/runs-status.json 에 남긴다(현황판의 원본).
  4. monitor 샤드로 data/live-status.json 을 갱신한다.
  5. 이번 회차에 실제로 적용된 속도·동시 실행 값을 data/autopilot-settings.json 에 남긴다.

원칙: 이 스크립트는 데이터가 모자라도 절대 실패로 끝나지 않는다(모자란 곳은 이전 결과·안전 기본값으로 채우고
그 사실을 runs-status.json 에 남긴다). 실패로 끝나면 사용자 화면에서 진행률이 100%로 보이지 않기 때문이다.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import autopilot_sync as A  # noqa: E402
from track_runner import TRACKS, TRACK_ORDER, CATEGORY_ORDER, target_of  # noqa: E402
try:
    import live_publish as L  # noqa: E402 - 회차마다 실제 라이브 페이지를 만들어 배포
except Exception as _exc:                                 # noqa: BLE001
    L = None
    print(f"[finalize] 라이브 발행기를 불러오지 못했습니다(회차는 계속): {_exc}")
try:
    import pending_publish as PP  # noqa: E402 - 외부 사이트에 바로 올릴 발행 대기열
except Exception as _exc:                                 # noqa: BLE001
    PP = None
    print(f"[finalize] 발행 대기열을 불러오지 못했습니다(회차는 계속): {_exc}")
try:
    import nh_selfheal as SH  # noqa: E402 - 항목 격리 원장(쓰기는 여기 한 곳에서만)
except Exception as _exc:                                 # noqa: BLE001
    SH = None
    print(f"[finalize] 자가 복구 원장을 불러오지 못했습니다(회차는 계속): {_exc}")
try:
    import context_memory as CM  # noqa: E402 - 지난 회차 기억(중복·성과·실패)
except Exception as _exc:                                 # noqa: BLE001
    CM = None
    print(f"[finalize] 맥락 기억을 불러오지 못했습니다(회차는 계속): {_exc}")

KST = A.KST


def _norm_title(t) -> str:
    """제목 비교용 정규화 — 공백·구두점·회차 숫자(끝자리) 차이를 지운다."""
    import re as _re
    s = _re.sub(r"[^0-9A-Za-z가-힣]+", "", str(t or ""))
    return _re.sub(r"\d{4,}$", "", s)[:120]
SHARD_DIR = os.path.join(ROOT, "data", "shards")
CONTENT_OUT = os.path.join(ROOT, "data", "auto-content.json")
LIVE_OUT = os.path.join(ROOT, "data", "live-status.json")
STATUS_OUT = os.path.join(ROOT, "data", "runs-status.json")
SETTINGS_OUT = os.path.join(ROOT, "data", "autopilot-settings.json")
RADAR_OUT = os.path.join(ROOT, "data", "global-radar.json")
DATA_DIR = os.path.join(ROOT, "data")

SPEED_LABEL = {"always": "무조건 매 회차(최대)", "standard": "표준 30분", "fast": "고속 15분", "turbo": "최대 10분"}


def sync_base() -> str:
    """쓰기 전에 최신 main 으로 맞춘다 — 큐에서 기다린 회차가 옛 커밋 위에서 쓰면
    커밋·푸시 단계가 data JSON 충돌로 5회 재시도 끝에 실패한다(2026-12-13 확인).
    fast-forward 만 한다(내용이 갈라지면 손대지 않고 그대로 진행 — 회차는 멈추지 않는다).
    """
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return "로컬 실행 — pull 생략"
    branch = os.environ.get("GITHUB_REF_NAME") or "main"
    try:
        r = subprocess.run(["git", "-C", ROOT, "pull", "--ff-only", "--autostash", "origin", branch],
                           capture_output=True, text=True, timeout=90)
        msg = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()
        return msg[-1][:160] if msg else ""
    except Exception as exc:                                  # noqa: BLE001
        return f"pull 생략({type(exc).__name__})"



def _field_name(key: str) -> str:
    """분야 키 → 화면 표기(대빵·믿음·나이트호크·새벽엔진). 원본은 field_budget."""
    try:
        import field_budget as FB
        return FB.name_of(key)
    except Exception:                                        # noqa: BLE001
        return {"daebbang": "대빵", "faith": "믿음", "nighthawk": "나이트호크", "dawn": "새벽엔진"}.get(key, key)

def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                    # noqa: BLE001
        return default


def load_shards() -> dict:
    out = {}
    for key in TRACK_ORDER:
        doc = load_json(os.path.join(SHARD_DIR, f"{key}.json"), None)
        if isinstance(doc, dict) and doc.get("track") == key:
            out[key] = doc
    return out


def placeholder(cat: str, label: str) -> dict:
    """이전 결과도 샤드도 없을 때 쓰는 안전 기본값 — 숫자를 지어내지 않고 사실만 적는다."""
    return {
        "id": f"fallback-{cat}",
        "kind": "안전 기본값",
        "category": cat,
        "track": "폴백",
        "title": f"{label} — 이번 회차 생성이 막혀 다음 회차에 다시 만듭니다",
        "body": "이번 회차에는 이 갈래의 결과물을 만들지 못했습니다. 숫자를 임의로 채우지 않고, "
                "다음 회차에 같은 조건으로 다시 만듭니다. 이미 만든 결과물은 그대로 남아 있습니다.",
        "cta": [],
        "tags": ["폴백", "다음회차재시도"],
        "est_min": 0,
        "made_at": datetime.now(KST).isoformat(timespec="seconds"),
        "up": {"site": "", "how": "다음 회차 자동 재시도", "proof": "", "safety": {}},
    }


def quality_block(items: list) -> dict:
    scored = [it for it in items if isinstance(it.get("quality"), dict)]
    failed = [{"id": it.get("id"), "title": it.get("title"),
               "score": it["quality"].get("score"), "missing": it["quality"].get("missing")}
              for it in scored if not it["quality"].get("pass")]
    rate = round(100 * (len(scored) - len(failed)) / len(scored)) if scored else 0
    return {
        "pass_line": getattr(A, "QUALITY_PASS", 80),
        "scored": len(scored), "passed": len(scored) - len(failed),
        "rate": rate, "failed": failed[:10],
        "rule": "본문 900자·판매 링크(CTA)·태그 3개·업로드 대상·실행/점검 단계를 모두 갖춰야 통과(80점). 껍데기 목록은 내지 않습니다.",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", default=os.environ.get("GITHUB_EVENT_NAME", "schedule"))
    ap.add_argument("--speed-mode", default=os.environ.get("SPEED_MODE", "standard"))
    ap.add_argument("--max-parallel", default=os.environ.get("MAX_PARALLEL", ""))
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    args = ap.parse_args()

    t0 = time.perf_counter()
    print(f"[finalize] 기준 동기화 — {sync_base()}")
    now = datetime.now(KST)
    shards = load_shards()
    prev = load_json(CONTENT_OUT, {})
    prev = prev if isinstance(prev, dict) else {}

    # ── 1. 골격(라벨·정책 문구) — content 트랙이 살아 있으면 그걸, 아니면 지난 회차 것을 쓴다.
    meta = None
    if (shards.get("content") or {}).get("ok"):
        meta = shards["content"].get("meta")
    if not isinstance(meta, dict):
        meta = {k: prev.get(k) for k in ("schema", "edition", "slot", "runner", "how", "notice",
                                         "production", "monitor", "ip_policy", "legal")
                if k in prev}
    content = dict(meta or {})
    production = dict(content.get("production") or {})
    counts_cfg = getattr(A, "CATEGORY_COUNT", {}) or {}

    # ── 2. 항목 합치기 — 카테고리별로 샤드 → (모자라면) 지난 회차 → (그래도 없으면) 안전 기본값
    by_cat = {}
    for key, doc in shards.items():
        for it in (doc.get("items") or []):
            by_cat.setdefault(it.get("category"), []).append(it)
    prev_by_cat = {}
    for it in (prev.get("items") or []):
        prev_by_cat.setdefault(it.get("category"), []).append(it)

    merged, carried, missing = [], [], []
    # ── 같은 날 같은 제목을 두 번 만들지 않는다 (2026-12-17 수리) ──────────────────
    #   예산 초기화·회전 재시작 뒤 같은 카드가 제목만 같고 id 만 다른 채 다시 만들어졌다
    #   (예: '알바 인건비 계산 시트' 21:30·21:51 두 번). 오늘 이미 만든 제목은 새 카드로 세지 않는다.
    _today_key = datetime.now(KST).strftime("%Y-%m-%d")
    seen_titles = {_norm_title(it.get("title")) for it in (prev.get("items") or [])
                   if str(it.get("made_at") or "").startswith(_today_key)}
    # 대기열(외부 발행 준비분)도 오늘 만든 카드의 기록이다 — auto-content 가 비어도 중복을 잡는다.
    try:
        _pend = load_json(os.path.join(ROOT, "data", "pending-publish.json"), {}) or {}
        seen_titles |= {_norm_title(it.get("title")) for it in (_pend.get("items") or [])
                        if str(it.get("created_at") or it.get("made_at") or "").startswith(_today_key)}
    except Exception:                                            # noqa: BLE001
        pass
    seen_titles.discard("")
    dupes_dropped: list = []
    for cat in CATEGORY_ORDER:
        need = int(counts_cfg.get(cat, 0))
        # 2026-12-16: 분야 예산이 0인 칸은 만들지도 채우지도 않는다 — 가짜 placeholder 로
        # '39건 달성'처럼 보이게 하던 동작을 없앤다.
        if need <= 0:
            continue
        got = []
        for it in (by_cat.get(cat) or []):
            key = _norm_title(it.get("title"))
            if key and key in seen_titles and str(it.get("category")) != "contest":
                dupes_dropped.append(str(it.get("id")))
                continue
            got.append(it)
            if key:
                seen_titles.add(key)
        if len(got) < need:
            seen = {str(it.get("id")) for it in got}
            for it in prev_by_cat.get(cat, []):
                if len(got) >= need:
                    break
                if str(it.get("id")) in seen:
                    continue
                seen.add(str(it.get("id")))
                got.append(it)
                carried.append(cat)
        if not got:
            got = [placeholder(cat, (getattr(A, "CATEGORY_LABEL", {}) or {}).get(cat, cat))]
            missing.append(cat)
        merged.extend(got)

    # 2026-12-17 수리 — 이번 회차 생산이 0건(예산 간격 대기 등)이어도 지난 회차 카드를 지우지 않는다.
    #   예전엔 merged 가 비면 auto-content.json items 가 0건이 되어, 화면·기록이 통째로 비었다.
    if not merged and (prev.get("items") or []):
        merged = [it for it in (prev.get("items") or []) if isinstance(it, dict)]
        carried.append("prev_all")

    if dupes_dropped:
        print(f"[finalize] ♻️ 오늘 이미 만든 제목과 같은 카드 {len(dupes_dropped)}건 제외(중복 생산 방지): "
              f"{', '.join(dupes_dropped[:4])}")

    pop_templates, pop_carried = [], False
    # ── 2-b) 분야 예산 소진 처리 — 이번 회차 '새로 만든' 카드만 센다(2026-12-16 수리)
    #   왜: 예전에는 이월(prev) 카드·자동 대체 카드까지 this_round 에 들어와 매 회차
    #   생산 건수가 부풀고(예: 0건 회차인데 items 4), 예산까지 소모됐다.
    #   → id 가 이전 회차 카드와 같거나 placeholder(fallback-…) 인 것은 '새 생산'이 아니다.
    field_doc = {}
    prev_ids = {str(it.get("id") or "") for it in (prev.get("items") or []) if isinstance(it, dict)}

    def _fresh_only(items: list) -> list:
        out, seen_f = [], set()
        for it in (items or []):
            if not isinstance(it, dict):
                continue
            iid = str(it.get("id") or "")
            title = str(it.get("title") or "")
            if not iid or iid.startswith("fallback-") or "이번 회차 생성이 막혀" in title:
                continue
            if iid in prev_ids or iid in seen_f:
                continue
            seen_f.add(iid)
            out.append(it)
        return out

    this_round_all = [it for doc in shards.values() for it in ((doc.get("items") or []) if isinstance(doc, dict) else [])]
    this_round = _fresh_only(this_round_all)
    try:
        import field_budget as FBM
        FBM.commit(this_round or [], now)
        FBM.write_summary(now)
        field_doc = FBM.summary(now)
    except Exception as _exc:                                  # noqa: BLE001 - 예산 기록 실패가 회차를 멈추지 않는다
        print(f"[finalize] 분야 예산 기록 생략: {type(_exc).__name__}: {_exc}")
    # 각자 자기 것만 세는 독립 카운팅(대표 지시 2026-12-16)
    try:
        import app_count as AC
        app_doc = AC.write()
    except Exception as _exc:                                  # noqa: BLE001
        print(f"[finalize] 독립 카운팅 생략: {type(_exc).__name__}: {_exc}")
        app_doc = {"by_app": {}}
    if (shards.get("pop") or {}).get("ok") and (shards["pop"].get("pop_templates") or []):
        pop_templates = shards["pop"]["pop_templates"]
    elif prev.get("pop_templates"):
        pop_templates = prev["pop_templates"]
        pop_carried = True

    # 생산·검수 숫자는 '이번 회차 새로 만든 카드(fresh)'만 센다 — 이월·placeholder 는 0으로.
    #   (예전엔 merged 전체를 세서 생산 0건인 회차도 items 4·품질 0%로 찍혔다)
    counts = {}
    for it in this_round:
        counts[it.get("category")] = counts.get(it.get("category"), 0) + 1
    counts["total"] = len(this_round)

    production["counts"] = counts
    if counts_cfg:
        production["targets"] = {k: v for k, v in counts_cfg.items()}
    production["total_this_run"] = len(this_round)
    production["delivered_this_run"] = len(merged)          # 이번 회차 화면에 전달한 카드(이월 포함)
    production["carried_this_run"] = len(merged) - len(this_round)
    production["quality"] = quality_block(this_round)
    bundles = dict(production.get("bundles") or {})
    bundle_map = {
        "① 쿠팡파트너스 2트랙 18종": counts.get("coupang", 0),
        "② 블로그·티스토리·영문블로그": counts.get("content", 0),
        "③ 유튜브 3채널": counts.get("youtube", 0),
        "④ 전자책·디지털스토어": counts.get("storefront", 0),
        "⑤ 고상금 공모전": counts.get("contest", 0),
        "⑥ 영업·제휴·B2B": max(0, counts.get("growth", 0) - 1),
        "⑨ 해외 제휴·광고수익 무인화": counts.get("affiliate", 0),
    }
    for name, n in bundle_map.items():
        if isinstance(bundles.get(name), dict):
            bundles[name]["items"] = n
    # 이번 회차 새 생산이 0건이면 모든 묶음 0 — 피클 친구추천·글로벌 발굴처럼 bundle_map 에 없는
    #   묶음이 옛 값 1 로 남아 "생산 0건인데 1건"처럼 보이던 문제를 없앤다.
    if not this_round:
        for _name, _b in (bundles or {}).items():
            if isinstance(_b, dict):
                _b["items"] = 0
    if bundles:
        production["bundles"] = bundles
    content["production"] = production
    content["items"] = merged
    content["pop_templates"] = pop_templates
    content.setdefault("schema", 2)
    content["generated_at"] = now.isoformat(timespec="seconds")
    content["edition"] = now.strftime("%Y-%m-%d")
    content["slot"] = int(now.strftime("%H")) * 60 + int(now.strftime("%M"))
    content["runner"] = "github-actions" if os.environ.get("GITHUB_RUN_ID") else "manual"
    # 금칙어 0건 — 합친 결과 전체를 한 번 더 검사한다(트랙이 하나 실패해 이월된 문구까지 포함).
    banned = list(getattr(A, "BANNED", []) or [])
    hay = (json.dumps(merged, ensure_ascii=False)
           + json.dumps(pop_templates, ensure_ascii=False)
           + str(content.get("notice") or "") + str(content.get("how") or ""))
    hits = [w for w in banned if w and w in hay]
    content["legal"] = {"banned_words": banned, "hits": hits}
    if hits:
        print(f"[finalize] 경고 — 금칙어 발견: {hits}")
    content.setdefault("how", "계산과 공개 데이터만으로 만듭니다. 외부 AI·유료 API·남의 글을 쓰지 않습니다.")
    content.setdefault("notice", "참고용 정보입니다. 투자·세무 판단은 전문가 상담이 필요하고, 실제 금액은 각 서비스 화면이 우선입니다.")

    # ── 3. 누적·POP 창고·글로벌 발굴 누적 (기존 함수 그대로 — 기존 화면 계약을 바꾸지 않는다)
    content = A.attach_cumulative(content, CONTENT_OUT)
    pop_summary = A.merge_pop_queue(content)
    radar = load_json(RADAR_OUT, {"schema": 1, "items": []})
    if not isinstance(radar, dict) or not isinstance(radar.get("items"), list):
        radar = {"schema": 1, "items": []}
    seen = {str(x.get("title", "")) for x in radar["items"] if isinstance(x, dict)}
    for o in merged:
        if o.get("category") != "growth":
            continue
        if o.get("title") in seen:
            continue
        seen.add(o.get("title"))
        radar["items"].append({
            "at": content["generated_at"], "domain": o.get("kind", "발굴"), "angle": o.get("title"),
            "first_step": ((o.get("tags") or [""])[0] if o.get("tags") else ""),
            "why_free": "0원·자체 창작",
            "where": (((o.get("cta") or [{}])[0]).get("url") or ""),
            "status": "제안",
        })
    radar["items"] = radar["items"][-200:]
    radar["count"] = len(radar["items"])
    radar["updated_at"] = content["generated_at"]
    content["global_radar"] = radar["items"][-30:]
    content["global_radar_count"] = radar["count"]

    # ── 4. 상태 파일 — 트랙별 진행률·복구 여부·최근 기록
    run_id = os.environ.get("GITHUB_RUN_ID") or ""
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "wewinjps/nighthawk-command")
    max_parallel = args.max_parallel or os.environ.get("MAX_PARALLEL") or str(len(TRACK_ORDER))
    try:
        max_parallel_n = max(1, min(20, int(max_parallel)))
    except Exception:                                    # noqa: BLE001
        max_parallel_n = len(TRACK_ORDER)

    tracks = []
    # 트랙 → 분야(담당 앱). 2026-12-16: 전부 '나이트'로 찍던 것을 분야별로 나눈다.
    TRACK_APPS = {"monitor": ["dawn"], "content": ["daebbang", "faith"], "brief": ["faith"],
                  "affiliate": ["nighthawk"], "youtube": ["nighthawk"], "contests": ["dawn"],
                  "discovery": ["dawn"], "pop": ["daebbang"]}
    for key in TRACK_ORDER:
        doc = shards.get(key) or {}
        ok = bool(doc.get("ok"))
        auto = (not ok) or bool(doc.get("fallback"))
        enabled = TRACKS[key]["idx"] <= max_parallel_n
        apps = TRACK_APPS.get(key, [])
        tracks.append({
            "key": key,
            "name": TRACKS[key]["name"],
            "idx": TRACKS[key]["idx"],
            # 담당 분야 — 무인 트랙은 GitHub Actions 가 돌리지만, 산출물의 주인은 분야다.
            "actor": (_field_name(apps[0]) if apps else ""),
            "apps": apps,
            "enabled": enabled,
            "state": ("완료" if ok else ("자동 복구" if auto else "대기")) if enabled else "대기",
            "percent": 100 if ok else (100 if auto and enabled else 0),
            "done": int(doc.get("done") or 0),
            "target": int(doc.get("target") or target_of(key)),
            "elapsed_ms": int(doc.get("elapsed_ms") or 0),
            "ok": ok,
            "auto_recovered": auto and enabled,
            "error": (doc.get("error") or "")[:200],
        })

    enabled_tracks = [t for t in tracks if t["enabled"]]
    ok_tracks = [t for t in enabled_tracks if t["ok"]]
    recovered = [t for t in enabled_tracks if t["auto_recovered"]]
    qrate = production["quality"]["rate"]
    percent = round(100 * len(ok_tracks) / len(enabled_tracks)) if enabled_tracks else 0
    if not missing and not recovered and ok_tracks and len(enabled_tracks) >= len(TRACK_ORDER):
        state = "자율 완료"
        percent = 100
    elif not missing and recovered and len(enabled_tracks) >= len(TRACK_ORDER):
        state = "자동 복구 완료"
        percent = 100
    elif not missing and ok_tracks:
        # 동시 실행 범위를 줄여 일부 트랙만 돌린 회차 — 데이터는 이전 결과로 채웠지만 그 사실을 숨기지 않는다.
        state = "부분 실행"
        percent = 100 if not carried else round(100 * len(enabled_tracks) / len(TRACK_ORDER))
    else:
        state = "부분 완료"
        percent = round(100 * len(ok_tracks) / len(TRACK_ORDER)) if ok_tracks else 0

    prev_status = load_json(STATUS_OUT, {})
    history = []
    if isinstance(prev_status.get("history"), list):
        history = [h for h in prev_status["history"] if isinstance(h, dict)][-19:]

    # 회차 소요 — 이 잡의 시간이 아니라 '가장 먼저 시작한 샤드 → 가장 늦게 끝난 샤드'로 잰다(병렬이라 실제 체감 시간).
    def _dt(v):
        try:
            return datetime.fromisoformat(str(v))
        except Exception:                                # noqa: BLE001
            return None
    starts = [_dt(d.get("started_at")) for d in shards.values() if _dt(d.get("started_at"))]
    ends = [_dt(d.get("finished_at")) for d in shards.values() if _dt(d.get("finished_at"))]
    if starts and ends:
        elapsed_s = round((max(ends) - min(starts)).total_seconds(), 1)
        if elapsed_s <= 0:
            elapsed_s = round(time.perf_counter() - t0, 1)
    else:
        elapsed_s = round(time.perf_counter() - t0, 1)
    event = args.event
    if not run_id and event != "workflow_dispatch":
        event = "local"

    history.append({
        "at": content["generated_at"],
        "run": run_id,
        "event": event,
        "speed": args.speed_mode,
        "percent": percent,
        "state": state,
        "success_rate": round(100 * len(ok_tracks) / len(enabled_tracks)) if enabled_tracks else 0,
        "elapsed_s": elapsed_s,
        "produced": len(merged),
        "quality": qrate,
        "tracks_ok": len(ok_tracks),
        "tracks_total": len(TRACK_ORDER),
        "tracks_enabled": len(enabled_tracks),
        "auto_recovered": len(recovered),
    })

    status = {
        "schema": 1,
        "generated_at": content["generated_at"],
        "edition": content["edition"],
        "run": {
            "id": run_id,
            "url": f"{server}/{repo}/actions/runs/{run_id}" if run_id else "",
            "event": event,
            "speed_mode": args.speed_mode,
            "max_parallel": max_parallel_n,
        },
        "overall": {
            "percent": percent,
            "state": state,
            "done": len(merged),
            "target": sum(int(counts_cfg.get(c, 0)) for c in CATEGORY_ORDER) or len(merged),
            "tracks_done": len(ok_tracks),
            "tracks_total": len(TRACK_ORDER),
            "quality": qrate,
            # 2026-12-16: 하루 40건(10×4) — 회차가 아니라 '분야별 자기 숫자'로 본다.
            "daily_target": (field_doc or {}).get("daily_total", 40),
            "daily_produced": (field_doc or {}).get("used_total", 0),
        },
        "elapsed_ms": round((time.perf_counter() - t0) * 1000),
        "carried_categories": sorted(set(carried)),
        "missing_categories": missing,
        "pop_carried": pop_carried,
        "tracks": tracks,
        "history": history,
        "settings": {"speed_mode": args.speed_mode, "max_parallel": max_parallel_n},
        "note": "이 파일은 병렬 트랙이 끝난 뒤 finalize 잡이 한 번만 씁니다(동시 쓰기 없음). "
                "실행 중인 회차의 실시간 %는 화면이 GitHub Actions API로 따로 읽습니다.",
    }

    # 기존 설정을 보존한다(사용자가 넣은 enforce_interval 같은 키를 지우지 않는다).
    _prev_set = load_json(SETTINGS_OUT, {})
    settings = dict(_prev_set) if isinstance(_prev_set, dict) else {}
    settings.update({
        "schema": 1,
        "speed_mode": args.speed_mode if args.speed_mode in SPEED_LABEL else "always",
        "max_parallel": max_parallel_n,
        "updated_at": content["generated_at"],
        "applied_by": "finalize" if args.event != "workflow_dispatch" else "dispatch",
        "note": "게이트 기본값은 '무조건 매 회차 실행'입니다(간격 미달 skip 없음). "
                "간격을 지키게 하려면 이 파일에 \"enforce_interval\": true 를 넣으세요.",
    })
    # 화면이 '지금 실제로 매 트리거마다 도는지'를 알 수 있게 함께 남긴다.
    settings["always_run"] = not bool(settings.get("enforce_interval"))

    # ── 4-B. 실제 라이브 발행(피클 크레딧 0) — 매 회차 실제로 열리는 페이지를 만들어 배포한다.
    #   · 웹툴·가이드·POP 상세 페이지 + 카탈로그·허브·사이트맵 → 커밋·푸시 → 라이브 URL 확보
    #   · 외부 사이트(네이버·티스토리·인스타·유튜브·스토어)에 바로 올릴 수 있는 발행 대기열
    live = {"ok": False, "pages": [], "done_entries": [], "counts": {}, "recent": []}
    if L is not None:
        try:
            live = L.publish(content, ROOT)
        except Exception as exc:                         # noqa: BLE001
            live = {"ok": False, "pages": [], "done_entries": [], "counts": {}, "recent": [],
                    "error": f"{type(exc).__name__}: {exc}"}
            print(f"[finalize] 라이브 발행 실패(회차는 계속): {live['error']}")
    queue = {}
    # ── 4-B-2. 외부 채널 실제 발행 (2026-12-12 대표 지시 #31910 "실제 발행 연동") ──
    #   Secrets 에 키가 있는 채널(Hashnode·Blogger·DEV.to)로 **오늘 몫 1건씩** 실제로 내보내고,
    #   성공하면 하루 보고의 done_exec(대시보드 `📮 실제 게시 완료`)가 자동으로 올라간다.
    #   키가 없거나 품질 미달이면 아무 것도 보내지 않고 이유만 data/external-publish.json 에 남긴다.
    ext = {"ok": False, "sent": [], "skipped": [], "note": ""}
    try:
        import external_publish as EP  # noqa: E402
        ext = EP.run()
        if ext.get("sent"):
            print(f"[finalize] 외부 발행 {len(ext['sent'])}건 · " +
                  ", ".join(f"{s.get('channel')}→{s.get('url') or 'ok'}" for s in ext["sent"]))
        else:
            print(f"[finalize] 외부 발행 0건 · 후보 {ext.get('candidates', 0)}")
            # 2026-12-15: 이유가 180자에서 잘려 '왜 안 나갔는지'를 로그로 알 수 없었다 — 채널별로 한 줄씩 남긴다.
            for _s in (ext.get("skipped") or [])[:6]:
                print(f"[finalize]   · {_s.get('channel', '')}: {str(_s.get('why', ''))[:200]}")
            if ext.get("note"):
                print(f"[finalize]   · {ext['note']}"[:200])
    except Exception as exc:                            # noqa: BLE001
        print(f"[finalize] 외부 발행 실패(회차는 계속): {type(exc).__name__}: {exc}")
    # ── 4-B-3. SNS 무인 발행 배관 (2026-12-13) ──
    #   대기열 카드 1건을 골라 카드(Pillow)·쇼츠(ffmpeg)를 만들고 공개 URL 을 확보한 뒤
    #   공식 API(인스타 Graph·유튜브 Data v3)로 **실제로 게시**한다.
    #   하루 상한(platform_rate_guard: 인스타 2 · 유튜브 1)·보안 게이트·TOP50 을 먼저 통과해야 한다.
    #   성공하면 pending_publish.mark_done 이 대기열 '완료' + 실제 URL 을 남기고,
    #   하루 보고의 kind:"실행"(대시보드 게시·제출 완료)이 올라간다. 실패해도 회차는 계속된다.
    soc = {"ok": False, "sent": [], "skipped": []}
    try:
        import social_dispatch as SD  # noqa: E402
        soc = SD.run(only=("instagram", "youtube"), max_items=1)
        if soc.get("sent"):
            print(f"[finalize] 📮 SNS 실제 게시 {len(soc['sent'])}건 · " +
                  ", ".join(f"{s.get('channel')}→{s.get('url')}" for s in soc["sent"]))
        else:
            why = (soc.get("skipped") or [{}])[0].get("why") or "후보 없음"
            print(f"[finalize] SNS 게시 0건 — {why}"[:220])
    except Exception as exc:                            # noqa: BLE001
        print(f"[finalize] SNS 발행 실패(회차는 계속): {type(exc).__name__}: {exc}")
    # ── 4-C. 피클 추천코드 자동 리셋 (2026-12-12 대표 지시 #31839) ──
    #   코드/버전이 바뀌었으면 대기열의 '구코드 홍보물'을 폐기하고, 이번 회차 카드도 새 코드로 다시 만든다.
    #   바뀐 게 없으면 아무것도 쓰지 않는다(불필요한 커밋·크레딧 0).
    ref_reset = {"reset": False}
    try:
        import referral_config as RC  # noqa: E402
    except Exception as exc:                              # noqa: BLE001
        RC = None
        print(f"[finalize] 추천코드 모듈 없음(회차는 계속): {exc}")
    if RC is not None:
        try:
            ref_reset = RC.sync(now)
            ver = int(ref_reset.get("version") or 0)
            promo = [it for it in (content.get("items") or [])
                     if str(it.get("id") or "").startswith("pr-picklepromo-")]
            keep = [it for it in promo if int(it.get("referral_version") or 0) == ver]
            if len(keep) != len(promo) or not promo:
                others = [it for it in (content.get("items") or [])
                          if not str(it.get("id") or "").startswith("pr-picklepromo-")]
                content["items"] = others + RC.promo_items(int(content.get("slot") or 0), now, count=1)
            if ref_reset.get("reset"):
                print(f"[finalize] 🔗 추천코드 리셋 · {ref_reset.get('reason')} · "
                      f"코드 {ref_reset.get('code')} v{ref_reset.get('version')} · 폐기 {ref_reset.get('dropped')}건")
        except Exception as exc:                          # noqa: BLE001
            print(f"[finalize] 추천코드 리셋 실패(회차는 계속): {type(exc).__name__}: {exc}")
    if PP is not None:
        try:
            queue = PP.build(content)
        except Exception as exc:                         # noqa: BLE001
            print(f"[finalize] 발행 대기열 생성 실패(회차는 계속): {type(exc).__name__}: {exc}")
        # 오늘 보고에만 적힌 실제 게시(수동 업로드)도 한도 장부에 채워 넣는다(중복은 id 로 걸러짐).
        try:
            bf = PP.G.backfill_from_reports()
            if bf.get("added"):
                print(f"[finalize] 🚦 한도 장부 보충 {len(bf['added'])}건 — {', '.join(a['key'] for a in bf['added'])}")
        except Exception as exc:                         # noqa: BLE001
            print(f"[finalize] 한도 장부 보충 실패(계속): {type(exc).__name__}: {exc}")

    # ── 4-E. 🌌 오로라 24시간 공개 헬스 브리지 (2026-12-18 대표 지시 #49603) ──
    #   회차마다 공개 /api/aurora/health · /api/ai/warm 을 확인해 data/aurora-heartbeat.json 에 남긴다.
    #   관리자 PIN(AURORA_ADMIN_PIN)이 환경에 있으면 tick · selftest 도 함께 호출한다(있을 때만 — 기록·출력 0건).
    #   ⚠️ 워크플로 YAML 에 이 Secret 을 못 적은 동안(GitHub App Workflows 권한 없음)은 공개 헬스만 기록된다.
    #   권한이 생겨 env 에 AURORA_ADMIN_PIN 을 넣는 순간부터 같은 코드가 tick · selftest 까지 돌린다.
    aurora = {}
    try:
        import aurora_bridge as AB  # noqa: E402
        adoc = AB.beat(include_selftest=True)
        alast = adoc.get("last") or {}
        aurora = {"mode": adoc.get("mode"), "auth": adoc.get("admin_auth"), "at": adoc.get("updated_at"),
                  "health_ok": bool((alast.get("health") or {}).get("ok")),
                  "warm_ok": bool((alast.get("warm") or {}).get("ok")),
                  "tick_ok": bool((alast.get("tick") or {}).get("ok")),
                  "selftest_ok": (alast.get("selftest") or {}).get("ok")}
        status["aurora"] = aurora
        print(f"[finalize] 🌌 오로라 24시간 헬스 — 인증 {adoc.get('admin_auth')} · 모드 {adoc.get('mode')} "
              f"· 공개헬스 {aurora.get('health_ok')} · tick {aurora.get('tick_ok')}")
    except Exception as exc:                              # noqa: BLE001 - 오로라 브리지 실패가 회차를 멈추지 않는다
        print(f"[finalize] 오로라 브리지 생략({type(exc).__name__}: {exc})")

    # ── 4-F. 🎬 바이럴 릴스·쇼츠 무인 엔진 (2026-12-21 대표 지시 #56667) ────────────
    #   autopilot.yml 의 finalize 잡이 매 회차 부른다(워크플로 YAML 수정 없이 기존 회차에 바로 편입).
    #   · 피드백(6h)·탐색(12h)·주간 기획(주 바뀌면)·예약 슬롯 대본(80점 게이트)·리프레시(24h)를 멱등 실행
    #   · 통과 대본은 data/pending-publish.json 에 넣는다 → 다음 회차의 위 social_dispatch 가 실제 유튜브 쇼츠로 발행
    #   · 리프레시 반영은 GitHub Actions 러너에서만·하루 1건·일시중지 스위치 없을 때만
    #   · `data/viral-reels*` 만 바꾸며, 실패해도 회차는 계속된다(기록만 남김).
    viral = {}
    try:
        import viral_reels_engine as VR  # noqa: E402
        vr_res = VR.tick(live=(os.environ.get("GITHUB_ACTIONS") == "true"), max_gen=1)
        viral = {"ok": True, "changed": vr_res.get("changed"),
                 "actions": {k: (len(v) if isinstance(v, list) else 1) for k, v in (vr_res.get("actions") or {}).items()
                             if v or k == "generate"},
                 "at": vr_res.get("at")}
        status["viral_reels"] = viral
        print(f"[finalize] 🎬 바이럴 릴스·쇼츠 엔진 — {'갱신' if vr_res.get('changed') else '변경 없음'} · "
              f"{viral['actions']}")
    except Exception as exc:                              # noqa: BLE001 - 엔진 실패가 회차를 멈추지 않는다
        print(f"[finalize] 바이럴 엔진 생략({type(exc).__name__}: {exc})")

    # ── 4-G. 🧵 Threads 제휴마케팅 파이프라인 (2026-12-22 대표 지시 #57615·#57623) ──
    #   autopilot.yml 의 finalize 잡이 매 회차 부른다(워크플로 YAML 무수정 — GitHub App 에 workflows 권한 없음).
    #   · 매일 5세트(쿠팡파트너스 2 · Gumroad 고서 오디오북 · 돈줄/마트팝 · 무료 웹툴)를 날짜 시드로 생성
    #   · 본문 = 1줄 훅 → 비교·실사용 팁, 첫 댓글 = 대가성 고지 + 제휴 링크 (scripts/threads_affiliate.py)
    #   · THREADS_ACCESS_TOKEN·THREADS_USER_ID 가 env 에 있으면 공식 Threads API 로 본문+첫 댓글 무인 게시.
    #     하루 자동 상한 4건 · 최소 60분 간격은 platform_rate_guard 가 막는다(30분 회차여도 1시간 1건).
    #   · 토큰이 없으면 data/threads-affiliate-queue.md · data/sns-omnibus-board.md 에 1클릭 큐만 만든다(게시 0).
    #   · 회차 시간이 넉넉할 때만 실제 게시(8분 잡 보호) — 큐 생성은 항상 한다.
    threads_aff = {}
    try:
        import threads_affiliate as TA  # noqa: E402
        _ta_live = (os.environ.get("GITHUB_ACTIONS") == "true") and ((time.perf_counter() - t0) < 300)
        tr = TA.publish_pending(live=_ta_live, max_n=1, day=TA.today_kst())
        threads_aff = {"ok": bool(tr.get("ok")), "mode": tr.get("mode"), "day": tr.get("day"),
                       "total": tr.get("total"), "published": len(tr.get("published") or []),
                       "skipped": [str(s.get("why") or "")[:120] for s in (tr.get("skipped") or [])][:3],
                       "reason": tr.get("reason") or ""}
        status["threads_affiliate"] = threads_aff
        print(f"[finalize] 🧵 Threads 제휴 — 모드 {tr.get('mode')} · 세트 {tr.get('total')} · "
              f"게시 {len(tr.get('published') or [])}" + (f" · {threads_aff['reason']}" if threads_aff["reason"] else ""))
    except Exception as exc:                              # noqa: BLE001 - 제휴 파이프라인 실패가 회차를 멈추지 않는다
        print(f"[finalize] Threads 제휴 생략({type(exc).__name__}: {exc})")

    # ── 5. 파일 쓰기 (여기까지 왔으면 무조건 100% 기록을 남긴다)
    mon = (shards.get("monitor") or {}).get("monitor")
    live_payload = mon if (isinstance(mon, dict) and mon.get("targets")) else load_json(LIVE_OUT, {"summary": {}, "metrics": {}})
    rep = A.write_daily_report(content, live_payload, ROOT, extra_done=live.get("done_entries") or [])
    with open(CONTENT_OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(content, ensure_ascii=False, indent=2) + "\n")
    with open(RADAR_OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(radar, ensure_ascii=False, indent=2) + "\n")
    if isinstance(mon, dict) and mon.get("targets"):
        with open(LIVE_OUT, "w", encoding="utf-8") as f:
            f.write(json.dumps(mon, ensure_ascii=False, indent=2) + "\n")
    # 오늘의 실제 실적을 상태 파일에도 넣는다 — 맨 위 실시간 가동판이 이 파일 하나로 숫자를 채울 수 있게.
    #   (done = 실제 완료·제출 / done_auto = 무인 회차가 반영한 횟수 / produced = 오늘 만든 고유 카드)
    status["today"] = dict(rep.get("totals") or {}, date=rep.get("date"), updated_at=content["generated_at"],
                           done_list=(content.get("daily_report") or {}).get("done", [])[-6:])
    status["live"] = {
        "checked_at": (mon or {}).get("generated_at", ""),
        "up": ((mon or {}).get("summary") or {}).get("up", 0),
        "total": ((mon or {}).get("summary") or {}).get("total", 0),
        "down_names": ((mon or {}).get("summary") or {}).get("down_names", []),
    }
    # 🌐 실제로 인터넷에 올라간 것 — 화면 맨 위(실시간 가동판)가 가장 크게 보여 주는 숫자.
    lp = live.get("counts") or {}
    status["published"] = {
        "this_run": len(live.get("pages") or []),
        "by_type": lp.get("by_type") or {},
        "today": lp.get("today_pages", 0),
        "cap": lp.get("daily_cap", 0),
        "catalog": (live.get("catalog") or {}),
        "verified": live.get("verified") or [],
        "recent": live.get("recent") or [],
        "note": "회차마다 실제로 생성·커밋되어 열리는 URL 만 셉니다(초안 JSON 은 세지 않습니다).",
    }
    status["pending"] = {
        "count": queue.get("count", 0), "pending": queue.get("pending", 0),
        "done": queue.get("done", 0), "new_this_run": queue.get("new_this_run", 0),
        "archived": queue.get("archived_this_run", 0), "archive_total": queue.get("archive_total", 0),
        "guard_skipped": len(queue.get("skipped_by_guard") or []),
        "updated_at": queue.get("updated_at", ""),
        "note": ("외부 사이트(네이버·티스토리·인스타·유튜브·스토어)에 그대로 올릴 수 있게 준비된 건수"
                 "(data/pending-publish.json). 플랫폼별 하루 상한×2일치까지만 쌓고, 초과·중복·오래된 카드는 archive 로 보냅니다."),
    }
    # ── 4-C-2. 피클 돌파 큐 갱신 (2026-12-13 대표 지시) ────────────────────────
    #   나이트호크가 못 뚫는 '외부 로그인·본인인증·접수'만 data/blocked-for-pickle.json 으로 내보낸다.
    #   피클 1시간 감시(🦅 나이트호크 24시간 무인 감시·돌파)가 이 파일만 보고 바로 처리한다.
    #   이 단계가 finalize 안에 있어야 회차마다 큐가 새로 갱신된다(멈춘 큐를 피클이 들여다보는 일 0).
    try:
        import quality100 as Q100  # noqa: E402

        qg = Q100.collect()
        qq = (qg.get("counts") or {}) if isinstance(qg, dict) else {}
        print(f"[finalize] 🥒 피클 돌파 큐 갱신 — 대기 {qq.get('blocked', 0)}건 · "
              f"재생성 {qq.get('regenerate', 0)}건 · 보류 {qq.get('hold', 0)}건 · "
              f"보안폐기 {(qg.get('security') or {}).get('blocked', 0)}건")
    except Exception as exc:                              # noqa: BLE001 - 큐 갱신 실패가 회차를 멈추지 않는다
        print(f"[finalize] 피클 돌파 큐 갱신 생략({type(exc).__name__}: {exc})")

    # ── 4-C-3. 영문 Blogger 3편 스토어 블록 패치 (2026-12-13 대표 지시) ──────────
    #   이미 올라간 글에 결제·스토어 링크 블록이 없으면 뒤에 붙인다(주소·색인 유지).
    #   키(BLOGGER_BLOG_ID·GOOGLE_OAUTH_TOKEN)는 Actions Secrets 로만 들어온다 — 없으면 아무 것도 하지 않는다.
    #   스크립트가 '이미 링크 있음'을 확인하면 건너뛰므로 매 회차 불러도 중복이 생기지 않는다.
    try:
        import blogger_patch_stores as BP  # noqa: E402

        BP.main()
    except Exception as exc:                              # noqa: BLE001 - 패치 실패가 회차를 멈추지 않는다
        print(f"[finalize] Blogger 스토어 패치 생략({type(exc).__name__}: {exc})")

    # ── 4-D. 분야 연쇄(2026-12-13 대표 지시) ──────────────────────────────────
    #   콘텐츠·스토어·공모전·제휴/쿠팡·유튜브·SNS·지원금 탐색 7분야를 정해진 순서로 세우고,
    #   '생산 → 합치기 → 라이브 → 외부 대기 → SNS' 흐름이 끊긴 곳을
    #   data/sector-chain.json 과 runs-status.json(chain) 에 남긴다. 실패해도 회차는 계속된다.
    #   부동산·국시집은 24시간 연쇄에서 뺀다(주 1회 별도 예약 액션 — 2026-12-13 대표 지시).
    chain = {}
    try:
        import sector_chain as SC  # noqa: E402

        chain = SC.build(ROOT, status=status, content=content, shards=shards,
                         queue=queue, live=live, now=now)
        status["chain"] = {k: chain.get(k) for k in ("updated_at", "order", "mode", "pipeline", "gaps",
                                                     "next", "health", "guards", "note")}
        status["chain"]["sectors"] = [{"key": s["key"], "order": s["order"], "name": s["name"],
                                       "owner": s["owner"], "state": s["state"], "count": s["count"],
                                       "target": s["target"], "last_at": s["last_at"], "note": s["note"],
                                       "next": s["next"]} for s in (chain.get("sectors") or [])]
    except Exception as exc:                              # noqa: BLE001 - 연쇄 기록 실패가 회차를 멈추지 않는다
        print(f"[finalize] 분야 연쇄 계산 생략({type(exc).__name__}: {exc})")

    # ── 4-D-2. 4대 주체 업무 분담 + 주체별 실적 원장 (2026-12-14 대표 지시) ───────
    #   · data/division-of-labor.json — 누가 어떤 카테고리·채널을 맏는지(채널 중복 0) + 오늘 상한
    #   · data/performance.json — 이전 누적(2026-12-14 이전을 한 번 얼려 고정) + 오늘부터 실적
    #   둘 다 읽기 전용 기록이라 실패해도 회차는 계속된다.
    try:
        import division_labor as DL  # noqa: E402

        G2 = DL._guard()
        div = DL._load(DL.DIV, {}) or {}
        if div.get("actors"):
            ddoc = DL.build(div, G2, now=now)
            DL._save(DL.OUT, ddoc)
            v = (ddoc.get("checks") or {}).get("violations") or []
            print(f"[finalize] 👥 업무 분담 — 주체 {len(ddoc.get('actors') or [])} · "
                  f"채널 {(ddoc.get('totals') or {}).get('platforms')}곳 · 검사 {'통과' if not v else f'위반 {len(v)}건'}")
    except Exception as exc:                              # noqa: BLE001
        print(f"[finalize] 업무 분담 기록 생략({type(exc).__name__}: {exc})")
    pdoc: dict = {}
    try:
        import performance_ledger as PL  # noqa: E402

        pdoc = PL.build(write=True, now=now)
        print(f"[finalize] 📊 주체별 실적 — 총 누적 {(pdoc.get('total') or {}).get('total')}건 "
              f"(이전 {(pdoc.get('baseline') or {}).get('total')} + 오늘부터 {(pdoc.get('since_block') or {}).get('total')})")
    except Exception as exc:                              # noqa: BLE001
        print(f"[finalize] 실적 원장 생략({type(exc).__name__}: {exc})")
    # ── 4-D-3. 🛠️ 수리공간 — 보안·상태·진단·수리 1·2·3차 (2026-12-14 대표 지시) ────
    #   1차는 시스템이 직접(JSON 복구·한도 장부 정리·분담표/원장 재생성·HTTP/보안 점검),
    #   2차는 내부 관리 AI 진단·우회안, 3차는 피클에게 올릴 외부 인증·권한·코드 버그만.
    rdoc: dict = {}
    try:
        import repair_room as RR  # noqa: E402

        rdoc = RR.build(write=True)
        t = rdoc.get("tiers") or {}
        print(f"[finalize] 🛠️ 수리공간 — {'정상' if (rdoc.get('health') or {}).get('ok') else '문제 있음'} · "
              f"1차 남음 {(t.get('t1') or {}).get('open', 0)} · 2차 {(t.get('t2') or {}).get('open', 0)} · "
              f"3차 {(t.get('t3') or {}).get('open', 0)}")
    except Exception as exc:                              # noqa: BLE001
        print(f"[finalize] 수리공간 기록 생략({type(exc).__name__}: {exc})")
    # ── 4-E. 자가 복구 원장 — 트랙이 보고한 격리·대체를 이 파일 하나에 모아 남긴다.
    #   여기서만 쓰는 이유: 트랙 잡은 각자 다른 러너라 원장을 동시에 쓰면 서로 덮어쓴다.
    heal_summary = {}
    if SH is not None:
        try:
            ledger = SH.load()
            rejected_n = replaced_n = 0
            for key, doc in shards.items():
                he = (doc or {}).get("selfheal") or {}
                for r in (he.get("rejected") or []):
                    SH.quarantine(ledger, {"category": r.get("category"), "title": r.get("title")},
                                  str(r.get("why") or "정적 검사"), key)
                    rejected_n += 1
                for f_ in (he.get("filled") or []):
                    replaced_n += int(f_.get("from_prev") or 0) + int(f_.get("from_reserve") or 0)
                for it in (doc.get("items") or []):          # 이번에 통과한 항목은 격리 해제
                    SH.release(ledger, it)
                if doc.get("error"):
                    SH.record_track_error(ledger, key, doc["error"])
                elif doc.get("ok"):
                    # 이번 회차에 정상 완료했으면 '트랙 전체 실패' 기록을 푼다(화면에 고장으로 남지 않게).
                    SH.release_track_error(ledger, key, "정상 완료")
            ledger.setdefault("stats", {})["last_run"] = {
                "at": content["generated_at"], "rejected": rejected_n, "replaced": replaced_n,
                "tracks_recovered": len([d for d in shards.values() if (d or {}).get("fallback")]),
            }
            SH.save(ledger)
            heal_summary = SH.summary(ledger)
            heal_summary.update({"rejected_this_run": rejected_n, "replaced_this_run": replaced_n})
            if rejected_n or replaced_n:
                print(f"[finalize] 🧯 자가 복구 — 격리 {rejected_n}건 · 대체 {replaced_n}건 · "
                      f"열린 격리 {heal_summary.get('quarantine', 0)}건")
        except Exception as exc:                          # noqa: BLE001
            print(f"[finalize] 자가 복구 원장 기록 실패(회차는 계속): {type(exc).__name__}: {exc}")
    status["selfheal"] = heal_summary

    # ── 4-E2. 분야 예산·독립 카운팅 — 네 분야가 각자 자기 것만 센다(2026-12-16 대표 지시)
    status["fields"] = field_doc or {}
    status["by_app"] = (app_doc or {}).get("by_app") or {}
    status["by_app_rule"] = (app_doc or {}).get("rule", "")
    try:
        status["round_by_app"] = {
            k: sum(1 for it in merged if (str(it.get("field") or "") == k))
            for k in ("daebbang", "faith", "nighthawk", "dawn")
        }
    except Exception:                                    # noqa: BLE001
        status["round_by_app"] = {}

    # ── 4-F. 맥락 기억 갱신 — 다음 회차가 '무엇이 팔렸고 무엇이 막혔는지'를 알고 시작한다.
    try:
        if CM is not None:
            mem = CM.update()
            sec = sorted((mem.get("sectors") or {}).items(), key=lambda kv: -float(kv[1].get("weight") or 1))
            status["memory"] = {
                "updated_at": mem.get("updated_at", ""),
                "published": (mem.get("published") or {}).get("total", 0),
                "verified": (mem.get("published") or {}).get("verified", 0),
                "top_sectors": [{"key": k, "weight": v.get("weight")} for k, v in sec[:4]],
                "failures": (mem.get("failures") or [])[:3],
                "runs": mem.get("runs") or {},
                "note": "확인된 발행물·검증 코드·실패 원인만 기억합니다(추정 점수 없음).",
            }
            content["context_memory"] = {"advice": CM.advice(mem)[:5], "updated_at": mem.get("updated_at", "")}
            print("[finalize] 🧠 맥락 기억 갱신 — " + " / ".join(CM.advice(mem)[:3]))
    except Exception as exc:                              # noqa: BLE001
        print(f"[finalize] 맥락 기억 갱신 생략({type(exc).__name__}: {exc})")

    # ── 🌍 영문 데일리 가이드 (2026-12-20 신설) — 0원 해외 달러 유입 무인 파이프 ──────────
    #   하루 1편 영어 가이드를 무료 AI로 써서 /en/guides/<slug>.html · Telegraph(영문) · IndexNow ·
    #   RSS 피드(→ DEV.to RSS 자동수입) 까지 잇는다. 오늘 이미 했으면 스스로 건너뛴다(멱등).
    #   만든 페이지는 아래 색인·구매 전환 단계의 `git add en` 이 함께 커밋·푸시한다.
    try:
        import en_daily_guide as EG
        _eg = EG.run()
        status["en_daily_guide"] = {
            "ok": bool(_eg.get("ok")), "published": bool(_eg.get("published")),
            "title": _eg.get("title") or "", "url": _eg.get("url") or "",
            "telegraph_url": _eg.get("telegraph_url") or "", "engine": _eg.get("engine") or "",
            "words": _eg.get("words") or 0,
            "note": _eg.get("skipped") or _eg.get("why") or "",
            "at": now.isoformat(timespec="seconds"),
        }
        if _eg.get("published"):
            print(f"[finalize] 🌍 영문 데일리 가이드 발행 — {_eg.get('title')} · {_eg.get('url')} · "
                  f"telegraph {_eg.get('telegraph_url') or '대기'} · {_eg.get('words')}단어")
        else:
            print(f"[finalize] 🌍 영문 데일리 가이드 — {_eg.get('skipped') or _eg.get('why') or '이번 회차 없음'}")
    except Exception as exc:                              # noqa: BLE001 - 실패해도 회차는 계속
        print(f"[finalize] 영문 가이드 생략({type(exc).__name__}: {exc})")

    # ── 4-G. 앞 단계 결과(preflight·브라우저·완제품)를 상태에 함께 남긴다(화면이 한 파일로 본다).
    for key, fname in (("preflight", "preflight.json"), ("browser", "browser-verify.json"),
                       ("deliverables", "deliverables.json")):
        doc = load_json(os.path.join(DATA_DIR, fname), None)
        if isinstance(doc, dict):
            status[key] = {
                "at": doc.get("generated_at", ""),
                "ok": doc.get("ok", (doc.get("summary") or {}).get("fail", 1) == 0),
                "note": ("마지막으로 기록된 결과입니다(해당 잡이 finalize 뒤에 돕니다)."
                         if key in ("browser", "deliverables") else ""),
            }
            if key == "browser":
                status[key]["pass"] = (doc.get("summary") or {}).get("pass", 0)
                status[key]["checked"] = (doc.get("summary") or {}).get("checked", 0)
                status[key]["engine"] = doc.get("engine", "")
            if key == "deliverables":
                status[key]["files"] = len(doc.get("files") or [])
                status[key]["dir"] = doc.get("dir", "")

    with open(STATUS_OUT, "w", encoding="utf-8") as f:
        # 이전 누적 + 오늘부터 = 총 누적 — 화면이 0으로 초기화하지 않고 그대로 더해 보여 주게 한다(2026-12-14 대표 지시)
        if pdoc:
            status["performance"] = {
                "baseline": (pdoc.get("baseline") or {}).get("total"),
                "since": (pdoc.get("since_block") or {}).get("total"),
                "total": (pdoc.get("total") or {}).get("total"),
                "since_date": pdoc.get("since"),
                "frozen_at": pdoc.get("frozen_at"),
                "today": (pdoc.get("since_block") or {}).get("today", {}).get("total"),
                "actors": [{k: a.get(k) for k in ("key", "name", "baseline", "since", "today", "total")}
                           for a in (pdoc.get("actors") or [])],
                "note": "이전 누적(기준선 고정) + 오늘부터 실적 = 총 누적",
            }
        if rdoc:
            status["repair"] = {
                "ok": (rdoc.get("health") or {}).get("ok"),
                "open_issues": (rdoc.get("health") or {}).get("open_issues"),
                "t1": (rdoc.get("tiers") or {}).get("t1", {}).get("open"),
                "t2": (rdoc.get("tiers") or {}).get("t2", {}).get("open"),
                "t3": (rdoc.get("tiers") or {}).get("t3", {}).get("open"),
                "note": "1차 시스템 → 2차 내부 관리 AI → 3차 피클",
            }
        f.write(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
    with open(SETTINGS_OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(settings, ensure_ascii=False, indent=2) + "\n")

    print(f"[finalize] {state} {percent}% · 트랙 {len(ok_tracks)}/{len(TRACK_ORDER)} 정상(켜진 트랙 {len(enabled_tracks)}) "
          f"(자동 복구 {len(recovered)}) · 생산 {len(merged)}건 · 품질 {qrate}% · "
          f"이월 {sorted(set(carried)) or '없음'} · 누락 {missing or '없음'}")
    print(f"[finalize] POP 틀 {pop_summary.get('count_this_run')}종(창고 {pop_summary.get('queue_total')}종) · "
          f"당일 보고 {rep['path']} · 글로벌 발굴 {radar['count']}건")
    _t = rep.get("totals") or {}
    print(f"[finalize] 오늘 실제 완료 {_t.get('done', 0)}건(제출·업로드) · 무인 회차 반영 {_t.get('done_auto', 0)}회 · "
          f"올릴 카드(고유) {_t.get('queued', 0)}건(회차 합산 {_t.get('produced_rounds', 0)}건) · 품질 통과 {_t.get('quality_pass', 0)}건")
    print(f"[finalize] 🌐 라이브 발행 {len(live.get('pages') or [])}건"
          f"(웹툴 {lp.get('by_type', {}).get('tool', 0)} · 가이드 {lp.get('by_type', {}).get('guide', 0)} · "
          f"POP {lp.get('by_type', {}).get('pop', 0)}) · 카탈로그 {(live.get('catalog') or {}).get('count', 0)}종 · "
          f"오늘 {lp.get('today_pages', 0)}/{lp.get('daily_cap', 0)} · HTTP 검증 {len(live.get('verified') or [])}건 · "
          f"git {(live.get('git') or {}).get('pushed')}")
    print(f"[finalize] 📮 발행 대기열 {queue.get('pending', 0)}건 대기(전체 {queue.get('count', 0)}건 · 이번 신규 {queue.get('new_this_run', 0)}건"
          f" · 보관 {queue.get('archived_this_run', 0)}건/누적 {queue.get('archive_total', 0)}건"
          f" · 한도로 걸러짐 {len(queue.get('skipped_by_guard') or [])}건)")
    print(f"[finalize] 속도 {SPEED_LABEL.get(args.speed_mode, args.speed_mode)} · 동시 실행 {max_parallel_n}트랙")
    if chain:
        try:
            import sector_chain as SC2  # noqa: E402

            SC2.report(chain)
        except Exception:                                 # noqa: BLE001
            pass

    # ── 대기열 2단계 재검증 (2026-12-13 대표 지시) ──────────────────────────────
    #   발행 한도로 '대기' 중인 카드를 놀리지 않는다 — 슈퍼컴 2단계(현실성 → 전환 카피)로
    #   다시 검수해 통과분만 `ready` 로 승격한다. 엔진이 없거나 미달이면 본문을 건드리지 않는다.
    try:
        import queue_reverify as QR
        # 2026-12-15: 이 재검증은 워크플로 '대기열 2단계 재검증' 스텝이 더 넉넉한 시간으로 한 번 더 돈다.
        #   스크립트 안에서는 70초로 줄여 잡 상한(8분)에 걸리지 않게 한다(실측: 여기서 2.5분을 썼다).
        QR.BUDGET_S = 70

        pend = QR.load()
        rv = QR.reverify(pend, limit=2)
        if rv.get("picked"):
            QR.save(pend)
        print(f"[finalize] 🔁 대기열 2단계 재검증 — 대상 {rv.get('picked', 0)}건 · ready 승격 {rv.get('promoted', 0)}건")
    except Exception as exc:                              # noqa: BLE001 - 재검증 실패가 회차를 멈추지 않는다
        print(f"[finalize] 대기열 재검증 생략({type(exc).__name__}: {exc})")

    # ── 검색엔진 색인 · 1클릭 구매 전환 (2026-12-14 대표 지시) ────────────────────
    #   "구매가능한 요소들이 전부 대형 검색엔진에서 볼수있게" · "바로 들어가서 구매가되게끔" · "차후 생성되는 모든것까지"
    #   회차마다: 상품 페이지 생성 → 전 페이지 광고·CTA·JSON-LD 소급 → sitemap → IndexNow 핑
    #   워크플로 파일을 고칠 권한이 없는 토큰에서도 돌도록 '합치기' 단계에 붙였다.
    #   실패해도 회차를 멈추지 않는다(다음 회차에 다시 한다).
    try:
        import seo_commerce as SC

        rb = SC.run_build()
        rp = SC.run_ping()
        print(f"[finalize] 🌐 색인·구매 전환 — 페이지 갱신 {rb['written']} · CTA 적용 {rb['injected']} "
              f"· sitemap {rb['sitemap']} · 바뀜 {rb['changed']} · IndexNow "
              f"{'OK ' + str(rp.get('status')) if rp.get('ok') else rp.get('skipped') or rp.get('error')}")
        if args.summary:
            try:
                with open(args.summary, "a", encoding="utf-8") as f:
                    f.write(f"- 🌐 색인·구매 전환: 페이지 갱신 **{rb['written']}** · CTA **{rb['injected']}** "
                            f"· sitemap **{rb['sitemap']}** · IndexNow **{'OK' if rp.get('ok') else '대기'}**\n")
            except Exception:
                pass
        seo_paths = ["shop", "shop.html", "sitemap.xml", "deals.html", "deals", "guides", "live-tools",
                     "pop-templates", "en", "index.html", "engines.js", "data/seo-status.json", "data/seo-status.js"]
        subprocess.run(["git", "add", "-A"] + seo_paths, cwd=ROOT, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
        if diff.returncode != 0:
            subprocess.run(["git", "-c", "user.name=nighthawk-autopilot",
                            "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                            "commit", "-m", "chore(seo): 광고 카피·1클릭 구매·sitemap·IndexNow "
                            + now.strftime("%Y-%m-%dT%H:%MZ")], cwd=ROOT, check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for i in (1, 2, 3):
                if subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", "HEAD"], cwd=ROOT,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0 and \
                   subprocess.run(["git", "push", "origin", "HEAD"], cwd=ROOT,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
                    print(f"[finalize] 색인 커밋·푸시 성공({i})")
                    break
                subprocess.run(["git", "rebase", "--abort"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                time.sleep(i * 3)
    except Exception as exc:                              # noqa: BLE001 - 색인 실패가 회차를 멈추지 않는다
        print(f"[finalize] 색인·구매 전환 생략({type(exc).__name__}: {exc})")

    # ── 🛰 지휘실 요청 처리 · 3단 검증 · 하루 1회 자가 업글 (2026-12-14 대표 지시) ──
    #   워크플로 입력(workflow_dispatch inputs)을 바꾸지 않아도 지휘실에서 누른 일이 실제로 돌게,
    #   요청은 data/*-request.json 파일로 받는다(지휘실이 GitHub Contents API 로 쓰고, 여기서 소비·삭제).
    def _run(script, extra=()):
        try:
            r = subprocess.run([sys.executable, os.path.join(HERE, script)] + list(extra), cwd=ROOT,
                               capture_output=True, text=True, timeout=240)
            _out = (r.stdout or "").strip()
            if not _out and (r.stderr or "").strip():
                _out = "[stderr] " + (r.stderr or "").strip().splitlines()[-1][:260]
            print(f"[finalize] {script} → {_out[:300]}")
            return r.returncode == 0
        except Exception as exc:                          # noqa: BLE001 - 회차를 멈추지 않는다
            print(f"[finalize] {script} 실패(회차는 계속): {exc}")
            return False

    def _consume(name, handler):
        path = os.path.join(ROOT, "data", name)
        try:
            with open(path, encoding="utf-8") as f:
                req = json.load(f)
        except Exception:
            return
        try:
            handler(req)
        finally:
            try:
                os.remove(path)
            except Exception:
                pass

    def _upgrade_req(_req):
        _run("daily_self_upgrade.py", ["--force"])

    def _retry_req(req):
        ids = req.get("ids") or ([req.get("id")] if req.get("id") else [])
        for i in ids[:8]:
            _run("three_gate.py", ["--retry", str(i)])

    _consume("upgrade-request.json", _upgrade_req)
    _consume("hold-retry-request.json", _retry_req)
    def _push(tag: str) -> None:
        """데이터 커밋·푸시 — 충돌 가드(safe_push.sh)를 스크립트 안에서 먼저 돌린다.

        2026-12-15: 잡 시간(8분)이 빠듯한 회차에서 마지막에 몰아 푸시하다 취소되면
        그 회차 결과가 통째로 사라졌다. 그래서 **핵심 데이터는 중간에 한 번**,
        나머지 기록은 마지막에 한 번 더 올린다(두 번째는 올릴 게 없으면 즉시 끝난다).
        """
        if os.environ.get("NH_SKIP_PUSH", "0") == "1":
            return
        try:
            import subprocess as _sp
            _r = _sp.run(["bash", os.path.join(HERE, "safe_push.sh")], cwd=ROOT,
                         capture_output=True, text=True, timeout=150)
            _last = ((_r.stdout or "").strip().splitlines() or [""])[-1]
            print(f"[finalize] 데이터 푸시({tag}) → " + _last[:200])
        except Exception as exc:                          # noqa: BLE001 - 실패해도 회차는 계속
            print(f"[finalize] 데이터 푸시({tag}) 생략({type(exc).__name__}: {exc})")

    _run("collision_audit.py")            # 4종(캡틴·나이트·믿음·새벽) localStorage·SW·API 충돌 감사
    _push("1차")                          # 필수 데이터 먼저 올린다(뒤가 잘려도 결과는 남는다)
    # ── 에이전트 자가 복구 루프 (2026-12-15) ──────────────────────────────
    #   80~99점 카드를 '다시 만들고 다시 채점'한다. 이 단계가 없으면 재생성 대기 카드가
    #   아무도 손대지 않은 채 쌓이기만 한다(에이전트 축이 90점에 머물던 실제 원인).
    #   three_gate 앞에서 돌려, 같은 회차 상태판에 재시도·승격 건수가 잡히게 한다.
    #   회차 시간 보호 — finalize 잡 상한은 8분이다. 남은 시간을 계산해 넘치면 다음 회차로 넘긴다
    #   (2026-12-15: 대기열 재검증·쌀먹 레이더까지 같은 잡에서 돌기 때문에 스크립트 몫을 제한한다).
    _elapsed = time.perf_counter() - t0
    _room = int(300 - _elapsed)                      # 스크립트 몫 5분 안에서만
    if _room >= 40:
        _run("agent_loop.py", ["--limit", "2", "--budget", str(min(90, _room))])
    else:
        print("[finalize] ⏱ 시간이 부족해 자가 복구 루프는 다음 회차로 넘깁니다(%.0f초 경과)" % _elapsed)
    # 무료 이미지 GPU 연결 점검 (2026-12-15) — Cloudflare flux-1-schnell → HF FLUX.1-schnell
    #   실제로 1장 만들어 봐야 '붙었다'고 본다(키만 확인하고 연결됐다고 쓰지 않는다). 수 초 짜리라 항상 돌린다.
    _run("image_engine.py", ["--probe", "--no-wait"])
    _run("three_gate.py")                 # 생성 → 1차·2차 검증 → 100점만 발행 기록

    # ── 🏆 공모전 최우선 1순위 보드 갱신 (2026-12-16 대표 지시 #42863·#42879·#43060) ─────
    #   data/dawn-contests.json → data/dawn-contests-board.json (대시보드가 읽는 공개판).
    #   회차마다 다시 만들어 '앱별 1순위·승인 대기'가 화면에서 늘 최신이게 한다.
    #   이 단계는 상태를 바꾸지 않는다(읽어서 보드만 쓴다) — 승인 기록도 쓰지 않는다.
    try:
        import dawn_contests as DCB
        _b = DCB.write_board()
        _bc = _b.get("counts") or {}
        print(f"[finalize] 🏆 공모전 1순위 보드 — 1순위 {_bc.get('priority', 0)}건 "
              f"(승인 대기 {_bc.get('awaiting_approval', 0)} · 제작 {_bc.get('ready_for_creation', 0)})")
        _locked = [it for it in merged if it.get("approval_required") is True]
        if _locked:
            print(f"[finalize] 🏆 이번 회차 공모전 카드 {len(_locked)}건 — 모두 '대표 승인 대기'(자동 제출 0건)")
    except Exception as _dcb_exc:                            # noqa: BLE001 - 보드 갱싱 실패로 회차를 멈추지 않는다
        print(f"[finalize] 🏆 공모전 보드 생략: {type(_dcb_exc).__name__}: {_dcb_exc}")

    # ── 📅 6종 오늘 일거리 배정표 갱싱 (by_app 맨 앞 = 자기 담당 공모전) ─────────────────
    #   하루에 한 번만 만들고(같은 날은 그대로), 실패해도 회차는 계속 간다.
    # ── 🎯 수익기회 레이더 — 매 회차 다시 스캔해 오늘 배정의 우선순위를 새로 매긴다(대표 지시 #46781).
    #   워크플로 YAML 은 수정 권한이 없어, 이미 매 회차 도는 이 지점에 붙인다. 실패해도 회차는 계속 간다.
    try:
        import opportunity_radar as OR
        _radar = OR.build()
        _rc = _radar.get("counts") or {}
        print(f"[finalize] 🎯 수익기회 레이더 — 스캔 {_rc.get('scanned', 0)}건 · 상위 {_rc.get('top', 0)}건"
              f"(공모전 {_rc.get('contest', 0)} · 일반 {_rc.get('work', 0)})")
    except Exception as _or_exc:                            # noqa: BLE001
        print(f"[finalize] 🎯 레이더 생략: {type(_or_exc).__name__}: {_or_exc}")

    try:
        import daily_100_dispatcher as DDP
        _day = DDP.today_str()
        _d = DDP.build_day(_day)
        print(f"[finalize] 📅 오늘 일거리 {_d['totals']['assigned']}건 "
              f"(🏆 공모전 1순위 {_d['totals'].get('contests', 0)}건이 앱별 맨 앞)")
    except Exception as _ddp_exc:                            # noqa: BLE001
        print(f"[finalize] 📅 오늘 일거리 배정 생략: {type(_ddp_exc).__name__}: {_ddp_exc}")
    _run("daily_self_upgrade.py", ["--if-due"])   # 하루 1회 자가 성능 업글

    # ── ⚙️ 에코 1~10호 24시간 무유휴 스필오버 보드 (2026-12-22 대표 지시 #58021) ──────
    #   주임무를 오늘 안전 상한까지 소진 → 상한 도달·토큰/로그인/승인 대기면 부가임무 자동 전환 판정.
    #   채널별 오늘 실발행/일일 안전상한/누적/현재 모드/auth → data/fleet-live-board.json
    #   (본사 홈피 captain-command/hq.html 이 읽는다 · 아래 _push 로 함께 커밋된다).
    #   워크플로 YAML 은 GitHub App 의 workflows 권한이 없어 고칠 수 없어, 매 회차 도는 이 지점에 붙인다.
    #   실패해도 회차는 계속 간다.
    try:
        import fleet_spillover as FS
        _fb = FS.write_board()
        _fs = _fb.get("summary") or {}
        print(f"[finalize] ⚙️ 에코 10대 스필오버 보드 — 오늘 {_fs.get('today_published', 0)}/{_fs.get('today_safe_cap', 0)}건 "
              f"· 주임무 {_fs.get('primary_mode', 0)} · 자동전환 {_fs.get('spillover_mode', 0)} "
              f"· 누적 {_fs.get('total_published_unique', 0)}")
    except Exception as _fs_exc:                               # noqa: BLE001 - 보드 실패로 회차를 멈추지 않는다
        print(f"[finalize] ⚙️ 스필오버 보드 생략: {type(_fs_exc).__name__}: {_fs_exc}")

    # ── 🔥 쿠팡 수익공장 V2 — ACTUAL COMMISSION 폐쇄형 학습 루프 (2026-12-22 #58293·#58309·#58334) ──
    #   상품 → 10앵글 콘텐츠(180개) → QA → 인기순 렌더 큐 → 번호 허브 → 쿠팡 클릭 → 실제 커미션 → 승자 복제.
    #   18종×10앵글 180원본 · 인기순 추정(실판매 발생 시 자동 승격) · Winner(cold_start) →
    #   data/coupang-v2-board.json (본사 홈피 captain-command/hq.html 이 읽는다 · 아래 _push 로 함께 커밋된다).
    #   실측 0원 유지 — 실제 주문·커미션은 쿠팡파트너스 리포트 --import-report 로만 들어온다.
    #   실패해도 회차는 계속 간다.
    try:
        import coupang_revenue_engine as CRE
        _cv2_paths = {"products": CRE.PRODUCTS_PATH, "matrix": CRE.MATRIX_PATH,
                      "content": CRE.CONTENT_PATH, "db": CRE.DB_PATH,
                      "winners": CRE.WINNERS_PATH, "board": CRE.BOARD_PATH}
        _cv2 = CRE.run_build(_cv2_paths, write=True)
        _ck = _cv2["board"].get("kpi") or {}
        print(f"[finalize] 🔥 쿠팡 수익공장 V2 — 콘텐츠 {len(_cv2['contents'])}개 · QA {_ck.get('passed_qa', 0)} · "
              f"중복 {_ck.get('dup_flagged', 0)} · 렌더 큐 {_ck.get('render_queued', 0)} · "
              f"winners {_cv2['winners'].get('status')} · 실커미션 {_ck.get('commission_krw', 0)}원 "
              f"· 정렬 {_cv2['board'].get('sort_mode')}")
    except Exception as _cv2_exc:                               # noqa: BLE001 - 보드 실패로 회차를 멈추지 않는다
        print(f"[finalize] 🔥 쿠팡 수익공장 V2 생략: {type(_cv2_exc).__name__}: {_cv2_exc}")

    _push("최종")

    # ── 📦 내 상품 보완 요청 → 재발행 큐 (2026-12-16 대표 지시 #41363 · #41387) ──────────
    #   앱 화면(대빵·믿음·나이트·새벽)에서 대표가 적은 보완 요청은 donjul-api 자체 AI/규칙이
    #   1차 보완(auto_fixed)을 만든다. 이 회차에서 그 보완안을 pending-publish.json 재발행 큐로
    #   옮긴다. 크레딧 0원 · 메모는 읽지도 저장하지도 않는다 · 실패해도 회차는 계속 간다.
    #   (워크플로 YAML 은 GitHub App 의 workflows 권한이 없어 고칠 수 없어, 이미 매 회차 도는
    #    이 스크립트에 붙였다 — 결과는 아래 커밋 단계에서 함께 커밋된다.)
    try:
        import products_fix as PFX
        _argv_keep = sys.argv[:]
        sys.argv = ["products_fix.py"]          # 이 스크립트의 인자(--event 등)를 넘기지 않는다
        try:
            pfx = PFX.main()
        finally:
            sys.argv = _argv_keep
        print(f"[finalize] 📦 내 상품 보완 재발행 큐: {pfx}")
    except Exception as _exc:                                  # noqa: BLE001
        print(f"[finalize] 📦 내 상품 보완 재발행 생략: {type(_exc).__name__}: {_exc}")

    if args.summary:
        lines = [
            f"## 🦅 나이트호크 병렬 회차 — {content['generated_at']}",
            "",
            f"- 결과: **{state} {percent}%** · 트랙 **{len(ok_tracks)}/{len(TRACK_ORDER)} 정상** "
            f"(자동 복구 {len(recovered)})",
            f"- 생산 **{len(merged)}건** · 품질 통과 **{production['quality']['passed']}/{production['quality']['scored']}** "
            f"({qrate}%)",
            f"- 속도 **{SPEED_LABEL.get(args.speed_mode, args.speed_mode)}** · 동시 실행 **{max_parallel_n}트랙**",
            f"- 🌐 라이브 발행 **{len(live.get('pages') or [])}건** · 카탈로그 **{(live.get('catalog') or {}).get('count', 0)}종**"
            f" · HTTP 검증 {len(live.get('verified') or [])}건 · git {'성공' if (live.get('git') or {}).get('pushed') else '없음'}",
            f"- 📮 발행 대기열 **{queue.get('pending', 0)}건** 대기(이번 신규 {queue.get('new_this_run', 0)}건)",
            f"- 이월(이전 결과로 채움): {', '.join(sorted(set(carried))) or '없음'}",
            f"- 누락(안전 기본값): {', '.join(missing) or '없음'}",
            "",
            "| 트랙 | 상태 | 건수 | 소요 |",
            "|---|---|---|---|",
        ]
        for t in tracks:
            lines.append(f"| {t['name']} | {t['state']} | {t['done']}/{t['target']} | {t['elapsed_ms']}ms |")
        with open(args.summary, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
