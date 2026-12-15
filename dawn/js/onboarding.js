/* 새벽 AI — 앱 진입 동선
 *   ① 로고 부팅 화면(2.5~3초, 7개 언어) → ② 신규 유저 소개 + 10초 간단 가입 → ③ 메인 채팅(js/studio.js)
 *
 * 지키는 선
 *  · 부팅은 탭 세션당 1회. 새로고침으로 매번 기다리게 하지 않는다. ?noboot=1 로 건너뛴다.
 *  · ?adm=1 (대표님)은 부팅을 빠르게 통과하고 소개·가입 화면을 띄우지 않는다.
 *  · 이름·이메일은 이 기기(localStorage)에만 저장한다. 서버로 보내는 것은 기존과 같이
 *    언어·타임존·익명 기기 ID, 그리고 '고른 경우에만' 연령대뿐이다(js/captain-live.js 와 같은 규칙).
 *  · 이미 가입·무료 시작·유료 키 등록을 마친 사람에게는 다시 띄우지 않는다.
 *  · 무료 5일은 1인 1회다. 기기 이력(cpt.trial.claim.v1, 초기화로 지워지지 않음)과
 *    서버(donjul-api /api/captain/trial-claim, 이메일 SHA-256 해시만) 둘 다 확인해
 *    재가입으로 무료 체험이 두 번 열리지 않게 한다.
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};
  var I = global.CPT_I18N;
  var CR = global.CPT_CREDITS;
  var t = function (k, v) { return I && I.t ? I.t(k, v) : k; };
  var $ = function (id) { return document.getElementById(id); };

  var K_USER = (C.storage && C.storage.user) || "dwn.user.v1";
  var K_AGE = "dwn.age.v1";                       // js/captain-live.js 와 같은 키
  var S_BOOT = "dwn.boot.done.v1";
  var S_GATE = "dwn.intro.skip.v1";
  var A = C.app || {};

  var info = { startedAt: 0, endedAt: 0, ms: 0, skipped: false };

  function param(name) {
    try { return new URLSearchParams(global.location.search).get(name); } catch (e) { return null; }
  }

  function adminRequested() {
    return !!(global.CPT_ADMIN && global.CPT_ADMIN.requested && global.CPT_ADMIN.requested());
  }
  function adminOn() { return !!(global.CPT_ADMIN && global.CPT_ADMIN.active && global.CPT_ADMIN.active()); }

  function readUser() {
    try { return JSON.parse(localStorage.getItem(K_USER) || "null"); } catch (e) { return null; }
  }
  function saveUser(u) {
    try { localStorage.setItem(K_USER, JSON.stringify(u)); } catch (e) {}
  }
  function paid() {
    try { return !!CR.get().paid; } catch (e) { return false; }
  }
  function registered() {
    var u = readUser();
    return !!(u && u.nick);
  }

  function sess(key) {
    try { return sessionStorage.getItem(key); } catch (e) { return null; }
  }
  function setSess(key, v) {
    try { sessionStorage.setItem(key, v); } catch (e) {}
  }

  function reducedMotion() {
    try { return global.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (e) { return false; }
  }

  /* 오프닝은 '접속해서 화면이 뜰 때까지'를 포함해 약 3초가 되게 한다.
   *  · 첫 방문은 파일을 받느라 DOM 준비가 늦다 → 그만큼 오프닝을 짧게(최소 900ms는 유지).
   *  · 두 번째 방문(캐시·서비스워커)은 즉시 뜨므로 3초를 그대로 채운다. */
  function bootDuration() {
    if (param("noboot") === "1") return 0;
    if (sess(S_BOOT) === "1") return 0;                       // 같은 탭 세션에서 두 번째 접속
    if (adminRequested()) return Number(A.bootAdminMs || 600);
    if (reducedMotion()) return Number(A.bootReducedMs || 900);
    var want = Number(A.bootMs || 2600);
    var elapsed = 0;
    try { elapsed = (global.performance && performance.now) ? performance.now() : 0; } catch (e) { elapsed = 0; }
    return Math.max(5000, Math.min(want, Math.round(want - elapsed * 0.85)));
  }

  /* ── ① 부팅 화면 ───────────────────────────────────────── */
  function boot() {
    var el = $("boot");
    var dur = bootDuration();
    info.startedAt = Date.now();
    if (!el || dur <= 0) {
      if (el) el.hidden = true;
      finishBoot(0, true);
      return;
    }
    document.documentElement.setAttribute("data-booting", "1");
    el.hidden = false;
    var bar = $("bootBar");
    if (bar) {
      bar.style.transition = "width " + Math.max(0, dur - 260) + "ms cubic-bezier(.22,.9,.24,1)";
      setTimeout(function () { bar.style.width = "100%"; }, 60);
    }
    var skip = $("bootSkip");
    if (skip) {
      skip.addEventListener("click", function () { finishBoot(Date.now() - info.startedAt, true); });
    }
    setTimeout(function () {
      var note = $("bootNote");
      if (note) note.textContent = t("bootReady");
      setTimeout(function () { finishBoot(Date.now() - info.startedAt, false); }, 160);
    }, dur);
  }

  function finishBoot(ms, skipped) {
    if (info.endedAt) return;
    info.endedAt = Date.now();
    info.ms = ms || (info.endedAt - info.startedAt);
    info.skipped = !!skipped;
    setSess(S_BOOT, "1");
    document.documentElement.removeAttribute("data-booting");
    var el = $("boot");
    if (el && !el.hidden) {
      el.classList.add("done");
      setTimeout(function () { el.hidden = true; }, 460);
    }
    try { global.dispatchEvent(new CustomEvent("cpt:booted", { detail: { ms: info.ms, skipped: info.skipped } })); } catch (e) {}
    setTimeout(maybeShowGate, skipped ? 40 : 220);
  }

  /* ── ② 신규 유저 소개 · 간단 가입 ───────────────────────── */
  function shouldShowGate() {
    if (adminRequested() || adminOn()) return false;
    if (param("nogate") === "1") return false;          // 검사·둘러보기용
    if (registered() || paid()) return false;
    if (sess(S_GATE) === "1") return false;
    return true;
  }

  function buildAgeOptions() {
    var sel = $("gateAge");
    if (!sel) return;
    var bands = A.introAgeBands || ["10s", "20s", "30s", "40s", "50s", "60s+"];
    var cur = sel.value;
    sel.innerHTML = '<option value="" data-i18n="gateAgeNone">' + (I.dict[I.lang] && I.dict[I.lang].gateAgeNone || "") + "</option>" +
      bands.map(function (b) {
        return '<option value="' + b + '">' + b.replace("s+", "+").replace("s", "s") + "</option>";
      }).join("");
    sel.value = cur || "";
  }

  /* 이 기기에서 무료 체험을 이미 받았으면 게이트의 무료 버튼을 그 사실에 맞게 바꾼다 */
  function paintGateClaim() {
    var d = CR && CR.get ? CR.get() : null;
    /* 반값 이벤트가 꺼져 있으면 '50% 반값' 대신 '이용권 보기'로 바꾼다 */
    var dealOn = !!(global.CPT_APP && global.CPT_APP.dealOn && global.CPT_APP.dealOn());
    var pay = $("gatePay");
    if (pay) {
      var pl = pay.querySelector("span");
      if (pl) pl.textContent = dealOn ? t("gatePay") : t("gatePayPlain");
      pay.classList.toggle("plain", !dealOn);
    }
    var pnote = $("gatePayNote");
    if (pnote) pnote.hidden = !dealOn;
    var used = !!(d && d.noTrial);
    var free = $("gateFree");
    if (free) {
      var label = free.querySelector("span");
      var note = free.querySelector("small");
      if (label) label.textContent = used ? "🚫 " + t("gateUsedFree") : t("gateFree");
      if (note) note.textContent = used ? t("gateUsedFreeNote") : t("gateFreeNote");
      free.classList.toggle("used", used);
      free.setAttribute("aria-disabled", used ? "true" : "false");
    }
    return used;
  }

  function maybeShowGate() {
    if (!shouldShowGate()) { showApp(); return; }
    var gate = $("introGate");
    if (!gate) { showApp(); return; }
    hideApp();
    buildAgeOptions();
    if (I && I.apply) I.apply();
    paintGateClaim();            // i18n 적용 뒤에 라벨을 확정한다
    gate.hidden = false;
    setTimeout(function () { gate.classList.add("open"); }, 30);
    var name = $("gateName");
    if (name) setTimeout(function () { try { name.focus(); } catch (e) {} }, 400);
  }

  function closeGate() {
    var gate = $("introGate");
    if (gate) {
      gate.classList.remove("open");
      setTimeout(function () { gate.hidden = true; }, 260);
    }
    showApp();
  }

  /* 접속 후 화면(세 창)은 가입·소개가 끝날 때까지 감춰 둔다 — 첫 화면은 채팅 하나뿐 */
  function showApp() {
    var root = $("appRoot");
    if (root) root.hidden = false;
  }
  function hideApp() {
    var root = $("appRoot");
    if (root) root.hidden = true;
  }

  function gateError(msg) {
    var el = $("gateErr");
    if (!el) return;
    el.hidden = !msg;
    el.textContent = msg || "";
  }

  function submitGate(e) {
    if (e) e.preventDefault();
    var nick = ($("gateName") && $("gateName").value || "").trim();
    var email = ($("gateEmail") && $("gateEmail").value || "").trim();
    var band = ($("gateAge") && $("gateAge").value || "").trim();
    if (nick.length < 2) { gateError(t("gateNameErr")); var n1 = $("gateName"); if (n1) n1.focus(); return; }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) { gateError(t("gateEmailErr")); var e1 = $("gateEmail"); if (e1) e1.focus(); return; }
    gateError("");

    saveUser({ nick: nick, email: email, at: Date.now() });
    if (band) {
      try { localStorage.setItem(K_AGE, band); } catch (err) {}
      /* 연령대는 '고른 경우에만' 익명 개수로 집계한다 — 이름·이메일은 보내지 않는다. */
      if (global.CPT_LIVE && global.CPT_LIVE.track) {
        try { global.CPT_LIVE.track("age", { band: band }); } catch (err) {}
      }
      if (global.CPT_LIVE && global.CPT_LIVE.track) {
        try { global.CPT_LIVE.track("signup", { band: band }); } catch (err) {}
      }
    }
    var btn = $("gateGo");
    if (btn) { btn.disabled = true; btn.textContent = t("trialClaimChecking"); }
    claimTrial(email).then(function (state) {
      /* state: granted | already | offline — already = 이 이메일이 무료 체험을 이미 받았다 */
      if (state === "already") {
        if (CR.setNoTrial) CR.setNoTrial("email:already");
        closeGate();
        toast(t("trialClaimAlready"), "warn");
        try { global.dispatchEvent(new CustomEvent("cpt:signup", { detail: { nick: nick, trial: false } })); } catch (err) {}
        setTimeout(goPricing, 600);
        return;
      }
      closeGate();
      toast(state === "offline" ? t("trialClaimOffline") : t("trialClaimNew", { n: nick }), state === "offline" ? "info" : "ok");
      try { global.dispatchEvent(new CustomEvent("cpt:signup", { detail: { nick: nick, trial: true } })); } catch (err) {}
    }).finally(function () {
      if (btn) { btn.disabled = false; btn.textContent = t("gateSubmit"); }
    });
  }

  /* 이메일 원문은 보내지 않는다 — SHA-256 해시만 서버에 물어본다(원문 미저장). */
  function sha256hex(text) {
    var t0 = String(text || "").trim().toLowerCase();
    if (global.crypto && global.crypto.subtle && global.TextEncoder) {
      return global.crypto.subtle.digest("SHA-256", new global.TextEncoder().encode(t0)).then(function (buf) {
        return Array.prototype.map.call(new Uint8Array(buf), function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
      }).catch(function () { return ""; });
    }
    return Promise.resolve("");
  }

  function claimTrial(email) {
    var base = (C.live && C.live.base) || "";
    var url = base ? base + "/api/captain/trial-claim" : "";
    if (!url) return Promise.resolve("granted");
    return sha256hex(email).then(function (hash) {
      if (!hash) return "offline";
      var ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
      var timer = ctrl ? setTimeout(function () { try { ctrl.abort(); } catch (e) {} }, 7000) : null;
      return fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        signal: ctrl ? ctrl.signal : undefined,
        body: JSON.stringify({ email_hash: hash })
      }).then(function (r) { return r.json(); })
        .then(function (j) {
          if (j && j.ok && j.claim === "already") return "already";
          if (j && j.ok) { if (CR.markClaim) CR.markClaim(); return "granted"; }
          return "offline";
        })
        .catch(function () { return "offline"; })
        .finally(function () { if (timer) clearTimeout(timer); });
    });
  }

  function goPricing() {
    setSess(S_GATE, "1");
    if (global.CPT_SCREENS) global.CPT_SCREENS.openSheet("pricingSheet");
    var banner = $("dealBanner");
    if (banner) { banner.classList.add("flash"); setTimeout(function () { banner.classList.remove("flash"); }, 2600); }
  }

  function toast(msg, kind) {
    var el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.className = "toast show" + (kind ? " " + kind : "");
    setTimeout(function () { el.className = "toast"; }, 4600);
  }

  function bindGate() {
    var free = $("gateFree");
    if (free) free.addEventListener("click", function () {
      var dd = CR && CR.get ? CR.get() : null;
      if (dd && dd.noTrial) { goPricing(); return; }
      var form = $("gateForm");
      if (form) form.classList.add("hi");
      var name = $("gateName");
      if (name) name.focus();
      gateError("");
    });

    var pay = $("gatePay");
    if (pay) pay.addEventListener("click", function () { closeGate(); goPricing(); });

    var form = $("gateForm");
    if (form) form.addEventListener("submit", submitGate);

    var skip = $("gateSkip");
    if (skip) skip.addEventListener("click", function () {
      setSess(S_GATE, "1");
      closeGate();
    });

    var email = $("gateEmail");
    if (email) email.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); submitGate(e); }
    });
  }

  /* 관리자 모드가 켜지면 소개 화면은 즉시 닫는다 */
  function bindAdmin() {
    global.addEventListener("cpt:admin", function () {
      if (adminOn()) {
        var gate = $("introGate");
        if (gate && !gate.hidden) closeGate();
      }
    });
  }

  function init() {
    bindGate();
    bindAdmin();
    document.addEventListener("cpt:lang", function () { buildAgeOptions(); });
    boot();
  }

  global.addEventListener("cpt:deal", function () { paintGateClaim(); });

  global.CPT_BOOT = {
    info: function () {
      return { startedAt: info.startedAt, endedAt: info.endedAt, ms: info.ms, skipped: info.skipped };
    },
    user: readUser,
    registered: registered,
    gateOpen: function () {
      var g = $("introGate");
      return !!(g && !g.hidden);
    }
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
