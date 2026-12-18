/* 믿음 AI — 대표님 전용 관리자 모드 (?adm=1)
 *
 * 지켜야 할 선
 *  · 일반 주소에서는 이 파일이 아무 화면도 만들지 않는다(먼저 return). 관리자 버튼·문구·DOM 은 ?adm=1 에서만.
 *  · PIN 원문(6자리)은 이 파일에도 저장소 어디에도 두지 않는다.
 *    솔트 + PBKDF2-SHA-256(20만 회) 해시만 비교하고, WebCrypto 가 없는 화면은
 *    솔트 + 반복 SHA-256(3,000회) 값과 비교한다. 오입력 5회 → 15분 잠금.
 *  · 관리자 API(통계·공지·수리 큐)는 서버가 PIN 해시로 발급한 12시간 토큰을 쓴다.
 *    PIN 은 인증 직후 메모리에서 지우고, 토큰만 sessionStorage(탭 단위)에 둔다.
 *  · 무제한 라이선스 키 원문을 JS 에 박지 않는다 — 키는 tools/issue_key.py 가 발행하고 원장에는 해시만.
 *  · 여기서 보이는 크레딧 무제한(∞)은 이 기기 화면·실행에만 적용된다. 서버 정산·과금은 서버가 따로 판단한다.
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};

  var SEC = {
    salt: "ccv3.captain.adm.9d2e4b7f1a63c508",
    iter: 200000,
    iterJs: 3000,
    hash: "8263e1096254489984b2cf2b5c77482d0b849c0d8e29188fa95c005978fb3f73",
    hashJs: "c2c142beda713210627266a73771cf19a7901eb200e19b9a48c236ebdc807998"
  };
  var MAX_FAILS = 5;
  var LOCK_MS = 15 * 60 * 1000;
  var K_AUTH = "fth.adm.auth.v1";
  var K_SESS = "fth.adm.sess.v1";
  var K_TOK = "fth.adm.tok.v1";
  var SESSION_MS = 12 * 3600 * 1000;
  var BASE = (C.live && C.live.base) || "https://donjul-api.onrender.com";

  var active = false;
  var tab = "status";
  var els = {};
  var original = null;
  var pinMem = "";                 // 인증 직후 아주 짧게만 쓰고 지운다
  var errLog = [];
  var noticeDraft = null;

  function $(id) { return document.getElementById(id); }

  function requested() {
    try { return new URLSearchParams(global.location.search).get("adm") === "1"; }
    catch (e) { return /[?&]adm=1(?:&|$)/.test(global.location.search); }
  }

  function readJson(store, key, dflt) {
    try {
      var v = global[store].getItem(key);
      return v ? JSON.parse(v) : dflt;
    } catch (e) { return dflt; }
  }
  function writeJson(store, key, val) {
    try { global[store].setItem(key, JSON.stringify(val)); } catch (e) {}
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }

  /* ── 오입력 잠금 ───────────────────────────────────────────────── */
  function authState() {
    var a = readJson("localStorage", K_AUTH, { fails: 0, lockUntil: 0 });
    if (a.lockUntil && Date.now() >= a.lockUntil) {
      a = { fails: 0, lockUntil: 0 };
      writeJson("localStorage", K_AUTH, a);
    }
    return a;
  }
  function authFail() {
    var a = authState();
    a.fails = (a.fails || 0) + 1;
    if (a.fails >= MAX_FAILS) a.lockUntil = Date.now() + LOCK_MS;
    writeJson("localStorage", K_AUTH, a);
    return a;
  }
  function authReset() { writeJson("localStorage", K_AUTH, { fails: 0, lockUntil: 0 }); }
  function lockLeft() {
    var a = authState();
    return a.lockUntil ? Math.max(0, a.lockUntil - Date.now()) : 0;
  }

  /* ── 해시 ─────────────────────────────────────────────────────── */
  function toHex(buf) {
    return Array.prototype.map.call(new Uint8Array(buf), function (b) {
      return ("0" + b.toString(16)).slice(-2);
    }).join("");
  }
  function sha256hex(str) {
    var enc = new TextEncoder().encode(str);
    return global.crypto.subtle.digest("SHA-256", enc).then(toHex);
  }
  function hashJs(pw) {
    var x = SEC.salt + "|" + String(pw == null ? "" : pw);
    var i = 0;
    function step() {
      if (i++ >= SEC.iterJs) return x;
      return sha256hex(x).then(function (h) { x = h; return step(); });
    }
    return step();
  }
  function hashPbk(pw) {
    var enc = new TextEncoder();
    return global.crypto.subtle
      .importKey("raw", enc.encode(String(pw == null ? "" : pw)), "PBKDF2", false, ["deriveBits"])
      .then(function (k) {
        return global.crypto.subtle.deriveBits(
          { name: "PBKDF2", salt: enc.encode(SEC.salt), iterations: SEC.iter, hash: "SHA-256" }, k, 256);
      })
      .then(toHex);
  }
  function verify(pw) {
    if (lockLeft() > 0) return Promise.resolve(false);
    if (global.crypto && global.crypto.subtle && global.crypto.subtle.deriveBits) {
      return hashPbk(pw).then(function (h) { return h === SEC.hash; },
        function () { return hashJs(pw).then(function (h) { return h === SEC.hashJs; }); });
    }
    return hashJs(pw).then(function (h) { return h === SEC.hashJs; });
  }

  /* ── 세션 ─────────────────────────────────────────────────────── */
  function sessionValid() {
    var s = readJson("sessionStorage", K_SESS, null);
    return !!(s && s.exp && Date.now() < s.exp);
  }
  function setSession() { writeJson("sessionStorage", K_SESS, { at: Date.now(), exp: Date.now() + SESSION_MS }); }
  function clearSession() {
    try { global.sessionStorage.removeItem(K_SESS); global.sessionStorage.removeItem(K_TOK); } catch (e) {}
  }
  function token() {
    var t = readJson("sessionStorage", K_TOK, null);
    if (!t || !t.exp || Date.now() > t.exp) return "";
    return t.token || "";
  }

  /* ── 관리자 API ───────────────────────────────────────────────── */
  function api(path, opts) {
    opts = opts || {};
    var headers = { "Content-Type": "application/json" };
    var tok = token();
    if (tok) headers["X-Admin-Token"] = tok;
    else if (pinMem) headers["X-Admin-Pin"] = pinMem;
    return fetch(BASE + "/api/captain" + path, {
      method: opts.method || "GET",
      headers: headers,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      cache: "no-store"
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        j.__status = r.status;
        return j;
      });
    }).catch(function (e) {
      return { ok: false, error: "네트워크 오류 — " + ((e && e.message) || "연결 실패"), __status: 0 };
    });
  }

  function getLogin() {
    if (token() || pinMem) return Promise.resolve(true);
    return Promise.resolve(false);
  }

  /* ── 화면 스타일 ─────────────────────────────────────────────── */
  var CSS = [
    ".adm-lock{position:fixed;inset:0;z-index:9000;display:flex;align-items:center;justify-content:center;padding:18px;background:rgba(4,8,20,.82);backdrop-filter:blur(6px)}",
    ".adm-lock[hidden]{display:none}",
    ".adm-card{width:min(380px,100%);border:1px solid rgba(243,192,92,.45);border-radius:20px;padding:22px 20px;background:linear-gradient(180deg,#101a38,#0a1024);box-shadow:0 24px 60px rgba(0,0,0,.55);color:#eef2fb;font-family:inherit;text-align:center}",
    ".adm-card .crown{font-size:30px;line-height:1;margin-bottom:6px}",
    ".adm-card h2{font-size:19px;margin:0 0 4px;color:#f3c05c}",
    ".adm-card p.sub{font-size:12.5px;color:#9aa7c4;margin:0 0 14px;line-height:1.5}",
    ".adm-pin{width:100%;box-sizing:border-box;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.06);color:#fff;border-radius:12px;padding:13px 14px;font-size:22px;letter-spacing:.5em;text-align:center;font-family:inherit;outline:none}",
    ".adm-pin:focus{border-color:rgba(243,192,92,.7);box-shadow:0 0 0 3px rgba(243,192,92,.14)}",
    ".adm-msg{min-height:17px;font-size:12.5px;margin:9px 0 12px;color:#9aa7c4;line-height:1.45}",
    ".adm-msg.bad{color:#ffb4ad}.adm-msg.good{color:#9fe9d7}",
    ".adm-row{display:flex;gap:8px}",
    ".adm-btn{border:0;border-radius:12px;padding:11px 10px;font-size:12.5px;font-weight:800;font-family:inherit;cursor:pointer;flex:1}",
    ".adm-btn.go{background:linear-gradient(180deg,#f3c05c,#d99b2b);color:#241703}",
    ".adm-btn.ghost{background:rgba(255,255,255,.08);color:#dfe6f5;border:1px solid rgba(255,255,255,.16)}",
    ".adm-btn:disabled{opacity:.55;cursor:default}",
    ".adm-foot{font-size:11px;color:#7684a3;margin:12px 0 0;line-height:1.5}",
    "#admChip{display:inline-flex;align-items:center;gap:5px;font-size:11.5px;font-weight:800;color:#241703;background:linear-gradient(180deg,#f7d287,#e2ac3c);border:1px solid rgba(243,192,92,.8);border-radius:999px;padding:5px 9px;white-space:nowrap;cursor:pointer;font-family:inherit}",
    "#admChip .x{font-size:11px;line-height:1;opacity:.7;margin-left:2px}",
    "#admPanel{position:fixed;right:14px;top:70px;z-index:8500;width:min(440px,calc(100vw - 24px));max-height:min(82vh,720px);overflow:auto;border:1px solid rgba(243,192,92,.42);border-radius:16px;background:linear-gradient(180deg,#0f1934,#0a1024);box-shadow:0 22px 60px rgba(0,0,0,.6);color:#eef2fb;font-family:inherit;padding:14px}",
    "#admPanel[hidden]{display:none}",
    "#admPanel h3{font-size:14px;margin:0 0 2px;color:#f3c05c}",
    "#admPanel .who{font-size:11px;color:#8fa0c2;margin:0 0 10px}",
    ".adm-tabs{display:flex;flex-wrap:wrap;gap:5px;margin:0 0 10px}",
    ".adm-tabs button{flex:0 0 auto;border:1px solid rgba(255,255,255,.14);background:rgba(255,255,255,.05);color:#cdd7ee;border-radius:999px;padding:6px 10px;font-size:11.5px;font-weight:800;font-family:inherit;cursor:pointer}",
    ".adm-tabs button.on{background:linear-gradient(180deg,#f3c05c,#d99b2b);color:#241703;border-color:rgba(243,192,92,.8)}",
    ".adm-line{display:flex;justify-content:space-between;gap:10px;font-size:12px;padding:6px 0;border-top:1px solid rgba(255,255,255,.08)}",
    ".adm-line b{font-weight:700;color:#cdd7ee}.adm-line span{color:#9fe9d7;font-weight:800;text-align:right}",
    ".adm-line span.off{color:#9aa7c4;font-weight:600}",
    ".adm-acts{display:flex;flex-wrap:wrap;gap:6px;margin:11px 0 2px}",
    ".adm-acts .adm-btn{flex:0 0 auto;font-size:11.5px;padding:9px 11px;border-radius:10px}",
    "#admOut{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11px;line-height:1.55;white-space:pre-wrap;word-break:break-all;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.1);border-radius:10px;padding:9px;margin:10px 0 0;color:#cdd7ee;max-height:260px;overflow:auto}",
    "#admOut[hidden]{display:none}",
    ".adm-field{margin:8px 0}",
    ".adm-field label{display:block;font-size:11px;color:#9aa7c4;font-weight:800;margin-bottom:4px}",
    ".adm-field input,.adm-field textarea,.adm-field select{width:100%;box-sizing:border-box;background:rgba(4,8,20,.6);color:#eef2fb;border:1px solid rgba(255,255,255,.16);border-radius:10px;padding:9px 10px;font-family:inherit;font-size:12.5px;outline:none}",
    ".adm-field textarea{min-height:88px;resize:vertical;line-height:1.6}",
    ".adm-table{width:100%;border-collapse:collapse;font-size:11.5px;margin:6px 0 2px}",
    ".adm-table th,.adm-table td{border-top:1px solid rgba(255,255,255,.09);padding:5px 4px;text-align:left}",
    ".adm-table th{color:#8fa0c2;font-weight:800}.adm-table td.n{text-align:right;color:#9fe9d7;font-weight:800}",
    ".adm-h{font-size:11.5px;font-weight:900;color:#f3c05c;margin:12px 0 2px;letter-spacing:.02em}",
    ".adm-note{font-size:10.5px;color:#7684a3;line-height:1.5;margin:6px 0 0}",
    ".adm-langbox{border:1px solid rgba(255,255,255,.12);border-radius:10px;padding:8px;margin:6px 0}",
    ".adm-langbox h5{font-size:11px;margin:0 0 5px;color:#9fe9d7}",
    ".adm-langbox input,.adm-langbox textarea{width:100%;box-sizing:border-box;background:rgba(4,8,20,.6);color:#eef2fb;border:1px solid rgba(255,255,255,.13);border-radius:8px;padding:6px 8px;font-family:inherit;font-size:11.5px;margin-bottom:4px}",
    ".adm-langbox textarea{min-height:60px;resize:vertical;line-height:1.5}",
    "#admToast{position:fixed;left:50%;bottom:24px;transform:translate(-50%,20px);z-index:9600;max-width:min(420px,calc(100vw - 28px));background:linear-gradient(180deg,#173a2b,#0f2620);color:#e8fff6;border:1px solid rgba(94,214,168,.5);border-radius:14px;padding:12px 14px;font-size:12.5px;font-weight:800;line-height:1.5;box-shadow:0 18px 40px rgba(0,0,0,.55);opacity:0;pointer-events:none;transition:opacity .22s ease,transform .22s ease;text-align:center}",
    "#admToast.on{opacity:1;transform:translate(-50%,0)}",
    "#admToast.bad{background:linear-gradient(180deg,#3a1a1a,#261010);border-color:rgba(255,140,130,.5);color:#ffe9e6}",
    ".adm-diagbox{margin:10px 0 0}",
    ".adm-diagbox textarea{width:100%;box-sizing:border-box;min-height:170px;max-height:300px;resize:vertical;background:rgba(4,8,20,.75);color:#dfe6f5;border:1px solid rgba(243,192,92,.35);border-radius:10px;padding:9px 10px;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:10.5px;line-height:1.5;white-space:pre-wrap;word-break:break-word;overflow:auto}",
    ".adm-rxbox{margin:10px 0 0;border:1px solid rgba(243,192,92,.4);border-radius:12px;padding:10px;background:rgba(243,192,92,.06)}",
    ".adm-rxbox .adm-h{margin:0 0 3px}",
    ".adm-rxbox .adm-note{margin:0 0 7px;color:#c9d3ea;font-size:11px;line-height:1.5}",
    ".adm-rxbox textarea{width:100%;box-sizing:border-box;min-height:120px;max-height:300px;resize:vertical;background:rgba(4,8,20,.75);color:#dfe6f5;border:1px solid rgba(255,255,255,.18);border-radius:10px;padding:9px 10px;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11.5px;line-height:1.5}",
    ".adm-rxbox textarea:focus{outline:none;border-color:rgba(243,192,92,.7)}",
    ".adm-rxacts{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 0}",
    ".adm-rxacts .adm-btn{flex:0 0 auto;font-size:11.5px;padding:9px 11px;border-radius:10px}",
    ".adm-rxresult{margin:9px 0 0;font-size:11.5px;line-height:1.55;color:#dfe6f5}",
    ".adm-rxresult .adm-rxres{border:1px solid rgba(255,255,255,.12);border-radius:10px;padding:8px 9px;margin:0 0 6px;background:rgba(4,8,20,.45)}",
    ".adm-rxresult .t{font-weight:800;color:#f3c05c;font-size:11.5px;overflow-wrap:anywhere}",
    ".adm-rxresult .b{color:#9aa7c4;font-size:10.5px;margin-top:3px;overflow-wrap:anywhere;white-space:pre-wrap}",
    ".adm-rxresult .a{color:#9fe9d7;font-size:10.5px;margin-top:2px;overflow-wrap:anywhere;white-space:pre-wrap}",
    ".adm-rxresult .w{color:#ffb4ad;font-weight:800;margin-top:6px;overflow-wrap:anywhere}",
    ".adm-rxresult .ok{color:#9fe9d7;font-weight:800}",
    ".adm-rxresult .pk{display:inline-block;margin-top:6px;border:1px solid rgba(94,214,168,.5);border-radius:9px;padding:7px 10px;background:rgba(94,214,168,.14);color:#c9ffe9;font-size:11.5px;font-weight:800;cursor:pointer;font-family:inherit}",
    "@media (max-width:480px){#admChip{position:fixed;right:10px;bottom:calc(64px + env(safe-area-inset-bottom,0px));z-index:79;padding:7px 11px;font-size:11px;box-shadow:0 10px 24px rgba(0,0,0,.5)}#admChip .t{display:inline}}",
    "@media (max-width:480px){#admPanel{left:4px;right:4px;width:auto;max-width:calc(100vw - 8px);max-height:calc(100dvh - 74px)}}",
    "@media (max-width:900px){#admChip{padding:4px 7px;font-size:10.5px}#admPanel{top:62px;right:6px;left:6px;width:auto}}"
  ].join("");

  function style() {
    if ($("admStyle")) return;
    var st = document.createElement("style");
    st.id = "admStyle";
    st.textContent = CSS;
    document.head.appendChild(st);
  }

  /* ── 잠금 화면 ───────────────────────────────────────────────── */
  function buildLock() {
    var box = document.createElement("div");
    box.className = "adm-lock";
    box.id = "admLock";
    box.innerHTML =
      '<div class="adm-card" role="dialog" aria-modal="true" aria-label="관리자 모드">' +
        '<div class="crown" aria-hidden="true">👑</div>' +
        '<h2>관리자 모드</h2>' +
        '<p class="sub">대표님 전용 구역입니다.<br>6자리 PIN 을 입력하세요.</p>' +
        '<input class="adm-pin" id="admPin" type="password" inputmode="numeric" pattern="[0-9]*" maxlength="6" autocomplete="off" placeholder="••••••" aria-label="관리자 PIN 6자리">' +
        '<div class="adm-msg" id="admMsg"></div>' +
        '<div class="adm-row">' +
          '<button class="adm-btn ghost" type="button" id="admCancel">닫기</button>' +
          '<button class="adm-btn go" type="button" id="admGo">열기</button>' +
        '</div>' +
        '<p class="adm-foot">오입력 5회 → 15분 잠금 · PIN 은 해시로만 대조합니다.</p>' +
      '</div>';
    document.body.appendChild(box);
    els.lock = box;
    els.pin = $("admPin");
    els.msg = $("admMsg");
    els.go = $("admGo");
    els.cancel = $("admCancel");

    els.pin.addEventListener("input", function () {
      els.pin.value = String(els.pin.value || "").replace(/[^0-9]/g, "").slice(0, 6);
    });
    els.pin.addEventListener("keydown", function (e) { if (e.key === "Enter") submit(); });
    els.go.addEventListener("click", submit);
    els.cancel.addEventListener("click", closeLock);
    setTimeout(function () { try { els.pin.focus(); } catch (e) {} }, 90);
  }

  var ticking = null;
  function msg(text, kind) {
    if (!els.msg) return;
    els.msg.textContent = text || "";
    els.msg.className = "adm-msg" + (kind ? " " + kind : "");
  }

  function showLockCountdown() {
    clearInterval(ticking);
    if (!els.go) return;
    if (!lockLeft()) { els.go.disabled = false; els.pin.disabled = false; return; }
    els.go.disabled = true;
    els.pin.disabled = true;
    function paint() {
      var s = Math.ceil(lockLeft() / 1000);
      if (s <= 0) {
        clearInterval(ticking);
        els.go.disabled = false;
        els.pin.disabled = false;
        els.pin.value = "";
        msg("잠금이 풀렸습니다. 다시 입력해 주세요.", "good");
        try { els.pin.focus(); } catch (e) {}
        return;
      }
      msg("오입력 5회 — " + Math.floor(s / 60) + "분 " + ("0" + (s % 60)).slice(-2) + "초 뒤에 다시 시도할 수 있습니다.", "bad");
    }
    paint();
    ticking = setInterval(paint, 1000);
  }

  function getTokenWithPin(pw) {
    return fetch(BASE + "/api/captain/session", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Admin-Pin": pw },
      body: "{}",
      cache: "no-store"
    }).then(function (r) { return r.json().catch(function () { return {}; }); })
      .then(function (j) {
        if (j && j.ok && j.token) {
          writeJson("sessionStorage", K_TOK, { token: j.token, exp: (j.exp || 0) * 1000 });
          return true;
        }
        return false;
      })
      .catch(function () { return false; });
  }

  function submit() {
    if (!els.pin || els.go.disabled) return;
    if (lockLeft() > 0) { showLockCountdown(); return; }
    var pw = String(els.pin.value || "");
    if (!/^[0-9]{6}$/.test(pw)) { msg("6자리 숫자를 입력해 주세요.", "bad"); return; }
    els.go.disabled = true;
    msg("확인 중…");
    verify(pw).then(function (ok) {
      if (!ok) {
        var a = authFail();
        els.pin.value = "";
        if (a.lockUntil) { showLockCountdown(); return; }
        msg("PIN 이 맞지 않습니다. (" + a.fails + "/" + MAX_FAILS + ")", "bad");
        els.go.disabled = false;
        try { els.pin.focus(); } catch (e) {}
        return;
      }
      authReset();
      pinMem = pw;
      return getTokenWithPin(pw).then(function () {
        pinMem = "";
        setSession();
        msg("확인되었습니다.", "good");
        els.pin.value = "";
        activate();
      });
    }).catch(function () {
      msg("확인하지 못했습니다. 새로고침 후 다시 시도해 주세요.", "bad");
      if (els.go) els.go.disabled = false;
    });
  }

  function closeLock() {
    clearInterval(ticking);
    if (els.lock) els.lock.hidden = true;
    if (!active) {
      try {
        var u = new URL(global.location.href);
        u.searchParams.delete("adm");
        global.history.replaceState(null, "", u.pathname + (u.search || "") + u.hash);
      } catch (e) {}
    }
  }

  /* ── 크레딧·체험 제한 패치 ─────────────────────────────────────── */
  function patchCredits() {
    var CR = global.CPT_CREDITS;
    if (!CR || original) return;
    original = { spend: CR.spend, refund: CR.refund, unlimited: CR.unlimited, balance: CR.balance };
    CR.spend = function () {
      if (active) return true;
      return original.spend.apply(CR, arguments);
    };
    CR.refund = function () {
      if (active) return CR.get();
      return original.refund.apply(CR, arguments);
    };
    CR.unlimited = function () {
      if (active) return true;
      return original.unlimited ? original.unlimited.call(CR) : false;
    };
    CR.balance = function () {
      if (active) return Infinity;
      return original.balance.call(CR);
    };
  }

  function unpatchCredits() {
    var CR = global.CPT_CREDITS;
    if (!CR || !original) return;
    CR.spend = original.spend;
    CR.refund = original.refund;
    CR.unlimited = original.unlimited;
    CR.balance = original.balance;
    original = null;
  }

  /* ── 배지 ─────────────────────────────────────────────────────── */
  function buildChip() {
    if ($("admChip")) return;
    var chip = document.createElement("button");
    chip.type = "button";
    chip.id = "admChip";
    chip.title = "관리자 모드 — 눌러서 대시보드";
    chip.innerHTML = '<span aria-hidden="true">👑</span><span class="t"> 관리자 모드</span><span class="x" id="admChipX" title="관리자 모드 종료">✕</span>';
    var tools = document.querySelector(".topbar .tools") || document.querySelector(".topbar-inner") || document.body;
    var narrow = false;
    try { narrow = global.matchMedia("(max-width:480px)").matches; } catch (e) {}
    /* 폰: 상단바가 이미 꽉 차 있어 배지를 넣으면 페이지 폭이 늘어나고,
       상단바의 backdrop-filter 때문에 position:fixed 도 상단바 기준이 된다 → body 에 띄운다. */
    if (narrow) document.body.appendChild(chip);
    else tools.insertBefore(chip, tools.firstChild);
    chip.addEventListener("click", function (e) {
      if (e.target && e.target.id === "admChipX") { e.stopPropagation(); deactivate(); return; }
      togglePanel();
    });
    els.chip = chip;
  }

  /* ── 패널 ─────────────────────────────────────────────────────── */
  function buildPanel() {
    if ($("admPanel")) return;
    var box = document.createElement("div");
    box.id = "admPanel";
    box.hidden = true;
    box.innerHTML =
      '<h3>👑 관리자 모드</h3>' +
      '<p class="who">대표님 전용 대시보드 · ?adm=1 에서만 열립니다</p>' +
      '<div class="adm-tabs">' +
        '<button type="button" data-tab="status">상태</button>' +
        '<button type="button" data-tab="repair">🔧 자체수리</button>' +
        '<button type="button" data-tab="upgrade">🚀 업글</button>' +
        '<button type="button" data-tab="pickle">🥒 피클수리</button>' +
        '<button type="button" data-tab="stats">📊 유저·결제</button>' +
        '<button type="button" data-tab="notice">📢 공지</button>' +
      '</div>' +
      '<div id="admPane"></div>' +
      '<div class="adm-acts"><button class="adm-btn go" type="button" id="admExit">관리자 종료</button></div>';
    document.body.appendChild(box);
    els.panel = box;

    Array.prototype.forEach.call(box.querySelectorAll("[data-tab]"), function (b) {
      b.addEventListener("click", function () { setTab(b.getAttribute("data-tab")); });
    });
    $("admExit").addEventListener("click", deactivate);
  }

  function setTab(name) {
    tab = name;
    Array.prototype.forEach.call(els.panel.querySelectorAll("[data-tab]"), function (b) {
      b.classList.toggle("on", b.getAttribute("data-tab") === name);
    });
    var pane = $("admPane");
    pane.innerHTML = paneHtml(name);
    bindPane(name);
  }

  function togglePanel() {
    if (!els.panel) return;
    els.panel.hidden = !els.panel.hidden;
    if (!els.panel.hidden) setTab(tab);
  }

  function planInfo() {
    var p = readJson("localStorage", (C.storage && C.storage.plan) || "fth.plan.v1", null);
    if (!p || !p.plan) return { text: "미등록", off: true };
    return { text: String(p.plan).toUpperCase() + (p.credits ? " · " + p.credits + " 크레딧" : ""), off: false };
  }

  function paneHtml(name) {
    if (name === "repair") {
      return '<div class="adm-h">🔧 자체 수리 모드</div>' +
        '<p class="adm-note">AI 게이트웨이·브라우저 실행기·활성키 원장·서비스워커·로컬 크레딧을 차례로 확인하고, 안전하게 고칠 수 있는 것은 바로 고칩니다.</p>' +
        '<div class="adm-acts"><button class="adm-btn go" type="button" id="admRepairAll">원클릭 진단·복구</button></div>' +
        '<pre id="admOut" hidden></pre>';
    }
    if (name === "upgrade") {
      return '<div class="adm-h">🚀 업글 모드</div>' +
        '<div class="adm-line"><b>앱 버전</b><span id="upVer">—</span></div>' +
        '<div class="adm-line"><b>서비스워커 캐시</b><span id="upCache">—</span></div>' +
        '<div class="adm-line"><b>설치 실행(PWA)</b><span id="upStandalone">—</span></div>' +
        '<div class="adm-line"><b>최신 배포본</b><span id="upRemote">—</span></div>' +
        '<div class="adm-acts">' +
          '<button class="adm-btn ghost" type="button" id="admUpCheck">최신 설정 동기화 점검</button>' +
          '<button class="adm-btn ghost" type="button" id="admUpNow">캐시 비우고 새 버전 받기</button>' +
        '</div>' +
        '<div class="adm-h">최근 업그레이드 이력</div>' +
        '<pre id="admOut" hidden></pre>';
    }
    if (name === "pickle") {
      return '<div class="adm-h">🥒 피클 수리 모드</div>' +
        '<p class="adm-note">자체 수리로 안 되는 장애·요청을 로그와 함께 저장해 피클에게 넘깁니다. 저장된 건은 피클이 1시간 감시에서도 확인합니다.</p>' +
        '<div class="adm-field"><label for="pkReason">증상·요청</label><textarea id="pkReason" placeholder="예) 브라우저 작업이 40초에서 멈춥니다. 어제까지 됐습니다."></textarea></div>' +
        '<div class="adm-field"><label><input type="checkbox" id="pkLogs" checked style="width:auto;margin-right:6px">진단 정보 자동 첨부(버전·UA·자가진단·최근 오류)</label></div>' +
        '<div class="adm-acts">' +
          '<button class="adm-btn go" type="button" id="admPkSend">피클에게 넘기기</button>' +
          '<button class="adm-btn ghost" type="button" id="admPkCopy">리포트 복사</button>' +
          '<button class="adm-btn ghost" type="button" id="admPkList">미해결 보기</button>' +
        '</div>' +
        '<pre id="admOut" hidden></pre>';
    }
    if (name === "stats") {
      return '<div class="adm-h">📊 나라별 유저 · 연령대 · 결제</div>' +
        '<p class="adm-note" id="stHead">통계를 불러오는 중…</p>' +
        '<div class="adm-acts"><button class="adm-btn ghost" type="button" id="admStRefresh">통계 새로고침</button></div>' +
        '<div id="stBody"></div>';
    }
    if (name === "notice") {
      return '<div class="adm-h">📢 공지사항 작성 (7개 언어)</div>' +
        '<div class="adm-line"><b>현재 공지</b><span id="ntState">—</span></div>' +
        '<div class="adm-field"><label for="ntTitle">제목 (한국어)</label><input id="ntTitle" maxlength="120" placeholder="예) 믿음 AI 정식 오픈"></div>' +
        '<div class="adm-field"><label for="ntBody">본문 (한국어)</label><textarea id="ntBody" maxlength="1200" placeholder="예) 지시 한 줄로 문서 결과물을 끝까지 만들어 드립니다."></textarea></div>' +
        '<div class="adm-acts">' +
          '<button class="adm-btn go" type="button" id="ntTranslate">7개 언어 번역 &amp; 미리보기</button>' +
          '<button class="adm-btn ghost" type="button" id="ntOff">공지 내리기</button>' +
        '</div>' +
        '<div id="ntPreview"></div>' +
        '<pre id="admOut" hidden></pre>';
    }
    var plan = planInfo();
    var hasKey = false;
    try { hasKey = !!localStorage.getItem("fth.license.v1"); } catch (e) {}
    return '<div class="adm-h">상태</div>' +
      '<div class="adm-line"><b>5일 체험 제한</b><span>해제 · 무제한</span></div>' +
      '<div class="adm-line"><b>크레딧</b><span>∞ 무제한</span></div>' +
      '<div class="adm-line"><b>플랜</b><span class="' + (plan.off ? "off" : "") + '">' + esc(plan.text) + '</span></div>' +
      '<div class="adm-line"><b>활성키</b><span class="' + (hasKey ? "" : "off") + '">' + (hasKey ? "등록됨 (원문은 표시하지 않음)" : "미등록") + '</span></div>' +
      '<div class="adm-line"><b>운영 API</b><span id="admApiState">' + (token() || pinMem ? "인증됨" : "PIN 재인증 필요") + '</span></div>' +
      '<div class="adm-line"><b>앱 버전</b><span>v' + esc(C.version || "?") + ' · ' + esc(C.build || "") + '</span></div>' +
      '<div class="adm-acts">' +
        '<button class="adm-btn ghost" type="button" id="admHealth">🩺 자가진단</button>' +
        '<button class="adm-btn ghost" type="button" id="admEngine">⚙️ 엔진 상태</button>' +
        '<button class="adm-btn ghost" type="button" id="admWorker">🖥️ 브라우저 서버</button>' +
        '<button class="adm-btn go" type="button" id="admDiagExport">🩺 ChatGPT 진단 복사</button>' +
      '</div>' +
      '<div class="adm-rxbox" id="admRxBox">' +
        '<div class="adm-h">🤖 ChatGPT 처방 붙여넣기 · 수리 실행</div>' +
        '<p class="adm-note">ChatGPT에게 진단 리포트를 주고 받은 답변을 아래에 붙여넣으세요.</p>' +
        '<textarea id="admRxText" spellcheck="false" maxlength="20000" aria-label="ChatGPT 처방 붙여넣기" placeholder="ChatGPT 가 준 답변 전체를 그대로 붙여넣으세요. (예: 429 쿨다운 복구, 가중치 최적화, Self-Test …)"></textarea>' +
        '<div class="adm-rxacts">' +
          '<button class="adm-btn go" type="button" id="admRxRun">🔧 처방 검증 및 수리 실행</button>' +
          '<button class="adm-btn ghost" type="button" id="admRxClear">지우기</button>' +
        '</div>' +
        '<div class="adm-rxresult" id="admRxResult" hidden></div>' +
      '</div>' +
      '<div class="adm-diagbox" id="admDiagExportBox" hidden>' +
        '<div class="adm-h">🩺 ChatGPT 진단 리포트 · 폰에 붙여넣기</div>' +
        '<p class="adm-note">위 버튼을 누르면 서버가 <b>오로라 전체 관제탑 종합 진단 리포트</b>(20개 앱 · 1~6공장 · 무료 Provider 12종 · Router 3.0 · RAM · DB · Queue · Self-Test 8종 · 최근 복구 이력 + 이 화면의 앱/서버 진단)를 만들어 클립보드에 넣습니다. 폰 ChatGPT 에 그대로 붙여넣으면 원인 분석과 <b>최소 수정 패치안</b>을 받습니다. API 키 원문·비밀번호·금고 비밀값·개인정보·고객 대화는 담기지 않습니다.</p>' +
        '<textarea id="admDiagExportText" readonly spellcheck="false" aria-label="ChatGPT 진단 리포트 미리보기" placeholder="리포트를 만들면 여기에 표시됩니다."></textarea>' +
        '<div class="adm-acts">' +
          '<button class="adm-btn ghost" type="button" id="admDiagSelect">전체 선택</button>' +
          '<button class="adm-btn ghost" type="button" id="admDiagCopyAgain">다시 복사</button>' +
        '</div>' +
      '</div>' +
      '<pre id="admOut" hidden></pre>';
  }

  function bindPane(name) {
    function on(id, fn) { var el = $(id); if (el) el.addEventListener("click", fn); }
    if (name === "status") {
      on("admHealth", health);
      on("admEngine", engine);
      on("admWorker", worker);
      on("admDiagExport", diagExport);
      on("admDiagSelect", diagSelectAll);
      on("admDiagCopyAgain", diagExportCopy);
      on("admRxRun", rxRun);
      on("admRxClear", rxClear);
      try {
        var rxTa = $("admRxText");
        if (rxTa) {
          if (rxDraft) rxTa.value = rxDraft;
          rxTa.addEventListener("input", function () { rxDraft = rxTa.value; });
        }
        if (rxLast) rxRender(rxLast);
      } catch (e) {}
      if (lastReport) diagBox(true, lastReport);
    }
    if (name === "repair") on("admRepairAll", repairAll);
    if (name === "upgrade") {
      on("admUpCheck", upgradeCheck);
      on("admUpNow", upgradeNow);
      upgradePaint();
      upgradeHistory();
    }
    if (name === "pickle") {
      on("admPkSend", pickleSend);
      on("admPkCopy", pickleCopy);
      on("admPkList", pickleList);
    }
    if (name === "stats") {
      on("admStRefresh", statsLoad);
      statsLoad();
    }
    if (name === "notice") {
      on("ntTranslate", noticeTranslate);
      on("ntOff", noticeOff);
      noticeStatus();
      if (noticeDraft) noticeRenderPreview(noticeDraft);
    }
  }

  function out(text) {
    var el = $("admOut");
    if (!el) return;
    el.hidden = !text;
    el.textContent = text || "";
  }

  /* ── 진단 도구 ───────────────────────────────────────────────── */
  function health() {
    out("자가진단 실행 중…");
    var app = global.CPT_APP;
    if (!app || typeof app.health !== "function") { out("자가진단 모듈을 찾지 못했습니다."); return; }
    var h;
    try { h = app.health(); } catch (e) { out("자가진단 실패: " + (e && e.message)); return; }
    var bad = (h.checks || []).filter(function (c) { return !c.ok; });
    out("자가진단 " + (h.ok ? "✅ 전체 통과" : "⚠️ " + bad.length + "건 실패") + "  (" + h.at + ")\n\n" +
      (h.checks || []).map(function (c) {
        return (c.ok ? "✅ " : "❌ ") + c.name + (c.detail ? "  — " + c.detail : "");
      }).join("\n"));
  }

  function engine() {
    out("엔진 상태 확인 중…");
    fetch(C.api.status, { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        var lines = ["게이트 " + (j.gate ? "✅" : "❌") + " · ok " + (j.ok ? "✅" : "❌") + " · " + (j.at || "")];
        (j.engines || []).forEach(function (e) {
          lines.push((e.ready ? "✅ " : "❌ ") + e.id + " — " + (e.label || "") + "\n     " + (e.models || []).join(", "));
        });
        if (j.hedge && j.hedge.learned) {
          lines.push("\n가장 빠른 길(학습):");
          j.hedge.learned.slice(0, 3).forEach(function (l) { lines.push("  · " + l.engine + " — " + l.ms + "ms / " + l.samples + "회"); });
        }
        out(lines.join("\n"));
      })
      .catch(function (e) { out("엔진 상태를 읽지 못했습니다: " + (e && e.message)); });
  }

  function worker() {
    out("브라우저 실행 서버 확인 중… (무료 서버는 잠들면 30~60초)");
    fetch("https://captain-browser.onrender.com/health", { cache: "no-store" })
      .then(function (r) { return r.text(); })
      .then(function (t) { out("브라우저 서버 응답:\n" + t.slice(0, 600)); })
      .catch(function (e) { out("브라우저 서버 응답 없음: " + (e && e.message)); });
  }

  /* ── 🔧 자체 수리 ─────────────────────────────────────────────── */
  function repairAll() {
    var lines = [];
    var fixed = 0;
    function add(ok, label, detail) {
      lines.push((ok ? "✅ " : "⚠️ ") + label + (detail ? "  — " + detail : ""));
      out(lines.join("\n"));
    }
    out("진단을 시작합니다…");
    var t0 = Date.now();

    Promise.resolve()
      .then(function () {
        return fetch(C.api.warm, { cache: "no-store" })
          .then(function (r) { add(r.ok, "AI 게이트웨이 워밍업", "HTTP " + r.status + " · " + (Date.now() - t0) + "ms"); })
          .catch(function (e) { add(false, "AI 게이트웨이 워밍업", (e && e.message) || "연결 실패"); });
      })
      .then(function () {
        return fetch(C.api.status, { cache: "no-store" })
          .then(function (r) { return r.json(); })
          .then(function (j) {
            var ready = (j.engines || []).filter(function (e) { return e.ready; }).map(function (e) { return e.id; });
            add(!!ready.length, "AI 엔진", ready.length ? "사용 가능 " + ready.join("·") : "응답 엔진 없음");
          })
          .catch(function (e) { add(false, "AI 엔진", (e && e.message) || "실패"); });
      })
      .then(function () {
        return fetch("https://captain-browser.onrender.com/health", { cache: "no-store" })
          .then(function (r) { add(r.ok, "브라우저 실행기", "HTTP " + r.status); })
          .catch(function (e) { add(false, "브라우저 실행기", "잠들었거나 연결 실패 — 앱에서 첫 실행 시 깨어납니다"); });
      })
      .then(function () {
        return fetch("data/licenses.json", { cache: "no-store" })
          .then(function (r) { return r.json(); })
          .then(function (j) {
            var n = (j.codes || []).length;
            add(Array.isArray(j.codes), "활성키 원장", n + "건 (해시만 저장)");
          })
          .catch(function (e) { add(false, "활성키 원장", (e && e.message) || "읽지 못함"); });
      })
      .then(function () {
        var ok = true;
        try { ok = global.CPT_CREDITS.integrityOk(); } catch (e) { ok = false; }
        add(ok, "로컬 크레딧 무결성", ok ? "정상" : "변조 흔적 — 앱의 자가 격리 정책을 따릅니다(강제 초기화하지 않음)");
      })
      .then(function () {
        var h = global.CPT_APP && global.CPT_APP.health ? global.CPT_APP.health() : null;
        if (!h) return add(false, "앱 자가진단", "모듈 없음");
        var bad = (h.checks || []).filter(function (c) { return !c.ok; });
        add(h.ok, "앱 자가진단", h.ok ? "전체 통과" : bad.length + "건 실패: " + bad.slice(0, 3).map(function (c) { return c.name; }).join(","));
      })
      .then(function () {
        /* 서비스워커·캐시 복구 — 지금 배포본과 다른 옛 캐시를 지우고 새 버전을 받게 한다 */
        if (!("serviceWorker" in navigator)) return add(false, "서비스워커", "지원하지 않는 브라우저");
        return navigator.serviceWorker.getRegistration().then(function (reg) {
          var had = !!reg;
          return fetch("sw.js", { cache: "no-store" }).then(function (r) { return r.text(); }).then(function (txt) {
            var m = /var CACHE = "([^"]+)"/.exec(txt);
            var want = m ? m[1] : "";
            return caches.keys().then(function (keys) {
              var stale = keys.filter(function (k) { return k !== want; });
              return Promise.all(stale.map(function (k) { return caches.delete(k); }))
                .then(function () {
                  if (stale.length) fixed += stale.length;
                  add(true, "캐시 정리", stale.length ? "옛 캐시 " + stale.length + "개 삭제 · 현재 " + want : "정리할 캐시 없음 · 현재 " + want);
                  if (!had) return navigator.serviceWorker.register("sw.js").then(function () { fixed++; add(true, "서비스워커", "새로 등록"); })
                    .catch(function () { add(false, "서비스워커", "등록 실패"); });
                  return reg.update().then(function () { add(true, "서비스워커", "업데이트 확인 완료"); })
                    .catch(function () { add(false, "서비스워커", "업데이트 확인 실패"); });
                });
            });
          });
        }).catch(function (e) { add(false, "서비스워커", (e && e.message) || "실패"); });
      })
      .then(function () {
        /* 화면 잠금이 남아 있으면 풀어 준다(관리자 모드에서만) */
        var lm = $("lockModal");
        if (lm && lm.classList.contains("open")) { lm.hidden = true; lm.classList.remove("open"); fixed++; add(true, "화면 잠금", "잠금 모달 닫음"); }
        document.body.classList.remove("is-locked");
        try { global.dispatchEvent(new Event("cpt:admin")); } catch (e) {}
        add(true, "마무리", "복구 " + fixed + "건 · " + Math.round((Date.now() - t0) / 1000) + "초");
      })
      .catch(function (e) { add(false, "진단 중단", (e && e.message) || "오류"); });
  }

  /* ── 🚀 업글 모드 ─────────────────────────────────────────────── */
  function upgradePaint() {
    var ver = $("upVer"), cache = $("upCache"), st = $("upStandalone"), remote = $("upRemote");
    if (ver) ver.textContent = "v" + (C.version || "?") + " · " + (C.build || "");
    if (st) {
      var standalone = false;
      try { standalone = global.matchMedia("(display-mode: standalone)").matches || global.navigator.standalone === true; } catch (e) {}
      st.textContent = standalone ? "설치 앱으로 실행 중" : "브라우저 탭";
    }
    if (remote) remote.textContent = "확인 전";
    fetch("sw.js", { cache: "no-store" })
      .then(function (r) { return r.text(); })
      .then(function (t) {
        var m = /var CACHE = "([^"]+)"/.exec(t);
        if (cache) cache.textContent = m ? m[1] : "알 수 없음";
      })
      .catch(function () { if (cache) cache.textContent = "읽지 못함"; });
  }

  function upgradeHistory() {
    out("최근 이력을 읽는 중…");
    fetch("CHANGELOG.md", { cache: "no-store" })
      .then(function (r) { return r.text(); })
      .then(function (t) {
        var heads = [];
        t.split("\n").forEach(function (line) {
          var m = /^##\s+(.+)$/.exec(line.trim());
          if (m && heads.length < 6) heads.push("· " + m[1]);
        });
        out(heads.length ? "최근 업그레이드 이력\n" + heads.join("\n") : "이력을 찾지 못했습니다.");
      })
      .catch(function (e) { out("이력을 읽지 못했습니다: " + (e && e.message)); });
  }

  function upgradeCheck() {
    out("최신 배포본과 비교하는 중…");
    Promise.all([
      fetch("js/config.js", { cache: "no-store" }).then(function (r) { return r.text(); }),
      fetch("sw.js", { cache: "no-store" }).then(function (r) { return r.text(); })
    ]).then(function (res) {
      var cfg = res[0] || "", sw = res[1] || "";
      var mv = /version:\s*"([^"]+)"/.exec(cfg);
      var mb = /build:\s*"([^"]+)"/.exec(cfg);
      var mc = /var CACHE = "([^"]+)"/.exec(sw);
      var rv = mv ? mv[1] : "", rb = mb ? mb[1] : "";
      var remote = $("upRemote");
      if (remote) remote.textContent = (rv ? "v" + rv + " · " + rb : "확인 불가");
      var same = rv === String(C.version || "");
      var lines = [
        "내 화면   v" + (C.version || "?") + " · " + (C.build || ""),
        "배포본    v" + (rv || "?") + " · " + (rb || ""),
        "SW 캐시   " + (mc ? mc[1] : "?"),
        "",
        same ? "✅ 최신 배포본과 같습니다. 별도 업그레이드가 필요 없습니다."
             : "⚠️ 배포본이 더 새롭습니다 — 「캐시 비우고 새 버전 받기」를 누르세요."
      ];
      out(lines.join("\n"));
    }).catch(function (e) { out("비교하지 못했습니다: " + (e && e.message)); });
  }

  function upgradeNow() {
    out("캐시를 비우고 새 버전을 받는 중…");
    var jobs = [];
    try { jobs.push(caches.keys().then(function (ks) { return Promise.all(ks.map(function (k) { return caches.delete(k); })); })); } catch (e) {}
    try {
      jobs.push(navigator.serviceWorker.getRegistrations().then(function (rs) {
        return Promise.all(rs.map(function (r) { return r.unregister(); }));
      }));
    } catch (e) {}
    Promise.all(jobs).then(function () {
      out("캐시·서비스워커를 초기화했습니다. 새 버전으로 새로고침합니다…");
      var u = new URL(global.location.href);
      u.searchParams.set("v", String(Date.now()).slice(-6));
      setTimeout(function () { global.location.replace(u.toString()); }, 700);
    }).catch(function (e) { out("초기화하지 못했습니다: " + (e && e.message)); });
  }

  /* ── 🥒 피클 수리 ─────────────────────────────────────────────── */
  function diagBundle() {
    var h = null;
    try { h = global.CPT_APP && global.CPT_APP.health ? global.CPT_APP.health() : null; } catch (e) {}
    var plan = planInfo();
    return {
      version: "v" + (C.version || "?") + " · " + (C.build || ""),
      url: global.location.href.split("?")[0] + "?adm=1",
      ua: navigator.userAgent,
      online: navigator.onLine,
      lang: navigator.language,
      tz: (function () { try { return Intl.DateTimeFormat().resolvedOptions().timeZone; } catch (e) { return ""; } })(),
      plan: plan.text,
      key_registered: (function () { try { return !!localStorage.getItem("fth.license.v1"); } catch (e) { return false; } })(),
      credits: (function () { try { return global.CPT_CREDITS.get().credits; } catch (e) { return null; } })(),
      locked: (function () { try { return global.CPT_CREDITS.locked(); } catch (e) { return null; } })(),
      health: h ? { ok: h.ok, failed: (h.checks || []).filter(function (c) { return !c.ok; }).map(function (c) { return c.name; }) } : null,
      sw: "serviceWorker" in navigator ? (navigator.serviceWorker.controller ? "controlled" : "not-controlling") : "unsupported",
      recent_errors: errLog.slice(-8),
      at: new Date().toISOString()
    };
  }

  function pickleSend() {
    var reason = ($("pkReason") && $("pkReason").value || "").trim();
    if (reason.length < 4) { out("증상을 4자 이상 적어 주세요."); return; }
    var withLogs = $("pkLogs") ? $("pkLogs").checked : true;
    var logs = withLogs ? diagBundle() : {};
    out("피클에게 넘기는 중…");
    api("/issues", { method: "POST", body: { reason: reason, kind: "admin-repair", logs: logs, version: C.version, ua: navigator.userAgent } })
      .then(function (j) {
        if (j.ok) {
          out("✅ 접수됨 — 접수번호 " + j.id + "\n저장 시각 " + j.at + "\n피클이 확인하면 처리 결과를 알려 드립니다.");
          var t = $("pkReason"); if (t) t.value = "";
        } else {
          out("⚠️ 넘기지 못했습니다 — " + (j.error || ("HTTP " + j.__status)) +
            (j.__status === 401 ? "\n(관리자 인증이 만료됐습니다. 관리자 모드를 다시 열어 PIN 을 넣어 주세요.)" : ""));
        }
      });
  }

  function pickleCopy() {
    var reason = ($("pkReason") && $("pkReason").value || "").trim();
    var text = "[믿음 AI 피클 수리 요청]\n" + (reason || "(증상 미입력)") + "\n\n" + JSON.stringify(diagBundle(), null, 2);
    var done = function () { out("리포트를 복사했습니다 — 피클 채팅에 붙여 넣으면 됩니다."); };
    try {
      navigator.clipboard.writeText(text).then(done).catch(function () { out(text.slice(0, 1500)); });
    } catch (e) { out(text.slice(0, 1500)); }
  }

  function pickleList() {
    out("미해결 건을 가져오는 중…");
    api("/issues").then(function (j) {
      if (!j.ok) { out("가져오지 못했습니다 — " + (j.error || ("HTTP " + j.__status))); return; }
      if (!j.items || !j.items.length) { out("미해결 건이 없습니다. (" + (j.open || 0) + "건)"); return; }
      var lines = ["미해결 " + j.open + "건 (최근 " + j.items.length + "건)"];
      j.items.forEach(function (it) {
        lines.push("\n[" + it.id + "] " + it.at + " · " + (it.kind || "") + "\n  " + String(it.reason || "").slice(0, 160));
      });
      out(lines.join("\n"));
      var box = $("admOut");
      if (box) {
        var btn = document.createElement("button");
        btn.className = "adm-btn ghost";
        btn.type = "button";
        btn.style.marginTop = "8px";
        btn.textContent = "최근 1건 완료 처리";
        btn.addEventListener("click", function () {
          var id = j.items[j.items.length - 1].id;
          api("/issues/done", { method: "POST", body: { id: id } }).then(function (r) {
            out(r.ok ? "✅ " + id + " 완료 처리했습니다." : "처리하지 못했습니다 — " + (r.error || r.__status));
          });
        });
        box.parentNode.insertBefore(btn, box.nextSibling);
      }
    });
  }

  /* ── 📊 통계 ─────────────────────────────────────────────────── */
  var COUNTRY = {
    KR: "🇰🇷 한국", US: "🇺🇸 미국", JP: "🇯🇵 일본", CN: "🇨🇳 중국", TW: "🇹🇼 대만", HK: "🇭🇰 홍콩",
    SG: "🇸🇬 싱가포르", TH: "🇹🇭 태국", ID: "🇮🇩 인도네시아", PH: "🇵🇭 필리핀", VN: "🇻🇳 베트남",
    MY: "🇲🇾 말레이시아", IN: "🇮🇳 인도", PK: "🇵🇰 파키스탄", BD: "🇧🇩 방글라데시", LK: "🇱🇰 스리랑카",
    NP: "🇳🇵 네팔", MM: "🇲🇲 미얀마", KH: "🇰🇭 캄보디아", LA: "🇱🇦 라오스", MN: "🇲🇳 몽골",
    AU: "🇦🇺 호주", NZ: "🇳🇿 뉴질랜드", GB: "🇬🇧 영국", FR: "🇫🇷 프랑스", DE: "🇩🇪 독일",
    ES: "🇪🇸 스페인", IT: "🇮🇹 이탈리아", NL: "🇳🇱 네덜란드", RU: "🇷🇺 러시아", TR: "🇹🇷 튀르키예",
    CA: "🇨🇦 캐나다", MX: "🇲🇽 멕시코", BR: "🇧🇷 브라질", AE: "🇦🇪 아랍에미리트", SA: "🇸🇦 사우디",
    IL: "🇮🇱 이스라엘", EG: "🇪🇬 이집트", ZA: "🇿🇦 남아공", IR: "🇮🇷 이란", "??": "🌐 미확인"
  };

  function rows(list, labelFn) {
    if (!list || !list.length) return '<tr><td colspan="2" class="adm-note">미수집 / 0명</td></tr>';
    return list.map(function (r) {
      var name = labelFn ? labelFn(r.key) : r.key;
      return "<tr><td>" + esc(name) + '</td><td class="n">' + Number(r.n || 0).toLocaleString() + "</td></tr>";
    }).join("");
  }

  function statsLoad() {
    var head = $("stHead"), body = $("stBody");
    if (!head || !body) return;
    head.textContent = "통계를 불러오는 중…";
    api("/admin-stats").then(function (j) {
      if (!j.ok) {
        head.textContent = j.__status === 401
          ? "관리자 인증이 만료됐습니다 — 관리자 모드를 다시 열어 PIN 을 넣어 주세요."
          : "통계를 불러오지 못했습니다 — " + (j.error || ("HTTP " + j.__status));
        body.innerHTML = "";
        return;
      }
      head.textContent = "집계 시작 " + (j.since || "?") + " · 최근 갱신 " + (j.updated || "?") +
        " · 방문 " + Number(j.visits || 0).toLocaleString() + "회 · 고유 기기 " + Number(j.unique || 0).toLocaleString() + "대";
      var ageSum = (j.ages || []).reduce(function (s, a) { return s + Number(a.n || 0); }, 0);
      var ageRows = (j.ages || []).map(function (a) {
        return "<tr><td>" + esc(a.key) + '</td><td class="n">' + (ageSum ? Number(a.n || 0).toLocaleString() : "—") + "</td></tr>";
      }).join("");
      var pay = j.pay || {};
      body.innerHTML =
        '<div class="adm-h">나라별 접속</div>' +
        '<table class="adm-table"><tbody>' + rows(j.countries, function (k) { return COUNTRY[k] || k; }) + "</tbody></table>" +
        '<div class="adm-h">언어</div>' +
        '<table class="adm-table"><tbody>' + rows(j.langs) + "</tbody></table>" +
        '<div class="adm-h">연령대 (선택·익명)</div>' +
        (ageSum ? "" : '<p class="adm-note">아직 연령대를 고른 사용자가 없습니다 — 미수집 / 0명(추정으로 채우지 않습니다)</p>') +
        '<table class="adm-table"><tbody>' + ageRows + "</tbody></table>" +
        '<div class="adm-h">결제 진행</div>' +
        '<table class="adm-table"><tbody>' +
          '<tr><td>결제 버튼 클릭</td><td class="n">' + Number(pay.clicks_total || 0).toLocaleString() + "</td></tr>" +
          (pay.clicks || []).map(function (c) {
            return "<tr><td>· " + esc(c.key) + '</td><td class="n">' + Number(c.n || 0).toLocaleString() + "</td></tr>";
          }).join("") +
          '<tr><td>활성키 인증 성공</td><td class="n">' + Number(pay.key_ok || 0).toLocaleString() + "</td></tr>" +
          '<tr><td>확인된 매출</td><td class="n">$' + Number(pay.revenue_usd || 0).toFixed(2) + "</td></tr>" +
        "</tbody></table>" +
        '<p class="adm-note">' + esc(pay.revenue_note || "") + "<br>" + esc(j.storage_note || "") + "</p>" +
        '<div class="adm-h">일별 방문</div>' +
        '<table class="adm-table"><tbody>' + rows(j.days) + "</tbody></table>";
    });
  }

  /* ── 📢 공지 ─────────────────────────────────────────────────── */
  function noticeStatus() {
    var el = $("ntState");
    if (!el) return;
    el.textContent = "확인 중…";
    fetch(BASE + "/api/captain/notice", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        el.textContent = j.active ? "게시 중 · " + (j.at || "") : "내려간 상태";
        el.className = j.active ? "" : "off";
      })
      .catch(function () { el.textContent = "확인하지 못했습니다"; el.className = "off"; });
  }

  function noticeTranslate() {
    var title = ($("ntTitle") && $("ntTitle").value || "").trim();
    var body = ($("ntBody") && $("ntBody").value || "").trim();
    if (title.length < 2 || body.length < 2) { out("제목과 본문을 입력해 주세요."); return; }
    out("7개 언어로 번역하는 중… (무료 엔진, 보통 3~10초)");
    api("/notice", { method: "POST", body: { action: "translate", title: title, body: body } })
      .then(function (j) {
        if (!j.ok) {
          out("⚠️ 번역하지 못했습니다 — " + (j.error || ("HTTP " + j.__status)) +
            "\n아래 번역 칸을 직접 채워 발행할 수도 있습니다.");
          noticeRenderPreview({ source: { title: title, body: body }, languages: {} });
          return;
        }
        noticeDraft = j;
        out("✅ 7개 언어 번역 완료 · 엔진 " + (j.model || "") + "\n내용을 확인·수정한 뒤 「공지 발행」을 누르세요.");
        noticeRenderPreview(j);
      });
  }

  function noticeRenderPreview(draft) {
    var box = $("ntPreview");
    if (!box) return;
    var langs = (draft && draft.languages) || {};
    var src = (draft && draft.source) || {};
    var order = ["ko", "en", "ja", "zh", "es", "fr", "de"];
    var names = { ko: "한국어", en: "English", ja: "日本語", zh: "中文", es: "Español", fr: "Français", de: "Deutsch" };
    box.innerHTML = '<div class="adm-h">미리보기 · 발행 전 확인</div>' +
      order.map(function (l) {
        var it = langs[l] || (l === "ko" ? { title: src.title || "", body: src.body || "" } : { title: "", body: "" });
        return '<div class="adm-langbox"><h5>' + names[l] + ' (' + l + ')</h5>' +
          '<input data-nt="' + l + '-t" value="' + esc(it.title || "") + '" placeholder="제목">' +
          '<textarea data-nt="' + l + '-b" placeholder="본문">' + esc(it.body || "") + '</textarea>' +
          "</div>";
      }).join("") +
      '<div class="adm-acts"><button class="adm-btn go" type="button" id="ntPublish">공지 발행 (7개 언어)</button></div>';
    var pb = $("ntPublish");
    if (pb) pb.addEventListener("click", noticePublish);
  }

  function noticePublish() {
    var langs = {};
    ["ko", "en", "ja", "zh", "es", "fr", "de"].forEach(function (l) {
      var t = document.querySelector('[data-nt="' + l + '-t"]');
      var b = document.querySelector('[data-nt="' + l + '-b"]');
      langs[l] = { title: t ? t.value.trim() : "", body: b ? b.value.trim() : "" };
    });
    var missing = Object.keys(langs).filter(function (l) { return !langs[l].title || !langs[l].body; });
    if (missing.length) { out("아직 비어 있는 언어가 있습니다: " + missing.join(", ")); return; }
    out("공지를 발행하는 중…");
    api("/notice", { method: "POST", body: { action: "publish", languages: langs, source: (noticeDraft && noticeDraft.source) || {} } })
      .then(function (j) {
        if (j.ok) {
          out("✅ 공지를 발행했습니다 · " + (j.at || "") + "\n일반 사용자 앱에 그 사람의 언어로 상단 배너가 뜹니다.");
          noticeStatus();
          if (global.CPT_LIVE && global.CPT_LIVE.reloadNotice) global.CPT_LIVE.reloadNotice();
        } else {
          out("⚠️ 발행하지 못했습니다 — " + (j.error || ("HTTP " + j.__status)));
        }
      });
  }

  function noticeOff() {
    out("공지를 내리는 중…");
    api("/notice", { method: "POST", body: { action: "off" } })
      .then(function (j) {
        if (j.ok) {
          out("✅ 공지를 내렸습니다. 일반 사용자 화면에서 즉시 사라집니다.");
          noticeStatus();
          if (global.CPT_LIVE && global.CPT_LIVE.reloadNotice) global.CPT_LIVE.reloadNotice();
        } else {
          out("⚠️ 내리지 못했습니다 — " + (j.error || ("HTTP " + j.__status)));
        }
      });
  }

  /* ── 활성화·종료 ─────────────────────────────────────────────── */
  function activate() {
    active = true;
    document.documentElement.setAttribute("data-admin", "1");
    if (els.lock) els.lock.hidden = true;
    buildChip();
    buildPanel();
    patchCredits();
    try { global.dispatchEvent(new Event("cpt:admin")); } catch (e) {}
  }

  function deactivate() {
    active = false;
    clearSession();
    pinMem = "";
    unpatchCredits();
    document.documentElement.removeAttribute("data-admin");
    if (els.panel) els.panel.hidden = true;
    if (els.chip && els.chip.parentNode) els.chip.parentNode.removeChild(els.chip);
    els.chip = null;
    try { global.dispatchEvent(new Event("cpt:admin")); } catch (e) {}
  }

  /* ── 🩺 ChatGPT 수리용 진단 리포트 (#47440) ───────────────────────────
   * 서버 /api/admin/diag-export 는 관리자 토큰/PIN 검증을 통과해야만 응답한다.
   * 리포트에는 API 키 원문·비밀번호·금고 비밀값·개인정보·고객 대화가 0건(서버가 익명화 후 잔여검사).
   * 클립보드가 막힌 화면(권한·비보안 컨텍스트)은 미리보기 textarea 전체선택으로 폴백한다. */
  var lastReport = "";

  function swCacheName() {
    return fetch("sw.js", { cache: "no-store" })
      .then(function (r) { return r.text(); })
      .then(function (t) {
        var m = /(?:var|const|let)\s+CACHE\s*=\s*"([^"]+)"/.exec(t);
        return m ? m[1] : "";
      })
      .catch(function () { return ""; });
  }

  function appSlug() {
    try {
      var seg = global.location.pathname.split("/").filter(Boolean);
      return seg.length ? seg[0] : "captain";
    } catch (e) { return "captain"; }
  }

  function diagBox(show, text) {
    var box = $("admDiagExportBox"), ta = $("admDiagExportText");
    if (typeof text === "string") { lastReport = text; if (ta) ta.value = text; }
    if (box) box.hidden = !show;
  }

  function diagSelectAll() {
    var ta = $("admDiagExportText");
    if (!ta || !ta.value) return false;
    try {
      ta.hidden = false;
      ta.focus();
      ta.select();
      ta.setSelectionRange(0, ta.value.length);
      return true;
    } catch (e) { return false; }
  }

  function copyText(text) {
    return new Promise(function (resolve) {
      function manual() {
        if (!diagSelectAll()) { resolve(false); return; }
        var ok = false;
        try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
        resolve(!!ok);
      }
      try {
        if (global.navigator.clipboard && global.navigator.clipboard.writeText) {
          global.navigator.clipboard.writeText(text).then(function () { resolve(true); }, manual);
          return;
        }
      } catch (e) {}
      manual();
    });
  }

  function toast(text, kind) {
    var t = $("admToast");
    if (!t) {
      t = document.createElement("div");
      t.id = "admToast";
      t.setAttribute("role", "status");
      document.body.appendChild(t);
    }
    t.className = "on" + (kind ? " " + kind : "");
    t.textContent = text;
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.className = ""; }, 4600);
  }

  function diagExport() {
    var btn = $("admDiagExport");
    if (btn && btn.disabled) return;
    if (btn) { btn.disabled = true; btn.textContent = "🩺 리포트 만드는 중…"; }
    out("🩺 ChatGPT 수리용 종합 진단 리포트를 만드는 중… (오로라 전체 관제탑 실시간 점검 포함 · 보통 5~20초)\n20개 앱 · 1~6공장 · Provider 12종 · Router·RAM·DB·Self-Test 8종과 서버 상태·모델 리그·최근 실패 단계를 모아 익명화합니다. 키 원문·개인정보는 담기지 않습니다.");
    var symptom = "";
    try { var pk = $("pkReason"); if (pk && pk.value) symptom = String(pk.value).trim().slice(0, 600); } catch (e) {}
    swCacheName().then(function (sw) {
      var q = "?app=" + encodeURIComponent(appSlug()) + "&v=" + encodeURIComponent(C.version || "") +
              "&sw=" + encodeURIComponent(sw || "") + "&probe=1";
      if (symptom) q += "&symptom=" + encodeURIComponent(symptom);
      var headers = {};
      if (token()) headers["X-Admin-Token"] = token();
      else if (pinMem) headers["X-Admin-Pin"] = pinMem;
      return fetch(BASE + "/api/admin/diag-export" + q, { headers: headers, cache: "no-store" })
        .then(function (r) {
          return r.json().catch(function () { return {}; }).then(function (j) { j.__status = r.status; return j; });
        });
    }).then(function (j) {
      if (j && j.ok && j.report_text) {
        diagBox(true, j.report_text);
        return copyText(j.report_text).then(function (copied) {
          var red = j.redactions || {};
          var head = "✅ 진단 리포트 " + String(j.report_chars || j.report_text.length) + "자 · 보안검사 " +
            (red.clean === true ? "통과(민감정보 잔여 0건)" : "확인 필요");
          out(head + "\n" + (copied
            ? "클립보드에 복사했습니다 — 폰 ChatGPT 에 그대로 붙여넣으세요."
            : "클립보드가 막혀 있습니다 — 아래 미리보기를 길게 눌러 전체 선택 후 복사하세요."));
          toast(copied ? "복사 완료! 폰 ChatGPT에 바로 붙여넣으세요."
                       : "복사 권한이 없습니다 — 미리보기에서 전체 선택 후 복사하세요.",
                copied ? "good" : "bad");
        });
      }
      var code = j && j.__status;
      if (code === 401) {
        out("⚠️ 관리자 인증이 만료됐습니다 — 관리자 모드를 다시 열어 PIN 을 넣어 주세요.");
        toast("관리자 인증이 만료됐습니다.", "bad");
      } else if (code === 403) {
        out("⚠️ 이 계정은 관리자 권한이 아닙니다 — 관리자 PIN 으로 들어와 주세요.");
        toast("관리자 권한이 아닙니다.", "bad");
      } else if (code === 429) {
        out("⚠️ 관리자 PIN 오입력 잠금 중입니다 — " + ((j && (j.error || j.retry_after)) || ""));
        toast("PIN 잠금 중입니다.", "bad");
      } else {
        out("⚠️ 리포트를 만들지 못했습니다 — " + ((j && (j.error || ("HTTP " + code))) || "응답 없음"));
        toast("리포트 생성 실패", "bad");
      }
    }).catch(function (e) {
      out("⚠️ 리포트를 만들지 못했습니다 — " + ((e && e.message) || "네트워크 오류"));
      toast("리포트 생성 실패", "bad");
    }).then(function () {
      if (btn) { btn.disabled = false; btn.textContent = "🩺 ChatGPT 진단 복사"; }
    });
  }

  function diagExportCopy() {
    var ta = $("admDiagExportText");
    var text = (ta && ta.value) || lastReport;
    if (!text) { out("먼저 「🩺 ChatGPT 진단 복사」를 눌러 리포트를 만드세요."); return; }
    copyText(text).then(function (ok) {
      toast(ok ? "복사 완료! 폰 ChatGPT에 바로 붙여넣으세요."
               : "전체 선택해 두었습니다 — 길게 눌러 복사하세요.", ok ? "good" : "bad");
      out(ok ? "✅ 다시 복사했습니다." : "미리보기를 전체 선택했습니다 — 길게 눌러 복사하세요.");
    });
  }


  /* ── 🤖 ChatGPT 처방 붙여넣기 · 수리 실행 (#49784·#49796·#49809) ─────────
   * 안전 원칙: 붙여넣은 텍스트는 절대 코드로 실행하지 않고, 서버(donjul-api)가
   * 키워드만 읽어 화이트리스트(recover·selfheal·cache·optimize·reprobe·selftest)만 실행한다.
   * 코드/DB 수정 처방은 자동 실행하지 않고 [🥒 피클수리]로 전달한다. */
  var rxDraft = "";
  var rxLast = null;

  function rxAppId() {
    try {
      var p = String(global.location.pathname || "").toLowerCase();
      if (p.indexOf("/night") >= 0) return "night";
      if (p.indexOf("/dawn") >= 0) return "dawn";
      if (p.indexOf("faith") >= 0) return "faith";
      return appSlug();
    } catch (e) { return "captain"; }
  }

  function rxFmtSide(id, s) {
    s = s || {};
    if (id === "recover") {
      var p = s.providers || {}, g = s.gateway || {};
      return "준비 " + (p.eligible == null ? "—" : p.eligible + "/" + p.total) +
        " · 쿨다운 " + (p.cooldown == null ? "—" : p.cooldown) +
        " · 회로 " + (g.circuit_open == null ? "—" : g.circuit_open) +
        " · 파킹 " + (g.parked == null ? "—" : g.parked) +
        " · 리그대기 " + (g.league_resting == null ? "—" : g.league_resting);
    }
    if (id === "optimize") {
      return "실행 " + (s.runs == null ? "—" : s.runs) + "회 · 가중치 " + (s.providers_weighted == null ? "—" : s.providers_weighted) + "개";
    }
    if (id === "selftest") {
      var sm = s.summary || {};
      return "pass " + (sm.pass == null ? "—" : sm.pass) + " / fail " + (sm.fail == null ? "—" : sm.fail) +
        " / skip " + (sm.skip == null ? "—" : sm.skip) +
        (s.ok === false ? " (실패: " + (((s.failed || []).join(", ")) || "-") + ")" : "");
    }
    if (id === "cache") {
      return "exact " + (s.exact == null ? "—" : s.exact) + " · intent " + (s.intent == null ? "—" : s.intent) +
        " · knowledge " + (s.knowledge == null ? "—" : s.knowledge) + " · semantic " + (s.semantic == null ? "—" : s.semantic);
    }
    if (id === "selfheal") {
      var q = s.summary || s || {};
      return "정상 " + (q.ok == null ? "—" : q.ok) + " · 경고 " + (q.warn == null ? "—" : q.warn) +
        " · 이상 " + (q.bad == null ? "—" : q.bad);
    }
    if (id === "reprobe") {
      return "앱 up " + (s.apps_up == null ? "—" : s.apps_up) + " / down " + (s.apps_down == null ? "—" : s.apps_down) +
        " / unknown " + (s.apps_unknown == null ? "—" : s.apps_unknown);
    }
    return "—";
  }

  function rxDetail(a) {
    var d = a.detail || {};
    if (a.id === "recover") {
      var rec = (d.recovered || []).map(function (r) {
        return r.provider_id + "(" + (r.recovered ? "복귀 " + r.status : "대기 " + r.status) + ")";
      });
      return "복구 " + (d.recovered_count || 0) + "건" + (rec.length ? " — " + rec.join(", ") : "") +
        (d.warm && d.warm.requested ? " · AI 워밍 요청(/api/ai/warm)" : "");
    }
    if (a.id === "optimize") {
      var tw = (a.after && a.after.top_weights) || [];
      return tw.length ? "상위 가중치: " + tw.slice(0, 4).map(function (x) {
        return x.provider_id + " " + x.weight;
      }).join(" · ") : "가중치 계산 완료";
    }
    if (a.id === "selftest") {
      var ck = d.checks || {}, keys = Object.keys(ck);
      var fails = keys.filter(function (k) { return ck[k].status === "fail"; });
      return "검사 " + keys.length + "종" + (fails.length ? " · 실패: " + fails.join(", ") : " · 실패 0") +
        (d.took_ms != null ? " · " + d.took_ms + "ms" : "");
    }
    if (a.id === "cache") {
      var c = d.cleared || {};
      return "비움: exact " + (c.exact || 0) + " · knowledge " + (c.knowledge || 0) + " · intent " + (c.intent || 0) +
        " · private " + (c.private || 0) + " · semantic " + (c.semantic || 0);
    }
    if (a.id === "selfheal") {
      var fx = (d.fixed || []).map(function (f) { return (f.ok ? "✅ " : "⚠ ") + f.action; });
      return fx.length ? "조치: " + fx.join(" / ") : "추가 조치 없음(이미 정상)";
    }
    if (a.id === "reprobe") {
      var dn = d.apps_down_ids || [], td = d.today || {};
      return (dn.length ? "down: " + dn.join(", ") : "down 0개") +
        (td.produced != null ? " · 오늘 생산 " + td.produced + "/발행 " + (td.published || 0) + "/등록 " + (td.listed || 0) : "") +
        (d.live_ok === false ? " · 실시간 일감 수집 실패" : "");
    }
    return "";
  }

  function rxRender(j) {
    var box = $("admRxResult");
    if (!box) return;
    if (!j) { box.hidden = true; box.innerHTML = ""; return; }
    box.hidden = false;
    var html = "";
    var acts = j.actions || [];
    var head = j.ok
      ? ("✅ 처방 검증 완료 · 안전 수리 " + acts.length + "건 중 성공 " + ((j.executed || []).length) + "건")
      : ("⚠️ " + (j.error || "실행하지 못했습니다."));
    html += '<div class="' + (j.ok ? "ok" : "w") + '">' + esc(head) + '</div>';
    if (j.ok) {
      acts.forEach(function (a) {
        html += '<div class="adm-rxres">' +
          '<div class="t">' + (a.ok ? "✅ " : "⚠️ ") + esc(a.label || a.id) + (a.ms != null ? " · " + esc(a.ms + "ms") : "") + '</div>' +
          '<div class="b">전: ' + esc(rxFmtSide(a.id, a.before)) + '</div>' +
          '<div class="a">후: ' + esc(rxFmtSide(a.id, a.after)) + '</div>' +
          (a.ok ? (rxDetail(a) ? '<div class="b">' + esc(rxDetail(a)) + '</div>' : '')
                : '<div class="w">실패: ' + esc(a.error || "") + '</div>') +
        '</div>';
      });
      if (!acts.length) {
        html += '<div class="adm-rxres"><div class="b">' + esc(j.message || "실행된 안전 수리 항목이 없습니다.") + '</div></div>';
      }
      if (j.code_blocked) {
        html += '<div class="adm-rxres"><div class="w">⚠️ ' +
          esc(j.message || "코드/DB 수정 처방은 보안상 자동 실행하지 않으며, [🥒 피클수리]로 전달하세요.") + '</div>' +
          '<div class="b">차단된 신호: ' + esc((j.blocked_patterns || []).join(", ") || "—") + '</div>' +
          (j.needs_pickle ? '<button type="button" class="pk" id="admRxPickle">🥒 피클수리로 복사/전달</button>' : '') +
          '</div>';
      } else if (j.needs_pickle) {
        html += '<div class="adm-rxres"><div class="w">' + esc(j.message || "") + '</div>' +
          '<button type="button" class="pk" id="admRxPickle">🥒 피클수리로 복사/전달</button></div>';
      }
    }
    box.innerHTML = html;
    var pk = $("admRxPickle");
    if (pk) pk.addEventListener("click", function () { rxPickle(j); });
  }

  function rxPickle(j) {
    var text = (j && j.pickle_text) || ("[🥒 피클수리 요청]\\n" + ((j && j.message) || ""));
    copyText(text).then(function (ok) {
      toast(ok ? "🥒 피클수리 요청을 복사했습니다 — 피클에게 전달합니다."
               : "클립보드 권한이 없어 피클에게만 전달했습니다.", ok ? "good" : "bad");
    });
    var reason = "[ChatGPT 처방] " + ((j && j.message) || "코드/DB 수정 처방") + " — " + text.slice(0, 1500);
    api("/issues", { method: "POST", body: {
      reason: reason, kind: "admin-repair-chatgpt-rx",
      logs: { app_id: j && j.app_id, at: j && j.at, detected: j && j.detected,
              blocked_patterns: j && j.blocked_patterns, executed: j && j.executed, pickle_text: text },
      version: C.version, ua: navigator.userAgent } })
      .then(function (r) {
        if (r && r.ok) out("🥒 피클수리 접수 완료 — 접수번호 " + r.id + "\\n피클이 확인하면 처리 결과를 알려 드립니다.");
        else out("⚠️ 피클수리 접수 실패 — " + ((r && (r.error || ("HTTP " + r.__status))) || "응답 없음") +
                 "\\n(복사된 텍스트를 피클 채팅에 붙여넣어도 됩니다.)");
      });
  }

  function rxRun() {
    var ta = $("admRxText"), box = $("admRxResult"), btn = $("admRxRun");
    if (!ta) return;
    var text = String(ta.value || "").trim();
    if (!text) {
      if (box) {
        box.hidden = false;
        box.innerHTML = '<div class="adm-rxres"><div class="w">붙여넣은 처방이 비어 있습니다. ChatGPT 답변을 아래 칸에 붙여넣어 주세요.</div></div>';
      }
      toast("ChatGPT 답변을 먼저 붙여넣어 주세요.", "bad");
      try { ta.focus(); } catch (e) {}
      return;
    }
    rxDraft = ta.value;
    if (btn && btn.disabled) return;
    if (btn) { btn.disabled = true; btn.textContent = "🔧 처방 검증·수리 실행 중…"; }
    if (box) {
      box.hidden = false;
      box.innerHTML = '<div class="adm-rxres"><div class="b">🩺 처방을 검증하고 안전한 수리만 실행하는 중… (앱·공장 재점검 포함 시 10~20초)</div></div>';
    }
    var headers = { "Content-Type": "application/json" };
    if (token()) headers["X-Admin-Token"] = token();
    else if (pinMem) headers["X-Admin-Pin"] = pinMem;
    fetch(BASE + "/api/captain/admin/apply-chatgpt-rx", {
      method: "POST", headers: headers, cache: "no-store",
      body: JSON.stringify({ text: text.slice(0, 20000), app_id: rxAppId(), app: appSlug(), v: C.version || "" })
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { j.__status = r.status; return j; });
    }).then(function (j) {
      if (j && j.ok) {
        rxLast = j;
        rxRender(j);
        toast(j.needs_pickle ? "안전 수리 실행 완료 · 코드/DB 수정은 피클수리로 전달하세요."
                             : "처방 검증·수리 실행 완료", j.needs_pickle ? "bad" : "good");
        return;
      }
      var code = j && j.__status;
      var msg = code === 401 ? "⚠️ 관리자 인증이 만료됐습니다 — 관리자 모드를 다시 열어 PIN 을 넣어 주세요."
        : code === 403 ? "⚠️ 이 계정은 관리자 권한이 아닙니다 — 관리자 PIN 으로 들어와 주세요."
        : code === 429 ? "⚠️ 관리자 PIN 오입력 잠금 중입니다 — " + ((j && (j.error || j.retry_after)) || "")
        : code === 400 ? "⚠️ " + ((j && j.error) || "처방이 비어 있습니다.")
        : "⚠️ 처방을 실행하지 못했습니다 — " + ((j && (j.error || ("HTTP " + code))) || "응답 없음");
      if (box) { box.hidden = false; box.innerHTML = '<div class="adm-rxres"><div class="w">' + esc(msg) + '</div></div>'; }
      toast(String(msg).replace(/^⚠️\s*/, ""), "bad");
    }).catch(function (e) {
      var msg = "⚠️ 네트워크 오류 — " + ((e && e.message) || "연결 실패");
      if (box) { box.hidden = false; box.innerHTML = '<div class="adm-rxres"><div class="w">' + esc(msg) + '</div></div>'; }
      toast("처방 실행 실패", "bad");
    }).then(function () {
      if (btn) { btn.disabled = false; btn.textContent = "🔧 처방 검증 및 수리 실행"; }
    });
  }

  function rxClear() {
    var ta = $("admRxText"), box = $("admRxResult");
    rxDraft = ""; rxLast = null;
    if (ta) ta.value = "";
    if (box) { box.hidden = true; box.innerHTML = ""; }
    toast("붙여넣기 칸을 비웠습니다.", "good");
  }

  global.CPT_ADMIN = {
    active: function () { return active; },
    open: activate,
    close: deactivate,
    requested: requested,
    /* 관리자 세션 토큰이 살아 있는지(다른 모듈이 참고) */
    authed: function () { return !!(token() || pinMem); },
    token: function () { return token(); },
    api: function (path, opts) { return api(path, opts); }
  };

  /* 최근 화면 오류 — 피클 수리 리포트에 자동 첨부 */
  global.addEventListener("error", function (e) {
    if (!active) return;
    errLog.push({ at: new Date().toISOString(), msg: String((e && e.message) || ""), src: String((e && e.filename) || "") });
    if (errLog.length > 30) errLog.shift();
  });
  global.addEventListener("unhandledrejection", function (e) {
    if (!active) return;
    errLog.push({ at: new Date().toISOString(), msg: "promise: " + String((e && e.reason && (e.reason.message || e.reason)) || "") });
    if (errLog.length > 30) errLog.shift();
  });

  /* ── 서버 발급 관리자 토큰 채택 (#47004) ─────────────────────────────
   * 아이디 없이 관리자 PIN 으로 들어온 경로(js/admin-entry.js)가 이미 서버에서 검증받아 둔
   * 토큰을 그대로 쓰면, ?adm=1 로 넘어온 뒤 PIN 창을 한 번 더 띄우지 않는다.
   * 단, 채택은 서버 /api/admin/check 로 유효성이 확인된 토큰만 한다(클라이언트 우회 금지). */
  function serverCheck(tok) {
    return fetch(BASE + "/api/admin/check", { headers: { "X-Admin-Token": String(tok || "") }, cache: "no-store" })
      .then(function (r) { return r.json().catch(function () { return {}; }); })
      .then(function (j) { return !!(j && j.ok); })
      .catch(function () { return false; });
  }

  function adopt(tok) {
    tok = String(tok || "");
    if (!tok) return Promise.resolve(false);
    return serverCheck(tok).then(function (ok) {
      if (!ok) return false;
      writeJson("sessionStorage", K_TOK, { token: tok, exp: Date.now() + SESSION_MS });
      setSession();
      pinMem = "";
      try {
        var u = new URL(global.location.href);
        if (u.searchParams.get("adm") !== "1") {
          u.searchParams.set("adm", "1");
          global.history.replaceState(null, "", u.pathname + (u.search || "") + (u.hash || ""));
        }
      } catch (e) {}
      activate();
      return true;
    });
  }

  /* admin-entry.js 가 관리자 PIN 검증에 성공하면 이 훅으로 토큰을 넘긴다(재입력 없음) */
  global.CPT_ADMIN_OPEN = function (tok) { try { style(); } catch (e) {} return adopt(tok); };

  function init() {
    if (!requested()) return;              // 일반 사용자 화면 — 아무것도 만들지 않는다
    style();
    buildLock();
    if (sessionValid() && token()) { activate(); return; }
    /* 이미 받아 둔 서버 토큰이 있으면 PIN 창 대신 서버 확인부터 — 통과하면 바로 관리자 화면 */
    var t = token();
    if (t) {
      if (els.lock) els.lock.hidden = true;
      msg("관리자 세션을 확인하는 중…");
      adopt(t).then(function (ok) {
        if (ok) return;
        clearSession(); pinMem = "";
        if (els.lock) els.lock.hidden = false;
        showLockCountdown();
        msg("관리자 세션이 만료되었습니다. PIN 을 다시 넣어 주세요.", "bad");
      });
      return;
    }
    showLockCountdown();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
