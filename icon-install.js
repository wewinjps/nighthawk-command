/*! 📲 새 아이콘 받기 — 홈 화면 설치 한 번에 (2027-01-01a · ✕ 영구닫기/재노출 0건 수정)
 *
 *  · beforeinstallprompt 를 잡아 두었다가 「📲 새 아이콘 받기」를 누르면 바로 설치 창을 띄운다.
 *  · 이미 예전 아이콘이 설치돼 있거나 브라우저가 설치 창을 주지 않으면,
 *    크롬·사파리 설치 경로와 '예전 아이콘 지우고 다시 받기' 안내를 띄운다.
 *  · 캐시·서비스워커를 비우고 최신 버전으로 다시 여는 버튼도 함께 준다.
 *
 *  2026-12-12d — 안드로이드 크롬에서 "설치가 안 된다"는 신고로 손본 곳:
 *   ① index.html <head> 안 인라인 부트스트랩(window.__bip·sw.js 선등록)이 잡은 이벤트를 그대로 이어받는다.
 *   ② 크롬은 [한 번 이상 화면을 누름 + 30초 이상 머묾] 이후에 beforeinstallprompt 를 준다.
 *      그래서 버튼을 먼저 누르면 이벤트가 아직 없어 안내만 떴다 → 이제 25초까지 기다렸다가
 *      이벤트가 오면 "한 번 더 눌러 주세요"로 바로 설치 창까지 이어진다.
 *   ③ 카톡·인스타·네이버 등 앱 안 브라우저에서는 설치가 원래 막힌다 → 크롬으로 여는 길을 안내.
 *   ④ 안드로이드 크롬 ⋮ 메뉴에 [앱 설치]가 없으면 이미 설치된 상태라는 설명을 넣었다.
 *
 *  2027-01-01a — "✕ 를 눌러도 안 닫히고 매번 다시 뜬다"는 신고로 손본 곳:
 *   ① ✕ 를 누르면 localStorage 'nil.dismiss.perm'='1' 영구 저장 + 배너를 DOM 에서 즉시 제거(버전 올려도 재노출 0).
 *   ② 설치 버튼 클릭·설치 완료(appinstalled/accepted)·standalone 감지 시 'nil.installed.perm'='1' 영구 저장 + 즉시 제거.
 *   ③ 로드 즉시(DOMContentLoaded 전) 위 영구 키나 standalone 이면 배너를 아예 만들지 않는다.
 *   ④ PC 일반 브라우저(beforeinstallprompt 없음 · iOS/Android 아님)에서는 배너를 띄우지 않는다.
 *   ⑤ ✕ 에 click+touchend(중복 방지)·stopPropagation·pointer-events:auto 를 걸어 탭이 항상 먹히게 했다.
 *
 *  의존성 없음. index.html 에 <script src="icon-install.js?v=20270101a" defer> 한 줄만 추가하면 된다.
 */
(function () {
  "use strict";
  if (window.__newIconLoaded) return;
  window.__newIconLoaded = true;

  var V = "20270101a";
  var deferred = null;
  var installed = false;
  var waiting = false;
  var waitTimer = 0;
  var bar = null;
  var card = null;
  var mq = window.matchMedia ? window.matchMedia("(display-mode: standalone)") : null;

  /* <head> 인라인 부트스트랩이 먼저 잡아 둔 이벤트(window.__bip)를 이어받는다. */
  function syncBip() {
    if (!deferred && window.__bip) deferred = window.__bip;
    return deferred;
  }

  /* 2027-01-01 · 버전과 무관한 영구 키 — 한 번 닫거나 설치하면 새 버전에서도 다시 뜨지 않는다. */
  var KEY_DISMISS = "nil.dismiss.perm";
  var KEY_INSTALLED = "nil.installed.perm";
  var blockedMem = false;

  function store(kind, key, val) {
    try { window[kind].setItem(key, val); } catch (e) {}
  }
  function read(kind, key) {
    try { return window[kind].getItem(key); } catch (e) { return null; }
  }

  function isBlocked() {
    if (blockedMem) return true;
    if (read("localStorage", KEY_DISMISS) === "1") return true;
    if (read("localStorage", KEY_INSTALLED) === "1") return true;
    return isStandalone();
  }
  function dismissPerm() {
    blockedMem = true;
    store("localStorage", KEY_DISMISS, "1");
    removeBar();
  }
  function installPerm() {
    blockedMem = true;
    store("localStorage", KEY_INSTALLED, "1");
    removeBar();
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

  /* 카톡·인스타·네이버·라인 등 앱 안 브라우저 — 여기서는 설치 자체가 막힌다. */
  function inAppBrowser() {
    var ua = navigator.userAgent || "";
    return /KAKAOTALK|NAVER\(inapp|Instagram|FBAN|FBAV|FB_IAB|Line\/|DaumApps|Snapchat|Twitter|everytimeApp|wadiz|Android.*; wv\)/i.test(ua);
  }

  /* 안드로이드: 같은 주소를 크롬 앱으로 바로 열어 주는 intent 주소 */
  function chromeIntent() {
    var u = location.protocol + "//" + location.host + location.pathname + location.search;
    return "intent://" + u.replace(/^https?:\/\//, "") + "#Intent;scheme=https;package=com.android.chrome;end";
  }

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
      ".nil-bar,.nil-bar *{pointer-events:auto}",
      ".nil-x{position:relative;z-index:5;pointer-events:auto!important;touch-action:manipulation;",
      "-webkit-user-select:none;user-select:none}",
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
    go.addEventListener("click", function (ev) {
      try { if (ev) ev.stopPropagation(); } catch (e2) {}
      onClick(ev);
    });

    var x = document.createElement("button");
    x.type = "button";
    x.className = "nil-x";
    x.setAttribute("aria-label", "설치 안내 닫기");
    x.innerHTML = "&times;";
    var lastX = 0;
    function onX(ev) {
      try { if (ev) { ev.preventDefault(); ev.stopPropagation(); } } catch (e2) {}
      var now = Date.now();
      if (now - lastX < 400) return;
      lastX = now;
      dismissPerm();
    }
    x.addEventListener("click", onX, { passive: false });
    x.addEventListener("touchend", onX, { passive: false });

    /* 앱 쪽 클릭/터치 핸들러가 배너 탭을 가로채지 않게 막는다 */
    bar.addEventListener("click", function (ev) { try { ev.stopPropagation(); } catch (e2) {} });
    bar.addEventListener("touchend", function (ev) { try { ev.stopPropagation(); } catch (e2) {} }, { passive: true });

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

  /* 2027-01-01 — 숨김이 아니라 DOM 에서 완전히 제거한다(옛 hideBar 이름은 호환용). */
  function removeBar() {
    if (!bar) return;
    var b = bar;
    bar = null;
    try { window.removeEventListener("scroll", place); } catch (e) {}
    try { window.removeEventListener("resize", place); } catch (e) {}
    try { if (b.parentNode) b.parentNode.removeChild(b); } catch (e) {}
  }
  function hideBar() { removeBar(); }

  function showBar() {
    /* 영구 닫기 · 설치 · 설치본(standalone) 이면 배너를 아예 만들지 않는다. */
    if (isBlocked()) { return; }
    if (!document.body) return;
    /* PC 일반 브라우저: 설치 창(beforeinstallprompt)을 띄울 수 없으면 배너를 띄우지 않는다. */
    if (!deferred && !window.__bip && !isIOS() && !isAndroid()) return;
    buildBar();
    if (bar) bar.classList.add("in");
  }

  /* -------------------------------------------------------------------- 동작 */
  function onClick() {
    syncBip();
    /* 설치 버튼을 누른 시점에 영구 저장 + 즉시 제거 — 다음 방문부터 다시 뜨지 않는다. */
    installPerm();
    if (deferred) { promptInstall(); return; }
    if (isStandalone()) { hardReload(); return; }
    waitForPrompt();
  }

  /* 크롬은 [화면을 한 번 누름 + 30초 이상 머무름] 이후에야 beforeinstallprompt 를 준다.
     방금 누른 것 자체가 그 조건을 채우므로, 최대 25초까지 기다렸다가 바로 설치로 이어 준다. */
  function waitForPrompt() {
    if (isAndroid() && inAppBrowser()) { openGuide(); return; }
    if (waiting) { openGuide(); return; }
    waiting = true;
    toast("설치 준비 중이에요… 잠시만 기다려 주세요");
    if (bar) {
      var lbl = bar.querySelector(".nil-lbl");
      if (lbl) lbl.textContent = "설치 준비 중…";
    }
    waitTimer = setTimeout(function () {
      waiting = false;
      waitTimer = 0;
      if (bar) refreshBar();
      syncBip();
      if (deferred) {
        if (bar) { toast("준비됐어요. 버튼을 한 번 더 누르면 설치 창이 떠요."); return; }
        promptInstall(); return;
      }
      openGuide();
    }, 25000);
  }

  function promptInstall() {
    var ev = deferred;
    deferred = null;
    try { ev.prompt(); } catch (err) { openGuide(); return; }
    if (ev.userChoice && ev.userChoice.then) {
      ev.userChoice.then(function (c) {
        if (c && c.outcome === "accepted") {
          installed = true;
          installPerm();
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
      /* 다른 앱 캐시 보호 (2026-12-15) — 같은 출처(wewinjps.github.io)에는 앱이 15개 넘게 살아 있다.
         여기서 캐시를 전부 지우면 옆 앱의 오프라인 저장본까지 날아간다.
         그래서 캐시는 건드리지 않고, 서비스워커에게 새 버전을 확인시킨 뒤 새로 연다.
         (옛 캐시 정리는 각 앱 서비스워커의 activate 가 자기 것만 골라서 한다) */
      if (!navigator.serviceWorker || !navigator.serviceWorker.getRegistrations) return go();
      navigator.serviceWorker.getRegistrations().then(function (rs) {
        return Promise.all(rs.map(function (r) {
          try { if (r.waiting) r.waiting.postMessage({ type: "SKIP_WAITING" }); } catch (e) {}
          return r.update().catch(function () {});
        }));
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
    if (!isIOS() && inAppBrowser()) {
      steps = [
        ["지금은 <b>카톡·인스타·네이버 같은 앱 안의 브라우저</b>예요. 이런 화면에서는 설치가 막힙니다.", true],
        ["오른쪽 위 <b>⋮</b> → <b>[다른 브라우저로 열기]</b> 에서 <b>Chrome</b> 을 고릅니다.", false],
        ["크롬에서 열린 화면에서 <b>📲 새 아이콘 받기</b> 를 다시 누릅니다.", false]
      ];
    } else if (isIOS()) {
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
    if (!isIOS() && inAppBrowser()) {
      note.innerHTML = "카톡·인스타·네이버 앱 안에서는 설치가 안 됩니다. <b>Chrome</b> 으로 열린 화면에서 다시 눌러 주세요.";
    } else if (isAndroid()) {
      note.innerHTML = "크롬은 화면을 한 번 누른 뒤 <b>30초쯤 지나야</b> 설치 창을 줍니다. 방금 버튼을 누르셨으니 <b>한 번만 더</b> 눌러 보세요. 그래도 ⋮ 메뉴에 <b>[앱 설치]</b>가 없다면 <b>이미 설치된 상태</b>예요 — 홈 화면의 예전 아이콘을 길게 눌러 [삭제]한 뒤 다시 접속해 주세요.";
    } else {
      note.innerHTML = "이미 <b>예전 아이콘</b>이 홈 화면에 있으면, 그 아이콘을 <b>길게 눌러 [삭제]</b>한 뒤 다시 받아 주세요. 그래야 새 아이콘으로 바뀝니다.";
    }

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
    if (!isIOS() && isAndroid() && inAppBrowser()) {
      var openChrome = document.createElement("button");
      openChrome.type = "button";
      openChrome.className = "nil-btn primary";
      openChrome.textContent = "🌐 크롬으로 열기";
      openChrome.addEventListener("click", function () {
        closeCard();
        try { location.href = chromeIntent(); } catch (e) { location.href = location.href; }
      });
      acts.appendChild(openChrome);
    }
    acts.appendChild(close);

    var h = document.createElement("h3");
    h.className = "nil-h";
    h.innerHTML = '<span aria-hidden="true">📲</span> 새 아이콘으로 앱 받기';

    var sub = document.createElement("p");
    sub.className = "nil-sub";
    sub.textContent = (!isIOS() && inAppBrowser())
      ? "지금은 앱 안의 브라우저라서 설치가 막혀 있어요. 크롬에서 열면 바로 설치됩니다."
      : "브라우저가 설치 창을 띄우지 않을 때는 아래 순서로 설치해 주세요.";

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
    window.__bip = e;
    if (waiting) {
      waiting = false;
      if (waitTimer) { clearTimeout(waitTimer); waitTimer = 0; }
      if (bar) {
        refreshBar();
        toast("준비됐어요! 버튼을 한 번 더 누르면 설치 창이 떠요.");
      } else {
        /* 설치 버튼을 누른 뒤 배너는 이미 닫혔고 이벤트가 뒤늦게 온 경우 — 바로 설치 창으로 */
        promptInstall();
      }
      return;
    }
    if (isBlocked()) return;
    if (!bar) { showBar(); return; }
    refreshBar();
  });

  window.addEventListener("appinstalled", function () {
    installed = true;
    deferred = null;
    installPerm();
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
    /* 로드 즉시(DOMContentLoaded 전) 판정 — 설치본이면 영구 설치로 기록하고 끝. */
    if (isStandalone()) { installPerm(); return; }
    if (isBlocked()) return;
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
    get blocked() { return blockedMem || isBlocked(); },
    bar: function () { return bar; },
    show: showBar,
    hide: hideBar,
    dismiss: dismissPerm,
    install: installPerm,
    guide: openGuide,
    click: onClick
  };
})();
