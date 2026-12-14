/* 🏭 공장 엔진 현황 — AI 무료 엔진 + 무인 발행 엔진 + 회차 트랙을 한 화면에 (2026-12-12 #31899·#31910)
   원본: data/engines-status.json (scripts/factory_engines.py 가 회차마다 갱신)
   원칙: 키는 화면에 절대 쓰지 않는다(환경변수/Secrets 에만). 중국계 모델 0건. 전부 0원. */
(function () {
  "use strict";
  var $ = function (s) { return document.querySelector(s); };
  var SRC = "data/engines-status.json";

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function badge(state) {
    var on = /가동|연결됨|즉시/.test(state || "");
    return '<span class="eng-badge' + (on ? " on" : "") + '">' + esc(state || "—") + "</span>";
  }
  function ms(v) { return v ? Math.round(v) + "ms" : "—"; }

  function render(d) {
    var box = $("#factoryPanel");
    if (!box) return;
    if (!d || !d.engines_total) {
      box.innerHTML = '<p class="hint">엔진 상태 파일을 아직 읽지 못했습니다. 회차가 한 번 돌면 <b>data/engines-status.json</b> 이 생성됩니다.</p>';
      return;
    }
    var ai = d.ai || {}, pub = d.publish || {};
    var rt = ai.routing || {};
    var ranked = (ai.engines || []).slice().sort(function (a, b) {
      var ra = a.rank || 999, rb = b.rank || 999;
      return ra - rb;
    });
    function ago(iso) {
      if (!iso) return "—";
      var t = Date.parse(iso);
      if (isNaN(t)) return esc(String(iso).replace("T", " ").slice(5, 16));
      var d = Math.max(0, (Date.now() - t) / 1000);
      if (d < 60) return Math.round(d) + "초 전";
      if (d < 3600) return Math.round(d / 60) + "분 전";
      if (d < 86400) return Math.round(d / 3600) + "시간 전";
      return Math.round(d / 86400) + "일 전";
    }
    function rate(v) { var n = Math.round((Number(v) || 0) * 100); return n + "%"; }
    var aiRows = ranked.map(function (e) {
      var okN = Number(e.ok || 0), failN = Number(e.fail || 0);
      var rt2 = (okN + failN) ? rate(okN / (okN + failN)) : (e.probe_ok ? "100%" : "—");
      return "<tr><td><b>" + esc(e.provider) + "</b><br><small>" + esc(e.region) + "</small></td>" +
        "<td>" + (e.rank ? "<b class=\"rk\">" + esc(e.rank) + "</b> " : "") + esc(e.label) +
        "<br><small>" + esc(e.model) + "</small></td>" +
        "<td><small class=\"eng-who\">" + esc(e.badge || ("[" + (e.actor || "새벽") + "] 두뇌")) + "</small><br>" +
        badge(e.state) + (e.probe_ok ? ' <span class="eng-badge on">검증</span>' : "") + "</td>" +
        "<td class=\"num\">" + esc(ms(e.avg_ms)) + "</td>" +
        "<td class=\"num\">" + esc(rt2) + "</td>" +
        "<td class=\"num\">" + esc(okN) + "/" + esc(failN) + "</td>" +
        "<td><small>" + esc(ago(e.last_ok_at)) + "</small></td></tr>";
    }).join("");
    var pubRows = ((pub.adapters) || []).map(function (a) {
      return "<tr><td><b>" + esc(a.label) + "</b><br><small>" + esc(a.kind) + " · " + esc(a.cost) + "</small></td>" +
        "<td>" + badge(a.state) + "</td>" +
        "<td><small>" + esc(a.how) + (a.requires && a.requires.length ? " <br><b>키:</b> " + esc(a.requires.join(", ")) : "") + "</small></td></tr>";
    }).join("");
    var rules = (d.rules || []).map(function (r) { return '<span class="eng-chip">' + esc(r) + "</span>"; }).join("");
    var fastest = rt.fastest || null;
    var sc = d.supercompute || {};
    var scLast = sc.last || {};
    var t50 = d.top50 || {};
    var t50Themes = (t50.themes || []).map(function (t) { return esc(t.ko) + "(" + esc(t.count) + ")"; }).join(" · ");
    var t50Top = (t50.top10 || []).slice(0, 5).map(function (x) {
      return "<li>" + esc(x.rank) + ". " + esc(String(x.title || "").slice(0, 54)) + " <small>" + esc(x.source || "") + "</small></li>";
    }).join("");
    box.innerHTML =
      '<div class="eng-top">' +
        '<div class="eng-kpi"><b>' + esc(d.engines_total) + "</b><small>총 엔진</small></div>" +
        '<div class="eng-kpi"><b>' + esc(ai.ready || 0) + "/" + esc(ai.count || 0) + "</b><small>AI 엔진 가동/연결</small></div>" +
        '<div class="eng-kpi"><b>' + esc(pub.count || 0) + "</b><small>발행 엔진</small></div>" +
        '<div class="eng-kpi"><b>' + esc(rt.healthy || ai.ready || 0) + "</b><small>건강 엔진</small></div>" +
        '<div class="eng-kpi"><b>' + esc(rate(rt.avg_success_rate || 0)) + "</b><small>평균 성공률</small></div>" +
        '<div class="eng-kpi"><b>' + (fastest ? esc(ms(fastest.ms)) : "—") + "</b><small>가장 빠른 엔진</small></div>" +
        '<div class="eng-kpi"><b>' + esc((((d.attribution || {}).missing) === 0 ? "0" : (((d.attribution || {}).missing) ?? "—"))) + "</b><small>배지 미표기</small></div>" +
        '<div class="eng-kpi"><b>' + esc(sc.heavy_brains || 0) + "</b><small>🧠 슈퍼컴 두뇌</small></div>" +
        '<div class="eng-kpi"><b>' + esc(t50.count || 0) + "</b><small>🌍 TOP50 주제</small></div>" +
      "</div>" +
      '<div class="eng-livebar">🏷 <b>누가 했는지</b> — ' +
        esc(((((d.attribution || {}).actors) || ["피클", "믿음", "새벽"]).join(" · "))) +
        " · 단계 " + esc(((((d.attribution || {}).stages) || ["두뇌", "필터", "발행"]).join(" → "))) +
        " · 미표기 " + esc(String((((d.attribution || {}).missing) ?? "—"))) + "건" +
      "</div>" +
      '<div class="eng-rules">' + rules + "</div>" +
      '<div class="eng-livebar">🟢 <b>실시간</b> · 15초마다 자동 갱신 · 동적 라우팅 <b>' + esc(rt.mode || "dynamic-speed-quality") + "</b>" +
        (rt.cooling && rt.cooling.length ? " · 쿨다운 " + esc(rt.cooling.length) + "개" : "") +
        " · 마지막 반영 " + esc((d.updated_at || "").replace("T", " ").slice(11, 19)) + "</div>" +
      '<div class="eng-livebar">🧠 <b>슈퍼컴 앙상블</b> ' + esc(sc.mode || "MoA Fusion") + " · 두뇌 " + esc(sc.heavy_brains || 0) + "개 · 제공사 " + esc((sc.providers || []).join(" · ") || "—") +
        " · 최근 회차: " + (scLast.ok ? "✅ 합성 " + esc(scLast.verify_score == null ? "—" : scLast.verify_score + "점") : (scLast.at ? "⏳ 보류" : "기록 없음")) +
        (scLast.ms ? " · " + esc(Math.round(scLast.ms / 1000)) + "초" : "") +
        "<br>단계: " + esc((sc.stages || []).join(" → ") || "다중 두뇌 → 융합 → 독립 검증") +
        " · 기획·공모전·고퀄 글·복잡한 문제는 자동으로 이 경로를 씁니다.</div>" +
      '<div class="eng-livebar">🌍 <b>글로벌 TOP50</b> ' + (t50.updated_at ? esc(String(t50.updated_at).replace("T", " ").slice(5, 16)) + " 수집 · " : "") +
        esc(t50Themes || "수집 전") + (t50.stale ? " · <b>이전 수집본 사용 중</b>" : "") +
        '<ul class="eng-top50" style="margin:6px 0 0 16px;padding:0">' + t50Top + "</ul>" +
        "<small>모든 상업용 콘텐츠·상품 주제는 이 목록 안에서만 고릅니다. 개인 생활 정보는 상업화하지 않습니다.</small></div>" +
      '<h5 class="eng-h">🤖 무료 AI 엔진 — 성공률·지연으로 매 회차 순위를 다시 매깁니다(속전속결)</h5>' +
      '<div class="eng-table-wrap"><table class="eng-table"><thead><tr><th>제공사</th><th>모델(순위)</th><th>실행 주체 · 상태</th><th>평균 응답</th><th>성공률</th><th>성공/실패</th><th>최근 성공</th></tr></thead><tbody>' +
      (aiRows || '<tr><td colspan="7" class="hint">엔진 목록 없음</td></tr>') + "</tbody></table></div>" +
      '<p class="hint">동적 순서: ' + esc((ai.order || []).slice(0, 6).join(" → ") || "—") +
        " · 429·지연·빈약한 출력이면 <b>기다리지 않고(0ms) 즉시 다음 엔진</b>으로 넘어갑니다. 품질 게이트 미달 결과는 버립니다." +
        " · 5분 넘게 연속 실패한 엔진은 쿨다운으로 뒤로 빠집니다.</p>" +
      '<h5 class="eng-h">🚀 무인 발행 엔진</h5>' +
      '<div class="eng-table-wrap"><table class="eng-table"><thead><tr><th>엔진</th><th>상태</th><th>연결 방법</th></tr></thead><tbody>' +
      (pubRows || '<tr><td colspan="3" class="hint">어댑터 없음</td></tr>') + "</tbody></table></div>" +
      '<p class="hint"><b>즉시 가동(키 불필요)</b> — GitHub Pages 라이브 발행 · RSS/Atom/JSON Feed · SEO 비교 페이지 · 무료 웹툴.<br>' +
        "<b>키 1회 연결</b> — Blogger · YouTube · DEV.to · Hashnode · Cloudflare Pages. 키는 GitHub Secrets 에만 넣습니다(화면·저장소에 쓰지 않음).</p>" +
      '<div class="eng-links">' +
        '<a class="btn-mini" href="feed.xml" target="_blank" rel="noopener noreferrer">RSS ↗</a>' +
        '<a class="btn-mini" href="atom.xml" target="_blank" rel="noopener noreferrer">Atom ↗</a>' +
        '<a class="btn-mini" href="feed.json" target="_blank" rel="noopener noreferrer">JSON Feed ↗</a>' +
        '<a class="btn-mini" href="sitemap.xml" target="_blank" rel="noopener noreferrer">sitemap ↗</a>' +
        '<a class="btn-mini accent" href="deals/index.html" target="_blank" rel="noopener noreferrer">SEO 비교 페이지 ↗</a>' +
        '<a class="btn-mini" href="live-tools/index.html" target="_blank" rel="noopener noreferrer">무료 웹툴 ↗</a>' +
      "</div>" +
      '<p class="hint eng-stamp">갱신 ' + esc((d.updated_at || "").replace("T", " ").slice(0, 16)) + " · 원본 data/engines-status.json</p>";
  }

  /* 🌐 검색엔진 색인 · 1클릭 구매 전환 패널 (2026-12-14 대표 지시)
     원본: data/seo-status.json (scripts/seo_commerce.py) + data/seo-engines.json (등록 상태) */
  function renderSeo(d) {
    var box = $("#seoPanel");
    if (!box) return;
    var s = d || {};
    var eng = s.engines || {};
    if (!s.updated_at) {
      box.innerHTML = '<p class="hint">색인 상태 파일이 아직 없습니다. 나이트호크 회차가 한 번 돌면 <b>data/seo-status.json</b> 이 생성됩니다.</p>';
      return;
    }
    function row(label, val, on) {
      return "<tr><td><b>" + esc(label) + "</b></td><td>" + (on ? '<span class="eng-badge on">' : '<span class="eng-badge">') + esc(val || "—") + "</span></td></tr>";
    }
    var g = eng.google_search_console || {}, b = eng.bing_webmaster || {}, n = eng.naver_searchadvisor || {}, ix = eng.indexnow || {};
    var ixr = s.indexnow || {};
    var links = s.links || {};
    box.innerHTML =
      '<div class="eng-top">' +
        '<div class="eng-kpi"><b>' + esc(s.product_pages || 0) + "</b><small>구매 페이지</small></div>" +
        '<div class="eng-kpi"><b>' + esc(s.offers_total || 0) + "</b><small>구매 링크(Offer)</small></div>" +
        '<div class="eng-kpi"><b>' + esc(s.pages_with_cta != null ? s.pages_with_cta : (s.pages_injected || 0)) + "</b><small>광고·CTA 적용 페이지</small></div>" +
        '<div class="eng-kpi"><b>' + esc(s.sitemap_urls || 0) + "</b><small>sitemap URL</small></div>" +
        '<div class="eng-kpi"><b>' + esc(links.dead == null ? "—" : links.dead) + "</b><small>죽은 링크</small></div>" +
        '<div class="eng-kpi"><b>' + (ixr.ok ? "✅" : (ixr.at ? "⚠" : "—")) + "</b><small>IndexNow 핑</small></div>" +
      "</div>" +
      '<div class="eng-table-wrap"><table class="eng-table"><thead><tr><th>검색엔진</th><th>상태</th></tr></thead><tbody>' +
        row("Google Search Console", g.state + (g.verified_at ? " · " + g.verified_at : ""), /등록 완료|확인됨|소유권 확인/.test(g.state || "")) +
        row("Bing Webmaster", b.state + (b.verified_at ? " · " + b.verified_at : ""), /등록 완료|가져오기 완료/.test(b.state || "")) +
        row("네이버 서치어드바이저", n.state + (n.verified_at ? " · " + n.verified_at : ""), /등록 완료|소유권 확인/.test(n.state || "")) +
        row("IndexNow", (ixr.ok ? "HTTP " + ixr.status + " · " + (ixr.urls || 0) + "개 URL" : (ixr.error || ix.state || "대기")), !!ixr.ok) +
      "</tbody></table></div>" +
      '<div class="eng-links">' +
        '<a class="btn-mini accent" href="shop.html" target="_blank" rel="noopener noreferrer">구매 페이지 전체 ↗</a>' +
        '<a class="btn-mini" href="sitemap.xml" target="_blank" rel="noopener noreferrer">sitemap ↗</a>' +
        '<a class="btn-mini" href="robots.txt" target="_blank" rel="noopener noreferrer">robots.txt ↗</a>' +
        '<a class="btn-mini" href="e6be7b9fe86bc6ad5ef4c73dd44f424f.txt" target="_blank" rel="noopener noreferrer">IndexNow 키 ↗</a>' +
      "</div>" +
      '<p class="hint eng-stamp">색인 엔진 갱신 ' + esc((s.updated_at || "").replace("T", " ").slice(0, 16)) +
        " · 원본 data/seo-status.json · 등록 상태 data/seo-engines.json</p>";
  }

  function loadSeo() {
    // data/seo-status.js 는 seo_commerce.py 가 JSON 사본으로 만들어 두는 파일이다.
    // (fetch 가 막히는 환경·서비스워커 캐시에서도 <script> 는 그대로 읽힌다)
    if (window.NH_SEO_STATUS) { renderSeo(window.NH_SEO_STATUS); return; }
    var s = document.createElement("script");
    s.src = "data/seo-status.js?t=" + Date.now();
    s.onload = function () { renderSeo(window.NH_SEO_STATUS || null); };
    s.onerror = function () { renderSeo(null); };
    document.head.appendChild(s);
  }

  function load() {
    fetch(SRC + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(render)
      .catch(function () { render(null); });
  }

  window.NH_ENGINES = { reload: load, reloadSeo: loadSeo };
  loadSeo();
  setInterval(loadSeo, 60000);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
  else load();
  // 실시간 관제 — 15초마다 상태 파일을 다시 읽는다(회차 실행 중에도 진행이 바로 보인다).
  setInterval(function () { if (!document.hidden) load(); }, 15000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) load(); });
})();
