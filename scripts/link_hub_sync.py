#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""꿀팁노트 — 쿠팡 꿀템 번호 검색 허브 동기화 스크립트.

역할
  1) data/link-hub-products.json (단일 원본)을 읽어
  2) 링크 허브의 items.json (공개 데이터)을 생성
  3) data/link-hub-captions.md (틱톡·릴스·쇼츠 캡션 + 9:16 숏폼 제작 템플릿)을 생성
  4) data/coupang-reel-pack.json (번호 1→N 순서의 영상 제작 큐, 기계 판독용)을 생성

규칙
  · 100% 쿠팡 파트너스 상품 전용 — url 이 https://link.coupang.com/a/... 인 항목만 통과
  · 번호(id)는 1번부터 빈칸·중복 없이 연속, code 는 두 자리(01..)이며 바뀌면 안 된다
  · 영상에서 👆<N번>검색👆 이라고 하면 허브의 N번 카드와 1:1 로 맞물린다

사용법
  python3 scripts/link_hub_sync.py                  # 생성 + 검증
  python3 scripts/link_hub_sync.py --check          # 검증만 (파일 안 씀)
  python3 scripts/link_hub_sync.py --out <path>     # items.json 출력 경로 지정
  python3 scripts/link_hub_sync.py --no-out         # items.json 은 쓰지 않음
  python3 scripts/link_hub_sync.py --download-images  # 썸네일도 items.json 옆 img/ 로 내려받기
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "link-hub-products.json"
CAPTIONS = ROOT / "data" / "link-hub-captions.md"
REEL_PACK = ROOT / "data" / "coupang-reel-pack.json"
POPULARITY_BOARD = ROOT / "data" / "coupang-v2-board.json"
DEFAULT_OUT = Path(os.environ.get("LINK_HUB_ITEMS", str(ROOT.parent / "captain-command" / "links" / "items.json")))

KST = timezone(timedelta(hours=9))

FIXED_HASHTAGS = ["#쿠팡꿀템", "#쿠팡추천", "#살림템", "#쿠팡파트너스"]
LABELS = ["[광고]", "AI 생성 미디어 포함"]
DISCLOSURE = ("이 포스팅은 쿠팡 파트너스 활동의 일환으로, "
              "이에 따른 일정액의 수수료를 제공받습니다.")
CAPTION_TEMPLATE = "(AI활용) 👆<{n}번>검색👆 {hook} [광고] AI 생성 미디어 포함 {tags}"
CTA_TEMPLATE = "👆<{n}번>검색👆 프로필 링크에서 바로 확인!"

# 개인정보·실명이 공개 산출물에 들어가면 안 된다 (실패 처리)
FORBIDDEN_PUBLIC = [
    "장평세", "010-9101", "9101-3262", "서대구로", "위즈덤",
    "wewinjps@nate", "wewinjps@gmail", "ps._.1982",
]

PUBLIC_ITEM_FIELDS = (
    "id", "code", "category", "title", "full_title", "hook", "caption_hook",
    "hook_1s", "points", "keywords", "hashtags", "price", "original_price",
    "discount_pct", "unit", "url", "image", "checked_at",
)

ACCOUNT = {
    "tiktok": "@dangahunter_kr",
    "brand_position": ("당아헌터 = 인터넷에서 살 만한 상품을 AI가 찾아주는 쇼핑 발견 채널 / "
                       "번호 검색형 쇼핑 엔진"),
    "profile_link_current": "https://litt.ly/moneyarchivelab",
    "profile_link_new": "https://wewinjps.github.io/captain-command/links/",
    "profile_name_suggest": "당아헌터 · 살 만한 것만",
    "profile_bio_suggest": ("인터넷에서 살 만한 상품을 AI가 찾아 알려드려요. "
                            "영상 속 번호(예: 06)를 프로필 링크 검색창에 넣으면 바로 나와요. "
                            "이 채널의 제휴 링크를 통해 구매 시 일정액의 수수료를 제공받을 수 있습니다. "
                            "(쿠팡 파트너스 활동)"),
    "profile_bio_short": ("살 만한 것만 AI가 찾아요 · 번호 검색 쇼핑 · "
                          "제휴 링크 구매 시 수수료 제공(쿠팡 파트너스)"),
    "legacy_video_policy": ("기존 @dangahunter_kr 주방세제 영상 1개는 삭제하지 않고 비공개 유지한다"
                            " (2026-12-22 #58309) — 새 번호 검색형 쇼핑 엔진 실가동을 확인한 뒤 "
                            "폐기 여부를 다시 판단한다."),
    "note": ("틱톡 프로필 클릭 링크는 계정에 로그인해야 바꿀 수 있다. "
             "한국 틱톡 일반 계정은 팔로워 1,000명 미만이면 프로필 클릭 링크가 열리지 않을 수 있으니 "
             "소개글에 URL 텍스트를 함께 적고, 인스타그램 프로필 링크에도 같은 허브 URL을 넣는다. "
             "1,000명을 넘기면 클릭 링크를 그대로 사용한다."),
}

UPLOAD_CHECKLIST = [
    "틱톡 「AI 생성 콘텐츠(AI-generated content)」 라벨 ON (앱 업로드 화면 > 게시 설정)",
    "캡션에 [광고] · AI 생성 미디어 포함 · 👆<N번>검색👆 모두 포함",
    "고정 댓글(또는 본문)에 공정위 쿠팡파트너스 고지: " + DISCLOSURE,
    "9:16 세로 · 15~20초 · 자체 제작(타 계정 영상 재업로드 금지 · 기계식 TTS 금지)",
    "프로필 링크 = 꿀팁노트 허브 URL (기존 litt.ly 링크는 교체)",
    "같은 캡션·해시태그 세트 반복 금지 — 2시간 간격, 하루 2~3건",
    "가격·할인율은 확인 시점 기준 — 결제 전 쿠팡 화면에서 확인하도록 안내",
]


def now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def load_source() -> dict:
    return json.loads(SRC.read_text(encoding="utf-8"))


def hashtags_for(it: dict) -> list:
    seen = []
    for tag in list(it.get("hashtags") or []) + FIXED_HASHTAGS:
        t = str(tag).strip()
        if not t:
            continue
        if not t.startswith("#"):
            t = "#" + t
        if t not in seen:
            seen.append(t)
    return seen


def caption_for(it: dict) -> str:
    return CAPTION_TEMPLATE.format(n=it["id"], hook=it["caption_hook"], tags=" ".join(hashtags_for(it)))


def cta_for(it: dict) -> str:
    return CTA_TEMPLATE.format(n=it["id"])


def storyboard_for(it: dict) -> list:
    pts = " / ".join(f"{i + 1}) {p}" for i, p in enumerate(it["points"]))
    return [
        {"t": "0.0-1.5s", "role": "hook", "text": it["hook_1s"]},
        {"t": "1.5-4.0s", "role": "product", "text": f"{it['title']} · {it['unit']}"},
        {"t": "4.0-11.0s", "role": "points", "text": pts},
        {"t": "11.0-15.0s", "role": "cta", "text": cta_for(it)},
    ]


def validate(src: dict) -> tuple:
    errs, warns = [], []
    items = src.get("items") or []
    cats = {c.get("key") for c in (src.get("categories") or [])}
    if not items:
        errs.append("items 가 비어 있습니다")
    ids = [it.get("id") for it in items]
    if ids != list(range(1, len(items) + 1)):
        errs.append(f"번호가 1..N 연속이 아닙니다: {ids}")
    seen = set()
    for it in items:
        n = it.get("id")
        if n in seen:
            errs.append(f"중복 번호: {n}")
        seen.add(n)
        if it.get("code") != f"{n:02d}":
            errs.append(f"{n}번 code 불일치: {it.get('code')}")
        if it.get("category") not in cats:
            errs.append(f"{n}번 카테고리 미등록: {it.get('category')}")
        url = str(it.get("url") or "")
        if not url.startswith("https://link.coupang.com/a/"):
            errs.append(f"{n}번 URL 이 쿠팡 파트너스 링크가 아닙니다: {url}")
        for k in ("title", "hook", "caption_hook", "hook_1s", "unit", "checked_at"):
            if not str(it.get(k) or "").strip():
                errs.append(f"{n}번 필수 필드 없음: {k}")
        if len(it.get("points") or []) != 3:
            errs.append(f"{n}번 points 는 정확히 3줄이어야 합니다")
        for k in ("price", "original_price", "discount_pct"):
            if not isinstance(it.get(k), int) or it.get(k) < 0:
                errs.append(f"{n}번 {k} 는 정수여야 합니다: {it.get(k)!r}")
        if isinstance(it.get("price"), int) and isinstance(it.get("original_price"), int) \
                and it["original_price"] < it["price"]:
            errs.append(f"{n}번 원가가 가격보다 작습니다")
    # 실명·연락처 스캔 (공개 items.json 에 들어갈 값)
    hay = json.dumps(public_items(src), ensure_ascii=False)
    for bad in FORBIDDEN_PUBLIC:
        if bad in hay:
            errs.append(f"공개 items.json 에 개인정보 의심 문자열: {bad}")
    # deals 폴더에 아직 허브에 없는 쿠팡 링크가 있으면 알림
    known = {it.get("url") for it in items}
    deals = ROOT / "deals"
    if deals.is_dir():
        try:
            found = set()
            for f in list(deals.glob("*.html")):
                found.update(re.findall(r"https://link\.coupang\.com/a/[A-Za-z0-9]+", f.read_text(encoding="utf-8", errors="ignore")))
            for link in sorted(found - known):
                warns.append(f"deals 에 아직 허브에 없는 쿠팡 링크: {link}")
        except Exception as e:  # noqa: BLE001
            warns.append(f"deals 스캔 실패: {e}")
    return errs, warns


def load_popularity() -> dict:
    """🔥 쿠팡 수익공장 V2 보드의 인기순(popularity_ranking)을 허브 정렬용으로 읽는다.

    2026-12-22 #58334 "판매는 인기순으로" — 초기에는 추정 인기순, 실판매 데이터가 쌓이면
    엔진이 실판매 인기순으로 자동 승격한다(허브는 그 값을 그대로 표시만 한다).
    """
    try:
        doc = json.loads(POPULARITY_BOARD.read_text(encoding="utf-8"))
    except Exception:                                      # noqa: BLE001 - 보드 없어도 번호순으로 동작
        return {}
    out = {}
    for p in (doc.get("popularity_ranking") or []):
        try:
            out[int(p.get("product_id"))] = p
        except Exception:                                  # noqa: BLE001
            continue
    return out


def public_items(src: dict) -> list:
    pop = load_popularity()
    out = []
    for it in src.get("items") or []:
        o = {k: it[k] for k in PUBLIC_ITEM_FIELDS if k in it and it[k] is not None}
        p = pop.get(int(it.get("id") or 0))
        if p:
            o["popularity_rank"] = p.get("popularity_rank")
            o["popularity_score"] = p.get("popularity_score")
            o["sort_basis"] = p.get("sort_basis") or "초기 추정 인기순(실측 아님)"
        out.append(o)
    return out


def build_items_json(src: dict) -> dict:
    return {
        "schema": 1,
        "brand": src.get("brand", "꿀팁노트"),
        "tagline": src.get("tagline", "쿠팡 꿀템 번호 검색 허브"),
        "hub_url": src.get("hub_url"),
        "disclosure": src.get("disclosure"),
        "updated_at": now_kst(),
        "count": len(src.get("items") or []),
        "categories": src.get("categories") or [],
        "items": public_items(src),
    }


def build_reel_pack(src: dict) -> dict:
    hub = src["hub_url"]
    videos = []
    for it in src["items"]:
        videos.append({
            "no": it["id"],
            "code": it["code"],
            "id": it["id"],
            "title": it["title"],
            "full_title": it.get("full_title"),
            "category": it["category"],
            "category_label": next((f"{c.get('emoji','')} {c.get('label','')}".strip()
                                    for c in src["categories"] if c["key"] == it["category"]), it["category"]),
            "ratio": "9:16",
            "duration_s": 15,
            "hook_1s": it["hook_1s"],
            "points": it["points"],
            "cta": cta_for(it),
            "caption": caption_for(it),
            "labels": LABELS,
            "disclosure": DISCLOSURE,
            "hashtags": hashtags_for(it),
            "storyboard": storyboard_for(it),
            "hub_deeplink": f"{hub}?q={it['id']}",
            "product_url": it["url"],
            "price": it["price"],
            "original_price": it["original_price"],
            "discount_pct": it["discount_pct"],
            "unit": it["unit"],
            "checked_at": it.get("checked_at"),
            "status": "queued",
        })
    return {
        "schema": 1,
        "brand": src.get("brand", "꿀팁노트"),
        "hub_url": hub,
        "updated_at": now_kst(),
        "order": "id ASC (1번 → N번 그대로 제작·업로드)",
        "account": ACCOUNT,
        "rules": {
            "caption_template": CAPTION_TEMPLATE,
            "cta_template": CTA_TEMPLATE,
            "labels": LABELS,
            "disclosure": DISCLOSURE,
            "upload_checklist": UPLOAD_CHECKLIST,
            "prohibited": [
                "가격·성능 과장·허위 표기 금지 (실제 상품 정보·확인가 기준만)",
                "타 계정 영상 재업로드 금지",
                "기계식 TTS 금지 — 자연스러운 사람 목소리 톤",
                "링크 없는 게시·번호 없는 CTA 금지",
            ],
        },
        "count": len(videos),
        "videos": videos,
    }


def _cell(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def render_md(src: dict, pack: dict) -> str:
    hub = src["hub_url"]
    items = src["items"]
    cats = src["categories"]
    L = []
    a = L.append
    a("# 꿀팁노트 — 쿠팡 꿀템 번호 캡션 & 9:16 숏폼 제작 템플릿")
    a("")
    a(f"> **허브 URL**: {hub}")
    a(f"> **계정**: 틱톡 `{ACCOUNT['tiktok']}` · 인스타 릴스 · 유튜브 쇼츠 · 스레드 공통")
    a(f"> **번호 규칙**: {len(items)}개 상품 · `01`→`{items[-1]['code']}` 번호순 고정(빈칸·중복 0건) · 영상 제작·업로드도 **1번 → 2번 → 3번 … 순서 그대로**")
    a(f"> **자동 생성**: `scripts/link_hub_sync.py` · 최종 갱신 {src.get('updated_at','')} (직접 수정하지 말 것 — 원본은 `data/link-hub-products.json`)")
    a("")
    a("---")
    a("")
    a("## 0. 표준 규칙 (모든 영상 공통)")
    a("")
    a("### 캡션 템플릿 (한 줄, 복사해서 그대로 사용)")
    a("```")
    a("(AI활용) 👆<{N}번>검색👆 {상품 후킹 한 줄} [광고] AI 생성 미디어 포함 #{주제} #쿠팡꿀템 #쿠팡추천 #살림템 #쿠팡파트너스")
    a("```")
    a("")
    a("### 9:16 영상 표준 구성 (15초)")
    a("")
    a("| 구간 | 화면 | 자막(예시) |")
    a("|---|---|---|")
    a("| 0.0–1.5초 | 상품 클로즈업 · 강한 첫 장면 | **첫 1.5초 후킹 자막** (아래 번호별 `hook_1s`) |")
    a("| 1.5–4.0초 | 상품 전체 · 단가 표기 | `상품명 · 단가` (예: `100g당 4,255원`) |")
    a("| 4.0–11.0초 | 사용 장면 3컷 | **3줄 핵심 포인트** — 2초에 한 줄씩, 과장 없이 실제 정보만 |")
    a("| 11.0–15.0초 | 프로필 링크 화면 강조 | `👆<N번>검색👆 프로필 링크에서 바로 확인!` |")
    a("")
    a("- 화면 상단·하단에 **`[광고]`** 와 **`AI 생성 미디어 포함`** 를 영상 내내 고정 표시한다.")
    a("- 영상 설명·고정 댓글에 공정위 대가성 고지를 붙인다: `" + DISCLOSURE + "`")
    a("- 마무리 CTA는 모든 영상 동일: `👆<N번>검색👆 프로필 링크에서 바로 확인!`")
    a("")
    a("### 업로드 체크리스트 (틱톡·릴스·쇼츠 공통)")
    for c in UPLOAD_CHECKLIST:
        a(f"- [ ] {c}")
    a("")
    a("### 계정 메모 — 틱톡 `@dangahunter_kr`")
    a(f"- **브랜드 포지션**: {ACCOUNT['brand_position']}")
    a(f"- **이름 제안**: {ACCOUNT['profile_name_suggest']}")
    a(f"- **소개글(안)**: {ACCOUNT['profile_bio_suggest']}")
    a(f"- **짧은 소개(안)**: {ACCOUNT['profile_bio_short']}")
    a(f"- 현재 프로필 링크: `{ACCOUNT['profile_link_current']}` → **`{ACCOUNT['profile_link_new']}` 로 교체**한다.")
    a(f"- **기존 영상 방침**: {ACCOUNT['legacy_video_policy']}")
    a("- **번호 검색 호환**: `6` · `06` · `0006` 어떤 형식으로 입력해도 같은 번호로 바로 매칭(앞자리 0 정규화 · `0001~9999` 확장 호환).")
    a("- **허브 기본 정렬**: 인기순(기본) / 번호순 / 할인순 토글 — 기본 인기순은 실제 판매 데이터가 쌓이면 자동으로 실판매 인기순으로 승격된다.")
    a("- " + ACCOUNT["note"])
    a("- 실제 틱톡 앱 게시물 삭제·프로필 수정은 **계정 로그인/인증이 필요**하므로 자동으로 됐다고 보고하지 않는다.")
    a("")
    a("---")
    a("")
    a("## 1. 번호별 제작 큐 (1번 → " + str(items[-1]["id"]) + "번 순서 고정)")
    a("")
    a("| 번호 | 상품 | 카테고리 | 단가 | 확인가 | 정가 | 할인 |")
    a("|---|---|---|---|---|---|---|")
    for it in items:
        cat = next((f"{c['emoji']} {c['label']}" for c in cats if c["key"] == it["category"]), it["category"])
        a(f"| **{it['code']}** | {_cell(it['title'])} | {cat} | {_cell(it['unit'])} | "
          f"{it['price']:,}원 | {it['original_price']:,}원 | {it['discount_pct']}% |")
    a("")
    a("---")
    a("")
    a("## 2. 번호별 캡션·후킹·포인트 (영상 1편 = 번호 1개)")
    a("")
    for it in items:
        v = next(x for x in pack["videos"] if x["id"] == it["id"])
        a(f"### {it['code']}번 — {it['title']}")
        a("")
        a(f"- **단가**: {it['unit']} · 확인가 **{it['price']:,}원** ({it['discount_pct']}% · 정가 {it['original_price']:,}원) · 확인일 {it.get('checked_at','')}")
        a(f"- **첫 1.5초 후킹 자막**: \"{it['hook_1s']}\"")
        a("- **3줄 핵심 포인트**:")
        for i, p in enumerate(it["points"], 1):
            a(f"  {i}. {p}")
        a(f"- **마무리 CTA**: `{v['cta']}`")
        a("- **표준 캡션**:")
        a("")
        a("```")
        a(v["caption"])
        a("```")
        a("")
        a(f"- 허브 딥링크: {v['hub_deeplink']}")
        a(f"- 상품 링크(허브가 거치는 실제 제휴 URL): {v['product_url']}")
        a("")
    a("---")
    a("")
    a("## 3. 공정위 고지 문구 (본문·고정 댓글용)")
    a("")
    a("```")
    a(DISCLOSURE)
    a("```")
    a("")
    a("허브 페이지 상단·하단에도 같은 고지가 상시 표시된다: "
      "\"이 페이지의 제휴 링크를 통해 구매 시 일정액의 수수료를 제공받을 수 있습니다. 쿠팡 파트너스 활동의 일환입니다.\"")
    a("")
    a("---")
    a("")
    a("## 4. 자동 생성 파일")
    a("")
    a("- `data/link-hub-products.json` — 번호·상품·가격·포인트 원본 (여기만 고치고 스크립트 실행)")
    a("- `data/coupang-reel-pack.json` — 영상 제작 큐(스토리보드·캡션·딥링크) 기계 판독용")
    a("- `captain-command/links/items.json` — 링크 허브 공개 데이터")
    a("")
    return "\n".join(L) + "\n"


def download_images(src: dict, out_items: Path) -> tuple:
    ok, fail = [], []
    try:
        from PIL import Image
    except Exception as e:  # noqa: BLE001
        return ok, [f"Pillow 없음: {e}"]
    base = out_items.parent
    for it in src["items"]:
        u, rel = it.get("image_src"), it.get("image")
        if not u or not rel:
            continue
        try:
            req = urllib.request.Request(u, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Referer": "https://wewinjps.github.io/",
            })
            raw = urllib.request.urlopen(req, timeout=20).read()
            im = Image.open(io.BytesIO(raw)).convert("RGBA")
            bg = Image.new("RGB", (320, 320), (255, 255, 255))
            im.thumbnail((300, 300), Image.LANCZOS)
            bg.paste(im, ((320 - im.width) // 2, (320 - im.height) // 2), im)
            dest = base / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            bg.save(dest, "JPEG", quality=82, optimize=True, progressive=True)
            ok.append(rel)
        except Exception as e:  # noqa: BLE001
            fail.append(f"{rel}: {e}")
    return ok, fail


def main() -> int:
    ap = argparse.ArgumentParser(description="꿀팁노트 쿠팡 꿀템 번호 허브 동기화")
    ap.add_argument("--check", action="store_true", help="검증만 하고 파일을 쓰지 않음")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="items.json 출력 경로")
    ap.add_argument("--no-out", action="store_true", help="items.json 을 쓰지 않음")
    ap.add_argument("--download-images", action="store_true", help="썸네일도 내려받아 img/ 에 저장")
    args = ap.parse_args()

    if not SRC.exists():
        print(f"[ERROR] 원본 없음: {SRC}")
        return 2
    src = load_source()
    errs, warns = validate(src)
    for w in warns:
        print(f"[WARN] {w}")
    if errs:
        for e in errs:
            print(f"[FAIL] {e}")
        return 1
    print(f"[OK] 검증 통과 · 상품 {len(src['items'])}개 · 번호 1..{len(src['items'])} 연속 · 전부 쿠팡 파트너스 링크")
    if args.check:
        return 0

    pack = build_reel_pack(src)
    md = render_md(src, pack)
    REEL_PACK.write_text(json.dumps(pack, ensure_ascii=False, indent=1), encoding="utf-8")
    CAPTIONS.write_text(md, encoding="utf-8")
    print(f"[WRITE] {REEL_PACK.relative_to(ROOT)} ({pack['count']}편)")
    print(f"[WRITE] {CAPTIONS.relative_to(ROOT)} ({len(md):,}자)")

    # 공개 산출물 개인정보 스캔 (캡션 문서는 계정 핸들·허브 URL만 허용)
    for bad in FORBIDDEN_PUBLIC:
        if bad in md:
            print(f"[FAIL] 캡션 문서에 개인정보 의심 문자열: {bad}")
            return 1

    if not args.no_out:
        out = Path(args.out).resolve()
        if out.exists() or out.parent.exists():
            items_doc = build_items_json(src)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(items_doc, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"[WRITE] {out} ({items_doc['count']}개)")
            if args.download_images:
                ok, fail = download_images(src, out)
                print(f"[IMG] 저장 {len(ok)}개 · 실패 {len(fail)}개")
                for f in fail:
                    print(f"  [WARN] {f}")
        else:
            print(f"[SKIP] items.json 출력 폴더가 없습니다: {out.parent} (경로를 --out 으로 지정)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
