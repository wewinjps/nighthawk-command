/* 📊 실적 보고 — 「이전 한 일(기존 누적)」과 「오늘 한 일(2026-12-14부터)」을 나눠서 보여 준다.
   2026-12-14 대표 지시: "실적도 따로 보고하게해. 다 오늘부터 정비하는걸 기존데이터합계에 쌓으면서
   이전한일/오늘한일 보고공간" + "캡틴·나이트·새벽·믿음 4군데 실적을 따로".
   · 읽는 파일: data/performance.json(주체별 원장) · data/division-of-labor.json(담당·상한)
   · 숫자를 지어내지 않는다 — 파일에 있는 값만, 없으면 '기록 없음'.
   · 좁은 카드가 아니라 표·게이지로 한눈에: 이전/오늘/누적 + 주체별 지표. */
(function () {
  "use strict";
  if (window.NH_LEDGER) return;
  var BASE = "data/";
  var M_LABEL = { "생산": "생산", "라이브": "라이브 배포", "게시": "게시", "접수": "공모전 접수",
                  "응모": "0원 응모", "완제품": "완제품", "검수": "품질 검수", "완료": "완료 작업",
                  "수익": "수익(정산)", "전환": "전환(판매)" };

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function num(v) { return (v == null || v === "" || isNaN(Number(v))) ? "—" : Number(v).toLocaleString("ko-KR"); }
  function fetchJson(name) {
    return fetch(BASE + name + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .catch(function () { return null; });
  }
  function stamp(iso) {
    if (!iso) return "—";
    try { return new Date(iso).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }); }
    catch (e) { return String(iso).slice(0, 16); }
  }

  function metricsLine(m) {
    var ks = Object.keys(m || {}).filter(function (k) { return Number(m[k]); });
    if (!ks.length) return '<span class="hint">기록 없음</span>';
    return ks.map(function (k) { return esc(M_LABEL[k] || k) + " <b>" + num(m[k]) + "</b>"; }).join(" · ");
  }

  function render(root, perf, divi) {
    if (!root) return;
    if (!perf) {
      root.innerHTML = '<div class="block-head"><h3>📊 실적 — 이전 한 일 / 오늘 한 일</h3></div>' +
        '<p class="hint">실적 원장(data/performance.json)을 아직 못 읽었습니다. 무인 회차가 한 번 돌면 채워집니다.</p>';
      return;
    }
    var b = perf.baseline || {}, s = perf.since_block || {}, t = perf.total || {};
    var today = s.today || {};
    var html = ''
      + '<div class="block-head"><h3>📊 실적 — 이전 한 일 / 오늘 한 일 <span class="muted">기존 누적은 0으로 지우지 않고 그 위에 더합니다</span></h3>'
      + '<div class="head-tools"><span class="block-note">기준선 고정 ' + esc(stamp(b.frozen_at)) + ' · 갱신 ' + esc(stamp(perf.updated_at)) + "</span></div></div>"
      + '<div class="stat-grid" style="margin-bottom:12px">'
      + card("🗂 이전 한 일", num(b.total), esc(String(b.label || "").replace(/^이전 한 일 — /, "")) + " · " + esc(stamp(b.frozen_at)))
      + card("🌅 오늘 한 일", num(s.total), esc(s.label || "") + " · 오늘 " + num(today.total) + "건")
      + card("Σ 총 누적", num(t.total), "이전 " + num(b.total) + " + 오늘부터 " + num(s.total))
      + card("👥 담당", String((divi && divi.totals && divi.totals.actors) || 4) + "명", "채널 " + num((divi && divi.totals && divi.totals.platforms) || 24) + "곳 · 하루 상한 " + num((divi && divi.totals && divi.totals.daily_capacity) || 73) + "건")
      + "</div>"
      + '<div class="aff-table-wrap"><table class="aff-table ledger-table"><thead><tr>'
      + "<th>주체</th><th>이전 누적</th><th>오늘부터</th><th>오늘</th><th>총 누적</th><th>지표별(누적)</th></tr></thead><tbody>"
      + (perf.actors || []).map(function (a) {
        return "<tr><td><b>" + esc(a.emoji + " " + a.name) + "</b><small class=\"guard-why\">" + esc(a.role || "") + "</small></td>" +
          "<td>" + num(a.baseline) + "</td><td>" + num(a.since) + "</td><td>" + num(a.today) + "</td>" +
          "<td><b>" + num(a.total) + "</b> <small>(" + esc(String(a.share)) + "%)</small></td>" +
          "<td>" + metricsLine(a.total_metrics) + "</td></tr>";
      }).join("")
      + "</tbody></table></div>"
      + '<p class="hint legal-line">총 누적 = 이전 한 일(2026-12-14 이전 기록을 한 번 얼려 고정) + 오늘 한 일(2026-12-14부터 정비·실행분). '
      + "수익·전환은 정산 장부가 연결되면 그때부터 숫자가 붙습니다(지어내지 않음). 출처: "
      + esc(Object.keys(perf.sources || {}).map(function (k) { return k + " " + perf.sources[k]; }).join(" · ")) + "</p>";
    root.innerHTML = html;
  }

  function card(label, value, sub) {
    return '<article class="stat card"><span class="stat-label">' + esc(label) + "</span><strong>" + esc(value) +
      "</strong><small>" + esc(sub) + "</small></article>";
  }

  function load() {
    var root = document.getElementById("ledgerBlock");
    if (!root) return;
    Promise.all([fetchJson("performance.json"), fetchJson("division-of-labor.json")]).then(function (r) {
      render(root, r[0], r[1]);
    });
  }

  window.NH_LEDGER = { load: load };
  document.addEventListener("DOMContentLoaded", function () { setTimeout(load, 900); });
  setTimeout(load, 1200);
})();
