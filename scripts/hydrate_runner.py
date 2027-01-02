#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tier 1 수화 러너 (초안 · 2027-01-02) — 제미나이 Batch_01~69 압축팩을 나이트·새벽(GitHub Actions)에서
무인으로 수화·게이트·적재하는 파이프라인. 비밀값은 환경변수로만 읽고 로그·저장소에 쓰지 않는다. 비용 0원.

  run   : 압축팩 확보(릴리스 미러 / Drive / 로컬폴더) → manifest 파싱 → 4중 중복·권리·브랜드 게이트
          → Project Gutenberg 원문 수화(1.5초 간격·전용 UA) → 콘텐츠 게이트 → state.json 영속 + 산출물 생성
  apply : run 산출물을 haebom-library(한국어 우선 도서관) / haebom-books(글로벌 허브) / gumroad-queue.json
          에 멱등하게 반영한다(이미 있는 id 는 건너뜀 → 병렬 작업과 충돌해도 안전).

산출물 디렉터리(<out>/<edition>/)
  report.json            이번 회차 결과 요약(배치·책 상태·사유)
  library-entries.json   [ko]     haebom-library 카탈로그 항목 + reader JSON(블록)
  hub-entries.json       [global] haebom-books 허브 항목
  queue-items.json       [global] nighthawk data/gumroad-queue.json 에 넣을 항목(gate_profile=classics)
  covers/<id>.jpg        표지(생성 가능 시)

사용 예
  python3 scripts/hydrate_runner.py run --edition ko --source dir \
      --dir work/gemini-hydration-ko/zips --max-batches 1 --no-fetch --out build/hydrate
  python3 scripts/hydrate_runner.py run --edition global --source release \
      --max-batches 3 --delay 1.5 --out build/hydrate --state data/gemini-hydrate-state-global.json
  python3 scripts/hydrate_runner.py apply --edition ko --out build/hydrate \
      --library-repo build/haebom-library --state data/gemini-hydrate-state-ko.json
  python3 scripts/hydrate_runner.py apply --edition global --out build/hydrate \
      --hub-repo build/haebom-books --queue data/gumroad-queue.json --state data/gemini-hydrate-state-global.json

종료 코드: 0 정상 / 2 수화 소스 사용 불가(권한·파일 없음 — 지시문 출력) / 1 내부 오류
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KST = timezone(timedelta(hours=9))
CURRENT_YEAR = 2027

USER_AGENT = "HaebomLibraryHydrator/1.0 (https://wewinjps.github.io/haebom-library/; public-domain curation)"
BATCH_NAME = {
    "ko": "Haebom_B_KO_Library_Batch_{n:02d}_package.zip",
    "global": "Haebom_A_Hydrated_Batch_{n:02d}_package.zip",
}
MAX_BATCH = 69

BANNED = [
    "moneyarchivelab", "머니아카이브랩", "꿀팁노트", "웹툴마켓", "해봄스튜디오", "haebom studio",
    "장평세", "9101-3262", "wewinjps@", "서대구로", "위즈덤", "349-0206", "7000-1858",
]
PLACEHOLDERS = ["HYDRATION_REQUIRED", "PENDING_LOCAL_FETCH", "$0.00"]


# ── 공통 ──────────────────────────────────────────────────────────────────────
def now_iso():
    return datetime.now(KST).isoformat(timespec="seconds")


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                        # noqa: BLE001
        return default


def save(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def norm_text(s):
    # 주의: NFKD 는 한글 음절을 자모로 분해해 '가-힣' 필터가 전부 지운다 → NFC 사용.
    s = unicodedata.normalize("NFC", str(s or "")).lower()
    s = re.sub(r"[^0-9a-z가-힣]+", "", s)
    return s


def parse_pg_id(*vals):
    for v in vals:
        if isinstance(v, int) and v > 0:
            return v
        if isinstance(v, str):
            m = re.search(r"gutenberg\.org/(?:ebooks|etext|cache/epub)/(\d+)", v)
            if m:
                return int(m.group(1))
            if v.strip().isdigit():
                return int(v.strip())
    return None


def parse_year(v):
    if isinstance(v, int) and 1400 <= v <= 2100:
        return v
    m = re.search(r"(1[4-9]\d{2}|20[0-2]\d)", str(v or ""))
    return int(m.group(1)) if m else None


def death_year(manifest_book, meta):
    """author_death_date / author_lifespan("1815-1882") / author_dates 에서 사망연도."""
    for src in (meta or {}, manifest_book or {}):
        for k in ("author_death_date", "death_date"):
            y = parse_year(src.get(k))
            if y:
                return y
        for k in ("author_lifespan", "author_years", "author_dates", "author_life"):
            v = str(src.get(k) or "")
            ys = re.findall(r"(1[4-9]\d{2}|20[0-2]\d)", v)
            if len(ys) >= 2:
                return int(ys[1])
    return None


def price_cents_from(v, default=499):
    if isinstance(v, (int, float)) and v > 0:
        c = int(round(v * 100)) if v < 100 else int(v)
        return c if 299 <= c <= 999 else default
    m = re.search(r"(\d+(?:\.\d+)?)", str(v or ""))
    if not m:
        return default
    x = float(m.group(1))
    c = int(round(x * 100)) if x < 100 else int(x)
    return c if 299 <= c <= 999 else default


# ── 소스 확보 ────────────────────────────────────────────────────────────────
class SourceUnavailable(RuntimeError):
    pass


def _http_get(url, headers=None, timeout=60, limit=None):
    h = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(limit) if limit else r.read()
    return r.status, data


def _refresh_google_token():
    """Drive 용 refresh token → access token. 부여된 scope 를 반드시 확인한다(blogger 단독이면 거부)."""
    rt = (os.environ.get("GOOGLE_DRIVE_REFRESH_TOKEN") or os.environ.get("GOOGLE_REFRESH_TOKEN") or "").strip()
    cid = (os.environ.get("GOOGLE_CLIENT_ID") or os.environ.get("YOUTUBE_CLIENT_ID") or "").strip()
    csec = (os.environ.get("GOOGLE_CLIENT_SECRET") or os.environ.get("YOUTUBE_CLIENT_SECRET") or "").strip()
    if not (rt and cid and csec):
        raise SourceUnavailable("GOOGLE_DRIVE_REFRESH_TOKEN/GOOGLE_REFRESH_TOKEN·클라이언트가 없습니다")
    body = urllib.parse.urlencode({"client_id": cid, "client_secret": csec,
                                   "refresh_token": rt, "grant_type": "refresh_token"}).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=body, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read().decode("utf-8", "ignore"))
    except urllib.error.HTTPError as e:
        raise SourceUnavailable(f"Google OAuth refresh HTTP {e.code}") from e
    except Exception as e:                                   # noqa: BLE001
        raise SourceUnavailable(f"Google OAuth refresh 실패: {type(e).__name__}") from e
    scopes = set((d.get("scope") or "").split())
    if not any(s in scopes for s in ("https://www.googleapis.com/auth/drive.readonly", "https://www.googleapis.com/auth/drive")):
        raise SourceUnavailable(
            "SCOPE_MISSING:drive.readonly — 현재 GOOGLE_REFRESH_TOKEN scope 는 "
            f"{sorted(scopes) or '없음'} 뿐입니다. drive.readonly 를 추가한 새 refresh token(비밀 이름 "
            "GOOGLE_DRIVE_REFRESH_TOKEN)을 등록하거나, 배치 zip 을 릴리스 미러(--source release)에 올리세요.")
    return d.get("access_token") or ""


def _drive_list(token, name_contains):
    out, page = [], ""
    while True:
        q = f"name contains '{name_contains}' and mimeType='application/zip' and trashed=false"
        url = ("https://www.googleapis.com/drive/v3/files?" + urllib.parse.urlencode(
            {"q": q, "pageSize": "100", "fields": "nextPageToken,files(id,name,size)", "pageToken": page}))
        st, data = _http_get(url, headers={"Authorization": "Bearer " + token}, timeout=40)
        d = json.loads(data.decode("utf-8", "ignore"))
        out += d.get("files") or []
        page = d.get("nextPageToken") or ""
        if not page:
            break
    return out


def _drive_download(token, file_id):
    url = f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media"
    st, data = _http_get(url, headers={"Authorization": "Bearer " + token}, timeout=120)
    return data


def _release_assets(repo, tag):
    tok = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
    url = f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
    h = {"Accept": "application/vnd.github+json"}
    if tok:
        h["Authorization"] = "Bearer " + tok
    try:
        st, data = _http_get(url, headers=h, timeout=40)
    except urllib.error.HTTPError as e:
        raise SourceUnavailable(f"릴리스 미러 없음({repo}@{tag}) HTTP {e.code}") from e
    d = json.loads(data.decode("utf-8", "ignore"))
    return {a["name"]: a for a in (d.get("assets") or [])}


def _release_download(repo, asset):
    tok = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
    h = {"Accept": "application/octet-stream"}
    if tok:
        h["Authorization"] = "Bearer " + tok
    api_url = asset.get("url") or f"https://api.github.com/repos/{repo}/releases/assets/{asset.get('id')}"
    try:
        st, data = _http_get(api_url, headers=h, timeout=120)
        return data
    except urllib.error.HTTPError:
        # 브라우저 다운로드 URL(공개 저장소) 폴백
        st, data = _http_get(asset["browser_download_url"], timeout=120)
        return data


class Source:
    """edition·소스별로 배치 zip(bytes)을 돌려주는 어댑터."""

    def __init__(self, kind, edition, args):
        self.kind, self.edition, self.args = kind, edition, args
        self._drive_cache = None
        self._release_cache = None

    def _pattern_token(self):
        return "Haebom_B_KO_Library_Batch_" if self.edition == "ko" else "Haebom_A_Hydrated_Batch_"

    def batch_name(self, n):
        return BATCH_NAME[self.edition].format(n=n)

    def get(self, n):
        name = self.batch_name(n)
        if self.kind == "dir":
            p = os.path.join(self.args.dir, name)
            if not os.path.isfile(p):
                raise SourceUnavailable(f"폴더에 없음: {p}")
            return open(p, "rb").read()
        if self.kind == "release":
            if self._release_cache is None:
                self._release_cache = _release_assets(self.args.release_repo, self.args.release_tag)
            a = self._release_cache.get(name)
            if not a:
                raise SourceUnavailable(f"릴리스 미러에 없음: {name}")
            return _release_download(self.args.release_repo, a)
        if self.kind == "drive":
            if self._drive_cache is None:
                tok = _refresh_google_token()
                self._drive_cache = {f["name"]: f for f in _drive_list(tok, self._pattern_token())}
            f = self._drive_cache.get(name)
            if not f:
                raise SourceUnavailable(f"Drive 에 없음: {name}")
            return _drive_download(_refresh_google_token(), f["id"])
        raise SourceUnavailable(f"알 수 없는 소스: {self.kind}")


def pick_source(args):
    """auto: release → drive → dir 순. 사용 가능한 첫 소스를 돌려준다."""
    order = [args.source] if args.source != "auto" else ["release", "drive", "dir"]
    errors = []
    for k in order:
        if k == "dir" and not args.dir:
            errors.append("dir: --dir 없음")
            continue
        src = Source(k, args.edition, args)
        try:
            if k == "release":
                _release_assets(args.release_repo, args.release_tag)
            elif k == "drive":
                _refresh_google_token()
            return src
        except SourceUnavailable as e:
            errors.append(f"{k}: {e}")
    raise SourceUnavailable(" | ".join(errors))


# ── 압축팩 파싱 ──────────────────────────────────────────────────────────────
def parse_batch(zip_bytes, edition):
    """zip → {'manifest':..., 'books':[{id, ...meta merged...}]}"""
    z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    names = z.namelist()
    mname = next((n for n in names if n.endswith("manifest.json") and "/" not in n.strip("/")), None) or \
        next((n for n in names if n.endswith("manifest.json")), None)
    if not mname:
        raise ValueError("manifest.json 없음")
    manifest = json.loads(z.read(mname).decode("utf-8", "ignore"))
    meta_by_id, meta_by_dir = {}, {}
    for n in names:
        base = os.path.basename(n)
        if base in ("i18n_meta.json", "metadata.json"):
            try:
                d = json.loads(z.read(n).decode("utf-8", "ignore"))
            except Exception:                                # noqa: BLE001
                continue
            meta_by_id[str(d.get("id") or "")] = d
            meta_by_dir[n.split("/")[0]] = d
    books = []
    for b in (manifest.get("books") or []):
        bid = str(b.get("id") or "")
        meta = meta_by_id.get(bid) or {}
        if not meta:
            for dirname, d in meta_by_dir.items():
                if dirname.startswith(bid):
                    meta = d
                    break
        books.append({"manifest_book": b, "meta": meta, "id": bid})
    return {"manifest": manifest, "books": books, "meta_by_dir": meta_by_dir}


def book_view(item, edition):
    """KO/global 두 패키지 형식의 차이를 흡수해 공통 뷰로 만든다."""
    b, m = item["manifest_book"], item["meta"]
    locales = m.get("locales") if isinstance(m.get("locales"), dict) else {}
    ko = locales.get("ko") or {}
    en = locales.get("en") or {}
    pd = m.get("pd_clearance") if isinstance(m.get("pd_clearance"), dict) else {}
    ai = m.get("ai_disclosure_2026") or {}
    ai_ko = ai.get("ko") if isinstance(ai, dict) else ""
    ai_en = ai.get("en") if isinstance(ai, dict) else ""
    pg = parse_pg_id(pd.get("pg_id"), pd.get("source_url"), m.get("pd_source_url"), b.get("pd_source_url"),
                     b.get("pg_id"), m.get("pg_id"))
    title_en = str(m.get("title") or b.get("orig_title") or b.get("title") or "").strip()
    title_ko = str(m.get("ko_title") or b.get("ko_title") or ko.get("title") or title_en).strip()
    summary_ko = str(ko.get("summary") or b.get("summary_ko") or "").strip()
    summary_en = str(en.get("summary") or "").strip()
    author = str(m.get("author") or b.get("author") or "").strip()
    author_ko = str(ko.get("author") or "").strip()
    year = parse_year(m.get("first_publication_year")) or parse_year(m.get("year")) or parse_year(b.get("year"))
    chapters = b.get("chapters") or m.get("chapters_estimate") or m.get("chapters") or 0
    price_src = m.get("recommended_price_usd") or b.get("recommended_price_usd") or ""
    genre = str(m.get("genre") or "").strip()
    pd_status = str(pd.get("status") or b.get("pd_status") or m.get("pd_status") or "").strip()
    dy = death_year(b, m)
    us_pd = bool(pd.get("us_pre_1930_pd")) or year is not None and year <= CURRENT_YEAR - 96 or "PD_CLEARED" in pd_status.upper()
    kr_pd = bool(dy and dy <= CURRENT_YEAR - 71)
    return {
        "id": item["id"], "title_en": title_en, "title_ko": title_ko, "author": author, "author_ko": author_ko,
        "year": year, "chapters": int(chapters or 0), "genre": genre, "pg_id": pg, "pd_status": pd_status,
        "death_year": dy, "us_pd": bool(us_pd), "kr_pd": bool(kr_pd),
        "summary_ko": summary_ko, "summary_en": summary_en, "ai_ko": ai_ko or "", "ai_en": ai_en or "",
        "price_cents": price_cents_from(price_src), "dup_flag": str(b.get("duplicate_check") or ""),
        "status_raw": str(b.get("status") or m.get("full_text_status") or ""),
        "raw_banned": [w for w in BANNED if w in json.dumps([m, b], ensure_ascii=False).lower()],
    }


# ── 게이트 ───────────────────────────────────────────────────────────────────
def load_exclusions(path):
    d = load(path, {})
    titles = set()
    for k in ("titles_norm", "muse_102_titles_norm"):
        for t in (d.get(k) or []):
            titles.add(norm_text(t))
    for row in (d.get("muse_102") or []):
        if isinstance(row, dict):
            titles.add(norm_text(row.get("title")))
    return titles


def library_index(library_repo, catalog_path):
    """기존 도서관 카탈로그의 제목(정규화)과 id 집합."""
    cat = None
    if library_repo:
        cat = load(os.path.join(library_repo, "data", "catalog.json"), None)
    if cat is None and catalog_path:
        cat = load(catalog_path, None)
    titles, ids = set(), set()
    for b in ((cat or {}).get("books") or []):
        ids.add(str(b.get("id") or ""))
        for k in ("title", "title_en"):
            if b.get(k):
                titles.add(norm_text(b[k]))
    return titles, ids


def pre_gate(v, state, exclusions, lib_titles, pg_seen):
    """수화 전 게이트 → (verdict, reason). verdict: pass | reject | review"""
    if not v["id"] or not v["pg_id"]:
        return "review", "missing_id_or_pg"
    if v["raw_banned"]:
        return "reject", "brand_contamination:" + ",".join(v["raw_banned"][:3])
    if v["dup_flag"] and not v["dup_flag"].upper().startswith("PASS"):
        return "reject", f"manifest_dup_flag:{v['dup_flag'][:40]}"
    if str(v["id"]) in state.get("books", {}) and state["books"][str(v["id"])].get("status") == "gated":
        return "reject", "dup_state_gated"
    if v["pg_id"] in pg_seen or str(v["pg_id"]) in (state.get("pg_ids") or {}):
        return "reject", f"dup_pg:{v['pg_id']}"
    if exclusions and (norm_text(v["title_ko"]) in exclusions or norm_text(v["title_en"]) in exclusions):
        return "reject", "dup_muse_102"
    if lib_titles and (norm_text(v["title_en"]) in lib_titles or norm_text(v["title_ko"]) in lib_titles):
        return "reject", "dup_library_catalog"
    if "HOLD" in v["pd_status"].upper() or "MX_" in json.dumps(v.get("raw_banned")):
        return "reject", "rights_hold"
    if not v["us_pd"] and not v["kr_pd"]:
        return "review", f"rights_check:death={v['death_year']},year={v['year']}"
    return "pass", ""


# ── Gutenberg 수화 ───────────────────────────────────────────────────────────
PG_URLS = [
    "https://www.gutenberg.org/cache/epub/{pg}/pg{pg}.txt",
    "https://www.gutenberg.org/ebooks/{pg}.txt.utf-8",
    "https://www.gutenberg.org/files/{pg}/{pg}-0.txt",
    "https://www.gutenberg.org/files/{pg}/{pg}.txt",
]


def fetch_gutenberg(pg, delay, timeout):
    """순차·예절 간격으로 평문 원문을 받아 머리말/꼬리말을 떼고 돌려준다."""
    err = ""
    for i, tpl in enumerate(PG_URLS):
        url = tpl.format(pg=pg)
        try:
            if delay:
                time.sleep(delay)
            st, data = _http_get(url, headers={"Accept": "text/plain,*/*"}, timeout=timeout, limit=8 * 1024 * 1024)
            if len(data) < 10_000:
                err = f"too_small:{len(data)}"
                continue
            text = data.decode("utf-8", "replace")
            text = strip_pg_boilerplate(text)
            if len(text) < 10_000:
                err = "empty_after_strip"
                continue
            return {"ok": True, "url": url, "text": text, "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest()}
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
        except Exception as e:                               # noqa: BLE001
            err = f"{type(e).__name__}: {str(e)[:80]}"
    return {"ok": False, "error": err}


PG_CATALOG_URL = "https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv"


def lookup_gutendex(pg, delay, timeout, attempts=2):
    """Gutendex(0원 공개 API)에서 저자 사망연도·미국 PD 플래그를 보강한다.
    제미나이 압축팩 메타에 사망연도가 없는 경우(주로 KO 패키지) 한국 life+70 판정에 필요하다.
    Gutendex 는 가끔 느리다 → 2회 재시도, 그래도 실패하면 공식 pg_catalog.csv 폴백을 쓴다."""
    url = f"https://gutendex.com/books/{pg}/"
    err = ""
    for i in range(max(1, attempts)):
        try:
            if delay:
                time.sleep(delay)
            st, data = _http_get(url, headers={"Accept": "application/json"}, timeout=timeout)
            d = json.loads(data.decode("utf-8", "ignore"))
            deaths = [a.get("death_year") for a in (d.get("authors") or []) if isinstance(a.get("death_year"), int)]
            return {"ok": True, "death_year": max(deaths) if deaths else None, "copyright": d.get("copyright"),
                    "title": d.get("title") or "", "download_count": d.get("download_count")}
        except Exception as e:                               # noqa: BLE001
            err = f"{type(e).__name__}: {str(e)[:80]}"
            if i + 1 < attempts:
                time.sleep(0.8 * (i + 1))
    return {"ok": False, "error": err}


def catalog_death_map(timeout=90):
    """공식 pg_catalog.csv(21MB) → {pg_id: 사망연도}. 한 회차에 최대 1회만 내려받는다(0원·단일 요청).
    Authors 열 예: "Gaskell, Elizabeth Cleghorn, 1810-1865" → 1865."""
    import csv
    try:
        st, data = _http_get(PG_CATALOG_URL, headers={"Accept": "text/csv,*/*"}, timeout=timeout)
    except Exception:                                        # noqa: BLE001
        return {}
    out = {}
    for r in csv.DictReader(io.StringIO(data.decode("utf-8", "ignore"))):
        if (r.get("Type") or "") != "Text":
            continue
        tid = str(r.get("Text#") or "").strip()
        if not tid.isdigit():
            continue
        ys = re.findall(r"\b(1[4-9]\d{2}|20[0-2]\d)\s*[-–]\s*(1[4-9]\d{2}|20[0-2]\d)\b", r.get("Authors") or "")
        if ys:
            out[int(tid)] = max(int(b) for _a, b in ys)
    return out


def strip_pg_boilerplate(text):
    m = re.search(r"\*{3}\s*START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*?\*{3}", text, re.I | re.S)
    if m:
        text = text[m.end():]
    m = re.search(r"\*{3}\s*END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*?\*{3}", text, re.I | re.S)
    if m:
        text = text[:m.start()]
    return text.strip()


def split_chapters(text):
    """챕터 제목 정규식으로 나눈다. 실패하면 큰 덩어리(약 12,000자)로 나눈다."""
    lines = text.splitlines()
    idx = []
    rx = re.compile(r"^\s*(?:CHAPTER|Chapter|BOOK|Book|PART|Part)\s+(?:[IVXLC]+|\d+|[A-Za-z]+)\b.{0,80}$")
    for i, ln in enumerate(lines):
        if rx.match(ln) and len(ln.strip()) <= 90:
            idx.append(i)
    if len(idx) >= 3:
        out = []
        if idx[0] > 0:
            head = "\n".join(lines[: idx[0]]).strip()
            if head:
                out.append({"title": "Opening", "text": head})
        for j, start in enumerate(idx):
            end = idx[j + 1] if j + 1 < len(idx) else len(lines)
            title = lines[start].strip()
            body = "\n".join(lines[start + 1:end]).strip()
            if body:
                out.append({"title": title, "text": body})
        return out
    # 폴백: 문단 덩어리
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, cur, size, n = [], [], 0, 1
    for p in paras:
        cur.append(p)
        size += len(p)
        if size >= 12000:
            chunks.append({"title": f"Section {n}", "text": "\n\n".join(cur)})
            cur, size, n = [], 0, n + 1
    if cur:
        chunks.append({"title": f"Section {n}", "text": "\n\n".join(cur)})
    return chunks


def content_gate(v, text, chapters):
    """수화 후 콘텐츠 게이트."""
    words = len(re.findall(r"[A-Za-z][A-Za-z'\-]+", text))
    reasons = []
    if words < 5_000:
        reasons.append(f"too_short:{words}w")
    if not re.search(r"[A-Za-z]{4,}", text[:5000]):
        reasons.append("not_english_body")
    blob = json.dumps({"t": v["title_ko"], "e": v["title_en"], "a": v["author"]}, ensure_ascii=False).lower()
    for ph in PLACEHOLDERS:
        if ph.lower() in blob:
            reasons.append(f"placeholder:{ph}")
    return {"ok": not reasons, "words": words, "reasons": reasons, "chapters": len(chapters)}


# ── 산출물 빌더 ──────────────────────────────────────────────────────────────
def slugify(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return re.sub(r"-+", "-", s)[:60] or "book"


def make_cover(path, title_en, author, out_path):
    """0원 표지 생성(DejaVu Serif — 없으면 건너뜀). 800×1200 JPG."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:                                        # noqa: BLE001
        return False
    fonts = ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
             "/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf"]
    fp = next((f for f in fonts if os.path.isfile(f)), "")
    if not fp:
        return False
    im = Image.new("RGB", (800, 1200), (28, 43, 58))
    d = ImageDraw.Draw(im)
    for y in range(1200):
        d.line([(0, y), (800, y)], fill=(28 + y // 20, 43 + y // 25, 58 + y // 30))
    d.rectangle([(40, 40), (760, 1160)], outline=(214, 178, 106), width=3)
    f_title = ImageFont.truetype(fp, 58)
    f_small = ImageFont.truetype(fp, 26)

    def wrap(txt, font, maxw):
        words, lines, cur = txt.split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if d.textlength(t, font=font) <= maxw:
                cur = t
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines[:6]

    y = 220
    for ln in wrap(title_en, f_title, 620):
        d.text((400, y), ln, font=f_title, fill=(244, 236, 214), anchor="ma")
        y += 72
    y += 40
    d.text((400, y), author[:50], font=f_small, fill=(214, 178, 106), anchor="ma")
    d.text((400, 1080), "HAEBOM · PUBLIC DOMAIN EDITION", font=f_small, fill=(244, 236, 214), anchor="ma")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    im.save(out_path, quality=88)
    return True


def build_ko_outputs(v, text, chaps, batch_no, out_dir):
    """KO 도서관(한국어 우선) 엔트리 — 한국어 완역 전에는 '영문 원문·한국어 해설 가이드'로 정직 표기."""
    lib_id = f"pg-{v['pg_id']:05d}"
    reader_id = lib_id
    blocks = [["s", "해봄 고전 수화 시리즈 · 한국어 해설 가이드"],
              ["h", v["title_ko"]],
              ["p", f"원작 · {v['author']} ({v['author_ko'] or v['author']})"],
              ["p", "발행 · 해봄 (Haebom) · 퍼블릭 도메인 원문(Project Gutenberg #%d) 기반" % v["pg_id"]],
              ["s", f"한국어 완역 전 공개판 — 이 판본은 한국어 해설 가이드와 영문 원문 링크를 제공합니다. "
                    f"영문 원문 {len(text):,}자 · 추정 {chaps}개 장."]]
    if v["summary_ko"]:
        blocks += [["h", "작품 소개"], ["p", v["summary_ko"]]]
    if v["summary_en"]:
        blocks += [["h", "About this work"], ["p", v["summary_en"]]]
    blocks += [["h", "원문 안내"],
               ["p", f"영문 원문은 Project Gutenberg #{v['pg_id']} 에서 무료로 읽을 수 있습니다: "
                     f"https://www.gutenberg.org/ebooks/{v['pg_id']}"],
               ["h", "판권 · 2026 AI 고지"]]
    if v["ai_ko"]:
        blocks.append(["p", v["ai_ko"]])
    blocks.append(["p", "이 해설 가이드의 메타데이터·해설 초안 작성에 생성형 AI가 보조적으로 활용되었습니다."])
    chars = sum(len(b[1]) for b in blocks)
    reader = {"v": "2.2", "id": reader_id, "chars": chars, "toc": [{"i": 0, "t": v["title_ko"]}], "blocks": blocks}
    blurb = (v["summary_ko"] or v["summary_en"] or v["title_en"])[:280]
    if len(blurb) < 60:
        blurb = f"{v['title_ko']} — {v['author']}의 퍼블릭 도메인 고전. 한국어 해설 가이드와 영문 원문 안내를 담았다."
    catalog = {
        "id": lib_id, "n": 0, "type": "classic",
        "title": f"{v['title_ko']} (영문 원문·한국어 해설 가이드)",
        "title_en": v["title_en"], "author": v["author_ko"] or v["author"], "author_en": v["author"],
        "year": v["year"], "genre": "classics", "pages": max(1, round(len(text.split()) / 330)),
        "cover": f"assets/covers/{lib_id}.jpg", "toc": ["한국어 해설", "영문 원문 안내"],
        "blurb": blurb, "reader": f"data/reader-ko/{reader_id}.json",
        "edition": "ko-guide-en-source", "source_pg": v["pg_id"], "ko_full_translation": False,
        "batch": f"Batch_{batch_no:02d}",
    }
    cover_path = os.path.join(out_dir, "covers", f"{lib_id}.jpg")
    has_cover = make_cover(v["title_en"], v["title_en"], v["author"], cover_path)
    if not has_cover:
        catalog.pop("cover", None)
    return {"catalog": catalog, "reader": reader, "cover_file": f"covers/{lib_id}.jpg" if has_cover else ""}


def build_global_listing(v, chaps):
    bullets = "\n".join(f"<li>Chapter {i+1}: {c['title'][:80]}</li>" for i, c in enumerate(chaps[:12]))
    if len(chaps) > 12:
        bullets += f"\n<li>… and {len(chaps) - 12} more chapters</li>"
    summary = v["summary_en"] or f"{v['title_en']} by {v['author']} ({v['year'] or 'public domain'})."
    ai = v["ai_en"] or ("2026 South Korea AI Basic Act Compliance Notice: Generative AI tools assisted in drafting "
                        "metadata, descriptions and layout for this edition. The underlying literary work is a "
                        "public-domain classic credited solely to its original author.")
    html = (
        f"<p><strong>{v['title_en']} — Complete Public-Domain Edition (PDF + EPUB) · ${v['price_cents']/100:.2f}</strong></p>"
        f"<p>{summary}</p>"
        "<h2>Who it is for</h2><ul>"
        f"<li>Readers who want the complete, unabridged text of {v['title_en']} in one clean English volume.</li>"
        "<li>Teachers and students who need a public-domain source text with clear chapter navigation.</li>"
        "<li>Collectors of classic literature who value a properly typeset, source-verified edition.</li></ul>"
        "<h2>What you get</h2><ul>"
        f"<li>The complete public-domain text from Project Gutenberg #{v['pg_id']} — {len(chaps)} chapters.</li>"
        "<li>Clean A5 typesetting with a table of contents and chapter openings.</li>"
        "<li>A print-ready PDF and a reflowable EPUB.</li>"
        "<li>A colophon that states the public-domain basis and the 2026 AI disclosure.</li></ul>"
        f"<h2>Contents</h2><ol>{bullets}</ol>"
        "<h2>FAQ</h2><ul>"
        f"<li><b>Is the text complete?</b> Yes. It is the unabridged public-domain text of {v['title_en']} from Project Gutenberg #{v['pg_id']}.</li>"
        "<li><b>What language is this edition?</b> English only — one language in one file.</li>"
        "<li><b>How many pages?</b> Pages vary by device; the PDF is typeset for comfortable reading and the EPUB reflows.</li>"
        "<li><b>Is it really public domain?</b> The original work is in the public domain; the publisher's formatting and metadata belong to Haebom.</li>"
        "<li><b>How is it delivered?</b> Instant download of the PDF and EPUB after purchase.</li>"
        f"<li><b>Who made this edition?</b> Edited and published by Haebom. {ai}</li></ul>"
        f"<p>Publisher: Haebom · Original author: {v['author']} · Source: Project Gutenberg #{v['pg_id']}. "
        f"2026 AI disclosure: {ai}</p>"
    )
    return html


def build_global_outputs(v, chaps, batch_no, out_dir):
    lib_id = f"pg-{v['pg_id']:05d}"
    slug = f"{slugify(v['title_en'])}-en-{v['pg_id']}"
    qid = f"hg-{v['id']}"
    base = f"products/gemini/{v['id']}"
    files = {
        "file": f"{base}/{slug}.pdf", "epub": f"{base}/{slug}.epub",
        "cover_image": f"{base}/cover-1400x1980.jpg",
        "cover_images": [f"{base}/cover-1400x1980.jpg", f"{base}/preview-1600x1200.jpg", f"{base}/preview-page3.jpg"],
        "thumbnail_image": f"{base}/thumbnail-900.jpg",
    }
    html = build_global_listing(v, chaps)
    tags = [t for t in [v["title_en"][:40], v["author"][:40], "classic", "public domain", "English edition", "Haebom"] if t]
    details = [
        {"name": "Language", "value": "English (single language)"},
        {"name": "Chapters", "value": str(len(chaps))},
        {"name": "Source", "value": f"Public domain · Project Gutenberg #{v['pg_id']}"},
        {"name": "Publisher", "value": "Haebom"},
        {"name": "AI disclosure", "value": "2026 AI disclosure in colophon (generative AI assisted metadata/layout; original author credited)"},
    ]
    qitem = {
        "id": qid, "slug": slug, "kind": "ebook", "lang": "en", "gate_profile": "classics",
        "title": f"{v['title_en']} — Complete Public-Domain English Edition (PDF + EPUB)",
        "price_cents": v["price_cents"], "currency": "usd",
        **files, "extra_files": [files["epub"]], "bundle_zip": "",
        "tags": tags, "description_html": html, "additional_details": details,
        "asset_mode": "library_edition", "library_id": lib_id,
        "source": {"pg_id": v["pg_id"], "batch": f"Batch_{batch_no:02d}", "source_id": v["id"]},
        "gumroad_url": "", "added_at": now_iso(),
    }
    hub = {
        "id": v["id"], "slug": slug, "title": v["title_en"], "ko_title": v["title_ko"],
        "author": v["author"], "year": v["year"], "genre": v["genre"], "lang": "en",
        "price_cents": v["price_cents"], "price_usd": round(v["price_cents"] / 100, 2),
        "blurb": (v["summary_en"] or (f"{v['title_en']} by {v['author']} ({v['year'] or 'public domain'}). "
                                       f"Complete public-domain English edition from Project Gutenberg #{v['pg_id']}."))[:400],
        "pg_id": v["pg_id"], "library_id": lib_id,
        "batch": f"Batch_{batch_no:02d}", "status": "queued", "gumroad_url": "",
        "ai_disclosure": "2026 AI disclosure in colophon",
    }
    cover_path = os.path.join(out_dir, "covers", f"{v['id']}.jpg")
    has_cover = make_cover(v["title_en"], v["title_en"], v["author"], cover_path)
    hub["cover_file"] = f"covers/{v['id']}.jpg" if has_cover else ""
    return {"hub": hub, "queue_item": qitem, "cover_file": hub["cover_file"]}


# ── run ──────────────────────────────────────────────────────────────────────
def cmd_run(a):
    edition = a.edition
    out_dir = os.path.join(a.out, edition)
    os.makedirs(out_dir, exist_ok=True)
    state = load(a.state, {"schema": 1, "edition": edition, "books": {}, "pg_ids": {}, "batches": {}})
    state.setdefault("books", {})
    state.setdefault("pg_ids", {})
    state.setdefault("batches", {})

    exclusions = load_exclusions(a.exclusions)
    lib_titles, _lib_ids = library_index(a.library_repo, a.library_catalog)
    pg_seen = set(int(k) for k in (state.get("pg_ids") or {}).keys() if str(k).isdigit())

    try:
        src = pick_source(a)
    except SourceUnavailable as e:
        print(f"[hydrate] SOURCE_UNAVAILABLE: {e}", flush=True)
        return 2

    # 배치 선택 — 미완료 배치를 번호순으로 후보에 넣고, 실제로 열린 배치가 max_batches 개가 될 때까지 진행
    if a.batches:
        candidates = [int(x) for x in a.batches.split(",") if x.strip().isdigit()]
    else:
        candidates = [n for n in range(1, MAX_BATCH + 1)
                      if (state["batches"].get(f"{n:02d}") or {}).get("status") != "done"]
    max_batches = max(1, a.max_batches)
    opened = 0

    report = {"edition": edition, "at": now_iso(), "batches": {}, "fetched": 0, "gated": 0,
              "rejected": 0, "review": 0, "fetch_failed": 0, "source": src.kind}
    lib_entries, hub_entries, queue_items = [], [], []
    fetch_count = 0
    catalog_deaths = None                                    # pg_catalog.csv 지연 로드(사망연도 폴백)

    for bn in candidates:
        if opened >= max_batches:
            break
        bkey = f"{bn:02d}"
        prev = state["batches"].get(bkey) or {}
        if prev.get("status") == "done":
            continue
        try:
            zbytes = src.get(bn)
        except SourceUnavailable as e:
            report["batches"][bkey] = {"status": "source_missing", "error": str(e)[:200]}
            state["batches"][bkey] = {"status": "source_missing", "error": str(e)[:200], "at": now_iso()}
            print(f"[hydrate] Batch_{bkey}: source missing — {e}", flush=True)
            continue
        opened += 1
        try:
            batch = parse_batch(zbytes, edition)
        except Exception as e:                               # noqa: BLE001
            report["batches"][bkey] = {"status": "bad_zip", "error": f"{type(e).__name__}: {e}"[:200]}
            continue
        bstat = {"status": "partial", "books_total": len(batch["books"]), "gated": 0, "rejected": 0,
                 "review": 0, "fetch_failed": 0, "at": now_iso()}
        for item in batch["books"]:
            v = book_view(item, edition)
            bid = str(v["id"])
            old = state["books"].get(bid) or {}
            if old.get("status") == "gated":
                bstat["gated"] += 1
                continue
            verdict, reason = pre_gate(v, state, exclusions, lib_titles, pg_seen)
            if verdict == "reject":
                state["books"][bid] = {"status": "rejected", "reason": reason, "batch": bkey, "at": now_iso(),
                                       "pg_id": v["pg_id"], "title_ko": v["title_ko"], "title_en": v["title_en"]}
                bstat["rejected"] += 1
                report["rejected"] += 1
                continue
            if verdict == "review":
                state["books"][bid] = {"status": "needs_review", "reason": reason, "batch": bkey, "at": now_iso(),
                                       "pg_id": v["pg_id"], "title_ko": v["title_ko"], "title_en": v["title_en"],
                                       "death_year": v["death_year"], "year": v["year"]}
                bstat["review"] += 1
                report["review"] += 1
                continue
            # 에디션별 권리 요건 — 사망연도가 메타에 없으면 Gutendex 로 보강(0원·예절 간격)
            if v["death_year"] is None and not a.no_fetch:
                gcache = state.setdefault("gutendex", {})
                g = gcache.get(str(v["pg_id"])) or lookup_gutendex(v["pg_id"], a.delay, a.timeout)
                if g.get("ok"):
                    gcache[str(v["pg_id"])] = g
                    if g.get("death_year"):
                        v["death_year"] = int(g["death_year"])
                    v["kr_pd"] = bool(v["death_year"] and v["death_year"] <= CURRENT_YEAR - 71)
                    if g.get("copyright") is False:
                        v["us_pd"] = True
                if v["death_year"] is None:
                    if catalog_deaths is None:
                        catalog_deaths = catalog_death_map()
                    dy = (catalog_deaths or {}).get(int(v["pg_id"]))
                    if dy:
                        v["death_year"] = int(dy)
                        v["kr_pd"] = bool(dy <= CURRENT_YEAR - 71)
            if edition == "ko" and not v["kr_pd"]:
                state["books"][bid] = {"status": "needs_review", "reason": f"kr_life70_unverified:death={v['death_year']}",
                                       "batch": bkey, "at": now_iso(), "pg_id": v["pg_id"],
                                       "title_ko": v["title_ko"], "title_en": v["title_en"]}
                bstat["review"] += 1
                report["review"] += 1
                continue
            if edition == "global" and not v["us_pd"]:
                state["books"][bid] = {"status": "needs_review", "reason": "us_pd_unverified", "batch": bkey,
                                       "at": now_iso(), "pg_id": v["pg_id"], "title_ko": v["title_ko"],
                                       "title_en": v["title_en"]}
                bstat["review"] += 1
                report["review"] += 1
                continue
            if a.no_fetch:
                state["books"][bid] = {"status": "eligible_no_fetch", "batch": bkey, "pg_id": v["pg_id"],
                                       "title_ko": v["title_ko"], "title_en": v["title_en"],
                                       "rights": {"us_pd": v["us_pd"], "kr_pd": v["kr_pd"]}, "at": now_iso()}
                continue
            if fetch_count >= a.max_fetch:
                bstat["status"] = "partial"
                break
            fetch_count += 1
            report["fetched"] += 1
            res = fetch_gutenberg(v["pg_id"], a.delay, a.timeout)
            if not res["ok"]:
                state["books"][bid] = {"status": "fetch_failed", "error": res["error"], "batch": bkey,
                                       "pg_id": v["pg_id"], "title_ko": v["title_ko"], "title_en": v["title_en"],
                                       "at": now_iso()}
                bstat["fetch_failed"] += 1
                report["fetch_failed"] += 1
                continue
            chaps = split_chapters(res["text"])
            cg = content_gate(v, res["text"], chaps)
            if not cg["ok"]:
                state["books"][bid] = {"status": "rejected", "reason": "content:" + ",".join(cg["reasons"]),
                                       "batch": bkey, "pg_id": v["pg_id"], "at": now_iso()}
                bstat["rejected"] += 1
                report["rejected"] += 1
                continue
            if edition == "ko":
                payload = build_ko_outputs(v, res["text"], len(chaps), bn, out_dir)
                lib_entries.append(payload)
            else:
                payload = build_global_outputs(v, chaps, bn, out_dir)
                hub_entries.append(payload["hub"])
                queue_items.append(payload["queue_item"])
            state["books"][bid] = {
                "status": "gated", "batch": bkey, "pg_id": v["pg_id"], "title_ko": v["title_ko"],
                "title_en": v["title_en"], "author": v["author"], "year": v["year"],
                "death_year": v["death_year"],
                "rights": {"us_pd": v["us_pd"], "kr_pd": v["kr_pd"]}, "words": cg["words"],
                "chapters": cg["chapters"], "sha256": res["sha256"][:16], "source_url": res["url"],
                "applied": False, "at": now_iso(),
                "library_id": f"pg-{v['pg_id']:05d}", "queue_id": (f"hg-{v['id']}" if edition == "global" else ""),
            }
            state["pg_ids"][str(v["pg_id"])] = bid
            pg_seen.add(v["pg_id"])
            if edition == "ko":
                lib_titles.add(norm_text(v["title_en"]))
                lib_titles.add(norm_text(v["title_ko"]))
            bstat["gated"] += 1
            report["gated"] += 1
        # 배치 완료 판정: 미처리(eligible_no_fetch·fetch_failed·partial 중단)가 없어야 done
        dstatus = {str((state["books"].get(str(it["id"])) or {}).get("status") or "") for it in batch["books"]}
        pending = dstatus & {"", "fetch_failed", "eligible_no_fetch"}
        if not pending and bstat["status"] != "source_missing":
            bstat["status"] = "done"
        state["batches"][bkey] = bstat
        report["batches"][bkey] = bstat
        save(a.state, state)                                 # 배치마다 영속(중단 대비)

    state["updated_at"] = now_iso()
    state.setdefault("counters", {})
    for k in ("gated", "rejected", "review", "fetch_failed"):
        state["counters"][k] = int(state["counters"].get(k, 0)) + int(report.get(k, 0))
    save(a.state, state)

    # 산출물 저장(기존 out 의 항목과 합쳐 멱등 유지)
    def merge_write(name, new_items, key):
        p = os.path.join(out_dir, name)
        cur = load(p, [])
        idx = {json.dumps(x[key], sort_keys=True, ensure_ascii=False): x for x in cur}
        for x in new_items:
            idx[json.dumps(x[key], sort_keys=True, ensure_ascii=False)] = x
        out = list(idx.values())
        if out:
            save(p, out)
        return out

    if edition == "ko":
        merge_write("library-entries.json", lib_entries, "catalog")
    else:
        merge_write("hub-entries.json", hub_entries, "slug")
        merge_write("queue-items.json", queue_items, "id")
    save(os.path.join(out_dir, "report.json"), report)
    print(json.dumps({k: report[k] for k in ("edition", "at", "source", "fetched", "gated", "rejected", "review",
                                              "fetch_failed", "batches")}, ensure_ascii=False, indent=1))
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a", encoding="utf-8") as f:
            f.write(f"gated={report['gated']}\n")
            f.write(f"rejected={report['rejected']}\n")
            f.write(f"review={report['review']}\n")
            f.write(f"fetch_failed={report['fetch_failed']}\n")
    return 0


# ── apply ────────────────────────────────────────────────────────────────────
def cmd_apply(a):
    edition = a.edition
    out_dir = os.path.join(a.out, edition)
    state = load(a.state, {"schema": 1, "books": {}, "batches": {}, "pg_ids": {}})
    applied = {"library": 0, "hub": 0, "queue": 0, "skipped": 0}

    if edition == "ko" and a.library_repo:
        entries = load(os.path.join(out_dir, "library-entries.json"), [])
        cat_path = os.path.join(a.library_repo, "data", "catalog.json")
        cat = load(cat_path, None)
        if cat is None:
            print("[apply] library catalog 없음 — 건너뜀")
        else:
            books = cat.setdefault("books", [])
            have = {str(b.get("id")) for b in books}
            next_n = max([int(b.get("n") or 0) for b in books] + [0]) + 1
            toc_path = os.path.join(a.library_repo, "data", "toc.json")
            for e in entries:
                c = dict(e["catalog"])
                if c["id"] in have:
                    applied["skipped"] += 1
                    continue
                c["n"] = next_n
                next_n += 1
                books.append(c)
                have.add(c["id"])
                rd = os.path.join(a.library_repo, "data", "reader-ko", f"{e['reader']['id']}.json")
                save(rd, e["reader"])
                cf = e.get("cover_file") or ""
                if cf:
                    src = os.path.join(out_dir, cf)
                    if os.path.isfile(src):
                        dst = os.path.join(a.library_repo, "assets", "covers", f"{c['id']}.jpg")
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        with open(src, "rb") as fi, open(dst, "wb") as fo:
                            fo.write(fi.read())
                if e["catalog"].get("batch"):
                    bid = str(e["catalog"].get("source_pg"))
                applied["library"] += 1
            if applied["library"]:
                cat["built_at"] = datetime.now(KST).strftime("%Y-%m-%d")
                save(cat_path, cat)
            for e in entries:
                lib_id = e["catalog"]["id"]
                for b in state.get("books", {}).values():
                    if b.get("library_id") == lib_id:
                        b["applied"] = True

    if edition == "global" and a.hub_repo:
        hub_entries = load(os.path.join(out_dir, "hub-entries.json"), [])
        auto_path = os.path.join(a.hub_repo, "data", "catalog-auto.json")
        auto = load(auto_path, {"schema": 1, "note": "Haebom Gemini Batch 자동 수화 카탈로그(무인)", "items": []})
        items = auto.setdefault("items", [])
        have = {str(x.get("slug")) for x in items}
        for h in hub_entries:
            if str(h.get("slug")) in have:
                applied["skipped"] += 1
                continue
            items.append(h)
            have.add(h["slug"])
            cf = h.get("cover_file") or ""
            if cf:
                src = os.path.join(out_dir, cf)
                if os.path.isfile(src):
                    dst = os.path.join(a.hub_repo, "assets", f"cover_{h['id'].lower()}.jpg")
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    with open(src, "rb") as fi, open(dst, "wb") as fo:
                        fo.write(fi.read())
            applied["hub"] += 1
        if applied["hub"]:
            auto["updated_at"] = now_iso()
            save(auto_path, auto)
        # index.html 마커가 있으면 카드도 주입(없으면 JSON 만 — 허브를 깨지 않는다)
        idx_path = os.path.join(a.hub_repo, "index.html")
        if applied["hub"] and os.path.isfile(idx_path):
            html = open(idx_path, encoding="utf-8").read()
            begin, end = "<!-- HAEBOM-AUTO:BEGIN -->", "<!-- HAEBOM-AUTO:END -->"
            if begin in html and end in html:
                cards = []
                for h in hub_entries:
                    if f'id="{h["id"].lower()}"' in html:
                        continue
                    cards.append(
                        f'<article class="book" data-lang="en" id="{h["id"].lower()}">'
                        f'<div class="bookbody"><p class="series">Haebom Gemini · {h["batch"]}</p>'
                        f'<h2>{h["title"]}</h2><p class="byline">{h["author"]}</p>'
                        f'<p class="blurb">{h["blurb"]}</p></div></article>')
                if cards:
                    i0 = html.index(begin)
                    insert_at = i0 + len(begin)
                    html = html[:insert_at] + "\n" + "\n".join(cards) + html[insert_at:]
                    open(idx_path, "w", encoding="utf-8").write(html)
            else:
                print("[apply] haebom-books index.html 에 HAEBOM-AUTO 마커 없음 — data/catalog-auto.json 만 갱신")
        for h in hub_entries:
            for b in state.get("books", {}).values():
                if b.get("library_id") == h.get("library_id"):
                    b["applied"] = True

    if a.queue and edition == "global":
        qitems = load(os.path.join(out_dir, "queue-items.json"), [])
        q = load(a.queue, {"schema": 1, "items": [], "updated_at": ""})
        items = q.setdefault("items", [])
        have = {str(x.get("id")) for x in items}
        for it in qitems:
            if str(it.get("id")) in have:
                applied["skipped"] += 1
                continue
            items.insert(0, it)
            have.add(str(it.get("id")))
            applied["queue"] += 1
        if applied["queue"]:
            q["updated_at"] = now_iso()
            save(a.queue, q)

    if (applied["library"] or applied["hub"]) and a.state:
        state["updated_at"] = now_iso()
        save(a.state, state)
    print("[apply]", json.dumps(applied, ensure_ascii=False))
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a", encoding="utf-8") as f:
            f.write(f"applied_library={applied['library']}\n")
            f.write(f"applied_hub={applied['hub']}\n")
            f.write(f"applied_queue={applied['queue']}\n")
    return 0


# ── CLI ──────────────────────────────────────────────────────────────────────
def main(argv=None):
    ap = argparse.ArgumentParser(description="Haebom Tier 1 수화 러너 (Batch_01~69)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run")
    r.add_argument("--edition", choices=["ko", "global"], default="ko")
    r.add_argument("--max-batches", type=int, default=3)
    r.add_argument("--batches", default="", help="명시 배치 번호(예: 2,3)")
    r.add_argument("--delay", type=float, default=1.5, help="Gutenberg 요청 간 예절 간격(초)")
    r.add_argument("--timeout", type=int, default=30)
    r.add_argument("--source", choices=["auto", "release", "drive", "dir"], default="auto")
    r.add_argument("--dir", default="")
    r.add_argument("--release-repo", default="wewinjps/nighthawk-command")
    r.add_argument("--release-tag", default="gemini-batches")
    r.add_argument("--state", default="")
    r.add_argument("--out", default="build/hydrate")
    r.add_argument("--library-repo", default="", help="(읽기) haebom-library 클론 — 중복 제목 대조")
    r.add_argument("--library-catalog", default="", help="(읽기) catalog.json 경로(테스트용)")
    r.add_argument("--exclusions", default=os.path.join(DATA, "haebom-exclusions.json"))
    r.add_argument("--max-fetch", type=int, default=40)
    r.add_argument("--no-fetch", action="store_true", help="원문 내려받기 없이 메타 게이트만")
    r.set_defaults(func=cmd_run)

    p = sub.add_parser("apply")
    p.add_argument("--edition", choices=["ko", "global"], default="ko")
    p.add_argument("--out", default="build/hydrate")
    p.add_argument("--state", default="")
    p.add_argument("--library-repo", default="")
    p.add_argument("--hub-repo", default="")
    p.add_argument("--queue", default="")
    p.set_defaults(func=cmd_apply)

    a = ap.parse_args(argv)
    if not getattr(a, "state", ""):
        a.state = os.path.join(DATA, f"gemini-hydrate-state-{a.edition}.json")
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
