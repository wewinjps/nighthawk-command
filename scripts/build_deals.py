#!/usr/bin/env python3
"""국가별 통합 상품 허브(deals.html) 생성기.

원칙(2026-12-12 대표 지시 #30496):
  · 접속 브라우저 언어·시간대로 '추천 섹션'을 먼저 보여 주되 **자동 리디렉션 금지**.
    (Amazon Associates 운영협약 — 링크는 방문자가 직접 눌러야 한다 / 쿠팡파트너스 A-2)
  · 상품 링크·가격은 scripts/production_bank.py 의 DK_PRODUCTS(2026-12-11 파트너스 실측)만 쓴다.
    새 링크를 만들지 않는다.
  · 상·하단에 한/영 대가성 고지를 글자 그대로 넣는다.

사용:  python3 scripts/build_deals.py           # deals.html 재생성
       python3 scripts/build_deals.py --check   # 파일이 최신인지 확인(다르면 exit 1)
"""
from __future__ import annotations

import ast
import html
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
OUT = os.path.join(ROOT, "deals.html")

DEALS_HUB = "https://wewinjps.github.io/nighthawk-command/deals.html"
LITTLY = "https://litt.ly/moneyarchivelab"
COUPANG_DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
AMAZON_DISCLOSURE = "As an Amazon Associate I earn from qualifying purchases."
PRICE_DATE = "2026-12-11"
UPDATED = "2026-12-14"

AMAZON_TAG = "moneyarchivel-20"
AMAZON_URL = "https://www.amazon.com/?tag=" + AMAZON_TAG
JOLSE_CODE = "MONEYARCHIVE10"


def _dk_products() -> list[dict]:
    """production_bank.py 의 DK_PRODUCTS 리터럴을 그대로 읽는다(모듈 실행 없이)."""
    path = os.path.join(HERE, "production_bank.py")
    src = open(path, encoding="utf-8").read()
    i = src.index("DK_PRODUCTS = [")
    j = src.index("[", i)
    depth = 0
    for k in range(j, len(src)):
        if src[k] == "[":
            depth += 1
        elif src[k] == "]":
            depth -= 1
            if depth == 0:
                return ast.literal_eval(src[j:k + 1])
    raise SystemExit("DK_PRODUCTS 리터럴을 찾지 못했습니다")


def _split_price(p: dict) -> tuple[str, str]:
    """'13,390원(33% · 정가 19,990원)' → ('13,390원', '33% · 정가 19,990원')."""
    raw = p.get("price", "")
    m = re.match(r"^([^(]+)\(([^)]*)\)\s*$", raw)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return raw, ""


def _card(p: dict) -> str:
    now, was = _split_price(p)
    crit0 = p["crit"][0] if p.get("crit") else ""
    date = p.get("checked", PRICE_DATE)
    note = p.get("note")
    note_html = f'\n      <p class="note">{html.escape(note)}</p>' if note else ""
    was_html = ""
    if was:
        m = re.match(r"^(\d+)%\s*·\s*정가\s*([\d,]+원)$", was)
        if m:
            was_html = (' <span data-i18n="deals_was" data-vars=\'{"pct":"%s","price":"%s"}\'>%s</span>'
                        % (m.group(1), m.group(2), html.escape(was)))
        else:
            was_html = " <span>%s</span>" % html.escape(was)
    return f"""    <article class="card" id="{p['id']}">
      <div class="card-top"><span class="chip" data-nh-cat="{html.escape(p['cat'])}">{html.escape(p['cat'])}</span><span class="origin" data-nh-origin="{html.escape(p['origin'])}">{html.escape(p['origin'])} 직구</span></div>
      <h4>{html.escape(p['name'])}</h4>
      <p class="price"><strong data-nh-price="{html.escape(now)}">{html.escape(now)}</strong>{was_html}</p>
      <p class="hint"><span data-i18n="deals_hint">고를 때 확인:</span> {html.escape(crit0)}</p>{note_html}
      <a class="cta" href="{p['link']}" target="_blank" rel="sponsored noopener noreferrer"><span data-i18n="deals_cta">쿠팡에서 보기</span> <span aria-hidden="true">↗</span></a>
      <p class="fine" data-i18n="deals_fine" data-vars='{{"date":"{date}"}}'>{date} 쿠팡 화면 기준 · 지금 가격·배송 조건은 링크에서 확인</p>
    </article>"""


def _kr_groups(prods: list[dict]) -> str:
    order: list[str] = []
    for p in prods:
        if p["cat"] not in order:
            order.append(p["cat"])
    out = []
    for cat in order:
        items = [p for p in prods if p["cat"] == cat]
        cards = "\n".join(_card(p) for p in items)
        out.append(f"""  <section class="group">
    <h3><span data-nh-cat="{html.escape(cat)}">{html.escape(cat)}</span> <span class="count" data-i18n="deals_count" data-vars='{{"n":{len(items)}}}'>{len(items)}종</span></h3>
    <div class="grid">
{cards}
    </div>
  </section>""")
    return "\n".join(out)


def _pending(title: str, sub: str, status: str) -> str:
    return f"""    <article class="card pending">
      <div class="card-top"><span class="chip">{html.escape(sub)}</span><span class="badge" data-i18n="deals_pending">승인 대기</span></div>
      <h4>{html.escape(title)}</h4>
      <p class="hint">{html.escape(status)}</p>
      <button class="cta disabled" type="button" disabled><span data-i18n="deals_pending_cta">승인되면 버튼이 열립니다</span></button>
      <p class="fine" data-i18n="deals_pending_fine">승인 전에는 제휴 링크를 쓰지 않습니다(네트워크 정책).</p>
    </article>"""


def build() -> str:
    prods = _dk_products()
    kr_count = len(prods)
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>오늘 볼 만한 직구·K-뷰티 — MoneyArchiveLab Deals</title>
<meta name="description" content="로켓직구 18종과 해외 K-뷰티·아마존 제휴 링크를 한 페이지에 모았습니다. 브라우저 언어·시간대로 순서만 바뀌고, 링크는 직접 눌러야 열립니다. 대가성 고지 표시.">
<link rel="canonical" href="{DEALS_HUB}">
<meta name="theme-color" content="#ffffff">
<meta name="robots" content="index,follow">
<meta property="og:type" content="website">
<meta property="og:title" content="오늘 볼 만한 직구·K-뷰티 — MoneyArchiveLab Deals">
<meta property="og:description" content="로켓직구 18종 · 아마존 · K-뷰티 제휴 — 한 페이지 허브. 대가성 고지 표시.">
<meta property="og:url" content="{DEALS_HUB}">
<style>
  :root {{
    --ink:#12151c; --ink-2:#4a5160; --ink-3:#6d7482; --line:#e4e7ec; --bg:#f7f8fa;
    --card:#ffffff; --accent:#e8442e; --accent-ink:#fff; --ok:#0f7b4f; --warn:#8a5a00;
    --radius:16px; --shadow:0 1px 2px rgba(16,24,40,.05), 0 8px 24px -12px rgba(16,24,40,.12);
  }}
  * {{ box-sizing:border-box; }}
  html {{ -webkit-text-size-adjust:100%; }}
  body {{
    margin:0; background:var(--bg); color:var(--ink);
    font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic","Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
    line-height:1.55; font-size:16px;
  }}
  .wrap {{ max-width:960px; margin:0 auto; padding:0 16px; }}
  a {{ color:inherit; }}

  header.top {{ background:linear-gradient(180deg,#fff 0%,#fff 70%,var(--bg) 100%); border-bottom:1px solid var(--line); padding:28px 0 0; }}
  .eyebrow {{ margin:0 0 6px; font-size:12px; letter-spacing:.14em; text-transform:uppercase; color:var(--ink-3); font-weight:700; }}
  h1 {{ margin:0 0 10px; font-size:clamp(23px,5.2vw,34px); line-height:1.25; letter-spacing:-.02em; }}
  h1 span {{ display:block; font-size:13px; letter-spacing:.04em; color:var(--ink-3); font-weight:600; margin-top:6px; text-transform:uppercase; }}
  .lede {{ margin:0 0 4px; color:var(--ink-2); font-size:15px; }}
  .lede.en {{ font-size:14px; color:var(--ink-3); margin:0 0 18px; }}
  html[data-lang]:not([data-lang="ko"]) p.lede.en {{ display:none; }}

  .disclosure {{ border:1px solid var(--line); background:#fff; border-radius:12px; padding:12px 14px; margin:0 0 18px; font-size:13px; color:var(--ink-2); }}
  .disclosure p {{ margin:0; }}
  .disclosure p + p {{ margin-top:6px; }}
  .disclosure strong {{ color:var(--ink); }}

  .tabs {{ display:flex; gap:8px; padding:0 0 16px; flex-wrap:wrap; }}
  .tab {{
    appearance:none; border:1px solid var(--line); background:#fff; color:var(--ink);
    border-radius:999px; padding:10px 16px; font-size:14px; font-weight:700; cursor:pointer;
    font-family:inherit;
  }}
  .tab[aria-selected="true"] {{ background:var(--ink); color:#fff; border-color:var(--ink); }}
  .tab:focus-visible {{ outline:3px solid #9db8ff; outline-offset:2px; }}
  .pick {{ font-size:12px; font-weight:700; color:var(--ok); margin:0 0 14px; }}
  .pick[hidden] {{ display:none; }}

  main {{ padding:22px 0 40px; }}
  .panel[hidden] {{ display:none; }}

  .lead-cta {{
    display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap;
    background:#fff; border:1px solid var(--line); border-radius:var(--radius); padding:16px 18px;
    box-shadow:var(--shadow); margin:0 0 22px;
  }}
  .lead-cta h3 {{ margin:0 0 4px; font-size:16px; }}
  .lead-cta p {{ margin:0; font-size:13px; color:var(--ink-3); }}
  .btn-line {{ display:inline-flex; align-items:center; gap:8px; background:var(--ink); color:#fff; text-decoration:none; font-weight:800; font-size:14px; padding:11px 16px; border-radius:999px; }}
  .btn-line:hover {{ opacity:.9; }}

  .group {{ margin:0 0 26px; }}
  .group h3 {{ margin:0 0 10px; font-size:15px; letter-spacing:.01em; }}
  .count {{ color:var(--ink-3); font-weight:600; font-size:12px; margin-left:4px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(215px,1fr)); gap:12px; }}

  .card {{
    background:var(--card); border:1px solid var(--line); border-radius:var(--radius);
    padding:14px; display:flex; flex-direction:column; box-shadow:var(--shadow);
  }}
  .card-top {{ display:flex; align-items:center; gap:8px; margin-bottom:8px; flex-wrap:wrap; }}
  .chip {{ font-size:11px; font-weight:800; letter-spacing:.02em; background:#f1f3f6; color:var(--ink-2); border-radius:999px; padding:3px 9px; }}
  .origin {{ font-size:11px; color:var(--ink-3); font-weight:600; }}
  .badge {{ margin-left:auto; font-size:11px; font-weight:800; color:var(--warn); background:#fff6e0; border-radius:999px; padding:3px 9px; }}
  .card h4 {{ margin:0 0 8px; font-size:14.5px; line-height:1.4; letter-spacing:-.01em; }}
  .price {{ margin:0 0 8px; font-size:13px; color:var(--ink-2); }}
  .price strong {{ font-size:17px; color:var(--ink); letter-spacing:-.01em; }}
  .price span {{ color:var(--ink-3); white-space:nowrap; }}
  .hint {{ margin:0 0 10px; font-size:12.5px; color:var(--ink-3); }}
  .note {{ margin:0 0 10px; font-size:12px; color:var(--ink-3); border-left:2px solid var(--line); padding-left:8px; }}
  .cta {{
    margin-top:auto; display:flex; align-items:center; justify-content:center; gap:6px;
    background:var(--accent); color:var(--accent-ink); text-decoration:none; font-weight:800;
    font-size:14px; padding:11px 12px; border-radius:12px; border:0; font-family:inherit;
  }}
  .cta:hover {{ filter:brightness(.95); }}
  .cta.disabled {{ background:#eceff3; color:var(--ink-3); cursor:not-allowed; }}
  .fine {{ margin:8px 0 0; font-size:11px; color:var(--ink-3); line-height:1.4; }}
  .card.pending {{ border-style:dashed; }}

  .rules {{ background:#fff; border:1px solid var(--line); border-radius:var(--radius); padding:16px 18px; margin:8px 0 0; }}
  .rules h3 {{ margin:0 0 10px; font-size:15px; }}
  .rules ul {{ margin:0; padding-left:18px; font-size:13px; color:var(--ink-2); }}
  .rules li + li {{ margin-top:6px; }}

  footer {{ border-top:1px solid var(--line); background:#fff; padding:22px 0 40px; }}
  footer .disclosure {{ margin:0 0 14px; }}
  .meta {{ font-size:12px; color:var(--ink-3); margin:0; }}
  .en-block {{ font-size:12.5px; color:var(--ink-2); margin:12px 0 0; }}
</style>
</head>
<body data-nh-page="deals" data-ko-title="오늘 볼 만한 직구·K-뷰티 — MoneyArchiveLab Deals">

<header class="top">
  <div class="wrap">
    <p class="eyebrow" data-i18n="deals_eyebrow">MoneyArchiveLab · Deals Hub</p>
    <h1><b data-i18n="deals_h1">오늘 볼 만한 직구·K-뷰티</b><span data-i18n="deals_h1_sub">Today's pick — KR·Global</span></h1>
    <p class="lede" data-i18n="deals_lede">한국에서 접속하시면 로켓직구 {kr_count}종을, 해외에서 접속하시면 아마존·K-뷰티를 먼저 보여 드립니다. 브라우저 언어·시간대로 순서만 바꾸고, 어떤 링크도 자동으로 열리지 않습니다 — 버튼을 직접 누를 때만 이동합니다.</p>
    <p class="lede en" data-nh-en-only="1">We only reorder the sections based on your browser language and time zone. No link opens by itself — you choose the button.</p>

    <div class="disclosure" role="note" aria-label="대가성 고지">
      <p data-i18n="deals_disc1"><strong>대가성 고지</strong> — {COUPANG_DISCLOSURE}</p>
      <p data-i18n="deals_disc2">{AMAZON_DISCLOSURE}</p>
      <p data-i18n="deals_disc3">이 페이지의 링크는 각 판매처의 제휴 프로그램을 통해 제공되며, 구매가 이루어지면 일정 수수료를 받습니다. 상품 가격·재고·배송은 판매처 화면이 기준입니다.</p>
    </div>

    <div class="tabs" role="tablist" aria-label="지역 선택">
      <button class="tab" id="tab-kr" type="button" role="tab" aria-controls="panel-kr" aria-selected="true" data-i18n="deals_tab_kr">🇰🇷 한국 · 로켓직구 {kr_count}종</button>
      <button class="tab" id="tab-global" type="button" role="tab" aria-controls="panel-global" aria-selected="false" data-i18n="deals_tab_global">🌍 Global · Amazon &amp; K-beauty</button>
    </div>
    <p class="pick" id="pickNote" hidden></p>
  </div>
</header>

<main class="wrap">

  <!-- ── 국내 ───────────────────────────────────────────────────────────── -->
  <div class="panel" id="panel-kr" role="tabpanel" aria-labelledby="tab-kr">
    <div class="lead-cta">
      <div>
        <h3 data-i18n="deals_leadcta_title">전체 상품은 리틀리 한 곳에</h3>
        <p data-i18n="deals_leadcta_p">인스타·틱톡 프로필에서 연결되는 링크 페이지입니다.</p>
      </div>
      <a class="btn-line" href="{LITTLY}" target="_blank" rel="sponsored noopener noreferrer">litt.ly/moneyarchivelab <span aria-hidden="true">↗</span></a>
    </div>
{_kr_groups(prods)}
    <p class="fine" data-i18n="deals_fine" data-vars='{{"date":"{PRICE_DATE}"}}'>카드마다 적힌 기준일의 쿠팡 화면 표기이며, 지금은 다를 수 있습니다. 배송·반품 조건도 상품 페이지 표기를 따릅니다. 링크는 쿠팡파트너스 단축 링크입니다.</p>
  </div>

  <!-- ── 해외 ───────────────────────────────────────────────────────────── -->
  <div class="panel" id="panel-global" role="tabpanel" aria-labelledby="tab-global" hidden>
    <div class="grid">
      <article class="card">
        <div class="card-top"><span class="chip">미국 아마존</span><span class="origin">Amazon Associates</span></div>
        <h4>Amazon — 일상용품·생활잡화 전체 보기</h4>
        <p class="hint">아마존 정책상 이 페이지에는 가격·재고를 표시하지 않습니다. 결제·배송은 아마존에서 진행됩니다.</p>
        <a class="cta" href="{AMAZON_URL}" target="_blank" rel="sponsored noopener noreferrer">아마존에서 보기 <span aria-hidden="true">↗</span></a>
        <p class="fine">{AMAZON_DISCLOSURE}</p>
      </article>
{_pending("Jolse — K-뷰티", "Jolse", "제휴 심사 중(신청 후 7일 내 결과). 승인되면 추적 링크와 고객 할인 코드가 이 자리에 연결됩니다.")}
{_pending("StyleKorean — K-뷰티", "StyleKorean", "제휴 신청 완료(결과 14일 내). 승인 전에는 링크를 쓰지 않습니다.")}
{_pending("YesStyle — K-뷰티·패션", "YesStyle", "Webgains 퍼블리셔 심사 중(5영업일 내). 승인 후 YesStyle 프로그램을 신청합니다.")}
    </div>

    <div class="rules">
      <h3>해외 제휴 — 지금 상태</h3>
      <ul>
        <li><strong>Amazon Associates</strong> — 계정 개설 완료(Store ID <code>{AMAZON_TAG}</code>). 세금정보·2단계 인증·지급수단 설정이 끝나야 수익금이 지급됩니다.</li>
        <li><strong>Jolse</strong> — 자체 파트너 포털로 0원 가입·전자서명 완료. 고객 할인 코드는 <code>{JOLSE_CODE}</code>로 배정됐고, 심사 승인 뒤 링크가 열립니다.</li>
        <li><strong>StyleKorean · YesStyle · OLIVE YOUNG Global · Rakuten · Impact.com</strong> — 심사 대기. 승인 전 링크 사용은 하지 않습니다.</li>
      </ul>
    </div>
  </div>

  <div class="rules">
    <h3>이 페이지의 운영 기준</h3>
    <ul>
      <li><strong>자동 이동 없음</strong> — 언어·시간대는 섹션 순서만 정합니다. 제휴 링크는 방문자가 버튼을 눌러야 열립니다(Amazon Associates 운영협약·쿠팡파트너스 정책).</li>
      <li><strong>가격 기준일</strong> — 카드마다 적힌 기준일(2026-12-11 · 2026-12-14)의 화면 표기입니다. 표시가·할인율은 수시로 바뀌며, 판매처 화면의 최종 금액이 우선입니다.</li>
      <li><strong>아마존 가격 미표기</strong> — 아마존 상품의 가격·재고는 이 페이지에 적지 않습니다(정책상 실시간 표시만 허용).</li>
      <li><strong>대가성 고지</strong> — 상단과 하단에 한/영 문구를 그대로 표시합니다.</li>
      <li><strong>판매처 지면 등록</strong> — 쿠팡파트너스·아마존 어소시에이트 계정의 채널/지면 목록에 이 페이지 주소를 등록한 뒤 홍보에 사용합니다.</li>
      <li><strong>건강 관련</strong> — 영양제는 단가·섭취량 표기만 다루고, 효과나 복용 권유로 읽힐 표현은 쓰지 않습니다.</li>
    </ul>
  </div>
</main>

<footer>
  <div class="wrap">
    <div class="disclosure" role="note" aria-label="대가성 고지(하단)">
      <p><strong>대가성 고지</strong> — {COUPANG_DISCLOSURE}</p>
      <p>{AMAZON_DISCLOSURE}</p>
    </div>
    <p class="meta">MoneyArchiveLab · Deals Hub · 마지막 갱신 {UPDATED} · 가격 기준 {PRICE_DATE}</p>
    <p class="meta"><a href="{DEALS_HUB}">{DEALS_HUB}</a></p>
    <p class="en-block">Some links on this page are affiliate links. If you buy through them we may earn a commission at no extra cost to you. Prices and availability belong to the merchant and can change. This page never redirects you automatically.</p>
  </div>
</footer>

<noscript>
  <div class="wrap"><p class="fine">자바스크립트가 꺼져 있어 한국 섹션을 먼저 보여 드립니다. 위 버튼으로 해외 섹션을 열 수 있습니다.</p></div>
</noscript>

<script>
/* 지역 추천 — 순서만 바꾼다. 어떤 링크도 자동으로 열지 않는다(자동 리디렉션 금지).
   Amazon Associates 운영협약(제2조(e))과 쿠팡파트너스 정책: 방문자의 직접 클릭만 유효. */
(function () {{
  var KR = "kr", GL = "global";
  var tabs = {{ kr: document.getElementById("tab-kr"), global: document.getElementById("tab-global") }};
  var panels = {{ kr: document.getElementById("panel-kr"), global: document.getElementById("panel-global") }};
  var note = document.getElementById("pickNote");

  function show(which, opts) {{
    Object.keys(tabs).forEach(function (k) {{
      var on = k === which;
      tabs[k].setAttribute("aria-selected", on ? "true" : "false");
      tabs[k].tabIndex = on ? 0 : -1;
      panels[k].hidden = !on;
    }});
    if (opts && opts.announce && note) {{
      note.hidden = false;
      note.textContent = which === KR
        ? "한국 기준으로 로켓직구 섹션을 먼저 보여 드립니다."
        : "Global 기준으로 해외 섹션을 먼저 보여 드립니다.";
    }}
  }}

  function detect() {{
    var q = new URLSearchParams(location.search).get("region");
    if (q === KR || q === GL) return {{ pick: q, why: "link" }};
    var lang = (navigator.languages && navigator.languages[0]) || navigator.language || "";
    var tz = "";
    try {{ tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; }} catch (e) {{}}
    var isKr = /^ko(-|$)/i.test(lang) || tz === "Asia/Seoul";
    return {{ pick: isKr ? KR : GL, why: "auto" }};
  }}

  var d = detect();
  show(d.pick, {{ announce: d.why === "auto" }});

  tabs.kr.addEventListener("click", function () {{ show(KR, {{ announce: true }}); }});
  tabs.global.addEventListener("click", function () {{ show(GL, {{ announce: true }}); }});
  Array.prototype.forEach.call(document.querySelectorAll('[role="tab"]'), function (el) {{
    el.addEventListener("keydown", function (e) {{
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      e.preventDefault();
      var next = el === tabs.kr ? tabs.global : tabs.kr;
      next.focus();
      next.click();
    }});
  }});
}})();
</script>
</body>
</html>
"""


def _with_seo(page: str) -> str:
    """글로벌 머리말(OG·Twitter·JSON-LD·keywords) + 다국어 머리말(hreflang 7개 언어)을 박는다.

    2026-12-14: 다국어 자동 전환(i18n-global.js)을 붙이면서 hreflang·og:locale 을
    7개 언어로 넓히고, 예전 한국어 안내 배너(langNotice)는 언어 선택 드롭다운이 대신하므로 뺀다.
    """
    import seo_global as SEO
    import i18n_global as I18N
    seo = SEO.head_block(
        title="오늘 볼 만한 직구·K-뷰티 — MoneyArchiveLab Deals",
        desc=("로켓직구 18종과 해외 K-뷰티·아마존 제휴 링크를 한 페이지에 모았습니다. "
              "브라우저 언어·시간대로 순서만 바뀌고 링크는 직접 눌러야 열립니다. 대가성 고지 표시."),
        canonical=DEALS_HUB, kind="deals", kw="직구, K-뷰티, 아마존, 쿠팡 제휴, 해외 직구, deals",
        tags=["deals"], en_url=SEO.EN_HUB, published=UPDATED + "T09:00:00+09:00",
        breadcrumbs=[("홈", "https://wewinjps.github.io/nighthawk-command/"),
                     ("상품 허브", DEALS_HUB)])
    old = re.search(r'<meta property="og:type"[^>]*>.*?<meta property="og:url"[^>]*>', page, re.S)
    if old:
        page = page[:old.start()] + seo + page[old.end():]
    else:
        page = page.replace("<style>", seo + "<style>", 1)
    page = page.replace("<meta name=\"robots\" content=\"index,follow\">",
                        "<meta name=\"robots\" content=\"index,follow,max-image-preview:large\">", 1)

    # seo_global 이 넣은 2개 언어 머리말은 7개 언어 머리말로 교체한다(중복 금지).
    page = re.sub(r'<link rel="alternate" hreflang="[^"]+" href="[^"]*">\s*', "", page)
    page = re.sub(r'<meta property="og:locale[^"]*" content="[^"]*">\s*', "", page)

    head_extra = "\n".join([
        I18N.hreflang_links(DEALS_HUB),
        I18N.og_locales("ko"),
        '<script src="data/i18n-strings.js" defer></script>',
        '<script src="data/i18n-catalog.js" defer></script>',
        '<script src="i18n-global.js" defer></script>',
    ])
    return page.replace("</head>", head_extra + "\n</head>", 1)


def main() -> None:
    page = _with_seo(build())
    if "--check" in sys.argv:
        try:
            cur = open(OUT, encoding="utf-8").read()
        except FileNotFoundError:
            print("deals.html 없음")
            raise SystemExit(1)
        if cur != page:
            print("deals.html 이 최신이 아닙니다 — python3 scripts/build_deals.py")
            raise SystemExit(1)
        print("deals.html 최신 확인")
        return
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(page)
    print("wrote", OUT, len(page), "bytes")


if __name__ == "__main__":
    main()
