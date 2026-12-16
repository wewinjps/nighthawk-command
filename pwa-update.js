/*! 📲🔄 홈 화면 설치 + 아이콘 그대로 「업데이트 받기」 (공통 1개 파일 · 2026-12-15a)
 *  ────────────────────────────────────────────────────────────────────────
 *  목적
 *   ① 크롬에서 「📲 앱 설치(홈 화면 추가)」로 홈 화면 아이콘을 만든다.
 *   ② 새 버전이 나오면 화면에 「🔄 새 버전이 있습니다 · 업데이트 받기」 배너를 띄우고,
 *      그 버튼 한 번으로 새 버전으로 바뀐다. (아이콘을 지웠다 다시 받지 않는다)
 *   ③ 앱(설치본)에서는 오른쪽 아래 ⟳ 버튼으로 언제든 「업데이트 확인」을 누를 수 있다.
 *
 *  동작 원리
 *   · 서비스워커를 updateViaCache:'none' 으로 등록한다 → sw.js 자체가 브라우저 HTTP 캐시에
 *     갇히지 않아 새 버전을 바로 알아본다.
 *   · 페이지에 박힌 배포 표식(이 스크립트의 ?v=)과 서버의 version.json 을 비교해
 *     "지금 화면이 만들어진 뒤에 새 배포가 있었는지"를 안다. (캐시에 갇힌 옛 화면도 잡아낸다)
 *   · 새 서비스워커가 waiting 상태면 SKIP_WAITING 을 보내 바로 활성화시키고,
 *     controllerchange(또는 2초) 뒤 한 번 새로고침한다 — 기존 설치 아이콘은 그대로 남는다.
 *
 *  안전
 *   · 캐시를 지우지 않는다(같은 출처의 다른 앱 캐시를 건드리면 그 앱이 깨진다).
 *   · 기존 설치 안내(icon-install.js / pwa-install.js)가 있으면 설치 배너는 겹치지 않게 쉰다.
 *   · 페이지가 이미 쓰는 서비스워커(sw.js)를 그대로 쓴다. 새로 만들지 않는다.
 *
 *  붙이는 법 — 각 페이지 </body> 앞에 한 줄:
 *     <script src="pwa-update.js?v=20261215a" defer></script>
 *    하위 폴더 페이지는 ../pwa-update.js 처럼 경로만 맞춘다.
 *    설치를 일부러 막는 화면(돈줄스캐너 일반 화면)은 data-pwa="update" 로 업데이트만 켠다:
 *     <script src="pwa-update.js?v=20261215a" data-pwa="update" defer></script>
 */
(function () {
  "use strict";
  if (window.__pwaUpdateLoaded) return;
  window.__pwaUpdateLoaded = true;

  var V = "20261216p";

  /* ── 이 스크립트가 놓인 위치를 기준으로 앱 뿌리(root)를 잡는다 ── */
  var el = document.currentScript;
  if (!el) {
    var all = document.getElementsByTagName("script");
    for (var i = all.length - 1; i >= 0; i--) {
      if ((all[i].src || "").indexOf("pwa-update.js") > -1) { el = all[i]; break; }
    }
  }
  var selfURL;
  try { selfURL = new URL(el && el.src ? el.src : "pwa-update.js", document.baseURI); }
  catch (e) { selfURL = null; }
  var ROOT = selfURL ? selfURL.href.replace(/[^\/]*([?#].*)?$/, "") : document.baseURI;
  var SW_URL = ROOT + "sw.js";
  var VERSION_URL = ROOT + "version.json";
  var PAGE_V = (selfURL && selfURL.searchParams.get("v")) || V;   // 이 화면이 만들어진 배포본
  var MODE = (el && el.getAttribute("data-pwa")) || "full";      // "update" = 설치·서비스워커 끔
  /* 같은 출처(wewinjps.github.io)에 앱이 16개 — 저장 키를 앱 폴더별로 나눠 서로 섞이지 않게 한다. */
  var NS = "pwup:" + (selfURL ? selfURL.pathname.replace(/[^\/]*$/, "") : "/");

  var state = {
    version: PAGE_V, deployed: null, newVersion: false,
    available: false, installable: false, standalone: false, applying: false, reason: ""
  };
  window.__pwaUpdate = {
    version: PAGE_V,
    root: ROOT,
    state: function () { return state; },
    check: function (manual) { return check(manual !== false); },
    apply: apply,
    install: install,
    showBanner: showBanner,
    busy: busyNow,
    setBusy: function (on) { try { window.__busyUpdating = !!on; } catch (e) {} if (!on) poke(); }
  };

  /* ── 공통 유틸 ── */
  function standalone() {
    try {
      if (window.navigator.standalone === true) return true;
      if (!window.matchMedia) return false;
      var q = ["(display-mode: standalone)", "(display-mode: fullscreen)",
               "(display-mode: minimal-ui)", "(display-mode: window-controls-overlay)"];
      for (var i = 0; i < q.length; i++) if (window.matchMedia(q[i]).matches) return true;
    } catch (e) {}
    return false;
  }
  function lang() {
    var l = (document.documentElement.getAttribute("lang") || navigator.language || "ko").toLowerCase();
    return l.slice(0, 2);
  }
  var T = {
    ko: { avail: "새 버전이 있습니다", go: "업데이트 받기", later: "나중에", checking: "업데이트 확인 중…",
          latest: "최신 버전입니다", updating: "새 버전으로 바꾸는 중…", check: "업데이트 확인",
          busyWait: "지금 작업이 끝나는 대로 새 버전으로 바꿉니다", busyWaitShort: "작업 후 업데이트",
          install: "앱 설치(홈 화면 추가)", installClose: "닫기",
          ios: "사파리 아래 공유(⬆️) → 홈 화면에 추가를 누르면 앱처럼 설치됩니다." },
    en: { avail: "A new version is ready", go: "Update now", later: "Later", checking: "Checking for updates…",
          latest: "You're on the latest version", updating: "Applying the update…", check: "Check for updates",
          busyWait: "The update will apply as soon as your current task finishes", busyWaitShort: "Update after task",
          install: "Install app (add to Home Screen)", installClose: "Close",
          ios: "In Safari tap Share (⬆️) → Add to Home Screen to install." },
    ja: { avail: "新しいバージョンがあります", go: "更新する", later: "あとで", checking: "更新を確認中…",
          latest: "最新バージョンです", updating: "更新中…", check: "更新を確認",
          busyWait: "現在の作業が終わりしだい新しいバージョンに切り替えます", busyWaitShort: "作業後に更新",
          install: "アプリをインストール", installClose: "閉じる",
          ios: "Safari の共有(⬆️) → ホーム画面に追加でインストールできます。" },
    zh: { avail: "有新版本", go: "立即更新", later: "稍后", checking: "正在检查更新…",
          latest: "已是最新版本", updating: "正在更新…", check: "检查更新",
          busyWait: "当前任务完成后立即切换到新版本", busyWaitShort: "任务后更新",
          install: "安装应用（添加到主屏幕）", installClose: "关闭",
          ios: "在 Safari 中点分享(⬆️) → 添加到主屏幕即可安装。" },
    es: { avail: "Hay una versión nueva", go: "Actualizar", later: "Luego", checking: "Buscando actualizaciones…",
          latest: "Ya tienes la última versión", updating: "Aplicando la actualización…", check: "Buscar actualizaciones",
          busyWait: "La actualización se aplicará en cuanto termine tu tarea actual", busyWaitShort: "Actualizar tras la tarea",
          install: "Instalar app (añadir a inicio)", installClose: "Cerrar",
          ios: "En Safari toca Compartir (⬆️) → Añadir a pantalla de inicio." }
  };
  function t() { return T[lang()] || T.ko; }

  function put(id, tag, css) {
    var d = document.createElement(tag || "div");
    if (id) d.id = id;
    if (css) d.style.cssText = css;
    return d;
  }

  /* ── 스타일(한 번만) ── */
  var CSS = [
    ".pwup-bar{position:fixed;left:50%;top:calc(env(safe-area-inset-top,0px) + 10px);transform:translate(-50%,-140%);",
    "z-index:2147483002;display:flex;align-items:center;gap:8px;max-width:min(560px,calc(100vw - 20px));",
    "padding:8px 8px 8px 15px;border-radius:999px;background:#111827;color:#fff;",
    "box-shadow:0 10px 30px rgba(15,23,42,.35),0 2px 6px rgba(15,23,42,.2);",
    "font:600 13.5px/1.25 -apple-system,BlinkMacSystemFont,'Pretendard','Apple SD Gothic Neo','Malgun Gothic',sans-serif;",
    "letter-spacing:-.01em;transition:transform .3s cubic-bezier(.22,.9,.28,1),opacity .3s;opacity:.98}",
    ".pwup-bar.in{transform:translate(-50%,0)}",
    ".pwup-bar b{font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    ".pwup-bar button{font:inherit;border:0;cursor:pointer;-webkit-tap-highlight-color:transparent}",
    ".pwup-go{background:#22c55e;color:#04210f;padding:7px 13px;border-radius:999px;white-space:nowrap;font-weight:800}",
    ".pwup-go:disabled{opacity:.6}",
    ".pwup-x{background:rgba(255,255,255,.14);color:#fff;width:26px;height:26px;border-radius:999px;font-size:15px;line-height:1;flex:0 0 auto}",
    ".pwup-toast{position:fixed;left:50%;bottom:calc(env(safe-area-inset-bottom,0px) + 78px);transform:translate(-50%,16px);",
    "z-index:2147483002;background:rgba(17,24,39,.95);color:#fff;padding:10px 16px;border-radius:999px;",
    "font:600 13px/1.3 -apple-system,BlinkMacSystemFont,'Pretendard','Apple SD Gothic Neo','Malgun Gothic',sans-serif;",
    "box-shadow:0 8px 24px rgba(15,23,42,.3);opacity:0;transition:opacity .22s,transform .22s;pointer-events:none;max-width:calc(100vw - 32px)}",
    ".pwup-toast.in{opacity:1;transform:translate(-50%,0)}",
    ".pwup-chip{position:fixed;left:0;top:50%;transform:translateY(-50%);z-index:2147482900;width:26px;height:46px;",
    "border-radius:0 12px 12px 0;border:0;background:rgba(17,24,39,.45);color:#fff;font-size:14px;line-height:1;",
    "display:grid;place-items:center;backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);opacity:0;",
    "pointer-events:none;transition:opacity .3s;-webkit-tap-highlight-color:transparent;cursor:pointer}",
    ".pwup-chip.in{opacity:.72;pointer-events:auto}",
    ".pwup-sheet{position:fixed;inset:0;z-index:2147483003;background:rgba(15,23,42,.55);display:none;align-items:flex-end;justify-content:center;",
    "font:500 14px/1.5 -apple-system,BlinkMacSystemFont,'Pretendard','Apple SD Gothic Neo','Malgun Gothic',sans-serif}",
    ".pwup-sheet.in{display:flex}",
    ".pwup-card{background:#fff;color:#111827;width:100%;max-width:520px;border-radius:18px 18px 0 0;padding:18px 18px 22px;",
    "box-shadow:0 -6px 30px rgba(15,23,42,.25)}",
    ".pwup-card h4{margin:0 0 10px;font-size:16px}",
    ".pwup-card p{margin:0 0 14px;color:#374151}",
    ".pwup-card button{width:100%;font:inherit;font-weight:700;border:0;border-radius:12px;padding:12px;",
    "background:#111827;color:#fff;cursor:pointer}"
  ].join("");

  function style() {
    if (document.getElementById("pwup-style")) return;
    var s = document.createElement("style");
    s.id = "pwup-style";
    s.textContent = CSS;
    (document.head || document.documentElement).appendChild(s);
  }

  /* ── 토스트 ── */
  var toastEl = null, toastTimer = 0;
  function toast(msg) {
    style();
    if (!toastEl) {
      toastEl = put("pwup-toast", "div", "");
      toastEl.className = "pwup-toast";
      toastEl.setAttribute("role", "status");
      (document.body || document.documentElement).appendChild(toastEl);
    }
    toastEl.textContent = msg;
    requestAnimationFrame(function () { toastEl.classList.add("in"); });
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { if (toastEl) toastEl.classList.remove("in"); }, 2600);
  }

  /* ── 무중단 업그레이드 보호 (2026-12-16 · 대표 지시 "유저 작업이 끊기거나 날아가지 않도록") ──
   *  AI 응답 수신·에이전트·루프·입력 작업 중에는 자동 새로고침(location.reload)이나 강제 업데이트를 하지 않는다.
   *  ① window.__busyUpdating = true           — 앱이 직접 '지금 작업 중'을 알린다
   *  ② window.__pwaBusyCount > 0 / window.__activeRequests > 0 — 진행 중 요청 수
   *  ③ body[data-busy="1"] · .is-busy · .streaming · html[data-busy="1"] — 화면이 작업 중 표시
   *  ④ 진행 중인 fetch 중 onrender.com · /api/ · chat/completions · stream 이 하나라도 있으면 작업 중으로 본다
   *  「업데이트 받기」를 누른 뒤에도 작업이 끝나는 순간까지 기다렸다가 적용한다.
   */
  var busyFetch = 0;
  window.__pwaBusyCount = Number(window.__pwaBusyCount || 0);
  function countsAsBusyFetch(url) {
    try {
      var u = String(url || "");
      if (/version\.json|pwa-update\.js|sw\.js|manifest/.test(u)) return false;
      return /onrender\.com|\/api\/|chat\/completions|stream/i.test(u);
    } catch (e) { return false; }
  }
  try {
    if (typeof window.fetch === "function" && !window.__pwaFetchWrapped) {
      var _pwaOrigFetch = window.fetch.bind(window);
      window.fetch = function (input, init) {
        var url = (typeof input === "string") ? input : ((input && input.url) || "");
        var mine = countsAsBusyFetch(url);
        if (mine) { busyFetch++; window.__pwaBusyCount = busyFetch; }
        var p = _pwaOrigFetch(input, init);
        var done = function () {
          if (!mine) return;
          mine = false;
          busyFetch = Math.max(0, busyFetch - 1);
          window.__pwaBusyCount = busyFetch;
          poke();
        };
        try { p.then(done, done); } catch (e) { done(); }
        return p;
      };
      window.__pwaFetchWrapped = true;
    }
  } catch (e) {}

  function busyNow() {
    try {
      if (window.__busyUpdating === true) return true;
      if (Number(window.__pwaBusyCount || 0) > 0) return true;
      if (Number(window.__activeRequests || 0) > 0) return true;
      if (window.CPT_STATE && (window.CPT_STATE.busy || window.CPT_STATE.running)) return true;
      var ae = document.activeElement;      /* 입력 중인 칸에 내용이 남아 있으면 새로고침하지 않는다 */
      if (ae && (ae.tagName === "TEXTAREA" || ae.tagName === "INPUT")) {
        var ty = String(ae.type || "text").toLowerCase();
        if (ty !== "checkbox" && ty !== "radio" && ty !== "button" && ty !== "submit" && String(ae.value || "").trim().length > 0) return true;
      }
      var h = document.documentElement;
      if (h && h.getAttribute("data-busy") === "1") return true;
      var b = document.body;
      if (b) {
        if (b.getAttribute("data-busy") === "1") return true;
        if (b.classList && (b.classList.contains("streaming") || b.classList.contains("is-busy"))) return true;
        if (b.querySelector && b.querySelector('[data-busy="1"],.is-busy,.streaming')) return true;
      }
    } catch (e) {}
    return false;
  }

  var pendingApply = false, idleTimer = null;
  function poke() {
    if (pendingApply && !state.applying && !busyNow()) {
      pendingApply = false;
      apply();
    }
  }
  function watchIdle() {
    if (idleTimer) return;
    idleTimer = setInterval(function () {
      if (!pendingApply) { clearInterval(idleTimer); idleTimer = null; return; }
      if (state.applying) return;
      if (!busyNow()) {
        clearInterval(idleTimer); idleTimer = null;
        pendingApply = false;
        apply();
      }
    }, 1500);
  }

  /* ── 새 버전 배너 ── */
  var bar = null;
  function showBanner() {
    if (!document.body) return;
    style();
    var c = t();
    if (!bar) {
      bar = put("pwup-bar", "div", "");
      bar.className = "pwup-bar";
      bar.setAttribute("role", "status");
      var txt = put("", "b", "");
      txt.textContent = "🔄 " + c.avail;
      var go = put("pwup-go", "button", "");
      go.className = "pwup-go";
      go.type = "button";
      go.textContent = c.go;
      go.addEventListener("click", function () { apply(); });
      var x = put("pwup-x", "button", "");
      x.className = "pwup-x";
      x.type = "button";
      x.setAttribute("aria-label", c.later);
      x.innerHTML = "&times;";
      x.addEventListener("click", function () { hideBanner(true); });
      bar.appendChild(txt); bar.appendChild(go); bar.appendChild(x);
      document.body.appendChild(bar);
    }
    requestAnimationFrame(function () { if (bar) bar.classList.add("in"); });
    state.available = true;
  }
  function hideBanner(dismissed) {
    if (dismissed && state.deployed) { try { sessionStorage.setItem(NS + "dismiss", state.deployed); } catch (e) {} }
    if (!bar) return;
    var b = bar; bar = null;
    b.classList.remove("in");
    setTimeout(function () { if (b.parentNode) b.parentNode.removeChild(b); }, 320);
  }

  /* ── 수동 「업데이트 확인」 (설치본에서만 조용히) ── */
  var chip = null;
  function chipShow() {
    if (MODE !== "full" || !standalone() || !document.body) return;
    style();
    if (!chip) {
      chip = put("pwup-chip", "button", "");
      chip.className = "pwup-chip";
      chip.type = "button";
      chip.textContent = "⟳";
      chip.setAttribute("aria-label", t().check);
      chip.title = t().check;
      chip.addEventListener("click", function () { check(true); });
      document.body.appendChild(chip);
    }
    chip.classList.add("in");
    clearTimeout(chip._t);
    chip._t = setTimeout(function () { if (chip) chip.classList.remove("in"); }, 20000);
  }
  /* 화면 아래 고정 탭바(하단 내비)가 있으면 그 높이만큼 띄운다. */
  function bottomClearance() {
    try {
      var x = Math.round(window.innerWidth / 2), y = Math.round(window.innerHeight - 4);
      var stack = document.elementsFromPoint ? document.elementsFromPoint(x, y)
                                             : [document.elementFromPoint(x, y)];
      for (var k = 0; k < stack.length; k++) {
        var n = stack[k];
        for (var i = 0; n && i < 8; i++) {
          var cs = window.getComputedStyle(n);
          if (cs.position === "fixed" || cs.position === "sticky") {
            var r = n.getBoundingClientRect();
            if (r.height > 20 && r.height < 190 && r.bottom >= window.innerHeight - 8 &&
                r.width > window.innerWidth * 0.4) {
              return Math.round(r.height);
            }
            break;
          }
          n = n.parentElement;
        }
      }
    } catch (e) {}
    return 0;
  }

  /* ── 설치 배너 (기존 설치 안내가 없을 때만) ── */
  var bip = null, installEl = null;
  function otherInstaller() {
    return !!(window.__newIconLoaded || window.__pwaInstallLoaded || window.__shipInstall);
  }
  function isIOS() {
    var ua = navigator.userAgent || "";
    return /iPad|iPhone|iPod/.test(ua) || (/Macintosh/.test(ua) && "ontouchend" in document);
  }
  function installSheet() {
    style();
    var sheet = document.getElementById("pwup-sheet");
    if (!sheet) {
      sheet = put("pwup-sheet", "div", "");
      sheet.className = "pwup-sheet";
      sheet.id = "pwup-sheet";
      var card = put("pwup-card", "div", "");
      card.className = "pwup-card";
      var h = put("", "h4", ""); h.textContent = "📲 " + t().install;
      var p = put("", "p", "");
      p.textContent = isIOS() ? t().ios
        : "크롬 오른쪽 위 ⋮ 메뉴 → 「앱 설치」 또는 「홈 화면에 추가」를 누르면 됩니다.";
      var b = put("pwup-sheet-x", "button", "");
      b.type = "button"; b.textContent = t().installClose;
      b.addEventListener("click", function () { sheet.classList.remove("in"); });
      card.appendChild(h); card.appendChild(p); card.appendChild(b);
      sheet.appendChild(card);
      sheet.addEventListener("click", function (e) { if (e.target === sheet) sheet.classList.remove("in"); });
      (document.body || document.documentElement).appendChild(sheet);
    }
    sheet.classList.add("in");
  }
  function showInstall() {
    if (otherInstaller() || standalone() || !document.body) return;
    style();
    if (!installEl) {
      installEl = put("pwup-install", "div", "");
      installEl.className = "pwup-bar";
      installEl.style.top = "auto";
      installEl.style.bottom = "calc(env(safe-area-inset-bottom,0px) + 16px)";
      installEl.style.transform = "translate(-50%,16px)";
      var go = put("pwup-install-go", "button", "");
      go.className = "pwup-go";
      go.type = "button";
      go.textContent = "📲 " + t().install;
      go.addEventListener("click", install);
      var x = put("pwup-install-x", "button", "");
      x.className = "pwup-x"; x.type = "button"; x.setAttribute("aria-label", t().installClose);
      x.innerHTML = "&times;";
      x.addEventListener("click", function () {
        try { localStorage.setItem(NS + "install", "1"); } catch (e) {}
        hideInstall();
      });
      installEl.appendChild(go); installEl.appendChild(x);
      document.body.appendChild(installEl);
      requestAnimationFrame(function () { if (installEl) installEl.classList.add("in"); });
    }
    state.installable = true;
  }
  function hideInstall() {
    if (!installEl) return;
    var e = installEl; installEl = null;
    e.classList.remove("in");
    setTimeout(function () { if (e.parentNode) e.parentNode.removeChild(e); }, 320);
  }
  function install() {
    if (bip) {
      var ev = bip; bip = null;
      try { ev.prompt(); } catch (e) { installSheet(); return; }
      if (ev.userChoice && ev.userChoice.then) {
        ev.userChoice.then(function (c) {
          if (c && c.outcome === "accepted") {
            try { localStorage.setItem(NS + "install", "1"); } catch (e) {}
            hideInstall();
          } else { installSheet(); }
        }).catch(function () {});
      }
      return;
    }
    installSheet();
  }
  window.addEventListener("beforeinstallprompt", function (e) {
    bip = e;
    state.installable = true;
    if (!otherInstaller()) {
      try { e.preventDefault(); } catch (err) {}
      var dismissed = null;
      try { dismissed = localStorage.getItem(NS + "install"); } catch (err) {}
      if (!dismissed) setTimeout(showInstall, 1200);
    }
  });
  window.addEventListener("appinstalled", function () {
    bip = null; state.installable = false;
    try { localStorage.setItem(NS + "install", "1"); } catch (e) {}
    hideInstall();
    toast("✅ 홈 화면에 설치했습니다");
  });

  /* ── 새 버전 확인 ── */
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  async function deployedVersion() {
    try {
      var r = await fetch(VERSION_URL + "?t=" + Date.now(), { cache: "no-store", credentials: "same-origin" });
      if (!r.ok) return null;
      var j = await r.json();
      return j && j.v ? String(j.v) : null;
    } catch (e) { return null; }
  }

  /* 이미 「업데이트 받기」로 올린 배포본이면, 화면 표식이 아직 옛 것이어도 다시 배너를 띄우지 않는다. */
  function appliedBefore(dv) {
    try { return !!dv && localStorage.getItem(NS + "applied") === dv; } catch (e) { return false; }
  }
  function dismissedBefore(dv) {
    try { return !!dv && sessionStorage.getItem(NS + "dismiss") === dv; } catch (e) { return false; }
  }

  async function check(manual) {
    if (manual) toast(t().checking);
    var found = false, why = "";
    var dv = await deployedVersion();
    if (dv) {
      state.deployed = dv;
      if (dv !== PAGE_V && !appliedBefore(dv)) { found = true; why = "version"; }
      if (dv === PAGE_V) { try { localStorage.setItem(NS + "applied", dv); } catch (e) {} }
    }
    if (!found && "serviceWorker" in navigator) {
      try {
        var reg = await navigator.serviceWorker.getRegistration(ROOT);
        if (reg) {
          try { await reg.update(); } catch (e) {}
          for (var i = 0; i < 6 && !reg.waiting && !reg.installing; i++) await sleep(200);
          if (reg.waiting && navigator.serviceWorker.controller) { found = true; why = "waiting"; }
          else if (reg.installing) {
            for (var k = 0; k < 10 && reg.installing && reg.installing.state !== "installed" && reg.installing.state !== "activated"; k++) await sleep(200);
            if (reg.waiting && navigator.serviceWorker.controller) { found = true; why = "waiting"; }
          }
        }
      } catch (e) {}
    }
    state.newVersion = found;
    state.reason = why;
    if (found) {
      if (manual || !dismissedBefore(state.deployed)) showBanner();
    } else {
      state.available = false;
      hideBanner();
      if (manual) toast("✅ " + t().latest + (state.deployed ? " · v" + state.deployed : ""));
    }
    return { new: found, reason: why, deployed: state.deployed, page: PAGE_V };
  }

  /* ── 업데이트 적용: 아이콘은 그대로, 화면만 새 버전으로 ── */
  var reloaded = false;
  function reloadOnce() {
    if (reloaded) return;
    if (busyNow()) {           /* 작업 중에는 새로고침을 미룬다 — 일이 날아가지 않게 */
      pendingApply = true;
      state.applying = false;
      watchIdle();
      return;
    }
    reloaded = true;
    try { location.reload(); } catch (e) { location.href = location.href; }
  }
  function waitState(sw) {
    return new Promise(function (res) {
      if (!sw) return res();
      if (/installed|activated|redundant/.test(sw.state)) return res();
      var h = function () {
        if (/installed|activated|redundant/.test(sw.state)) { sw.removeEventListener("statechange", h); res(); }
      };
      sw.addEventListener("statechange", h);
      setTimeout(function () { sw.removeEventListener("statechange", h); res(); }, 7000);
    });
  }

  async function apply() {
    if (state.applying) return;
    if (busyNow()) {           /* 작업 중이면 끝날 때까지 기다렸다가 적용 */
      pendingApply = true;
      var gb = bar && bar.querySelector(".pwup-go");
      if (gb) { gb.disabled = true; gb.textContent = t().busyWaitShort || t().updating; }
      toast(t().busyWait || t().updating);
      watchIdle();
      return;
    }
    state.applying = true;
    if (state.deployed) { try { localStorage.setItem(NS + "applied", state.deployed); } catch (e) {} }
    var go = bar && bar.querySelector(".pwup-go");
    if (go) { go.disabled = true; go.textContent = t().updating; }
    toast(t().updating);
    setTimeout(reloadOnce, 6000);                       // 어떤 경우에도 6초 뒤에는 새로 연다

    try {
      if ("serviceWorker" in navigator) {
        navigator.serviceWorker.addEventListener("controllerchange", function () {
          setTimeout(reloadOnce, 150);
        });
        var reg = await navigator.serviceWorker.getRegistration(ROOT);
        if (reg) {
          if (!reg.waiting && !reg.installing) { try { await reg.update(); } catch (e) {} await sleep(400); }
          if (reg.installing) await waitState(reg.installing);
          if (reg.waiting) {
            try { reg.waiting.postMessage({ type: "SKIP_WAITING" }); } catch (e) {}
            await sleep(1500);
          }
        }
      }
    } catch (e) {}
    reloadOnce();
  }

  /* ── 서비스워커 등록 + 새 버전 감지 ── */
  function onReg(reg) {
    if (!reg) return;
    state.registered = true;
    if (reg.waiting && navigator.serviceWorker.controller) showBanner();
    reg.addEventListener("updatefound", function () {
      var sw = reg.installing;
      if (!sw) return;
      sw.addEventListener("statechange", function () {
        if (sw.state === "installed" && navigator.serviceWorker.controller) {
          state.newVersion = true;
          showBanner();
        }
      });
    });
  }

  function boot() {
    state.standalone = standalone();
    if (MODE !== "full") {                     // 업데이트만 (설치·서비스워커 등록 안 함)
      check(false);
      setInterval(function () { check(false); }, 15 * 60 * 1000);
      document.addEventListener("visibilitychange", function () {
        if (document.visibilityState === "visible") check(false);
      });
      return;
    }
    if (location.protocol === "https:" || /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname)) {
      if ("serviceWorker" in navigator) {
        navigator.serviceWorker.register(SW_URL, { scope: ROOT, updateViaCache: "none" })
          .then(onReg)
          .catch(function () { /* 등록 실패는 앱 동작에 영향 없음 */ });
      }
    }
    chipShow();
    check(false);
    setInterval(function () { check(false); }, 10 * 60 * 1000);
    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState === "visible") {
        chipShow();
        check(false);
      }
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
