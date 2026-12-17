/* 캡틴 AI — 🔐 내 금고 (Secret Vault · Secret Broker · 이중잠금) 2026-12-17 (#46243·#46812)
 *
 *  · 항목은 서버에서 대칭키 암호화(Fernet)로만 저장한다. 목록에는 라벨·종류·마스킹된 끝자리만 온다.
 *  · 이중잠금: ① 계정 마스터 비밀번호 ② Google Authenticator 호환 TOTP 6자리(QR 등록)
 *  · 생체인증(WebAuthn): 기기가 지원할 때만 지문/얼굴로 빠르게 열기. 미지원이면 버튼을 숨기고
 *    비밀번호+OTP 로 내려간다(거짓 지원 금지).
 *  · 잠금이 켜져 있으면 목록·추가·삭제는 해제 토큰(X-Vault-Unlock, 15분)이 있어야 한다.
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};
  var $ = function (id) { return document.getElementById(id); };
  var KIND = { login: "로그인", card: "카드", account: "계좌", identity: "신상정보", note: "메모" };
  var state = { items: [], busy: false, msg: "", err: "", sec: null, unlock: "", exp: 0,
                qr: "", secret: "", otpStep: "", bio: { supported: false, platform: false }, tries: 0,
                pwTmp: "" };

  function base() { return (C.live && C.live.base) || "https://donjul-api.onrender.com"; }
  function token() { try { return (global.CPT_AUTH && global.CPT_AUTH.token) ? global.CPT_AUTH.token() : ""; } catch (e) { return ""; } }
  function loggedIn() {
    try { if (global.CPT_AUTH && global.CPT_AUTH.loggedIn && global.CPT_AUTH.loggedIn()) return true; } catch (e) {}
    /* 가입 없는 관리자 모드 — 서버가 검증한 관리자 세션이 있으면 금고를 연다(검증은 서버) */
    try { return !!(global.CPT_ADMIN_HDR && global.CPT_ADMIN_HDR.active()); } catch (e) { return false; }
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c];
    });
  }
  function toast(msg, kind) {
    try { if (global.CPT_CORE && global.CPT_CORE.toast) return global.CPT_CORE.toast(msg, kind); } catch (e) {}
  }

  /* 해제 토큰 — 탭을 닫으면 사라진다(메모리) + 새로고침 대비 sessionStorage(만료 시각 포함) */
  function unlockToken() {
    if (state.unlock && state.exp > Date.now() + 5000) return state.unlock;
    try {
      var raw = sessionStorage.getItem("cpt.vault.unlock");
      if (raw) {
        var o = JSON.parse(raw);
        if (o && o.token && o.exp > Date.now() + 5000) { state.unlock = o.token; state.exp = o.exp; return o.token; }
      }
    } catch (e) {}
    return "";
  }
  function setUnlock(tok, ttl) {
    state.unlock = tok || ""; state.exp = tok ? Date.now() + (ttl || 900) * 1000 : 0;
    try {
      if (tok) sessionStorage.setItem("cpt.vault.unlock", JSON.stringify({ token: tok, exp: state.exp }));
      else sessionStorage.removeItem("cpt.vault.unlock");
    } catch (e) {}
  }

  function api(path, opts) {
    opts = opts || {};
    var h = { "Content-Type": "application/json" };
    var tk = token();
    if (tk) h["Authorization"] = "Bearer " + tk;
    var ut = unlockToken();
    if (ut) h["X-Vault-Unlock"] = ut;
    /* 가입 없는 관리자 모드 — 관리자 세션 토큰을 함께 보낸다(서버가 검증) */
    try { if (global.CPT_ADMIN_HDR) h = global.CPT_ADMIN_HDR.add(h); } catch (e) {}
    return fetch(base() + "/api/captain/vault" + path, {
      method: opts.method || "GET", headers: h, cache: "no-store",
      body: opts.body ? JSON.stringify(opts.body) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, body: j }; });
    }).catch(function () { return { status: 0, body: { ok: false, error: "네트워크 오류" } }; });
  }

  /* ── WebAuthn 도우미 (base64url ↔ ArrayBuffer) ─────────────── */
  function b64uToBuf(s) {
    s = String(s || "").replace(/-/g, "+").replace(/_/g, "/");
    var pad = s.length % 4 ? "=".repeat(4 - (s.length % 4)) : "";
    var bin = atob(s + pad);
    var buf = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i += 1) buf[i] = bin.charCodeAt(i);
    return buf.buffer;
  }
  function bufToB64u(buf) {
    var bytes = new Uint8Array(buf || []), s = "";
    for (var i = 0; i < bytes.length; i += 1) s += String.fromCharCode(bytes[i]);
    return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }
  function prepCreate(opts) {
    var pk = opts.publicKey || opts;
    var out = {
      challenge: b64uToBuf(pk.challenge),
      rp: pk.rp,
      user: { id: b64uToBuf(pk.user.id), name: pk.user.name, displayName: pk.user.displayName || pk.user.name },
      pubKeyCredParams: pk.pubKeyCredParams,
      timeout: pk.timeout || 60000,
      attestation: pk.attestation || "none",
      authenticatorSelection: pk.authenticatorSelection || { authenticatorAttachment: "platform", userVerification: "preferred", residentKey: "preferred" }
    };
    if (pk.excludeCredentials) out.excludeCredentials = pk.excludeCredentials.map(function (c) { return { type: c.type || "public-key", id: b64uToBuf(c.id) }; });
    return { publicKey: out };
  }
  function prepGet(opts) {
    var pk = opts.publicKey || opts;
    var out = { challenge: b64uToBuf(pk.challenge), rpId: pk.rpId, timeout: pk.timeout || 60000,
                userVerification: pk.userVerification || "preferred" };
    if (pk.allowCredentials) out.allowCredentials = pk.allowCredentials.map(function (c) { return { type: c.type || "public-key", id: b64uToBuf(c.id) }; });
    return { publicKey: out };
  }
  function credJson(c) {
    var r = c.response || {};
    var out = { id: c.id, rawId: bufToB64u(c.rawId), type: c.type, response: { clientDataJSON: bufToB64u(r.clientDataJSON) } };
    if (r.attestationObject) out.response.attestationObject = bufToB64u(r.attestationObject);
    if (r.authenticatorData) out.response.authenticatorData = bufToB64u(r.authenticatorData);
    if (r.signature) out.response.signature = bufToB64u(r.signature);
    if (r.userHandle) out.response.userHandle = bufToB64u(r.userHandle);
    return out;
  }
  function bioDetect() {
    var pk = global.PublicKeyCredential;
    state.bio.supported = !!(pk && navigator.credentials && navigator.credentials.create && global.isSecureContext);
    state.bio.platform = false;
    if (state.bio.supported && pk.isUserVerifyingPlatformAuthenticatorAvailable) {
      pk.isUserVerifyingPlatformAuthenticatorAvailable().then(function (v) { state.bio.platform = !!v; if ($("vaultBody")) paint(); })
        .catch(function () {});
    }
  }

  /* ── 화면 ─────────────────────────────────────────────── */
  function lockBadges() {
    var s = state.sec || {};
    var otp = s.totp_enabled ? "🟢 OTP 켜짐" : "⚪ OTP 꺼짐";
    var bio = s.credentials ? "🟢 지문 " + s.credentials + "개" : "⚪ 지문 미등록";
    return '<div class="vault-badges"><span>' + esc(otp) + '</span><span>' + esc(bio) + '</span>' +
      (s.unlock_ttl_s ? '<span>열림 유지 ' + Math.round((s.unlock_ttl_s || 900) / 60) + '분</span>' : "") + '</div>';
  }

  function unlockBox() {
    var s = state.sec || {};
    var needOtp = !!s.totp_enabled;
    var out = '<div class="vault-lock">' +
      '<b>🔒 금고가 잠겨 있어요</b>' +
      '<p class="sheet-sub">' + (needOtp
        ? "마스터 비밀번호와 인증 앱의 6자리를 넣어 주세요."
        : "마스터 비밀번호(계정 비밀번호)를 넣어 주세요.") + "</p>" +
      '<label>마스터 비밀번호 <input id="vaultPw" type="password" autocomplete="current-password" maxlength="128" placeholder="계정 비밀번호"></label>' +
      (needOtp ? '<label>OTP 6자리 <input id="vaultOtp" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="123456"></label>' : "") +
      '<div class="acc-acts"><button class="btn btn-primary" type="button" id="vaultUnlock">🔓 열기</button>' +
      (s.credentials ? '<button class="btn btn-ghost" type="button" id="vaultBioUnlock">👆 지문·얼굴로 열기</button>' : "") +
      "</div>" +
      (s.locked_out_s ? '<p class="bubble-err">시도가 많아 ' + s.locked_out_s + '초 잠겼습니다.</p>' : "") +
      (state.err ? '<p class="bubble-err">' + esc(state.err) + "</p>" : "") +
      "</div>";
    return out;
  }

  function rowsHtml() {
    if (!state.items.length) return '<p class="sheet-sub">저장된 항목이 없습니다. 위에서 첫 항목을 등록해 보세요.</p>';
    return '<ul class="vault-list">' + state.items.map(function (it) {
      return '<li class="vault-item" data-vid="' + esc(it.id) + '">' +
        '<div class="vault-main"><b>' + esc(it.label) + '</b> <span class="vault-kind">' + esc(KIND[it.kind] || it.kind) + '</span>' +
        (it.site ? ' <span class="vault-site">' + esc(it.site) + '</span>' : '') +
        '<div class="vault-mask">' + esc(it.masked || (it.tail ? "••••" + it.tail : "••••••")) + '</div></div>' +
        '<button class="btn btn-ghost btn-sm" type="button" data-vdel="' + esc(it.id) + '">삭제</button></li>';
    }).join("") + '</ul>';
  }

  function securityPanel() {
    var s = state.sec || {};
    var h = '<div class="vault-sec"><div class="adm-h">🔐 금고 잠금</div>' + lockBadges();
    if (!s.totp_enabled) {
      h += '<p class="sheet-sub">OTP(Google Authenticator) 2단계를 켜면 비밀번호를 알아도 6자리 없이는 금고가 열리지 않습니다.</p>' +
        '<div class="acc-acts"><button class="btn btn-primary btn-sm" type="button" id="vaultOtpStart">📱 OTP 2단계 켜기</button></div>';
    } else {
      h += '<div class="acc-acts"><button class="btn btn-ghost btn-sm" type="button" id="vaultOtpOff">OTP 끄기</button></div>';
    }
    h += '<div class="vault-line"></div>' +
      '<p class="sheet-sub">' + (state.bio.supported
        ? (state.bio.platform ? "이 기기는 지문·얼굴 인증을 지원합니다 — 등록하면 금고를 한 번에 열 수 있습니다."
                              : "이 브라우저는 생체인증 API는 있지만 플랫폼 인증기를 확인하지 못했습니다 — 비밀번호+OTP로 열 수 있습니다.")
        : "이 환경(웹뷰·구형 브라우저)은 생체인증(WebAuthn)을 지원하지 않습니다 — 비밀번호+OTP로 열립니다.") + '</p>' +
      (state.bio.supported ? '<div class="acc-acts"><button class="btn btn-primary btn-sm" type="button" id="vaultBioReg">👆 지문·얼굴 등록</button></div>' : "") +
      (s.credentials ? '<p class="sheet-sub">등록된 지문 ' + s.credentials + '개</p>' : "") +
      "</div>";
    return h;
  }

  var APPS = { android: "https://play.google.com/store/apps/details?id=com.google.android.apps.authenticator2",
               ios: "https://apps.apple.com/app/google-authenticator/id388497605" };

  function otpSetup() {
    if (!state.qr) return "";
    return '<div class="vault-otp">' +
      '<b>📱 Google OTP(인증 앱)로 2단계 잠금</b>' +
      /* ① 앱 설치 — 공식 스토어 링크 */
      '<div class="vault-apps">' +
        '<a href="' + APPS.android + '" target="_blank" rel="noopener"><b>▶ Google Play</b><span>Android용 Google Authenticator</span></a>' +
        '<a href="' + APPS.ios + '" target="_blank" rel="noopener"><b> App Store</b><span>iPhone·iPad용 Google Authenticator</span></a>' +
      "</div>" +
      /* ② QR 스캔 */
      '<img class="vault-qr" src="' + state.qr + '" alt="OTP QR 코드" width="196" height="196">' +
      '<p class="sheet-sub">앱에서 <b>＋ → QR 코드 스캔</b>으로 위 그림을 찍으세요.</p>' +
      /* ③ 수동 입력 — 비밀키 복사 */
      '<div class="vault-key"><span>직접 입력할 때 비밀키</span><code id="vaultSecretKey">' + esc(state.secret) + "</code>" +
        '<button class="btn btn-ghost btn-sm" type="button" id="vaultSecretCopy">복사</button></div>' +
      '<ol class="vault-steps">' + (state.otpStep || []).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ol>" +
      /* ④ 6자리 확인 */
      '<label>앱에 나온 6자리 <input id="vaultOtpCode" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="123456"></label>' +
      '<div class="acc-acts"><button class="btn btn-primary" type="button" id="vaultOtpEnable">켜기</button>' +
      '<button class="btn btn-ghost btn-sm" type="button" id="vaultOtpCancel">취소</button></div>' +
      '<p class="sheet-sub">켜면 금고를 열 때마다 이 6자리가 필요합니다. 휴대폰을 잃어버리면 계정 비밀번호로 잠금을 끌 수 있습니다.</p>' +
      (state.err ? '<p class="bubble-err">' + esc(state.err) + "</p>" : "") + "</div>";
  }

  function paint() {
    var box = $("vaultBody");
    if (!box) return;
    if (!loggedIn()) {
      box.innerHTML = '<p class="sheet-sub">아이디·비밀번호로 로그인한 뒤 내 금고를 쓸 수 있습니다.</p>' +
        '<div class="acc-acts"><button class="btn btn-primary" type="button" id="vaultLogin">로그인하기</button></div>';
      var lb = $("vaultLogin");
      if (lb) lb.addEventListener("click", function () {
        try { if (global.CPT_SCREENS) global.CPT_SCREENS.closeSheets(); } catch (e) {}
        try { if (global.CPT_AUTH && global.CPT_AUTH.openGate) global.CPT_AUTH.openGate("login"); } catch (e) {}
      });
      return;
    }
    var s = state.sec || {};
    var locked = (s.totp_enabled || s.biometric_enabled) && !unlockToken();

    var head = '<p class="sheet-sub">🔒 항목은 서버에서 암호화(Fernet)로만 저장됩니다. 목록에는 라벨·종류·<b>마스킹된 끝자리</b>만 보이고, 원문은 저장 후 다시 조회할 수 없습니다.</p>' + lockBadges();
    if (locked) {
      box.innerHTML = head + unlockBox();
      bindUnlock();
      return;
    }
    if (state.qr) {
      box.innerHTML = head + otpSetup();
      bindOtpSetup();
      return;
    }
    box.innerHTML = head +
      '<div class="vault-form">' +
        '<label>항목 이름 <input id="vaultLabel" type="text" maxlength="80" placeholder="예) 네이버 로그인"></label>' +
        '<label>종류 <select id="vaultKind">' +
          '<option value="login">로그인</option><option value="account">계좌</option>' +
          '<option value="identity">신상정보</option><option value="card">카드</option>' +
          '<option value="note">메모</option></select></label>' +
        '<label>사이트·기관 (선택) <input id="vaultSite" type="text" maxlength="200" placeholder="예) naver.com / 농협"></label>' +
        '<label>아이디·이름 (선택) <input id="vaultUser" type="text" maxlength="200" placeholder="예) myid"></label>' +
        '<label>비밀값 (원문 저장·재조회 불가) <input id="vaultValue" type="password" maxlength="4000" autocomplete="off" placeholder="비밀번호·계좌번호 등"></label>' +
        '<div class="acc-acts"><button class="btn btn-primary" type="button" id="vaultAdd"' + (state.busy ? " disabled" : "") + '>' + (state.busy ? "저장 중…" : "🔐 금고에 저장") + "</button>" +
        '<button class="btn btn-ghost btn-sm" type="button" id="vaultRefresh">새로고침</button>' +
        '<button class="btn btn-ghost btn-sm" type="button" id="vaultLockNow">지금 잠그기</button></div>' +
      "</div>" +
      (state.err ? '<p class="bubble-err">' + esc(state.err) + "</p>" : "") +
      (state.msg ? '<p class="bubble-warn">' + esc(state.msg) + "</p>" : "") +
      '<div class="adm-h">내 금고 항목 (' + state.items.length + ")</div>" + rowsHtml() +
      securityPanel();

    var add = $("vaultAdd"); if (add) add.addEventListener("click", submit);
    var rf = $("vaultRefresh"); if (rf) rf.addEventListener("click", function () { setUnlock(""); load(); });
    var lk = $("vaultLockNow"); if (lk) lk.addEventListener("click", function () {
      setUnlock(""); state.msg = "금고를 잠갔습니다."; state.sec.unlocked = false; load(); paint();
    });
    Array.prototype.forEach.call(box.querySelectorAll("[data-vdel]"), function (b) {
      b.addEventListener("click", function () { remove(b.getAttribute("data-vdel")); });
    });
    var os = $("vaultOtpStart"); if (os) os.addEventListener("click", startTotp);
    var ooff = $("vaultOtpOff"); if (ooff) ooff.addEventListener("click", disableTotp);
    var br = $("vaultBioReg"); if (br) br.addEventListener("click", registerBio);
  }

  /* 잠금 화면 버튼 — 화면을 다시 그릴 때마다 다시 붙이지 않고 #vaultBody 에 한 번만 위임한다.
     (다시 그리는 도중에 누른 클릭이 사라지던 '지문으로 열기' 1건 실패의 원인) */
  function bindUnlock() {
    var box = $("vaultBody");
    if (!box || box.getAttribute("data-unlock-bound") === "1") return;
    box.setAttribute("data-unlock-bound", "1");
    box.addEventListener("click", function (e) {
      var b = e.target && e.target.closest ? e.target.closest("#vaultUnlock, #vaultBioUnlock") : null;
      if (!b || !box.contains(b) || b.disabled) return;
      e.preventDefault();
      if (b.id === "vaultBioUnlock") bioUnlock(b);
      else doUnlock();
    });
  }
  function bindOtpSetup() {
    var e = $("vaultOtpEnable"); if (e) e.addEventListener("click", enableTotp);
    var c = $("vaultOtpCancel"); if (c) c.addEventListener("click", function () { state.qr = ""; state.secret = ""; paint(); });
    var cp = $("vaultSecretCopy");
    if (cp) cp.addEventListener("click", function () {
      var txt = state.secret || "";
      var done = function () { toast("비밀키를 복사했습니다", "ok"); cp.textContent = "복사됨"; };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(done).catch(done);
      else { try { var ta = document.createElement("textarea"); ta.value = txt; document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove(); done(); } catch (err) {} }
    });
  }

  /* ── 동작 ─────────────────────────────────────────────── */
  function loadSecurity() {
    return api("/security").then(function (r) {
      if (r.status === 200 && r.body && r.body.ok) state.sec = r.body;
      return state.sec;
    });
  }

  function load() {
    paint();
    if (!loggedIn()) return Promise.resolve();
    return loadSecurity().then(function (s) {
      if (!s) { state.err = "금고 상태를 불러오지 못했습니다."; paint(); return; }
      var locked = (s.totp_enabled || s.biometric_enabled) && !unlockToken();
      if (locked) { state.items = []; paint(); return; }
      return api("").then(function (r) {
        if (r.status === 200 && r.body && r.body.ok) { state.items = r.body.items || []; state.err = ""; }
        else {
          state.items = [];
          if (r.body && r.body.code === "vault_locked") { setUnlock(""); state.err = ""; }
          else state.err = (r.body && r.body.error) || "금고를 불러오지 못했습니다.";
        }
        paint();
      });
    });
  }

  function doUnlock() {
    var pw = ($("vaultPw") && $("vaultPw").value) || "";
    var otp = ($("vaultOtp") && $("vaultOtp").value) || "";
    if (!pw) { state.err = "마스터 비밀번호를 넣어 주세요."; paint(); return; }
    state.err = ""; state.busy = true; paint();
    api("/unlock", { method: "POST", body: { password: pw, code: otp } }).then(function (r) {
      state.busy = false;
      if (r.status === 200 && r.body && r.body.ok) {
        setUnlock(r.body.unlock, r.body.expires_in);
        state.msg = "금고를 열었습니다 — " + Math.round((r.body.expires_in || 900) / 60) + "분 유지됩니다.";
        load();
        toast("금고를 열었습니다", "ok");
      } else {
        state.err = (r.body && r.body.error) || "열지 못했습니다.";
        loadSecurity().then(paint);
      }
    });
  }

  function bioUnlock(btn) {
    if (state.busy) return;
    state.busy = true; state.err = ""; state.msg = "";
    if (btn) { btn.disabled = true; btn.textContent = "지문 확인 중…"; }
    var done = function () { state.busy = false; };
    api("/security/webauthn/auth/options", { method: "POST", body: {} }).then(function (r) {
      if (r.status !== 200 || !r.body || !r.body.ok) {
        done();
        state.err = (r.body && r.body.error) || "지문을 시작할 수 없습니다.";
        paint(); return;
      }
      if (!navigator.credentials || !navigator.credentials.get) {
        done();
        state.err = "이 브라우저에서는 지문·얼굴 인증을 쓸 수 없습니다 — 마스터 비밀번호로 열어 주세요.";
        paint(); return;
      }
      return navigator.credentials.get(prepGet(r.body.options)).then(function (cred) {
        if (!cred) throw new Error("no_credential");
        return api("/security/webauthn/auth/verify", { method: "POST", body: { credential: credJson(cred) } })
          .then(function (v) {
            done();
            if (v && v.status === 200 && v.body && v.body.ok) {
              setUnlock(v.body.unlock, v.body.expires_in);
              state.msg = "지문으로 금고를 열었습니다.";
              load(); toast("지문 확인 완료", "ok");
            } else {
              state.err = (v && v.body && v.body.error) || "지문 검증에 실패했습니다.";
              loadSecurity().then(paint);
            }
          });
      }).catch(function (e) {
        done();
        var nm = String((e && e.name) || "");
        state.err = nm === "NotAllowedError"
          ? "지문 확인이 취소되었거나 시간이 지났습니다. 다시 눌러 주세요."
          : "지문 확인을 마치지 못했습니다 — 마스터 비밀번호로 열거나 다시 시도해 주세요.";
        paint();
      });
    }).catch(function () {
      done();
      state.err = "지문 확인을 시작하지 못했습니다(네트워크).";
      paint();
    });
  }

  function startTotp() {
    var pw = ($("vaultPw") && $("vaultPw").value) || "";
    if (!pw) {
      var ask = global.prompt ? global.prompt("마스터 비밀번호(계정 비밀번호)를 한 번 더 넣어 주세요.") : "";
      if (!ask) { state.err = "비밀번호 확인이 필요합니다."; paint(); return; }
      pw = ask;
    }
    state.err = ""; state.busy = true; paint();
    api("/security/totp/start", { method: "POST", body: { password: pw } }).then(function (r) {
      state.busy = false;
      if (r.status === 200 && r.body && r.body.ok) {
        state.pwTmp = pw;
        state.qr = r.body.qr || "";
        state.secret = r.body.secret || "";
        state.otpStep = r.body.steps || [];
        if (!state.qr) state.err = "QR 그림을 만들지 못했습니다 — 아래 비밀키를 앱에 직접 입력하세요.";
      } else {
        state.err = (r.body && r.body.error) || "OTP를 시작하지 못했습니다.";
      }
      paint();
    });
  }

  function enableTotp() {
    var code = ($("vaultOtpCode") && $("vaultOtpCode").value) || "";
    api("/security/totp/enable", { method: "POST", body: { code: code } }).then(function (r) {
      if (r.status === 200 && r.body && r.body.ok) {
        setUnlock(r.body.unlock, r.body.expires_in);
        state.qr = ""; state.secret = ""; state.msg = "OTP 2단계 잠금을 켰습니다.";
        if (!unlockToken() && state.pwTmp) {
          /* 방금 켠 잠금으로 스스로 잠기지 않도록, 같은 비번+코드로 바로 한 번 열어 둔다 */
          return api("/unlock", { method: "POST", body: { password: state.pwTmp, code: code } }).then(function (u) {
            if (u.status === 200 && u.body && u.body.ok) setUnlock(u.body.unlock, u.body.expires_in);
            state.pwTmp = "";
            loadSecurity().then(load);
            toast("OTP 잠금을 켰습니다", "ok");
          });
        }
        state.pwTmp = "";
        loadSecurity().then(load);
        toast("OTP 잠금을 켰습니다", "ok");
      } else {
        state.err = (r.body && r.body.error) || "켜지 못했습니다.";
        paint();
      }
    });
  }

  function disableTotp() {
    var pw = global.prompt ? global.prompt("OTP 잠금을 끄려면 마스터 비밀번호를 넣어 주세요.") : "";
    if (!pw) return;
    var code = global.prompt ? global.prompt("인증 앱의 6자리를 넣어 주세요.") : "";
    if (!code) return;
    api("/security/totp/disable", { method: "POST", body: { password: pw, code: code } }).then(function (r) {
      if (r.status === 200 && r.body && r.body.ok) {
        setUnlock(""); state.msg = "OTP 잠금을 껐습니다."; loadSecurity().then(load);
      } else {
        state.err = (r.body && r.body.error) || "끄지 못했습니다."; paint();
      }
    });
  }

  function registerBio() {
    var pw = global.prompt ? global.prompt("지문을 등록하려면 마스터 비밀번호를 넣어 주세요.") : "";
    if (!pw) return;
    state.err = "";
    api("/security/webauthn/register/options", { method: "POST", body: { password: pw } }).then(function (r) {
      if (r.status !== 200 || !r.body || !r.body.ok) {
        state.err = (r.body && r.body.error) || "지문 등록을 시작할 수 없습니다."; paint(); return;
      }
      navigator.credentials.create(prepCreate(r.body.options)).then(function (cred) {
        return api("/security/webauthn/register/verify", { method: "POST", body: { credential: credJson(cred), label: "이 기기 지문" } });
      }).then(function (v) {
        if (v && v.status === 200 && v.body && v.body.ok) {
          setUnlock(v.body.unlock, v.body.expires_in);
          state.msg = "지문·얼굴로 여는 기능을 등록했습니다.";
          loadSecurity().then(load);
          toast("지문 등록 완료", "ok");
        } else if (v) {
          state.err = (v.body && v.body.error) || "지문 등록에 실패했습니다."; paint();
        }
      }).catch(function () {
        state.err = "지문 등록이 취소되었거나 이 기기에서 지원하지 않습니다."; paint();
      });
    });
  }

  function submit() {
    if (state.busy) return;
    var label = ($("vaultLabel") && $("vaultLabel").value || "").trim();
    var kind = ($("vaultKind") && $("vaultKind").value) || "login";
    var value = ($("vaultValue") && $("vaultValue").value) || "";
    var site = ($("vaultSite") && $("vaultSite").value || "").trim();
    var username = ($("vaultUser") && $("vaultUser").value || "").trim();
    state.err = ""; state.msg = "";
    if (label.length < 1) { state.err = "항목 이름을 넣어 주세요."; paint(); return; }
    if (!value && !username) { state.err = "저장할 값(비밀번호·계좌번호 등)을 넣어 주세요."; paint(); return; }
    state.busy = true; paint();
    api("", { method: "POST", body: { label: label, kind: kind, value: value, site: site, username: username } })
      .then(function (r) {
        state.busy = false;
        if (r.status === 200 && r.body && r.body.ok) {
          state.msg = "🔐 금고에 저장했습니다 — 원문은 다시 조회할 수 없고, 끝자리만 표시됩니다.";
          state.items = [r.body.item].concat(state.items.filter(function (x) { return x && x.id !== (r.body.item || {}).id; }));
          var nv = $("vaultValue"); if (nv) nv.value = "";
          paint(); toast("금고에 저장했습니다", "ok");
        } else {
          state.err = (r.body && r.body.error) || "저장하지 못했습니다."; paint();
        }
      });
  }

  function remove(id) {
    if (!id) return;
    if (!global.confirm("이 금고 항목을 삭제할까요? 되돌릴 수 없습니다.")) return;
    api("/" + encodeURIComponent(id), { method: "DELETE" }).then(function (r) {
      if (r.status === 200 && r.body && r.body.ok) {
        state.items = state.items.filter(function (x) { return x && x.id !== id; });
        state.msg = "금고 항목을 삭제했습니다."; state.err = "";
        paint(); toast("삭제했습니다", "ok");
      } else {
        state.err = (r.body && r.body.error) || "삭제하지 못했습니다."; paint();
      }
    });
  }

  function init() {
    bioDetect();
    /* 상단 🔐 버튼 — 메뉴 안 버튼과 달리 자동 바인딩이 없어 직접 연결한다 */
    var vb = document.getElementById("vaultTop");
    if (vb) vb.addEventListener("click", function (e) {
      e.preventDefault();
      try {
        if (global.CPT_SCREENS && global.CPT_SCREENS.openSheet) global.CPT_SCREENS.openSheet("vaultSheet");
        else { var sh = document.getElementById("vaultSheet"); if (sh) sh.hidden = false; }
      } catch (err) {}
      setTimeout(load, 40);
    });
    document.addEventListener("click", function (e) {
      var t = e.target && e.target.closest ? e.target.closest('[data-sheet="vaultSheet"], #menuVault, #vaultTop') : null;
      if (t) setTimeout(load, 30);
    });
    global.addEventListener("cpt:lang", function () { if ($("vaultSheet")) paint(); });
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { if ($("vaultSheet")) paint(); });
    else if ($("vaultSheet")) paint();
  }

  /* 다른 모듈(실행 카드)이 저장 직후 금고를 다시 읽거나 해제 토큰을 쓸 수 있게 */
  global.CPT_VAULT = { load: load, paint: paint, api: api, unlockToken: unlockToken,
                       setUnlock: setUnlock, security: loadSecurity, state: state };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
