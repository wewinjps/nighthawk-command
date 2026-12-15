/* Dawn AI — 자동화 설정 시트 (⋯ → 자동화 설정 · 브라우저 작업)
 *
 *  예전 2번 창(지시)의 설정을 시트로 옮겼다. 브라우저 작업 패널은 js/browser.js 가 그대로 맡는다.
 *  저장 위치(localStorage `dwn.auto.v1`)와 기본값은 예전과 같아서 기존 사용자 설정이 유지된다.
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};
  var I = global.CPT_I18N;
  var API = global.CPT_API;
  var $ = function (id) { return document.getElementById(id); };
  var t = function (k, v) { return I && I.t ? I.t(k, v) : k; };

  var K = (C.storage && C.storage.auto) || "dwn.auto.v1";
  var DEFAULTS = {
    mode: "smart", length: "normal", lang: "auto", cite: false, shot: true,
    out: "copy", stamp: true, filename: "captain-ai",
    schedOn: false, schedTime: "09:00", schedInstr: "", schedLast: "",
    notify: true, sound: false
  };
  var state = { s: {} };

  function load() {
    var raw = {};
    try { raw = JSON.parse(localStorage.getItem(K) || "null") || {}; } catch (e) { raw = {}; }
    var out = {};
    Object.keys(DEFAULTS).forEach(function (k) {
      out[k] = (raw[k] === undefined || raw[k] === null) ? DEFAULTS[k] : raw[k];
    });
    state.s = out;
    return out;
  }

  function save(patch) {
    Object.keys(patch || {}).forEach(function (k) { state.s[k] = patch[k]; });
    try { localStorage.setItem(K, JSON.stringify(state.s)); } catch (e) {}
  }

  function check(id, on) { var el = $(id); if (el) el.checked = !!on; }

  function modeSelect(sel, value) {
    if (!sel) return;
    var list = [
      { v: "smart", k: "wModeSmart" },
      { v: "precise", k: "modePrecise" },
      { v: "creative", k: "modeCreative" },
      { v: "fast", k: "modeFast" }
    ];
    sel.innerHTML = list.map(function (m) {
      return '<option value="' + m.v + '">' + (I && I.t ? I.t(m.k) : m.v) + "</option>";
    }).join("");
    sel.value = value === "fast" ? "smart" : (value || "smart");
  }

  function paint() {
    var s = load();
    modeSelect($("autoMode"), s.mode);
    var len = $("autoLength"); if (len) len.value = s.length;
    var lang = $("autoLang");
    if (lang) {
      lang.innerHTML = '<option value="auto">' + (I && I.t ? I.t("autoLangAuto") : "auto") + "</option>" +
        ((I && I.LANGS) || []).map(function (l) {
          return '<option value="' + l + '">' + ((I.dict[l] && I.dict[l].langName) || l) + "</option>";
        }).join("");
      lang.value = s.lang;
    }
    check("autoCite", s.cite);
    check("autoShot", s.shot);
    var out = $("autoOut"); if (out) out.value = s.out;
    check("autoStamp", s.stamp);
    var fn = $("autoFilename"); if (fn) fn.value = s.filename;
    check("autoSchedOn", s.schedOn);
    var st = $("autoSchedTime"); if (st) st.value = s.schedTime || "09:00";
    var si = $("autoSchedInstr"); if (si && document.activeElement !== si) si.value = s.schedInstr || "";
    check("autoNotify", s.notify);
    check("autoSound", s.sound);
    paintPresets();
  }

  function paintPresets() {
    var wrap = $("autoPresets");
    if (!wrap) return;
    var tpl = (I && I.templates) || [];
    wrap.innerHTML = tpl.map(function (tp, i) {
      var loc = tp[I.lang] || tp.en;
      return '<button type="button" class="auto-preset" data-preset="' + i + '"><span aria-hidden="true">' + tp.icon + "</span>" +
        "<b>" + (global.CPT_MD ? global.CPT_MD.esc(loc.label) : loc.label) + "</b><em>" +
        (global.CPT_MD ? global.CPT_MD.esc(loc.hint) : loc.hint) + "</em></button>";
    }).join("");
    Array.prototype.forEach.call(wrap.querySelectorAll("[data-preset]"), function (b) {
      b.addEventListener("click", function () {
        var tp = tpl[Number(b.getAttribute("data-preset"))];
        if (!tp) return;
        var loc = tp[I.lang] || tp.en;
        fillTarget(loc.prompt);
      });
    });
  }

  /* 지금 보고 있는 창(일반 AI / 에이전트)의 입력창을 채운다 */
  function fillTarget(text) {
    var screen = (global.CPT_SCREENS && global.CPT_SCREENS.current) ? global.CPT_SCREENS.current().screen : "free";
    if (screen === "agent" && global.CPT_AGENT) { global.CPT_AGENT.fill(text); return; }
    if (global.CPT_FREE) global.CPT_FREE.fill(text);
    if (global.CPT_SCREENS) global.CPT_SCREENS.closeSheets();
  }

  function bind() {
    function on(id, ev, fn) { var el = $(id); if (el) el.addEventListener(ev, fn); }
    on("autoMode", "change", function () { save({ mode: $("autoMode").value }); });
    on("autoLength", "change", function () { save({ length: $("autoLength").value }); });
    on("autoLang", "change", function () { save({ lang: $("autoLang").value }); });
    on("autoCite", "change", function () { save({ cite: $("autoCite").checked }); });
    on("autoShot", "change", function () { save({ shot: $("autoShot").checked }); });
    on("autoOut", "change", function () { save({ out: $("autoOut").value }); });
    on("autoStamp", "change", function () { save({ stamp: $("autoStamp").checked }); });
    on("autoFilename", "input", function () { save({ filename: $("autoFilename").value }); });
    on("autoSchedOn", "change", function () { save({ schedOn: $("autoSchedOn").checked }); });
    on("autoSchedTime", "change", function () { save({ schedTime: $("autoSchedTime").value }); });
    on("autoSchedInstr", "input", function () { save({ schedInstr: $("autoSchedInstr").value }); });
    on("autoNotify", "change", function () { save({ notify: $("autoNotify").checked }); });
    on("autoSound", "change", function () { save({ sound: $("autoSound").checked }); });
    on("autoReset", "click", function () {
      state.s = Object.assign({}, DEFAULTS);
      try { localStorage.setItem(K, JSON.stringify(state.s)); } catch (e) {}
      paint();
    });
    document.addEventListener("cpt:lang", paint);
    setInterval(tick, 30000);
  }

  /* 예약 실행 — 앱이 열려 있을 때, 하루 한 번 지정 시각에 일반 AI창에서 실행한다(크레딧 0) */
  function tick() {
    var s = state.s || load();
    if (!s.schedOn || !s.schedInstr || String(s.schedInstr).trim().length < 4) return;
    if (document.hidden) return;
    var now = new Date();
    var p = function (n) { return ("0" + n).slice(-2); };
    var day = now.getFullYear() + p(now.getMonth() + 1) + p(now.getDate());
    if (s.schedLast === day) return;
    if ((s.schedTime || "09:00") !== p(now.getHours()) + ":" + p(now.getMinutes())) return;
    save({ schedLast: day });
    if (global.CPT_FREE && global.CPT_FREE.runNow) global.CPT_FREE.runNow(s.schedInstr);
  }

  function init() {
    if (!$("autoSheet")) return;
    load();
    paint();
    bind();
  }

  global.CPT_SETTINGS = { load: load, save: save, paint: paint, fill: fillTarget };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
