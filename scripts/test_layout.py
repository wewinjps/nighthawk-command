#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""레이아웃 자체 점검 — 상단 대표이미지·팩트 분할·구매 진입로·대가성 고지·사이트 규정.

2026-12-16 대표 지시 #41701
  "쿠팡파트너스 연관이 있다면 관련 문구·링크 … 무작정 글만 쫙 적어서 볼사람없다.
   적절히 팩트만 나눠서 보기쉽게 줄맞춰 나열하고 칸을 나누든
   팔려는제품 대표이미지가 상단에 이미지로 나오고(이미지가 가능하다면)
   클릭하면 바로구매가능 진입로도 나오고(가능한범위내)
   모든게 그사이트규정에 맞게 적용되야함"

이 파일이 확인하는 것
  ① 샘플 카드 2종(쿠팡 제휴 · 일반 블로그)을 만들어 **본문 첫 블록이 대표 이미지**인지
  ② 그 이미지에 **클릭 진입로(링크)** 가 걸렸는지, 제휴 글이면 **바로 구매 버튼**이 나오는지
  ③ **대가성 고지** 문구가 본문에 들어갔는지(공정위 추천·보증 심사지침)
  ④ **칸(표)·불릿·소제목**으로 팩트가 나뉘었는지, 한 문단이 420자를 넘지 않는지
  ⑤ 채널별 규정(인스타=프로필 유도, 핀=링크 필드, 공모전=외부 링크 금지)이 지켜지는지
  ⑥ HTML 렌더가 태그 균형·script 0건인지(블로그 HTML 모드)

사용
    python3 scripts/test_layout.py                  # 점검만(통과 0 / 실패 1)
    python3 scripts/test_layout.py --out reports/layout-samples   # 샘플 파일도 저장
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import hero_layout as HL          # noqa: E402
import platform_rate_guard as G   # noqa: E402

CHECKS: list = []


def ok(label: str, cond: bool, detail: str = "") -> None:
    CHECKS.append((bool(cond), label, detail))


def run(out_dir: str = "") -> int:
    os.makedirs(out_dir, exist_ok=True) if out_dir else None

    # ── ① 쿠팡 제휴 글 ─────────────────────────────────────────────────
    cu = dict(HL.sample_coupang())
    rep = HL.apply(cu, "naver_blog")
    first = cu["body"].strip().split("\n\n")[0].strip()
    ok("쿠팡: 본문 최상단이 대표 이미지", first.startswith("[!["), first[:60])
    ok("쿠팡: 이미지에 클릭 진입로", first.startswith("[![") and "](https://" in first, first[:60])
    ok("쿠팡: 바로 구매 진입로(CTA)", "▸ 구매 진입로" in cu["body"] and "바로 구매" in cu["body"])
    a = HL.audit(cu)
    ok("쿠팡: 대가성 고지", a["disclosure"], "공정위 문구")
    ok("쿠팡: 비교표(칸)", a["table"])
    ok("쿠팡: 불릿·번호 정리", a["bullets"] >= 3, f"{a['bullets']}줄")
    ok("쿠팡: 텍스트 벽 없음", not a["wall"], f"최장 문단 {a['longest_para']}자")
    bad = [v for v in HL.compliance("naver_blog", cu) if not v["ok"] and v["level"] == "block"]
    ok("쿠팡: 네이버 규정 통과", not bad, str(bad[:1]))
    guard = G.check("naver_blog", cu["title"], cu["body"], category="coupang")
    ok("쿠팡: 발행 전 게이트 통과", guard["ok"], guard.get("reason", ""))
    html = HL.to_html(cu, "blogger")
    lint_ok, lint_why = G.html_lint(html)
    ok("쿠팡: HTML 태그 균형", lint_ok, lint_why)
    ok("쿠팡: HTML 에 <a><img>", "<a href" in html and "<img" in html)
    ok("쿠팡: HTML 에 구매 버튼", "바로 구매" in html)

    # ── ② 일반 블로그 글 ───────────────────────────────────────────────
    bl = dict(HL.sample_blog())
    HL.apply(bl, "tistory")
    first_b = bl["body"].strip().split("\n\n")[0].strip()
    ok("블로그: 본문 최상단이 대표 이미지", first_b.startswith("[!["), first_b[:60])
    ok("블로그: 이어서 볼 곳(진입로)", "▸ 이어서 볼 곳" in bl["body"])
    ok("블로그: 제휴 고지 없음(제휴 아님)", not HL.audit(bl)["disclosure"])
    ok("블로그: 표(칸) 포함", HL.audit(bl)["table"])

    # ── ③ 채널별 규정 분기 ─────────────────────────────────────────────
    ig = dict(HL.sample_coupang())
    HL.apply(ig, "instagram")
    ok("인스타: 프로필 유도(캡션 링크 대신)", "프로필" in ig["body"] and "첫 댓글" in ig["body"])
    ok("인스타: 캡션 한도", len(ig["body"]) < 2200, f"{len(ig['body'])}자")
    ok("인스타: 규정 통과", not [v for v in HL.compliance("instagram", ig) if not v["ok"] and v["level"] == "block"])
    pin = dict(HL.sample_coupang())
    HL.apply(pin, "pinterest")
    ok("핀: 링크 필드 사용(본문 링크 최소)", HL.rules("pinterest")["image_link"] == "native")
    ct = {"id": "t1", "category": "contest", "title": "공모전 기획서", "body": "## 개요\n내용 https://example.com 안내"}
    rep_ct = HL.apply(ct, "contest")
    ok("공모전: 레이아웃 미적용(제출 요강 우선)", bool(rep_ct["skipped"]) and "▸ 구매 진입로" not in ct["body"])

    # ── ④ 팩트 분할 — 긴 문단이 실제로 나뉘는가 ─────────────────────────
    wall = " ".join(["이 문장은 문단이 길어졌을 때 자동으로 나뉘는지 확인하기 위한 문장입니다."] * 14)
    split, n = HL.split_wall(wall)
    ok("팩트 분할: 긴 문단 분할", n >= 1 and not HL.audit(split)["wall"], f"{n}건 분할")

    # ── 샘플 파일 저장 ────────────────────────────────────────────────
    if out_dir:
        files = {
            "coupang-affiliate.md": cu["body"],
            "coupang-affiliate.html": HL.to_html(cu, "blogger"),
            "blog-general.md": bl["body"],
            "blog-general.html": HL.to_html(bl, "tistory"),
            "instagram-caption.txt": HL.to_plain(ig),
            "report.json": json.dumps({"coupang": HL.audit(cu), "blog": HL.audit(bl),
                                       "compliance": HL.compliance("naver_blog", cu)},
                                      ensure_ascii=False, indent=1),
        }
        for name, text in files.items():
            with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
                f.write(text if text.endswith("\n") else text + "\n")

    fails = [c for c in CHECKS if not c[0]]
    for good, label, detail in CHECKS:
        print(f"  {'✅' if good else '❌'} {label}" + (f" — {detail}" if detail and not good else ""))
    print(("✅ 레이아웃 점검 통과" if not fails else f"❌ 레이아웃 점검 실패 {len(fails)}건") +
          f" — {len(CHECKS)}항목" + (f" · 샘플 {out_dir}" if out_dir else ""))
    return 0 if not fails else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="레이아웃(상단이미지·진입로·고지) 자체 점검")
    ap.add_argument("--out", default="", help="샘플 파일을 저장할 폴더")
    a = ap.parse_args()
    return run(a.out)


if __name__ == "__main__":
    sys.exit(main())
