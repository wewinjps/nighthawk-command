/* 새벽 AI — 지인 VIP 추천코드 (기존 상용화 화면에 통합)
 *
 *  · 추천코드는 SHA-256 해시로만 다룬다. 소스에 평문이 남지 않는다.
 *  · 코드가 맞으면 이 기기에 VIP 패스가 저장되고, 그때부터 5일 제한·충전·게이지 없이 무제한으로 쓴다.
 *  · ?adm=1 관리자 모드에서는 새 추천코드를 등록하거나 기본값으로 되돌릴 수 있다(이 기기에만 저장).
 */
(function (global) {
  "use strict";
  var C = global.CPT_CONFIG || {};
  var I = global.CPT_I18N;
  var CR = global.CPT_CREDITS;
  var V = C.vip || {};
  var t = function (k, v) { return I && I.t ? I.t(k, v) : k; };
  var $ = function (id) { return document.getElementById(id); };

  var PASS_KEY = V.passKey || "dwn.vip.v1";
  var HASH_KEY = V.hashKey || "dwn.vip.hash.v1";
  var DEFAULT_HASH = String(V.hash || "");

  function readHash() {
    try { return localStorage.getItem(HASH_KEY) || DEFAULT_HASH; } catch (e) { return DEFAULT_HASH; }
  }
  function writeHash(h) {
    try { localStorage.setItem(HASH_KEY, h); } catch (e) {}
  }
  function passOn() {
    try { return localStorage.getItem(PASS_KEY) === "1"; } catch (e) { return false; }
  }
  function setPass(on) {
    try { if (on) localStorage.setItem(PASS_KEY, "1"); else localStorage.removeItem(PASS_KEY); } catch (e) {}
  }

  function sha256hex(text) {
    var s = String(text || "").trim();
    if (!s) return Promise.resolve("");
    if (global.crypto && global.crypto.subtle && global.TextEncoder) {
      return global.crypto.subtle.digest("SHA-256", new global.TextEncoder().encode(s)).then(function (buf) {
        return Array.prototype.map.call(new Uint8Array(buf), function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
      }).catch(function () { return ""; });
    }
    return Promise.resolve("");
  }

  function toast(msg, kind) {
    var el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.className = "toast show" + (kind ? " " + kind : "");
    setTimeout(function () { el.className = "toast"; }, 4200);
  }

  function adminOn() { return !!(global.CPT_ADMIN && global.CPT_ADMIN.active && global.CPT_ADMIN.active()); }

  /* VIP 화면 — 크레딧 관련 UI 를 모두 숨기고 배지만 남긴다 */
  function paintVip() {
    var on = !!(CR && CR.isVip && CR.isVip());
    document.body.classList.toggle("vip-mode", on);
    var badge = $("vipBadge");
    if (badge) badge.hidden = !on;
    if (on) {
      var gate = $("introGate");
      if (gate && !gate.hidden) { gate.hidden = true; gate.classList.remove("open"); }
      /* VIP 로 가입 화면을 건너뛰면 접속 화면(세 창)을 바로 연다 */
      var root = $("appRoot");
      if (root) root.hidden = false;
      var modal = $("lockModal");
      if (modal && !modal.hidden) { modal.hidden = true; modal.classList.remove("open"); }
    }
    var admin = $("vipAdmin");
    if (admin) admin.hidden = !adminOn();
  }

  function apply(code, from) {
    var input = from === "lock" ? $("vipCodeLock") : $("vipCode");
    var raw = String(code == null ? (input && input.value) || "" : code).trim();
    if (!raw) { toast(t("vipWrong"), "warn"); return Promise.resolve(false); }
    return sha256hex(raw).then(function (h) {
      if (!h || h !== readHash()) { toast(t("vipWrong"), "warn"); return false; }
      setPass(true);
      if (CR && CR.setVip) CR.setVip(true);
      paintVip();
      if (input) input.value = "";
      toast(t("vipOk"), "ok");
      try { global.dispatchEvent(new Event("cpt:vip")); } catch (e) {}
      // 다른 화면(관제·채팅)도 VIP 상태로 다시 그린다
      if (global.CPT_STUDIO && global.CPT_STUDIO.paint) global.CPT_STUDIO.paint();
      if (global.CPT_APP && global.CPT_APP.paintCredits) global.CPT_APP.paintCredits();
      if (global.CPT_APP && global.CPT_APP.paintTrial) global.CPT_APP.paintTrial();
      return true;
    });
  }

  function bind() {
    var a1 = $("vipApply"), a2 = $("vipApplyLock");
    if (a1) a1.addEventListener("click", function () { apply(null, "gate"); });
    if (a2) a2.addEventListener("click", function () { apply(null, "lock"); });
    ["vipCode", "vipCodeLock"].forEach(function (id) {
      var el = $(id);
      if (el) el.addEventListener("keydown", function (e) {
        if (e.key === "Enter") { e.preventDefault(); apply(null, id === "vipCodeLock" ? "lock" : "gate"); }
      });
    });
    var save = $("vipAdminSave"), reset = $("vipAdminReset");
    if (save) save.addEventListener("click", function () {
      var v = ($("vipAdminInput") && $("vipAdminInput").value || "").trim();
      if (v.length < 4) { toast(t("vipWrong"), "warn"); return; }
      sha256hex(v).then(function (h) {
        writeHash(h);
        if ($("vipAdminInput")) $("vipAdminInput").value = "";
        toast(t("vipAdminSaved"), "ok");
      });
    });
    if (reset) reset.addEventListener("click", function () {
      try { localStorage.removeItem(HASH_KEY); } catch (e) {}
      toast(t("vipAdminResetDone"), "ok");
    });
  }

  function init() {
    /* 새벽 AI — 대표님 앱은 처음부터 VIP(가입·요금 없이 무제한) */
    if (V.auto && !passOn()) { setPass(true); }
    if (passOn() && CR && CR.setVip) CR.setVip(true);
    bind();
    paintVip();
    if (V.auto) { setTimeout(function () { try { global.dispatchEvent(new Event("cpt:unlocked")); } catch (e) {} }, 0); }
    global.addEventListener("cpt:admin", paintVip);
    global.addEventListener("cpt:lang", paintVip);
  }

  global.CPT_VIP = { apply: apply, isOn: function () { return !!(CR && CR.isVip && CR.isVip()); }, paint: paintVip, hash: sha256hex };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
