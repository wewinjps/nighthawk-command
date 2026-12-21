#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""마음백과(@maeumbaekgwa) 책 소개 숏폼 대기열 업로더 (2026-12-16).

왜 필요한가
  data/yt-shorts-queue.json 에는 2026-12-13 에 만든 책 소개 숏폼 3편과
  2026-12-15 에 사람 말 톤으로 개조한 세네카 편이 "업로드 대기"로 쌓여 있었지만
  그 큐를 실제로 읽어서 올리는 코드가 없었다(yt_channels.py 는 채널 설정의 문안을
  매번 새로 렌더한다). 이 파일은 **이미 검증해 둔 mp4 그대로** 큐에서 하나씩 꺼내
  마음백과 채널(UCG81Uwh3Yx_fMdt6AdCYqmw, wewinjps1@gmail.com)에 올린다.

안전장치
  · data/yt-shorts-queue.json 의 publish_at 이 지난 첫 항목만 올린다(하루에 한 편씩).
  · 업로드 전 검증: 1080×1920 · h264 · aac · 15~61초 · 오디오 비무음(peak > -30dB).
  · 하루 상한·간격은 platform_rate_guard 의 youtube_maeum (1일 1편 · 최소 240분).
  · 성공 시 platform-rate-guard.json · yt-channels-publish.json · yt-shorts-queue.json 에 기록.

사용
    python3 scripts/maeum_queue.py --status
    python3 scripts/maeum_queue.py --check          # 대기 항목 있으면 exit 0, 없으면 exit 1
    python3 scripts/maeum_queue.py --dry-run
    python3 scripts/maeum_queue.py --live
    python3 scripts/maeum_queue.py --live --id mb-carnegie-1213-19
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import yt_channels as Y                 # noqa: E402 - 같은 폴더의 채널 설정·검증 도구
import platform_rate_guard as G         # noqa: E402 - 하루 상한·간격 단일 기준표

KST = timezone(timedelta(hours=9))
QUEUE = os.path.join(ROOT, "data", "yt-shorts-queue.json")
LEDGER = os.path.join(ROOT, "data", "yt-channels-publish.json")
CH_KEY = "maeum"
GUARD_KEY = "youtube_maeum"
TOKEN_ENV = "YOUTUBE_REFRESH_TOKEN_MAEUM"


def now() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                          # noqa: BLE001
        return default


def save(path, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _parse_dt(s) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=KST)
        return d.astimezone(KST)
    except Exception:                                          # noqa: BLE001
        return None


def _queue() -> dict:
    q = load(QUEUE, {})
    if not isinstance(q, dict):
        q = {}
    q.setdefault("schema", 1)
    q.setdefault("items", [])
    return q


def _is_done(it: dict) -> bool:
    return bool(it.get("url") or it.get("video_id")) or ("완료" in str(it.get("status") or ""))


def _ledger_done_ids() -> set[str]:
    """yt-channels-publish.json 에 이미 성공으로 남은 마음백과 문안 id — 큐 파일이 잠시
    커밋되지 않아도 같은 영상을 다시 올리지 않게 한다(워크플로가 이 장부를 커밋한다)."""
    d = load(LEDGER, {})
    out: set[str] = set()
    if not isinstance(d, dict):
        return out
    for it in (d.get("items") or []):
        if isinstance(it, dict) and it.get("channel") == CH_KEY and it.get("ok"):
            if it.get("script"):
                out.add(str(it.get("script")))
    return out


def pending(q: dict | None = None) -> list[dict]:
    q = q or _queue()
    done = _ledger_done_ids()
    return [it for it in (q.get("items") or [])
            if (it.get("channel") or CH_KEY) == CH_KEY and not _is_done(it)
            and str(it.get("id") or "") not in done
            and str(it.get("script_id") or "") not in done]


def video_path(it: dict) -> str:
    """큐 항목의 영상 경로 — 저장소 기준 상대경로 · 절대경로 · 옛 /workspace 경로 모두 지원."""
    v = str(it.get("video") or "").strip()
    if v:
        if os.path.isabs(v) and os.path.exists(v):
            return v
        p = os.path.join(ROOT, v.lstrip("/"))
        if os.path.exists(p):
            return p
        marker = "repos/nighthawk-command/"
        if marker in v:
            p2 = os.path.join(ROOT, v.split(marker, 1)[1])
            if os.path.exists(p2):
                return p2
    p3 = os.path.join(ROOT, "data", "maeum-queue", f"{it.get('id')}.mp4")
    return p3 if os.path.exists(p3) else (v or p3)


def verify(it: dict) -> dict:
    """업로드 전 마지막 검증 — 영상 스트림·해상도·코덱·길이·오디오 비무음."""
    path = video_path(it)
    problems: list[str] = []
    if not path or not os.path.exists(path):
        return {"ok": False, "problems": [f"영상 파일 없음({path})"], "path": path}
    p = Y.probe_video(path)
    if not p.get("ok"):
        return {"ok": False, "problems": [p.get("error") or "ffprobe 실패"], "path": path}
    if p.get("vcodec") != "h264":
        problems.append(f"영상 코덱 {p.get('vcodec')} (h264 필요)")
    if (p.get("width"), p.get("height")) != (1080, 1920):
        problems.append(f"해상도 {p.get('width')}×{p.get('height')} (1080×1920 필요)")
    if not p.get("audio"):
        problems.append("오디오 스트림 없음 — 무음 영상은 업로드 금지")
    elif p.get("acodec") not in ("aac", "mp3", "opus"):
        problems.append(f"오디오 코덱 {p.get('acodec')}")
    dur = float(p.get("duration") or 0)
    if not (Y.MIN_SECONDS <= dur <= Y.MAX_SECONDS):
        problems.append(f"길이 {dur:.2f}초 (허용 {Y.MIN_SECONDS}~{Y.MAX_SECONDS})")
    lv = Y.audio_levels(path) if p.get("audio") else {}
    if p.get("audio"):
        if not lv.get("ok"):
            problems.append("음량 측정 실패")
        else:
            if (lv.get("max_db") if lv.get("max_db") is not None else -99) <= -30:
                problems.append(f"무음에 가까움(피크 {lv.get('max_db')}dB ≤ -30dB)")
            if (lv.get("mean_db") if lv.get("mean_db") is not None else -99) <= -50:
                problems.append(f"평균 음량 너무 낮음({lv.get('mean_db')}dB)")
    return {"ok": not problems, "problems": problems, "path": path,
            "seconds": round(dur, 2), "levels": lv,
            "probe": {k: p.get(k) for k in ("vcodec", "acodec", "width", "height", "duration")}}


def _channel() -> dict:
    return (Y.channels() or {}).get(CH_KEY) or {}


def _script(ch: dict, it: dict) -> dict:
    sid = it.get("script_id") or it.get("id")
    for sc in (ch.get("scripts") or []):
        if sc.get("id") == sid:
            return sc
    return {}


def meta(ch: dict, sc: dict) -> dict:
    """설명란·태그·현지화·첫 댓글 — yt_channels._meta 와 같은 단일 규칙."""
    return Y._meta(ch, sc)


def _upload_captions(video_id: str, ch: dict, sc: dict) -> dict:
    """자막 4종(ko·en·ja·es) — 권한(youtube.force-ssl)이 없으면 실패를 기록만 하고 계속."""
    import social_publish as SP
    caps: dict = {}
    if not sc:
        return caps
    for i, code in enumerate(("ko", "en", "ja", "es")):
        try:
            srt = Y.caption_srt(ch, sc, "" if code == "ko" else code)
            if not str(srt).strip():
                caps[code] = {"ok": False, "skipped": "자막 문안 없음"}
                continue
            caps[code] = SP.youtube_caption_upload(
                video_id, srt, language=code, name=Y.LANG_NAME.get(code, code),
                is_draft=(i > 0), token_env=TOKEN_ENV)
        except Exception as exc:                                # noqa: BLE001
            caps[code] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:160]}
    return caps


def _append_ledger(entry: dict) -> None:
    d = load(LEDGER, {})
    if not isinstance(d, dict):
        d = {}
    d.setdefault("schema", 1)
    d.setdefault("items", [])
    d["items"] = (d.get("items") or []) + [entry]
    d["items"] = d["items"][-200:]
    d["updated_at"] = _iso()
    save(LEDGER, d)


def process(live: bool = False, only_id: str = "") -> dict:
    q = _queue()
    ch = _channel()
    if not ch:
        return {"ok": False, "stage": "설정", "error": "마음백과 채널 설정 없음"}
    items = pending(q)
    explicit = False
    if only_id:
        pick = [it for it in items if only_id in (it.get("id"), it.get("script_id"))]
        if pick:
            items = pick
            explicit = True
    if not items:
        return {"ok": True, "skipped": "대기 항목 없음", "queue_empty": True}
    items.sort(key=lambda it: str(it.get("publish_at") or ""))
    due = items if explicit else [it for it in items if (_parse_dt(it.get("publish_at")) or now()) <= now()]
    if not due:
        nxt = items[0]
        return {"ok": True, "stage": "예약 대기", "skipped": f"예약 시각 전 ({nxt.get('publish_at')})",
                "next_id": nxt.get("id")}
    it = due[0]
    ver = verify(it)
    if not ver.get("ok"):
        return {"ok": False, "stage": "검증", "id": it.get("id"),
                "error": "; ".join(ver.get("problems") or []), "verify": ver}
    sc = _script(ch, it)
    if not sc:
        return {"ok": False, "stage": "문안", "error": f"채널 설정에 문안 없음({it.get('id')})"}
    m = meta(ch, sc)
    if not live:
        return {"ok": True, "stage": "dry-run", "id": it.get("id"), "title": m["title"],
                "seconds": ver.get("seconds"), "tags": len(m["tags"]),
                "localizations": sorted((m.get("localizations") or {}).keys()),
                "desc_len": len(m["desc"]), "has_comment": bool(m.get("comment")),
                "verify": ver.get("problems") or "통과", "video": ver.get("path")}
    chk = G.check(GUARD_KEY, m["title"], m["desc"], source=str(it.get("id") or ""))
    if not chk.get("ok"):
        return {"ok": True, "stage": "한도", "id": it.get("id"), "skipped": chk.get("reason"),
                "guard": {k: chk.get(k) for k in ("used", "cap", "remain", "next_at")}}
    import social_publish as SP
    r = SP.youtube_upload(
        ver["path"], m["title"], m["desc"],
        privacy=(os.environ.get("YT_PRIVACY") or ch.get("privacy") or "public"),
        tags=m["tags"], token_env=TOKEN_ENV,
        localizations=m.get("localizations"),
        default_language=m.get("default_language") or "",
        default_audio_language=m.get("default_audio_language") or "",
        comment=m.get("comment") or "", contains_synthetic_media=True)
    caps: dict = {}
    if r.get("ok") and r.get("video_id"):
        caps = _upload_captions(r["video_id"], ch, sc)
    _append_ledger({
        "at": _iso(), "channel": CH_KEY, "script": it.get("id"), "title": m["title"],
        "ok": bool(r.get("ok")), "url": r.get("url") or "", "video_id": r.get("video_id") or "",
        "privacy": r.get("privacy") or "", "error": r.get("error") or r.get("skipped") or "",
        "seconds": ver.get("seconds"), "verify": {"ok": True, "duration": ver.get("seconds"),
                                                  "levels": ver.get("levels")},
        "tags": m["tags"], "hashtags": m["hashtags"],
        "localizations": sorted((m.get("localizations") or {}).keys()),
        "default_language": m.get("default_language"), "captions": caps,
        "desc_len": len(m["desc"]), "source": "maeum_queue",
    })
    if not r.get("ok"):
        return {"ok": False, "stage": "업로드", "id": it.get("id"),
                "error": r.get("error") or r.get("skipped"), "verify": ver}
    try:
        G.record(GUARD_KEY, str(it.get("id") or ""), m["title"], m["desc"],
                 url=r.get("url") or "", source=str(it.get("id") or ""))
    except Exception as exc:                                    # noqa: BLE001 - 장부 실패가 업로드를 되돌리지 않는다
        print(f"[maeum_queue] guard record 실패: {type(exc).__name__}: {exc}", file=sys.stderr)
    # 2026-12-21(#57009): 한 번 만든 영상을 전 채널로 — 마음백과 숏폼을 옴니버스 대기열에 넘긴다.
    #   (yt-channels.yml 커밋 단계가 reels/omni-*.mp4·대기열을 함께 올려 다음 옴니버스 회차가 인스타 릴스·틱톡/X 큐로 분배)
    try:
        import sns_omnibus as OMNI
        OMNI.register_from_video(
            ver.get("path") or "", title=m["title"], caption=m["title"],
            hashtags=m.get("hashtags") or [], theme="books", brand="maeum", aspect="9:16",
            source="maeum_queue", source_id=f"mq:{it.get('id')}:{r.get('video_id')}",
            done={"youtube": {"ok": True, "url": r.get("url") or "", "video_id": r.get("video_id") or ""}},
            keyword=str(sc.get("title") or m["title"]), language="ko",
            localizations=m.get("localizations") or None)
    except Exception as exc:                                    # noqa: BLE001 - 옴니버스 등록 실패가 업로드를 되돌리지 않는다
        print(f"[maeum_queue] 옴니버스 등록 실패(계속): {type(exc).__name__}: {exc}", file=sys.stderr)
    it["status"] = "업로드 완료"
    it["url"] = r.get("url") or ""
    it["video_id"] = r.get("video_id") or ""
    it["uploaded_at"] = _iso()
    it["privacy"] = r.get("privacy") or ""
    it["title_used"] = m["title"]
    it["blocked"] = ""
    q["updated_at"] = _iso()
    save(QUEUE, q)
    return {"ok": True, "stage": "업로드 완료", "id": it.get("id"), "url": r.get("url"),
            "video_id": r.get("video_id"), "privacy": r.get("privacy"),
            "seconds": ver.get("seconds"), "title": m["title"],
            "comment": r.get("comment"), "captions": caps,
            "verify": {"ok": True, "duration": ver.get("seconds"), "levels": ver.get("levels")}}


def status_doc() -> dict:
    q = _queue()
    rows = []
    for it in q.get("items") or []:
        rows.append({"id": it.get("id"), "publish_at": it.get("publish_at"),
                     "status": it.get("status"), "done": _is_done(it),
                     "url": it.get("url") or "", "video": video_path(it),
                     "video_ok": os.path.exists(video_path(it))})
    rows.sort(key=lambda r: str(r.get("publish_at") or ""))
    pend = pending(q)
    return {"ok": True, "updated_at": q.get("updated_at"), "pending": len(pend),
            "due": sum(1 for it in pend if (_parse_dt(it.get("publish_at")) or now()) <= now()),
            "items": rows}


def main() -> int:
    ap = argparse.ArgumentParser(description="마음백과 책 소개 숏폼 대기열 업로더")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--check", action="store_true", help="대기 항목 있으면 exit 0, 없으면 exit 1")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--id", default="", help="큐 항목 id (비우면 예약 시각이 지난 첫 항목)")
    a = ap.parse_args()
    if a.status:
        print(json.dumps(status_doc(), ensure_ascii=False, indent=1))
        return 0
    if a.check:
        p = pending()
        print(json.dumps({"pending": len(p), "next": (sorted(p, key=lambda x: str(x.get("publish_at") or ""))[0].get("id") if p else "")}, ensure_ascii=False))
        return 0 if p else 1
    if not (a.dry_run or a.live):
        print("--status · --check · --dry-run · --live 중 하나를 쓰세요")
        return 0
    res = process(live=a.live, only_id=a.id)
    print(json.dumps(res, ensure_ascii=False, indent=1)[:3500])
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
