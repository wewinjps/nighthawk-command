#!/usr/bin/env python3
"""나이트호크 발행 대기열 — 나이트호크가 만든 카드를 '바로 올릴 수 있는 형태'로 뽑아 둔다.

왜 필요한가
  초안 JSON 만 쌓으면 빈 깡통이다(대표 지시 #30895). 외부 사이트(네이버·티스토리·인스타·유튜브·스토어)에
  실제로 올리는 건 로그인이 필요하므로, 나이트호크는 '제목·본문·태그·링크·올릴 곳·방법'까지 완성된
  한 건씩을 data/pending-publish.json 에 쌓고, 피클은 그걸 그대로 가져가 올린 뒤 URL 만 기록한다.

쓰는 법(피클·사람 공통)
    python3 scripts/pending_publish.py --list            # 대기열 보기(우선순위 순)
    python3 scripts/pending_publish.py --claim 5         # 다음 5건을 그대로 출력(붙여넣기용)
    python3 scripts/pending_publish.py --done pp-... --url https://...   # 실제 게시 완료 기록
    python3 scripts/pending_publish.py --hold pp-...     # 보류(이유는 --note)

  · 완료 기록은 data/daily-reports/{오늘}.json 의 done 배열에도 '실제 게시 완료'로 들어간다.
  · 대기열은 60건까지만 유지한다(오래된 완료 → 오래된 대기 순으로 정리).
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
KST = timezone(timedelta(hours=9))

QUEUE = os.path.join(ROOT, "data", "pending-publish.json")
DAILY_DIR = os.path.join(ROOT, "data", "daily-reports")
INDEX = os.path.join(ROOT, "data", "reports-index.json")
CONTENT = os.path.join(ROOT, "data", "auto-content.json")

MAX_ITEMS = 60
NEW_PER_RUN = 14

DEALS = "https://wewinjps.github.io/nighthawk-command/deals.html"

SCRUB = [
    (re.compile(r"장평세"), "창작자"),
    (re.compile(r"김하늘"), "창작자"),
    (re.compile(r"㈜\s*선행"), "창작자 법인"),
    (re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"), ""),
    (re.compile(r"\b01\d[-.\s]?\d{3,4}[-.\s]?\d{4}\b"), ""),
    (re.compile(r"대구광역시[^\s,.]*"), "대구"),
]

# 카테고리 → 올릴 곳(플랫폼) · 올리는 방법 · 우선순위
PLATFORMS = {
    "coupang": [
        ("인스타 릴스", "instagram", "인스타그램 앱 > 릴스 > 영상/사진 선택 > 캡션 붙여넣기 > 해시태그 > 공유",
         "릴스 캡션은 3줄 + 해시태그 8개. 링크는 프로필 링크(리틀리)에 넣고 캡션에는 '프로필 링크'로 안내"),
        ("핀터레스트", "pinterest", "Pinterest > 핀 만들기 > 이미지 업로드 > 제목·설명 붙여넣기 > 링크 입력 > 게시",
         "세로 이미지(1000×1500) 필수. 설명 첫 문장에 상품명을 넣습니다"),
    ],
    "content": [
        ("네이버 블로그", "naver_blog", "blog.naver.com > 글쓰기 > 제목·본문 붙여넣기 > 태그 입력 > 발행 > 주소 복사",
         "본문 1,800자 이상 유지 · 발행 후 '네이버 검색 등록'에서 색인 요청"),
        ("티스토리", "tistory", "tistory.com 관리자 > 글쓰기 > 제목·본문 > 태그 > 공개 발행 > 주소 복사",
         "네이버와 같은 문장을 쓰지 말고 문단 순서를 바꿔 재구성합니다"),
    ],
    "storefront": [
        ("스마트스토어", "smartstore", "스마트스토어센터 > 상품 등록 > 상세 설명에 본문 붙여넣기 > 저장 후 상품 URL 복사",
         "상세페이지 첫 화면에 가격·배송·원산지를 넣습니다(전자상거래법)"),
    ],
    "youtube": [
        ("유튜브 업로드", "youtube", "YouTube Studio > 만들기 > 동영상 업로드 > 제목·설명 붙여넣기 > 공개",
         "설명 첫 두 줄에 핵심 + 링크, 고정 댓글에 상품 허브 링크"),
    ],
    "contest": [
        ("공모전 접수", "contest", "공모전 접수 페이지 > 제출 양식 작성 > 첨부 > 제출 > 접수번호 캡처",
         "권리 이전 조항 확인 후 제출(대표 승인 필요)"),
    ],
    "growth": [
        ("제안 메일", "email", "메일 앱 > 새 메일 > 제목·본문 붙여넣기 > 받는 곳 확인 > 보내기",
         "제안 메일은 1건씩. 발송 전 받는 곳·첨부 확인"),
    ],
    "affiliate": [
        ("블로그·SNS", "naver_blog", "블로그 > 글쓰기 > 본문 붙여넣기 > 대가성 고지 확인 > 발행",
         "제휴 링크에는 대가성 고지를 본문 상단에 넣습니다"),
    ],
}
PRIORITY = {"contest": 1, "coupang": 2, "content": 3, "storefront": 4, "youtube": 5, "affiliate": 6, "growth": 7}


def _now() -> datetime:
    return datetime.now(KST)


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                    # noqa: BLE001
        return default


def scrub(text: str) -> str:
    out = str(text or "")
    for pat, rep in SCRUB:
        out = pat.sub(rep, out)
    return out


def _tags(item: dict) -> list[str]:
    tags = [scrub(t).strip("# ") for t in (item.get("tags") or []) if t]
    kind = scrub(item.get("kind") or "").split()[0] if item.get("kind") else ""
    if kind and kind not in tags:
        tags.append(kind)
    tags = [t for t in tags if t]
    return tags[:10] or ["마트", "소상공인", "무료자료"]


def _plain(text: str) -> str:
    """블로그·SNS 에 그대로 붙여넣을 수 있게 마크다운 기호를 걷어낸다."""
    out = []
    for line in str(text or "").splitlines():
        r = line.rstrip()
        if not r.strip():
            out.append("")
            continue
        if r.startswith("|"):
            cells = [c.strip() for c in r.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            out.append(" · ".join(c for c in cells if c))
            continue
        r = re.sub(r"^#+\s*", "", r).replace("▸", "▶").replace("**", "").replace("`", "")
        r = re.sub(r"^[-•]\s+", "· ", r)
        out.append(r)
    txt = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", txt).strip()


def _body(item: dict, platform_note: str) -> str:
    body = _plain(scrub(item.get("body") or "")).strip()
    cta = (item.get("cta") or [{}])[0] or {}
    link = cta.get("url") or DEALS
    # 피클 홍보 카드는 추천 링크를 그대로 둔다(허브 주소로 바꾸면 추천코드가 죽는다).
    is_ref = bool(item.get("referral_code"))
    if "wewinjps.github.io" not in link and not is_ref:
        link = DEALS
    if is_ref:
        tail = (f"\n\n▸ 초대 링크 (추천코드 {item.get('referral_code')})\n{link}\n\n"
                f"▸ 올리는 요령\n{platform_note}\n\n"
                "※ 보상은 '친구가 초대 링크로 가입을 마치면 양쪽에 전체 초기화 티켓'뿐입니다. "
                "현금·수익 보장 표현은 쓰지 않습니다.")
    else:
        tail = (f"\n\n▸ 자료·가격 링크\n{link}\n\n"
                f"▸ 올리는 요령\n{platform_note}\n\n"
                "※ 이 글은 쿠팡 파트너스 활동의 일환으로 일정액의 수수료를 제공받습니다(해당 상품 링크 포함 시).")
    return body + tail


def load_queue() -> dict:
    q = _load(QUEUE, {})
    if not isinstance(q, dict):
        q = {}
    q.setdefault("schema", 1)
    q.setdefault("items", [])
    return q


PLAN_CATEGORIES = {"contest", "content", "storefront"}


def _made_by(category: str) -> str:
    """이 카드를 기획·검수한 주체 — 공모전·콘텐츠·스토어는 캡틴, 나머지 무인 생성은 나이트."""
    return "캡틴" if (category or "") in PLAN_CATEGORIES else "나이트"


def build(content: dict | None = None) -> dict:
    """이번 회차 카드에서 '바로 올릴 수 있는' 대기 항목을 만든다(이미 있는 id 는 상태 보존)."""
    content = content if isinstance(content, dict) else (_load(CONTENT, {}) or {})
    q = load_queue()
    old = {x.get("id"): x for x in q["items"] if isinstance(x, dict)}
    slot = content.get("slot") or int(_now().strftime("%H%M"))
    date = content.get("edition") or _now().strftime("%Y-%m-%d")
    now = _now()

    items = [it for it in (content.get("items") or [])
             if (it.get("category") in PLATFORMS or it.get("platform_override"))
             and len(str(it.get("body") or "")) > 200]
    # 마감 임박·대표 지시 공모전(focus)과 피클 홍보(referral_code)는 큐 앞으로 당긴다.
    # (우선순위가 밀려 마감을 놓치거나 추천코드 카드가 사라지는 일을 막는다)
    urgent = [it for it in items if it.get("focus") is True or it.get("referral_code")]
    rest = [it for it in items if not (it.get("focus") is True or it.get("referral_code"))]
    rest.sort(key=lambda it: PRIORITY.get(it.get("category"), 9))
    items = urgent + rest

    made = 0
    seen_key = {(x.get("platform_key"), str(x.get("title") or "").strip()) for x in old.values()}
    for it in items:
        cat = it.get("category")
        # 카드가 자기 플랫폼을 지정할 수 있다(피클 홍보 = 쇼츠·릴스·틱톡·블로그·스레드).
        plats = it.get("platform_override") or PLATFORMS.get(cat) or []
        for pi, (label, key, how, note) in enumerate(plats):
            if made >= NEW_PER_RUN:
                break
            title = scrub(it.get("title") or "").strip()
            if not title:
                continue
            # 같은 카드·같은 올릴 곳은 한 번만 — 회차마다 제목만 바뀌어 중복으로 쌓이지 않게 한다.
            if (key, title) in seen_key:
                continue
            pid = f"pp-{date.replace('-', '')}-{slot:04d}-{cat[:4]}-{pi}-" \
                  f"{re.sub(r'[^a-z0-9]+', '', str(it.get('id') or ''))[-8:] or 'x'}"
            if pid in old:
                continue
            old[pid] = {
                "id": pid,
                "created_at": now.isoformat(timespec="seconds"),
                "status": "대기",
                "platform": label,
                "platform_key": key,
                "bundle": it.get("kind") or cat,
                "category": cat,
                # 담당 주체 — 마무리(외부 로그인·게시·제출)는 피클, 기획·검수는 캡틴, 무인 제작은 나이트.
                "actor": "피클",
                "made_by": _made_by(cat),
                "priority": 0 if (it.get("focus") is True or it.get("referral_code")) else PRIORITY.get(cat, 9),
                "urgent": bool(it.get("focus") is True or it.get("referral_code")),
                "title": title,
                "body": _body(it, note),
                "tags": _tags(it),
                "link": (it.get("cta") or [{}])[0].get("url") or DEALS,
                "how": how,
                "note": note,
                "source": f"{cat}:{it.get('id')}",
                "publish_url": "",
                "done_at": "",
                "slot": slot,
                # 공모전 자격·막힘 사유와 피클 홍보 코드 버전 — quality100 이 그대로 사유로 쓴다.
                "blocked_note": it.get("blocked_note") or "",
                "deadline": it.get("deadline") or it.get("when") or "",
                "referral_version": it.get("referral_version"),
                "referral_code": it.get("referral_code") or "",
                "source_track": it.get("track") or "",
            }
            seen_key.add((key, title))
            made += 1
        if made >= NEW_PER_RUN:
            break

    # 정리 — 완료는 뒤로, 대기 우선순위대로 앞에 (최근 것 우선)
    arr = list(old.values())
    arr.sort(key=lambda x: (0 if x.get("status") == "대기" else 1, 0 if x.get("urgent") else 1,
                            x.get("priority", 9), -_ts(x.get("created_at"))))
    arr = arr[:MAX_ITEMS]
    q["items"] = arr
    q["count"] = len(arr)
    q["pending"] = sum(1 for x in arr if x.get("status") == "대기")
    q["done"] = sum(1 for x in arr if x.get("status") == "완료")
    q["new_this_run"] = made
    q["updated_at"] = now.isoformat(timespec="seconds")
    q["note"] = ("나이트호크가 만든 카드를 '제목·본문·태그·링크·올릴 곳·방법'까지 완성해 쌓아 둡니다. "
                 "피클은 --claim 으로 가져가 올리고 --done 으로 URL 을 기록합니다.")
    _write(q)
    return q


def _ts(v) -> float:
    try:
        return datetime.fromisoformat(str(v)).timestamp()
    except Exception:                                    # noqa: BLE001
        return 0.0


def _write(q: dict) -> None:
    os.makedirs(os.path.dirname(QUEUE), exist_ok=True)
    with open(QUEUE, "w", encoding="utf-8") as f:
        json.dump(q, f, ensure_ascii=False, indent=1)
        f.write("\n")


def mark_done(pid: str, url: str, note: str = "") -> dict:
    q = load_queue()
    hit = None
    for x in q["items"]:
        if x.get("id") == pid:
            hit = x
            break
    if not hit:
        raise SystemExit(f"대기열에 없는 id 입니다: {pid}")
    hit["status"] = "완료"
    hit["publish_url"] = url.strip()
    hit["done_at"] = _now().isoformat(timespec="seconds")
    if note:
        hit["note"] = note
    q["pending"] = sum(1 for x in q["items"] if x.get("status") == "대기")
    q["done"] = sum(1 for x in q["items"] if x.get("status") == "완료")
    q["updated_at"] = hit["done_at"]
    _write(q)
    _record_daily(hit)
    print(f"✅ 완료 기록 · {hit['platform']} · {hit['title'][:50]} · {url}")
    return hit


def mark_hold(pid: str, note: str = "") -> dict:
    q = load_queue()
    for x in q["items"]:
        if x.get("id") == pid:
            x["status"] = "보류"
            if note:
                x["note"] = note
            q["pending"] = sum(1 for i in q["items"] if i.get("status") == "대기")
            q["updated_at"] = _now().isoformat(timespec="seconds")
            _write(q)
            print(f"⏸ 보류 · {x['platform']} · {x['title'][:50]}")
            return x
    raise SystemExit(f"대기열에 없는 id 입니다: {pid}")


def _record_daily(item: dict) -> None:
    """실제 게시 완료를 오늘 업무 보고의 done 에 남긴다(색인·합계도 다시 계산)."""
    date = _now().strftime("%Y-%m-%d")
    os.makedirs(DAILY_DIR, exist_ok=True)
    path = os.path.join(DAILY_DIR, f"{date}.json")
    day = _load(path, {})
    if not isinstance(day, dict) or not day:
        day = {"schema": 2, "date": date, "updated_at": "", "runs": [], "done": [], "auto": [],
               "queue": [], "totals": {}}
    done = [d for d in (day.get("done") or []) if isinstance(d, dict)]
    entry = {
        "key": f"pending:{item['id']}",
        "at": item.get("done_at") or _now().isoformat(timespec="seconds"),
        "bundle": f"📮 실제 게시 · {item['platform']}",
        "title": f"{item['title']}",
        "status": "게시 완료",
        "link": item.get("publish_url") or "",
        "evidence": f"pending-publish {item['id']} → 실제 발행 URL 기록",
        "kind": "실행",
        "actor": item.get("actor") or "피클",
        "made_by": item.get("made_by") or _made_by(item.get("category") or ""),
    }
    done = [d for d in done if d.get("key") != entry["key"]]
    done.append(entry)
    day["done"] = done[-300:]
    day["updated_at"] = _now().isoformat(timespec="seconds")
    totals = dict(day.get("totals") or {})
    totals["done"] = len(day["done"])
    totals["done_exec"] = sum(1 for d in day["done"] if d.get("kind") != "자동")
    day["totals"] = totals
    with open(path, "w", encoding="utf-8") as f:
        json.dump(day, f, ensure_ascii=False, indent=2)
        f.write("\n")
    # 색인 갱신
    idx = _load(INDEX, {"schema": 1, "days": []})
    days = [d for d in (idx.get("days") or []) if isinstance(d, dict)]
    for d in days:
        if d.get("date") == date:
            d["done"] = totals["done"]
            d["done_exec"] = totals["done_exec"]
            d["updated_at"] = day["updated_at"]
            break
    else:
        days.append({"date": date, "done": totals["done"], "done_exec": totals["done_exec"],
                     "updated_at": day["updated_at"]})
    idx["days"] = sorted(days, key=lambda d: d.get("date") or "", reverse=True)
    idx["count"] = len(idx["days"])
    with open(INDEX, "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=2)
        f.write("\n")


def claim(n: int = 5) -> None:
    q = load_queue()
    pend = [x for x in q["items"] if x.get("status") == "대기"]
    if not pend:
        print("대기 항목이 없습니다. (python3 scripts/track_runner.py 로 회차를 돌리면 새로 쌓입니다)")
        return
    for x in pend[:n]:
        print("=" * 72)
        print(f"[{x['id']}] {x['platform']} · 우선순위 {x.get('priority')}")
        print(f"제목: {x['title']}")
        print(f"태그: {' '.join('#' + t for t in x.get('tags') or [])}")
        print(f"올리는 곳: {x['how']}")
        print(f"요령: {x.get('note', '')}")
        print("-" * 72)
        print(x["body"])
        print()


def main() -> int:
    ap = argparse.ArgumentParser(description="나이트호크 발행 대기열")
    ap.add_argument("--list", action="store_true", help="대기열 목록")
    ap.add_argument("--claim", type=int, default=0, help="다음 N건 출력")
    ap.add_argument("--done", default="", help="완료 처리할 id")
    ap.add_argument("--url", default="", help="실제 발행 URL")
    ap.add_argument("--hold", default="", help="보류 처리할 id")
    ap.add_argument("--note", default="")
    ap.add_argument("--build", action="store_true", help="현재 auto-content.json 으로 대기열 재생성")
    args = ap.parse_args()

    if args.build:
        q = build()
        print(f"대기열 {q['count']}건(대기 {q['pending']} · 완료 {q['done']} · 이번 신규 {q['new_this_run']})")
        return 0
    if args.done:
        if not args.url:
            raise SystemExit("--url 에 실제 발행 URL 을 넣어 주세요")
        mark_done(args.done, args.url, args.note)
        return 0
    if args.hold:
        mark_hold(args.hold, args.note)
        return 0
    if args.claim:
        claim(args.claim)
        return 0
    q = load_queue()
    print(f"대기열 {q.get('count', 0)}건 · 대기 {q.get('pending', 0)} · 완료 {q.get('done', 0)} · 갱신 {q.get('updated_at', '')}")
    for x in q["items"][:40]:
        mark = "✅" if x.get("status") == "완료" else ("⏸" if x.get("status") == "보류" else "•")
        print(f"{mark} [{x['id']}] {x['platform']:>8} · {x['title'][:60]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
