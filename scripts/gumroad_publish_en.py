#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""English product publisher for Gumroad — the dollar track's listing gate.

Why this exists (2026-12-16)
  ebook_gate.py scores *Korean* ebooks with Korean text patterns. An English template pack
  would fail it for being English, not for being thin. So this script carries the same
  standards in English — cover count and resolution, thumbnail, description sections,
  volume, numbers, licence — and publishes through the same Gumroad API helpers.

Usage
    python3 scripts/gumroad_publish_en.py --item ../../products/x/listing.json --gate
    python3 scripts/gumroad_publish_en.py --item ../../products/x/listing.json --publish [--dry]
    python3 scripts/gumroad_publish_en.py --verify <product_id>

Key: GUMROAD_ACCESS_TOKEN from the vault (never printed, never written to disk).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gumroad_publish as GP  # noqa: E402  (upload + API helpers, Korean gate not used)

DATA = os.path.join(ROOT, "data")
GATE_LOG = os.path.join(DATA, "gumroad-gate-en.json")
PUB_LOG = os.path.join(DATA, "gumroad-publish-en.json")

MIN_DESC_CHARS = 3500
MIN_H2 = 5
MIN_LI = 20
MIN_NUMBERS = 15
MIN_COVERS = 4
MIN_COVER_W = 1200
MIN_COVER_H = 700
MIN_FILE_BYTES = 20_000

REQUIRED_SECTIONS = [
    ("who", "Who it is for", re.compile(r"who it is for|who it's for|who this is for", re.I)),
    ("what", "What you get", re.compile(r"what you get|what's inside|what is inside", re.I)),
    ("inside", "Inside the workbook / contents", re.compile(r"inside the|contents|nine tabs|what's in", re.I)),
    ("not", "What this is not (honesty)", re.compile(r"what this is not", re.I)),
    ("faq", "FAQ", re.compile(r"frequently asked questions|FAQ", re.I)),
    ("licence", "Licence", re.compile(r"licen[cs]e", re.I)),
]

# the user's identifiers that must never appear on a public sales page
PRIVATE_TOKENS = ["장평세", "평세", "9101-3262", "91013262", "서대구로", "위즈덤", "349-0206", "7000-1858",
                  "wewinjps", "jangpyeongse"]


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def strip_html(html: str) -> str:
    t = re.sub(r"<[^>]+>", " ", html or "")
    t = (t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
          .replace("&quot;", '"').replace("&#39;", "'").replace("&nbsp;", " "))
    return re.sub(r"\s+", " ", t).strip()


def image_dims(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:                                            # noqa: BLE001
        return None


def gate(item: dict) -> dict:
    checks = []
    desc_html = str(item.get("description_html") or "")
    text = strip_html(desc_html)
    files = item.get("files") or []

    # 1 · the actual product files
    ok_files, file_notes = True, []
    for f in files:
        p = GP._abs(f)
        if not os.path.isfile(p):
            ok_files = False
            file_notes.append("없음: " + f)
        elif os.path.getsize(p) < MIN_FILE_BYTES:
            ok_files = False
            file_notes.append(f"너무 작음: {f} {os.path.getsize(p)}B")
        else:
            file_notes.append(f"{os.path.basename(p)} (§{os.path.getsize(p)//1024}KB)")
    checks.append({"id": "files", "label": f"납품 파일 {len(files)}개 실존 · 20KB 이상", "weight": 15,
                   "ok": bool(files) and ok_files, "got": " · ".join(file_notes) or "파일 없음"})

    # 2 · covers
    covers = [c for c in (item.get("cover_images") or []) if c]
    good_covers, bad = 0, []
    for c in covers:
        p = GP._abs(c)
        if not os.path.isfile(p) or os.path.getsize(p) < 20_000:
            bad.append(os.path.basename(c) + " (파일/용량)")
            continue
        dims = image_dims(p)
        if not dims or dims[0] < MIN_COVER_W or dims[1] < MIN_COVER_H:
            bad.append(f"{os.path.basename(c)} {dims}")
            continue
        good_covers += 1
    checks.append({"id": "covers", "label": f"표지·미리보기 {MIN_COVERS}장 이상 · {MIN_COVER_W}×{MIN_COVER_H} 이상", "weight": 20,
                   "ok": good_covers >= MIN_COVERS, "got": f"{good_covers}장 통과" + (f" · 문제: {', '.join(bad)}" if bad else "")})

    # 3 · thumbnail
    thumb = GP._abs(item.get("thumbnail_image") or "")
    t_ok, t_note = False, "썸네일 없음"
    if thumb and os.path.isfile(thumb):
        dims = image_dims(thumb)
        size = os.path.getsize(thumb)
        if dims and dims[0] == dims[1] and dims[0] >= 600 and size < 5 * 1024 * 1024:
            t_ok, t_note = True, f"{dims[0]}×{dims[1]} · {size//1024}KB"
        else:
            t_note = f"규격 미달 {dims} {size//1024}KB"
    checks.append({"id": "thumbnail", "label": "정사각 썸네일 600px 이상 · 5MB 미만", "weight": 10,
                   "ok": t_ok, "got": t_note})

    # 4 · description volume and structure
    h2 = len(re.findall(r"<h2[ >]", desc_html, re.I))
    li = len(re.findall(r"<li[ >]", desc_html, re.I))
    nums = len(set(re.findall(r"\d[\d,.]*", text)))
    body_ok = len(text) >= MIN_DESC_CHARS and h2 >= MIN_H2 and li >= MIN_LI and nums >= MIN_NUMBERS
    checks.append({"id": "description_body", "label": "영문 상세설명 분량·구조", "weight": 20,
                   "ok": body_ok,
                   "got": f"{len(text):,}자 · h2 {h2} · li {li} · 숫자 {nums}",
                   "need": f"≥{MIN_DESC_CHARS:,}자 · h2≥{MIN_H2} · li≥{MIN_LI} · 숫자≥{MIN_NUMBERS}"})

    # 5 · required sections
    missing = [label for _, label, rx in REQUIRED_SECTIONS if not rx.search(text)]
    checks.append({"id": "sections", "label": "필수 6개 섹션", "weight": 15,
                   "ok": not missing, "got": "6/6" if not missing else "누락: " + ", ".join(missing)})

    # 6 · meta
    slug = str(item.get("slug") or "")
    tags = [t for t in (item.get("tags") or []) if str(t).strip()]
    meta_ok = (bool(str(item.get("title") or "").strip()) and bool(re.fullmatch(r"[a-z0-9-]{3,60}", slug))
               and int(item.get("price_cents") or 0) > 0 and len(tags) >= 3
               and len(item.get("additional_details") or []) >= 3)
    checks.append({"id": "meta", "label": "제목·슬러그·가격·태그 3개 이상·부가정보 3개 이상", "weight": 10,
                   "ok": meta_ok,
                   "got": f"price={item.get('price_cents')} tags={len(tags)} details={len(item.get('additional_details') or [])} slug={slug}"})

    # 7 · private data and language
    hay = (str(item.get("title") or "") + " " + text + " " + " ".join(tags)).lower()
    leaked = [tok for tok in PRIVATE_TOKENS if tok.lower() in hay]
    ascii_ratio = sum(1 for ch in text if ord(ch) < 128) / max(1, len(text))
    lang_ok = ascii_ratio > 0.9
    checks.append({"id": "privacy_language", "label": "개인정보 0건 · 영어 본문", "weight": 10,
                   "ok": (not leaked) and lang_ok,
                   "got": ("유출: " + ", ".join(leaked)) if leaked else f"영문 비율 {ascii_ratio:.0%}"})

    score = sum(c["weight"] for c in checks if c["ok"])
    failed = [c["label"] for c in checks if not c["ok"]]
    return {"ok": not failed, "id": item.get("id"), "title": item.get("title"), "score": score,
            "max_score": 100, "checks": checks, "missing": failed, "desc_chars": len(text)}


# ── publish ────────────────────────────────────────────────────────────────
def publish(item: dict, dry: bool = False) -> dict:
    tok = GP.token()
    if not tok:
        return {"ok": False, "error": "GUMROAD_ACCESS_TOKEN 없음"}
    uploaded = []
    if dry:
        return {"ok": True, "dry": True, "files": [os.path.basename(GP._abs(f)) for f in item["files"]]}

    for rel in item["files"]:
        path = GP._abs(rel)
        up = GP.upload_file(tok, path)
        if not up.get("ok"):
            return {"ok": False, "error": f"upload {os.path.basename(path)}: {up.get('error')}",
                    "uploaded": uploaded}
        uploaded.append({"file": os.path.basename(path), "url": up.get("file_url", ""), "size": up.get("size")})

    fields = [
        ("access_token", tok),
        ("native_type", "digital"),
        ("name", item["title"]),
        ("price", str(int(item["price_cents"]))),
        ("price_currency_type", item.get("currency") or "usd"),
        ("custom_permalink", item.get("slug") or ""),
        ("published", "true"),
        ("description", item.get("description_html") or ""),
    ]
    for f in uploaded:
        fields.append(("files[][url]", f["url"]))
    for d in item.get("additional_details") or []:
        if d.get("name"):
            fields.append(("additional_details[][name]", str(d["name"])))
            fields.append(("additional_details[][value]", str(d.get("value") or "")))
    for tag in item.get("tags") or []:
        fields.append(("tags[]", str(tag)))

    res = GP.api_post("/products", fields, timeout=120)
    if not res.get("success"):
        return {"ok": False, "error": "product: " + str(res.get("message") or res)[:300], "uploaded": uploaded}
    prod = res.get("product") or {}
    pid = prod.get("id", "")
    url = prod.get("short_url") or ""
    if prod and not prod.get("published") and pid:
        en = GP.api_put(f"/products/{pid}/enable", [("access_token", tok)])
        if en.get("success"):
            prod = en.get("product") or prod
            url = prod.get("short_url") or url
        else:
            # 가장 흔한 원인: 계정에 결제(카드/PayPal) 미연결. 상태를 그대로 보고한다.
            pub_err = str(en.get("message") or en)[:200]
        pub_err = ""  if prod.get("published") else str(en.get("message") or "")[:200]
    else:
        pub_err = ""

    imgs = {"covers_added": 0, "thumbnail": False, "errors": []}
    if pid:
        imgs = GP.attach_listing_images(tok, pid, item, rebuild=False)

    chk = GP.get_product(tok, pid).get("product") or {}
    return {"ok": bool(url) and bool(chk.get("published", prod.get("published"))),
            "url": chk.get("short_url") or url, "product_id": pid,
            "published": bool(chk.get("published")),
            "price": chk.get("price"), "currency": chk.get("currency_code") or chk.get("currency"),
            "covers_total": len(chk.get("covers") or []), "thumbnail": bool(chk.get("thumbnail_url")),
            "desc_chars": len(strip_html(chk.get("description") or "")),
            "publish_error": pub_err, "warning": res.get("warning") or "",
            "files_uploaded": len(uploaded), "image_errors": imgs.get("errors", []),
            "covers_added": imgs.get("covers_added"), "thumbnail_set": imgs.get("thumbnail")}


def main() -> int:
    ap = argparse.ArgumentParser(description="English Gumroad listing gate + publisher")
    ap.add_argument("--item", help="listing.json 경로")
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--verify", help="product_id 로 게시 상태 재확인")
    a = ap.parse_args()

    if a.verify:
        tok = GP.token()
        p = GP.get_product(tok, a.verify).get("product") or {}
        print(json.dumps({"ok": bool(p), "name": p.get("name"), "published": p.get("published"),
                          "url": p.get("short_url"), "price": p.get("price"),
                          "currency": p.get("currency_code") or p.get("currency"),
                          "covers": len(p.get("covers") or []), "thumbnail_url": p.get("thumbnail_url"),
                          "desc_chars": len(strip_html(p.get("description") or "")),
                          "files": [(f.get("name"), f.get("size")) for f in (p.get("files") or [])],
                          "tags": p.get("tags"), "additional_details": len(p.get("additional_details") or [])},
                         ensure_ascii=False, indent=1))
        return 0

    if not a.item:
        ap.print_help()
        return 2
    item = load(GP._abs(a.item))
    g = gate(item)

    if a.gate or not a.publish:
        log = load(GATE_LOG) if os.path.exists(GATE_LOG) else {"items": []}
        log.setdefault("items", []).insert(0, g)
        log["items"] = log["items"][:50]
        save(GATE_LOG, log)
        print(json.dumps(g, ensure_ascii=False, indent=1))
        return 0 if g["ok"] else 1

    if not g["ok"]:
        print(json.dumps({"ok": False, "error": "게이트 미달 — 게시하지 않음", "missing": g["missing"]},
                         ensure_ascii=False, indent=1))
        return 1

    r = publish(item, dry=a.dry)
    log = load(PUB_LOG) if os.path.exists(PUB_LOG) else {"items": []}
    rec = {"at": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
           "id": item.get("id"), "title": item.get("title"), "gate_score": g["score"],
           "dry": bool(a.dry), **r}
    log.setdefault("items", []).insert(0, rec)
    log["items"] = log["items"][:50]
    save(PUB_LOG, log)
    print(json.dumps(rec, ensure_ascii=False, indent=1))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
