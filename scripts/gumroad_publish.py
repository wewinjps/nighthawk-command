#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""검로드(Gumroad) 신상품 0원 자동 등록 — 대빵 AI(스토어) 오늘 실적을 여는 채널.

왜 필요한가 (2026-12-16 대표 지시 #42005 "대빵 0건 막힘 뚫어라")
  대빵 AI 가 만든 전자책은 크티·부크크에만 올라가고 글로벌 판매 채널인 Gumroad 에는
  새 상품이 올라가지 않아, 대빵의 오늘 실적이 0건이었다.
  Gumroad 는 공식 API(0원) 로 상품 생성·파일 첨부·즉시 게시를 지원한다 — 키 하나면 된다.

키(GUMROAD_ACCESS_TOKEN)는 vault 에만 있다(저장소·화면·로그 값 0건).
  · GitHub Actions 에는 이 env 가 없어(워크플로 env 는 수정 불가) 조용히 건너뛴다(exit 0).
  · 피클이 실행하는 일일 배치에서 vault 값이 환경변수로 들어와 실제로 등록한다.

사용
    python3 scripts/gumroad_publish.py --status
    python3 scripts/gumroad_publish.py --dry
    python3 scripts/gumroad_publish.py --publish --max 1

하는 일
  1. data/gumroad-queue.json 의 아직 안 올린 후보 1건을 고른다(같은 제목이 이미 Gumroad 상품이면 건너뜀)
  2. PDF 를 4단계로 업로드: /v2/files/presign → S3 PUT(ETag) → /v2/files/complete → files[][url]
  3. POST /v2/products 로 새 상품 생성(즉시 게시) → short_url 확보
  4. data/platform-rate-guard.json 의 'store'(대빵 소유)에 기록 → results-ledger 가 'Gumroad' 실적으로 집계
  5. data/gumroad-publish.json 에 결과(상품 ID·URL·시각) 저장. 실패는 이유를 남기고 다음 후보에 영향 없음.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))
QUEUE = os.path.join(DATA, "gumroad-queue.json")
LOG = os.path.join(DATA, "gumroad-publish.json")
API = "https://api.gumroad.com/v2"
WS = os.path.abspath(os.path.join(ROOT, "..", ".."))     # /workspace (상품 PDF 원본 위치)


def now() -> datetime:
    return datetime.now(KST)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def save(path, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def token() -> str:
    return (os.environ.get("GUMROAD_ACCESS_TOKEN") or "").strip()


def api_post(path: str, fields, timeout: int = 60) -> dict:
    """x-www-form-urlencoded POST → JSON dict. fields 는 (key, value) 순서쌍 리스트."""
    data = urllib.parse.urlencode(fields).encode("utf-8")
    req = urllib.request.Request(API + path, data=data, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "ignore") or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "ignore")[:300]
        try:
            j = json.loads(raw)
            j.setdefault("_http", e.code)
            return j
        except Exception:                                    # noqa: BLE001
            return {"success": False, "message": f"HTTP {e.code} {raw}"[:300]}
    except Exception as e:                                   # noqa: BLE001
        return {"success": False, "message": f"{type(e).__name__}: {e}"[:200]}


def upload_file(tok: str, path: str) -> dict:
    """PDF 1개 업로드 → {'ok', 'file_url', 'error'} (Gumroad 4단계 멀티파트)."""
    size = os.path.getsize(path)
    name = os.path.basename(path)
    pre = api_post("/files/presign", [("access_token", tok), ("filename", name), ("file_size", str(size))])
    if not pre.get("success"):
        return {"ok": False, "error": "presign: " + str(pre.get("message") or pre)[:200]}
    upload_id, key = pre.get("upload_id"), pre.get("key")
    parts = pre.get("parts") or []
    if not (upload_id and key and parts):
        return {"ok": False, "error": "presign 응답에 upload_id/key/parts 없음"}
    etags = []
    with open(path, "rb") as f:
        blob = f.read()
    for part in parts:
        pn = int(part.get("part_number") or 1)
        chunk = blob if len(parts) == 1 else blob[(pn - 1) * 100 * 1024 * 1024: pn * 100 * 1024 * 1024]
        req = urllib.request.Request(part["presigned_url"], data=chunk, method="PUT",
                                     headers={"Content-Length": str(len(chunk))})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                etags.append((pn, r.headers.get("ETag") or ""))
        except Exception as e:                               # noqa: BLE001
            return {"ok": False, "error": f"S3 PUT part {pn}: {type(e).__name__} {e}"[:200]}
    done_fields = [("access_token", tok), ("upload_id", upload_id), ("key", key)]
    for pn, etag in etags:
        done_fields.append(("parts[][part_number]", str(pn)))
        done_fields.append(("parts[][etag]", etag))
    done = api_post("/files/complete", done_fields)
    if not done.get("success"):
        return {"ok": False, "error": "complete: " + str(done.get("message") or done)[:200]}
    return {"ok": True, "file_url": done.get("file_url", ""), "size": size}


def existing_names(tok: str) -> set[str]:
    try:
        req = urllib.request.Request(API + "/products?" + urllib.parse.urlencode({"access_token": tok}))
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read().decode("utf-8", "ignore") or "{}")
        return {str(p.get("name") or "").strip() for p in (d.get("products") or [])}
    except Exception:                                        # noqa: BLE001
        return set()


def record_store(item: dict, url: str) -> None:
    """한도 장부 'store'(대빵 소유)에 기록 — results-ledger 가 Gumroad 한 줄로 집계한다."""
    try:
        sys.path.insert(0, HERE)
        import platform_rate_guard as G
        G.record("store", item.get("id") or item.get("slug") or "", item.get("title") or "",
                 item.get("description_text") or item.get("title") or "", url, source="gumroad")
    except Exception as e:                                   # noqa: BLE001
        print(f"[gumroad] 한도 장부 기록 실패(계속): {type(e).__name__}: {e}")


def publish_one(tok: str, item: dict, dry: bool = False) -> dict:
    pdf = item.get("file") or ""
    if not os.path.isabs(pdf):
        pdf = os.path.join(WS, pdf)
    if not os.path.isfile(pdf):
        return {"ok": False, "error": f"PDF 없음: {pdf}"}
    desc = item.get("description_html") or f"<p>{item.get('title', '')}</p>"
    if dry:
        return {"ok": True, "dry": True, "title": item.get("title"), "pdf": pdf,
                "size": os.path.getsize(pdf)}
    up = upload_file(tok, pdf)
    if not up.get("ok"):
        return up
    fields = [
        ("access_token", tok), ("native_type", "digital"),
        ("name", item.get("title") or "MoneyArchiveLab"),
        ("description", desc),
        ("price", str(int(item.get("price_cents") or 700))),
        ("price_currency_type", item.get("currency") or "usd"),
        ("custom_permalink", item.get("slug") or ""),
        ("published", "true"),
        ("files[][url]", up["file_url"]),
    ]
    for tag in (item.get("tags") or []):
        fields.append(("tags[]", str(tag)))
    res = api_post("/products", fields)
    if not res.get("success"):
        return {"ok": False, "error": "product: " + str(res.get("message") or res)[:200], "file_url": up.get("file_url")}
    prod = res.get("product") or {}
    url = prod.get("short_url") or ""
    # 즉시 게시가 막혀 draft 로 저장되면 한 번 더 공개를 시도한다(막힌 이유는 warning 에 남는다).
    if prod and not prod.get("published") and prod.get("id"):
        en = api_post(f"/products/{prod.get('id')}/enable", [("access_token", tok)])
        if en.get("success"):
            prod = en.get("product") or prod
            url = prod.get("short_url") or url
    return {"ok": bool(url), "url": url, "product_id": prod.get("id", ""),
            "published": bool(prod.get("published")),
            "warning": prod.get("warning") or res.get("warning") or "",
            "file_url": up.get("file_url", "")}


def main() -> int:
    ap = argparse.ArgumentParser(description="검로드 신상품 0원 자동 등록(대빵 AI 스토어)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--max", type=int, default=1)
    a = ap.parse_args()

    tok = token()
    log = load(LOG, {"schema": 1, "items": [], "days": {}, "updated_at": ""})
    # dry(모의) 기록은 '등록 완료'로 치지 않는다 — 실제 게시(ok 이고 dry 아님)만 완료로 센다.
    done_ids = {str(i.get("id") or "") for i in (log.get("items") or [])
                if i.get("ok") and not i.get("dry")}
    q = load(QUEUE, {"items": []})
    cands = [x for x in (q.get("items") or []) if x.get("id") not in done_ids]

    if a.status or not (a.dry or a.publish):
        print(json.dumps({"ok": True, "token": bool(tok), "queue": len(cands),
                          "done_total": len(done_ids), "recent": (log.get("items") or [])[:3],
                          "note": "GUMROAD_ACCESS_TOKEN 없음 — 피클 셸(vault)에서만 실행" if not tok else ""},
                         ensure_ascii=False, indent=1)[:2000])
        return 0
    if not tok:
        print("GUMROAD_ACCESS_TOKEN 없음 — 건너뜀(0원·키 없음)")
        return 0
    if not cands:
        print("등록할 후보 없음(큐 소진)")
        return 0

    names = existing_names(tok)
    sent = 0
    for item in cands:
        if sent >= max(1, a.max):
            break
        title = str(item.get("title") or "").strip()
        if title and title in names:
            # 이미 Gumroad 에 같은 이름이 있으면 중복 등록 금지 — 이미 있는 상품은 기록만 남긴다
            log.setdefault("items", []).insert(0, {"at": now().isoformat(timespec="seconds"),
                                                   "id": item.get("id"), "title": title,
                                                   "ok": False, "error": "이미 Gumroad 에 같은 이름의 상품이 있음"})
            continue
        r = publish_one(tok, item, dry=a.dry)
        rec = {"at": now().isoformat(timespec="seconds"), "id": item.get("id"), "title": title,
               "ok": bool(r.get("ok")), "url": r.get("url", ""), "product_id": r.get("product_id", ""),
               "published": r.get("published"), "warning": r.get("warning", ""),
               "error": r.get("error", ""), "dry": bool(a.dry)}
        log.setdefault("items", []).insert(0, rec)
        log["items"] = log["items"][:100]
        log["updated_at"] = now().isoformat(timespec="seconds")
        if r.get("ok") and not a.dry:
            day = now().strftime("%Y-%m-%d")
            log.setdefault("days", {})[day] = int((log.get("days") or {}).get(day, 0)) + 1
            record_store(item, r.get("url", ""))
            sent += 1
        print(json.dumps(rec, ensure_ascii=False))
        if a.dry:
            break
        save(LOG, log)
    save(LOG, log)
    print(f"[gumroad] 등록 완료 {sent}건 · 오늘 {int((log.get('days') or {}).get(now().strftime('%Y-%m-%d'), 0))}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
