/* 🛡 관리자 진입 — 아이디 없이 비밀번호 칸에 관리자 PIN (2026-12-17 · #46840)
 *
 *  · 로그인 모달에서 아이디를 비우고 비밀번호만 넣으면, 앱은 일반 로그인 대신 서버
 *    `/api/admin/login` 으로 PIN 을 보내 검증받는다(프론트에 PIN·해시 하드코딩 0).
 *  · 성공하면 관리자 세션 토큰을 받아 body.adm-ok · 저장소 · 훅(CPT_ADMIN_OPEN/openAdmin/enterAdmin)로
 *    관리자 모드에 들어간다. 실패는 401, 5회 넘으면 서버가 15분 잠근다(429).
 *
 *  설치: <script src="js/admin-entry.js"></script>  →  CPT_ADMIN_ENTRY.install({app:"captain-command"})
 */
(function (global) {
  "use strict";
  var C = global.CPT_CONFIG || {};
  function base() { return (C.live && C.live.base) || "https://donjul-api.onrender.com"; }
  function token() { try { return (global.CPT_AUTH && global.CPT_AUTH.token) ? global.CPT_AUTH.token() : ""; } catch (e) { return ""; } }

  var KEYS = { token: "cpt.admin.token", sess: "cpt.adm.tok.v1" };

  function verify(pin, app) {
    var h = { "Content-Type": "application/json" };
    if (C.api && C.api.token) h["X-Proxy-Token"] = C.api.token;
    var tk = token();
    if (tk) h["Authorization"] = "Bearer " + tk;
    return fetch(base() + "/api/admin/login", {
      method: "POST", headers: h, cache: "no-store",
      body: JSON.stringify({ pin: String(pin || ""), app: String(app || "") })
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, body: j || {} }; });
    }).catch(function () { return { status: 0, body: { ok: false, error: "네트워크 오류" } }; });
  }

  function check(tok) {
    return fetch(base() + "/api/admin/check", { headers: { "X-Admin-Token": String(tok || "") }, cache: "no-store" })
      .then(function (r) { return r.json().catch(function () { return {}; }); })
      .then(function (j) { return !!(j && j.ok); }).catch(function () { return false; });
  }

  function enter(opts, tok, ttl) {
    opts = opts || {};
    var exp = Date.now() + (Number(ttl) || 7200) * 1000;
    try { localStorage.setItem(KEYS.token, tok); } catch (e) {}
    /* 캡틴 계열 관리자 패널은 {token, exp} JSON 을 읽는다 — 형식을 맞춰 준다 */
    try { sessionStorage.setItem(KEYS.sess, JSON.stringify({ token: tok, exp: exp })); } catch (e) {}
    try { document.body.classList.add("adm-ok", "admin"); } catch (e) {}
    var called = false;
    var hooks = [opts.onAdmin, "CPT_ADMIN_OPEN", "openAdmin", "enterAdmin", "ADMIN_OPEN"];
    hooks.forEach(function (h) {
      if (!h) return;
      try {
        var fn = typeof h === "function" ? h : global[h];
        if (typeof fn === "function") { fn(tok); called = true; }
      } catch (e) {}
    });
    try { global.dispatchEvent(new CustomEvent("cpt:admin", { detail: { token: tok } })); } catch (e) {}
    if (opts.closeSheets) { try { if (global.CPT_SCREENS && global.CPT_SCREENS.closeSheets) global.CPT_SCREENS.closeSheets(); } catch (e) {} }
    if (!called && opts.gotoAdm !== false) {
      try {
        var u = new URL(global.location.href);
        if (u.searchParams.get("adm") !== "1") { u.searchParams.set("adm", "1"); global.location.replace(u.toString()); }
      } catch (e) {}
    }
    return true;
  }

  function visible(el) {
    if (!el) return false;
    if (el.closest("[hidden]")) return false;
    try { return !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length); } catch (e) { return true; }
  }

  function findFields(form) {
    /* 화면에 보이는 칸만 고른다 — 회원가입 칸(숨김)의 비밀번호를 집으면 관리자 진입이 안 된다 */
    var pws = Array.prototype.slice.call(form.querySelectorAll('input[type="password"]'));
    var pw = pws.filter(visible)[0] || pws[0];
    if (!pw) return null;
    var cands = Array.prototype.slice.call(form.querySelectorAll(
      'input[type="email"], input[autocomplete="username"], input[name*="user" i], ' +
      'input[id*="user" i], input[name*="id" i], input[id*="id" i], input[type="text"]'));
    var user = cands.filter(visible)[0] || cands[0] || null;
    return { pw: pw, user: user };
  }

  function tryAdmin(form, opts, ev) {
    if (!form || form.hasAttribute("data-admin-skip")) return false;
    var f = findFields(form);
    if (!f) return false;
    var u = (f.user && f.user.value || "").trim();
    var p = f.pw.value || "";
    if (u !== "" || p.length < 4) return false;
    if (ev) { ev.preventDefault(); ev.stopPropagation(); if (ev.stopImmediatePropagation) ev.stopImmediatePropagation(); }
    f.pw.value = "";
    var app = opts.app || "";
    var msg = opts.errorEl ? document.querySelector(opts.errorEl) : form.querySelector(".gate-err, .err, .bubble-err");
    if (msg) { msg.hidden = true; msg.textContent = ""; }
    verify(p, app).then(function (r) {
      if (r.status === 200 && r.body && r.body.ok) { enter(opts, r.body.token, r.body.expires_in); return; }
      if (msg) { msg.hidden = false; msg.textContent = (r.body && r.body.error) || "관리자 비밀번호가 맞지 않습니다."; }
      if (opts.onFail) { try { opts.onFail(r); } catch (e) {} }
    });
    return true;
  }

  /* 로그인 폼을 가로챈다 — 아이디가 비었고 비밀번호가 있으면 '관리자 PIN 검증'으로 보낸다.
     앱이 submit 을 먼저 막는 경우가 있어 캡처 단계의 click 까지 함께 잡는다. */
  function install(opts) {
    document.addEventListener("click", function (ev) {
      var b = ev.target && ev.target.closest ? ev.target.closest('button[type="submit"], #gateGo, form button, input[type="submit"]') : null;
      if (!b) return;
      var form = b.form || (b.closest ? b.closest("form") : null);
      tryAdmin(form, opts, ev);
    }, true);
    opts = opts || {};
    var app = opts.app || "";
    document.addEventListener("submit", function (ev) {
      var form = ev.target;
      if (!form || form.tagName !== "FORM") return;
      if (form.hasAttribute("data-admin-skip")) return;
      var f = findFields(form);
      if (!f) return;
      var u = (f.user && f.user.value || "").trim();
      var p = f.pw.value || "";
      if (u !== "" || p.length < 4) return;                 /* 일반 로그인은 앱이 그대로 처리 */
      ev.preventDefault();
      ev.stopPropagation();
      var old = f.pw.value;
      f.pw.value = "";
      var msg = opts.errorEl ? document.querySelector(opts.errorEl) : form.querySelector(".gate-err, .err, .bubble-err");
      if (msg) { msg.hidden = true; msg.textContent = ""; }
      verify(p, app).then(function (r) {
        if (r.status === 200 && r.body && r.body.ok) {
          enter(opts, r.body.token, r.body.expires_in);
          return;
        }
        if (msg) {
          msg.hidden = false;
          msg.textContent = (r.body && r.body.error) || "관리자 비밀번호가 맞지 않습니다.";
        }
        if (opts.onFail) { try { opts.onFail(r); } catch (e) {} }
      });
    }, true);
    /* 이미 서버가 발급한 관리자 토큰이 있으면 조용히 복원 */
    try {
      var t = localStorage.getItem(KEYS.token);
      if (t) check(t).then(function (ok) {
        if (!ok) return;
        try { document.body.classList.add("adm-ok"); } catch (e) {}
        try { global.dispatchEvent(new CustomEvent("cpt:admin", { detail: { token: t } })); } catch (e) {}
      });
    } catch (e) {}
  }

  global.CPT_ADMIN_ENTRY = { install: install, verify: verify, check: check, enter: enter, KEYS: KEYS };

  /* 설치 스크립트만 넣으면 바로 동작 — 앱 이름은 경로 첫 조각(없으면 hostname) */
  function auto() {
    try {
      var seg = (global.location.pathname || "/").split("/").filter(Boolean)[0] || "app";
      install({ app: seg });
    } catch (e) {}
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", auto);
  else auto();
})(window);
