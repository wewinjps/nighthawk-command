/* ✅ 결과공간 — '내가 가입한 사이트에 실제로 올린 것'만 순번으로 보여준다.
   읽는 것: data/results-ledger.json (scripts/results_ledger.py 가 만든다)
   원칙: 우리 사이트 페이지 갱신·리포트·점검 결과는 실적이 아니다(대표 지시 2026-12-14).
         판매처(Gumroad·크티·그로블·부크크·유페이퍼), 블로그(네이버·티스토리·Blogger),
         영상(유튜브·인스타·틱톡), 공모 접수처에 올라간 것만 센다. 링크 없는 건 넣지 않는다. */
(function () {
  "use strict";

  var state = { ledger: null, filter: "전체", at: 0, timer: null };
  var $ = function (s) { return document.querySelector(s); };

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  var timeFmt = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", hour12: false, hour: "2-digit", minute: "2-digit" });
  function hhmm(iso) {
    var d = iso ? new Date(iso) : null;
    if (!d || isNaN(d.getTime())) return "—";
    return timeFmt.format(d).replace(/^24/, "00");
  }
  function fetchJson(url) {
    return fetch(url + "?t=" + Date.now(), { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  function items(all) {
    var src = state.filter === "최근 7일" ? (all.items_recent || []) : (all.items_today || []);
    if (state.filter === "전체") return all.items_today || [];
    return src.filter(function (x) { return x.platform === state.filter; });
  }

  function renderCounts(all) {
    var box = $("#resCounts");
    if (!box) return;
    var today = all.today_count || 0;
    var recent = all.recent_count || 0;
    var prod = (all.products || []).length;
    var plats = Object.keys(all.by_platform || {});
    var chips = [{ k: "전체", n: today }, { k: "최근 7일", n: recent }]
      .concat(plats.map(function (p) { return { k: p, n: null }; }));
    box.innerHTML =
      '<span class="res-total"><b>' + today + "</b>건 오늘</span>" +
      '<span class="res-hint">최근 7일 ' + recent + "건 · 판매 중 상품 " + prod + "종</span>" +
      chips.map(function (f) {
        return '<button type="button" class="res-flt' + (state.filter === f.k ? " is-on" : "") +
          '" data-res-f="' + esc(f.k) + '">' + esc(f.k) + (f.n != null ? '<b class="res-n">' + f.n + "</b>" : "") + "</button>";
      }).join("");
    box.querySelectorAll("[data-res-f]").forEach(function (b) {
      b.addEventListener("click", function () { state.filter = b.getAttribute("data-res-f"); render(); });
    });
  }

  function renderList(all) {
    var box = $("#resList");
    if (!box) return;
    var list = items(all);
    if (state.filter === "최근 7일") list = all.items_recent || [];
    if (!list.length) {
      box.innerHTML = '<p class="hint">아직 오늘 올린 것이 없습니다. 판매처·블로그·영상·공모 접수처에 <b>실제로 등록된 건</b>만 여기에 순번으로 붙습니다. (우리 사이트 페이지 갱신·리포트는 세지 않습니다.)</p>';
      return;
    }
    var rows = list.map(function (x) {
      var n = x.n != null ? x.n : (list.indexOf(x) + 1);
      return '<div class="res-row">' +
        '<span class="res-num"><b>' + n + "</b></span>" +
        '<span class="res-main"><b>' + esc(x.title) + "</b>" +
        '<small>' + esc(x.platform) + " · " + esc(x.kind) + (x.status ? " · " + esc(x.status) : "") +
        " · " + esc(hhmm(x.at)) + "</small></span>" +
        '<a class="res-open" href="' + esc(x.url) + '" target="_blank" rel="noopener">열기 ↗</a>' +
        "</div>";
    }).join("");
    box.innerHTML = rows;
  }

  function render() {
    var all = state.ledger || {};
    renderCounts(all);
    renderList(all);
    var when = $("#resWhen");
    if (when) when.textContent = all.updated_at ? "갱신 " + hhmm(all.updated_at) + " KST" : "—";
  }

  function load() {
    return fetchJson("data/results-ledger.json").then(function (d) {
      state.ledger = d;
      state.at = Date.now();
      render();
    }).catch(function () {
      state.ledger = { today_count: 0, recent_count: 0, items_today: [], items_recent: [], by_platform: {}, products: [] };
      render();
    });
  }

  function init() {
    if (!$("#resultBlock") && !$("#resList")) return;
    load();
    var btn = $("#resRefresh");
    if (btn) btn.addEventListener("click", function () {
      btn.classList.add("is-spin");
      load().then(function () { setTimeout(function () { btn.classList.remove("is-spin"); }, 500); });
    });
    state.timer = setInterval(function () {
      if (document.hidden) return;
      load();
    }, 60000);
  }

  window.NH_RESULTS = { reload: load, state: state };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
