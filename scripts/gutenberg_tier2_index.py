#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tier 2 — 구텐베르크 전권(약 7.8만 권) 경량 카탈로그 인덱스 (주 1회 · 0원 · 무인).

설계 원칙 (2027-01-02 지시: "구텐베르크 책 전부 내도서관 입점")
  ① GitHub Pages 1GB 한도 회피 — 원문·표지를 저장하지 않는다. **색인만** 저장(주 1회 갱신).
     리더는 Gutendex/공식 Project Gutenberg 미러로 '실시간 연결'(링크·온디맨드)만 한다.
  ② 비용 0원 — 공식 카탈로그 CSV 1개(`pg_catalog.csv`, 약 21MB)만 회차당 1회 내려받는다.
     (Gutendex 전체 페이지 크롤 = 2,495쪽이라 금지. 필요할 때 책 1권씩만 온디맨드 조회)
  ③ 예절 — 회차당 HTTP 요청 1회(단일 파일), 전용 User-Agent("HaebomLibraryIndexer/1.0"), 간격·타임아웃 준수.
     'Pickle' 문자열은 User-Agent 어디에도 쓰지 않는다.
  ④ 권리 구분 메타 필수 — 미국 / 한국 권리를 따로 적는다.
       us : Project Gutenberg 수록 = 미국 퍼블릭 도메인 전제(PG 정책) → "pg_pd"
       kr : 저자 사망연도 + 70년(대한민국 life+70, 기준연도 2027 → 사망 1956년 이하) → 1(pd) / 0(미확인·주의)
     kr=0 인 책은 '한국 서비스 전체 열람'이 아니라 '출처 링크만'으로 표시해야 한다.
  ⑤ 색인 레코드는 짧은 배열: [id, title, author, death_year, kr, lang, subjects]
     (필드 순서는 manifest.json 의 fields 에 적는다. id → https://www.gutenberg.org/ebooks/{id},
      원문 → https://www.gutenberg.org/cache/epub/{id}/pg{id}.txt, Gutendex → https://gutendex.com/books/{id}/)

사용
  python3 scripts/gutenberg_tier2_index.py --out data/pg-index --library-repo build/haebom-library
  python3 scripts/gutenberg_tier2_index.py --csv /path/pg_catalog.csv --out /tmp/pg-index --limit 5000
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
CURRENT_YEAR = 2027
KR_LIFE_PLUS = 70
CSV_URL = "https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv"
UA = "HaebomLibraryIndexer/1.0 (https://wewinjps.github.io/haebom-library/; weekly catalog index)"
SHARD_SIZE = 1500
FIELDS = ["id", "title", "author", "death_year", "kr_pd", "lang", "subjects"]
MAX_TITLE = 220
MAX_SUBJ = 160
MAX_AUTH = 90


def now_iso():
    return datetime.now(KST).isoformat(timespec="seconds")


def fetch_csv(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/csv,*/*"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    return data, round(time.time() - t0, 2)


def death_year(authors):
    """'Gaskell, Elizabeth Cleghorn, 1810-1865' → 1865 (여러 저자면 최댓값=가장 늦게 사망)."""
    ys = re.findall(r"\b(1[4-9]\d{2}|20[0-2]\d)\s*[-–]\s*(1[4-9]\d{2}|20[0-2]\d)\b", authors or "")
    if not ys:
        return None
    return max(int(b) for _a, b in ys)


def author_short(authors):
    """'Gaskell, Elizabeth Cleghorn, 1810-1865' → 'Elizabeth Cleghorn Gaskell' (첫 저자만, 연도 제거)."""
    if not authors:
        return ""
    first = authors.split(";")[0].strip()
    first = re.sub(r",?\s*(1[4-9]\d{2}|20[0-2]\d)\s*[-–]?\s*(1[4-9]\d{2}|20[0-2]\d)?\s*$", "", first).strip().rstrip(",")
    if "," in first:
        last, given = [x.strip() for x in first.split(",", 1)]
        first = (given + " " + last).strip() or last
    return first[:MAX_AUTH]


def build(csv_bytes, limit=0):
    text = csv_bytes.decode("utf-8", "ignore")
    rows = csv.DictReader(io.StringIO(text))
    recs = []
    for r in rows:
        if (r.get("Type") or "").strip() != "Text":
            continue
        tid = str(r.get("Text#") or "").strip()
        if not tid.isdigit():
            continue
        langs = [x.strip() for x in (r.get("Language") or "").split(";") if x.strip()] or ["unknown"]
        dy = death_year(r.get("Authors") or "")
        kr = 1 if (dy is not None and dy <= CURRENT_YEAR - KR_LIFE_PLUS - 1) else 0
        subj = re.sub(r"\s+", " ", r.get("Subjects") or "").strip()[:MAX_SUBJ]
        rec = [int(tid), re.sub(r"\s+", " ", r.get("Title") or "").strip()[:MAX_TITLE],
               author_short(r.get("Authors") or ""), dy, kr, langs[0], subj]
        recs.append(rec)
        if limit and len(recs) >= limit:
            break
    recs.sort(key=lambda x: x[0])
    return recs


def write_index(recs, out_dir, source_bytes=0, source_seconds=0.0, csv_sha=""):
    shards_dir = os.path.join(out_dir, "shards")
    os.makedirs(shards_dir, exist_ok=True)
    for f in os.listdir(shards_dir):                          # 옛 샤드 정리(주 1회 전체 교체)
        if f.startswith("pg-") and f.endswith(".json"):
            os.remove(os.path.join(shards_dir, f))
    by_lang = {}
    for rec in recs:
        by_lang.setdefault(rec[5] or "unknown", []).append(rec)
    shards, total_bytes = [], 0
    for lang in sorted(by_lang, key=lambda l: (-len(by_lang[l]), l)):
        items = by_lang[lang]
        for k in range(0, len(items), SHARD_SIZE):
            chunk = items[k:k + SHARD_SIZE]
            name = f"pg-{re.sub(r'[^a-z0-9]+', '', lang.lower()) or 'xx'}-{(k // SHARD_SIZE) + 1:02d}.json"
            p = os.path.join(shards_dir, name)
            with open(p, "w", encoding="utf-8") as fo:
                json.dump(chunk, fo, ensure_ascii=False, separators=(",", ":"))
            total_bytes += os.path.getsize(p)
            shards.append({"lang": lang, "file": f"shards/{name}", "count": len(chunk),
                           "kr_pd": sum(1 for x in chunk if x[4] == 1)})
    manifest = {
        "schema": 1, "site": "haebom-library", "tier": "tier2-gutenberg-all",
        "generated_at": now_iso(), "source": CSV_URL, "source_bytes": source_bytes,
        "source_seconds": source_seconds, "source_sha256": csv_sha[:16],
        "fields": FIELDS, "shard_size": SHARD_SIZE,
        "counts": {"books": len(recs), "languages": len(by_lang),
                   "kr_pd": sum(1 for x in recs if x[4] == 1),
                   "kr_check": sum(1 for x in recs if x[4] == 0)},
        "rights_rule": {
            "us": "Project Gutenberg 수록 = 미국 퍼블릭 도메인 전제(PG 정책). 별도 표기 없음.",
            "kr": f"kr_pd=1: 저자 사망연도 + {KR_LIFE_PLUS}년 만료(사망 {CURRENT_YEAR - KR_LIFE_PLUS - 1}년 이하, {CURRENT_YEAR} 기준). "
                  "kr_pd=0: 사망연도 미상 또는 만료 전 — 한국에서는 출처 링크만 표시(전체 열람 금지).",
        },
        "reader": {
            "ebook_page": "https://www.gutenberg.org/ebooks/{id}",
            "plain_text": "https://www.gutenberg.org/cache/epub/{id}/pg{id}.txt",
            "gutendex": "https://gutendex.com/books/{id}/",
            "note": "원문은 저장소에 넣지 않는다. 읽기 화면에서 위 주소로 온디맨드 연결(0원).",
        },
        "etiquette": "주 1회 CSV 1회 요청 · User-Agent HaebomLibraryIndexer/1.0 · 개별 책 크롤 없음",
        "total_index_bytes": total_bytes,
        "shards": shards,
    }
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as fo:
        json.dump(manifest, fo, ensure_ascii=False, indent=1)
        fo.write("\n")
    manifest["_manifest_bytes"] = os.path.getsize(os.path.join(out_dir, "manifest.json"))
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description="Tier 2 구텐베르크 전권 경량 색인(주 1회)")
    ap.add_argument("--csv", default="", help="로컬 pg_catalog.csv(테스트용)")
    ap.add_argument("--out", default="data/pg-index")
    ap.add_argument("--library-repo", default="", help="haebom-library 클론이 있으면 <repo>/data/pg-index 에 기록")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args(argv)

    t0 = time.time()
    if a.csv:
        raw = open(a.csv, "rb").read()
        secs = 0.0
    else:
        raw, secs = fetch_csv(CSV_URL)
    recs = build(raw, limit=a.limit)
    out = os.path.join(a.library_repo, "data", "pg-index") if a.library_repo else a.out
    os.makedirs(out, exist_ok=True)
    m = write_index(recs, out, source_bytes=len(raw), source_seconds=secs,
                    csv_sha=__import__("hashlib").sha256(raw).hexdigest())
    print(json.dumps({"ok": True, "out": out, "books": m["counts"]["books"], "languages": m["counts"]["languages"],
                      "kr_pd": m["counts"]["kr_pd"], "kr_check": m["counts"]["kr_check"],
                      "shards": len(m["shards"]), "index_bytes": m["total_index_bytes"],
                      "manifest_bytes": m["_manifest_bytes"], "source_bytes": len(raw),
                      "elapsed_s": round(time.time() - t0, 2)}, ensure_ascii=False, indent=1))
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a", encoding="utf-8") as f:
            f.write(f"books={m['counts']['books']}\nshards={len(m['shards'])}\nindex_bytes={m['total_index_bytes']}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
