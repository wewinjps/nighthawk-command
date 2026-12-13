/* ✅ 실시간·결과 — 1) 믿음·새벽·피클 3단 프리미엄 구조 수치 2) 오늘 실제로 나온 결과물(URL) 목록
   읽는 것: data/daily-reports/{오늘}.json(완료·무인 반영) · data/runs-status.json(라이브·대기) ·
            data/pending-publish.json(외부 발행 대기) · data/live-published.json(라이브 페이지)
   원칙: 링크는 실제로 열리는 주소만. 숫자를 지어내지 않고, 없으면 '—'. 0원(공개 파일만). */
(function () {
  "use strict";

  var state = {
    today: null, status: null, pending: null, livepub: null,
    at: 0, timer: null, filter: "전체"
  };
  var $ = function (s) { return document.querySelector(s); };
  var A = window.NH_ACTOR;

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function kstToday() {
    return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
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
  function isToday(iso) {
    if (!iso) return false;
    var d = new Date(iso);
    if (isNaN(d.getTime())) return true;            // 날짜를 못 읽으면 오늘 보고 파일 안의 항목으로 본다
    return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit" }).format(d) === kstToday();
  }

  /* ── 3단 구조 수치 ── */
  function renderTier() {
    var t = (state.today && state.today.totals) || {};
    var s = state.status || {};
    var o = s.overall || {};
    var pub = s.published || {};
    var pend = s.pending || {};
    var qPass = (t.quality_pass != null) ? t.quality_pass : null;
    var qTotal = (t.produced != null) ? t.produced : null;

    var cap = $("#tierCapin"), capSub = $("#tierCapinSub");
    if (cap) {
      cap.textContent = qPass != null ? qPass + "건 검수 통과" : (o.quality != null ? o.quality + "% 품질" : "—");
      if (capSub) capSub.textContent = (qTotal != null ? "오늘 카드 " + qTotal + "건 · " : "") + "80점 미만 탈락 · 심사 공략·전환 카피";
    }
    var ni = $("#tierNight"), niSub = $("#tierNightSub");
    if (ni) {
      var liveN = pub.today != null ? pub.today : null;
      ni.textContent = liveN != null ? liveN + "개 라이브" : "—";
      if (niSub) niSub.textContent = (o.tracks_total ? (o.tracks_done || 0) + "/" + o.tracks_total + " 트랙 · " : "") + "웹툴·가이드·POP 배포";
    }
    var pk = $("#tierPickle"), pkSub = $("#tierPickleSub");
    if (pk) {
      var wait = pend.pending != null ? pend.pending : null;
      pk.textContent = wait != null ? wait + "건 마무리 대기" : "—";
      if (pkSub) pkSub.textContent = "게시·제출 완료 " + (t.done_exec != null ? t.done_exec + "건" : "—") + " · 로그인·캡차·제출";
    }
  }

  /* ── 결과물 모으기 (중복 제거 · 최신순) ── */
  function collect() {
    var out = [];
    var seen = {};
    function push(it) {
      var url = String(it.url || it.link || "").trim();
      var key = url || String(it.title || "").trim();
      if (!key || seen[key]) return;
      seen[key] = 1;
      out.push({
        title: String(it.title || "제목 없음"),
        url: /^https?:\/\//i.test(url) ? url : "",
        at: it.at || "",
        status: it.status || it.kind || "",
        bundle: it.bundle || it.type || "",
        actor: A.of(it),
        made_by: A.madeOf(it)
      });
    }
    var d = state.today || {};
    (d.done || []).forEach(push);
    (d.auto || []).forEach(push);
    var lp = (state.livepub && state.livepub.items) || [];
    lp.forEach(function (p) {
      if (!isToday(p.at)) return;
      push({ title: p.title, url: p.url, at: p.at, status: "라이브 검증 " + (p.verified || "—"), bundle: p.type === "tool" ? "웹툴" : (p.type === "guide" ? "가이드" : (p.type === "pop" ? "POP 틀" : "라이브")), kind: "자동" });
    });
    var pp = (state.pending && state.pending.items) || [];
    pp.forEach(function (x) {
      if (x.status !== "완료" || !x.publish_url) return;
      push({
        title: x.title, url: x.publish_url, at: x.done_at || x.created_at, status: "게시 완료",
        bundle: x.platform, kind: "실행", actor: "피클", made_by: x.made_by
      });
    });
    out.sort(function (a, b) { return String(b.at).localeCompare(String(a.at)); });
    return out;
  }

  function renderList() {
    var box = $("#resList");
    if (!box) return;
    var all = collect();
    var withUrl = all.filter(function (x) { return x.url; });
    var counts = { pickle: 0, captain: 0, night: 0 };
    all.forEach(function (x) { counts[x.actor] = (counts[x.actor] || 0) + 1; });
    var cbox = $("#resCounts");
    if (cbox) {
      var flt = [["전체", all.length], ["피클", counts.pickle], ["캡틴", counts.captain], ["새벽", counts.night]];
      cbox.innerHTML =
        '<span class="res-total"><b>' + all.length + "</b>건</span>" +
        flt.map(function (f) {
          return '<button type="button" class="res-flt' + (state.filter === f[0] ? " is-on" : "") + '" data-res-f="' + f[0] + '">' +
            (f[0] === "전체" ? "전체" : A.badge(A.norm(f[0]), { xs: true })) + '<b class="res-n">' + f[1] + "</b></button>";
        }).join("") +
        '<span class="res-hint">링크 ' + withUrl.length + "건</span>";
    }
    /* 필터 — 주체별로 바로 좁혀 본다 */
    var shown = state.filter === "전체" ? all : all.filter(function (x) { return x.actor === A.norm(state.filter); });
    if (!all.length) {
      box.innerHTML = '<p class="hint">오늘 결과물 기록을 아직 못 읽었습니다. 무인 회차가 돌거나 피클이 게시·제출하면 여기에 링크와 함께 바로 뜹니다.</p>';
      return;
    }
    var html = "";
    /* 전체 보기일 때는 '실제로 게시·제출한 피클'을 먼저, 그다음 최신 라이브 — 무인 페이지만 가득 차지 않게. */
    var pick = [];
    if (state.filter === "전체") {
      var p = shown.filter(function (x) { return x.actor === "pickle"; }).slice(0, 6);
      var rest = shown.filter(function (x) { return p.indexOf(x) < 0; });
      pick = p.concat(rest).slice(0, 12);
    } else {
      pick = shown.slice(0, 12);
    }
    pick.forEach(function (x) {
      html += '<div class="res-row">' +
        '<span class="res-badges">' + A.badge(x.actor, { xs: true }) +
          (x.made_by && x.made_by !== x.actor ? A.badge(x.made_by, { xs: true, made: true }) : "") + "</span>" +
        '<span class="res-main"><b>' + esc(x.title) + "</b>" +
          '<small>' + esc(x.status || "") + (x.bundle ? " · " + esc(x.bundle) : "") + " · " + esc(hhmm(x.at)) + "</small></span>" +
        (x.url ? '<a class="res-open" href="' + esc(x.url) + '" target="_blank" rel="noopener">열기 ↗</a>'
               : '<span class="res-nolink">근거만</span>') +
        "</div>";
        });
    if (!pick.length) {
      html = '<p class="hint">이 주체의 결과물이 아직 없습니다. 필터를 <b>전체</b>로 바꾸면 다른 주체의 결과를 볼 수 있습니다.</p>';
    }
    /* 믿음은 기획·검수라 '게시 URL'이 없다 — 오늘 검수 결과를 한 줄로 남겨 빈칸으로 두지 않는다 */
    if ((state.filter === "전체" || state.filter === "캡틴") && counts.captain === 0) {
      var t2 = (state.today && state.today.totals) || {};
      if (t2.produced != null) {
        html = '<div class="res-row is-plan"><span class="res-badges">' + A.badge("captain", { xs: true }) +
          '<span class="res-nolink">기획·검수</span></span>' +
          '<span class="res-main"><b>오늘 카드 ' + esc(t2.produced) + '건 기획·검수 — 품질 80점 미만 탈락</b>' +
          '<small>검수 통과 ' + esc(t2.quality_pass != null ? t2.quality_pass : "—") + '건 · 결과물은 🦅 새벽이 배포, 🥒 피클이 외부 업로드</small></span>' +
          '<span class="res-nolink">검수</span></div>' + html;
      }
    }
    if (shown.length > pick.length && pick.length) {
      html += '<p class="res-more">외 ' + (shown.length - pick.length) + '건 — <a href="#" data-goto="reports">📋 보고·일정에서 전체 보기 →</a></p>';
    }
    box.innerHTML = html;
    document.querySelectorAll("#resCounts [data-res-f]").forEach(function (b) {
      b.addEventListener("click", function () {
        state.filter = b.getAttribute("data-res-f");
        renderList();
      });
    });
    var more = box.querySelector("[data-goto]");
    if (more) more.addEventListener("click", function (e) {
      e.preventDefault();
      if (window.NH_UI && window.NH_UI.showView) window.NH_UI.showView("reports");
    });
    var when = $("#resWhen");
    if (when) {
      var up = (state.today && state.today.updated_at) || (state.status && state.status.generated_at) || "";
      when.textContent = up ? "갱신 " + hhmm(up) + " KST · 실제 주소" : "실제 주소";
    }
  }

  function render() {
    renderTier();
    renderList();
  }

  function load() {
    var day = kstToday();
    return Promise.all([
      fetchJson("data/daily-reports/" + day + ".json").catch(function () { return null; }),
      fetchJson("data/runs-status.json").catch(function () { return null; }),
      fetchJson("data/pending-publish.json").catch(function () { return null; }),
      fetchJson("data/live-published.json").catch(function () { return null; })
    ]).then(function (out) {
      if (out[0]) state.today = out[0];
      if (out[1]) state.status = out[1];
      if (out[2]) state.pending = out[2];
      if (out[3]) state.livepub = out[3];
      state.at = Date.now();
      render();
    });
  }

  function init() {
    if (!$("#resultBlock") && !$("#tierBand")) return;
    render();
    load();
    var btn = $("#resRefresh");
    if (btn) btn.addEventListener("click", function () {
      btn.classList.add("is-spin");
      load().then(function () { setTimeout(function () { btn.classList.remove("is-spin"); }, 500); });
    });
    // 30초마다 (화면이 보일 때만) — 실시간 가동판과 같은 리듬
    state.timer = setInterval(function () {
      if (document.hidden) return;
      load();
    }, 30000);
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) return;
      if (Date.now() - state.at > 15000) load();
    });
  }

  window.NH_RESULTS = {
    reload: load,
    state: state,
    setFilter: function (name) {
      var m = { "피클": "피클", "캡틴": "캡틴", "믿음": "캡틴", "나이트": "새벽", "새벽": "새벽", "전체": "전체" };
      state.filter = m[String(name || "").trim()] || "전체";
      renderList();
    }
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
