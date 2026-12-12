/* 🚦 플랫폼 안전 한도 · 트랙 현황 — '수익 실행' 화면.
   읽는 것: data/platform-guard.json (scripts/platform_rate_guard.py 가 만든다)
   원칙: 없는 값은 '—'. 숫자를 지어내지 않고, 상한을 넘은 칸은 빨갛게 표시한다.
        자동화는 문안·한도 계산까지 — 로그인·게시 버튼은 사람이 누른다. */
(function () {
  "use strict";

  var state = { data: null, at: 0, timer: null };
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

  /* 분류별 카드 — 공모전 / 숏폼 / 쿠팡·해외제휴·광고 / 전자책·굿즈·번역 */
  function renderFamilies(d) {
    var box = $("#guardTracks");
    if (!box) return;
    var fams = d.families || [];
    var icon = { contest: "🏆", shortform: "🎬", commerce: "🛒", digital: "📚" };
    box.innerHTML = fams.map(function (f) {
      var n = f.queued || 0;
      return '<article class="stat card guard-fam' + (n ? "" : " is-empty") + '">' +
        '<span class="stat-label">' + (icon[f.key] || "•") + " " + esc(String(f.name).replace(/^[^ ]+ /, "")) + "</span>" +
        '<strong>' + n + "건</strong>" +
        '<small>' + (n ? "지금 올릴 수 있는 카드" : "대기 없음 — 다음 회차에 채웁니다") + "</small>" +
        "</article>";
    }).join("");
  }

  function renderTable(d) {
    var t = $("#guardTable");
    if (!t) return;
    var rows = d.platforms || [];
    var head = "<thead><tr><th>채널</th><th>하루 상한</th><th>오늘 발행</th><th>대기</th><th>다음 가능</th><th>상태</th></tr></thead>";
    var body = rows.map(function (r) {
      var daily = r.daily == null ? "공고별 1회" : r.daily + "건";
      var used = r.daily == null ? (r.used || 0) + "건" : (r.used || 0) + "/" + r.daily;
      var queued = r.queue_cap ? (r.queued || 0) + "/" + r.queue_cap : (r.queued || 0);
      var blocked = !!r.blocked;
      return "<tr" + (blocked ? ' class="is-blocked"' : "") + ">" +
        '<td title="' + esc(r.why || "") + '"><b>' + esc(r.label) + "</b>" +
          (blocked && r.why ? '<small class="guard-why">' + esc(r.why) + "</small>" : "") + "</td>" +
        "<td>" + esc(daily) + "</td>" +
        "<td>" + esc(used) + "</td>" +
        "<td>" + esc(queued) + "</td>" +
        "<td>" + esc(r.next_at || "—") + "</td>" +
        "<td>" + (blocked ? '<span class="guard-bad">막힘</span> ' + esc(r.blocked) : '<span class="guard-ok">가능</span>') + "</td>" +
        "</tr>";
    }).join("");
    t.innerHTML = head + "<tbody>" + (body || '<tr><td colspan="6">한도 파일을 아직 못 읽었습니다.</td></tr>') + "</tbody>";
  }

  function render() {
    var d = state.data;
    var when = $("#guardWhen"), note = $("#guardNote"), sum = $("#guardSum");
    if (!d) {
      if (note) note.textContent = "플랫폼 한도 파일(data/platform-guard.json)을 아직 못 읽었습니다. 무인 회차가 한 번 돌면 채워집니다.";
      return;
    }
    renderFamilies(d);
    renderTable(d);
    if (when) when.textContent = "갱신 " + hhmm(d.updated_at) + " KST";
    if (sum) {
      var q = d.queue || {};
      sum.innerHTML = "오늘 실제 발행 <b>" + (d.today_used || 0) + "건</b> · 상한 합계 " + (d.today_cap || "—") +
        "건 · 대기열 <b>" + (q.pending || 0) + "건</b> · 보관 " + (q.archived || 0) + "건(오래된 카드·중복·마감 지남)";
    }
    if (note) note.textContent = d.note || "";
  }

  function load() {
    return fetchJson("data/platform-guard.json").then(function (d) {
      state.data = d;
      state.at = Date.now();
      render();
    }).catch(function () { render(); });
  }

  function init() {
    if (!$("#guardBlock")) return;
    load();
    var btn = $("#guardRefresh");
    if (btn) btn.addEventListener("click", function () {
      btn.classList.add("is-spin");
      load().then(function () { setTimeout(function () { btn.classList.remove("is-spin"); }, 400); });
    });
    state.timer = setInterval(function () { if (!document.hidden) load(); }, 60000);
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) return;
      if (Date.now() - state.at > 30000) load();
    });
  }

  window.NH_GUARD = { reload: load, state: state };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
