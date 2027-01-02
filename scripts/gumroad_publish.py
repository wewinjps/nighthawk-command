#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""검로드(Gumroad) 신상품 0원 자동 등록 + 판매 페이지 고급화 — 대빵 AI(스토어) 오늘 실적을 여는 채널.

왜 필요한가 (2026-12-16 대표 지시 #42005 "대빵 0건 막힘 뚫어라" · #42438 "전자책 형편없던데")
  대빵 AI 가 만든 전자책은 크티·부크크에만 올라가고 글로벌 판매 채널인 Gumroad 에는
  새 상품이 올라가지 않아, 대빵의 오늘 실적이 0건이었다.
  Gumroad 는 공식 API(0원) 로 상품 생성·파일 첨부·즉시 게시를 지원한다 — 키 하나면 된다.
  그런데 첫 등록 때는 표지·미리보기 이미지 없이 3줄 설명만 올라가 판매 페이지가 허술했다.
  이제 모든 전자책(ebook) 상품은:
    · ebook_gate 통과(완결형 본문 + 전환형 상세 설명 + 표지/미리보기/썸네일)을 먼저 검사하고
    · 표지·히어로·미리보기 3쪽·정사각 썸네일을 Gumroad API(/direct_uploads → /covers, /thumbnail)로 첨부하며
    · additional_details(형식·쪽수·기준일·언어)와 풍부한 description_html 을 함께 올린다.
  이미 게시된 상품은 `--enhance` 로 같은 내용을 덮어씌워 고급화한다.

키(GUMROAD_ACCESS_TOKEN)는 vault 에만 있다(저장소·화면·로그 값 0건).
  · GitHub Actions 에는 이 env 가 없어(워크플로 env 는 수정 불가) 조용히 건너뛴다(exit 0).
  · 피클이 실행하는 일일 배치에서 vault 값이 환경변수로 들어와 실제로 등록한다.

사용
    python3 scripts/gumroad_publish.py --status
    python3 scripts/gumroad_publish.py --gate
    python3 scripts/gumroad_publish.py --dry
    python3 scripts/gumroad_publish.py --publish --max 1
    python3 scripts/gumroad_publish.py --enhance [--max 4] [--rebuild-covers]
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))
QUEUE = os.path.join(DATA, "gumroad-queue.json")
LOG = os.path.join(DATA, "gumroad-publish.json")
API = "https://api.gumroad.com/v2"
WS = os.path.abspath(os.path.join(ROOT, "..", ".."))     # /workspace (상품 PDF·이미지 원본 위치)

sys.path.insert(0, HERE)
try:
    import ebook_gate as EG
except Exception:                                            # noqa: BLE001 - 게이트가 없으면 최소 검사만
    EG = None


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


def _abs(path: str) -> str:
    if not path:
        return ""
    return path if os.path.isabs(path) else os.path.join(WS, path)


def _req(method: str, path: str, fields=None, timeout: int = 60) -> dict:
    data = urllib.parse.urlencode(fields or []).encode("utf-8")
    headers = {"Content-Type": "application/x-www-form-urlencoded"} if fields is not None else {}
    url = API + path
    req = urllib.request.Request(url, data=data if fields is not None else None, method=method, headers=headers)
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


def api_post(path: str, fields, timeout: int = 60) -> dict:
    """x-www-form-urlencoded POST → JSON dict. fields 는 (key, value) 순서쌍 리스트."""
    return _req("POST", path, fields, timeout)


def api_put(path: str, fields, timeout: int = 60) -> dict:
    return _req("PUT", path, fields, timeout)


def api_delete(path: str, fields=None, timeout: int = 60) -> dict:
    return _req("DELETE", path, fields if fields is not None else [], timeout)


def api_get(path: str, params=None, timeout: int = 60) -> dict:
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "ignore") or "{}")
    except urllib.error.HTTPError as e:
        return {"success": False, "message": f"HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:200]}"}
    except Exception as e:                                   # noqa: BLE001
        return {"success": False, "message": f"{type(e).__name__}: {e}"[:200]}


def get_product(tok: str, product_id: str) -> dict:
    return api_get(f"/products/{product_id}", {"access_token": tok})


# ── 파일 업로드(4단계 멀티파트) ─────────────────────────────────────────────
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


# ── 이미지 업로드(표지·미리보기·썸네일) ───────────────────────────────────────
def upload_image(tok: str, path: str) -> dict:
    """이미지 1장을 direct upload → {'ok','signed_id','error'} (Gumroad covers/thumbnail 용)."""
    p = _abs(path)
    if not p or not os.path.isfile(p):
        return {"ok": False, "error": f"이미지 없음: {path}"}
    blob = open(p, "rb").read()
    if len(blob) > 40 * 1024 * 1024:
        return {"ok": False, "error": f"이미지 40MB 초과: {path}"}
    name = os.path.basename(p)
    mime = mimetypes.guess_type(name)[0] or "image/jpeg"
    md5 = base64.b64encode(hashlib.md5(blob).digest()).decode()
    res = api_post("/direct_uploads", [("access_token", tok), ("blob[filename]", name),
                                       ("blob[byte_size]", str(len(blob))), ("blob[checksum]", md5),
                                       ("blob[content_type]", mime)])
    du = res.get("direct_upload") if isinstance(res.get("direct_upload"), dict) else None
    sid = res.get("signed_id")
    if not (sid and du and du.get("url")):
        return {"ok": False, "error": "direct_uploads: " + str(res.get("message") or res)[:200]}
    headers = {str(k): str(v) for k, v in (du.get("headers") or {}).items()}
    headers.setdefault("Content-Type", mime)
    req = urllib.request.Request(du["url"], data=blob, method="PUT", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            if r.status not in (200, 201, 204):
                return {"ok": False, "error": f"direct upload HTTP {r.status}"}
    except Exception as e:                                   # noqa: BLE001
        return {"ok": False, "error": f"direct upload PUT: {type(e).__name__} {e}"[:200]}
    return {"ok": True, "signed_id": sid, "name": name, "bytes": len(blob)}


def attach_cover(tok: str, product_id: str, path: str) -> dict:
    """표지/미리보기 이미지를 상품 cover 로 첨부한다."""
    up = upload_image(tok, path)
    if not up.get("ok"):
        return up
    res = api_post(f"/products/{product_id}/covers", [("access_token", tok), ("signed_blob_id", up["signed_id"])])
    if not res.get("success"):
        return {"ok": False, "error": "covers: " + str(res.get("message") or res)[:200]}
    return {"ok": True, "covers": res.get("covers") or [], "main_cover_id": res.get("main_cover_id")}


def attach_thumbnail(tok: str, product_id: str, path: str) -> dict:
    """정사각 썸네일(≥600×600, <5MB)을 상품 thumbnail 로 설정한다."""
    up = upload_image(tok, path)
    if not up.get("ok"):
        return up
    res = api_post(f"/products/{product_id}/thumbnail", [("access_token", tok), ("signed_blob_id", up["signed_id"])])
    if not res.get("success"):
        return {"ok": False, "error": "thumbnail: " + str(res.get("message") or res)[:200]}
    th = res.get("thumbnail") or {}
    return {"ok": True, "url": th.get("url", ""), "guid": th.get("guid", "")}


def delete_cover(tok: str, product_id: str, cover_id: str) -> dict:
    return api_delete(f"/products/{product_id}/covers/{cover_id}", [("access_token", tok)])


# ── 게이트 ──────────────────────────────────────────────────────────────────
def is_gated(item: dict) -> bool:
    """ebook 또는 이미지 세트가 붙은 상품은 전자책 게이트를 적용한다."""
    return str(item.get("kind") or "") == "ebook" or bool(item.get("cover_images"))


def gate_of(item: dict) -> dict:
    # 2027-01-02 P1: 문학 에디션(classics)은 문학 전용 게이트(쪽수·EPUB·표지·가격·AI고지·정직 제목)로 평가한다.
    try:
        import gumroad_gate_profiles as GPROF
        if GPROF.profile_of(item) == "classics":
            return GPROF.check_classics_item(item)
    except Exception as e:                                   # noqa: BLE001
        return {"ok": False, "missing": [f"gate profile 오류: {type(e).__name__}: {e}"], "score": 0}
    if not is_gated(item):
        return {"ok": True, "skipped": True, "missing": []}
    if EG is None:
        return {"ok": True, "skipped": True, "missing": [], "note": "ebook_gate 모듈 없음"}
    return EG.check_item(item)


def gate_error(g: dict) -> str:
    return "ebook_gate 미달: " + "; ".join((g.get("missing") or [])[:4])


# ── 상품 필드 ────────────────────────────────────────────────────────────────
def listing_fields(tok: str, item: dict) -> list:
    """PUT/POST 공통 — 설명·additional_details·태그."""
    fields = [("access_token", tok), ("description", str(item.get("description_html") or ""))]
    for d in (item.get("additional_details") or []):
        if isinstance(d, dict) and d.get("name"):
            fields.append(("additional_details[][name]", str(d.get("name"))))
            fields.append(("additional_details[][value]", str(d.get("value") or "")))
    for tag in (item.get("tags") or []):
        fields.append(("tags[]", str(tag)))
    return fields


def _cover_list(item: dict) -> list:
    return [c for c in (item.get("cover_images") or []) if c]


def attach_listing_images(tok: str, product_id: str, item: dict, rebuild: bool = False) -> dict:
    """표지·미리보기 cover 와 썸네일을 첨부(또는 rebuild)하고 결과를 돌려준다."""
    out = {"covers_added": 0, "covers_deleted": 0, "thumbnail": False, "errors": []}
    prod = (get_product(tok, product_id).get("product") or {})
    have = prod.get("covers") or []
    want = _cover_list(item)
    if rebuild and have:
        for c in have:
            cid = c.get("id")
            if cid:
                r = delete_cover(tok, product_id, cid)
                if r.get("success"):
                    out["covers_deleted"] += 1
        have = []
    if want and not have:
        for path in want:
            r = attach_cover(tok, product_id, path)
            if r.get("ok"):
                out["covers_added"] += 1
            else:
                out["errors"].append(r.get("error", "cover attach 실패"))
        # 순서 고정 — 원하는 순서의 cover id 로 PUT cover_ids[]
        chk = (get_product(tok, product_id).get("product") or {})
        covers_now = chk.get("covers") or []
        if covers_now:
            ids = [c.get("id") for c in covers_now if c.get("id")]
            # 우리가 보낸 순서대로 id 를 다시 맞추기 위해 original_url 끝의 파일명으로 매칭
            want_names = [os.path.basename(p) for p in want]
            ordered = []
            for nm in want_names:
                for c in covers_now:
                    if nm in str(c.get("original_url") or "") and c.get("id") not in ordered:
                        ordered.append(c.get("id"))
                        break
            if ordered and len(ordered) == len(covers_now) and ordered != ids:
                api_put(f"/products/{product_id}", [("access_token", tok)] + [("cover_ids[]", i) for i in ordered])
    thumb_path = item.get("thumbnail_image") or ""
    chk2 = (get_product(tok, product_id).get("product") or {})
    if thumb_path and (rebuild or not chk2.get("thumbnail_url")):
        tr = attach_thumbnail(tok, product_id, thumb_path)
        if tr.get("ok"):
            out["thumbnail"] = True
        else:
            out["errors"].append(tr.get("error", "thumbnail 실패"))
    return out


# ── 등록·고급화 ──────────────────────────────────────────────────────────────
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
    pdf = _abs(item.get("file") or "")
    if not os.path.isfile(pdf):
        return {"ok": False, "error": f"PDF 없음: {pdf}"}
    g = gate_of(item)
    if not g.get("ok"):
        return {"ok": False, "error": gate_error(g), "gate": {"score": g.get("score"), "missing": g.get("missing")}}
    desc = item.get("description_html") or f"<p>{item.get('title', '')}</p>"
    if dry:
        return {"ok": True, "dry": True, "title": item.get("title"), "pdf": pdf,
                "size": os.path.getsize(pdf), "gate_score": g.get("score"),
                "covers": len(_cover_list(item)), "thumbnail": bool(item.get("thumbnail_image"))}
    up = upload_file(tok, pdf)
    if not up.get("ok"):
        return up
    # 2026-12-21: 전자책 옆의 EPUB·오디오북 ZIP 같은 추가 파일도 함께 첨부한다(있을 때만).
    extra_urls = []
    extra_errors = []
    for ep in (item.get("extra_files") or []):
        eabs = _abs(ep)
        if not (eabs and os.path.isfile(eabs)):
            extra_errors.append("추가 파일 없음: %s" % ep)
            continue
        eu = upload_file(tok, eabs)
        if eu.get("ok"):
            extra_urls.append(eu["file_url"])
        else:
            extra_errors.append("%s: %s" % (os.path.basename(eabs), eu.get("error", "upload 실패"))[:160])
    fields = [
        ("access_token", tok), ("native_type", "digital"),
        ("name", item.get("title") or "MoneyArchiveLab"),
        ("price", str(int(item.get("price_cents") or 700))),
        ("price_currency_type", item.get("currency") or "usd"),
        ("custom_permalink", item.get("slug") or ""),
        ("published", "true"),
        ("files[][url]", up["file_url"]),
    ] + [("files[][url]", u) for u in extra_urls] + [f for f in listing_fields(tok, item) if f[0] != "access_token"]
    res = api_post("/products", fields)
    if not res.get("success") and extra_urls:
        # 추가 파일이 원인으로 보이면 PDF 하나로 다시 시도한다(기존 동작 보장)
        fields = [f for f in fields if f[0] != "files[][url]"] + [("files[][url]", up["file_url"])]
        res = api_post("/products", fields)
        if res.get("success"):
            extra_errors.append("추가 파일 첨부가 거절되어 PDF 하나로만 게시")
    if not res.get("success"):
        return {"ok": False, "error": "product: " + str(res.get("message") or res)[:200], "file_url": up.get("file_url")}
    prod = res.get("product") or {}
    url = prod.get("short_url") or ""
    # 즉시 게시가 막혀 draft 로 저장되면 한 번 더 공개를 시도한다(막힌 이유는 warning 에 남는다).
    if prod and not prod.get("published") and prod.get("id"):
        en = api_put(f"/products/{prod.get('id')}/enable", [("access_token", tok)])
        if en.get("success"):
            prod = en.get("product") or prod
            url = prod.get("short_url") or url
    pid = prod.get("id", "")
    imgs = {"covers_added": 0, "thumbnail": False, "errors": []}
    if pid:
        imgs = attach_listing_images(tok, pid, item, rebuild=False)
    return {"ok": bool(url), "url": url, "product_id": pid,
            "published": bool(prod.get("published")),
            "warning": prod.get("warning") or res.get("warning") or "",
            "file_url": up.get("file_url", ""), "gate_score": g.get("score"),
            "covers_added": imgs.get("covers_added", 0), "thumbnail": imgs.get("thumbnail", False),
            "image_errors": imgs.get("errors", []), "extra_files": len(extra_urls),
            "extra_errors": extra_errors}


def enhance_one(tok: str, item: dict, product_id: str, rebuild_covers: bool = False, dry: bool = False) -> dict:
    """이미 게시된 상품의 설명·부가정보·태그를 갱신하고 표지/미리보기/썸네일을 붙인다."""
    if not product_id:
        return {"ok": False, "error": "product_id 없음"}
    g = gate_of(item)
    if not g.get("ok"):
        return {"ok": False, "error": gate_error(g), "gate": {"score": g.get("score"), "missing": g.get("missing")}}
    if dry:
        return {"ok": True, "dry": True, "product_id": product_id, "gate_score": g.get("score"),
                "covers": len(_cover_list(item)), "thumbnail": bool(item.get("thumbnail_image"))}
    res = api_put(f"/products/{product_id}", listing_fields(tok, item))
    if not res.get("success"):
        return {"ok": False, "error": "product update: " + str(res.get("message") or res)[:200]}
    imgs = attach_listing_images(tok, product_id, item, rebuild=rebuild_covers)
    chk = get_product(tok, product_id).get("product") or {}
    covers = chk.get("covers") or []
    return {"ok": True, "product_id": product_id, "url": chk.get("short_url") or "",
            "published": bool(chk.get("published")),
            "description_chars": len(str(chk.get("description") or "")),
            "covers_total": len(covers), "covers_added": imgs.get("covers_added", 0),
            "covers_deleted": imgs.get("covers_deleted", 0),
            "thumbnail_url": chk.get("thumbnail_url") or "", "thumbnail": imgs.get("thumbnail", False),
            "image_errors": imgs.get("errors", []), "gate_score": g.get("score"),
            "additional_details": chk.get("additional_details") or [],
            "warning": res.get("warning") or ""}


def _done_records(log: dict) -> dict:
    """실제 게시 완료(ok·비-dry·enhance 아님) 기록 → {id: product_id}."""
    out = {}
    for i in (log.get("items") or []):
        if i.get("ok") and not i.get("dry") and i.get("op") != "enhance" and i.get("id"):
            if i.get("product_id"):
                out.setdefault(str(i["id"]), str(i["product_id"]))
            else:
                out.setdefault(str(i["id"]), "")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="검로드 신상품 0원 자동 등록 + 판매 페이지 고급화(대빵 AI 스토어)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--gate", action="store_true", help="queue 전체를 ebook_gate 로 감사")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--enhance", action="store_true", help="이미 게시된 상품의 판매 페이지를 고급화")
    ap.add_argument("--rebuild-covers", action="store_true", help="기존 cover 를 지우고 다시 첨부")
    ap.add_argument("--max", type=int, default=1)
    ap.add_argument("--only", default="", help="쉼표로 지정한 큐 id 만 대상(게이트 선통과분만 발행할 때)")
    a = ap.parse_args()

    tok = token()
    log = load(LOG, {"schema": 1, "items": [], "days": {}, "updated_at": ""})
    done_map = _done_records(log)                                # id -> product_id
    q = load(QUEUE, {"items": []})
    all_items = q.get("items") or []
    cands = [x for x in all_items if str(x.get("id") or "") not in done_map]
    _only = {s.strip() for s in (getattr(a, "only", "") or "").split(",") if s.strip()}
    if _only:
        cands = [x for x in cands if str(x.get("id")) in _only]

    if a.gate:
        if EG is None:
            print("ebook_gate 없음")
            return 1
        res = EG.audit(write=True)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if res.get("ok") else 1

    if a.status or not (a.dry or a.publish or a.enhance):
        gate_summary = {}
        if EG is not None:
            try:
                g = EG.audit(write=False)
                gate_summary = {"ok": g.get("ok"), "passed": g.get("passed"), "count": g.get("count")}
            except Exception:                                # noqa: BLE001
                pass
        print(json.dumps({"ok": True, "token": bool(tok), "queue": len(cands),
                          "done_total": len(done_map), "enhanceable": len(done_map),
                          "gate": gate_summary,
                          "recent": (log.get("items") or [])[:3],
                          "note": "GUMROAD_ACCESS_TOKEN 없음 — 피클 셸(vault)에서만 실행" if not tok else ""},
                         ensure_ascii=False, indent=1)[:2000])
        return 0
    if not tok:
        print("GUMROAD_ACCESS_TOKEN 없음 — 건너뜀(0원·키 없음)")
        return 0

    if a.enhance:
        by_id = {str(x.get("id")): x for x in all_items}
        targets = [(i, by_id[i]) for i in done_map if i in by_id]
        sent, failed = 0, 0
        for iid, item in targets:
            if sent + failed >= max(1, a.max):
                break
            pid = done_map[iid] or str(item.get("product_id") or "")
            r = enhance_one(tok, item, pid, rebuild_covers=a.rebuild_covers, dry=a.dry)
            rec = {"at": now().isoformat(timespec="seconds"), "op": "enhance", "id": iid,
                   "title": item.get("title"), "product_id": pid,
                   "ok": bool(r.get("ok")), "dry": bool(a.dry),
                   "url": r.get("url", ""), "covers_total": r.get("covers_total"),
                   "covers_added": r.get("covers_added"), "thumbnail": r.get("thumbnail"),
                   "thumbnail_url": r.get("thumbnail_url", ""), "gate_score": r.get("gate_score"),
                   "description_chars": r.get("description_chars"),
                   "error": r.get("error", ""), "image_errors": r.get("image_errors", [])}
            log.setdefault("items", []).insert(0, rec)
            log["items"] = log["items"][:120]
            log["updated_at"] = now().isoformat(timespec="seconds")
            print(json.dumps(rec, ensure_ascii=False))
            if r.get("ok") and not a.dry:
                sent += 1
            elif not r.get("ok"):
                failed += 1
            save(LOG, log)
            if a.dry:
                break
        save(LOG, log)
        print(f"[gumroad] 고급화 완료 {sent}건 · 실패 {failed}건")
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
               "error": r.get("error", ""), "dry": bool(a.dry),
               "gate_score": r.get("gate_score"), "covers_added": r.get("covers_added"),
               "thumbnail": r.get("thumbnail"), "image_errors": r.get("image_errors", [])}
        log.setdefault("items", []).insert(0, rec)
        log["items"] = log["items"][:120]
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
