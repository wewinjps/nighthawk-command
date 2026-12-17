/* 🔑 입장 코드 — 지인 비번(무제한) · 관리자 비번 (2026-12-17 · #46840·#47004·#47091)
 *
 *  · 앱 입구에서 **아이디를 비우고 비밀번호(또는 🔑 입장 코드 칸)에 코드만** 넣으면,
 *    앱은 일반 로그인 대신 서버 `/api/auth/passcode` 로 코드를 보내 검증받는다.
 *      - 지인 코드  → 서버가 그 기기 전용 지인 계정(friend_xxxxxxxx)을 만들거나 찾아
 *                     무제한(VIP) 세션 토큰을 준다. 기기마다 계정이 달라 작업 공간이 섞이지 않는다.
 *      - 관리자 코드 → 서버가 관리자 세션 토큰을 준다(가입 없이 관리자 모드).
 *  · 보안: 코드 원문·해시는 프론트에 없다. 판정은 전부 서버(브루트포스 잠금 포함)가 한다.
 *  · 비밀번호 칸이 없는 입구(닉네임·이메일만 받는 앱)에는 '🔑 입장 코드' 칸을 직접 만들어 붙인다.
 *
 *  설치: <script src="js/admin-entry.js"></script>
 */
(function (global) {
  "use strict";
  var C = global.CPT_CONFIG || {};
  function base() { return (C.live && C.live.base) || "https://donjul-api.onrender.com"; }
  function token() { try { return (global.CPT_AUTH && global.CPT_AUTH.token) ? global.CPT_AUTH.token() : ""; } catch (e) { return ""; } }

  var KEYS = { token: "cpt.admin.token", sess: "cpt.adm.tok.v1" };
  var DEV_KEY = "cpt.device.id.v1";
  var SESS_KEY = "cpt.session.v1";

  /* 이 기기 고유값 — 지인 계정을 기기마다 따로 만드는 열쇠(개인정보 아님, 무작위 값) */
  function device() {
    try {
      var v = localStorage.getItem(DEV_KEY);
      if (!v || v.length < 12) {
        v = "d" + Date.now().toString(36) + Math.random().toString(36).slice(2, 12);
        localStorage.setItem(DEV_KEY, v);
      }
      return v;
    } catch (e) { return "d" + Math.random().toString(36).slice(2, 14); }
  }

  /* 통합 입장 코드 검증 — 서버가 admin / friend 를 가른다 */
  function passcode(code, app) {
    var h = { "Content-Type": "application/json" };
    if (C.api && C.api.token) h["X-Proxy-Token"] = C.api.token;
    var tk = token();
    if (tk) h["Authorization"] = "Bearer " + tk;
    return fetch(base() + "/api/auth/passcode", {
      method: "POST", headers: h, cache: "no-store",
      body: JSON.stringify({ passcode: String(code || ""), device: device(), app: String(app || "") })
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, body: j || {} }; });
    }).catch(function () { return { status: 0, body: { ok: false, error: "네트워크 오류" } }; });
  }

  /* 지인 무제한 입장 — 이 기기에 계정 토큰·프로필을 남기고 새로 시작한다 */
  function enterFriend(res, opts) {
    opts = opts || {};
    var acc = res.account || {};
    var tok = String(res.token || "");
    if (!tok) return false;
    var exp = Date.now() + (Number(res.expires_in) || 315360000) * 1000;
    try { localStorage.setItem(SESS_KEY, JSON.stringify({ token: tok, exp: exp, mode: "friend", id: acc.id || "" })); } catch (e) {}
    try { localStorage.setItem("cpt.auth.v1", JSON.stringify({ token: tok, id: acc.id || "", nick: acc.nick || "지인", vip: true, plan: "friend", at: Date.now() })); } catch (e) {}
    try {
      var userKey = (C.storage && C.storage.user) || "cpt.user.v1";
      localStorage.setItem(userKey, JSON.stringify({ nick: acc.nick || "지인", at: Date.now(), vip: true }));
    } catch (e) {}
    try { sessionStorage.setItem("cpt.boot.done.v1", "1"); sessionStorage.setItem("cpt.intro.skip.v1", "1"); } catch (e) {}
    try { document.body.classList.add("vip-mode", "friend-mode"); } catch (e) {}
    try { global.dispatchEvent(new CustomEvent("cpt:friend", { detail: { token: tok, account: acc } })); } catch (e) {}
    try { if (global.CPT_SCREENS && global.CPT_SCREENS.closeSheets) global.CPT_SCREENS.closeSheets(); } catch (e) {}
    if (opts.reload !== false) setTimeout(function () { try { global.location.reload(); } catch (e) {} }, 120);
    return true;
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
    var pw = pws.filter(visible)[0] || pws[0] || null;
    var codeEl = form.querySelector("#gatePasscode, input[data-passcode]");
    var cands = Array.prototype.slice.call(form.querySelectorAll(
      'input[type="email"], input[autocomplete="username"], input[name*="user" i], ' +
      'input[id*="user" i], input[name*="id" i], input[id*="id" i], input[type="text"]'));
    var user = cands.filter(function (x) { return x !== codeEl && visible(x); })[0] || null;
    if (!pw && !codeEl) return null;
    return { pw: pw, user: user, code: codeEl };
  }

  /* 비밀번호 칸이 없는 입구(닉네임·이메일만) — 🔑 입장 코드 칸을 만들어 붙인다 */
  function ensureField(form) {
    if (!form || form.querySelector("#gatePasscode")) return null;
    if (form.querySelector('input[type="password"]')) return null;
    var box = document.createElement("div");
    box.className = "gate-passcode";
    box.style.cssText = "margin:10px 0 2px";
    box.innerHTML = '<label for="gatePasscode" style="display:block;font-size:12.5px;opacity:.85;margin-bottom:4px">' +
      '🔑 입장 코드 (지인·관리자는 코드만 넣으면 바로 시작합니다)</label>' +
      '<input id="gatePasscode" data-passcode="1" type="password" inputmode="numeric" autocomplete="off" ' +
      'maxlength="24" placeholder="입장 코드" ' +
      'style="width:100%;box-sizing:border-box;padding:10px 12px;border-radius:10px;border:1px solid rgba(255,255,255,.2);background:rgba(0,0,0,.28);color:inherit;font-size:15px">';
    var anchor = form.querySelector("#gateGo, button[type=submit]") || null;
    if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(box, anchor);
    else form.appendChild(box);
    var el = box.querySelector("#gatePasscode");
    if (el) el.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); submit(form, null); }
    });
    return el;
  }

  function msgEl(form, opts) {
    if (opts && opts.errorEl) { var m = document.querySelector(opts.errorEl); if (m) return m; }
    return form ? form.querySelector(".gate-err, .err, .bubble-err, #gateErr") : null;
  }

  function submit(form, ev) {
    var f = findFields(form);
    if (!f) return false;
    var u = (f.user && f.user.value || "").trim();
    var code = String((f.code && f.code.value) || (f.pw && f.pw.value) || "").trim();
    if (u !== "" || code.length < 6) return false;                 /* 일반 로그인은 앱이 그대로 처리 */
    if (ev) { ev.preventDefault(); ev.stopPropagation(); if (ev.stopImmediatePropagation) ev.stopImmediatePropagation(); }
    var opts = submit.opts || {};
    if (f.code) f.code.value = ""; else if (f.pw) f.pw.value = "";
    var m = msgEl(form, opts);
    if (m) { m.hidden = true; m.textContent = ""; }
    passcode(code, opts.app || "").then(function (r) {
      var j = r.body || {};
      if (r.status === 200 && j.ok && j.mode === "admin") { enter(opts, j.token, j.expires_in); return; }
      if (r.status === 200 && j.ok && j.mode === "friend") { enterFriend(j, opts); return; }
      if (m) {
        m.hidden = false;
        m.textContent = (j && j.error) || "입장 코드가 맞지 않습니다.";
      }
      if (opts.onFail) { try { opts.onFail(r); } catch (e) {} }
    });
    return true;
  }

  /* 입구 폼을 가로챈다 — 아이디가 비었고 코드가 있으면 서버 검증으로 보낸다.
     앱이 submit 을 먼저 막는 경우가 있어 캡처 단계의 click 까지 함께 잡는다. */
  function install(opts) {
    opts = opts || {};
    submit.opts = opts;
    document.addEventListener("click", function (ev) {
      var b = ev.target && ev.target.closest ? ev.target.closest('button[type="submit"], #gateGo, form button, input[type="submit"]') : null;
      if (!b) return;
      var form = b.form || (b.closest ? b.closest("form") : null) || document.querySelector("#gateForm");
      if (!form || form.hasAttribute("data-admin-skip")) return;
      ensureField(form);
      submit(form, ev);
    }, true);
    document.addEventListener("submit", function (ev) {
      var form = ev.target;
      if (!form || form.tagName !== "FORM") return;
      if (form.hasAttribute("data-admin-skip")) return;
      ensureField(form);
      submit(form, ev);
    }, true);
    /* 입구가 나중에 그려지는 앱도 있다 — 20초 동안 계속 확인해 한 번만 붙인다 */
    (function watch(n) {
      var form = document.querySelector("#gateForm, form#gateForm, .gate form");
      if (form) ensureField(form);
      if (form && form.querySelector("#gatePasscode")) return;
      if (n <= 0) return;
      setTimeout(function () { watch(n - 1); }, 1000);
    })(20);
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

  global.CPT_ADMIN_ENTRY = { install: install, passcode: passcode, verify: passcode, check: check,
                             enter: enter, enterFriend: enterFriend, device: device, KEYS: KEYS,
                             SESS_KEY: SESS_KEY };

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
