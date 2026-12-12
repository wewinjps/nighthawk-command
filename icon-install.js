/*! 📲 새 아이콘 받기 — 홈 화면 설치 한 번에 (2026-12-12b)
 *
 *  · beforeinstallprompt 를 잡아 두었다가 「📲 새 아이콘 받기」를 누르면 바로 설치 창을 띄운다.
 *  · 이미 예전 아이콘이 설치돼 있거나 브라우저가 설치 창을 주지 않으면,
 *    크롬·사파리 설치 경로와 '예전 아이콘 지우고 다시 받기' 안내를 띄운다.
 *  · 캐시·서비스워커를 비우고 최신 버전으로 다시 여는 버튼도 함께 준다.
 *
 *  의존성 없음. index.html 에 <script src="icon-install.js?v=20261212b" defer> 한 줄만 추가하면 된다.
 */
(function () {
  "use strict";
  if (window.__newIconLoaded) return;
  window.__newIconLoaded = true;

  var V = "20261212b";
  var deferred = null;
  var installed = false;
  var bar = null;
  var card = null;
  var mq = window.matchMedia ? window.matchMedia("(display-mode: standalone)") : null;

  var KEY_SESSION = "nil.dismiss." + V;
  var KEY_STANDALONE = "nil.standalone." + V;

  function store(kind, key, val) {
    try { window[kind].setItem(key, val); } catch (e) {}
  }
  function read(kind, key) {
    try { return window[kind].getItem(key); } catch (e) { return null; }
  }

  function isStandalone() {
    try {
      if (window.navigator.standalone === true) return true;
      if (mq && mq.matches) return true;
      var qs = ["(display-mode: minimal-ui)", "(display-mode: fullscreen)", "(display-mode: window-controls-overlay)"];
      for (var i = 0; i < qs.length; i++) {
        if (window.matchMedia && window.matchMedia(qs[i]).matches) return true;
      }
    } catch (e) {}
    return false;
  }

  function isIOS() {
    var ua = navigator.userAgent || "";
    if (/iPad|iPhone|iPod/.test(ua)) return true;
    return /Macintosh/.test(ua) && "ontouchend" in document;
  }
  function isAndroid() { return /Android/i.test(navigator.userAgent || ""); }

  /* ---------------------------------------------------------------- 스타일 */
  function style() {
    if (document.getElementById("nil-style")) return;
    var css = [
      ":root{--nil-gold:#E9C976;--nil-gold2:#FFF3CE;--nil-ink:#0C1220}",
      ".nil-bar{position:fixed;left:0;right:0;top:0;z-index:2147482000;display:flex;align-items:center;",
      "justify-content:center;gap:10px;height:36px;padding:0 12px;",
      "background:linear-gradient(100deg,#101A2E 0%,#1E3155 46%,#101A2E 100%);",
      "border-bottom:1px solid rgba(233,201,118,.44);color:#FFF6DC;",
      "font:700 12.5px/1 Pretendard,-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Malgun Gothic',sans-serif;",
      "letter-spacing:-.01em;box-shadow:0 8px 20px rgba(6,10,20,.28);",
      "transform:translateY(-104%);transition:transform .3s cubic-bezier(.22,.9,.28,1),top .16s ease;",
      "-webkit-tap-highlight-color:transparent}",
      ".nil-bar.in{transform:translateY(0)}",
      ".nil-go{display:inline-flex;align-items:center;gap:7px;border:0;background:none;color:inherit;",
      "font:inherit;cursor:pointer;padding:4px 2px;white-space:nowrap}",
      ".nil-go .e{font-size:14px;line-height:1}",
      ".nil-new{font-style:normal;font-size:9.5px;font-weight:800;letter-spacing:.06em;color:#121A2B;",
      "background:linear-gradient(180deg,var(--nil-gold2),var(--nil-gold));border-radius:999px;padding:3px 6px}",
      ".nil-x{width:26px;height:26px;flex:0 0 auto;border:0;border-radius:999px;cursor:pointer;",
      "background:rgba(255,255,255,.13);color:#FFF6DC;font:700 14px/1 sans-serif;display:grid;place-items:center;padding:0}",
      ".nil-x:hover{background:rgba(255,255,255,.22)}",
      "@media (max-width:420px){.nil-bar{font-size:12px;gap:7px}}",
      /* 예전 설치 버튼(#installBtn)은 이 띠 하나로 통합한다 */
      "#installBtn{display:none!important}",
      /* 안내 모달 */
      ".nil-wrap{position:fixed;inset:0;z-index:2147483000;display:grid;place-items:center;padding:18px;",
      "background:rgba(6,10,18,.58);-webkit-backdrop-filter:blur(6px);backdrop-filter:blur(6px);",
      "font:400 14px/1.5 Pretendard,-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Malgun Gothic',sans-serif}",
      ".nil-card{width:min(430px,100%);max-height:86vh;overflow:auto;background:#fff;color:#12161F;",
      "border-radius:20px;padding:20px 18px 16px;box-shadow:0 24px 60px rgba(5,10,20,.4);",
      "animation:nilPop .22s ease-out}",
      "@keyframes nilPop{from{opacity:0;transform:translateY(10px) scale(.98)}to{opacity:1;transform:none}}",
      ".nil-h{display:flex;align-items:center;gap:9px;font-size:17px;font-weight:800;letter-spacing:-.02em;margin:0 0 4px}",
      ".nil-sub{color:#5C6577;font-size:12.5px;margin:0 0 14px}",
      ".nil-steps{list-style:none;margin:0 0 14px;padding:0}",
      ".nil-steps li{display:flex;gap:10px;padding:9px 11px;border-radius:12px;background:#F5F7FA;margin-bottom:7px;",
      "font-size:13.5px;line-height:1.45}",
      ".nil-steps li.hi{background:linear-gradient(180deg,#FFF8E4,#FFF1CE);border:1px solid #F0DCA6}",
      ".nil-steps b{color:#0C1220}",
      ".nil-num{flex:0 0 auto;width:20px;height:20px;border-radius:999px;background:#16233A;color:#FFF6DC;",
      "font-size:11px;font-weight:800;display:grid;place-items:center;margin-top:1px}",
      ".nil-note{font-size:12.5px;color:#6A4E12;background:#FFF7E0;border:1px solid #F2DFAC;border-radius:12px;",
      "padding:10px 12px;margin:0 0 14px;line-height:1.5}",
      ".nil-acts{display:flex;gap:8px;flex-wrap:wrap}",
      ".nil-btn{flex:1 1 150px;border:0;border-radius:12px;padding:12px 12px;font:700 13px/1.15 inherit;cursor:pointer;white-space:nowrap;",
      "transition:transform .12s ease,filter .12s ease}",
      ".nil-btn:active{transform:scale(.985)}",
      ".nil-btn.primary{background:linear-gradient(180deg,#22345A,#111C30);color:#FFF6DC;",
      "box-shadow:0 8px 20px rgba(14,22,38,.28)}",
      ".nil-btn.ghost{background:#EEF1F6;color:#28313F}",
      ".nil-btn.gold{background:linear-gradient(180deg,#FFEFC2,#EBCB7C);color:#2A2008}",
      ".nil-toast{position:fixed;left:50%;bottom:calc(22px + env(safe-area-inset-bottom));transform:translate(-50%,16px);",
      "z-index:2147483600;max-width:calc(100vw - 32px);padding:11px 16px;border-radius:999px;",
      "background:rgba(12,18,32,.95);color:#FFF6DC;font:700 13px/1.3 inherit;box-shadow:0 14px 34px rgba(6,10,20,.34);",
      "opacity:0;transition:opacity .24s ease,transform .24s ease;text-align:center}",
      ".nil-toast.in{opacity:1;transform:translate(-50%,0)}",
      "@media (prefers-color-scheme:dark){",
      ".nil-card{background:#14181F;color:#F2F5FA}.nil-sub{color:#9AA6B8}",
      ".nil-steps li{background:#1C222C}.nil-steps li.hi{background:#2A2415;border-color:#4E4222}",
      ".nil-steps b{color:#FFF6DC}.nil-note{background:#241E0E;border-color:#4A3D1C;color:#F0DCA6}",
      ".nil-btn.ghost{background:#222A36;color:#E6ECF5}}"
    ].join("");
    var s = document.createElement("style");
    s.id = "nil-style";
    s.textContent = css;
    (document.head || document.documentElement).appendChild(s);
  }

  /* ---------------------------------------------------------------- 토스트 */
  function toast(msg) {
    style();
    var t = document.createElement("div");
    t.className = "nil-toast";
    t.textContent = msg;
    document.body.appendChild(t);
    requestAnimationFrame(function () { t.classList.add("in"); });
    setTimeout(function () {
      t.classList.remove("in");
      setTimeout(function () { if (t.parentNode) t.parentNode.removeChild(t); }, 260);
    }, 2600);
  }

  /* ------------------------------------------------------- 상단 설치 띠(버튼) */
  function headerBottom() {
    var cands = document.querySelectorAll("header,.topbar,.hdr,.top,.site,nav,.tabs,.tabbar,.hdr-nav,.nav-in");
    var best = 0;
    for (var i = 0; i < cands.length; i++) {
      var el = cands[i];
      if (!el || el.offsetParent === null) continue;
      var r = el.getBoundingClientRect();
      if (r.height < 24 || r.height > 420) continue;
      if (r.top > 260 || r.bottom < 0) continue;
      if (r.bottom > best && r.bottom < 430) best = r.bottom;
    }
    return Math.max(0, Math.round(best));
  }

  function place() {
    if (!bar) return;
    var y = headerBottom();
    bar.style.top = y + "px";
  }

  function buildBar() {
    if (bar) return bar;
    style();
    bar = document.createElement("div");
    bar.className = "nil-bar";
    bar.setAttribute("role", "region");
    bar.setAttribute("aria-label", "앱 설치");

    var go = document.createElement("button");
    go.type = "button";
    go.className = "nil-go";
    var e = document.createElement("span");
    e.className = "e";
    e.setAttribute("aria-hidden", "true");
    e.textContent = "📲";
    var lbl = document.createElement("span");
    lbl.className = "nil-lbl";
    var badge = document.createElement("i");
    badge.className = "nil-new";
    badge.textContent = "NEW";
    go.appendChild(e);
    go.appendChild(lbl);
    go.appendChild(badge);
    go.addEventListener("click", onClick);

    var x = document.createElement("button");
    x.type = "button";
    x.className = "nil-x";
    x.setAttribute("aria-label", "설치 안내 닫기");
    x.innerHTML = "&times;";
    x.addEventListener("click", function () {
      store("sessionStorage", KEY_SESSION, "1");
      hideBar();
    });

    bar.appendChild(go);
    bar.appendChild(x);
    (document.body || document.documentElement).appendChild(bar);
    refreshBar();
    place();
    requestAnimationFrame(function () { bar.classList.add("in"); });
    window.addEventListener("scroll", place, { passive: true });
    window.addEventListener("resize", place);
    return bar;
  }

  function refreshBar() {
    if (!bar) return;
    var lbl = bar.querySelector(".nil-lbl");
    var badge = bar.querySelector(".nil-new");
    if (!lbl) return;
    if (isStandalone()) {
      lbl.textContent = "새 버전으로 새로고침";
      if (badge) badge.textContent = "SYNC";
    } else {
      lbl.textContent = "새 아이콘 받기 — 홈 화면에 앱으로 설치";
      if (badge) badge.textContent = "NEW";
    }
  }

  function hideBar() {
    if (!bar) return;
    bar.classList.remove("in");
  }

  function showBar() {
    if (!document.body) return;
    if (!isStandalone() && read("sessionStorage", KEY_SESSION) === "1") return;
    if (isStandalone()) {
      var today = new Date().toISOString().slice(0, 10);
      if (read("localStorage", KEY_STANDALONE) === today) return;
      store("localStorage", KEY_STANDALONE, today);
    }
    buildBar();
    if (bar) bar.classList.add("in");
    if (isStandalone()) setTimeout(function () { if (bar) hideBar(); }, 12000);
  }

  /* -------------------------------------------------------------------- 동작 */
  function onClick() {
    if (deferred) { promptInstall(); return; }
    if (isStandalone()) { hardReload(); return; }
    openGuide();
  }

  function promptInstall() {
    var ev = deferred;
    deferred = null;
    try { ev.prompt(); } catch (err) { openGuide(); return; }
    if (ev.userChoice && ev.userChoice.then) {
      ev.userChoice.then(function (c) {
        if (c && c.outcome === "accepted") {
          installed = true;
          hideBar();
          toast("새 아이콘으로 설치하고 있어요. 홈 화면을 확인해 보세요.");
        } else {
          openGuide();
        }
      }).catch(function () {});
    }
  }

  function hardReload() {
    var done = false;
    function go() {
      if (done) return;
      done = true;
      var u = new URL(location.href);
      u.searchParams.set("v", V);
      location.replace(u.toString());
    }
    try {
      if (!window.caches || !caches.keys) return go();
      caches.keys().then(function (keys) {
        return Promise.all(keys.map(function (k) { return caches.delete(k); }));
      }).then(function () {
        if (!navigator.serviceWorker || !navigator.serviceWorker.getRegistrations) return go();
        return navigator.serviceWorker.getRegistrations().then(function (rs) {
          return Promise.all(rs.map(function (r) { return r.update().catch(function () {}); }));
        });
      }).then(go).catch(go);
      setTimeout(go, 1800);
    } catch (e) { go(); }
  }

  /* ---------------------------------------------------------------- 안내 모달 */
  function openGuide() {
    if (card) return;
    style();
    var wrap = document.createElement("div");
    wrap.className = "nil-wrap";
    wrap.setAttribute("role", "dialog");
    wrap.setAttribute("aria-modal", "true");
    wrap.setAttribute("aria-label", "새 아이콘으로 앱 설치하는 방법");

    var steps;
    if (isIOS()) {
      steps = [
        ["Safari 하단(또는 상단)의 <b>공유 버튼 □↑</b> 을 누릅니다.", true],
        ["목록에서 <b>[홈 화면에 추가]</b> 를 고릅니다.", false],
        ["오른쪽 위 <b>[추가]</b> 를 누르면 새 아이콘으로 설치됩니다.", false]
      ];
    } else if (isAndroid()) {
      steps = [
        ["크롬 오른쪽 위 <b>⋮ (점 3개)</b> 메뉴를 엽니다.", true],
        ["<b>[앱 설치]</b> 또는 <b>[홈 화면에 추가]</b> 를 누릅니다.", false],
        ["<b>[설치]</b> 를 누르면 홈 화면에 새 아이콘으로 들어갑니다.", false]
      ];
    } else {
      steps = [
        ["주소창 오른쪽의 <b>설치 아이콘(⊕/모니터↓)</b> 을 누르거나 ⋮ 메뉴를 엽니다.", true],
        ["<b>[앱 설치]</b> / <b>[설치]</b> 를 고릅니다.", false],
        ["설치가 끝나면 새 아이콘으로 실행됩니다.", false]
      ];
    }

    var ol = document.createElement("ol");
    ol.className = "nil-steps";
    steps.forEach(function (st, i) {
      var li = document.createElement("li");
      if (st[1]) li.className = "hi";
      var n = document.createElement("span");
      n.className = "nil-num";
      n.textContent = String(i + 1);
      var d = document.createElement("span");
      d.innerHTML = st[0];
      li.appendChild(n);
      li.appendChild(d);
      ol.appendChild(li);
    });

    var note = document.createElement("p");
    note.className = "nil-note";
    note.innerHTML = "이미 <b>예전 아이콘</b>이 홈 화면에 있으면, 그 아이콘을 <b>길게 눌러 [삭제]</b>한 뒤 다시 받아 주세요. 그래야 새 아이콘으로 바뀝니다.";

    var acts = document.createElement("div");
    acts.className = "nil-acts";

    var reload = document.createElement("button");
    reload.type = "button";
    reload.className = "nil-btn ghost";
    reload.textContent = "🔄 캐시 비우고 새로고침";
    reload.addEventListener("click", function () { closeCard(); hardReload(); });

    var close = document.createElement("button");
    close.type = "button";
    close.className = "nil-btn primary";
    close.textContent = "확인";
    close.addEventListener("click", closeCard);

    acts.appendChild(reload);
    acts.appendChild(close);

    var h = document.createElement("h3");
    h.className = "nil-h";
    h.innerHTML = '<span aria-hidden="true">📲</span> 새 아이콘으로 앱 받기';

    var sub = document.createElement("p");
    sub.className = "nil-sub";
    sub.textContent = "브라우저가 설치 창을 띄우지 않을 때는 아래 순서로 설치해 주세요.";

    var cardEl = document.createElement("div");
    cardEl.className = "nil-card";
    cardEl.appendChild(h);
    cardEl.appendChild(sub);
    cardEl.appendChild(ol);
    cardEl.appendChild(note);
    cardEl.appendChild(acts);
    wrap.appendChild(cardEl);

    wrap.addEventListener("click", function (ev) { if (ev.target === wrap) closeCard(); });
    document.addEventListener("keydown", onKey);
    document.body.appendChild(wrap);
    card = wrap;
    setTimeout(function () { try { close.focus(); } catch (e) {} }, 40);
  }

  function onKey(e) { if (e.key === "Escape") closeCard(); }

  function closeCard() {
    document.removeEventListener("keydown", onKey);
    if (!card) return;
    var c = card;
    card = null;
    if (c.parentNode) c.parentNode.removeChild(c);
  }

  /* -------------------------------------------------------------- 이벤트 연결 */
  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferred = e;
    if (bar) refreshBar();
  });

  window.addEventListener("appinstalled", function () {
    installed = true;
    deferred = null;
    hideBar();
    toast("새 아이콘으로 설치가 끝났어요. 홈 화면을 확인해 보세요.");
  });

  /* 설치 가능 조건(매니페스트+아이콘+서비스워커) 중 마지막 하나 — 워커가 없으면 등록한다. */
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

  function boot() {
    ensureSW();
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", function () { setTimeout(showBar, 600); });
    } else {
      setTimeout(showBar, 600);
    }
  }
  boot();

  window.__newIcon = {
    version: V,
    get available() { return !!deferred; },
    get standalone() { return isStandalone(); },
    bar: function () { return bar; },
    show: showBar,
    hide: hideBar,
    guide: openGuide,
    click: onClick
  };
})();
