#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""페이스북 페이지 · 스레드(Threads) 무인 발행 레인 — 공식 API 만.

왜 필요한가 (2026-12-13 대표 지시)
  "틱톡·페이스북·스레드 및 각종 커뮤니티에 쿠팡파트너스·아마존·TOP50 업무 자동 진행"
  인스타·유튜브는 `scripts/social_dispatch.py` 가 이미 실제 발행한다. 이 파일은 같은 대기열
  카드를 **페이스북 페이지(머니아카이브랩)** 와 **스레드**로 내보내는 두 번째 레인이다.

무엇을 하나(채널 1건씩)
  ① 대기열(`data/pending-publish.json`)의 공개 문안이 완성된 카드 중 아직 이 채널에 안 올린 것 1건
  ② 금지 문구(피클·AI비서·친추/추천코드) · 보안 게이트(개인정보·실명) · TOP50 · 채널별 하루 상한 통과
  ③ 카드 이미지를 만들어 공개 URL 확보(`social_dispatch.publish_asset` 재사용)
  ④ Facebook Graph `/page/feed`(또는 `/photos`) · Threads `/threads` + `/threads_publish`
  ⑤ 결과는 `data/social-crosspost.json` 장부 + `data/platform-rate-guard.json` 에 남긴다.

원칙
  · 공식 API 만. 로그인·매크로·세션 복제 없음. 키는 Secrets·vault 에만.
  · 0원. 하루 상한은 `platform_rate_guard`(facebook 4 · threads 4, 최소 60분 간격).
  · `data/social-upload-pause.json` 이 있으면 **아무 것도 올리지 않는다**(대표 승인 전 정지).
  · 로컬 실행에서는 절대 게시하지 않는다(GitHub Actions 안에서만).

사용
    python3 scripts/social_crosspost.py --status
    python3 scripts/social_crosspost.py --dry-run
    python3 scripts/social_crosspost.py --live          # Actions 안에서만 실제 게시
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
sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
QUEUE = os.path.join(ROOT, "data", "pending-publish.json")
LEDGER = os.path.join(ROOT, "data", "social-crosspost.json")
PAUSE = os.path.join(ROOT, "data", "social-upload-pause.json")
DEALS = "https://wewinjps.github.io/nighthawk-command/deals.html"
LITTLY = "https://litt.ly/moneyarchivelab"
# 2026-12-13 대표 지시: 인스타 @hamster.711739 · 페이스북 머니아카이브랩은 **쿠팡·동종 제휴(직구/K-상품) 전용**.
AFFILIATE_ONLY_CHANNELS = ("facebook", "instagram")
AFFILIATE_CATS = ("coupang", "affiliate")


def _aff_link(item: dict) -> str:
    """카드 안에서 실제로 눌리는 첫 링크(제휴 상품 링크 → 허브 순)."""
    for t in [item.get("link"), item.get("url"), " ".join(str(c.get("url") or "") for c in (item.get("cta") or []) if isinstance(c, dict)), item.get("body")]:
        for m in re.finditer(r"https?://[^\s)\]\"'<>]+", str(t or "")):
            u = m.group(0).rstrip(".,;")
            if "partners.coupang.com" in u:
                continue
            return u
    return LITTLY


def _comment_link(item: dict) -> str:
    """댓글창에 그대로 붙는 문장 — 링크가 댓글에서 바로 눌린다."""
    u = _aff_link(item)
    return ("🔗 구입·자세히 보기: " + u + "\n가격·배송은 상품 페이지 기준입니다.\n"
            "이 글은 제휴(쿠팡파트너스·동종 제휴) 링크를 포함하며, 구매 시 일정 수수료를 받을 수 있습니다.")

CHANNELS = ("facebook", "threads", "instagram")
CONFIG = os.path.join(ROOT, "data", "youtube-channels.json")
# 대기열에 공개 문안이 완성된 카드가 하나도 없을 때 올릴 '컨셉 카드' — 유튜브 4채널과 같은 문안·렌더·검증을 쓴다.
CONCEPT_CHANNELS = ("haebom_studio", "maeum", "elysian", "happytree_music")


def now() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                     # noqa: BLE001
        return default


def save(path, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _ledger() -> dict:
    d = load(LEDGER, {})
    if not isinstance(d, dict):
        d = {}
    d.setdefault("schema", 1)
    d.setdefault("items", [])
    return d


# ── 후보 고르기 ─────────────────────────────────────────────────────────────
def _posted(channel: str, ledger: dict) -> set[str]:
    return {str(i.get("source") or "") for i in ledger.get("items") or []
            if i.get("ok") and i.get("channel") == channel}


def candidates(channel: str, ledger: dict) -> list[dict]:
    """공개 문안이 완성된 대기 카드 — 인스타·유튜브 플랫폼 카드를 페북·스레드용으로 응용한다."""
    import social_dispatch as SD
    import security_gate as SG
    import content_policy as CP
    done = _posted(channel, ledger)
    out = []
    for it in (load(QUEUE, {}) or {}).get("items") or []:
        if not isinstance(it, dict) or it.get("status") != "대기":
            continue
        key = str(it.get("id") or "")
        if not key or key in done:
            continue
        text = f"{it.get('title', '')}\n{it.get('body', '')}"
        if len(text) < 200:
            continue
        # 공개 문안 완성 + 금지 문구 + 보안 게이트
        ok, _why = SD._public_ready(it)
        if not ok:
            continue
        ok, _why = CP.promo_block(text)
        if not ok:
            continue
        if not SG.scan(text)["ok"]:
            continue
        try:
            import top50 as T50
            allowed, _why = T50.allowed(text)
            if not allowed:
                continue
        except Exception:                                 # noqa: BLE001
            pass
        out.append(it)
    out.sort(key=lambda x: (0 if x.get("urgent") else 1, int(x.get("priority") or 9),
                            str(x.get("created_at") or "")))
    return out


# ── 문안 ────────────────────────────────────────────────────────────────────
def _base(item: dict) -> tuple[str, str]:
    """(제목, 본문 캡션 원문). 글로벌 캡션 조립은 global_social 한 곳에서만 한다(이중 포장 금지)."""
    import social_dispatch as SD
    body = str(item.get("body") or "")
    m = re.search(r"본문\(캡션/설명\):\s*\n\"(.+?)\"\s*\n", body, re.S)
    caption = m.group(1).strip() if m else ""
    if not caption:
        caption = " ".join(x for x in SD._hook(item) if x) or SD._clean_title(item.get("title") or "")
    return SD._clean_title(item.get("title") or ""), caption


def caption_for(channel: str, item: dict, card_url: str = "") -> str:
    """채널별 글로벌 캡션 — 2줄 훅 + 핵심 요약 + 영문 한 줄 + 글로벌 해시태그."""
    import global_social as GS
    import social_dispatch as SD
    title, body = _base(item)
    extra = []
    m = re.search(r"해시태그:\s*(.+)", str(item.get("body") or ""))
    if m:
        extra = [t for t in re.split(r"[\s,]+", m.group(1)) if t.startswith("#")]
    return GS.caption(channel, title=title, body=body, link=DEALS, extra_tags=extra)


# ── 컨셉 카드(대기열이 비었을 때) ──────────────────────────────────────
def _concept_cards() -> list[tuple[str, dict, dict]]:
    cfg = load(CONFIG, {}) or {}
    out = []
    for key in CONCEPT_CHANNELS:
        ch = (cfg.get("channels") or {}).get(key)
        if not ch:
            continue
        for sc in ch.get("scripts") or []:
            out.append((key, ch, sc))
    return out


def _next_concept(channel: str, ledger: dict) -> tuple[str, dict, dict] | None:
    """다음 컨셉 카드 — 이미 올린 것과 '최근 24시간 안에 이 채널에서 검수 탈락한 것'은 건너뛴다.

    2026-12-16: hb-03 이 현실성 게이트(title_body_mismatch)에서 매 회차 반복 실패해
    그 뒤의 hb-04… 카드가 영원히 차례를 못 받았다(인스타 하루 상한 3건 중 2건에서 멈춤).
    고친 카드(hb-03 캡션)는 이제 통과하지만, 앞으로 어떤 카드가 검수에서 막혀도
    같은 카드만 무한 재시도하지 않고 다음 카드로 넘어가게 한다. 남은 카드가 없을 때만 재시도한다.
    """
    done = {str(i.get("concept") or "") for i in ledger.get("items") or []
            if i.get("ok") and i.get("channel") == channel}
    cutoff = now() - timedelta(hours=24)
    recent_fail: set[str] = set()
    for i in ledger.get("items") or []:
        if i.get("channel") != channel or i.get("ok"):
            continue
        cid = str(i.get("concept") or "")
        if not cid:
            continue
        try:
            at = datetime.fromisoformat(str(i.get("at") or ""))
            if at.tzinfo is None:
                at = at.replace(tzinfo=KST)
        except Exception:                                 # noqa: BLE001
            continue
        if at >= cutoff:
            recent_fail.add(cid)
    # 오늘 이미 '어느 채널이든' 성공한 컨셉은 같은 문구 중복 가드에 걸려 다른 채널로도 못 나간다.
    #   (2026-12-16: 페이스북이 인스타에 오늘 올린 hb-02 를 골라 same-wording 으로 막혔다)
    today_s = now().strftime("%Y-%m-%d")
    used_today: set[str] = set()
    for i in ledger.get("items") or []:
        if not i.get("ok"):
            continue
        cid = str(i.get("concept") or "")
        if not cid:
            continue
        try:
            at = datetime.fromisoformat(str(i.get("at") or ""))
            if at.tzinfo is None:
                at = at.replace(tzinfo=KST)
            if at.astimezone(KST).strftime("%Y-%m-%d") == today_s:
                used_today.add(cid)
        except Exception:                                 # noqa: BLE001
            pass
    cards = _concept_cards()
    for key, ch, sc in cards:
        cid = f"{key}:{sc.get('id')}"
        if cid not in done and cid not in recent_fail and cid not in used_today:
            return key, ch, sc
    for key, ch, sc in cards:
        cid = f"{key}:{sc.get('id')}"
        if cid not in done and cid not in recent_fail:
            return key, ch, sc
    # 오늘 실패한 카드밖에 없으면 그 카드로 한 번 더 시도(검수 문구를 고쳤을 수 있다).
    for key, ch, sc in cards:
        if f"{key}:{sc.get('id')}" not in done:
            return key, ch, sc
    return cards[0] if cards else None


def publish_concept(channel: str, key: str, ch: dict, script: dict, dry: bool = False) -> dict:
    """컨셉 문안을 1장 카드(1080×1350)로 만들어 게시 — 유튜브와 같은 폰트·픽셀 검증을 통과해야 한다."""
    import yt_channels as YT
    import social_publish as SP
    import social_dispatch as SD
    ok, why = YT.copy_gate(key, ch, script)
    if not ok:
        return {"ok": False, "error": why}
    slug = re.sub(r"[^a-z0-9\-]+", "-", f"{key}-{script.get('id')}".lower())[:50]
    path = os.path.join(ROOT, "assets", "social", f"cc-{slug}.jpg")
    bg = os.path.join(ROOT, "data", "_outbox", "crosspost", f"cc-{slug}-bg.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    os.makedirs(os.path.dirname(bg), exist_ok=True)
    slides = script.get("slides") or []
    if not slides:
        return {"ok": False, "error": "장면 없음"}
    YT.render_slide(ch, slides[0], path.replace(".jpg", ".png"), with_text=True, size=(1080, 1350))
    YT.render_slide(ch, slides[0], bg, with_text=False, size=(1080, 1350))
    from PIL import Image
    png = path.replace(".jpg", ".png")
    ratio = YT.ink_ratio(png, bg)
    if ratio < YT.MIN_SLIDE_INK:
        return {"ok": False, "error": f"글자 픽셀 부족({ratio:.3%}) — 빈 카드 차단"}
    Image.open(png).convert("RGB").save(path, "JPEG", quality=92, optimize=True)
    rel = f"assets/social/{os.path.basename(path)}"
    caption = script.get("caption") or ""
    import global_social as GS
    extra = [t for t in (ch.get("hashtags") or [])]
    caption = GS.caption(channel, title=str(script.get("title") or ""), body=caption,
                         link=DEALS, extra_tags=extra)
    tail = ""
    if dry:
        return {"ok": True, "dry": True, "asset": rel, "ink": round(ratio, 4),
                "caption": (caption + tail)[:200]}
    pub = SD.publish_asset(rel)
    if not pub.get("ok"):
        return {"ok": False, "error": pub.get("error"), "asset": rel}
    if channel == "facebook":
        # 2026-12-16: 페이스북은 제휴 후보가 있으면 그 카드를 먼저 올린다(_lane_candidates).
        #   제휴 후보가 0건이어도 키(pages_manage_posts)는 살아 있으므로,
        #   인스타·유튜브와 같은 검수를 통과한 컨셉 카드로 0원 발행을 연다(대표 지시 #42005).
        res = SP.facebook_publish((caption + tail)[:5000], link=DEALS, image=pub["url"],
                                  comment="🔗 자세히 보기: " + DEALS + "\n이 글은 제휴 링크를 포함할 수 있습니다.")
    elif channel == "threads":
        res = SP.threads_publish((caption + tail)[:500], image=pub["url"], reply="🔗 " + DEALS)
    else:
        res = SP.instagram_publish(pub["url"], (caption + tail)[:2180],
                                   comment="🔗 구입·자세히 보기: " + DEALS + "\n" + "이 글은 제휴 링크를 포함합니다.")
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or res.get("skipped"), "asset": pub["url"]}
    url = res.get("url") or res.get("permalink") or ""
    return {"ok": True, "url": url, "asset": pub["url"], "concept": f"{key}:{script.get('id')}",
            "ink": round(ratio, 4)}


# ── 채널 발행 ───────────────────────────────────────────────────────────────
def publish_facebook(item: dict, dry: bool = False) -> dict:
    import social_dispatch as SD
    import social_publish as SP
    plan = SD._plan_for(item)
    slug = re.sub(r"[^a-z0-9\-]+", "-", str(item.get("id") or "card").lower())[:50] or "card"
    path = os.path.join(ROOT, "assets", "social", f"fb-{slug}.jpg")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    SD.draw_card(plan, item, path)
    rel = f"assets/social/{os.path.basename(path)}"
    if dry:
        return {"ok": True, "dry": True, "asset": rel, "caption": caption_for("facebook", item)[:200]}
    pub = SD.publish_asset(rel)
    if not pub.get("ok"):
        return {"ok": False, "error": pub.get("error"), "asset": rel}
    res = SP.facebook_publish(caption_for("facebook", item), link=_aff_link(item), image=pub["url"],
                              comment=_comment_link(item))
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or res.get("skipped"), "asset": pub["url"]}
    return {"ok": True, "url": res.get("url"), "post_id": res.get("post_id"), "asset": pub["url"]}


def publish_threads(item: dict, dry: bool = False) -> dict:
    import social_dispatch as SD
    import social_publish as SP
    plan = SD._plan_for(item)
    slug = re.sub(r"[^a-z0-9\-]+", "-", str(item.get("id") or "card").lower())[:50] or "card"
    path = os.path.join(ROOT, "assets", "social", f"th-{slug}.jpg")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    SD.draw_card(plan, item, path)
    rel = f"assets/social/{os.path.basename(path)}"
    if dry:
        return {"ok": True, "dry": True, "asset": rel, "caption": caption_for("threads", item)[:200]}
    pub = SD.publish_asset(rel)
    if not pub.get("ok"):
        return {"ok": False, "error": pub.get("error"), "asset": rel}
    res = SP.threads_publish(caption_for("threads", item), image=pub["url"],
                             reply="🔗 " + _aff_link(item))
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or res.get("skipped"), "asset": pub["url"]}
    return {"ok": True, "url": res.get("url"), "media_id": res.get("media_id"), "asset": pub["url"]}


def _key_ready(channel: str) -> tuple[bool, str]:
    import social_publish as SP
    if channel == "facebook":
        p = SP.facebook_probe()
    elif channel == "instagram":
        p = SP.instagram_probe()
    else:
        p = SP.threads_probe()
    if p.get("ready"):
        return True, ""
    return False, str(p.get("error") or p.get("hint") or "키·권한 없음")


def _lane_candidates(channel: str, ledger: dict) -> list[dict]:
    """인스타는 대기열 레인(social_dispatch)과 같은 카드를 두 번 올리지 않도록 컨셉 카드만 쓴다.

    페이스북·인스타는 쿠팡·동종 제휴 카드를 먼저 올린다 — 다만 2026-12-16부터 페이스북은
    제휴 후보가 없으면 검수 통과한 컨셉 카드로 발행을 이어 간다(0원 채널 완전 개방).
    """
    if channel == "instagram":
        return []
    items = candidates(channel, ledger)
    if channel in AFFILIATE_ONLY_CHANNELS:
        items = [it for it in items
                 if str(it.get("category") or "") in AFFILIATE_CATS
                 or re.search(r"쿠팡|제휴|직구|K-상품", str(it.get("platform") or "") + str(it.get("track") or "") + str(it.get("title") or ""))]
    return items


def status() -> dict:
    out = {"schema": 1, "updated_at": _iso(), "paused": os.path.exists(PAUSE), "channels": {}}
    for ch in CHANNELS:
        ready, why = _key_ready(ch)
        out["channels"][ch] = {"ready": ready, "why": why,
                               "queue_candidates": len(_lane_candidates(ch, _ledger()))}
    out["pause_note"] = (load(PAUSE, {}) or {}).get("note") if out["paused"] else ""
    return out


def run(only: tuple[str, ...] = CHANNELS, dry: bool = False, live: bool = False,
        max_items: int = 1) -> dict:
    out = {"ok": True, "at": _iso(), "sent": [], "skipped": [], "dry": dry}
    if dry:
        for ch in only:
            items = _lane_candidates(ch, _ledger())
            if not items:
                nxt = _next_concept(ch, _ledger())
                if not nxt:
                    out["skipped"].append({"channel": ch, "why": "후보 없음(공개 문안 완성 카드 없음)"})
                    continue
                res = publish_concept(ch, *nxt, dry=True)
                out["sent"].append({"channel": ch, "concept": nxt[2].get("id"), "dry": True, **res})
                continue
            res = (publish_facebook if ch == "facebook" else publish_threads)(items[0], dry=True)
            out["sent"].append({"channel": ch, "id": items[0].get("id"), "dry": True, **res})
        return out
    if not live or os.environ.get("GITHUB_ACTIONS") != "true":
        out["skipped"].append({"channel": "all",
                               "why": "러너 밖 — 실제 게시 안 함(GitHub Actions 에서만)"})
        return out
    if os.path.exists(PAUSE):
        why = (load(PAUSE, {}) or {}).get("note") or "업로드 일시중지(data/social-upload-pause.json)"
        out["skipped"].append({"channel": "all", "why": why})
        print(f"[xpost] ⏸ 일시중지 — {why}")
        return out
    import platform_rate_guard as G
    ledger = _ledger()
    for ch in only:
        ready, why = _key_ready(ch)
        if not ready:
            out["skipped"].append({"channel": ch, "why": why})
            print(f"[xpost] {ch} 대기 — {why}")
            continue
        made = 0
        for item in _lane_candidates(ch, ledger)[:6]:
            if made >= max_items:
                break
            chk = G.check(ch, item.get("title") or "", item.get("body") or "",
                          source=item.get("source") or "", lane="crosspost")
            if not chk.get("ok"):
                out["skipped"].append({"channel": ch, "id": item.get("id"), "why": chk.get("reason")})
                print(f"[xpost] 건너뜀({ch}) {chk.get('reason')}")
                continue
            try:
                res = (publish_facebook if ch == "facebook" else publish_threads)(item)
            except Exception as exc:                      # noqa: BLE001 - 한 채널 실패가 회차를 멈추지 않는다
                res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:220]}
            rec = {"at": _iso(), "channel": ch, "id": item.get("id"), "source": item.get("source"),
                   "title": item.get("title"), "ok": bool(res.get("ok")),
                   # 2026-12-15: skipped 사유(예: 페이스북은 컨셉 카드 미게시)를 error 로 남기지 않아
                   #   기록이 '실패·이유 없음'으로만 보였다. 사유를 반드시 남긴다.
                   "url": res.get("url") or "", "error": res.get("error") or res.get("skipped") or ""}
            ledger["items"] = (ledger.get("items") or []) + [rec]
            if res.get("ok"):
                out["sent"].append(rec)
                made += 1
                try:
                    G.record(ch, item.get("id") or "", item.get("title") or "",
                             item.get("body") or "", url=res.get("url") or "", lane="crosspost")
                except Exception:                         # noqa: BLE001
                    pass
                print(f"[xpost] ✅ {ch} 실제 게시 · {res.get('url')}")
            else:
                out["skipped"].append({"channel": ch, "id": item.get("id"), "why": res.get("error")})
                print(f"[xpost] 실패 {ch} · {res.get('error')}")
        if made < max_items:
            # 대기열 카드가 없거나 막혔으면 컨셉 카드로 한 건 — 같은 검증(폰트·픽셀·금지 문구)을 그대로 통과해야 한다.
            nxt = _next_concept(ch, ledger)
            if nxt:
                chk = G.check(ch, nxt[2].get("title") or "", nxt[2].get("caption") or "",
                              source=f"{nxt[0]}:{nxt[2].get('id')}", lane="crosspost")
                if not chk.get("ok"):
                    out["skipped"].append({"channel": ch, "concept": nxt[2].get("id"),
                                           "why": chk.get("reason")})
                else:
                    try:
                        res = publish_concept(ch, *nxt)
                    except Exception as exc:              # noqa: BLE001
                        res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:220]}
                    rec = {"at": _iso(), "channel": ch, "concept": res.get("concept") or
                           f"{nxt[0]}:{nxt[2].get('id')}", "title": nxt[2].get("title"),
                           "ok": bool(res.get("ok")), "url": res.get("url") or "",
                           "error": res.get("error") or res.get("skipped") or ""}
                    ledger["items"] = (ledger.get("items") or []) + [rec]
                    if res.get("ok"):
                        out["sent"].append(rec)
                        try:
                            G.record(ch, f"{nxt[0]}:{nxt[2].get('id')}", nxt[2].get("title") or "",
                                     nxt[2].get("caption") or "", url=res.get("url") or "", lane="crosspost")
                        except Exception:                 # noqa: BLE001
                            pass
                        print(f"[xpost] ✅ {ch} 컨셉 카드 게시 · {res.get('url')}")
                    else:
                        out["skipped"].append({"channel": ch, "concept": nxt[2].get("id"),
                                               "why": res.get("error")})
                        print(f"[xpost] 컨셉 카드 미게시 {ch} · {res.get('error') or res.get('skipped')}")
        save(LEDGER, ledger)
    ledger["items"] = (ledger.get("items") or [])[-300:]
    ledger["updated_at"] = _iso()
    save(LEDGER, ledger)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="페이스북·스레드 무인 발행 레인")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--only", default="facebook,threads,instagram")
    ap.add_argument("--max", type=int, default=1)
    a = ap.parse_args()
    only = tuple(x.strip() for x in a.only.split(",") if x.strip())
    if a.status:
        print(json.dumps(status(), ensure_ascii=False, indent=1)[:3000])
        return 0
    if not (a.dry_run or a.live):
        print("--status · --dry-run · --live 중 하나를 쓰세요")
        return 0
    res = run(only=only, dry=a.dry_run, live=a.live, max_items=max(1, a.max))
    print(json.dumps({k: res[k] for k in ("ok", "sent", "skipped")}, ensure_ascii=False, indent=1)[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
