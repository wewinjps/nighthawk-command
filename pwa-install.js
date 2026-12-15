/*! 📲 바탕화면 앱 설치 — 4대 앱 공통 설치기 (2026-12-14 · pwa-install.js v1)
 *
 * 왜 이 파일이 필요한가
 *   · 크롬은 '설치 창(beforeinstallprompt)'을 아무 때나 주지 않는다. 잡아 두었다가 내가 누를 때 띄운다.
 *   · 피클·카톡 같은 인앱 브라우저(WebView)에서는 설치 자체가 막힌다 → 크롬으로 빠져나가는 길을 준다(intent://).
 *   · 앱마다 manifest·id 가 달라야 홈 화면에 '각각 다른 앱'으로 설치된다(이 파일은 그 판정만 돕는다).
 *
 * 붙이는 법 (한 줄)
 *   <script src="pwa-install.js?v=20261214a" data-app="night" data-name="나이트 지휘실" defer></script>
 *   data-app   : 앱 키(기록용)   data-name : 화면에 보일 앱 이름
 *
 * 원칙
 *   · 설치 유도일 뿐, 결제·로그인·개인정보 입력을 요구하지 않는다.
 *   · iframe 안(다른 페이지에 박힌 화면)에서는 조용히 아무것도 하지 않는다.
 *   · 서비스워커가 없으면 스스로 등록한다(설치 조건 충족).
 */
(function () {
  "use strict";
  if (window.__PWA_INSTALL__) return;

  var CS = document.currentScript || (function () {
    var s = document.querySelectorAll("script[src*='pwa-install.js']");
    return s.length ? s[s.length - 1] : null;
  })();
  var APP = (CS && CS.getAttribute("data-app")) || "app";
  var NAME = (CS && CS.getAttribute("data-name")) || (document.title || "앱").trim() || "앱";
  /* data-bar="off" — 화면 자체에 설치 안내(카드·버튼)가 있는 앱에서는 위쪽 설치 띠를 띄우지 않는다.
     단, 피클·카톡 같은 인앱 브라우저에서는 '크롬에서 열기' 안내가 유일한 길이라 그대로 띄운다. */
  var NOBAR = !!(CS && CS.getAttribute("data-bar") === "off");

  var V = "20261216a";
  var deferred = null;       /* beforeinstallprompt 이벤트 */
  var installed = false;
  var bar = null;
  var sheetEl = null;
  var autoTried = false;

  var K_SESSION = "pi.dismiss." + V;
  var K_STANDALONE = "pi.standalone." + V;

  /* ── 환경 판정 ─────────────────────────────────────────────── */
  function inFrame() {
    try { return window.top !== window.self; } catch (e) { return true; }
  }
  function isStandalone() {
    try {
      if (window.navigator.standalone === true) return true;
      var qs = ["(display-mode: standalone)", "(display-mode: minimal-ui)", "(display-mode: fullscreen)", "(display-mode: window-controls-overlay)"];
      for (var i = 0; i < qs.length; i++) {
        if (window.matchMedia && window.matchMedia(qs[i]).matches) return true;
      }
      if (/[?&]pwa=1/.test(location.search)) return true;   /* 설치된 앱에서 여는 표시 */
    } catch (e) {}
    return false;
  }
  function isIOS() {
    var ua = navigator.userAgent || "";
    if (/iPad|iPhone|iPod/.test(ua)) return true;
    return /Macintosh/.test(ua) && ("ontouchend" in document);
  }
  function isAndroid() { return /Android/i.test(navigator.userAgent || ""); }

  /* 인앱 브라우저(WebView) 판정 — 여기서는 설치 창이 절대 뜨지 않는다 */
  function isWebView() {
    var ua = navigator.userAgent || "";
    if (isIOS()) return !/Safari/.test(ua);                     /* iOS 는 Safari 만 설치 가능 */
    if (!isAndroid()) return false;
    if (/;\s*wv[;)]/i.test(ua)) return true;                    /* 안드로이드 웹뷰 표준 표식 */
    if (/Version\/[\d.]+.*Chrome\/[\d.]+.*Mobile/i.test(ua)) return true; /* 구형 웹뷰 */
    if (/(KAKAOTALK|NAVER|DaumApps|FBAN|FBAV|Instagram|Line\/|everytime|Pickle|wadiz|Toss)/i.test(ua)) return true;
    if (/SamsungBrowser/i.test(ua)) return false;
    if (/Chrome\/\d+/i.test(ua)) return false;
    return true;                                                /* 크롬도 삼성도 아니면 웹뷰로 본다 */
  }

  /* ── 크롬으로 빠져나가는 intent 주소 ───────────────────────────
     질의문자열(?view=…)은 intent 안에서 깨질 수 있어 넣지 않는다(경로만). */
  function chromeIntent() {
    var host = location.host.replace(/^https?:\/\//, "");
    return "intent://" + host + location.pathname + "#Intent;scheme=https;package=com.android.chrome;end";
  }
  function pageUrl() { return location.origin + location.pathname; }

  /* ── 저장 ─────────────────────────────────────────────────── */
  function store(kind, key, val) { try { window[kind].setItem(key, val); } catch (e) {} }
  function read(kind, key) { try { return window[kind].getItem(key); } catch (e) { return null; } }

  /* ── 스타일 ───────────────────────────────────────────────── */
  var CSS = [
    ".pi-bar{position:fixed;left:50%;top:calc(6px + env(safe-area-inset-top));transform:translate(-50%,-140%);",
    "z-index:2147483400;display:flex;align-items:center;gap:8px;max-width:calc(100vw - 104px);padding:8px 8px 8px 13px;",
    "border-radius:999px;background:linear-gradient(100deg,#101A2E,#1E3155 55%,#101A2E);color:#FFF6DC;",
    "border:1px solid rgba(233,201,118,.5);box-shadow:0 12px 28px rgba(6,10,20,.34);",
    "font:800 12.5px/1.2 Pretendard,-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Malgun Gothic',sans-serif;",
    "letter-spacing:-.01em;transition:transform .28s cubic-bezier(.22,.9,.28,1);-webkit-tap-highlight-color:transparent}",
    ".pi-bar.in{transform:translate(-50%,0)}",
    /* 설치 띠가 떠 있는 동안 화면 내용을 그만큼 내려 헤더를 가리지 않는다 (2026-12-15 대표 지적) */
    "html.pi-bar-open #appFrame{top:var(--pi-bar-h,64px);bottom:auto;height:calc(100% - var(--pi-bar-h,64px));box-sizing:border-box}",
    "html.pi-bar-open #boot{inset:var(--pi-bar-h,64px) 0 0 0}",
    "html.pi-bar-open .chatpane{padding-top:calc(var(--pi-bar-h,0px) + env(safe-area-inset-top))}",
    "html.pi-bar-open .drawer-head{padding-top:calc(var(--pi-bar-h,0px) + env(safe-area-inset-top) + 12px)}",
    "@media (max-width:700px){",
    "html.pi-bar-open .chatpane{top:var(--pi-bar-h,64px)!important;bottom:0!important;height:auto!important;max-height:100%!important}",
    "html.pi-bar-open .drawer-panel{top:var(--pi-bar-h,64px)!important}",
    "}",
    ".pi-bar button{font:inherit;border:0;background:none;color:inherit;cursor:pointer}",
    ".pi-bar .pi-go{display:inline-flex;align-items:center;gap:6px;padding:4px 2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    ".pi-bar .pi-go .e{font-size:14px;line-height:1}",
    ".pi-bar .pi-x{flex:0 0 auto;width:26px;height:26px;border-radius:999px;background:rgba(255,255,255,.14);",
    "display:grid;place-items:center;font-size:14px;font-weight:700}",
    ".pi-wrap{position:fixed;inset:0;z-index:2147483500;display:grid;place-items:center;padding:16px;",
    "background:rgba(6,10,18,.6);-webkit-backdrop-filter:blur(5px);backdrop-filter:blur(5px);",
    "font:400 14px/1.55 Pretendard,-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Malgun Gothic',sans-serif}",
    ".pi-card{width:min(440px,100%);max-height:88vh;overflow:auto;background:#fff;color:#12161F;border-radius:22px;",
    "padding:20px 18px 16px;box-shadow:0 26px 64px rgba(5,10,20,.45);animation:piIn .2s ease-out}",
    "@keyframes piIn{from{opacity:0;transform:translateY(12px) scale(.985)}to{opacity:1;transform:none}}",
    ".pi-h{display:flex;align-items:center;gap:8px;margin:0 0 4px;font-size:17.5px;font-weight:850;letter-spacing:-.02em}",
    ".pi-sub{margin:0 0 13px;color:#5A6478;font-size:12.8px;line-height:1.55}",
    ".pi-steps{list-style:none;margin:0 0 13px;padding:0}",
    ".pi-steps li{display:flex;gap:9px;padding:9px 11px;border-radius:12px;background:#F4F6FA;margin-bottom:6px;font-size:13.2px;line-height:1.45}",
    ".pi-steps li.hi{background:linear-gradient(180deg,#FFF8E4,#FFF1CE);border:1px solid #F0DCA6}",
    ".pi-steps b{color:#0B111F}",
    ".pi-num{flex:0 0 auto;width:20px;height:20px;border-radius:999px;background:#16233A;color:#FFF6DC;",
    "font-size:11px;font-weight:800;display:grid;place-items:center;margin-top:1px}",
    ".pi-warn{margin:0 0 13px;padding:11px 12px;border-radius:12px;background:#FFF1EE;border:1px solid #F7CFC6;",
    "color:#8A2E18;font-size:12.8px;line-height:1.55}",
    ".pi-url{margin:0 0 12px;padding:10px 11px;border-radius:11px;background:#0F1726;color:#CFE0FF;",
    "font:600 12px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;word-break:break-all}",
    ".pi-acts{display:flex;gap:8px;flex-wrap:wrap}",
    ".pi-btn{flex:1 1 130px;border:0;border-radius:13px;padding:13px 12px;font:800 13.5px/1.15 inherit;cursor:pointer;",
    "transition:transform .12s ease,filter .12s ease;white-space:nowrap}",
    ".pi-btn:active{transform:scale(.985)}",
    ".pi-btn.primary{background:linear-gradient(180deg,#22345A,#111C30);color:#FFF6DC;box-shadow:0 10px 22px rgba(14,22,38,.26)}",
    ".pi-btn.gold{background:linear-gradient(180deg,#FFEFC2,#EBCB7C);color:#2A2008}",
    ".pi-btn.ghost{background:#EDF0F6;color:#28313F}",
    ".pi-toast{position:fixed;left:50%;bottom:calc(22px + env(safe-area-inset-bottom));transform:translate(-50%,16px);",
    "z-index:2147483600;max-width:calc(100vw - 32px);padding:11px 16px;border-radius:999px;background:rgba(12,18,32,.96);",
    "color:#FFF6DC;font:800 13px/1.3 inherit;box-shadow:0 14px 34px rgba(6,10,20,.34);opacity:0;",
    "transition:opacity .24s ease,transform .24s ease;text-align:center}",
    ".pi-toast.in{opacity:1;transform:translate(-50%,0)}",
    "@media (prefers-color-scheme:dark){",
    ".pi-card{background:#14181F;color:#F2F5FA}.pi-sub{color:#9AA6B8}",
    ".pi-steps li{background:#1C222C}.pi-steps li.hi{background:#2A2415;border-color:#4E4222}.pi-steps b{color:#FFF6DC}",
    ".pi-warn{background:#2A1712;border-color:#5B2C20;color:#FFC9B8}",
    ".pi-btn.ghost{background:#222A36;color:#E6ECF5}}"
  ].join("");

  function style() {
    if (document.getElementById("pi-style")) return;
    var s = document.createElement("style");
    s.id = "pi-style";
    s.textContent = CSS;
    (document.head || document.documentElement).appendChild(s);
  }

  function toast(msg) {
    style();
    var t = document.createElement("div");
    t.className = "pi-toast";
    t.textContent = msg;
    document.body.appendChild(t);
    requestAnimationFrame(function () { t.classList.add("in"); });
    setTimeout(function () {
      t.classList.remove("in");
      setTimeout(function () { if (t.parentNode) t.parentNode.removeChild(t); }, 260);
    }, 2800);
  }

  /* ── 상단 설치 띠 ─────────────────────────────────────────── */
  function showBar() {
    if (isStandalone() || installed || inFrame()) return;
    if (read("sessionStorage", K_SESSION) === "1") return;
    style();
    if (!bar) {
      bar = document.createElement("div");
      bar.className = "pi-bar";
      bar.setAttribute("role", "region");
      bar.setAttribute("aria-label", NAME + " 앱 설치");

      var go = document.createElement("button");
      go.type = "button";
      go.className = "pi-go";
      var e = document.createElement("span");
      e.className = "e";
      e.setAttribute("aria-hidden", "true");
      e.textContent = "📲";
      var lbl = document.createElement("span");
      lbl.className = "pi-lbl";
      /* 360px 폰에서 오른쪽 언어 선택(#nhLang)을 가리지 않게 좁은 화면은 짧게 쓴다 */
      var narrow = (window.innerWidth || 999) < 412;
      lbl.textContent = isWebView()
        ? (narrow ? "크롬에서 열기" : ("크롬에서 열어 " + NAME + " 설치"))
        : (narrow ? (NAME + " 앱 설치") : (NAME + " — 바탕화면에 앱으로 설치"));
      go.appendChild(e);
      go.appendChild(lbl);
      go.addEventListener("click", click);

      var x = document.createElement("button");
      x.type = "button";
      x.className = "pi-x";
      x.setAttribute("aria-label", "설치 안내 닫기");
      x.innerHTML = "&times;";
      x.addEventListener("click", function () {
        store("sessionStorage", K_SESSION, "1");
        hideBar();
      });

      bar.appendChild(go);
      bar.appendChild(x);
      document.body.appendChild(bar);
    }
    requestAnimationFrame(function () {
      if (!bar) return;
      bar.classList.add("in");
      barSpace(bar.getBoundingClientRect().height + 12);
    });
    setTimeout(function () { if (!deferred) hideBar(); }, 16000);
  }
  function hideBar() { if (bar) bar.classList.remove("in"); barSpace(0); }

  /* 띠가 실제로 차지하는 높이만큼 화면(top 여백)을 확보한다 — 겹침 0건 (2026-12-15) */
  function barSpace(px) {
    try {
      var h = Math.max(0, Math.round(px || 0));
      document.documentElement.style.setProperty("--pi-bar-h", h + "px");
      if (h) document.documentElement.classList.add("pi-bar-open");
      else document.documentElement.classList.remove("pi-bar-open");
    } catch (e) {}
  }
  window.addEventListener("resize", function () {
    if (bar && bar.classList.contains("in")) barSpace(bar.getBoundingClientRect().height + 12);
  });

  /* ── 동작 ────────────────────────────────────────────────── */
  function click() {
    if (deferred) { promptInstall(); return; }
    if (isWebView()) { openSheet("webview"); return; }
    openSheet("browser");
  }

  function promptInstall() {
    var ev = deferred;
    deferred = null;
    try {
      ev.prompt();
    } catch (err) { openSheet("browser"); return; }
    if (ev.userChoice && ev.userChoice.then) {
      ev.userChoice.then(function (c) {
        if (c && c.outcome === "accepted") {
          installed = true;
          hideBar();
          toast(NAME + " 설치를 시작했어요. 홈 화면을 확인해 보세요.");
        } else {
          openSheet("browser");
        }
      }).catch(function () {});
    }
  }

  function copyUrl() {
    var u = pageUrl();
    function done() { toast("주소를 복사했어요. 크롬 주소창에 붙여넣어 주세요."); showUrl(u); }
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(u).then(done).catch(fallback);
        return;
      }
    } catch (e) {}
    fallback();
    function fallback() {
      try {
        var ta = document.createElement("textarea");
        ta.value = u;
        ta.setAttribute("readonly", "");
        ta.style.cssText = "position:fixed;left:-9999px;top:0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
      } catch (e) {}
      done();
    }
  }

  function showUrl(u) {
    var box = sheetEl && sheetEl.querySelector(".pi-url");
    if (!box) return;
    box.hidden = false;
    box.textContent = u;
  }

  function goChrome() {
    var intent = chromeIntent();
    try { location.href = intent; } catch (e) {}
    setTimeout(function () {
      if (document.visibilityState === "visible") showUrl(pageUrl());
    }, 1500);
  }

  /* ── 안내 카드 ───────────────────────────────────────────── */
  function openSheet(kind) {
    if (sheetEl) return;
    style();
    var wrap = document.createElement("div");
    wrap.className = "pi-wrap";
    wrap.setAttribute("role", "dialog");
    wrap.setAttribute("aria-modal", "true");
    wrap.setAttribute("aria-label", NAME + " 앱 설치 방법");

    var card = document.createElement("div");
    card.className = "pi-card";

    var h = document.createElement("h3");
    h.className = "pi-h";
    h.innerHTML = '<span aria-hidden="true">📲</span> ' + escapeHtml(NAME) + " 앱으로 설치";

    var sub = document.createElement("p");
    sub.className = "pi-sub";

    card.appendChild(h);
    card.appendChild(sub);

    /* ① 지금 인앱 브라우저(피클·카톡 등) — 설치가 막힌 상태 */
    if (kind === "webview") {
      sub.textContent = "지금은 앱 안의 브라우저라 설치 창이 뜨지 않아요. 크롬으로 열면 한 번에 설치됩니다.";
      var warn = document.createElement("p");
      warn.className = "pi-warn";
      warn.innerHTML = "아래 <b>[크롬에서 열기]</b>를 누르면 크롬으로 넘어갑니다.<br>넘어간 화면에서 다시 <b>[📲 설치]</b>를 눌러 주세요.";
      card.appendChild(warn);
    } else if (kind === "browser" && !deferred) {
      sub.textContent = "브라우저가 설치 창을 주지 않을 때는 아래 순서로 설치해 주세요.";
      sub.dataset.fallback = "1";
      card.appendChild(stepsForBrowser());
    } else {
      sub.textContent = "설치하면 홈 화면에 " + NAME + " 아이콘이 생기고, 주소창 없이 앱처럼 열립니다.";
    }

    /* 링크(복사용) */
    var urlBox = document.createElement("p");
    urlBox.className = "pi-url";
    urlBox.hidden = true;
    urlBox.textContent = pageUrl();
    card.appendChild(urlBox);

    var acts = document.createElement("div");
    acts.className = "pi-acts";

    if (deferred) {
      var go = document.createElement("button");
      go.type = "button";
      go.className = "pi-btn primary";
      go.textContent = "📲 지금 설치";
      go.addEventListener("click", function () { closeSheet(); promptInstall(); });
      acts.appendChild(go);
    }
    if (kind === "webview" || isWebView()) {
      var ch = document.createElement("button");
      ch.type = "button";
      ch.className = "pi-btn gold";
      ch.textContent = "🌐 크롬에서 열기";
      ch.addEventListener("click", goChrome);
      acts.appendChild(ch);
    }
    var cp = document.createElement("button");
    cp.type = "button";
    cp.className = "pi-btn ghost";
    cp.textContent = "🔗 링크 복사";
    cp.addEventListener("click", copyUrl);
    acts.appendChild(cp);

    var close = document.createElement("button");
    close.type = "button";
    close.className = "pi-btn ghost";
    close.hidden = deferred ? true : false;
    close.textContent = "닫기";
    close.addEventListener("click", closeSheet);
    acts.appendChild(close);

    card.appendChild(acts);

    if (kind !== "webview") {
      var tip = document.createElement("p");
      tip.className = "pi-sub";
      tip.style.margin = "11px 0 0";
      tip.innerHTML = "설치 후 홈 화면에 <b>" + escapeHtml(NAME) + "</b> 아이콘이 보이면 성공입니다. 예전에 만든 아이콘이 있으면 길게 눌러 지운 뒤 새로 설치해 주세요.";
      card.appendChild(tip);
    }

    wrap.appendChild(card);
    wrap.addEventListener("click", function (ev) { if (ev.target === wrap) closeSheet(); });
    document.addEventListener("keydown", onKey);
    document.body.appendChild(wrap);
    sheetEl = wrap;
  }

  function stepsForBrowser() {
    var ol = document.createElement("ol");
    ol.className = "pi-steps";
    var steps;
    if (isIOS()) {
      steps = [
        ["Safari 아래(또는 위)의 <b>공유 버튼 □↑</b> 을 누릅니다.", true],
        ["목록에서 <b>[홈 화면에 추가]</b> 를 고릅니다.", false],
        ["오른쪽 위 <b>[추가]</b> 를 누르면 아이콘이 생깁니다.", false]
      ];
    } else if (isAndroid()) {
      steps = [
        ["크롬 오른쪽 위 <b>⋮</b> 메뉴를 엽니다.", true],
        ["<b>[앱 설치]</b> (없으면 <b>[홈 화면에 추가]</b>)를 누릅니다.", false],
        ["<b>[설치]</b> 를 누르면 홈 화면에 아이콘이 생깁니다.", false]
      ];
    } else {
      steps = [
        ["주소창 오른쪽의 <b>설치 아이콘(⊕·모니터↓)</b> 을 누르거나 ⋮ 메뉴를 엽니다.", true],
        ["<b>[앱 설치]</b> / <b>[설치]</b> 를 고릅니다.", false],
        ["설치가 끝나면 새 창에서 앱처럼 열립니다.", false]
      ];
    }
    steps.forEach(function (st, i) {
      var li = document.createElement("li");
      if (st[1]) li.className = "hi";
      var n = document.createElement("span");
      n.className = "pi-num";
      n.textContent = String(i + 1);
      var d = document.createElement("span");
      d.innerHTML = st[0];
      li.appendChild(n);
      li.appendChild(d);
      ol.appendChild(li);
    });
    return ol;
  }

  function onKey(e) { if (e.key === "Escape") closeSheet(); }
  function closeSheet() {
    document.removeEventListener("keydown", onKey);
    if (!sheetEl) return;
    var s = sheetEl;
    sheetEl = null;
    if (s.parentNode) s.parentNode.removeChild(s);
  }

  function escapeHtml(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  /* ── 이벤트 ─────────────────────────────────────────────── */
  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferred = e;
    if (sheetEl) {
      var acts = sheetEl.querySelector(".pi-acts");
      if (acts && !acts.querySelector(".pi-btn.primary")) {
        var go = document.createElement("button");
        go.type = "button";
        go.className = "pi-btn primary";
        go.textContent = "📲 지금 설치";
        go.addEventListener("click", function () { closeSheet(); promptInstall(); });
        acts.insertBefore(go, acts.firstChild);
      }
      /* 이제 설치 창이 뜨니, ‘⋮ 메뉴로 설치하세요’ 안내는 사실과 달라진다 — 문장을 바꾼다 */
      var sub = sheetEl.querySelector(".pi-sub");
      if (sub && sub.dataset.fallback === "1") {
        sub.textContent = "설치하면 홈 화면에 " + NAME + " 아이콘이 생기고, 주소창 없이 앱처럼 열립니다.";
      }
    }
  });

  window.addEventListener("appinstalled", function () {
    installed = true;
    deferred = null;
    hideBar();
    closeSheet();
    toast(NAME + " 설치가 끝났어요. 홈 화면을 확인해 보세요.");
  });

  /* 서비스워커 — 설치 조건(등록된 워커) 충족 */
  function ensureSW() {
    try {
      if (!("serviceWorker" in navigator)) return;
      navigator.serviceWorker.getRegistrations().then(function (rs) {
        var here = location.pathname.replace(/[^/]*$/, "");
        var has = (rs || []).some(function (r) {
          try { return new URL(r.scope, location.href).pathname === here; } catch (e) { return false; }
        });
        if (has) return;
        navigator.serviceWorker.register("./sw.js").catch(function () {});
      }).catch(function () {
        try { navigator.serviceWorker.register("./sw.js").catch(function () {}); } catch (e) {}
      });
    } catch (e) {}
  }

  /* ── 부트 ───────────────────────────────────────────────── */
  /* 설치 조건 중 마지막 하나(서비스워커가 화면을 잡고 있는가)를 한 번만 맞춰 준다.
     night.html · faith.html 처럼 '설치하러 오는 첫 화면'에서만 1회 살짝 새로고침한다(무한 반복 없음). */
  function primeOnce() {
    try {
      if (!("serviceWorker" in navigator)) return;
      if (read("sessionStorage", "pi.prime." + V) === "1") return;
      if (navigator.serviceWorker.controller) return;
      store("sessionStorage", "pi.prime." + V, "1");
      setTimeout(function () {
        if (deferred || installed || isStandalone() || isWebView()) return;
        try { location.reload(); } catch (e) {}
      }, 1400);
    } catch (e) {}
  }

  function boot() {
    if (inFrame()) return;                       /* 박힌 화면(iframe)에서는 조용히 */
    ensureSW();
    if (isStandalone() || installed) return;     /* 이미 앱으로 열렸다 */

    if (!NOBAR && /(night|faith)\.html$/.test(location.pathname)) primeOnce();

    /* 인앱 브라우저로 들어온 경우 — 설치가 막히므로 한 번 크게 알려 준다 */
    if (isWebView() && !autoTried && read("sessionStorage", "pi.auto." + V) !== "1") {
      autoTried = true;
      store("sessionStorage", "pi.auto." + V, "1");
      setTimeout(function () { openSheet("webview"); }, 700);
      return;
    }
    /* 2026-12-15 대표 지적: 앱 본체(index.html) 위에 상단 설치 띠를 띄우면 앱 헤더를 가린다.
       띠는 '설치하러 오는 화면'(faith.html·night.html 등 #appFrame 화면)에서만 띄운다. */
    if (NOBAR) return;                           /* 화면 자체 설치 UI 가 있으면 띠는 생략 */
    if (!isInstallLane()) return;
    setTimeout(showBar, 900);
  }

  /* 설치 띠를 띄워도 되는 화면인가 — 설치 전용 래퍼만. 앱 셸은 제외. */
  function isInstallLane() {
    try {
      if (document.getElementById("appFrame")) return true;
      return /(faith|night|home)[-a-z0-9]*\.html$/i.test(location.pathname);
    } catch (e) { return false; }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  window.__PWA_INSTALL__ = {
    version: V,
    app: APP,
    name: NAME,
    get available() { return !!deferred; },
    get standalone() { return isStandalone(); },
    get webview() { return isWebView(); },
    prompt: function () { if (deferred) promptInstall(); else openSheet(isWebView() ? "webview" : "browser"); },
    sheet: openSheet,
    bar: showBar,
    intent: chromeIntent,
    url: pageUrl
  };
})();
