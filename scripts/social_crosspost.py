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
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

KST = timezone(timedelta(hours=9))
QUEUE = os.path.join(ROOT, "data", "pending-publish.json")
LEDGER = os.path.join(ROOT, "data", "social-crosspost.json")
PAUSE = os.path.join(ROOT, "data", "social-upload-pause.json")
# 2026-12-27 중복 게시 수리 — 시도 기록 저널·idempotency 잠금·최근 N일 중복 차단
JOURNAL = os.path.join(ROOT, "data", "social-crosspost-journal.json")
LOCK_DIR = os.path.join(ROOT, "data", "_xpost-locks")
LOCK_TTL_MIN = 45
DUP_DAYS = 7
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


# ── 중복 게시 차단 (idempotency) ─────────────────────────────────────────────
# 왜 (2026-12-27 실제 사고)
#   workflow_dispatch 로 뜬 회차는 github.sha 가 10분 전 값이라 actions/checkout 이 **낡은 장부**를
#   받아 왔다. 앞 회차가 방금 올린 카드(예: happytree_music:ht-06/07/08, maeum:mb-nvc-1214-43)가
#   장부에 없으니 같은 카드를 6~8분 간격으로 두 번 올렸고, 게시 중 이미지 푸시가 origin/main 을
#   합쳐 온 뒤 낡은 메모리 장부를 다시 저장하면서 앞 회차 기록까지 지워졌다.
#   → 게시 직전 최신 장부 재확인 · 정규화 콘텐츠 해시/카드 id 기준 최근 7일 중복 차단 ·
#     시도 기록을 게시 전에 먼저 저장(성공/실패 즉시 갱신) · 카드별 잠금 파일.

def _parse_at(s) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(s or ""))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return dt
    except Exception:                                     # noqa: BLE001
        return None


def _content_key(title: str, body: str = "") -> str:
    """정규화 콘텐츠 해시 — 띄어쓰기·문장부호·URL·해시태그·이모지를 걷어낸 글자만으로 같은 글을 판정."""
    t = f"{title or ''} {body or ''}"
    t = re.sub(r"https?://\S+", " ", t)
    t = re.sub(r"#[0-9A-Za-z가-힣_]+", " ", t)
    t = re.sub(r"[^0-9A-Za-z가-힣]+", "", t).lower()
    return hashlib.sha1(t[:800].encode("utf-8")).hexdigest()[:16] if t else ""


def _script_tokens(ident: str) -> set[str]:
    """'happytree_music:ht-07' · 'omni-ytc-happytree-music-ht-07-oog5sdabe' 에서 카드 id(ht-07 등)를 뽑는다."""
    s = str(ident or "").lower()
    toks: set[str] = set()
    if not s:
        return toks
    if ":" in s:
        tail = s.split(":")[-1]
        if len(tail) >= 4:
            toks.add(tail)
    for m in re.finditer(r"(?:^|[:\-])((?:ht|hb|ely)-\d+|mb-(?:[a-z0-9]+-)*\d+(?:-\d+)*)(?=[:\-]|$)", s):
        toks.add(m.group(1))
    return toks


def _dup_keys(rec: dict) -> set[str]:
    """장부 한 줄에서 '같은 카드/같은 글' 판정 키 집합."""
    ks: set[str] = set()
    ident = str(rec.get("concept") or rec.get("id") or "") if isinstance(rec, dict) else ""
    if ident:
        ks.add("id:" + ident.lower())
        for tok in _script_tokens(ident):
            ks.add("sid:" + tok)
    if isinstance(rec, dict):
        if rec.get("ck"):
            ks.add("ck:" + str(rec["ck"]))
        if rec.get("title"):
            c = _content_key(str(rec.get("title")))
            if c:
                ks.add("tt:" + c)
    return ks


def _keys_for_item(item: dict) -> set[str]:
    ks: set[str] = set()
    iid = str(item.get("id") or "")
    if iid:
        ks.add("id:" + iid.lower())
    try:
        title, body = _base(item)
        ck = _content_key(title, body)
    except Exception:                                     # noqa: BLE001
        ck = ""
        title = str(item.get("title") or "")
    if ck:
        ks.add("ck:" + ck)
    tt = _content_key(title)
    if tt:
        ks.add("tt:" + tt)
    return ks


def _keys_for_concept(key: str, ch: dict, script: dict) -> set[str]:
    sid = str(script.get("id") or "")
    ks: set[str] = set()
    if sid:
        ks.add("id:" + f"{key}:{sid}".lower())
        ks.add("sid:" + sid.lower())
    ck = _content_key(str(script.get("title") or ""), str(script.get("caption") or ""))
    if ck:
        ks.add("ck:" + ck)
    tt = _content_key(str(script.get("title") or ""))
    if tt:
        ks.add("tt:" + tt)
    return ks


def _is_posted(rec: dict) -> bool:
    """이미 올라갔거나(ok) 게시 중인(state=posting) 기록 — 둘 다 중복으로 본다."""
    return bool(rec.get("ok")) or str(rec.get("state") or "") in ("posting", "posted")


def recent_duplicate(channel: str, ledger: dict, keys: set[str],
                     days: int = DUP_DAYS) -> dict | None:
    """최근 N일 안에 이 채널에 이미 올라간(또는 게시 중인) 같은 카드 — 있으면 그 기록."""
    if not keys:
        return None
    cutoff = now() - timedelta(days=days)
    for i in ledger.get("items") or []:
        if not isinstance(i, dict) or i.get("channel") != channel or not _is_posted(i):
            continue
        at = _parse_at(i.get("at"))
        if at is not None and at < cutoff:
            continue
        if _dup_keys(i) & keys:
            return i
    return None


def _lock_acquire(channel: str, key: str) -> tuple[bool, str]:
    """게시 직전 idempotency 잠금 — 같은 채널·같은 카드는 한 번에 하나만 게시한다."""
    os.makedirs(LOCK_DIR, exist_ok=True)
    safe = re.sub(r"[^a-z0-9.\-]+", "-", str(key).lower())[:70].strip("-") or "card"
    path = os.path.join(LOCK_DIR, f"{channel}-{safe}.lock")
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"channel": channel, "key": key, "at": _iso(), "pid": os.getpid()}, f)
            return True, path
        except FileExistsError:
            try:
                stale = now().timestamp() - os.path.getmtime(path) > LOCK_TTL_MIN * 60
            except OSError:
                stale = True
            if stale:                                    # 깨진(오래된) 잠금은 회수한다
                try:
                    os.remove(path)
                except OSError:
                    pass
                continue
            return False, path
        except OSError:
            break
    return False, path


def _lock_release(path: str) -> None:
    if path:
        try:
            os.remove(path)
        except OSError:
            pass


def _journal_add(rec: dict) -> None:
    """시도/결과 기록을 저널에도 남긴다 — 커밋 단계가 최신 main 위에 다시 합칠 때 쓴다(--reconcile-journal)."""
    j = load(JOURNAL, {"schema": 1, "records": []})
    if not isinstance(j, dict):
        j = {"schema": 1, "records": []}
    j["schema"] = 1
    j["records"] = ((j.get("records") or []) + [dict(rec)])[-40:]
    j["updated_at"] = _iso()
    save(JOURNAL, j)


def _begin(rec: dict) -> dict:
    """게시 **직전** 시도 기록을 장부에 먼저 저장한다(크래시·타임아웃으로 기록을 잃지 않게)."""
    ledger = _ledger()
    ledger.setdefault("items", []).append(rec)
    ledger["items"] = ledger["items"][-300:]
    ledger["updated_at"] = _iso()
    save(LEDGER, ledger)
    _journal_add(rec)
    return rec


def _finish(rec: dict, res: dict) -> dict:
    """게시 성공/실패를 **즉시** 장부에 반영한다.

    게시 중 `publish_asset` 이 origin/main 을 합쳐 와 디스크 장부가 새로워졌을 수 있으므로
    디스크 장부를 다시 읽어 같은 시도 기록을 찾아 갱신한다(없으면 새로 넣는다 — 덮어쓰기 0).
    """
    ledger = _ledger()
    target = None
    for i in ledger.get("items") or []:
        if (isinstance(i, dict) and i.get("at") == rec.get("at") and i.get("channel") == rec.get("channel")
                and str(i.get("concept") or i.get("id") or "") == str(rec.get("concept") or rec.get("id") or "")):
            target = i
            break
    if target is None:
        target = dict(rec)
        ledger.setdefault("items", []).append(target)
    target["ok"] = bool(res.get("ok"))
    target["state"] = "posted" if res.get("ok") else "failed"
    target["url"] = res.get("url") or ""
    target["error"] = res.get("error") or res.get("skipped") or ""
    ledger["items"] = (ledger.get("items") or [])[-300:]
    ledger["updated_at"] = _iso()
    save(LEDGER, ledger)
    rec.update(target)
    _journal_add(target)
    return rec


def reconcile_journal() -> dict:
    """방금 남긴 기록(저널)을 지금 디스크의 장부(최신 main)에 다시 합친다 — JSON 충돌·덮어쓰기 0.

    커밋 단계에서 `git reset --hard origin/main` 뒤에 부른다.
    """
    import platform_rate_guard as G
    j = load(JOURNAL, {"records": []})
    recs = [r for r in ((j or {}).get("records") or []) if isinstance(r, dict)]
    ledger = _ledger()
    have = {(str(i.get("at") or ""), i.get("channel"), str(i.get("concept") or i.get("id") or ""))
            for i in ledger.get("items") or [] if isinstance(i, dict)}
    added = 0
    for r in recs:
        k = (str(r.get("at") or ""), r.get("channel"), str(r.get("concept") or r.get("id") or ""))
        if k in have or str(r.get("state") or "") == "posting":
            continue
        ledger.setdefault("items", []).append(r)
        have.add(k)
        added += 1
    ledger["items"] = (ledger.get("items") or [])[-300:]
    ledger["updated_at"] = _iso()
    save(LEDGER, ledger)
    guard_added = 0
    for r in recs:
        if not r.get("ok"):
            continue
        try:
            G.record(r.get("channel"), str(r.get("concept") or r.get("id") or ""), r.get("title") or "",
                     r.get("text") or "", url=r.get("url") or "", lane="crosspost")
            guard_added += 1
        except Exception:                                 # noqa: BLE001
            pass
    return {"ok": True, "added": added, "guard_replayed": guard_added, "journal": len(recs)}


def _git(*args: str):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def sync_latest_main() -> dict:
    """Actions 러너의 '낡은 체크아웃'을 지금의 origin/main 으로 맞춘다.

    2026-12-27 사고: workflow_dispatch 회차의 github.sha 는 dispatch 시각의 커밋이라
    actions/checkout 이 10분 전 장부를 받아 왔고, 앞 회차가 방금 올린 카드를 낡은 장부가
    모른 채 같은 카드를 다시 올렸다. 워크플로 YAML 수정 없이 스크립트가 발행 직전에
    최신 main 을 받아 장부를 맞진다(러너 밖에서는 아무 것도 안 한다).
    """
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("XPOST_NO_SYNC") == "1":
        return {"ok": True, "skipped": "러너 밖 — 동기화 안 함"}
    branch = os.environ.get("GITHUB_REF_NAME") or "main"
    f = _git("fetch", "--no-tags", "origin", branch)
    if f.returncode != 0:
        return {"ok": False, "why": (f.stderr or f.stdout or "")[:200]}
    r = _git("reset", "--hard", "FETCH_HEAD")
    if r.returncode != 0:
        return {"ok": False, "why": (r.stderr or r.stdout or "")[:200]}
    sha = _git("rev-parse", "--short", "HEAD").stdout.strip()
    return {"ok": True, "sha": sha}


def commit_state() -> dict:
    """이번 회차 기록을 커밋·푸시한다 — 원격이 앞서면 최신 장부로 되돌린 뒤 저널을 다시 합친다(덮어쓰기 0)."""
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("XPOST_NO_COMMIT") == "1":
        return {"ok": False, "skipped": "러너 밖 — 커밋 안 함"}
    branch = os.environ.get("GITHUB_REF_NAME") or "main"
    ident = ["-c", "user.name=nighthawk-autopilot",
             "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
    files = ["data/social-crosspost.json", "data/social-crosspost-journal.json",
             "data/platform-rate-guard.json", "data/platform-guard.json"]

    def add() -> None:
        _git("add", "-A", "--", *files)

    def staged() -> bool:
        return _git("diff", "--cached", "--quiet").returncode != 0

    add()
    if not staged():
        return {"ok": True, "why": "바뀔 기록 없음"}
    msg = ("chore(xpost): 페이스북·스레드·인스타 발행 기록 "
           + datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"))
    c = _git(*ident, "commit", "-m", msg)
    if c.returncode != 0:
        return {"ok": False, "why": (c.stderr or c.stdout or "")[:200]}
    for i in range(1, 4):
        f = _git("fetch", "--no-tags", "origin", branch)
        if f.returncode != 0:
            time.sleep(i * 2)
            continue
        if _git("merge-base", "--is-ancestor", "FETCH_HEAD", "HEAD").returncode == 0:
            p = _git("push", "origin", f"HEAD:{branch}")
            if p.returncode == 0:
                return {"ok": True, "pushed": True, "tries": i}
        else:
            # 원격이 앞섰다 — 최신 장부로 되돌리고 방금 기록을 저널에서 다시 합친다.
            _git("reset", "--hard", "FETCH_HEAD")
            try:
                reconcile_journal()
            except Exception:                             # noqa: BLE001
                pass
            add()
            if not staged():
                return {"ok": True, "why": "이미 반영됨"}
            _git(*ident, "commit", "-m", msg)
        time.sleep(i * 2)
    return {"ok": False, "why": "기록 푸시 3회 실패"}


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
    2026-12-27: '이미 올린 카드' 기준을 최근 DUP_DAYS(7)일로 좁힌다 — 그 기간 안에 올라간 카드는 다시 고르지 않고,
    7일이 지난 카드는 다시 후보가 된다(최근 7일 중복 차단과 같은 창). 예전에는 전체 이력으로 done 을 만들어,
    모든 카드가 한 번씩 나간 뒤에는 cards[0](hb-01)만 반복 선택돼 매 회차 같은 카드를 다시 올렸다.
    """
    _cut = now() - timedelta(days=DUP_DAYS)
    done: set[str] = set()
    for i in ledger.get("items") or []:
        if not (i.get("ok") and i.get("channel") == channel):
            continue
        at = _parse_at(i.get("at"))
        if at is not None and at >= _cut:
            done.add(str(i.get("concept") or ""))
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
    for ch in only:
        ready, why = _key_ready(ch)
        if not ready:
            out["skipped"].append({"channel": ch, "why": why})
            print(f"[xpost] {ch} 대기 — {why}")
            continue
        made = 0
        for item in _lane_candidates(ch, _ledger())[:6]:
            if made >= max_items:
                break
            # 게시 직전 최신 장부를 다시 읽는다 — 다른 회차·레인이 방금 남긴 기록을 놓고 판단하지 않게.
            ledger = _ledger()
            dup = recent_duplicate(ch, ledger, _keys_for_item(item))
            if dup:
                out["skipped"].append({"channel": ch, "id": item.get("id"),
                                       "why": f"최근 {DUP_DAYS}일 중복 게시 차단 — 같은 카드가 이미 올라감({dup.get('at')})"})
                print(f"[xpost] 건너뜀({ch}) 최근 {DUP_DAYS}일 중복 — {dup.get('at')}")
                continue
            chk = G.check(ch, item.get("title") or "", item.get("body") or "",
                          source=item.get("source") or "", lane="crosspost")
            if not chk.get("ok"):
                out["skipped"].append({"channel": ch, "id": item.get("id"), "why": chk.get("reason")})
                print(f"[xpost] 건너뜀({ch}) {chk.get('reason')}")
                continue
            locked, lock_path = _lock_acquire(ch, f"id-{item.get('id')}")
            if not locked:
                out["skipped"].append({"channel": ch, "id": item.get("id"),
                                       "why": "idempotency 잠금 — 같은 카드를 다른 회차가 게시 중"})
                continue
            try:
                rec = _begin({"at": _iso(), "channel": ch, "id": item.get("id"), "source": item.get("source"),
                              "title": item.get("title"), "ck": _content_key(*_base(item)),
                              "ok": None, "state": "posting", "url": "", "error": ""})
                try:
                    res = (publish_facebook if ch == "facebook" else publish_threads)(item)
                except Exception as exc:                  # noqa: BLE001 - 한 채널 실패가 회차를 멈추지 않는다
                    res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:220]}
                rec = _finish(rec, res)
            finally:
                _lock_release(lock_path)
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
            ledger = _ledger()
            nxt = _next_concept(ch, ledger)
            if nxt:
                cid = f"{nxt[0]}:{nxt[2].get('id')}"
                dup = recent_duplicate(ch, ledger, _keys_for_concept(nxt[0], nxt[1], nxt[2]))
                if dup:
                    # 이 카드는 최근 7일 안에 이미 나갔다 — 24시간 건너뛰도록 기록해 다음 카드로 넘어간다.
                    rec = {"at": _iso(), "channel": ch, "concept": cid, "title": nxt[2].get("title"),
                           "ok": False, "state": "duplicate", "url": "",
                           "error": f"최근 {DUP_DAYS}일 중복 게시 차단({dup.get('at')})"}
                    ledger.setdefault("items", []).append(rec)
                    ledger["items"] = ledger["items"][-300:]
                    ledger["updated_at"] = _iso()
                    save(LEDGER, ledger)
                    out["skipped"].append({"channel": ch, "concept": nxt[2].get("id"), "why": rec["error"]})
                    print(f"[xpost] 건너뜀({ch}) {rec['error']} — {cid}")
                else:
                    chk = G.check(ch, nxt[2].get("title") or "", nxt[2].get("caption") or "",
                                  source=cid, lane="crosspost")
                    if not chk.get("ok"):
                        out["skipped"].append({"channel": ch, "concept": nxt[2].get("id"),
                                               "why": chk.get("reason")})
                        print(f"[xpost] 건너뜀({ch}) {chk.get('reason')}")
                    else:
                        locked, lock_path = _lock_acquire(ch, f"concept-{cid}")
                        if not locked:
                            out["skipped"].append({"channel": ch, "concept": nxt[2].get("id"),
                                                   "why": "idempotency 잠금 — 같은 카드를 다른 회차가 게시 중"})
                        else:
                            try:
                                rec = _begin({"at": _iso(), "channel": ch, "concept": cid,
                                              "title": nxt[2].get("title"),
                                              "ck": _content_key(str(nxt[2].get("title") or ""), str(nxt[2].get("caption") or "")),
                                              "text": str(nxt[2].get("caption") or "")[:800],
                                              "ok": None, "state": "posting", "url": "", "error": ""})
                                try:
                                    res = publish_concept(ch, *nxt)
                                except Exception as exc:      # noqa: BLE001
                                    res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:220]}
                                rec = _finish(rec, res)
                            finally:
                                _lock_release(lock_path)
                            if res.get("ok"):
                                out["sent"].append(rec)
                                try:
                                    G.record(ch, cid, nxt[2].get("title") or "",
                                             nxt[2].get("caption") or "", url=res.get("url") or "", lane="crosspost")
                                except Exception:             # noqa: BLE001
                                    pass
                                print(f"[xpost] ✅ {ch} 컨셉 카드 게시 · {res.get('url')}")
                            else:
                                out["skipped"].append({"channel": ch, "concept": nxt[2].get("id"),
                                                       "why": res.get("error")})
                                print(f"[xpost] 컨셉 카드 미게시 {ch} · {res.get('error') or res.get('skipped')}")
    ledger = _ledger()
    ledger["items"] = (ledger.get("items") or [])[-300:]
    ledger["updated_at"] = _iso()
    save(LEDGER, ledger)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="페이스북·스레드 무인 발행 레인")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--reconcile-journal", action="store_true",
                    help="방금 남긴 기록(저널)을 지금 디스크의 장부(최신 main)에 다시 합친다")
    ap.add_argument("--only", default="facebook,threads,instagram")
    ap.add_argument("--max", type=int, default=1)
    a = ap.parse_args()
    only = tuple(x.strip() for x in a.only.split(",") if x.strip())
    if a.reconcile_journal:
        print(json.dumps(reconcile_journal(), ensure_ascii=False))
        return 0
    if a.status:
        print(json.dumps(status(), ensure_ascii=False, indent=1)[:3000])
        return 0
    if not (a.dry_run or a.live):
        print("--status · --dry-run · --live · --reconcile-journal 중 하나를 쓰세요")
        return 0
    sync = sync_latest_main() if a.live else {}
    res = run(only=only, dry=a.dry_run, live=a.live, max_items=max(1, a.max))
    commit = commit_state() if a.live else {}
    print(json.dumps({k: res[k] for k in ("ok", "sent", "skipped")}, ensure_ascii=False, indent=1)[:3000])
    if a.live:
        print("[xpost] sync " + json.dumps(sync, ensure_ascii=False) + " · commit " + json.dumps(commit, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
