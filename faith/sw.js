/* Faith AI — 서비스 워커
 * 정책
 *  · 앱 껍데기(HTML·CSS·JS·아이콘)는 캐시 먼저 → 오프라인에서도 화면이 열린다.
 *  · AI 호출(POST)과 외부 도메인은 절대 캐시하지 않는다(항상 네트워크).
 *  · 새 버전은 CACHE 이름을 올려서 배포한다.
 */
var CACHE = "faith-ai-v6";
var SHELL = [
  "./",
  "faith.html",
  "js/vip.js",
  "css/app.css",
  "css/captain3.css",
  "version.json",
  "js/config.js",
  "js/i18n.js",
  "js/i18n-app.js",
  "js/i18n-screens.js",
  "js/i18n-artifact.js",
  "js/credits.js",
  "js/markdown.js",
  "js/deliver.js",
  "share.html",
  "js/jobs.js",
  "js/api.js",
  "js/browser.js",
  "js/screens.js",
  "js/i18n-win.js",
  "js/chat-core.js",
  "js/win-free.js",
  "js/win-agent.js",
  "js/win-cmd-fth.js",
  "js/settings.js",
  "js/app.js",
  "js/settings.js",
  "js/studio.js",
  "js/onboarding.js",
  "js/admin.js",
  "js/captain-live.js",
  "manifest.webmanifest",
  "icons/icon-192.png",
  "icons/icon-512.png",
  "icons/maskable-512.png",
  "icons/apple-touch-icon.png",
  "icons/mark-256.png",
  "assets/shield-bg.svg",
  "legal/terms.html",
  "legal/privacy.html",
  "legal/refund.html",
  "legal/ai.html"
];

self.addEventListener("install", function (e) {
  e.waitUntil(
    caches.open(CACHE).then(function (c) {
      return Promise.all(SHELL.map(function (u) {
        return c.add(new Request(u, { cache: "reload" })).catch(function () {});
      }));
    }).then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (e) {
  e.waitUntil(
    caches.keys().then(function (keys) {
      /* 같은 출처(wewinjps.github.io)에 캡틴·대빵·나이트가 함께 산다 — 믿음 캐시만 지운다. */
      return Promise.all(keys.filter(function (k) { return (k.indexOf("faith-ai-") === 0 || k === "captain-ai-v36") && k !== CACHE; }).map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (e) {
  var req = e.request;
  if (req.method !== "GET") return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;          // AI 게이트웨이·결제 API는 손대지 않는다

  /* 활성키 원장은 항상 네트워크 먼저 — 새로 발급한 키가 즉시 먹도록 */
  if (url.pathname.indexOf("/data/") >= 0) {
    e.respondWith(
      fetch(req).then(function (res) {
        var copy = res.clone();
        caches.open(CACHE).then(function (c) { c.put(req, copy); });
        return res;
      }).catch(function () { return caches.match(req); })
    );
    return;
  }

  if (req.mode === "navigate") {
    e.respondWith(
      fetch(req).then(function (res) {
        var copy = res.clone();
        caches.open(CACHE).then(function (c) { c.put(req, copy); });
        return res;
      }).catch(function () {
        return caches.match(req).then(function (hit) { return hit || caches.match("index.html"); });
      })
    );
    return;
  }

  e.respondWith(
    fetch(req).then(function (res) {
      if (res && res.status === 200) {
        var copy = res.clone();
        caches.open(CACHE).then(function (c) { c.put(req, copy); });
      }
      return res;
    }).catch(function () { return caches.match(req); })
  );
});

/* 새 버전 즉시 적용 — 앱의 「🔄 업데이트 받기」 버튼이 보낸다 */
self.addEventListener("message", function (e) {
  if (e.data && e.data.type === "SKIP_WAITING") { self.skipWaiting(); }
});
