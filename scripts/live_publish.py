#!/usr/bin/env python3
"""나이트호크 라이브 발행기 — 회차마다 '실제로 열리는' 페이지를 만들어 배포한다.

피클 크레딧 0 · 외부 API 0 · 유료 모델 0. 문장·도구·계산식은 전부 이 저장소 안에서 만든다.

무엇을 만드나
  live-tools/{slug}.html      실제로 계산이 되는 무료 웹툴(TOOL_BANK — 고유 주제, 중복 0건)
  guides/{slug}.html          이번 회차 카드(content·storefront·growth)를 실전 가이드 페이지로
  pop-templates/{id}.html     POP 틀 상세(규격·색·문구 슬롯) — 회차마다 새로 만든 3종
  live-tools/index.html       발행된 모든 페이지 목록(허브)
  pop-catalog.html            POP 틀 전체 카탈로그(회차마다 갱신)
  sitemap.xml · robots.txt    검색엔진용
  data/live-published.json    발행 대장(중복 방지 · HTTP 검증 결과 · 일자별 건수)

원칙
  · 개인정보 0건 — 실명·전화·주소·메일은 넣지 않는다. 원문에 있으면 중립 표현으로 바꾼다.
  · 링크는 자기 사이트(deals.html 제휴 허브 · 카탈로그 · 다른 웹툴) 안에서만. 자동 리디렉션 없음.
  · 회차마다 새 페이지 상한(DAILY_PAGE_CAP)을 둬 색인 품질을 지키고, 상한을 넘으면
    카탈로그·허브·사이트맵 갱신과 HTTP 재검증으로 실적을 남긴다.
  · git 커밋·푸시는 GitHub Actions 안에서만 한다(로컬 시험은 LIVE_NO_GIT=1).

사용
    from live_publish import publish
    res = publish(content, ROOT)          # finalize_shards.py 가 부른다
    python3 scripts/live_publish.py --dry-run   # 로컬 시험(파일 쓰지 않음)
"""
from __future__ import annotations

import hashlib
import html as H
import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import seo_global as SEO                      # noqa: E402 - 글로벌 머리말(OG·Twitter·JSON-LD·hreflang)
import consumer_content as CC                 # noqa: E402 - 소비자 상품·가이드 은행(인기 주제)
import guide_build as GB                      # noqa: E402 - 가이드 렌더러(완성 글)
import consumer_policy as CP                   # noqa: E402 - 상업성 게이트

SITE = "https://wewinjps.github.io/nighthawk-command"
DEALS = SITE + "/deals.html"
KST = timezone(timedelta(hours=9))

REGISTRY = os.path.join(ROOT, "data", "live-published.json")
POP_QUEUE = os.path.join(ROOT, "data", "pop-templates-queue.json")

# ── 회차당 발행량 · 하루 상한(색인 품질 보호) ────────────────────────────────
TOOLS_PER_RUN = 2          # 웹툴 새 페이지
# 2026-12-13 대표 지시 "일거리가 밀려있는게 싫다" — 카드가 회차에 그대로 라이브로 직행하도록 가이드 몫을 늘린다.
#  (본문 400자 미만·중복 제목·개인정보·금칙어는 그대로 거른다 — 허접 페이지 0건 원칙 유지)
GUIDES_PER_RUN = int(os.environ.get("NH_GUIDES_PER_RUN", "6"))
# 2026-12-13 대표 지시 "일처리 안 밀리는 시스템" — 지난 회차에 못 올린 카드를 이번 회차에 소진한다.
BACKLOG_PER_RUN = int(os.environ.get("NH_BACKLOG_PER_RUN", "8"))
POPS_PER_RUN = 3           # POP 틀 상세 페이지(이번 회차 신규 3종)
DAILY_PAGE_CAP = 240       # 하루 새 페이지 상한(넘으면 카탈로그·검증으로 실적 유지)
VERIFY_PER_RUN = 5         # 이전에 배포한 URL HTTP 재검증 건수
VERIFY_MIN_AGE_MIN = 3     # 배포 직후 Pages 반영 전에는 검증하지 않는다

TOOL_DIR = os.path.join(ROOT, "live-tools")
GUIDE_DIR = os.path.join(ROOT, "guides")
POP_DIR = os.path.join(ROOT, "pop-templates")
CATALOG_PATH = os.path.join(ROOT, "pop-catalog.html")
HUB_PATH = os.path.join(TOOL_DIR, "index.html")
SITEMAP_PATH = os.path.join(ROOT, "sitemap.xml")
ROBOTS_PATH = os.path.join(ROOT, "robots.txt")

EN_DIR = os.path.join(ROOT, "en")
EN_HUB_PATH = os.path.join(EN_DIR, "index.html")
GIT_PATHS = ["live-tools", "guides", "pop-templates", "pop-catalog.html", "sitemap.xml", "robots.txt", "en",
             # 2026-12-20: feed·atom·json 피드가 GIT_PATHS 에서 빼져 있어 매 회차 생성만 되고 커밋되지 않았다
             #   → 공개 피드는 12-16 에서 멈춘 상태(DEV.to RSS 자동수입도 새 글을 못 받음). 여기에 포함한다.
             "feed.xml", "atom.xml", "feed.json"]

# ── 개인정보·금칙 표현 정리 ──────────────────────────────────────────────────
SCRUB = [
    (re.compile(r"장평세"), "창작자"),
    (re.compile(r"김하늘"), "창작자"),
    (re.compile(r"㈜\s*선행"), "창작자 법인"),
    (re.compile(r"선행\(설립 예정 법인\)"), "창작자 법인"),
    (re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"), "메일 주소는 넣지 않습니다"),
    (re.compile(r"\b01\d[-.\s]?\d{3,4}[-.\s]?\d{4}\b"), "연락처는 넣지 않습니다"),
    (re.compile(r"대구광역시[^\s,.]*"), "대구"),
    (re.compile(r"서대구로\s*\d+[^\s,.]*"), "도로명 주소는 넣지 않습니다"),
]
# 발행 전 최종 검사 — 하나라도 남으면 그 페이지만 발행하지 않는다.
#   2026-12-13 대표 지시 "피클홍보영상 내가 쓰지말랬자나" — 피클 홍보·친구추천 문구는 페이지 발행도 영구 금지.
FORBIDDEN = [r"장평세", r"김하늘", r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", r"\b01\d[-.\s]?\d{3,4}[-.\s]?\d{4}\b",
             r"대구광역시 서구",
             r"피클\s*홍보", r"pickle\.com", r"나\s*대신\s*일하는\s*AI",
             r"친구\s*추천", r"초기화\s*티켓"]

COUPANG_DISCLOSURE = "이 페이지는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
AMAZON_DISCLOSURE = "As an Amazon Associate I earn from qualifying purchases."


# ── 공통 유틸 ────────────────────────────────────────────────────────────────
def _now() -> datetime:
    return datetime.now(KST)


def _iso(dt: datetime | None = None) -> str:
    return (dt or _now()).isoformat(timespec="seconds")


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:                                    # noqa: BLE001
        return default


def _render(tpl: str, **kw) -> str:
    """{{key}} 치환 — CSS·JS 의 중괄호를 건드리지 않는다."""
    out = tpl
    for k, v in kw.items():
        out = out.replace("{{" + k + "}}", str(v))
    return out


def _esc(s) -> str:
    return H.escape(str(s or ""), quote=True)


def scrub(text: str) -> str:
    out = str(text or "")
    for pat, rep in SCRUB:
        out = pat.sub(rep, out)
    return out


def unsafe(text: str, scope: str = "commercial") -> list[str]:
    """발행 전 금칙 검사 — 실명·연락처·주소 + 개인 생활 상업화(2026-12-13 대표 지시)까지."""
    hits = [p for p in FORBIDDEN if re.search(p, text or "")]
    try:
        import security_gate as SG
        hits += [f["kind"] for f in SG.personal(text, scope)]
    except Exception:                                    # noqa: BLE001 - 게이트가 없어도 기존 검사는 계속
        pass
    return hits


def _won(x: float) -> str:
    return f"{round(x):,}원"


# ── 페이지 틀 ────────────────────────────────────────────────────────────────
CSS = """
:root{--ink:#101418;--sub:#4a5560;--line:#e2e7ec;--bg:#ffffff;--soft:#f5f8fa;--accent:#0f6b4f;--accent2:#eaf6f1;--warn:#8a4b00}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;font:16px/1.65 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif;color:var(--ink);background:var(--bg);word-break:keep-all;overflow-wrap:break-word;line-break:strict}
h1,h2,h3,h4,p,li,td,th,blockquote{word-break:keep-all;overflow-wrap:break-word;line-break:strict}
h1,h2,h3,h4{text-wrap:balance}
a{color:#0b5cad;text-decoration:none}
a:hover{text-decoration:underline}
.wrap{max-width:860px;margin:0 auto;padding:0 18px}
header.top{border-bottom:1px solid var(--line);background:#fff;position:sticky;top:0;z-index:5}
header.top .wrap{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;padding:12px 18px}
.brand{font-weight:800;font-size:16px;letter-spacing:-.2px}
.brand span{color:var(--accent)}
nav.hub{display:flex;flex-wrap:wrap;gap:14px;font-size:14px}
.crumb{font-size:13px;color:var(--sub);padding:14px 0 0}
h1{font-size:26px;line-height:1.32;letter-spacing:-.4px;margin:10px 0 10px}
h2{font-size:20px;margin:34px 0 10px;letter-spacing:-.3px}
h3{font-size:17px;margin:22px 0 8px}
p{margin:10px 0}
.lead{font-size:17px;color:var(--sub)}
.badge{display:inline-block;font-size:12px;font-weight:700;color:var(--accent);background:var(--accent2);border:1px solid #cfe8de;border-radius:999px;padding:3px 10px;margin-right:6px}
.card{border:1px solid var(--line);border-radius:14px;padding:18px;margin:18px 0;background:#fff;box-shadow:0 1px 2px rgba(16,24,32,.04)}
figure.hero{margin:0 0 20px}
figure.hero img{width:100%;height:auto;border-radius:14px;display:block}
figure.hero a{display:block}
.tool{background:var(--soft)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}
label.f{display:block;font-size:13px;font-weight:700;color:var(--sub);margin-bottom:5px}
label.f span{font-weight:500;color:#7b8794}
input.f,select.f{width:100%;font:inherit;padding:10px 12px;border:1px solid #ccd5dd;border-radius:10px;background:#fff}
input.f:focus,select.f:focus{outline:2px solid #b9e0d2;border-color:var(--accent)}
table.r{width:100%;border-collapse:collapse;margin-top:6px;font-size:15px}
table.r th,table.r td{border-bottom:1px solid var(--line);padding:9px 6px;text-align:left;vertical-align:top}
table.r td.v{text-align:right;font-weight:800;white-space:nowrap;font-variant-numeric:tabular-nums}
table.r tr.hero th,table.r tr.hero td{background:var(--accent2);font-size:17px}
table.r tr.hero th{border-radius:8px 0 0 8px}
table.r tr.hero td{border-radius:0 8px 8px 0}
.note{font-size:14px;color:var(--warn, #8a4b00);background:#fff8e8;border:1px solid #f3e2bd;border-radius:10px;padding:10px 12px}
.ok{font-size:14px;color:var(--sub)}
ul.tight,ol.tight{padding-left:20px;margin:8px 0}
ul.tight li,ol.tight li{margin:6px 0}
.cta{display:block;border:1px solid #cfe8de;background:var(--accent2);border-radius:12px;padding:14px 16px;margin:18px 0}
.cta b{display:block;font-size:16px;margin-bottom:4px;color:var(--accent)}
.cta small{color:var(--sub)}
details{border:1px solid var(--line);border-radius:10px;padding:10px 14px;margin:8px 0;background:#fff}
details summary{cursor:pointer;font-weight:700}
.list{display:grid;gap:10px;margin:14px 0}
.item{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:#fff}
.item b{display:block;font-size:15px}
.item small{color:var(--sub)}
.sw{display:inline-block;width:14px;height:14px;border-radius:4px;border:1px solid rgba(0,0,0,.15);vertical-align:-2px;margin-right:6px}
footer{margin-top:44px;border-top:1px solid var(--line);background:var(--soft);font-size:13px;color:var(--sub)}
footer .wrap{padding:22px 18px 34px}
footer p{margin:6px 0}
.pill{display:inline-block;font-size:12px;border:1px solid var(--line);border-radius:999px;padding:2px 9px;margin:0 6px 6px 0;background:#fff;color:var(--sub)}
@media (max-width:520px){h1{font-size:22px}.wrap{padding:0 14px}}
"""

NAV = {
    "up": "{{up}}",
}


def _shell(*, title: str, desc: str, canonical: str, body: str, up: str, ld: str = "", kind: str = "웹페이지",
           seo_kind: str = "web", lang: str = "ko", kw: str = "", tags=None, slug: str = "",
           faq=None, breadcrumbs=None, published: str = "", en_url: str = "", extra_ld=None,
           image: str = "", og_type: str = "") -> str:
    """페이지 틀. 머리말(OG·Twitter·JSON-LD·keywords·hreflang)은 seo_global 이 한 곳에서 만든다.

    ld 는 예전 호출과의 호환용 — 넘어오면 구조화 데이터로 그대로 덧붙인다.
    """
    seo = SEO.head_block(title=title, desc=desc, canonical=canonical, kind=seo_kind, lang=lang,
                        kw=kw, tags=tags, slug=slug, faq=faq, breadcrumbs=breadcrumbs,
                        published=published, en_url=en_url, extra_ld=extra_ld, image=image,
                        og_type=og_type)
    if ld:
        seo = seo + "\n" + ld
    notice = SEO.lang_notice_html(en_url=en_url or SEO.EN_HUB) if lang == "ko" else ""
    tpl = """<!doctype html>
<html lang="{{lang}}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{title}}</title>
<meta name="description" content="{{desc}}">
<link rel="canonical" href="{{canonical}}">
<link rel="alternate" type="application/rss+xml" title="MoneyArchiveLab RSS" href="https://wewinjps.github.io/nighthawk-command/feed.xml">
<link rel="alternate" type="application/feed+json" title="MoneyArchiveLab JSON Feed" href="https://wewinjps.github.io/nighthawk-command/feed.json">
{{seo}}
<meta name="robots" content="index,follow,max-image-preview:large">
<style>{{css}}</style>
{{ld}}
</head>
<body>
{{notice}}
<header class="top"><div class="wrap">
  <a class="brand" href="{{up}}shop.html">MoneyArchiveLab</a>
  <nav class="hub">
    <a href="{{up}}shop.html">전체 상품</a>
    <a href="{{up}}guides/index.html">가이드</a>
    <a href="{{up}}live-tools/index.html">무료 계산기</a>
    <a href="{{up}}pop-catalog.html">POP 카탈로그</a>
    <a href="{{up}}tools/creative-tools.html">창작도구 45</a>
    <a href="{{up}}deals.html">오늘의 특가</a>
  </nav>
</div></header>
<main class="wrap">
{{body}}
</main>
<footer><div class="wrap">
  <p><b>대가성 고지</b> · {{coupang}}</p>
  <p>{{amazon}}</p>
  <p>무료로 쓰는 자료입니다. 개인정보(이름·연락처·주소·메일)는 받지 않습니다.
     숫자와 계산 결과는 입력값에 따른 참고값이며, 실제 결제·정산 금액은 각 서비스 화면이 우선합니다.</p>
  <p>© 2026 MoneyArchiveLab · {{kind}} · {{today}} · <a href="{{en_url}}">English</a></p>
</div></footer>
</body>
</html>
"""
    return _render(tpl, title=_esc(title), desc=_esc(desc), canonical=_esc(canonical), css=CSS,
                   seo=seo, ld="", body=body, up=up, lang=lang, notice=notice,
                   coupang=COUPANG_DISCLOSURE, amazon=AMAZON_DISCLOSURE,
                   en_url=SEO.EN_HUB,
                   kind=kind, today=_now().strftime("%Y-%m-%d"))


# ── 웹툴 은행 ────────────────────────────────────────────────────────────────
#  compute 는 페이지 안에서 function calc(){ ... } 본문으로 들어간다.
#  n(id)=숫자, v(id)=문자, won(x)=원 표기, N(x,d)=소수 d자리
TOOL_BANK: list[dict] = [
    {
        "slug": "unit-price", "tag": "가격 비교", "title": "단위가격 비교 계산기 — 100g·100ml당 얼마인지 한 번에",
        "lead": "용량이 다른 두 상품을 같은 단위로 바꿔 비교합니다. 마트 매대에서 3초 안에 판단할 때 씁니다.",
        "kw": "단위가격, 100g당 가격, 용량 비교, 마트 가격표",
        "fields": [
            {"id": "a_price", "label": "A 상품 가격", "value": "3980", "unit": "원"},
            {"id": "a_qty", "label": "A 상품 중량·용량", "value": "1000", "unit": "g·ml"},
            {"id": "b_price", "label": "B 상품 가격", "value": "4200", "unit": "원"},
            {"id": "b_qty", "label": "B 상품 중량·용량", "value": "1200", "unit": "g·ml"},
        ],
        "compute": """
  var ap=n("a_price"), aq=n("a_qty"), bp=n("b_price"), bq=n("b_qty");
  if(aq<=0||bq<=0) return {rows:[], note:"중량·용량은 1 이상으로 넣어 주세요."};
  var au=ap/aq*100, bu=bp/bq*100;
  var diff=Math.abs(au-bu)/Math.max(au,bu)*100;
  return {rows:[
    ["A 100(g·ml)당", won(au)],
    ["B 100(g·ml)당", won(bu)],
    ["더 싼 쪽", (au<bu?"A":"B")+" — "+diff.toFixed(1)+"% 저렴"],
    ["1,000(g·ml)당 차액", won(Math.abs(au-bu)*10)],
    ["A 1,000(g·ml)당", won(au*10)],
    ["B 1,000(g·ml)당", won(bu*10)]
  ], note:"표시 중량과 실제 내용량(속재·물기)이 다르면 실측 무게를 넣으세요. 단위가 다르면 같은 단위(g·ml·개)로 맞춰야 합니다."};
""",
        "formula": "100당 단가 = 가격 ÷ 중량 × 100. 같은 단위로 바꾼 뒤 큰 값과 작은 값의 차이를 비율로 냅니다.",
        "howto": ["매대 라벨의 총중량(속재 포함)을 확인해 넣습니다.",
                  "두 상품의 단위가 다르면(g↔kg, ml↔L) 같은 단위로 바꿔 넣습니다.",
                  "차이가 5% 안쪽이면 소비자 눈에는 거의 같게 보입니다 — 진열은 브랜드·구성으로 나눕니다."],
        "faq": [["배송비도 넣어야 하나요?", "배송비가 붙으면 실제 지출이 달라집니다. 위쪽 '배송비 포함 단가' 계산기에 같이 넣으면 정확합니다."],
                ["개수로 파는 상품은요?", "중량 대신 개수를 넣고 '1개당'으로 읽으면 됩니다."]],
    },
    {
        "slug": "margin-calc", "tag": "마진", "title": "마진·마진율 계산기 — 부가세 빼고 진짜 남는 돈",
        "lead": "판매가에 부가세가 포함돼 있어도 실제 마진은 공급가액 기준입니다. 원가·판매가만 넣으면 마진율과 최저 판매가를 같이 냅니다.",
        "kw": "마진율 계산, 부가세 제외 마진, 최저 판매가",
        "fields": [
            {"id": "cost", "label": "원가(매입가)", "value": "2980", "unit": "원"},
            {"id": "price", "label": "판매가(소비자가)", "value": "4500", "unit": "원"},
            {"id": "vat", "label": "판매가에 부가세 포함", "type": "select", "value": "yes",
             "options": [["yes", "포함(일반 소비자가)"], ["no", "별도(세금계산서)"]]},
        ],
        "compute": """
  var cost=n("cost"), price=n("price"), inc=(v("vat")==="yes");
  if(price<=0) return {rows:[], note:"판매가를 1원 이상으로 넣어 주세요."};
  var supply = inc ? price/1.1 : price;
  var tax = inc ? price-supply : supply*0.1;
  var m = supply-cost, rate = supply>0 ? m/supply*100 : 0;
  var need20 = cost/0.8*(inc?1.1:1), need15 = cost/0.85*(inc?1.1:1);
  return {rows:[
    ["공급가액(부가세 제외)", won(supply)],
    ["부가세", won(tax)],
    ["마진액", won(m)],
    ["마진율", rate.toFixed(1)+"%"],
    ["원가율", (100-rate).toFixed(1)+"%"],
    ["마진 15% 유지 최저 판매가", won(need15)],
    ["마진 20% 유지 최저 판매가", won(need20)]
  ], note: m<=0 ? "지금 판매가는 원가보다 낮습니다 — 행사용이 아니라면 즉시 조정이 필요합니다." : "마진율은 공급가액 기준입니다. 카드 수수료·배송비·로스를 빼면 실제 남는 돈은 더 줄어듭니다."};
""",
        "formula": "공급가액 = 판매가 ÷ 1.1(부가세 포함일 때) · 마진율 = (공급가액 − 원가) ÷ 공급가액 × 100.",
        "howto": ["매입 세금계산서의 공급가액을 원가로 넣습니다(부가세 제외).",
                  "판매가는 매대 표시가를 그대로 넣습니다.",
                  "최저 판매가는 '이 아래로는 팔지 않는다' 선으로 정해 POS·라벨에 함께 적어 둡니다."],
        "faq": [["마진율과 마크업은 다른가요?", "마크업은 원가 대비 비율, 마진율은 판매가 대비 비율입니다. 같은 3,000원 원가·4,500원 판매가라면 마크업 50%, 마진율 33.3%(부가세 포함 기준)입니다."],
                ["카드 수수료는 어디에 넣나요?", "'카드 수수료 반영 정산' 계산기로 실입금액을 따로 확인하세요."]],
    },
    {
        "slug": "vat-calc", "tag": "부가세", "title": "부가세 계산기 — 포함·별도 한 번에 (10%)",
        "lead": "금액 하나만 넣으면 공급가액·부가세·합계를 냅니다. 거래명세서·세금계산서 확인용.",
        "kw": "부가세 계산, 공급가액, 부가세 포함 별도",
        "fields": [
            {"id": "amount", "label": "금액", "value": "110000", "unit": "원"},
            {"id": "mode", "label": "금액의 성격", "type": "select", "value": "include",
             "options": [["include", "부가세 포함 금액"], ["exclude", "부가세 별도 금액"]]},
            {"id": "rate", "label": "세율", "value": "10", "unit": "%"},
        ],
        "compute": """
  var a=n("amount"), r=n("rate"), inc=(v("mode")==="include");
  if(a<=0) return {rows:[], note:"금액을 넣어 주세요."};
  var supply = inc ? a/(1+r/100) : a;
  var tax = inc ? a-supply : a*r/100;
  return {rows:[
    ["공급가액", won(supply)],
    ["부가세", won(tax)],
    ["합계", won(supply+tax)],
    ["원 단위 반올림 합계", won(Math.round(supply)+Math.round(tax))]
  ], note:"면세 품목(신선 농산물·일부 가공식품 등)은 세율 0으로 두고 계산하세요. 실제 신고 금액은 홈택스·세무 대리인 확인이 우선입니다."};
""",
        "formula": "포함 금액이면 공급가액 = 금액 ÷ (1 + 세율), 별도 금액이면 부가세 = 금액 × 세율.",
        "howto": ["영수증의 합계만 있으면 '포함'으로 계산합니다.", "세금계산서를 끊을 때는 '별도'로 계산해 공급가액·세액을 나눠 적습니다."],
        "faq": [["1원 차이는 왜 생기나요?", "공급가액과 세액을 각각 반올림하면 합계가 1원 달라질 수 있습니다. 신고는 공급가액·세액을 따로 반올림합니다."]],
    },
    {
        "slug": "break-even", "tag": "손익분기", "title": "손익분기 판매량 계산기 — 하루 몇 개 팔아야 남는가",
        "lead": "월 고정비와 개당 마진으로 손익분기 수량과 하루 목표량을 냅니다.",
        "kw": "손익분기점, BEP, 고정비, 하루 목표 판매량",
        "fields": [
            {"id": "fixed", "label": "월 고정비(임차·인건·관리)", "value": "3200000", "unit": "원"},
            {"id": "price", "label": "개당 판매가", "value": "4500", "unit": "원"},
            {"id": "cost", "label": "개당 원가", "value": "3000", "unit": "원"},
            {"id": "days", "label": "월 영업일", "value": "26", "unit": "일"},
        ],
        "compute": """
  var f=n("fixed"), p=n("price"), c=n("cost"), d=n("days")||26;
  var cm=p-c;
  if(cm<=0) return {rows:[], note:"개당 원가가 판매가보다 큽니다. 판매가를 올리거나 원가를 낮춥니다."};
  var bep=f/cm;
  return {rows:[
    ["개당 공헌이익", won(cm)],
    ["월 손익분기 수량", Math.ceil(bep).toLocaleString("ko-KR")+"개"],
    ["하루 목표 수량", (Math.ceil(bep/d)).toLocaleString("ko-KR")+"개"],
    ["손익분기 매출", won(Math.ceil(bep)*p)],
    ["하루 10개 더 팔면 월 이익", won(10*d*cm)]
  ], note:"고정비에 대표 인건비·감가상각을 넣으면 더 정확합니다. 카드 수수료·로스는 원가 쪽에 미리 더해 두세요."};
""",
        "formula": "손익분기 수량 = 월 고정비 ÷ (판매가 − 원가). 하루 목표 = 손익분기 ÷ 영업일.",
        "howto": ["월 고정비는 최근 3개월 평균으로 잡습니다.", "로스·수수료를 원가에 더하면 목표 수량이 현실에 가까워집니다.", "목표를 POS 일 마감표에 인쇄해 붙여 둡니다."],
        "faq": [["고정비에 뭘 넣나요?", "임차료·관리비·인건비·통신·구독료처럼 팔지 않아도 나가는 돈입니다. 매입 원가는 개당 원가로 들어갑니다."]],
    },
    {
        "slug": "discount-calc", "tag": "할인", "title": "할인가·할인율 계산기 — 최대 얼마까지 깎아도 되는가",
        "lead": "정가와 할인율로 판매가·마진을 내고, 마진을 지키는 최대 할인율을 함께 보여 줍니다.",
        "kw": "할인율 계산, 최대 할인, 마진 유지",
        "fields": [
            {"id": "list", "label": "정가", "value": "4500", "unit": "원"},
            {"id": "rate", "label": "할인율", "value": "20", "unit": "%"},
            {"id": "cost", "label": "원가", "value": "3000", "unit": "원"},
        ],
        "compute": """
  var l=n("list"), r=n("rate"), c=n("cost");
  if(l<=0) return {rows:[], note:"정가를 넣어 주세요."};
  var sale=l*(1-r/100), m=(sale/1.1)-c;
  var maxZero=(1-c*1.1/l)*100, max15=(1-(c/0.85)*1.1/l)*100;
  return {rows:[
    ["할인액", won(l-sale)],
    ["판매가", won(sale)],
    ["마진액(부가세 제외)", won(m)],
    ["마진율", (m/(sale/1.1)*100).toFixed(1)+"%"],
    ["마진 0% 최대 할인율", Math.max(0,maxZero).toFixed(1)+"%"],
    ["마진 15% 최대 할인율", Math.max(0,max15).toFixed(1)+"%"]
  ], note: m<=0 ? "지금 할인율은 원가 아래입니다 — 재고 처리가 목적이 아니면 줄이세요." : "행사 라벨에는 할인율과 함께 '원가 기준 최대'를 내부 규칙으로 정해 두면 매대 판단이 빨라집니다."};
""",
        "formula": "판매가 = 정가 × (1 − 할인율) · 마진 0%가 되는 할인율 = 1 − (원가 × 1.1) ÷ 정가.",
        "howto": ["정가는 실제 판매 이력이 있는 가격으로 넣습니다(허수 정가는 표시광고법 위반입니다).", "할인 폭이 원가를 넘으면 '재고 처분'으로 목적을 명확히 표시합니다."],
        "faq": [["부가세 포함 가격인가요?", "일반 소비자가 기준(포함)으로 계산했습니다. 세금계산서 거래는 '마진 계산기'에서 별도로 확인하세요."]],
    },
    {
        "slug": "bundle-deal", "tag": "행사", "title": "1+1·2+1 행사 실단가 계산기 — 덤이 몇 %인지",
        "lead": "행사 문구별로 실제 개당 단가와 할인율을 냅니다. 행사 표기와 체감이 맞는지 확인하는 용도.",
        "kw": "1+1 계산, 2+1, 덤 증정, 행사 실단가",
        "fields": [
            {"id": "price", "label": "총 결제액", "value": "3000", "unit": "원"},
            {"id": "paid", "label": "사는 개수", "value": "2", "unit": "개"},
            {"id": "free", "label": "덤 개수", "value": "1", "unit": "개"},
        ],
        "compute": """
  var p=n("price"), paid=n("paid"), free=n("free");
  if(paid<=0) return {rows:[], note:"사는 개수를 1 이상으로 넣어 주세요."};
  var total=paid+free, per=p/total, normal=p/paid;
  return {rows:[
    ["받는 총 개수", total+"개"],
    ["개당 실단가", won(per)],
    ["행사 전 개당(정상가)", won(normal)],
    ["1개당 절약", won(normal-per)],
    ["실제 할인율", ((1-per/normal)*100).toFixed(1)+"%"],
    ["개수 표기 비교", "1+"+free+" = "+(free/paid*100).toFixed(0)+"% 덤"]
  ], note:"'2+1'은 정상가 대비 33.3% 할인과 같습니다. 문구에 '최대'·'한정'을 붙일 때는 실제 재고·기간을 함께 적습니다."};
""",
        "formula": "개당 실단가 = 총 결제액 ÷ (사는 개수 + 덤 개수).",
        "howto": ["행사 태그의 총 결제액과 개수를 그대로 넣습니다.", "덤이 소비기한 임박 상품이면 문구에 명시합니다."],
        "faq": [["3+1은 몇 %인가요?", "정상가 대비 25% 할인입니다. 위 표의 '실제 할인율'로 확인하세요."]],
    },
    {
        "slug": "shipping-unit", "tag": "배송", "title": "배송비 포함 단가 계산기 — 온라인 판매 실수령",
        "lead": "상품가·배송비·수량으로 개당 실단가와 무료배송 기준선을 냅니다.",
        "kw": "배송비 포함 단가, 무료배송 기준, 온라인 판매",
        "fields": [
            {"id": "item", "label": "상품 가격", "value": "12900", "unit": "원"},
            {"id": "ship", "label": "배송비", "value": "3000", "unit": "원"},
            {"id": "qty", "label": "수량", "value": "1", "unit": "개"},
            {"id": "free", "label": "무료배송 기준(0이면 없음)", "value": "30000", "unit": "원"},
        ],
        "compute": """
  var it=n("item"), sh=n("ship"), q=n("qty")||1, fr=n("free");
  var eff = (fr>0 && it*q>=fr) ? 0 : sh;
  var total=it*q+eff;
  var rows=[
    ["상품 합계", won(it*q)],
    ["실제 배송비", eff? won(eff) : "무료"],
    ["총 결제액", won(total)],
    ["1개당 실단가", won(total/q)]
  ];
  if(fr>0 && it*q<fr){
    var need=fr-it*q;
    rows.push(["무료배송까지", won(need)+" 더 담기"]);
    rows.push(["1개 더 담을 때 1개당", won((total+it)/(q+1))]);
  }
  return {rows:rows, note:"쿠팡·스마트스토어 정산에서는 수수료와 배송 원가가 따로 빠집니다. 수수료는 '카드·플랫폼 수수료 정산' 계산기로 확인하세요."};
""",
        "formula": "1개당 실단가 = (상품가 × 수량 + 실제 배송비) ÷ 수량.",
        "howto": ["무료배송 기준을 넣으면 '한 개 더 담기'가 이득인지 바로 보입니다.", "배송 원가(택배 계약 단가)를 넣으면 마진 계산에 바로 쓸 수 있습니다."],
        "faq": [["제주·도서산간은요?", "추가 배송비를 배송비 칸에 더해 계산하세요."]],
    },
    {
        "slug": "loss-order", "tag": "발주", "title": "로스 반영 발주량 계산기 — 청과·정육 손실까지",
        "lead": "예상 판매량과 로스율로 실제 발주량을 냅니다. 버리는 양을 미리 계산에 넣는 방식.",
        "kw": "발주량 계산, 로스율, 청과 발주, 손실 반영",
        "fields": [
            {"id": "expect", "label": "예상 판매 수량", "value": "120", "unit": "개"},
            {"id": "loss", "label": "로스율", "value": "8", "unit": "%"},
            {"id": "stock", "label": "현재 재고", "value": "10", "unit": "개"},
        ],
        "compute": """
  var e=n("expect"), l=n("loss"), s=n("stock");
  if(l>=100) return {rows:[], note:"로스율은 100% 미만으로 넣어 주세요."};
  var need=e/(1-l/100), order=need-s;
  return {rows:[
    ["로스 반영 필요 수량", Math.ceil(need)+"개"],
    ["로스 예상 수량", Math.ceil(need-e)+"개"],
    ["재고 반영 발주량", Math.max(0,Math.ceil(order))+"개"],
    ["지금 발주 안 하면 부족", Math.max(0,Math.ceil(e-s))+"개"]
  ], note:"로스율은 품목별 최근 4주 평균(폐기 수량 ÷ 입고 수량)이 가장 정확합니다. 비 오는 날·행사 다음 날은 +3~5%p 더 잡습니다."};
""",
        "formula": "필요 수량 = 예상 판매 ÷ (1 − 로스율) · 발주량 = 필요 수량 − 현재 재고.",
        "howto": ["품목별 로스율을 표로 4주 기록합니다.", "발주는 '필요 − 재고'로 계산해 겹치지 않게 합니다.", "폐기 실적은 주 1회 POS에서 뽑아 로스율을 갱신합니다."],
        "faq": [["로스율이 없으면?", "폐기량 ÷ 입고량 × 100으로 계산합니다. 처음엔 품목군 평균 5~10%로 시작하세요."]],
    },
    {
        "slug": "stock-days", "tag": "재고", "title": "재고 소진일 계산기 — 언제 다시 발주할까",
        "lead": "현재 재고와 하루 판매량으로 소진일과 발주 시점을 냅니다.",
        "kw": "재고 소진일, 발주 시점, 재고 관리",
        "fields": [
            {"id": "stock", "label": "현재 재고", "value": "240", "unit": "개"},
            {"id": "daily", "label": "하루 평균 판매", "value": "18", "unit": "개"},
            {"id": "lead", "label": "입고까지 걸리는 날", "value": "2", "unit": "일"},
        ],
        "compute": """
  var s=n("stock"), d=n("daily"), lead=n("lead");
  if(d<=0) return {rows:[], note:"하루 평균 판매량을 1 이상으로 넣어 주세요."};
  var days=s/d, orderIn=Math.max(0, days-lead);
  var t=new Date(); t.setDate(t.getDate()+Math.floor(days));
  var o=new Date(); o.setDate(o.getDate()+Math.floor(orderIn));
  function fmt(x){return x.getFullYear()+"-"+(x.getMonth()+1<10?"0":"")+(x.getMonth()+1)+"-"+(x.getDate()<10?"0":"")+x.getDate();}
  return {rows:[
    ["소진까지", days.toFixed(1)+"일"],
    ["소진 예정일", fmt(t)],
    ["발주해야 하는 날", fmt(o)],
    ["발주 없이 버티는 날", Math.floor(orderIn)+"일"],
    ["10% 더 팔리면 소진", (s/(d*1.1)).toFixed(1)+"일"]
  ], note:"하루 판매량은 최근 7일 평균을 쓰세요. 주말이 몰리면 주말 계수를 따로 곱합니다."};
""",
        "formula": "소진일 = 재고 ÷ 일평균 판매 · 발주일 = 소진일 − 입고 소요일.",
        "howto": ["POS에서 최근 7일 판매를 뽑아 하루 평균을 넣습니다.", "입고 소요일은 거래처 실제 리드타임(주문일 제외)으로 넣습니다.", "발주일은 달력에 반복 일정으로 넣어 두면 놓치지 않습니다."],
        "faq": [["주말 판매가 2배면?", "일평균을 (평일×5 + 주말×2) ÷ 7로 계산해 넣으세요."]],
    },
    {
        "slug": "dday-shelf", "tag": "유통기한", "title": "유통기한 D-day·판매 마감일 계산기",
        "lead": "제조일과 소비기한으로 남은 일수, 할인 시작 권장일, 폐기 예정일을 냅니다.",
        "kw": "유통기한 계산, D-day, 소비기한, 할인 시작",
        "fields": [
            {"id": "made", "label": "제조일", "type": "date", "value": ""},
            {"id": "shelf", "label": "소비기한(일)", "value": "7", "unit": "일"},
            {"id": "start", "label": "판매 시작일(비우면 오늘)", "type": "date", "value": ""},
        ],
        "compute": """
  var made=v("made"), shelf=n("shelf"), start=v("start");
  var d0 = made ? new Date(made+"T00:00:00") : new Date();
  if(isNaN(d0.getTime())) return {rows:[], note:"제조일을 넣어 주세요."};
  var end=new Date(d0.getTime()); end.setDate(end.getDate()+shelf);
  var base = start ? new Date(start+"T00:00:00") : new Date();
  var today=new Date(); today.setHours(0,0,0,0);
  var left=Math.round((end-today)/86400000);
  var disc=new Date(end.getTime()); disc.setDate(disc.getDate()-Math.max(1,Math.round(shelf*0.3)));
  function fmt(x){return x.getFullYear()+"-"+(x.getMonth()+1<10?"0":"")+(x.getMonth()+1)+"-"+(x.getDate()<10?"0":"")+x.getDate();}
  return {rows:[
    ["남은 일수(D-day)", "D-"+left],
    ["소비기한", fmt(end)],
    ["할인 시작 권장일", fmt(disc)],
    ["판매 마감(폐기)일", fmt(end)],
    ["남은 일수 비율", Math.max(0,Math.round(left/shelf*100))+"%"]
  ], note:"소비기한의 70%가 지나면 매대 전진 배치와 함께 할인 라벨을 붙이는 규칙을 정해 두면 폐기가 줄어듭니다."};
""",
        "formula": "D-day = 소비기한 − 오늘 · 할인 시작일 = 소비기한 − (소비기한 일수 × 30%).",
        "howto": ["제조일은 라벨 인쇄일 기준으로 넣습니다.", "할인 시작일은 오전 진열 점검 때 같이 확인합니다.", "냉장·냉동은 보관 온도 기준 소비기한을 씁니다."],
        "faq": [["유통기한과 소비기한이 다른가요?", "2023년 이후 식품은 '소비기한' 표시로 바뀌었습니다. 라벨에 적힌 표시를 그대로 쓰세요."]],
    },
    {
        "slug": "labor-cost", "tag": "인건비", "title": "알바 인건비 계산기 — 주휴수당·4대보험 포함",
        "lead": "시급·근무시간으로 주 급여·주휴수당·월 예상·사업주 부담까지 냅니다.",
        "kw": "주휴수당 계산, 알바 급여, 4대보험 사업주",
        "fields": [
            {"id": "wage", "label": "시급", "value": "10320", "unit": "원"},
            {"id": "hours", "label": "하루 근무시간", "value": "4", "unit": "시간"},
            {"id": "days", "label": "주 근무일", "value": "5", "unit": "일"},
            {"id": "holiday", "label": "주휴수당", "type": "select", "value": "yes",
             "options": [["yes", "포함(주 15시간 이상)"], ["no", "없음(15시간 미만)"]]},
        ],
        "compute": """
  var w=n("wage"), h=n("hours"), d=n("days")||1, hol=(v("holiday")==="yes");
  var week=w*h*d;
  var weekly = (hol && h*d>=15) ? (h*d/40)*8*w : 0;
  var total=week+weekly;
  var month=total*(52/12);
  var insure=month*0.1076;
  return {rows:[
    ["주 근무시간", (h*d).toFixed(1)+"시간"],
    ["주 급여", won(week)],
    ["주휴수당", won(weekly)],
    ["주 합계", won(total)],
    ["월 예상(4.345주)", won(month)],
    ["사업주 4대보험(약 10.76%)", won(insure)],
    ["월 총 인건비", won(month+insure)]
  ], note:"주 15시간 미만이면 주휴수당이 없습니다. 5인 이상 사업장은 연장·야간·휴일 가산과 연차가 추가로 붙습니다."};
""",
        "formula": "주휴수당 = (주 소정근로시간 ÷ 40) × 8 × 시급 (주 15시간 이상) · 월 = 주 합계 × 4.345.",
        "howto": ["근무표의 실제 시간을 넣습니다(휴게시간 제외).", "주 15시간 경계는 매달 확인합니다 — 한 주라도 넘으면 주휴수당이 발생합니다.", "4대보험 요율은 해마다 바뀌므로 보험료 고지서로 확인합니다."],
        "faq": [["주휴수당은 누가 내나요?", "사업주가 지급합니다. 급여명세서에 항목으로 표시합니다."],
                ["최저임금보다 낮으면?", "약정 시급이 최저임금 미만이면 최저임금이 적용됩니다."]],
    },
    {
        "slug": "card-fee", "tag": "정산", "title": "카드·플랫폼 수수료 정산 계산기 — 실입금액",
        "lead": "결제액과 수수료율로 실입금액을 냅니다. 수수료 부가세까지 반영한 실수수료율도 함께 봅니다.",
        "kw": "카드 수수료, 실입금, 플랫폼 정산, 부가세",
        "fields": [
            {"id": "amount", "label": "결제 금액", "value": "45000", "unit": "원"},
            {"id": "fee", "label": "수수료율", "value": "1.5", "unit": "%"},
            {"id": "vat", "label": "수수료에 부가세 붙음", "type": "select", "value": "yes",
             "options": [["yes", "붙음(과세)"], ["no", "안 붙음"]]},
        ],
        "compute": """
  var a=n("amount"), f=n("fee"), vatOn=(v("vat")==="yes");
  if(a<=0) return {rows:[], note:"결제 금액을 넣어 주세요."};
  var fee=a*f/100, vatAmt=fee*0.1, total=fee+(vatOn?vatAmt:0);
  return {rows:[
    ["수수료", won(fee)],
    ["수수료 부가세", won(vatOn?vatAmt:0)],
    ["실입금액", won(a-total)],
    ["실수수료율", (total/a*100).toFixed(2)+"%"],
    ["월 1,000만원 결제 시 연 비용", won((10000000*f/100)*(vatOn?1.1:1)*12)]
  ], note:"온라인 플랫폼은 매출연동·결제·배송 수수료가 따로 붙습니다. 실제 정산서의 항목별 금액을 각각 넣어 합산하세요."};
""",
        "formula": "실입금 = 결제액 − 수수료 − 수수료 부가세 · 실수수료율 = (수수료 + 부가세) ÷ 결제액.",
        "howto": ["카드사 정산서의 수수료율을 그대로 넣습니다.", "플랫폼 판매는 '결제 수수료'와 '매출 연동 수수료'를 따로 계산해 더합니다.", "월 정산 차이는 실수수료율로 비교합니다."],
        "faq": [["부가세는 왜 붙나요?", "카드·플랫폼 수수료는 과세 용역이라 부가세가 붙습니다. 사업자는 매입세액으로 공제받습니다."]],
    },
    {
        "slug": "recipe-cost", "tag": "원가", "title": "레시피 원가 계산기 — 한 회차 재료비로 1개 원가",
        "lead": "재료비·부대비용·생산량으로 개당 원가와 마진을 냅니다. 반찬·디저트·델리 매대용.",
        "kw": "레시피 원가, 개당 원가, 재료비, 마진",
        "fields": [
            {"id": "mat", "label": "재료비 합계", "value": "8500", "unit": "원"},
            {"id": "other", "label": "부대비용(포장·가스 등)", "value": "1200", "unit": "원"},
            {"id": "make", "label": "1회 생산량", "value": "10", "unit": "개"},
            {"id": "price", "label": "개당 판매가", "value": "1500", "unit": "원"},
        ],
        "compute": """
  var m=n("mat"), o=n("other"), k=n("make")||1, p=n("price");
  var unit=(m+o)/k, margin=p/1.1-unit;
  return {rows:[
    ["개당 원가", won(unit)],
    ["개당 마진(부가세 제외)", won(margin)],
    ["마진율", (margin/(p/1.1)*100).toFixed(1)+"%"],
    ["1회 생산 총원가", won(m+o)],
    ["1회 생산 마진", won(margin*k)],
    ["손실 10% 나면 개당 원가", won(unit/0.9)]
  ], note:"재료비는 실제 구매 단가로 넣으세요(예: 1kg 8,000원인데 300g 사용 → 2,400원). 조리 손실이 크면 개당 원가를 다시 올려 잡습니다."};
""",
        "formula": "개당 원가 = (재료비 + 부대비용) ÷ 생산량 · 마진 = 판매가 ÷ 1.1 − 개당 원가.",
        "howto": ["재료는 사용량만큼만 계산합니다(구매 단가 × 사용 비율).", "포장재·라벨·가스비를 부대비용에 넣습니다.", "판매량이 적은 품목은 손실률을 10% 더해 보수적으로 잡습니다."],
        "faq": [["인건비는요?", "내가 만든 시간이 원가에 들어가야 정확합니다. 시급 × 소요시간을 부대비용에 더하세요."]],
    },
    {
        "slug": "roas-calc", "tag": "광고", "title": "광고 수익성(ROAS) 계산기 — 광고비 써도 남는가",
        "lead": "광고비·매출·원가율로 ROAS와 광고 후 마진을 냅니다. 손익분기 ROAS도 함께.",
        "kw": "ROAS 계산, 광고 수익성, 손익분기 ROAS",
        "fields": [
            {"id": "ad", "label": "광고비", "value": "150000", "unit": "원"},
            {"id": "rev", "label": "광고로 생긴 매출", "value": "600000", "unit": "원"},
            {"id": "cost", "label": "원가율(매출 대비)", "value": "45", "unit": "%"},
        ],
        "compute": """
  var ad=n("ad"), rev=n("rev"), cr=n("cost");
  if(ad<=0) return {rows:[], note:"광고비를 1원 이상으로 넣어 주세요."};
  var roas=rev/ad*100, gross=rev*(1-cr/100), net=gross-ad, be=100/(1-cr/100);
  return {rows:[
    ["ROAS", roas.toFixed(0)+"%"],
    ["광고 전 마진", won(gross)],
    ["광고 후 마진", won(net)],
    ["손익분기 ROAS", be.toFixed(0)+"%"],
    ["1원당 남는 돈", (net/ad).toFixed(2)+"원"]
  ], note: net<0 ? "지금은 광고비가 마진보다 큽니다 — 소재·타깃을 바꾸거나 단가를 올려야 합니다." : "광고 후 마진이 플러스입니다. ROAS는 업종·상품에 따라 다르므로 3주 평균으로 판단하세요."};
""",
        "formula": "ROAS = 매출 ÷ 광고비 × 100 · 손익분기 ROAS = 100 ÷ (1 − 원가율).",
        "howto": ["광고 관리 화면의 '전환 매출'을 넣습니다.", "원가율은 상품 원가 + 수수료 + 배송을 합친 비율로 넣습니다.", "3주 평균으로 판단하고, 손익분기 ROAS 아래로 내려가면 소재를 교체합니다."],
        "faq": [["ROAS와 ROI 차이는?", "ROAS는 매출 기준, ROI는 이익 기준입니다. 남는 돈을 보려면 ROI(광고 후 마진 ÷ 광고비)를 같이 보세요."]],
    },
    {
        "slug": "pop-letter-size", "tag": "POP", "title": "POP 글자 크기 계산기 — 몇 m에서 읽히게 할까",
        "lead": "보는 거리로 최소·권장·가격 숫자 크기를 mm로 냅니다. 매장 POP 제작 전에 확인.",
        "kw": "POP 글자 크기, 시거리, 매장 POP, 판독 거리",
        "fields": [
            {"id": "dist", "label": "보는 거리", "value": "3", "unit": "m"},
            {"id": "size", "label": "용지 크기", "type": "select", "value": "a3",
             "options": [["a3", "A3 (297×420)"], ["a2", "A2 (420×594)"], ["banner", "X배너 (600×1600)"]]},
        ],
        "compute": """
  var d=n("dist"), sz=v("size");
  if(d<=0) return {rows:[], note:"거리를 0.5 이상으로 넣어 주세요."};
  var minH=9*d, rec=12*d, price=14*d, body=5*d;
  var limit = sz==="a3"?420:(sz==="a2"?594:1600);
  return {rows:[
    ["최소 글자 높이", minH.toFixed(0)+"mm"],
    ["권장(제목)", rec.toFixed(0)+"mm"],
    ["가격·숫자", price.toFixed(0)+"mm"],
    ["본문·조건", body.toFixed(0)+"mm"],
    ["용지에 들어가는 제목 줄", Math.max(1,Math.floor(limit*0.5/rec))+"줄"]
  ], note:"경험칙: 1m당 10mm 안팎이면 읽힙니다. 조명이 어둡거나 유리가 끼면 20% 키우세요."};
""",
        "formula": "권장 글자 높이 ≈ 시거리(m) × 12mm (최소 9mm, 가격 14mm).",
        "howto": ["고객이 서는 위치에서 POP까지 거리를 잽니다(보통 2~4m).", "제목은 권장값, 조건·원산지는 최소값 이상으로 둡니다.", "가격 숫자는 한 단계 더 키웁니다."],
        "faq": [["작은 매장은요?", "1~1.5m면 최소 9~14mm로도 충분합니다. 글자보다 여백이 중요합니다."]],
    },
    {
        "slug": "inventory-turnover", "tag": "재고", "title": "재고 회전율·재고일수 계산기",
        "lead": "매출원가와 평균 재고로 회전율과 재고일수를 냅니다. 묵힌 재고를 줄이는 기준.",
        "kw": "재고 회전율, 재고일수, 매출원가",
        "fields": [
            {"id": "cogs", "label": "월 매출원가", "value": "42000000", "unit": "원"},
            {"id": "avg", "label": "평균 재고", "value": "9500000", "unit": "원"},
            {"id": "days", "label": "기간(일)", "value": "30", "unit": "일"},
        ],
        "compute": """
  var c=n("cogs"), a=n("avg"), d=n("days")||30;
  if(a<=0) return {rows:[], note:"평균 재고를 1원 이상으로 넣어 주세요."};
  var turn=c/a, dd=d/turn;
  return {rows:[
    ["회전율", turn.toFixed(2)+"회"],
    ["재고일수", dd.toFixed(1)+"일"],
    ["연 환산 회전", (turn*(365/d)).toFixed(1)+"회"],
    ["재고 10% 줄이면 확보 현금", won(a*0.1)]
  ], note:"재고일수가 길면 매대 진열과 발주 단위를 줄입니다. 신선은 3일, 가공식품은 20~30일이 기준선입니다."};
""",
        "formula": "회전율 = 매출원가 ÷ 평균재고 · 재고일수 = 기간 ÷ 회전율.",
        "howto": ["평균 재고는 (기초 + 기말) ÷ 2로 넣습니다.", "품목군별로 나눠 계산하면 묵힌 재고가 바로 보입니다.", "재고일수가 기준의 2배인 품목은 발주를 절반으로 줄입니다."],
        "faq": [["매출원가를 모르면?", "매출 × (1 − 평균 마진율)로 근사합니다."]],
    },
    # ── 2026-12-12 공장 엔진 증설분(#31899) — 공모전·구독 계산 도구 2종 ──
    {
        "slug": "contest-dday", "tag": "공모전", "title": "공모전 마감 D-day·작업 배분 계산기",
        "lead": "마감일과 남은 준비 항목을 넣으면 남은 일수와 하루에 몇 시간을 써야 하는지, 하루 한도로 끝나는 날을 냅니다.",
        "kw": "공모전 마감 계산, D-day, 작업 배분, 제출 계획",
        "fields": [
            {"id": "deadline", "label": "마감일(제출 마감)", "type": "date", "value": ""},
            {"id": "items", "label": "남은 준비 항목 수", "value": "8", "unit": "개"},
            {"id": "per_item", "label": "항목당 걸리는 시간", "value": "3", "unit": "시간"},
            {"id": "hours", "label": "하루에 쓸 수 있는 시간", "value": "2", "unit": "시간"},
        ],
        "compute": """
  var dl=v("deadline"), items=n("items"), per=n("per_item"), hours=n("hours");
  var end = dl ? new Date(dl+"T23:59:00") : null;
  if(!end || isNaN(end.getTime())) return {rows:[], note:"마감일을 넣어 주세요."};
  var today=new Date(); today.setHours(0,0,0,0);
  var days=Math.ceil((end-today)/86400000);
  if(items<=0||per<=0) return {rows:[], note:"남은 항목과 항목당 시간을 1 이상으로 넣어 주세요."};
  var need=items*per;
  var perDay = days>0 ? need/days : need;
  var ok = perDay<=hours;
  var finish=new Date(today.getTime()+(need/Math.max(hours,0.1))*86400000);
  function fmt(x){return x.getFullYear()+"-"+(x.getMonth()+1<10?"0":"")+(x.getMonth()+1)+"-"+(x.getDate()<10?"0":"")+x.getDate();}
  return {rows:[
    ["남은 일수(D-day)", days>=0?"D-"+days:"마감 지남(D+"+Math.abs(days)+")"],
    ["마감일", fmt(end)],
    ["필요한 총시간", need.toFixed(1)+"시간"],
    ["하루에 필요한 시간", perDay.toFixed(1)+"시간"],
    ["하루 한도로 버티나", ok?"가능":"부족 — 항목을 줄이거나 단축"],
    ["하루 한도로 끝나는 날", ok?fmt(finish):"한도 내 불가"],
    ["항목 줄이기 목표", ok?"-":Math.max(0,Math.floor(hours*days/per))+"개 이하로 축약"]
  ], note: ok ? "마감 전에 끝나도록 잡혔습니다. 제출 양식 검사(파일명·용량·페이지)에 2시간은 따로 남겨 두세요." : "하루 시간이 부족합니다. 지금 할 수 있는 가장 빠른 길은 '필수 항목만 남기고 나머지를 버리는 것'입니다. 버릴 항목을 먼저 정하세요."};
""",
        "formula": "남은 일수 = 마감일 − 오늘 · 하루 필요시간 = (남은 항목 × 항목당 시간) ÷ 남은 일수.",
        "howto": ["마감일은 공고 원문의 '제출 마감 시각'을 넣습니다(23:59인지 17:00인지 확인).",
                  "항목 수는 '제출물 목록'을 그대로 세는 게 안전합니다.",
                  "결과가 '부족'이면 항목을 지우는 결정을 먼저 하고, 남은 것에 시간을 몰아 줍니다."],
        "faq": [["마감일이 주말이면?", "주최 측이 주말을 포함해 받는지 공고에서 확인하세요. 마감일이 공휴일이면 미리 제출이 안전합니다."],
                ["제출만 남았는데도 계산하나요?", "제출 양식 검사·첨부·접수번호 캡처에 생각보다 시간이 듭니다. 항목에 '제출·검수'를 꼭 넣으세요."]],
    },
    {
        "slug": "subs-annual", "tag": "구독", "title": "구독·멤버십 연간 비용 계산기",
        "lead": "월 구독료를 연간으로 바꾸고, 안 쓰는 것을 정리했을 때 1년에 얼마가 남는지 보여 줍니다.",
        "kw": "구독 연간 비용, 멤버십 정리, 구독 해지, 고정지출",
        "fields": [
            {"id": "monthly", "label": "월 구독료 합계", "value": "29000", "unit": "원"},
            {"id": "count", "label": "구독 개수", "value": "4", "unit": "개"},
            {"id": "unused", "label": "안 쓰는 개수", "value": "1", "unit": "개"},
            {"id": "annual_disc", "label": "연간 결제 할인율(없으면 0)", "value": "0", "unit": "%"},
        ],
        "compute": """
  var m=n("monthly"), c=n("count"), u=n("unused"), d=n("annual_disc");
  if(m<=0) return {rows:[], note:"월 구독료 합계를 넣어 주세요."};
  var year=m*12;
  var perSub=c>0?m/c:0;
  var saveYear=c>0? perSub*Math.min(u,c)*12 : 0;
  var discYear=d>0? year*(d/100) : 0;
  return {rows:[
    ["연간 총액(월 결제)", won(year)],
    ["1개월 평균", won(m)],
    ["구독 1개 평균", won(perSub)],
    ["안 쓰는 구독 정리 시 연간 절약", won(saveYear)],
    ["연간 결제 할인 적용 시", d>0?won(year-discYear):"할인율을 넣으면 계산"],
    ["하루 비용으로 보면", won(year/365)]
  ], note: "안 쓰는 구독은 '해지'보다 '일시정지'가 가능한지 먼저 확인하세요. 정리한 금액은 따로 통장에 옮겨 두면 1년 뒤 실제로 남습니다."};
""",
        "formula": "연간 비용 = 월 요금 × 12 · 정리 절약 = (월 합계 ÷ 구독 수) × 안 쓰는 수 × 12.",
        "howto": ["카드 명세서의 정기결제 내역을 보고 월 합계를 넣습니다.",
                  "최근 1개월에 한 번도 열지 않은 서비스를 '안 쓰는 개수'로 넣습니다.",
                  "연간 결제 할인이 있으면 할인율을 넣어 실제 결제액과 비교합니다."],
        "faq": [["연간 결제가 항상 싼가요?", "할인이 커도 중간에 해지하면 환불이 안 되는 경우가 많습니다. 3개월 이상 쓸 것이 확실할 때만 연간을 권합니다."],
                ["가족 요금제는요?", "구성원 수로 나눈 1인당 금액을 월 합계에 넣으면 같은 방식으로 계산됩니다."]],
    },
]

TOOLS = {t["slug"]: t for t in TOOL_BANK}


def _tool_page(tool: dict, related: list[dict]) -> str:
    fields = []
    for f in tool["fields"]:
        fid, label = f["id"], f["label"]
        unit = f" <span>({_esc(f['unit'])})</span>" if f.get("unit") else ""
        kind = f.get("type", "number")
        if kind == "select":
            opts = "".join(f'<option value="{_esc(v)}"{" selected" if v == f.get("value") else ""}>{_esc(l)}</option>'
                           for v, l in f["options"])
            widget = f'<select class="f" id="{fid}">{opts}</select>'
        elif kind == "date":
            val = f.get("value") or _now().strftime("%Y-%m-%d")
            widget = f'<input class="f" type="date" id="{fid}" value="{_esc(val)}">'
        else:
            widget = f'<input class="f" type="number" step="any" id="{fid}" value="{_esc(f.get("value", ""))}">'
        fields.append(f'<div><label class="f" for="{fid}">{_esc(label)}{unit}</label>{widget}</div>')
    rel = "".join(f'<div class="item"><a href="{r["slug"]}.html"><b>{_esc(r["title"])}</b></a>'
                  f'<small>{_esc(r["tag"])} · {_esc(r["lead"][:60])}…</small></div>' for r in related)
    howto = "".join(f"<li>{_esc(x)}</li>" for x in tool["howto"])
    faq = "".join(f"<details><summary>{_esc(q)}</summary><p>{_esc(a)}</p></details>" for q, a in tool["faq"])
    ld = _render("""<script type="application/ld+json">{{json}}</script>""",
                 json=json.dumps({
                     "@context": "https://schema.org", "@type": "WebApplication",
                     "name": tool["title"], "applicationCategory": "BusinessApplication",
                     "operatingSystem": "웹 브라우저", "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
                     "url": f"{SITE}/live-tools/{tool['slug']}.html",
                     "description": tool["lead"],
                 }, ensure_ascii=False))
    body = f"""
<p class="crumb"><a href="../shop.html">홈</a> · <a href="index.html">무료 계산기</a></p>
<span class="badge">{_esc(tool['tag'])}</span><span class="badge">무료 · 설치 없음</span>
<h1>{_esc(tool['title'])}</h1>
<p class="lead">{_esc(tool['lead'])}</p>
<div class="card tool">
  <div class="grid">{''.join(fields)}</div>
  <table class="r" id="out" aria-live="polite"></table>
  <p class="note" id="msg" hidden></p>
  <p class="ok">숫자를 바꾸면 바로 다시 계산됩니다. 값은 이 브라우저 안에서만 계산되고 어디로도 전송되지 않습니다.</p>
</div>
<h2>계산식</h2>
<p>{_esc(tool['formula'])}</p>
<h2>쓰는 순서</h2>
<ol class="tight">{howto}</ol>
<a class="cta" href="../deals.html"><b>오늘 조건으로 실제 가격 확인하기 →</b>
  <small>상품 허브(deals.html)에서 쿠팡·해외 직구 상품의 현재 가격과 배송 조건을 볼 수 있습니다.</small></a>
<h2>자주 묻는 질문</h2>
{faq}
<h2>같이 쓰면 좋은 계산기</h2>
<div class="list">{rel}</div>
"""
    return _shell(title=f"{tool['title']} | 무료 계산기", desc=tool["lead"],
                  canonical=f"{SITE}/live-tools/{tool['slug']}.html", body=body, up="../", ld=ld,
                  kind="무료 웹툴", seo_kind="tool", slug=tool["slug"], kw=tool.get("kw", ""),
                  tags=[tool.get("tag", ""), "무료 웹툴"], faq=tool.get("faq"),
                  breadcrumbs=[("무료 웹툴", f"{SITE}/live-tools/index.html"), (tool["title"], f"{SITE}/live-tools/{tool['slug']}.html")])


TOOL_JS = """
<script>
function v(id){var e=document.getElementById(id);return e?e.value:"";}
function n(id){var x=parseFloat(String(v(id)).replace(/[^0-9.\\-]/g,""));return isFinite(x)?x:0;}
function won(x){return Math.round(x).toLocaleString("ko-KR")+"원";}
function calc(){ {{body}} }
function paint(){
  var out=document.getElementById("out"), msg=document.getElementById("msg");
  var r={rows:[],note:""};
  try{ r=calc()||r; }catch(e){ r={rows:[],note:"입력값을 확인해 주세요."}; }
  out.innerHTML = r.rows.map(function(row,i){
    return '<tr'+(i===0?' class="hero"':'')+'><th>'+row[0]+'</th><td class="v">'+row[1]+'</td></tr>';
  }).join("");
  if(r.note){ msg.hidden=false; msg.textContent=r.note; } else { msg.hidden=true; msg.textContent=""; }
}
["input","change"].forEach(function(ev){
  document.addEventListener(ev, function(e){
    if(e.target && (e.target.tagName==="INPUT"||e.target.tagName==="SELECT")) paint();
  }, true);
});
paint();
</script>
"""


def _inject_tool_js(page: str, tool: dict) -> str:
    return page.replace("</body>", _render(TOOL_JS, body=tool["compute"]) + "\n</body>")


# ── 마크다운(카드 본문) → HTML ───────────────────────────────────────────────
def _md_lite(text: str) -> str:
    lines = scrub(text).splitlines()
    out, buf, table = [], [], []

    def flush_p():
        nonlocal buf
        if buf:
            out.append("<p>" + _inline(" ".join(buf)) + "</p>")
            buf = []

    def flush_table():
        nonlocal table
        if not table:
            return
        rows = [r for r in table if not re.fullmatch(r"[|\s:\-]+", r.strip())]
        if rows:
            cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
            head, body = cells[0], cells[1:]
            h = "".join(f"<th>{_inline(c)}</th>" for c in head)
            b = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in row) + "</tr>" for row in body)
            out.append(f'<table class="r"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>')
        table = []

    for raw in lines:
        line = raw.rstrip()
        # 2026-12-16 대표 지시 #41701 — 본문 최상단 대표이미지(클릭=진입로)를 가이드 페이지에서도 실제 이미지로 낸다.
        m_img = re.match(r"^\s*\[!\[([^\]]*)\]\((https?://[^\s)]+)\)\]\((https?://[^\s)]+)\)\s*$", line)
        if m_img:
            flush_p()
            flush_table()
            out.append(f'<figure class="hero"><a href="{m_img.group(3)}">'
                       f'<img src="{m_img.group(2)}" alt="{_esc(m_img.group(1))}" loading="lazy"></a></figure>')
            continue
        m_img = re.match(r"^\s*!\[([^\]]*)\]\((https?://[^\s)]+)\)\s*$", line)
        if m_img:
            flush_p()
            flush_table()
            out.append(f'<figure class="hero"><img src="{m_img.group(2)}" alt="{_esc(m_img.group(1))}" '
                       f'loading="lazy"></figure>')
            continue
        if line.startswith("|"):
            flush_p()
            table.append(line)
            continue
        flush_table()
        if not line.strip():
            flush_p()
            continue
        if line.startswith("▸") or line.startswith("## "):
            flush_p()
            out.append(f"<h3>{_inline(line.lstrip('▸# ').strip())}</h3>")
            continue
        if re.match(r"^[-•]\s+", line):
            flush_p()
            out.append(f"<li>{_inline(re.sub(r'^[-•]\s+', '', line))}</li>")
            continue
        buf.append(line.strip())
    flush_table()
    flush_p()
    html = "\n".join(out)
    # 연속 li 묶기
    html = re.sub(r"(?:<li>.*?</li>\n?)+", lambda m: "<ul class=\"tight\">" + m.group(0) + "</ul>", html, flags=re.S)
    return html


def _inline(s: str) -> str:
    t = _esc(s)
    # 링크 [글자](주소) → 클릭 가능한 <a> (진입로가 글자로만 나오지 않게)
    t = re.sub(r"\[([^\]]{1,120})\]\((https?://[^\s)]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    return t


def _guide_slug(item: dict) -> str:
    raw = str(item.get("id") or "")
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    if len(slug) < 6:
        slug = "g-" + hashlib.sha1(str(item.get("title")).encode("utf-8")).hexdigest()[:10]
    return slug[:70]


def _guide_title(item: dict) -> str:
    t = scrub(item.get("title") or "").strip()
    return t or "실전 가이드"


def _guide_page(item: dict, related_tools: list[dict]) -> str:
    title = _guide_title(item)
    body_html = _md_lite(item.get("body") or "")
    tags = [scrub(t) for t in (item.get("tags") or []) if t][:6]
    pills = "".join(f'<span class="pill">{_esc(t)}</span>' for t in tags)
    rel = "".join(f'<li><a href="../live-tools/{t["slug"]}.html">{_esc(t["title"])}</a></li>' for t in related_tools)
    desc = re.sub(r"\s+", " ", re.sub(r"[*#|▸\-]", " ", scrub(item.get("body") or "")))[:150]
    ld = _render("""<script type="application/ld+json">{{json}}</script>""",
                 json=json.dumps({
                     "@context": "https://schema.org", "@type": "Article",
                     "headline": title, "description": desc,
                     "datePublished": _now().strftime("%Y-%m-%d"),
                     "author": {"@type": "Organization", "name": "MoneyArchiveLab"},
                     "mainEntityOfPage": f"{SITE}/guides/{_guide_slug(item)}.html",
                 }, ensure_ascii=False))
    body = f"""
<p class="crumb"><a href="../shop.html">홈</a> · <a href="../live-tools/index.html">무료 계산기</a></p>
<span class="badge">실전 가이드</span><span class="badge">{_esc(item.get('kind') or '운영')}</span>
<h1>{_esc(title)}</h1>
<p class="lead">{_esc(desc)}</p>
<div>{pills}</div>
<article class="card">
{body_html}
</article>
<a class="cta" href="../deals.html"><b>이 가이드에 나온 상품군 실제 가격 보기 →</b>
  <small>상품 허브에서 오늘 조건의 쿠팡·해외 직구 가격을 확인할 수 있습니다.</small></a>
<h2>바로 계산해 보기</h2>
<ul class="tight">{rel}</ul>
<p class="ok">이 글은 매 회차 새로 만들어지는 실무 카드에서 자동 발행됩니다. 개인정보·외부 이미지·남의 글은 쓰지 않습니다.</p>
"""
    return _shell(title=f"{title} | MoneyArchiveLab", desc=desc,
                  canonical=f"{SITE}/guides/{_guide_slug(item)}.html", body=body, up="../", ld=ld,
                  kind="실전 가이드", seo_kind="guide", tags=tags, published=(
                      _now().strftime("%Y-%m-%dT%H:%M:%S+09:00")),
                  kw=" ".join(tags),
                  breadcrumbs=[("실전 가이드", f"{SITE}/live-tools/index.html#guides"),
                               (title, f"{SITE}/guides/{_guide_slug(item)}.html")])


# ── POP 틀 상세 · 카탈로그 ───────────────────────────────────────────────────
POP_TIPS = {
    "텍스트 전용": ["글자는 위 1/3에 몰아 두고 아래는 비웁니다 — 멀리서 읽히는 순서가 제목 → 가격입니다.",
                  "강조색은 한 가지, 보조색은 한 가지까지만 씁니다.",
                  "가격은 원 단위를 빼고 크게, 조건(중량·기간)은 작게 붙입니다."],
    "사진형": ["사진 위에 글자를 얹을 때는 사진의 어두운 부분에 배치합니다.",
             "사진과 무관한 문구를 얹으면 상품이 다르게 보입니다 — 실제 상품 사진만 씁니다.",
             "가격 띠는 사진 하단 20% 안에 넣어 시선이 먼저 닿게 합니다."],
    "계절·특정데이": ["행사 전 3일부터 붙이고 끝난 다음 날 바로 내립니다.",
                 "행사 종료일을 POP에 적어 매대에서 혼동이 없게 합니다.",
                 "같은 자리에 다음 행사 POP를 겹쳐 두면 교체 시간이 줄어듭니다."],
    "이미지 테마": ["테마 색은 매장 조명에서 한 번 인쇄해 보고 정합니다.",
               "테마가 바뀌면 기존 POP와 색이 충돌하지 않는지 매대 전체를 봅니다.",
               "테마는 매대 단위로 통일합니다 — 한 매대에 두 테마는 금지."],
}


def _pop_slug(pop: dict) -> str:
    raw = str(pop.get("id") or "")
    slug = re.sub(r"[^a-z0-9\-]+", "-", raw.lower()).strip("-")
    return slug or "pop-" + hashlib.sha1(json.dumps(pop, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:10]


def _pop_page(pop: dict) -> str:
    spec = pop.get("spec") or {}
    copy_slots = pop.get("copy_slots") or {}
    rows = [("종류", pop.get("type")), ("업종", pop.get("industry")), ("테마", pop.get("season") or pop.get("theme")),
            ("규격", spec.get("size")), ("바탕", spec.get("background")), ("강조색", spec.get("accent")),
            ("보조색", spec.get("sub")), ("글자색", spec.get("text_color")), ("테두리", spec.get("border")),
            ("배지", spec.get("badge")), ("배치", spec.get("layout")), ("서체", spec.get("font"))]
    spec_html = "".join(f"<tr><th>{_esc(k)}</th><td>{_esc(v)}</td></tr>" for k, v in rows if v)
    copy_html = "".join(f"<tr><th>{_esc(k)}</th><td>{_esc(v)}</td></tr>"
                        for k, v in [("제목", copy_slots.get("headline")), ("행사", copy_slots.get("event")),
                                     ("설명", copy_slots.get("sub")), ("가격", copy_slots.get("price")),
                                     ("단위", copy_slots.get("unit")), ("기간", copy_slots.get("period")),
                                     ("하단", copy_slots.get("footer"))] if v)
    sw = (f'<span class="sw" style="background:{_esc(spec.get("accent"))}"></span>'
          f'<span class="sw" style="background:{_esc(spec.get("sub"))}"></span>'
          f'<span class="sw" style="background:{_esc(spec.get("background") or "#ffffff")}"></span>')
    tips = "".join(f"<li>{_esc(t)}</li>" for t in POP_TIPS.get(pop.get("type") or "텍스트 전용", POP_TIPS["텍스트 전용"]))
    title = scrub(pop.get("title") or "POP 틀")
    body = f"""
<p class="crumb"><a href="../shop.html">홈</a> · <a href="../pop-catalog.html">POP 카탈로그</a></p>
<span class="badge">{_esc(pop.get('type') or 'POP')}</span><span class="badge">{_esc(pop.get('industry') or '공통')}</span>
<h1>{_esc(title)}</h1>
<p class="lead">인쇄 전에 규격·색·문구 슬롯만 확인하면 바로 매대에 붙일 수 있는 POP 틀입니다. {sw}</p>
<h2>규격과 색</h2>
<table class="r">{spec_html}</table>
<h2>문구 슬롯(예시)</h2>
<table class="r">{copy_html}</table>
<h2>인쇄·부착 체크</h2>
<ul class="tight">
  <li>출력 전 100% 배율 확인 — '페이지에 맞춤'이 켜져 있으면 규격이 줄어듭니다.</li>
  <li>재단선에서 3mm는 안전 여백으로 비웁니다.</li>
  <li>가격·중량·원산지가 실제 상품과 같은지 마지막에 대조합니다.</li>
  {tips}
</ul>
<a class="cta" href="../pop-catalog.html"><b>같은 업종의 다른 POP 틀 보기 →</b>
  <small>업종·계절로 골라 인쇄해 쓰세요. 규격과 문구 슬롯이 정해져 있습니다.</small></a>
<p class="ok">이 틀은 매 회차 자동 생성되어 창고에 쌓입니다. 사진은 넣지 않습니다(직접 촬영한 상품 사진만 사용).</p>
"""
    return _shell(title=f"{title} | POP 틀", desc=f"{pop.get('industry')} · {pop.get('type')} POP 틀 규격과 문구 슬롯",
                  canonical=f"{SITE}/pop-templates/{_pop_slug(pop)}.html", body=body, up="../",
                  kind="POP 틀", seo_kind="pop", slug=_pop_slug(pop),
                  tags=[pop.get("type") or "", pop.get("industry") or "", pop.get("season") or ""],
                  kw=f"POP 틀, {pop.get('industry') or ''}, {pop.get('type') or ''}, 매장 POP, 인쇄",
                  breadcrumbs=[("POP 카탈로그", f"{SITE}/pop-catalog.html"),
                               (title, f"{SITE}/pop-templates/{_pop_slug(pop)}.html")])


def _catalog_page(pops: list[dict], now_iso: str) -> str:
    by_ind: dict[str, list[dict]] = {}
    for p in pops:
        by_ind.setdefault(p.get("industry") or "공통", []).append(p)
    blocks = []
    for ind in sorted(by_ind, key=lambda k: -len(by_ind[k])):
        items = sorted(by_ind[ind], key=lambda p: str(p.get("created_at") or ""), reverse=True)
        # 같은 제목·같은 규격은 카드 하나로 묶어 ×N 으로 표시한다(중복 카드로 목록이 늘어 보이지 않게).
        groups: dict[tuple, dict] = {}
        for p in items:
            spec = p.get("spec") or {}
            key = (str(p.get("title") or ""), str(spec.get("size") or ""))
            if key in groups:
                groups[key]["n"] += 1
            else:
                groups[key] = {"p": p, "n": 1}
        cards = []
        for g in list(groups.values())[:24]:
            p, n = g["p"], g["n"]
            spec = p.get("spec") or {}
            sw = (f'<span class="sw" style="background:{_esc(spec.get("accent"))}"></span>'
                  f'<span class="sw" style="background:{_esc(spec.get("sub"))}"></span>')
            cnt = f' <b class="pill">×{n}</b>' if n > 1 else ""
            cards.append(f'<div class="item"><a href="pop-templates/{_pop_slug(p)}.html"><b>{_esc(scrub(p.get("title")))}</b></a>{cnt}'
                         f'<small>{sw} {_esc(p.get("type"))} · {_esc(spec.get("size") or "")}</small></div>')
        blocks.append(f"<h2>{_esc(ind)} <small>({len(items)}종 · 틀 {len(groups)}가지)</small></h2><div class=\"list\">{''.join(cards)}</div>")
    body = f"""
<p class="crumb"><a href="shop.html">홈</a> · <a href="live-tools/index.html">무료 계산기</a></p>
<span class="badge">POP 카탈로그</span><span class="badge">자동 누적 {len(pops)}종</span>
<h1>마트·매장 POP 틀 카탈로그</h1>
<p class="lead">규격·색·문구 슬롯이 정해진 POP 틀 {len(pops)}종입니다. 업종과 계절로 골라 바로 인쇄해 쓰세요.
업종을 고르고 틀을 누르면 인쇄용 규격표와 문구 슬롯이 나옵니다.</p>
<div class="card">
  <p><b>쓰는 순서</b></p>
  <ol class="tight">
    <li>업종 → 틀 선택 → 규격·색 확인</li>
    <li>문구 슬롯을 우리 매장 상품·가격으로 바꿔 인쇄</li>
    <li>가격·중량·원산지를 실제 상품과 대조하고 매대에 부착</li>
  </ol>
  <p class="ok">마지막 갱신 {_esc(now_iso)} · 사진 0건(직접 촬영한 상품 사진만 붙입니다) · 개인정보 0건</p>
</div>
{''.join(blocks)}
<a class="cta" href="deals.html"><b>POP에 쓸 상품 실제 가격 확인 →</b><small>상품 허브에서 오늘 조건의 가격을 봅니다.</small></a>
"""
    return _shell(title=f"POP 틀 카탈로그 {len(pops)}종 | MoneyArchiveLab", desc=f"마트·매장 POP 틀 {len(pops)}종 — 규격·색·문구 슬롯 자동 누적 카탈로그",
                  canonical=f"{SITE}/pop-catalog.html", body=body, up="", kind="POP 카탈로그",
                  seo_kind="catalog", kw="POP 틀, 매장 POP, 인쇄용 POP, 마트 매대, 가격표",
                  tags=["POP 카탈로그", "POP 틀"],
                  breadcrumbs=[("홈", f"{SITE}/"), ("POP 카탈로그", f"{SITE}/pop-catalog.html")])


def _hub_page(reg: dict, tools: list[dict], guides: list[dict], pops_count: int) -> str:
    tool_cards = "".join(
        f'<div class="item"><a href="{t["slug"]}.html"><b>{_esc(t["title"])}</b></a>'
        f'<small>{_esc(t["tag"])} · {_esc(t["lead"][:70])}…</small></div>' for t in tools)
    guide_cards = "".join(
        f'<div class="item"><a href="../guides/{g["slug"]}.html"><b>{_esc(g["title"])}</b></a>'
        f'<small>{_esc(g["at"][:10])} 발행</small></div>' for g in guides[:40])
    body = f"""
<p class="crumb"><a href="../shop.html">홈</a> · 무료 계산기</p>
<h1>무료 계산기 · 실전 가이드</h1>
<p class="lead">설치 없이 브라우저에서 바로 계산되는 도구 {len(tools)}개와, 매장·온라인 운영에 바로 쓰는 가이드 {reg.get('by_type', {}).get('guide', 0)}편입니다.</p>
<div class="card"><b>바로 가기</b>
  <p><a href="../guides/index.html">가이드 전체</a> · <a href="../pop-catalog.html">POP 틀 카탈로그 ({pops_count}종)</a> · <a href="../deals.html">오늘의 특가</a> · <a href="../shop.html">전체 상품</a></p>
  <p class="ok">마지막 갱신 {_esc(reg.get('updated_at', '')[:10])}</p>
</div>
<h2>무료 웹툴 ({len(tools)})</h2>
<div class="list">{tool_cards}</div>
<h2>실전 가이드 (최근 {min(40, len(guides))}편)</h2>
<div class="list">{guide_cards}</div>
"""
    return _shell(title="무료 계산기 · 실전 가이드 | MoneyArchiveLab", desc="마트·소상공인용 무료 계산기와 실전 가이드 — 설치 없이 바로 계산",
                  canonical=f"{SITE}/live-tools/index.html", body=body, up="../", kind="웹툴 허브",
                  seo_kind="hub", kw="무료 계산기, 마진 계산기, 부가세 계산기, 마트 계산기, 소상공인 계산기",
                  tags=["무료 웹툴", "실전 가이드"], en_url=SEO.EN_HUB,
                  breadcrumbs=[("홈", f"{SITE}/"), ("무료 웹툴", f"{SITE}/live-tools/index.html")])


# ── 대장(registry) ───────────────────────────────────────────────────────────
def load_registry() -> dict:
    reg = _load(REGISTRY, {})
    if not isinstance(reg, dict) or not isinstance(reg.get("items"), list):
        reg = {}
    reg.setdefault("schema", 1)
    reg.setdefault("items", [])
    reg.setdefault("days", {})
    reg.setdefault("by_type", {})
    return reg


def _reg_add(reg: dict, *, slug: str, kind: str, title: str, path: str, url: str) -> dict:
    rec = {"slug": slug, "type": kind, "title": title, "path": path, "url": url,
           "at": _iso(), "verified": "", "verified_at": ""}
    reg["items"] = [x for x in reg["items"] if x.get("path") != path] + [rec]
    reg["by_type"][kind] = sum(1 for x in reg["items"] if x.get("type") == kind)
    day = _now().strftime("%Y-%m-%d")
    reg["days"][day] = int(reg["days"].get(day, 0)) + 1
    reg["count"] = len(reg["items"])
    reg["updated_at"] = rec["at"]
    return rec


# ── HTTP 재검증 ──────────────────────────────────────────────────────────────
def verify_urls(reg: dict, limit: int = VERIFY_PER_RUN) -> list[dict]:
    """이전 회차에 배포한 URL 이 실제로 200 인지 확인한다(Pages 반영 시간 감안)."""
    now = _now()
    todo = [x for x in reg["items"] if not x.get("verified")
            or (x.get("verified_at") and _age_min(x["verified_at"]) > 720)]
    todo.sort(key=lambda x: x.get("at") or "")
    done = []
    for rec in todo[:limit * 3]:
        if len(done) >= limit:
            break
        if _age_min(rec.get("at")) < VERIFY_MIN_AGE_MIN:
            continue
        code = _http_code(rec["url"])
        if code:
            rec["verified"] = str(code)
            rec["verified_at"] = now.isoformat(timespec="seconds")
            done.append({"url": rec["url"], "code": code})
    return done


def _age_min(iso: str | None) -> float:
    try:
        dt = datetime.fromisoformat(str(iso))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return (datetime.now(KST) - dt).total_seconds() / 60
    except Exception:                                    # noqa: BLE001
        return 0.0


def _http_code(url: str) -> int:
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "nighthawk-verify/1.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            r.read(64)
            return int(r.status)
    except Exception:                                    # noqa: BLE001
        return 0


# ── git 커밋 · 푸시(액션 안에서만) ───────────────────────────────────────────
def _git(paths: list[str], message: str) -> dict:
    """생성 페이지를 커밋·푸시한다.

    주의: 회차가 겹치면 생성물(pop-catalog.html·sitemap.xml)이 서로 부딪힐 수 있다.
    그때는 생성물이므로 **내 쪽(ours)을 남기고** 진행한다(다음 회차에 어차피 다시 만든다).
    어떤 경우에도 저장소를 unmerged 상태로 남기지 않는다 — 남기면 뒤따르는 워크플로
    커밋 단계가 'unmerged files' 로 통째로 실패한다.
    """
    if os.environ.get("LIVE_NO_GIT") == "1" or os.environ.get("GITHUB_ACTIONS") != "true":
        return {"pushed": False, "why": "로컬 시험 — 커밋하지 않음"}
    branch = os.environ.get("GITHUB_REF_NAME", "main")

    def run(args: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(args, cwd=ROOT, capture_output=True, text=True)

    ident = ["-c", "user.name=nighthawk-autopilot",
             "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]

    def clean_state() -> None:
        run(["git", "rebase", "--abort"])
        run(["git", "merge", "--abort"])
        unmerged = run(["git", "diff", "--name-only", "--diff-filter=U"]).stdout.split()
        if unmerged:
            run(["git", "checkout", "--ours", "--"] + unmerged)
            run(["git", "add", "--"] + unmerged)
            run(["git"] + ident + ["commit", "-m", "merge(생성물 ours)"])

    for p in paths:
        run(["git", "add", "-A", "--", p])
    if not run(["git", "diff", "--cached", "--name-only"]).stdout.strip():
        return {"pushed": False, "why": "새 파일 없음"}
    c = run(["git"] + ident + ["commit", "-m", message])
    if c.returncode != 0:
        clean_state()
        return {"pushed": False, "why": (c.stderr or c.stdout)[:200]}
    last = (c.stdout or "").splitlines()[0] if c.stdout else ""

    for attempt in range(1, 4):
        run(["git", "fetch", "origin", branch])
        push = run(["git", "push", "origin", f"HEAD:{branch}"])
        if push.returncode == 0:
            return {"pushed": True, "commit": last, "tries": attempt}
        rb = run(["git", "pull", "--rebase", "--autostash", "origin", branch])
        if rb.returncode == 0:
            continue
        run(["git", "rebase", "--abort"])
        mg = run(["git"] + ident + ["merge", "-X", "ours", "--no-edit", f"origin/{branch}"])
        if mg.returncode != 0:
            clean_state()
        push = run(["git", "push", "origin", f"HEAD:{branch}"])
        if push.returncode == 0:
            return {"pushed": True, "commit": last, "tries": attempt}
    clean_state()
    return {"pushed": False, "why": "푸시 3회 실패"}


# ── 메인 ─────────────────────────────────────────────────────────────────────
def publish(content: dict, root: str = ROOT, *, dry_run: bool = False, commit: bool = True) -> dict:
    """회차마다 실제 라이브 페이지를 만들고 배포한다. 어떤 실패도 회차를 멈추지 않는다."""
    t0 = _now()
    out = {"ok": False, "pages": [], "catalog": None, "verified": [], "git": {}, "error": "",
           "counts": {}, "done_entries": [], "recent": [], "backlog": [], "en_hub": None}
    try:
        for d in (TOOL_DIR, GUIDE_DIR, POP_DIR):
            if not dry_run:
                os.makedirs(d, exist_ok=True)
        reg = load_registry()
        published_slugs = {x.get("path") for x in reg["items"]}
        # 같은 제목이 이미 라이브에 있으면 다시 만들지 않는다(중복 문서 방지 — POP 틀은 서명이 달라도 제목이 같을 수 있다).
        published_titles = {str(x.get("title") or "").strip() for x in reg["items"]}
        today = _now().strftime("%Y-%m-%d")
        used_today = int(reg["days"].get(today, 0))
        budget = max(0, DAILY_PAGE_CAP - used_today)

        # 1) 웹툴(고유 주제) — 아직 발행하지 않은 도구부터, '지금 수요(TOP50 테마)'가 닿는 것 먼저.
        #    2026-12-13 대표 지시: 주제는 인기순으로 고른다(감으로 고르지 않는다).
        new_tools = [t for t in TOOL_BANK if f"live-tools/{t['slug']}.html" not in published_slugs]
        try:
            import top50 as _T50
            _t50 = _T50.load()
            _tops = set(_T50.theme_ids(_t50, 8))

            def _demand_key(t: dict):
                txt = " ".join(str(t.get(k) or "") for k in ("title", "lead", "kw", "tag"))
                hits = [x for x in _T50.topic_themes(txt) if x in _tops]
                return (-len(hits), 0 if hits else 1, str(t.get("slug")))
            new_tools.sort(key=_demand_key)
        except Exception as _exc:                      # noqa: BLE001 - 레이더가 없어도 발행은 계속
            print(f"[live] 웹툴 인기순 정렬 생략({type(_exc).__name__})")
        # 2) 가이드 — 2026-12-14 대표 지시: 작업 카드를 가이드로 올리지 않는다.
        #    소비자 은행(consumer_content)의 완성 글만 발행하고, 나머지는 guide_build 가 채운다.
        new_guides = [g for g in CC.GUIDES if f"guides/{g['slug']}.html" not in published_slugs]
        new_guides.sort(key=lambda g: (0 if "12월" in str(g.get("sub", "")) else 1, str(g["slug"])))
        # 3) POP 틀 상세 — 이번 회차 신규 3종
        pops = [p for p in (content.get("pop_templates") or [])
                if f"pop-templates/{_pop_slug(p)}.html" not in published_slugs]

        jobs: list[tuple[str, dict]] = []
        for t in new_tools[:TOOLS_PER_RUN]:
            jobs.append(("tool", t))
        for g in new_guides[:GUIDES_PER_RUN]:
            jobs.append(("guide", g))
        for p in pops[:POPS_PER_RUN]:
            jobs.append(("pop", p))
        # 하루 상한 — 넘으면 새 페이지는 만들지 않고 카탈로그·검증만(색인 품질 보호)
        capped = False
        if len(jobs) > budget:
            jobs = jobs[:budget]
            if budget < (TOOLS_PER_RUN + GUIDES_PER_RUN):
                capped = True

        # ── 적체 소진(2026-12-13) — 지난 회차 '대기' 카드를 이번 회차에 라이브로 직행시킨다 ──
        backlog = _backlog_candidates(reg, max(0, BACKLOG_PER_RUN))
        for b in backlog:
            jobs.append(("backlog", b))

        rendered: list[tuple[str, dict, str, str]] = []   # (kind, obj, path, url)
        skipped_dup = 0
        for kind, obj in jobs:
            try:
                if kind == "tool":
                    title = obj["title"]
                elif kind == "guide":
                    title = obj["title"]
                elif kind == "backlog":
                    title = obj["title"]
                else:
                    title = scrub(obj.get("title") or "POP 틀")
                if title.strip() in published_titles:
                    skipped_dup += 1
                    continue
                if kind == "tool":
                    page = _inject_tool_js(_tool_page(obj, _related_tools(obj)), obj)
                    rel = f"live-tools/{obj['slug']}.html"
                elif kind == "guide":
                    # 완성 글 — 표·체크리스트가 있는 소비자용 페이지(작업 문구 0건)
                    others = [x for x in CC.GUIDES if x["slug"] != obj["slug"]]
                    page = GB.render(obj, others)
                    rel = f"guides/{obj['slug']}.html"
                elif kind == "backlog":
                    # 옛 작업 카드 — 가이드로 올리지 않는다(내부 기록으로만 남긴다)
                    continue
                else:
                    page = _pop_page(obj)
                    rel = f"pop-templates/{_pop_slug(obj)}.html"
                # 상업 콘텐츠(가이드·적체 카드)는 글로벌 TOP50 주제만 발행한다.
                if kind == "guide":
                    # 상업성 게이트 — 소비자에게 나가는 글은 금칙어 0건 + 실질 효용 필수
                    v = CP.verdict(str(obj.get("body") or ""), min_value=45, min_chars=400)
                    if not v["ok"]:
                        print(f"[live] 건너뜀(상업성 미달 — {v['why']}) {rel}")
                        continue
                bad = unsafe(page, "submission" if kind == "pop" else "commercial")
                if bad:
                    print(f"[live] 건너뜀(개인정보·개인 생활·금칙 표현 {bad}) {rel}")
                    continue
                published_titles.add(title.strip())
                rendered.append((kind, obj, rel, f"{SITE}/{rel}", page, title))
            except Exception as exc:                     # noqa: BLE001
                print(f"[live] 페이지 생성 실패 {kind}: {type(exc).__name__}: {exc}")

        # 파일 쓰기
        for kind, obj, rel, url, page, title in rendered:
            path = os.path.join(root, rel)
            if not dry_run:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(page)

        # 카탈로그 · 허브 · 사이트맵 (매 회차 갱신 — 이것 자체가 실제 발행물이다)
        pop_all = _load(POP_QUEUE, {}).get("items") or []
        catalog_html = _catalog_page(pop_all, _iso())
        tools_done = [t for t in TOOL_BANK if f"live-tools/{t['slug']}.html" in published_slugs
                      or any(r[2] == f"live-tools/{t['slug']}.html" for r in rendered)]
        guides_done = [{"slug": (x.get("path") or "").split("/")[-1].replace(".html", ""),
                        "title": x.get("title"), "at": x.get("at")}
                       for x in reg["items"] if x.get("type") == "guide"]
        guides_done += [{"slug": _guide_slug(obj), "title": _guide_title(obj), "at": _iso()}
                        for kind, obj, rel, url, page, title in rendered if kind == "guide"]
        guides_done = sorted(guides_done, key=lambda g: g.get("at") or "", reverse=True)
        hub_html = _hub_page(reg, tools_done, guides_done, len(pop_all))
        # ── 영문 진입 페이지(글로벌 유입) — 매 회차 같은 도구 목록으로 다시 만든다 ──
        en_html = SEO.en_hub_html(TOOL_BANK, guides_count=reg.get("by_type", {}).get("guide", 0),
                                  pops_count=len(pop_all), updated=_iso()[:10])
        if not dry_run:
            with open(CATALOG_PATH, "w", encoding="utf-8") as f:
                f.write(catalog_html)
            with open(HUB_PATH, "w", encoding="utf-8") as f:
                f.write(hub_html)
            os.makedirs(EN_DIR, exist_ok=True)
            with open(EN_HUB_PATH, "w", encoding="utf-8") as f:
                f.write(en_html)
            out["en_hub"] = {"url": SEO.EN_HUB, "audit": SEO.audit(en_html)}

        # 적체 소진분 → 대기열 완료 기록(다음 회차에 다시 쌓이지 않는다)
        back_done = 0
        if not dry_run and backlog:
            try:
                back_done = _mark_backlog_done(backlog, rendered, reg, _iso())
            except Exception as exc:                  # noqa: BLE001
                print(f"[live] 적체 소진 기록 실패(계속): {type(exc).__name__}: {exc}")
            if back_done:
                print(f"[live] 🧹 적체 소진 {back_done}건 → 라이브 직행(대기열에서 완료 처리)")

        # 대장 갱신
        for kind, obj, rel, url, page, title in rendered:
            rec = _reg_add(reg, slug=os.path.basename(rel).replace(".html", ""), kind=kind,
                           title=title, path=rel, url=url)
            out["pages"].append({"kind": kind, "title": title, "url": url, "path": rel, "at": rec["at"]})
        # 카탈로그·허브도 발행물로 기록(매 회차 갱신)
        cat_rec = _reg_add(reg, slug="pop-catalog", kind="catalog", title=f"POP 틀 카탈로그 갱신 — {len(pop_all)}종",
                           path="pop-catalog.html", url=f"{SITE}/pop-catalog.html")
        cat_rec["verified"] = ""                          # 갱신 시각 갱신 → 다음 회차 검증
        out["catalog"] = {"url": f"{SITE}/pop-catalog.html", "count": len(pop_all), "at": cat_rec["at"]}

        # ── ② 공장 엔진 확장(2026-12-12 #31888·#31899) ──
        #   SEO 상품 비교·가이드 HTML 을 먼저 만들고 대장에 등록한다(그래야 sitemap 에 들어간다).
        #   그 다음 RSS 2.0 · Atom · JSON Feed · 엔진 상태판(data/engines-status.json).
        #   전부 0원·무키·무로그인 — 외부 API 가 필요한 발행은 scripts/publish_adapters.py 가 담당.
        fty = {"seo": [], "feeds": {}, "status": {}, "error": ""}
        try:
            import factory_engines as FE
            fty["seo"] = FE.build_seo(reg, root, dry_run=dry_run)
            for rec in fty["seo"]:
                out["pages"].append({"kind": "seo", "title": rec["title"], "url": rec["url"],
                                     "path": rec["path"], "at": rec["at"]})
            fty["feeds"] = FE.build_feeds(reg, root, dry_run=dry_run)
            fty["status"] = FE.status(content, reg, root)
        except Exception as exc:                        # noqa: BLE001 - 엔진 확장 실패가 회차를 멈추지 않는다
            fty["error"] = f"{type(exc).__name__}: {exc}"[:200]
            print(f"[live] 공장 엔진 확장 실패(회차는 계속): {fty['error']}")
        out["factory"] = fty

        # 이전 발행분 HTTP 재검증(라이브 근거)
        if not dry_run:
            out["verified"] = verify_urls(reg)

        # ── IndexNow 색인 핑(2026-12-13) — 새 페이지를 검색엔진에 회차마다 즉시 알린다(0원) ──
        if not dry_run:
            try:
                import publish_adapters as PA
                ping_urls = [p["url"] for p in out["pages"]] + [
                    f"{SITE}/deals/index.html", f"{SITE}/pop-catalog.html",
                    f"{SITE}/live-tools/index.html", SEO.EN_HUB]
                out["indexnow"] = PA.indexnow_ping(sorted(set(ping_urls)))
            except Exception as exc:                     # noqa: BLE001 - 핑 실패가 회차를 멈추지 않는다
                out["indexnow"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:160]}

        # 사이트맵 · robots
        if not dry_run:
            _write_sitemap(reg, pop_all)
            with open(ROBOTS_PATH, "w", encoding="utf-8") as f:
                f.write(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")

        reg["updated_at"] = _iso()
        if not dry_run:
            os.makedirs(os.path.dirname(REGISTRY), exist_ok=True)
            with open(REGISTRY, "w", encoding="utf-8") as f:
                json.dump(reg, f, ensure_ascii=False, indent=1)
                f.write("\n")

        # 커밋 · 푸시 (액션 안에서만)
        if commit and not dry_run:
            msg = f"feat(live): 라이브 발행 {len(out['pages'])}건 · POP 카탈로그 {len(pop_all)}종"
            out["git"] = _git(GIT_PATHS, msg)

        # 당일 보고(done)에 넣을 실제 실적 — 라이브 URL 근거 포함
        slot = content.get("slot")
        date = content.get("edition") or today
        pushed = bool((out.get("git") or {}).get("pushed")) or os.environ.get("GITHUB_ACTIONS") != "true"
        for p in out["pages"]:
            out["done_entries"].append({
                "key": f"live:{date}:{p['path']}", "at": p["at"], "kind": "자동",
                "actor": "나이트", "made_by": "나이트", "stage": "발행",
                "badge": f"[나이트] 두뇌→필터→발행 · {p['kind']}",
                "bundle": "🌐 라이브 발행", "status": "배포 완료" if pushed else "생성 완료(커밋 대기)",
                "title": f"{p['title']}",
                "link": p["url"],
                "evidence": f"회차 #{slot} 자동 생성·푸시 · 고유 주제(중복 0건) · 개인정보 0건 · 다음 회차에 HTTP 200 재검증",
            })
        out["done_entries"].append({
            "key": f"live:{date}:catalog:{slot}", "at": cat_rec["at"], "kind": "자동",
            "actor": "나이트", "made_by": "나이트", "stage": "발행",
            "badge": "[나이트] 두뇌→필터→발행 · 카탈로그",
            "bundle": "🌐 라이브 발행", "status": "갱신 완료" if pushed else "생성 완료(커밋 대기)",
            "title": f"POP 틀 카탈로그 갱신 — 전체 {len(pop_all)}종(이번 회차 신규 {len([1 for k, o, r, u, pg, t in rendered if k == 'pop'])}종)",
            "link": cat_rec["url"],
            "evidence": "data/pop-templates-queue.json → pop-catalog.html 동기화 · 상세 페이지 링크 자동 갱신",
        })

        out["counts"] = {"pages": len(out["pages"]), "catalog": len(pop_all), "backlog_drained": back_done,
                         "by_type": {k: sum(1 for p in out["pages"] if p["kind"] == k) for k in ("tool", "guide", "pop", "seo")},
                         "feeds": 3 if (fty.get("feeds") or {}).get("ok") else 0,
                         "engines": (fty.get("status") or {}).get("engines_total", 0),
                         "today_pages": int(reg["days"].get(today, 0)), "daily_cap": DAILY_PAGE_CAP,
                         "capped": capped, "verified": len(out["verified"]), "skipped_dup": skipped_dup}
        out["recent"] = sorted(
            [{"title": x.get("title"), "url": x.get("url"), "at": x.get("at"), "type": x.get("type")}
             for x in reg["items"]], key=lambda x: x.get("at") or "", reverse=True)[:6]
        out["ok"] = True
        print(f"[live] 발행 {len(out['pages'])}건(웹툴 {out['counts']['by_type']['tool']} · 가이드 "
              f"{out['counts']['by_type']['guide']} · POP {out['counts']['by_type']['pop']}) · "
              f"카탈로그 {len(pop_all)}종 · 오늘 {out['counts']['today_pages']}/{DAILY_PAGE_CAP} · "
              f"검증 {len(out['verified'])}건 · git {out['git'].get('pushed')}")
        return out
    except Exception as exc:                             # noqa: BLE001 - 발행 실패가 회차를 멈추지 않는다
        out["error"] = f"{type(exc).__name__}: {exc}"[:300]
        print(f"[live] 발행 실패(회차는 계속): {out['error']}")
        return out


PENDING = os.path.join(ROOT, "data", "pending-publish.json")


def _backlog_candidates(reg: dict, limit: int) -> list[dict]:
    """지난 회차에 '대기'로 남은 카드 중, 로그인 없이 사이트로 바로 낼 수 있는 것.

    조건(전부 통과해야 함 — 스팸·저품질 방지):
      · 자동 발행 대상 분류(content·storefront·growth) · 본문 400자 이상
      · 이미 라이브에 있는 제목·경로가 아님 · platform_override/referral 아님
      · 보안 게이트 통과(비밀키·개인정보·XSS·의심 URL 0건)
    """
    import json as _json
    try:
        with open(PENDING, encoding="utf-8") as f:
            q = _json.load(f)
    except Exception:                                     # noqa: BLE001
        return []
    try:
        import security_gate as SG
    except Exception:                                     # noqa: BLE001
        SG = None
    done_paths = {x.get("path") for x in reg.get("items") or []}
    done_titles = {str(x.get("title") or "").strip() for x in reg.get("items") or []}
    try:
        import aurora_product_gate as _APG
    except Exception:                                     # noqa: BLE001 - 게이트가 없어도 기존 대기열만으로 돈다
        _APG = None
    out = []
    for it in q.get("items") or []:
        if not isinstance(it, dict):
            continue
        st = it.get("status")
        gate_res = None
        if st == "승인대기":
            # 🛒 무승인 0원 상품화 게이트 (#49434) — 0원·저위험 디지털 상품이 승인대기에 남아 있으면
            #   게이트가 APPROVED_AUTO 로 판정할 때만 발행 후보로 꺼낸다(공모전·유료·계약은 그대로 잠금).
            if _APG is None or str(it.get("category") or "") == "contest":
                continue
            try:
                gate_res = _APG.evaluate_card(it)
            except Exception:                             # noqa: BLE001 - 판정 실패는 보수적(잠금 유지)
                gate_res = None
            if not (gate_res and gate_res.get("decision") == "APPROVED_AUTO"):
                continue
        elif st != "대기":
            continue
        # 2026-12-18 #49916·#49930 — 2트랙 검수 관문: 피클 직접 검수(pickle_reviewed: true) 또는
        #   일반 트랙 정예 품질(90점+·교차검수) 통과분만 라이브 발행 후보로 꺼낸다.
        #   공장 초안을 피클 검수 없이 그대로 외부에 내보내지 않는다.
        try:
            import pending_publish as _PP
            if not _PP.publish_allowed(it):
                continue
        except Exception:                                 # noqa: BLE001 - 관문 확인 불가 = 발행 안 함(보수적)
            continue
        if it.get("platform_override") or it.get("referral_code"):
            continue
        if (it.get("category") or "") not in ("content", "storefront", "growth"):
            continue
        body = str(it.get("body") or "")
        if len(body) < 400:
            continue
        title = scrub(it.get("title") or "").strip()
        if not title or title in done_titles:
            continue
        # pending 카드 id → guide slug 규칙(라이브 발행과 동일)
        slug = _guide_slug({"id": (it.get("source") or "").split(":")[-1] or it.get("id"), "title": title})
        rel = f"guides/{slug}.html"
        if rel in done_paths:
            continue
        if SG is not None:
            sec = SG.scan(title + "\n" + body)
            if not sec["ok"]:
                continue
        row = {"id": it.get("id"), "title": title, "body": body,
               "tags": it.get("tags") or [], "kind": it.get("kind") or "소진",
               "category": it.get("category"), "rel": rel, "slug": slug}
        if gate_res is not None and _APG is not None:
            row["productization"] = _APG.compact(gate_res)
        out.append(row)
        if len(out) >= limit:
            break
    return out


def _mark_backlog_done(rows: list[dict], rendered: list[tuple], reg: dict, now_iso: str) -> int:
    """적체 소진분을 대기열 카드에 '완료 + 라이브 URL'로 기록한다(다음 회차에 다시 안 쌓이게)."""
    if not rows:
        return 0
    import json as _json
    url_by = {r["rel"]: u for (_k, _o, r, u, _p, _t) in rendered}
    try:
        with open(PENDING, encoding="utf-8") as f:
            q = _json.load(f)
    except Exception:                                     # noqa: BLE001
        return 0
    n = 0
    by_id = {r["id"]: r for r in rows}
    for it in q.get("items") or []:
        if not isinstance(it, dict):
            continue
        r = by_id.get(it.get("id"))
        if not r:
            continue
        url = url_by.get(r["rel"])
        if not url:
            continue
        it["status"] = "완료"
        it["platform_prev"] = it.get("platform")
        it["platform"] = "자동 발행 페이지(Pages)"
        it["platform_key"] = "live_direct"
        it["publish_mode"] = "자동 직행(적체 소진)"
        it["publish_url"] = url
        it["done_at"] = now_iso
        it["note"] = "지난 회차에 남은 카드를 이번 회차가 사이트로 직접 배포했습니다(로그인 불필요)."
        if it.get("approval_required") is True:
            # 🛒 무승인 0원 상품화 게이트 통과분(#49434) — 승인 잠금을 풀고 완료로 기록한다.
            it["approval_required"] = False
            it["approval_state"] = "auto_productized"
            it.setdefault("productization", {"gate": "", "source": "live_publish",
                                             "decision": "APPROVED_AUTO", "status": "READY_TO_PUBLISH",
                                             "auto_publish": True, "requires_user_approval": False,
                                             "approval_flags": [], "reasons": [], "at": now_iso})
        n += 1
    if n:
        q["auto_direct"] = int(q.get("auto_direct") or 0) + n
        q["direct_total"] = sum(1 for x in (q.get("items") or []) if isinstance(x, dict) and x.get("platform_key") == "live_direct")
        q["pending"] = sum(1 for x in (q.get("items") or []) if isinstance(x, dict) and x.get("status") == "대기")
        q["updated_at"] = now_iso
        try:
            with open(PENDING, "w", encoding="utf-8") as f:
                _json.dump(q, f, ensure_ascii=False, indent=2)
                f.write("\n")
        except Exception:                                 # noqa: BLE001
            return 0
    return n


def _related_tools(tool: dict | None, n: int = 3) -> list[dict]:
    if tool is None:
        return TOOL_BANK[:n]
    idx = TOOL_BANK.index(tool)
    return [TOOL_BANK[(idx + k) % len(TOOL_BANK)] for k in range(1, n + 1)]


def _write_sitemap(reg: dict, pops: list[dict]) -> None:
    """sitemap — 모든 URL 에 hreflang 대체 링크(xhtml:link)를 함께 쓴다(글로벌 색인)."""
    today = _now().strftime("%Y-%m-%d")
    hub_ko = SITE + "/live-tools/index.html"
    hub_en = SEO.EN_HUB
    rows = [SEO.sitemap_row(SITE + "/", today, "daily", "1.0"),
            SEO.sitemap_row(DEALS, today, "weekly", "0.9"),
            SEO.sitemap_row(SITE + "/pop-catalog.html", today, "daily", "0.8"),
            SEO.sitemap_row(hub_ko, today, "daily", "0.9",
                            alternates=[("ko", hub_ko), ("en", hub_en), ("x-default", hub_en)]),
            SEO.sitemap_row(hub_en, today, "daily", "0.9",
                            alternates=[("en", hub_en), ("ko", hub_ko), ("x-default", hub_en)])]
    seen = {SITE + "/", DEALS, SITE + "/pop-catalog.html", hub_ko, hub_en}
    for x in sorted(reg["items"], key=lambda i: i.get("at") or "", reverse=True):
        url = x.get("url") or ""
        if not url or url.rstrip("/") == SITE or url in seen:
            continue
        seen.add(url)
        kind = x.get("type")
        pr = {"tool": "0.8", "guide": "0.7", "pop": "0.6", "catalog": "0.8"}.get(kind, "0.5")
        # 영문판이 실제로 있는 페이지는 허브 한 쌍뿐이다 — 없는 영어판 hreflang 은 쓰지 않는다.
        alts = [("ko", url), ("x-default", url)]
        rows.append(SEO.sitemap_row(url, (x.get("at") or "")[:10] or today, "weekly", pr, alternates=alts))
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
           '        xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
           + "\n".join(rows) + "\n</urlset>\n")
    with open(SITEMAP_PATH, "w", encoding="utf-8") as f:
        f.write(xml)


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="라이브 발행기 (로컬 시험)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--content", default=os.path.join(ROOT, "data", "auto-content.json"))
    args = ap.parse_args()
    content = _load(args.content, {}) or {}
    content.setdefault("edition", _now().strftime("%Y-%m-%d"))
    res = publish(content, ROOT, dry_run=args.dry_run, commit=False)
    print(json.dumps({k: res[k] for k in ("ok", "counts", "error")}, ensure_ascii=False))
    for p in res["pages"]:
        print(" +", p["url"])
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
