/* 자동 점검 — GitHub Actions 가 6시간마다 갱신한 data/live-status.json 을 읽어 그린다. */
(function () {
  "use strict";
  var CACHE_KEY = "nh.live.v1";
  var REFRESH_MS = 10 * 60 * 1000;
  var $ = function (s) { return document.querySelector(s); };
  var num = function (n) {
    try { return new Intl.NumberFormat("ko-KR").format(n); } catch (e) { return String(n); }
  };
  var bad = false;

  function safeGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function safeSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }

  function ago(iso) {
    var t = new Date(iso).getTime();
    if (!t) return "";
    var diff = Math.max(0, Date.now() - t);
    var m = Math.floor(diff / 60000);
    if (m < 1) return "방금";
    if (m < 60) return m + "분 전";
    var h = Math.floor(m / 60);
    if (h < 24) return h + "시간 " + (m % 60) + "분 전";
    return Math.floor(h / 24) + "일 전";
  }
  function kst(iso) {
    try {
      return new Intl.DateTimeFormat("ko-KR", {
        timeZone: "Asia/Seoul", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit", hour12: false
      }).format(new Date(iso));
    } catch (e) { return iso || ""; }
  }

  function render(d, fromCache) {
    var when = $("#liveWhen");
    if (when) when.textContent = kst(d.generated_at) + (fromCache ? " · 저장본" : "");
    var s = d.summary || {};
    var sum = $("#liveSummary");
    if (sum) sum.textContent = (s.up || 0) + "/" + (s.total || 0) + " 정상 · 평균 " + num(s.avg_ms || 0) + "ms";
    var sub = $("#liveSub");
    if (sub) {
      var who = d.runner === "github-actions" ? "GitHub Actions 무인 실행" : "수동 실행";
      sub.textContent = who + " · " + ago(d.generated_at) +
        (s.down_names && s.down_names.length ? " · 응답 없음: " + s.down_names.join(", ") : "");
    }

    var fx = (d.metrics && d.metrics.fx) || {};
    var fxBox = $("#liveFx");
    if (fxBox) {
      fxBox.innerHTML = "";
      var chips = [];
      if (fx.usd_krw) chips.push(["USD", "₩" + num(fx.usd_krw)]);
      if (fx.eur_krw) chips.push(["EUR", "₩" + num(fx.eur_krw)]);
      if (fx.jpy_krw_100) chips.push(["JPY 100", "₩" + num(fx.jpy_krw_100)]);
      if (!chips.length) {
        var p = document.createElement("span");
        p.className = "live-sub";
        p.textContent = "환율 정보 없음";
        fxBox.appendChild(p);
      }
      chips.forEach(function (c) {
        var el = document.createElement("span");
        el.className = "fxchip";
        el.innerHTML = "<small>" + c[0] + "</small><b>" + c[1] + "</b>";
        fxBox.appendChild(el);
      });
    }

    var grid = $("#liveGrid");
    if (grid) {
      grid.innerHTML = "";
      (d.targets || []).forEach(function (t) {
        var el = document.createElement(t.url ? "a" : "span");
        el.className = "lrow" + (t.ok ? "" : " is-bad");
        if (t.url) { el.href = t.url; el.target = "_blank"; el.rel = "noopener"; }
        el.title = (t.url || "") + (t.note ? " · " + t.note : "");
        el.innerHTML = '<i class="sdot' + (t.ok ? "" : " bad") + '"></i>' +
          "<span>" + t.name + "</span>" + '<b>' + (t.ok ? t.ms + "ms" : (t.status || "응답없음")) + "</b>";
        grid.appendChild(el);
      });
    }

    var meta = $("#liveMeta");
    if (meta) {
      var lines = [];
      var b = (d.metrics && d.metrics.blog) || {};
      var ti = (d.metrics && d.metrics.tistory) || {};
      if (b.posts) lines.push("영문 블로그 " + b.posts + "편" + (b.latest && b.latest[0] ? " · 최근 「" + b.latest[0].title + "」" : ""));
      if (ti.posts) lines.push("티스토리 " + ti.posts + "편" + (ti.latest && ti.latest[0] ? " · 최근 「" + ti.latest[0].title + "」" : ""));
      var api = (d.targets || []).filter(function (t) { return t.id === "donjul-api"; })[0];
      if (api && api.api && api.api.ok) lines.push("돈줄 API 정상 · " + (api.api.build || ""));
      meta.innerHTML = lines.map(function (l) { return "<p>" + l.replace(/[<>&]/g, "") + "</p>"; }).join("") +
        '<p class="live-src">출처: scripts/autopilot_sync.py → data/live-status.json</p>';
    }
    bad = true;
  }

  function showError(msg) {
    var sum = $("#liveSummary");
    if (sum) sum.textContent = msg;
  }

  function load() {
    fetch("data/live-status.json?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) {
        safeSet(CACHE_KEY, JSON.stringify(d));
        render(d, false);
      })
      .catch(function () {
        var raw = safeGet(CACHE_KEY);
        if (raw) {
          try { render(JSON.parse(raw), true); return; } catch (e) {}
        }
        showError("점검 파일을 아직 못 읽었습니다 — 첫 무인 점검 뒤 표시됩니다");
      });
  }

  function init() {
    load();
    setInterval(load, REFRESH_MS);
    var btn = $("#liveRefresh");
    if (btn) btn.addEventListener("click", function () {
      btn.classList.add("is-spin");
      load();
      setTimeout(function () { btn.classList.remove("is-spin"); }, 900);
    });
    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState === "visible" && bad) load();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
