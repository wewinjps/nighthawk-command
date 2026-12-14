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
    var head = "<thead><tr><th>담당</th><th>채널</th><th>하루 상한</th><th>오늘 발행</th><th>대기</th><th>다음 가능</th><th>상태</th></tr></thead>";
    var body = rows.map(function (r) {
      var daily = r.daily == null ? "공고별 1회" : r.daily + "건";
      var used = r.daily == null ? (r.used || 0) + "건" : (r.used || 0) + "/" + r.daily;
      var queued = r.queue_cap ? (r.queued || 0) + "/" + r.queue_cap : (r.queued || 0);
      var blocked = !!r.blocked;
      var who = (r.owner_emoji || "") + " " + (r.owner_name || "—");
      return "<tr" + (blocked ? ' class="is-blocked"' : "") + ">" +
        '<td class="guard-who" title="' + esc(r.exec || "") + '">' + esc(who) + "</td>" +
        '<td title="' + esc(r.why || "") + '"><b>' + esc(r.label) + "</b>" +
          (blocked && r.why ? '<small class="guard-why">' + esc(r.why) + "</small>" : "") + "</td>" +
        "<td>" + esc(daily) + "</td>" +
        "<td>" + esc(used) + "</td>" +
        "<td>" + esc(queued) + "</td>" +
        "<td>" + esc(r.next_at || "—") + "</td>" +
        "<td>" + (blocked ? '<span class="guard-bad">막힘</span> ' + esc(r.blocked) : '<span class="guard-ok">가능</span>') + "</td>" +
        "</tr>";
    }).join("");
    t.innerHTML = head + "<tbody>" + (body || '<tr><td colspan="7">한도 파일을 아직 못 읽었습니다.</td></tr>') + "</tbody>";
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

  /* 👥 4대 주체 업무 분담 — data/division-of-labor.json (동종 카테고리별 분담) */
  function renderDivision(d) {
    var box = $("#divisionGrid");
    if (!box) return;
    var when = $("#divisionWhen"), note = $("#divisionNote");
    if (!d) {
      box.innerHTML = '<p class="hint">업무 분담 파일(data/division-of-labor.json)을 아직 못 읽었습니다.</p>';
      return;
    }
    var sur = (d.surfaces || []).map(function (s) {
      return '<article class="dv-surface"><header><span class="dv-emoji">' + esc(s.emoji || "") + "</span>" +
        "<div><b>" + esc(s.name) + '</b><small>' + esc(s.kind || "") + "</small></div></header>" +
        '<p class="dv-where">' + esc(s.where || "") + '</p><p class="dv-what">' + esc(s.what || "") + "</p>" +
        '<p class="dv-limit">' + esc(s.limits || "") + "</p></article>";
    }).join("");
    box.innerHTML = (sur ? '<div class="dv-surfaces">' + sur + "</div>" : "")
      + (d.actors || []).map(function (a) {
      var ch = (a.platforms || []).map(function (p) {
        return '<span class="dv-chip" title="' + esc(p.exec || "") + '">' + esc(p.label) +
          ' <b>' + (p.daily == null ? "공고별" : (p.used || 0) + "/" + p.daily) + "</b></span>";
      }).join("");
      var sec = (a.sectors || []).map(function (s) {
        return '<li><b>' + esc(s.name) + "</b><small>" + esc(s.kpi || "") + " · " + esc(s.cadence || "") + "</small></li>";
      }).join("");
      return '<article class="dv-card"><header><span class="dv-emoji">' + esc(a.emoji) + "</span>" +
        "<div><b>" + esc(a.name) + '</b><small>' + esc(a.role) + "</small></div>" +
        '<span class="dv-cap">오늘 ' + (a.capacity ? (a.capacity.used + "/" + a.capacity.daily) : "—") + "</span></header>" +
        '<ul class="dv-sectors">' + (sec || "<li>기록 없음</li>") + "</ul>" +
        '<div class="dv-chips">' + (ch || '<span class="dv-chip">채널 없음</span>') + "</div></article>";
    }).join("");
    if (when) when.textContent = "갱신 " + hhmm(d.updated_at) + " KST · 채널 " + ((d.totals || {}).platforms || 0) + "곳";
    if (note) {
      var ck = d.checks || {};
      note.textContent = (ck.ok ? "✅ 검사 통과 — 채널 중복 0 · 안전 상한 초과 0" : "⛔ 검사 위반 " + (ck.violations || []).length + "건") +
        " · 하루 상한 합계 " + ((d.totals || {}).daily_capacity || "—") + "건 · 추가 섹터 업무 " + ((d.totals || {}).subsectors || 0) + "개";
    }
  }

  /* 💵 8대 수익 사냥꾼 데스크 — data/revenue-desk.json (역할 8 + 달러 톱새 7곳) */
  function renderDesk(d) {
    var box = $("#deskGrid");
    if (!box) return;
    var when = $("#deskWhen"), sum = $("#deskSum"), note = $("#deskNote"), venues = $("#deskVenues");
    if (!d) {
      box.innerHTML = '<p class="hint">수익 사냥꾼 데스크 파일(data/revenue-desk.json)을 아직 못 읽었습니다. 무인 회차가 한 번 돌면 채워집니다.</p>';
      return;
    }
    var t = d.totals || {};
    box.innerHTML = (d.roles || []).map(function (r) {
      return '<article class="dk-card' + (r.state === "warn" ? " is-warn" : "") + '">' +
        '<header><span>' + esc(r.emoji || "") + '</span><div><b>' + esc(r.name) + '</b>' +
          '<small>' + esc(r.en || "") + '</small></div>' +
          '<span class="dk-state">' + (r.state === "warn" ? "확인 필요" : "정상") + '</span></header>' +
        '<p class="dk-now">' + esc(r.now || "—") + '</p>' +
        '<p class="dk-rule">' + esc(r.rule || "") + '</p></article>';
    }).join("");
    if (venues) {
      venues.innerHTML = (d.venues || []).map(function (v) {
        var needs = (v.needs_human || []).slice(0, 2).join(" · ");
        return '<article class="dk-venue' + (v.this_run ? " on" : "") + '">' +
          '<header><span>' + esc(v.emoji || "") + '</span><b>' + esc(v.name) + '</b>' +
            (v.this_run ? '<span class="dk-ok">이번 회차</span>' : '') + '</header>' +
          '<div class="dk-fee">' + esc(v.kind) + ' · ' + esc(v.fee) + '</div>' +
          (needs ? '<div class="dk-need">사람: ' + esc(needs) + '</div>' : '') + '</article>';
      }).join("");
    }
    if (sum) {
      var h = d.head || {};
      sum.innerHTML = "확정 액션 <b>" + ((h.confirmed || []).length) + '건</b> · 사람 손 필요 <b>' +
        ((h.waiting_human || []).length) + '건</b> · 달러 채널 <b>' + (t.venues || 0) + '곳</b>(이번 회차 ' +
        (t.cards_this_run || 0) + ') · 열린 공모전 ' + (t.contests_open || 0) + '건 · $5,000+ ' + (t.whales || 0) + '건';
    }
    if (when) when.textContent = "갱신 " + hhmm(d.updated_at) + " KST · 회차 " + (d.slot == null ? "—" : d.slot);
    if (note) {
      var ck = d.checks || {};
      note.textContent = (ck.ok ? "✅ 검사 통과 — 역할 8 · 채널 7 · 금칙 표현 0건"
        : "⛔ 검사 위반 " + ((ck.violations || []).length) + "건") +
        " · 가입·등록 0원만 · 지갑·계정·제출 버튼은 사람이 누릅니다 · 확인일 " + ((d.venues || [])[0] || {}).verified_at;
    }
  }

  function load() {
    return Promise.all([
      fetchJson("data/platform-guard.json").catch(function () { return null; }),
      fetchJson("data/division-of-labor.json").catch(function () { return null; }),
      fetchJson("data/revenue-desk.json").catch(function () { return null; })
    ]).then(function (r) {
      state.data = r[0];
      state.at = Date.now();
      render();
      renderDivision(r[1]);
      renderDesk(r[2]);
    });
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
