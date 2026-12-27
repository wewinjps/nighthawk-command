/* 🔑 입장 코드 — 지인 모드(무제한 VIP) · 관리자 모드 (2026-12-17 · #47091 · #47236 → 2026-12-18 v2)
 *
 *  · 앱 입구에서 **아이디를 비우고 비밀번호(또는 🔑 입장 코드 칸)에 코드만** 넣으면,
 *    앱은 일반 로그인 대신 서버 `/api/auth/passcode` 로 코드를 보내 검증받는다.
 *      - 지인 코드  → 서버가 그 기기 전용 지인 계정(friend_xxxxxxxx)을 만들거나 찾아
 *                     무제한(VIP) 세션 토큰을 준다. 관리자 자격은 0(관리자 패널·서버 제어 불가).
 *      - 관리자 코드 → 서버가 관리자 세션 토큰을 준다(가입 없이 관리자 모드).
 *  · 보안: 코드 원문·해시는 프론트에 없다. 판정은 전부 서버(브루트포스 잠금 포함)가 한다.
 *  · 비밀번호 칸이 없는 입구(닉네임·이메일만 받는 앱)에만 '🔑 입장 코드' 칸을 만들어 붙인다.
 *
 *  ⚠️ 2026-12-17 핫픽스 (#47236) — 입장 코드 칸은 **로그인·가입 입구 안에만** 붙인다.
 *     ① AI 채팅 입력창(#chatInput)·에이전트 입력창(#agentInput)·커맨드센터(#cmdInput)처럼
 *        대화·지시를 받는 폼에는 절대 붙이지 않는다(입력창이 반토막 나던 원인).
 *     ② 이미 로그인했거나 관리자 모드(adm-ok)·지인 모드(vip-mode)면 아무것도 주입하지 않는다.
 *     ③ 입구 판정은 화이트리스트(#gateForm·#loginForm·.gate-form·[data-gate]·게이트 화면 안)로만 한다.
 *
 *  ⚠️ 2026-12-18 v2 — 지인 모드는 그 자리에서 VIP 무제한(앱별 credits.setVip + vip.passKey)을 켜고,
 *     같은 기기에 남은 관리자 토큰은 지운다. 관리자 모드만 관리자 패널로 간다.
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
  var AUTH_KEY = "cpt.auth.v1";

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
    /* 순서 주의: 계정 증표(AUTH_KEY)를 먼저 심어야 계정 네임스페이스(cpt.a.<id>.*)가 켜진 뒤에
       세션·VIP 패스가 그 계정 공간에 들어간다(캡틴 AI store-ns.js). */
    try { localStorage.setItem(AUTH_KEY, JSON.stringify({ token: tok, id: acc.id || "", nick: acc.nick || "지인", vip: true, plan: "friend", at: Date.now() })); } catch (e) {}
    try { localStorage.setItem(SESS_KEY, JSON.stringify({ token: tok, exp: exp, mode: "friend", vip: true, id: acc.id || "" })); } catch (e) {}
    try {
      var userKey = (C.storage && C.storage.user) || "cpt.user.v1";
      localStorage.setItem(userKey, JSON.stringify({ nick: acc.nick || "지인", at: Date.now(), vip: true }));
    } catch (e) {}
    /* 지인 모드 = VIP 무제한 — 앱마다 다른 VIP 패스 키(C.vip.passKey)와 크레딧 원장에 바로 반영한다.
       관리자 자격은 0 — 관리자 토큰·패널은 절대 켜지 않는다. */
    try {
      var vk = (C.vip && C.vip.passKey) || "";
      if (vk) localStorage.setItem(vk, "1");
      if (global.CPT_CREDITS && global.CPT_CREDITS.setVip) global.CPT_CREDITS.setVip(true);
      if (global.CPT_VIP && global.CPT_VIP.paint) global.CPT_VIP.paint();
      global.dispatchEvent(new Event("cpt:vip"));
    } catch (e) {}
    /* 같은 기기에 남아 있던 관리자 자격은 지운다 — 지인 모드에서 관리자 패널이 열리면 안 된다 */
    try {
      var rawDel = (global.CPT_NS && global.CPT_NS.rawDel) ? global.CPT_NS.rawDel : function (k) { try { localStorage.removeItem(k); } catch (e2) {} };
      rawDel(KEYS.token);
      ["cpt.adm.tok.v1", "dbg.adm.tok.v1", "ngt.adm.tok.v1", "dwn.adm.tok.v1", "fth.adm.tok.v1",
       "cpt.adm.sess.v1", "dbg.adm.sess.v1", "ngt.adm.sess.v1", "dwn.adm.sess.v1", "fth.adm.sess.v1"]
        .forEach(function (k) {
          try { sessionStorage.removeItem(k); } catch (e3) {}
          try { rawDel(k); } catch (e4) {}
        });
    } catch (e) {}
    try {
      var pre = String((C.storage && C.storage.user) || "cpt.user.v1").split(".")[0] || "cpt";
      sessionStorage.setItem(pre + ".boot.done.v1", "1"); sessionStorage.setItem(pre + ".intro.skip.v1", "1");
      sessionStorage.setItem("cpt.boot.done.v1", "1"); sessionStorage.setItem("cpt.intro.skip.v1", "1");
    } catch (e) {}
    try { document.body.classList.add("vip-mode", "friend-mode"); document.body.classList.remove("adm-ok", "admin"); } catch (e) {}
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

  /* ══ 입구 가드 (#47236) ══════════════════════════════════════════════
     입장 코드 칸은 '로그인·가입 입구'에만 붙는다. 대화·지시 입력창에는 절대 붙이지 않는다. */

  /* 입구로 인정하는 것 — 이름이 분명한 로그인·가입 폼, 또는 입구 화면 안에 있는 폼 */
  var GATE_SEL = [
    "#gateForm", "form.gate-form", "#loginForm", "form#loginForm",
    "#signupForm", "form#signupForm", "#authForm", "form#authForm",
    "form[data-gate]", "[data-gate] form",
    ".gate form", ".gate-form", ".gate-card form", ".gate-screen form",
    "#introGate form", "#authModal form", "#loginModal form", "#signupModal form"
  ].join(", ");

  /* 입구가 될 수 없는 폼 — 채팅·에이전트·커맨드센터·검색·문의 등 대화형 입력을 담고 있으면 제외 */
  var NEVER_SEL = [
    "textarea",
    "[contenteditable]", '[contenteditable="true"]',
    "#chatInput", "#agentInput", "#cmdInput", "#chatForm", "#agentForm", "#cmdForm",
    ".chat-input-row", ".composer", "#composer", "[data-composer]", ".cmd-input", ".cmd-form",
    ".support-form", "#supportForm", "#adminMsg"
  ].join(", ");
  var NEVER_NAME = /chat|agent|composer|prompt|messag|send|cmd|command|support|search|reply|comment|keyword|question|inquir|content|editor/i;
  var GATE_NAME = /gate|login|sign[-_ ]?in|sign[-_ ]?up|signup|auth|passcode|access|enter/i;

  function nameOf(el) {
    if (!el) return "";
    var cls = typeof el.className === "string" ? el.className : "";
    return ((el.id || "") + " " + cls).trim();
  }

  /* 이미 들어온 상태인가 — 로그인·지인·관리자 모드면 아무것도 주입하지 않는다 */
  function signedIn() {
    try {
      var b = document.body;
      if (b && b.classList && (b.classList.contains("adm-ok") || b.classList.contains("vip-mode") || b.classList.contains("friend-mode"))) return true;
      if (token()) return true;
      if (localStorage.getItem(KEYS.token)) return true;
      var s = localStorage.getItem(SESS_KEY);
      if (s) { try { if (JSON.parse(s).token) return true; } catch (e) { return true; } }
      var a = localStorage.getItem(AUTH_KEY);
      if (a) { try { if (JSON.parse(a).token) return true; } catch (e) {} }
    } catch (e) {}
    return false;
  }

  function isGate(form) {
    if (!form || form.tagName !== "FORM") return false;
    if (form.hasAttribute("data-admin-skip")) return false;
    if (NEVER_NAME.test(nameOf(form))) return false;                 /* 채팅·지시 계열 이름이면 입구가 아니다 */
    try { if (form.querySelector(NEVER_SEL)) return false; } catch (e) {}  /* 대화형 입력(긴 글 입력)이 있으면 입구가 아니다 */
    try { if (form.matches(GATE_SEL)) return true; } catch (e) {}
    try { if (form.closest("#introGate, .gate, .gate-screen, .gate-card, #authModal, #loginModal, #signupModal, #gateWrap")) return true; } catch (e) {}
    return GATE_NAME.test(nameOf(form));
  }

  /* 잘못 붙은 칸 청소 — 입구가 아닌 폼(특히 채팅창)에 남아 있는 🔑 입장 코드 칸을 지운다 */
  function cleanup() {
    var boxes = document.querySelectorAll(".gate-passcode, #gatePasscode");
    for (var i = 0; i < boxes.length; i++) {
      var el = boxes[i];
      var box = el.classList && el.classList.contains("gate-passcode") ? el : (el.closest ? el.closest(".gate-passcode") : null);
      var host = (box || el).closest ? (box || el).closest("form") : null;
      if (!box || !host || !isGate(host) || signedIn()) { try { (box || el).parentNode.removeChild(box || el); } catch (e) {} }
    }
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

  /* 비밀번호 칸이 없는 입구(닉네임·이메일만) — 🔑 입장 코드 칸을 만들어 붙인다.
     ⚠️ 입구 폼 안에서만. 채팅·에이전트·커맨드센터 폼에는 절대 붙이지 않는다. */
  function ensureField(form) {
    if (!isGate(form)) return null;                       /* ← 핵심 가드 (#47236) */
    if (signedIn()) return null;                          /* 이미 들어왔으면 주입 금지 */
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
    if (!isGate(form)) return false;                      /* ← 핵심 가드 (#47236) */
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

  /* ══ 🚪 관리자 입구 버튼 (2026-12-27) ══════════════════════════════════════
     로그인·가입 입구(폼)가 없는 앱 — ?adm=1·로고 5탭으로만 열리던 운영자 콘솔 — 에
     첫 화면에 작은 🔑 버튼을 띄운다.
       · window.CCADM.open 이 있으면 → 그 콘솔의 잠금창(#capAdmPw)을 그대로 띄운다.
       · 창이 CPT_ADMIN_OPEN(서버 토큰을 받는 관리자 훅)을 열어 두었으면 → 코드 1회 입력 →
         서버 /api/auth/passcode 검증 → 그 훅으로 관리자 모드를 바로 연다(재입력·?adm=1 없음).
     자격 판정은 여전히 서버 또는 앱 자체 해시가 한다 — 버튼은 입구만 연다. */
  var DOOR_ID = "admDoor";
  function appSlug() {
    try { return (String(global.location.pathname || "/").split("/").filter(Boolean)[0]) || "app"; } catch (e) { return "app"; }
  }
  function doorKind() {
    try {
      if (global.CPT_ADMIN_DOOR === false || global.CPT_ADMIN_DOOR === "off") return "";
      if (global.CCADM && typeof global.CCADM.open === "function") return "ccadm";
      if (typeof global.CPT_ADMIN_OPEN === "function") return "hook";
      if (typeof global.openAdmin === "function" || typeof global.enterAdmin === "function" || typeof global.ADMIN_OPEN === "function") return "hook";
    } catch (e) {}
    return "";
  }
  function gateShowing() {
    try {
      var f = document.querySelector("#gateForm, form.gate-form, #loginForm, [data-gate]");
      if (f && visible(f)) return true;
      var gp = document.querySelector("#gatePasscode");
      if (gp && visible(gp)) return true;
    } catch (e) {}
    return false;
  }
  function adminActive() {
    try {
      if (/[?&]adm=1(?:&|$)/.test(String(global.location.search || ""))) return true;
      var b = document.body;
      if (b && b.classList && (b.classList.contains("adm-ok") || b.classList.contains("admin") || b.classList.contains("admin-mode"))) return true;
      if (document.documentElement.getAttribute("data-admin") === "1") return true;
      var c = document.getElementById("admChip"); if (c && visible(c)) return true;
      if (global.CCADM && typeof global.CCADM.isOpen === "function") { try { if (global.CCADM.isOpen()) return true; } catch (e2) {} }
    } catch (e) {}
    return false;
  }
  function doorCss() {
    if (document.getElementById("admDoorCss")) return;
    var st = document.createElement("style");
    st.id = "admDoorCss";
    st.textContent =
      "#admDoor{position:fixed;left:10px;bottom:calc(76px + env(safe-area-inset-bottom,0px));z-index:8000;width:42px;height:42px;" +
      "border-radius:50%;border:1px solid rgba(243,192,92,.6);background:rgba(18,14,7,.82);color:#f3c05c;font-size:18px;line-height:1;" +
      "display:flex;align-items:center;justify-content:center;box-shadow:0 6px 18px rgba(0,0,0,.35);cursor:pointer;padding:0;" +
      "-webkit-tap-highlight-color:transparent}" +
      "#admDoor:active{transform:translateY(1px)}" +
      "#admDoorModal{position:fixed;inset:0;z-index:8500;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.58);padding:20px}" +
      "#admDoorModal .adm-door-card{width:100%;max-width:330px;border-radius:16px;padding:16px;background:#14110b;color:#f4ead3;" +
      "border:1px solid rgba(243,192,92,.45);box-shadow:0 20px 60px rgba(0,0,0,.5);" +
      "font-family:Pretendard,-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Malgun Gothic',sans-serif}" +
      "#admDoorModal h3{margin:0 0 4px;font-size:16px;color:#f3c05c}" +
      "#admDoorModal p{margin:0 0 10px;font-size:12px;opacity:.8;line-height:1.6}" +
      "#admDoorModal input{width:100%;box-sizing:border-box;padding:11px 12px;border-radius:10px;border:1px solid rgba(243,192,92,.4);" +
      "background:rgba(0,0,0,.35);color:#fff;font-size:17px;letter-spacing:.25em;text-align:center;font-family:inherit}" +
      "#admDoorModal .adm-door-acts{display:flex;gap:8px;margin-top:10px}" +
      "#admDoorModal button{flex:1;padding:11px;border-radius:10px;border:1px solid rgba(243,192,92,.5);font-size:14px;" +
      "font-weight:800;cursor:pointer;font-family:inherit}" +
      "#admDoorMsg{min-height:16px;margin:8px 0 0;font-size:12px;color:#ff8a8a}";
    (document.head || document.documentElement).appendChild(st);
  }
  function openDoorModal() {
    if (document.getElementById("admDoorModal")) return;
    doorCss();
    var wrap = document.createElement("div");
    wrap.id = "admDoorModal";
    wrap.innerHTML = '<form class="adm-door-card" data-admin-skip="1">' +
      '<h3>🔑 관리자 입장</h3>' +
      '<p>관리자 코드를 넣으면 바로 관리자 모드로 들어갑니다.</p>' +
      '<input id="admDoorPw" type="password" inputmode="numeric" autocomplete="off" maxlength="24" placeholder="입장 코드" aria-label="관리자 코드">' +
      '<div id="admDoorMsg"></div>' +
      '<div class="adm-door-acts"><button type="button" id="admDoorCancel">닫기</button>' +
      '<button type="button" id="admDoorGo" style="background:#f3c05c;color:#1a1203">입장</button></div></form>';
    document.body.appendChild(wrap);
    var inp = wrap.querySelector("#admDoorPw"), msg = wrap.querySelector("#admDoorMsg"), go = wrap.querySelector("#admDoorGo");
    function close() { try { wrap.parentNode.removeChild(wrap); } catch (e) {} }
    function goDoor() {
      var code = String(inp.value || "").trim();
      if (code.length < 6) { msg.textContent = "입장 코드를 넣어 주세요."; return; }
      msg.textContent = "확인 중…";
      go.disabled = true;
      passcode(code, appSlug()).then(function (r) {
        var j = (r && r.body) || {};
        if (r.status === 200 && j.ok && j.mode === "admin" && j.token) {
          close();
          enter({ gotoAdm: false, app: appSlug() }, j.token, j.expires_in);
          return;
        }
        if (r.status === 200 && j.ok && j.mode === "friend") { close(); enterFriend(j, {}); return; }
        go.disabled = false;
        msg.textContent = (j && j.error) || "입장 코드가 맞지 않습니다.";
      });
    }
    go.addEventListener("click", goDoor);
    inp.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); goDoor(); } });
    wrap.querySelector("#admDoorCancel").addEventListener("click", close);
    wrap.addEventListener("click", function (e) { if (e.target === wrap) close(); });
    setTimeout(function () { try { inp.focus(); } catch (e) {} }, 60);
  }
  function injectDoor(kind) {
    if (document.getElementById(DOOR_ID)) return;
    doorCss();
    var b = document.createElement("button");
    b.id = DOOR_ID; b.type = "button"; b.setAttribute("aria-label", "관리자 입장"); b.title = "관리자 입장";
    b.textContent = "🔑";
    b.addEventListener("click", function (ev) {
      ev.preventDefault(); ev.stopPropagation();
      if (kind === "ccadm") { try { global.CCADM.open(); } catch (e) {} return; }
      openDoorModal();
    });
    document.body.appendChild(b);
  }

  /* 입구 폼을 가로챈다 — 아이디가 비었고 코드가 있으면 서버 검증으로 보낸다.
     앱이 submit 을 먼저 막는 경우가 있어 캡처 단계의 click 까지 함께 잡는다.
     ⚠️ 입구(isGate) 폼에서만 동작한다 — 채팅·지시 입력창의 전송 버튼은 건드리지 않는다. */
  function install(opts) {
    opts = opts || {};
    submit.opts = opts;

    document.addEventListener("click", function (ev) {
      var b = ev.target && ev.target.closest ? ev.target.closest('button[type="submit"], #gateGo, form button, input[type="submit"]') : null;
      if (!b) return;
      var form = b.form || (b.closest ? b.closest("form") : null) || null;
      if (!isGate(form)) return;                          /* ← 핵심 가드 (#47236) */
      ensureField(form);
      submit(form, ev);
    }, true);

    document.addEventListener("submit", function (ev) {
      var form = ev.target;
      if (!form || form.tagName !== "FORM") return;
      if (!isGate(form)) return;                          /* ← 핵심 가드 (#47236) */
      ensureField(form);
      submit(form, ev);
    }, true);

    /* 입구가 나중에 그려지는 앱도 있다 — 20초 동안 입구만 확인해 한 번만 붙인다.
       입구가 끝내 보이지 않는 앱(자동 VIP 등)에는 8초 뒤 관리자 입구 버튼(🔑)을 띄운다. */
    var sawGate = false;
    (function watch(n) {
      cleanup();
      var showing = gateShowing();
      if (showing) sawGate = true;
      if (!signedIn()) {
        var form = document.querySelector("#gateForm, form.gate-form, #loginForm, [data-gate]");
        if (form && isGate(form)) ensureField(form);
      }
      if (n <= 12 && !sawGate && !document.getElementById(DOOR_ID) && !adminActive()) {
        var dk = doorKind();
        if (dk) injectDoor(dk);
      }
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

  /* 지금 이 기기의 입장 모드 — "admin" | "friend" | null (화면·검증용, 자격 판정은 서버가 한다) */
  function mode() {
    try {
      if (localStorage.getItem(KEYS.token)) return "admin";
      if (document.body && document.body.classList && document.body.classList.contains("adm-ok")) return "admin";
      var a = JSON.parse(localStorage.getItem(AUTH_KEY) || "null");
      if (a && a.token && a.vip) return "friend";
      if (document.body && document.body.classList &&
          (document.body.classList.contains("vip-mode") || document.body.classList.contains("friend-mode"))) return "friend";
    } catch (e) {}
    return null;
  }

  global.CPT_ADMIN_ENTRY = { install: install, passcode: passcode, verify: passcode, check: check,
                             enter: enter, enterFriend: enterFriend, device: device, KEYS: KEYS,
                             SESS_KEY: SESS_KEY, isGate: isGate, signedIn: signedIn, cleanup: cleanup, mode: mode,
                             door: injectDoor, doorKind: doorKind };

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
