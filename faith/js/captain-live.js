/* 믿음 AI — 라이브 연동(공개): 접속 집계 · 연령대(선택) · 7개 언어 공지 배너
 *
 * 원칙
 *  · 개인정보 0건 — 이름·이메일·전화·IP 를 보내지 않는다. 보내는 것은 언어·타임존·익명 기기 ID 뿐이고,
 *    서버는 기기 ID 를 해시해 '고유 인원'만 센다.
 *  · 연령대는 선택이다. 고르지 않으면 아무것도 보내지 않는다(서버 통계에 '미수집'으로 남는다).
 *  · 공지는 활성 상태일 때만, 접속자의 현재 언어로 상단에 한 번 뜬다(닫으면 이 탭에서는 다시 뜨지 않는다).
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};
  var BASE = (C.live && C.live.base) || "https://donjul-api.onrender.com";
  var K_DEV = "fth.dev.v1";
  var K_AGE = "fth.age.v1";
  var K_BANNER = "fth.notice.dismiss.v1";

  var T = {
    ko: { age: "연령대 (선택 · 익명)", none: "선택 안 함", b10: "10대", b20: "20대", b30: "30대", b40: "40대", b50: "50대", b60: "60대 이상", notice: "공지", close: "닫기" },
    en: { age: "Age band (optional · anonymous)", none: "Not selected", b10: "10s", b20: "20s", b30: "30s", b40: "40s", b50: "50s", b60: "60+", notice: "Notice", close: "Close" },
    ja: { age: "年代（任意・匿名）", none: "選択しない", b10: "10代", b20: "20代", b30: "30代", b40: "40代", b50: "50代", b60: "60代以上", notice: "お知らせ", close: "閉じる" },
    zh: { age: "年龄段（可选・匿名）", none: "不选择", b10: "10多岁", b20: "20多岁", b30: "30多岁", b40: "40多岁", b50: "50多岁", b60: "60岁以上", notice: "公告", close: "关闭" },
    es: { age: "Franja de edad (opcional · anónimo)", none: "Sin seleccionar", b10: "10s", b20: "20s", b30: "30s", b40: "40s", b50: "50s", b60: "60+", notice: "Aviso", close: "Cerrar" },
    fr: { age: "Tranche d'âge (facultatif · anonyme)", none: "Non renseigné", b10: "10-19", b20: "20-29", b30: "30-39", b40: "40-49", b50: "50-59", b60: "60+", notice: "Annonce", close: "Fermer" },
    de: { age: "Altersgruppe (optional · anonym)", none: "Nicht ausgewählt", b10: "10er", b20: "20er", b30: "30er", b40: "40er", b50: "50er", b60: "60+", notice: "Hinweis", close: "Schließen" }
  };

  var state = { notice: null, lang: "en", runtime: null };

  function txt() { return T[state.lang] || T.en; }

  function curLang() {
    var l = "en";
    try { l = document.documentElement.getAttribute("lang") || "en"; } catch (e) {}
    return T[l] ? l : (String(l).slice(0, 2) in T ? String(l).slice(0, 2) : "en");
  }

  function deviceId() {
    var v = "";
    try { v = localStorage.getItem(K_DEV) || ""; } catch (e) {}
    if (!v) {
      v = "d-" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
      try { localStorage.setItem(K_DEV, v); } catch (e) {}
    }
    return v;
  }

  function tz() {
    try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) { return ""; }
  }

  function post(body) {
    try {
      return fetch(BASE + "/api/captain/event", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        cache: "no-store",
        keepalive: true
      }).catch(function () {});
    } catch (e) { return Promise.resolve(); }
  }

  function track(kind, extra) {
    var b = {
      t: kind,
      dev: deviceId(),
      lang: (navigator.language || "en"),
      tz: tz()
    };
    if (extra) for (var k in extra) if (Object.prototype.hasOwnProperty.call(extra, k)) b[k] = extra[k];
    return post(b);
  }

  /* ── 접속 집계: 탭 세션당 1회(새로고침으로 부풀리지 않는다) ───────────── */
  function countVisit() {
    var key = "fth.visit.v1";
    try {
      if (sessionStorage.getItem(key)) return;
      sessionStorage.setItem(key, "1");
    } catch (e) {}
    track("visit");
  }

  /* ── 연령대(선택·익명) ──────────────────────────────────────────────── */
  function buildAge() {
    var box = document.querySelector("#creditModal .modal-box");
    if (!box || document.getElementById("ageRow")) return;
    var saved = "";
    try { saved = localStorage.getItem(K_AGE) || ""; } catch (e) {}
    var t = txt();
    var wrap = document.createElement("div");
    wrap.id = "ageRow";
    wrap.className = "age-row";
    wrap.innerHTML = '<label for="ageSel">' + t.age + '</label>' +
      '<select id="ageSel">' +
        '<option value="">' + t.none + '</option>' +
        ['10s', '20s', '30s', '40s', '50s', '60s+'].map(function (v) {
          var label = ({ "10s": t.b10, "20s": t.b20, "30s": t.b30, "40s": t.b40, "50s": t.b50, "60s+": t.b60 })[v];
          return '<option value="' + v + '"' + (saved === v ? " selected" : "") + '>' + label + "</option>";
        }).join("") +
      "</select>" +
      '<p class="age-note">' + (state.lang === "ko"
        ? "고르면 익명으로 개수만 셉니다. 개인정보는 저장하지 않습니다."
        : "If you choose, we only count the number anonymously. No personal data is stored.") + "</p>";
    var actions = box.querySelector(".modal-actions");
    box.insertBefore(wrap, actions || null);
    document.getElementById("ageSel").addEventListener("change", function (e) {
      var v = e.target.value;
      try { localStorage.setItem(K_AGE, v); } catch (er) {}
      if (v) track("age", { band: v });
    });
  }

  /* ── 공지 배너 ─────────────────────────────────────────────────────── */
  function noticed() {
    try { return sessionStorage.getItem(K_BANNER) === "1"; } catch (e) { return false; }
  }

  function renderNotice() {
    if (!state.notice || !state.notice.active) return;
    var langs = state.notice.languages || {};
    var pick = langs[state.lang] || langs.en || langs.ko;
    if (!pick) return;
    var main = document.getElementById("top");
    if (!main) return;
    var bar = document.getElementById("noticeBar");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "noticeBar";
      bar.className = "notice-bar";
      main.insertBefore(bar, main.firstChild);
    }
    bar.hidden = !!noticed();
    bar.innerHTML = '<span class="nb-tag">📢 ' + txt().notice + "</span>" +
      '<div class="nb-body"><strong></strong><span></span></div>' +
      '<button type="button" class="nb-x" aria-label="' + txt().close + '">✕</button>';
    bar.querySelector("strong").textContent = pick.title;
    bar.querySelector("span").textContent = pick.body;
    bar.querySelector(".nb-x").addEventListener("click", function () {
      bar.hidden = true;
      try { sessionStorage.setItem(K_BANNER, "1"); } catch (e) {}
    });
  }

  function loadNotice() {
    fetch(BASE + "/api/captain/notice", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        state.notice = j || null;
        renderNotice();
      })
      .catch(function () {});
  }

  /* ── 결제 버튼·활성키 인증 집계 ─────────────────────────────────────── */
  function hookPay() {
    document.addEventListener("click", function (e) {
      var el = e.target && e.target.closest ? e.target.closest("[data-buy]") : null;
      if (!el) return;
      track("pay_click", { sku: String(el.getAttribute("data-buy") || el.getAttribute("data-plan") || "etc") });
    }, true);
  }

  function hookKey() {
    global.addEventListener("cpt:unlocked", function () { track("key_ok"); });
  }

  function init() {
    state.lang = curLang();
    state.runtime = { base: BASE, device: deviceId(), tz: tz(), lang: navigator.language || "" };
    countVisit();
    hookPay();
    hookKey();
    buildAge();
    loadNotice();

    /* 언어를 바꾸면 배너·연령 선택 문구도 그 언어로 다시 그린다 */
    var sel = document.getElementById("langSelect");
    if (sel) sel.addEventListener("change", function () {
      setTimeout(function () {
        state.lang = curLang();
        var old = document.getElementById("ageRow");
        if (old) old.parentNode.removeChild(old);
        buildAge();
        renderNotice();
      }, 120);
    });
  }

  global.CPT_LIVE = {
    track: track,
    base: BASE,
    runtime: function () { return state.runtime; },
    notice: function () { return state.notice; },
    reloadNotice: loadNotice
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { setTimeout(init, 60); });
  else setTimeout(init, 60);
})(window);
