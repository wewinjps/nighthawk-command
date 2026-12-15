/* 새벽엔진 AI 커맨드 센터 서비스 워커 — 화면 껍데기만 캐시한다.
   규칙: 같은 출처의 정적 파일만 저장하고, 바깥 사이트(앱 링크·블로그)는 절대 가로채지 않는다. */
const CACHE = "nighthawk-4.1.0-cmd2-u1216d";  // 2026-12-16 · 창2 = 무인자동화 커맨드센터(실적 현황판 + 1·2차 자가수리)
const SHELL = [
  "./pwa-install.js",
  "./icon-install.js",
  "./",
  "./index.html",
  "./faith.html",
  "./styles.css",
  "./data.js",
  "./actors.js",
  "./app.js",
  "./live.js",
  "./content.js",
  "./autopilot.js",
  "./update.js",
  "./modules.js",
  "./ops.js",
  "./chat.js",
  "./spaces.js",
  "./referral.js",
  "./hub.js",
  "./hq.js",
  "./engines.js",
  "./progress.js",
  "./dock.js",
  "./results.js",
  "./guard.js",
  "./tracks.js",
  "./agent.js",
  "./agent.css",
  "./agent-host.css",
  "./hq.css",
  "./captain-bridge.js",
  "./manifest.json",
  "./manifest-faith.json",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/faith-192.png",
  "./icons/faith-512.png",
  "./icons/apple-touch-icon-180.png",
  "./dashboard.html",
  "./dawn/css/app.css",
  "./dawn/css/captain3.css",
  "./dawn/css/brand.css",
  "./dawn/js/config.js",
  "./dawn/js/i18n.js",
  "./dawn/js/i18n-app.js",
  "./dawn/js/i18n-screens.js",
  "./dawn/js/i18n-artifact.js",
  "./dawn/js/i18n-win.js",
  "./dawn/js/brand.js",
  "./dawn/js/credits.js",
  "./dawn/js/markdown.js",
  "./dawn/js/deliver.js",
  "./dawn/js/jobs.js",
  "./dawn/js/api.js",
  "./dawn/js/chat-core.js",
  "./dawn/js/browser.js",
  "./dawn/js/screens.js",
  "./dawn/js/win-free.js",
  "./dawn/js/win-agent.js",
  "./dawn/js/win-cmd.js",
  "./dawn/css/cmd.css",
  "./dawn/js/settings.js",
  "./dawn/js/app.js",
  "./dawn/js/onboarding.js",
  "./dawn/js/vip.js",
  "./dawn/js/captain-live.js",
  "./dawn/js/admin.js",
  "./dawn/js/support.js",
  "./dawn/icons/mark-256.png",
  "./dawn/icons/icon-192.png"
];

self.addEventListener("message", (event) => {
  // 새 버전을 기다리지 않고 바로 적용(화면은 controllerchange 에서 한 번 새로고침)
  if (event.data && event.data.type === "SKIP_WAITING") self.skipWaiting();
});

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting())
      .catch(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      /* 같은 출처(github.io)에 11개 앱이 함께 살아서, 다른 앱의 캐시는 절대 지우지 않는다. */
      .then((keys) => Promise.all(keys.filter((k) => k.indexOf("nighthawk-") === 0 && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  let url;
  try { url = new URL(req.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;
  if (url.pathname.indexOf("/data/") >= 0) return;   // 점검·콘텐츠 JSON 은 항상 최신을 받는다

  // 화면 이동: 최신을 먼저 보고, 오프라인이면 저장본
  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put("./index.html", copy)).catch(() => {});
          return res;
        })
        .catch(() => caches.match(req).then((hit) => hit || caches.match("./index.html")).then((hit) => hit || caches.match("./")))
    );
    return;
  }

  event.respondWith(
    caches.match(req).then((hit) => {
      if (hit) {
        // 뒤에서 조용히 최신본으로 갱신
        fetch(req).then((res) => {
          if (res && res.status === 200 && res.type === "basic") {
            caches.open(CACHE).then((c) => c.put(req, res.clone())).catch(() => {});
          }
        }).catch(() => {});
        return hit;
      }
      return fetch(req).then((res) => {
        if (res && res.status === 200 && res.type === "basic") {
          caches.open(CACHE).then((c) => c.put(req, res.clone())).catch(() => {});
        }
        return res;
      });
    })
  );
});
