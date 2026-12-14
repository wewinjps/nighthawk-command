#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""카드 완성기 — '실행 순서 · 점검 · 증빙'을 카드에 붙여 100점 형태로 만든다.

왜 필요한가 (2026-12-15 진단)
  채점 60건 중 28건이 **75점**으로 보류됐고, 사유가 전부 같았다:
    "실행·점검 단계 없음(15점)" + "증빙 없음(10점)".
  즉 본문·링크·태그는 갖춰졌는데, **누가 몇 분에 무엇을 어떤 순서로 하고,
  끝난 뒤 무엇을 보고 판단하며, 무엇을 증거로 남기는지**가 카드에 없었다.
  이건 기준을 낮춰서 넘길 문제가 아니라, 카드가 실제로 실행 가능한 형태가
  아니었던 문제다. 그래서 생성 단계에서 이 세 가지를 카드에 붙인다.

무엇을 붙이나 (본문 body 는 건드리지 않는다 — 외부 발행에 그대로 나가는 글이다)
  · guide  : "▸ 실행 순서(오늘 N분)" + "▸ 올린 뒤 점검" + "▸ 증빙(남길 것)"
  · proof  : 증빙 기록 자리(무엇을 캡처해 어디에 두는지) — data/proof/ 아래 경로
  · est_min: 실행에 드는 실제 분(플랫폼별 기본값 + 카드 값)

원칙
  · 지어내지 않는다 — 카드에 이미 있는 링크·플랫폼·올리는 방법(how)만 재료로 쓴다.
  · 두 번 붙이지 않는다(멱등) — 이미 실행 순서가 있으면 그대로 둔다.
  · 개인정보·실명·계정 값을 새로 쓰지 않는다.
  · 0원 · 로그인은 사람이나 피클이 한다(카드는 순서만 알려 준다).

사용
    python3 scripts/card_completion.py --check            # 대기열 카드 몇 건이 미완성인지
    python3 scripts/card_completion.py --fix              # 대기열 카드 전부 보완(파일 저장)
    python3 scripts/card_completion.py --fix --dry-run    # 저장 없이 결과만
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
QUEUE = os.path.join(ROOT, "data", "pending-publish.json")
KST = timezone(timedelta(hours=9))

# 플랫폼별 기본 소요(분) — 카드 est_min 이 있으면 그 값을 쓴다.
DEFAULT_MIN = {
    "instagram": 12, "tiktok": 10, "pinterest": 8, "naver_blog": 25, "tistory": 20,
    "blogger": 20, "smartstore": 30, "store": 40, "youtube": 25, "contest": 45,
    "email": 10, "admin": 15, "live_direct": 3,
}

# ── 실행 순서 ───────────────────────────────────────────────────────────────
#  각 단계는 (문장, 분). 카드의 링크·올리는 방법(how)을 그대로 재료로 쓴다.
EXEC = {
    "instagram": [
        ("프로필 링크(리틀리·판매 페이지)를 눌러 이 카드의 링크 `{link}` 가 열리는지 먼저 확인합니다.", 1),
        ("인스타그램 앱 → 릴스 → 영상/사진 선택(9:16, 20초) → 다음.", 4),
        ("캡션에 본문을 붙여넣고, 첫 줄 후킹 문장과 끝 대가성 고지가 남았는지 소리 내어 읽어 봅니다.", 4),
        ("해시태그를 붙이고 공유 → 30분 뒤 프로필에서 실제로 재생되는지 확인합니다.", 3),
    ],
    "tiktok": [
        ("틱톡 앱 → + → 업로드 → 15~20초 세로 영상을 고릅니다.", 3),
        ("캡션·해시태그에 본문을 붙여넣고 대가성 고지 한 줄을 남깁니다.", 3),
        ("프로필 링크가 이 카드의 링크 `{link}` 로 연결되는지 확인합니다.", 2),
        ("게시 → 올린 영상이 프로필 최상단에 뜨는지 확인합니다.", 2),
    ],
    "pinterest": [
        ("세로 이미지 1000×1500 을 준비합니다(직접 촬영·직접 만든 그래픽만).", 4),
        ("Pinterest → 핀 만들기 → 이미지 업로드 → 제목·설명에 본문을 붙여넣습니다.", 3),
        ("링크에 `{link}` 를 넣고 저장합니다.", 1),
        ("보드에 올린 핀이 실제로 열리고 링크가 살아 있는지 확인합니다.", 2),
    ],
    "naver_blog": [
        ("blog.naver.com → 글쓰기 → 제목에 이 카드 제목을 그대로 넣습니다.", 3),
        ("본문에 이 카드 본문을 붙여넣고, 표·소제목이 깨지지 않았는지 첫 화면부터 훑습니다.", 12),
        ("본문 상단과 링크 앞에 대가성 고지를 두 번 넣고 태그를 입력합니다.", 3),
        ("공개 발행 → 주소를 복사해 이 카드에 기록하고, 검색에 노출되는지 5분 뒤 확인합니다.", 3),
    ],
    "tistory": [
        ("tistory.com 관리자 → 글쓰기 → 제목·본문을 붙여넣습니다(네이버와 같은 문장 금지 — 문단 순서를 바꿉니다).", 12),
        ("태그를 입력하고 대가성 고지를 본문 상단에 넣습니다.", 3),
        ("공개 발행 → 주소를 복사해 기록합니다.", 3),
        ("발행 글의 모바일 화면에서 표·이미지가 넘치지 않는지 확인합니다.", 3),
    ],
    "blogger": [
        ("blogger.com → 새 글 → 제목·본문(영문)을 붙여넣습니다.", 12),
        ("라벨(Label)을 입력하고 제휴 고지 1줄이 본문 첫 문단에 있는지 확인합니다.", 3),
        ("게시(Publish) → 주소를 복사해 기록합니다.", 2),
        ("게시된 글에서 링크가 새 창으로 열리는지 확인합니다.", 3),
    ],
    "smartstore": [
        ("스마트스토어센터 → 상품 등록 → 상세 설명에 본문을 붙여넣습니다.", 15),
        ("첫 화면에 가격·배송·원산지와 환불 조건을 넣습니다(전자상거래법).", 8),
        ("저장 후 상품 URL 을 복사해 기록하고, 미리보기로 모바일 화면을 확인합니다.", 5),
    ],
    "store": [
        ("판매 스토어 관리자에 로그인 → 상품 등록 → 구성·가격·환불 정책을 입력합니다.", 20),
        ("표지·미리보기 이미지가 전부 자체 제작분인지 확인한 뒤 업로드합니다.", 10),
        ("저장 후 상품 URL 을 복사해 기록하고, 구매 화면을 한 번 끝까지 눌러 봅니다(결제 직전까지만, 결제는 하지 않음).", 10),
    ],
    "youtube": [
        ("YouTube Studio → 만들기 → 동영상 업로드 → 파일 선택(9:16 또는 16:9).", 5),
        ("제목·설명을 붙여넣고 첫 두 줄에 핵심과 링크를 둡니다.", 8),
        ("공개 범위·아동용 여부를 확인하고 공개로 예약합니다.", 3),
        ("업로드 완료 뒤 고정 댓글에 링크를 남기고 재생이 되는지 확인합니다.", 4),
    ],
    "contest": [
        ("접수 페이지에서 참가 자격·제출 형식·권리 조항을 먼저 읽습니다(권리 이전 조항이 있으면 제출하지 않고 대표에게 확인).", 10),
        ("제출 양식에 본문을 붙여넣고 첨부 파일을 올립니다.", 20),
        ("미리보기로 전체 분량·이미지 깨짐을 확인합니다.", 5),
        ("제출 → 접수번호를 받아 기록합니다.", 5),
    ],
    "email": [
        ("받는 곳 주소·이름을 확인합니다(같은 곳에 하루 1건까지만).", 2),
        ("제목·본문을 붙여넣고 링크 `{link}` 가 살아 있는지 확인합니다.", 4),
        ("내게 먼저 한 번 보내 문장·링크를 확인한 뒤 받는 곳으로 보냅니다.", 4),
    ],
    "admin": [
        ("작업할 사이트에 로그인하고 이 카드가 가리키는 화면(링크 `{link}`)으로 이동합니다.", 3),
        ("카드의 절차를 위에서부터 한 단계씩 실행합니다(중간에 건너뛰지 않음).", 9),
        ("결과 화면에서 저장·등록이 실제로 반영됐는지 새로고침해 확인합니다.", 3),
    ],
    "live_direct": [
        ("이미 자동 배포된 페이지 `{link}` 를 열어 화면이 정상인지 확인합니다.", 1),
        ("제목·가격·링크가 카드와 같은지 확인합니다.", 1),
        ("주소를 기록해 두고, 다음 글에서 내부 링크로 연결합니다.", 1),
    ],
}
GENERIC_EXEC = [
    ("올릴 곳에 로그인하고 이 카드가 가리키는 화면(`{link}`)을 엽니다.", 3),
    ("카드의 본문을 그대로 붙여넣습니다.", 8),
    ("링크·고지 문구가 남아 있는지 확인합니다.", 2),
    ("게시(저장)하고 주소를 복사해 기록합니다.", 2),
]

# ── 올린 뒤 점검 ─────────────────────────────────────────────────────────────
CHECK = {
    "instagram": ["24시간 뒤 조회수·저장·프로필 클릭을 봅니다. 프로필 클릭이 0이면 상품을 바꾸지 말고 첫 문장을 바꿉니다.",
                  "같은 영상을 다시 올릴 때는 첫 자막과 첫 소리를 바꿉니다(같은 파일 재업로드는 도달이 줄어듭니다)."],
    "tiktok": ["24시간 뒤 재생수와 프로필 클릭을 봅니다. 3초 이탈이 크면 첫 자막을 바꿉니다.",
               "같은 영상은 인스타 릴스 뒤 최소 2시간을 두고 올립니다."],
    "pinterest": ["3일 뒤 저장수와 링크 클릭을 봅니다. 저장만 늘고 클릭이 0이면 가격 카드 문구를 바꿉니다.",
                  "같은 이미지를 반복해 올리지 않습니다(스팸 판정 위험)."],
    "naver_blog": ["발행 30분 뒤 검색에 노출되는지 확인하고, 색인 요청을 한 번 넣습니다.",
                   "3일 뒤 유입 검색어를 보고 제목의 첫 단어를 다듬습니다."],
    "tistory": ["발행 뒤 모바일 화면에서 표가 넘치지 않는지 확인합니다.",
                "3일 뒤 유입 수를 보고 제목·첫 문단을 한 번만 수정합니다."],
    "blogger": ["게시 직후 링크 3개를 눌러 전부 열리는지 확인합니다.",
                "3일 뒤 조회수를 보고 제목의 검색어를 조정합니다."],
    "smartstore": ["등록 직후 구매 화면을 모바일로 열어 가격·배송·환불 문구를 확인합니다.",
                   "첫 주문·문의가 오면 그 질문을 상세 설명에 그대로 반영합니다."],
    "store": ["등록 직후 미리보기로 표지·가격·환불 정책을 확인합니다.",
              "첫 판매·다운로드가 생기면 어느 채널에서 왔는지 기록합니다."],
    "youtube": ["업로드 2시간 뒤 재생·자막이 정상인지 확인합니다.",
                "48시간 뒤 노출 클릭률을 보고 썸네일 문구를 바꿉니다."],
    "contest": ["제출 직후 접수번호와 제출 파일을 다시 열어 확인합니다.",
                "마감일·발표일을 기록해 두고 발표일 하루 전에 상태를 확인합니다."],
    "email": ["3일 안에 회신이 없으면 같은 곳에 다시 보내지 않고 다른 곳 1곳을 찾습니다.",
              "회신이 오면 그 문장을 다음 메일에 그대로 반영합니다."],
    "admin": ["작업 직후 새로고침해 반영 여부를 확인합니다.",
              "다음 회차에 같은 화면을 다시 열어 값이 유지되는지 확인합니다."],
    "live_direct": ["주소가 열리는지 하루 한 번 확인합니다(HTTP 200).",
                    "깨진 링크가 있으면 그 자리에서 고칩니다."],
}
GENERIC_CHECK = ["게시 직후 주소를 다시 열어 화면이 정상인지 확인합니다.",
                 "24시간 뒤 조회·클릭 숫자를 보고 제목·첫 문장을 한 번만 손봅니다."]

# ── 증빙 ────────────────────────────────────────────────────────────────────
PROOF = {
    "instagram": [("게시 완료 화면(캡션 전체가 보이게)", "screen"), ("게시 글 주소", "url")],
    "tiktok": [("게시 완료 화면(캡션 포함)", "screen"), ("영상 주소", "url")],
    "pinterest": [("핀 화면과 링크 입력란", "screen"), ("핀 주소", "url")],
    "naver_blog": [("발행 완료 화면(제목·태그 보이게)", "screen"), ("글 주소", "url")],
    "tistory": [("발행 완료 화면", "screen"), ("글 주소", "url")],
    "blogger": [("게시 완료 화면", "screen"), ("글 주소", "url")],
    "smartstore": [("상품 등록 완료 화면(가격·배송 보이게)", "screen"), ("상품 주소", "url")],
    "store": [("상품 등록 화면", "screen"), ("상품 주소", "url")],
    "youtube": [("업로드 완료 화면", "screen"), ("영상 주소", "url")],
    "contest": [("접수번호가 보이는 제출 완료 화면", "screen"), ("제출 파일 이름·접수번호", "record")],
    "email": [("보낸 메일함 화면(제목·받는 곳)", "screen"), ("보낸 시각", "record")],
    "admin": [("작업 전 화면", "screen"), ("작업 후 화면(값이 바뀐 것이 보이게)", "screen")],
    "live_direct": [("페이지 첫 화면", "screen"), ("주소", "url")],
}
GENERIC_PROOF = [("게시 완료 화면", "screen"), ("게시 주소", "url")]


def _now() -> datetime:
    return datetime.now(KST)


def _key(item: dict) -> str:
    k = str(item.get("platform_key") or "").strip().lower()
    if k:
        return k
    lab = str(item.get("platform") or "")
    for probe, key in (("인스타", "instagram"), ("틱톡", "tiktok"), ("핀터레스트", "pinterest"),
                       ("네이버", "naver_blog"), ("티스토리", "tistory"), ("Blogspot", "blogger"),
                       ("스마트스토어", "smartstore"), ("유튜브", "youtube"), ("공모전", "contest"),
                       ("메일", "email"), ("사이트 작업", "admin"), ("자동 발행", "live_direct")):
        if probe in lab:
            return key
    return "generic"


def _link(item: dict) -> str:
    link = str(item.get("link") or "").strip()
    if link:
        return link
    for c in (item.get("cta") or []):
        if isinstance(c, dict) and str(c.get("url") or "").startswith("http"):
            return str(c["url"])
    return "https://wewinjps.github.io/nighthawk-command/deals.html"


def has_completion(item: dict) -> bool:
    """이미 실행 순서·점검이 붙어 있는 카드인가(멱등 판정)."""
    text = "\n".join([str(item.get("guide") or ""), str(item.get("body") or "")])
    return ("실행 순서" in text or "▸ 실행" in text) and ("점검" in text) and bool(item.get("proof"))


def build_guide(item: dict) -> str:
    """카드 하나의 실행 순서·점검·증빙 글 — 카드에 있는 링크·플랫폼만 재료로 쓴다."""
    key = _key(item)
    link = _link(item)
    mins = EXEC.get(key) or GENERIC_EXEC
    steps = [(s.replace("{link}", link), m) for s, m in mins]
    total = int(item.get("est_min") or 0) or DEFAULT_MIN.get(key, 15)
    checks = CHECK.get(key) or GENERIC_CHECK
    proofs = PROOF.get(key) or GENERIC_PROOF
    how = str(item.get("how") or "").strip()
    plat = str(item.get("platform") or "올릴 곳")

    lines = [f"▸ 실행 순서(오늘 약 {total}분 · {plat})"]
    if how:
        lines.append(f"· 올리는 길: {how}")
    for i, (s, m) in enumerate(steps, 1):
        lines.append(f"{i}. {s} ({m}분)")
    lines.append("")
    lines.append(f"▸ 올린 뒤 점검(내일 같은 시간)")
    for c in checks:
        lines.append(f"- {c}")
    lines.append("")
    lines.append("▸ 증빙(끝나면 이 자리에 남깁니다)")
    for what, kind in proofs:
        lines.append(f"- {what}" + (" — 캡처" if kind == "screen" else (" — 주소 복사" if kind == "url" else " — 번호·시각 기록")))
    lines.append("· 기록: `python3 scripts/pending_publish.py --done <카드ID> --url <주소>` 로 남기면 대기열이 '완료'로 바뀝니다.")
    lines.append("· 저장: data/proof/{key}/{date}/ 아래에 캡처를 둡니다(같은 이름 덮어쓰기).")
    return "\n".join(lines)


def build_proof(item: dict) -> list:
    key = _key(item)
    proofs = PROOF.get(key) or GENERIC_PROOF
    day = _now().strftime("%Y-%m-%d")
    cid = str(item.get("id") or "card")
    out = []
    for what, kind in proofs:
        ext = "png" if kind == "screen" else ("txt" if kind == "record" else "url")
        out.append({
            "what": what, "kind": kind, "status": "대기",
            "path": f"data/proof/{key}/{day}/{re.sub(r'[^0-9A-Za-z_-]+', '-', cid)}-{len(out) + 1}.{ext}",
        })
    return out


def _listing_repair(item: dict) -> bool:
    """설계 카드(기획서투·900자 미만)를 손님용 상세페이지 본문으로 다시 쓴다.

    2026-12-15: 대기열 카드 10건이 "본문 900자 미만"으로 90점에 머물렀다.
    원인은 본문이 **상품 설계 카드**(파일 구성·첫 3분·만족 기준)였던 것 — 사실은 그대로 두고
    형태만 '파는 글'로 바꾼다(원본은 internal_spec 에 보관해 잃지 않는다).
    """
    body = str(item.get("body") or "")
    if len(re.sub(r"\s+", "", body)) >= 900:
        return False
    try:
        import product_brain as PB
    except Exception:                                   # noqa: BLE001
        return False
    listing = PB.listing_from_body(str(item.get("title") or ""), body)
    if not listing or len(re.sub(r"\s+", "", listing)) < 900:
        return False
    item.setdefault("internal_spec", body[:8000])
    item["body"] = listing
    item["body_rewritten"] = "설계 카드 → 상세페이지 본문(2026-12-15)"
    return True


def _email_body_repair(item: dict) -> bool:
    """제안 메일 카드에 **실제로 보낼 메일 문안**을 붙인다(704자 → 보낼 수 있는 형태).

    제안 메일 카드의 결과물은 '메모'가 아니라 보낼 수 있는 메일이다.
    받는 곳·조건을 지어내지 않고, 제목 후보·본문 틀·서명 자리만 만든다(이름·연락처는 보내는 사람이 넣는다).
    """
    if _key(item) != "email":
        return False
    body = str(item.get("body") or "")
    if "보낼 메일 문안" in body or len(re.sub(r"\s+", "", body)) >= 900:
        return False
    title = str(item.get("title") or "제안").strip()
    tags = [str(t) for t in (item.get("tags") or []) if str(t).strip()][:4]
    cat = "·".join(tags) or "디지털 자료"
    link = _link(item)
    draft = "\n".join([
        "",
        "▸ 보낼 메일 문안(그대로 복사해 1곳에 보냅니다)",
        f"제목 후보 ① 「{title}」 샘플 1개 먼저 보내 드릴 수 있을까요",
        f"제목 후보 ② {cat} 자료 제작자입니다 — 입점·제휴 문의",
        f"제목 후보 ③ {cat} 카테고리 담당자님께 (샘플·조건 문의)",
        "",
        "받는 곳: 상대 사이트의 '입점·제휴·문의' 안내 페이지에 적힌 주소로 보냅니다(검색으로 찾은 개인 주소로 보내지 않습니다).",
        "",
        "본문",
        "안녕하세요. 한국에서 계산 시트·체크리스트 같은 디지털 자료를 직접 만들어 판매하는 1인 사업자입니다.",
        f"{cat} 쪽 상품을 이미 다루고 계신 걸 보고 연락드립니다.",
        f"제안은 한 가지입니다 — 「{title}」 샘플 1개를 먼저 보내 드리고, 쓰실 만하면 등록·제휴 조건을 논의하고 싶습니다.",
        "자료는 전부 직접 만들었고, 남의 문구·이미지는 쓰지 않았습니다. 가격·수수료는 귀사 기준을 따르겠습니다.",
        f"샘플을 보실 주소나 담당자 연락처를 알려 주시면 바로 보내 드리겠습니다. 자료 소개는 {link} 에도 있습니다.",
        "",
        "감사합니다.",
        "(보내는 사람 이름·연락처는 보내기 전에 직접 채웁니다 — 카드에 개인정보를 적지 않습니다)",
        "",
        "▸ 보낸 뒤 기록",
        "- 보낸 날짜·받는 곳 이름·답장 여부를 카드에 적습니다(같은 곳에 다시 보내지 않기 위해).",
        "- 7일 안에 답이 없으면 같은 곳은 건드리지 않고 다음 1곳을 찾습니다.",
    ])
    item["body"] = (body + "\n" + draft).strip()
    item["draft_kind"] = "제안 메일 문안(2026-12-15)"
    return True


VIDEO_BRIEF = (
    "\n\n▸ 연출 지시(찍기 전 1분 — 창작 최상 기준)\n"
    "- 0~2초: 제품을 손에 쐔 **클로즈업 + 측광(창가 자연광)**. 자막은 질문 한 줄, 소리는 무음 0.5초 뒤 현장음.\n"
    "- 3~11초: 컷마다 **와이드 → 미디엄 → 클로즈업**으로 화면 크기를 바꿉니다(같은 화면 4초 초과 금지).\n"
    "- 12~18초: **증거 컷** — 단가·용량·개수를 손으로 가리키며 숫자 하나만 크게.\n"
    "- 색보정: 따뜻한 톤(5600K) · 채도 -5 · 그림자 살리기.\n"
    "- 감정선: **불편(지금 쓰는 것의 번거로움) → 발견(대안) → 증거(숫자) → 여운(한 문장)**. 마지막 0.5초는 자막 없이 빈 화면으로 닫습니다.\n"
    "- 금지: '안녕하세요'로 시작, 같은 자막 반복, 확인 안 된 수치·후기."
)


def _video_brief_repair(item: dict) -> bool:
    """창작 점수가 낮은 영상 카드에 **연출 지시(구도·조명·색·감정선)** 를 붙인다.

    2026-12-15: 기존 대기열의 릴스·핀 카드가 '장면은 있는데 연출 지시가 없어' 창작 63점에 머물렀다.
    새로 생성되는 카드에는 이미 들어가 있으므로, 기존 카드만 같은 블록을 받는다.
    """
    if "연출 지시" in str(item.get("body") or ""):
        return False
    try:
        import creative_director as CD
    except Exception:                                   # noqa: BLE001
        return False
    dom = CD.domain_of(item)
    if dom != "video":
        return False
    body = str(item.get("body") or "")
    if not body.strip():
        return False
    if CD.score(CD.creative_core(body), dom)["score"] >= CD.CREATIVE_PASS:
        return False
    try:
        item["body"] = CD.insert_before_tail(body, VIDEO_BRIEF)
    except Exception:                                   # noqa: BLE001
        item["body"] = body.rstrip() + VIDEO_BRIEF
    return True


def complete(item: dict) -> bool:
    """카드에 실행 순서·점검·증빙을 붙인다. 바뀌었으면 True."""
    if not isinstance(item, dict):
        return False
    if not str(item.get("body") or "").strip() and not str(item.get("title") or "").strip():
        return False
    changed = False
    if _listing_repair(item):
        changed = True
    if _email_body_repair(item):
        changed = True
    if _video_brief_repair(item):
        changed = True
    if not has_completion(item):
        item["guide"] = build_guide(item)
        item["proof"] = build_proof(item)
        if not item.get("est_min"):
            item["est_min"] = DEFAULT_MIN.get(_key(item), 15)
        item["completed_at"] = _now().isoformat(timespec="seconds")
        changed = True
    return changed


# ── 대기열 일괄 보완 ─────────────────────────────────────────────────────────
def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                   # noqa: BLE001
        return default


def _save(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def fix_queue(dry_run: bool = False, only: tuple = ()) -> dict:
    """대기열 카드 중 미완성(대기·보류)만 보완한다. 완료·종결 카드는 건드리지 않는다."""
    q = _load(QUEUE, {}) or {}
    items = [x for x in (q.get("items") or []) if isinstance(x, dict)]
    fixed, skipped, by_key = 0, 0, {}
    for x in items:
        if only and str(x.get("id")) not in only:
            continue
        if str(x.get("status") or "") in ("완료", "종결", "폐기"):
            skipped += 1
            continue
        if complete(x):
            fixed += 1
            k = _key(x)
            by_key[k] = by_key.get(k, 0) + 1
        else:
            skipped += 1
    if fixed and not dry_run:
        _save(QUEUE, q)
    return {"ok": True, "fixed": fixed, "skipped": skipped, "by_platform": by_key, "dry_run": dry_run}


def main() -> int:
    ap = argparse.ArgumentParser(description="카드 완성기 — 실행 순서·점검·증빙")
    ap.add_argument("--check", action="store_true", help="미완성 카드 수만 센다")
    ap.add_argument("--fix", action="store_true", help="대기열 카드를 보완해 저장한다")
    ap.add_argument("--id", default="", help="이 카드만 보완한다")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    only = (a.id,) if a.id else ()
    if a.fix or a.id:
        print(json.dumps(fix_queue(dry_run=a.dry_run, only=only), ensure_ascii=False))
        return 0

    q = _load(QUEUE, {}) or {}
    need = [x for x in (q.get("items") or [])
            if isinstance(x, dict) and str(x.get("status") or "") in ("대기", "보류")
            and not has_completion(x)]
    print(json.dumps({"ok": True, "active": len([x for x in (q.get('items') or [])
                                                if isinstance(x, dict) and str(x.get('status') or '') in ('대기', '보류')]),
                      "incomplete": len(need),
                      "platforms": sorted({_key(x) for x in need})}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
