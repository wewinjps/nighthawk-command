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
    var aiRows = (ai.engines || []).map(function (e) {
      return "<tr><td><b>" + esc(e.provider) + "</b><br><small>" + esc(e.region) + "</small></td>" +
        "<td>" + esc(e.label) + "<br><small>" + esc(e.model) + "</small></td>" +
        "<td>" + badge(e.state) + "</td><td class=\"num\">" + esc(ms(e.avg_ms)) + "</td>" +
        "<td class=\"num\">" + esc(e.ok) + "/" + esc(e.fail) + "</td></tr>";
    }).join("");
    var pubRows = ((pub.adapters) || []).map(function (a) {
      return "<tr><td><b>" + esc(a.label) + "</b><br><small>" + esc(a.kind) + " · " + esc(a.cost) + "</small></td>" +
        "<td>" + badge(a.state) + "</td>" +
        "<td><small>" + esc(a.how) + (a.requires && a.requires.length ? " <br><b>키:</b> " + esc(a.requires.join(", ")) : "") + "</small></td></tr>";
    }).join("");
    var rules = (d.rules || []).map(function (r) { return '<span class="eng-chip">' + esc(r) + "</span>"; }).join("");
    box.innerHTML =
      '<div class="eng-top">' +
        '<div class="eng-kpi"><b>' + esc(d.engines_total) + "</b><small>총 엔진</small></div>" +
        '<div class="eng-kpi"><b>' + esc(ai.ready || 0) + "/" + esc(ai.count || 0) + "</b><small>AI 엔진 가동/연결</small></div>" +
        '<div class="eng-kpi"><b>' + esc(pub.count || 0) + "</b><small>발행 엔진</small></div>" +
        '<div class="eng-kpi"><b>8</b><small>Actions 트랙</small></div>' +
        '<div class="eng-kpi"><b>3</b><small>피드(RSS·Atom·JSON)</small></div>' +
      "</div>" +
      '<div class="eng-rules">' + rules + "</div>" +
      '<h5 class="eng-h">🤖 무료 AI 엔진 — 속도·실패율 순서로 자동 전환(속전속결)</h5>' +
      '<div class="eng-table-wrap"><table class="eng-table"><thead><tr><th>제공사</th><th>모델</th><th>상태</th><th>평균 응답</th><th>성공/실패</th></tr></thead><tbody>' +
      (aiRows || '<tr><td colspan="5" class="hint">엔진 목록 없음</td></tr>') + "</tbody></table></div>" +
      '<p class="hint">순서: ' + esc((ai.order || []).slice(0, 6).join(" → ") || "—") +
        " · 429·지연·빈약한 출력이면 <b>기다리지 않고 즉시 다음 엔진</b>으로 넘어갑니다. 품질 게이트 미달 결과는 버립니다.</p>" +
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

  function load() {
    fetch(SRC + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(render)
      .catch(function () { render(null); });
  }

  window.NH_ENGINES = { reload: load };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
  else load();
  setInterval(load, 120000);
})();
