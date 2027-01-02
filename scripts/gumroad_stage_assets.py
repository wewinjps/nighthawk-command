#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gumroad 큐 자산 스테이징 — GitHub Actions 러너에서 상품 원본을 gumroad_publish.py 가 읽는
`WS/products/...` 경로에 실제로 놓는다.

왜 필요한가 (2027-01-02 실측)
  · scripts/gumroad_publish.py 와 scripts/ebook_gate.py 는 상품 파일을
      WS = <저장소 루트>/../..   (로컬에서는 /workspace, Actions 에서는 /home/runner/work)
    기준의 `products/...` 경로에서 읽는다.
  · 그런데 GitHub Actions 체크아웃에는 `products/` 가 없다(저장소 밖 로컬 폴더).
    저장소 안에는 `assets/classics/<slug>/book[_en].pdf|epub`, 표지·미리보기·썸네일,
    `assets/audio/<slug>/<lang>/*.mp3` 만 있다.
  · 따라서 발행 전에 이 스크립트가 저장소 자산 → WS/products 로 **이름을 맞춰 복사**하고,
    오디오가 있으면 오디오북 ZIP 도 즉석에서 만든다(소스·비밀값은 밖으로 나가지 않는다).

모드
  · in_repo   : queue 항목의 파일 경로가 저장소 `assets/classics/<slug>/` 로 설명되는 기존 고전 에디션.
                (gb-walden-en, gb-meditations-en 처럼 assets/classics 에 원본이 있는 항목)
  · library_edition : `asset_mode == "library_edition"` 인 신규 수화 항목.
                저장소에 `scripts/build_library_edition.py` 가 있으면 그것을 호출해
                무료 도서관 reader JSON(공개)으로 PDF·EPUB·표지를 만들어 스테이징한다.
                없으면 blocked 로 보고한다(거짓 발행 금지).

사용
  python3 scripts/gumroad_stage_assets.py --max 2 --report data/gumroad-stage.json
  python3 scripts/gumroad_stage_assets.py --dry --report /tmp/stage.json      # 파일 복사 없이 계획만

환경
  HAEBOM_WS   상품 원본 루트(기본: 저장소 루트의 두 단계 위)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
WS = os.path.abspath(os.environ.get("HAEBOM_WS") or os.path.join(ROOT, "..", ".."))
QUEUE = os.path.join(DATA, "gumroad-queue.json")
LOG = os.path.join(DATA, "gumroad-publish.json")
ASSETS_CLASSICS = os.path.join(ROOT, "assets", "classics")
ASSETS_AUDIO = os.path.join(ROOT, "assets", "audio")


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def _save(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def _abs(path):
    if not path:
        return ""
    return path if os.path.isabs(path) else os.path.join(WS, path)


def done_ids(log):
    out = {}
    for i in (log.get("items") or []):
        if i.get("ok") and not i.get("dry") and i.get("op") != "enhance" and i.get("id"):
            out.setdefault(str(i["id"]), i.get("product_id") or "")
    return out


def _copy(src, dst_rel, dry):
    dst = _abs(dst_rel)
    if not src or not os.path.isfile(src):
        return False, f"원본 없음: {src}"
    if dry:
        return True, f"(dry) {src} → {dst}"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copy2(src, dst)
    return True, f"{os.path.getsize(dst) // 1024}KB"


def _build_audiobook_zip(slug, lang, item, dry):
    """assets/audio/<slug>/<lang>/*.mp3 → WS/<bundle_zip> (classics_engine 과 같은 구조)."""
    zip_rel = item.get("bundle_zip") or ""
    if not zip_rel:
        return False, "bundle_zip 미지정"
    zip_abs = _abs(zip_rel)
    if os.path.isfile(zip_abs) and os.path.getsize(zip_abs) > 1_000_000:
        return True, f"기존 ZIP {os.path.getsize(zip_abs) // 1024}KB"
    cand = [os.path.join(ASSETS_AUDIO, slug, lang), os.path.join(ASSETS_AUDIO, slug)]
    audio_dir = next((d for d in cand if os.path.isdir(d) and any(f.endswith(".mp3") for f in os.listdir(d))), "")
    if not audio_dir:
        return False, f"오디오 없음(assets/audio/{slug}/)"
    mp3s = sorted(f for f in os.listdir(audio_dir) if f.endswith(".mp3"))
    if len(mp3s) < 3:
        return False, f"오디오 트랙 부족({len(mp3s)})"
    assets_dir = os.path.join(ASSETS_CLASSICS, slug)
    pdf_abs, epub_abs = _abs(item.get("file") or ""), _abs(item.get("epub") or "")
    cover_abs = os.path.join(assets_dir, "cover.jpg")
    man = _load(os.path.join(assets_dir, "manifest.json"), {})
    title = (man.get("title_ko") or man.get("title_en") or item.get("title") or slug)
    root_name = ("『%s』-오디오북" % title) if lang == "ko" else ("%s - Audiobook (English Edition)" % title)
    if dry:
        return True, f"(dry) ZIP 예정 {len(mp3s)}트랙 → {zip_abs}"
    os.makedirs(os.path.dirname(zip_abs), exist_ok=True)
    with zipfile.ZipFile(zip_abs, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        if os.path.isfile(pdf_abs):
            z.write(pdf_abs, root_name + "/" + os.path.basename(pdf_abs))
        if os.path.isfile(epub_abs):
            z.write(epub_abs, root_name + "/" + os.path.basename(epub_abs))
        if os.path.isfile(cover_abs):
            z.write(cover_abs, root_name + "/cover.jpg")
        for fn in mp3s:
            z.write(os.path.join(audio_dir, fn), root_name + "/audio/" + fn)
    return True, f"ZIP 생성 {os.path.getsize(zip_abs) // 1024}KB · {len(mp3s)}트랙"


def stage_in_repo(item, dry):
    slug = str(item.get("slug") or "")
    lang = str(item.get("lang") or "en")
    assets_dir = os.path.join(ASSETS_CLASSICS, slug)
    if not os.path.isdir(assets_dir):
        return {"mode": "in_repo", "ok": False, "errors": [f"assets/classics/{slug} 없음"], "notes": []}
    build = _load(os.path.join(assets_dir, "build.json"), {})
    # 에디션 파일명: build.json 의 edition_pdf/edition_epub 우선, 없으면 book_<lang>.pdf / book.pdf
    pdf_cands = [build.get("edition_pdf"), f"book_{lang}.pdf", "book.pdf"]
    epub_cands = [build.get("edition_epub"), f"book_{lang}.epub", "book.epub"]
    pdf_src = next((os.path.join(assets_dir, f) for f in pdf_cands if f and os.path.isfile(os.path.join(assets_dir, f))), "")
    epub_src = next((os.path.join(assets_dir, f) for f in epub_cands if f and os.path.isfile(os.path.join(assets_dir, f))), "")
    errors, notes = [], []
    if not pdf_src:
        errors.append("PDF 자산 없음")
    if not epub_src:
        errors.append("EPUB 자산 없음")
    required = [(pdf_src, item.get("file") or "")]
    if item.get("epub"):
        required.append((epub_src, item.get("epub")))
    covs = [c for c in (item.get("cover_images") or []) if c]
    for rel in covs:
        required.append((os.path.join(assets_dir, os.path.basename(rel)), rel))
    if item.get("thumbnail_image"):
        required.append((os.path.join(assets_dir, os.path.basename(item["thumbnail_image"])), item["thumbnail_image"]))
    for src, rel in required:
        if not rel:
            continue
        ok, msg = _copy(src, rel, dry)
        if not ok:
            errors.append(msg)
        else:
            notes.append(f"{os.path.basename(rel)} ← {msg}")
    # 추가 파일(EPUB 외 ZIP)
    for ep in (item.get("extra_files") or []):
        if ep.lower().endswith(".epub"):
            ok, msg = _copy(epub_src, ep, dry)
            if not ok:
                errors.append(msg)
        elif ep.lower().endswith(".zip"):
            ok, msg = _build_audiobook_zip(slug, lang, item, dry)
            (notes if ok else notes).append(f"audio.zip: {msg}")
    # 치명적 오류(없어도 발행 가능한 ZIP 은 경고만)
    fatal = [e for e in errors if "PDF" in e or "EPUB" in e or "cover" in e.lower()]
    return {"mode": "in_repo", "ok": not fatal, "errors": errors, "notes": notes,
            "has_audio_zip": any("ZIP" in n for n in notes)}


def stage_library_edition(item, dry):
    builder = os.path.join(HERE, "build_library_edition.py")
    if not os.path.isfile(builder):
        return {"mode": "library_edition", "ok": False,
                "errors": ["scripts/build_library_edition.py 없음 — 에디션 빌더 이관 전(blocked)"], "notes": []}
    cmd = [sys.executable, builder]
    if dry:
        cmd.append("--dry")
    cmd += ["--item-json", json.dumps(item, ensure_ascii=False)]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except Exception as e:                                   # noqa: BLE001
        return {"mode": "library_edition", "ok": False, "errors": [f"builder 실행 실패: {e}"], "notes": []}
    if p.returncode != 0:
        return {"mode": "library_edition", "ok": False,
                "errors": [f"builder rc={p.returncode}: {(p.stderr or p.stdout or '')[-300:]}"], "notes": []}
    return {"mode": "library_edition", "ok": True, "errors": [], "notes": [p.stdout.strip()[-300:]]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Gumroad 큐 자산을 WS/products 로 스테이징")
    ap.add_argument("--queue", default=QUEUE)
    ap.add_argument("--log", default=LOG)
    ap.add_argument("--report", default=os.path.join(DATA, "gumroad-stage.json"))
    ap.add_argument("--max", type=int, default=2, help="이번 회차 스테이징 후보 상한(큐 순서)")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)

    q = _load(a.queue, {"items": []})
    done = done_ids(_load(a.log, {"items": []}))
    cands = [x for x in (q.get("items") or []) if str(x.get("id")) not in done][: max(1, a.max)]

    staged, blocked, detail = [], {}, {}
    for it in cands:
        iid = str(it.get("id"))
        mode = str(it.get("asset_mode") or "in_repo")
        r = stage_library_edition(it, a.dry) if mode == "library_edition" else stage_in_repo(it, a.dry)
        detail[iid] = r
        if r.get("ok"):
            staged.append(iid)
        else:
            blocked[iid] = r.get("errors") or ["unknown"]
        print(f"[stage] {iid} ({mode}) → {'STAGED' if r.get('ok') else 'BLOCKED'}")
        for n in r.get("notes") or []:
            print("   ·", n)
        for e in r.get("errors") or []:
            print("   !", e)

    out = {"at": _now(), "ws": WS, "dry": a.dry, "staged": staged, "blocked": blocked, "detail": detail}
    if a.report:
        _save(a.report, out)
    print(f"[stage] staged={len(staged)} blocked={len(blocked)} → {a.report}")
    return 0


def _now():
    from datetime import datetime, timedelta, timezone
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


if __name__ == "__main__":
    raise SystemExit(main())
