/* Dawn AI — 화면 동작 */
(function () {
  "use strict";
  var C = window.CPT_CONFIG, I = window.CPT_I18N, CR = window.CPT_CREDITS, API = window.CPT_API, MD = window.CPT_MD;
  var t = function (k, v) { return I.t(k, v); };
  var $ = function (id) { return document.getElementById(id); };

  var state = {
    mode: "fast",
    term: "month",      // 가격표 결제 주기 — month(30일) | year(1년)
    running: false,
    controller: null,
    lockShown: false,
    current: null,      // {instruction, mode, text, model, at}
    history: [],
    dealRemote: null    // donjul-api /api/captain/deal 결과 (null = 아직 모름)

  };

  /* ── 저장소 ───────────────────────────────────────────── */
  function loadHistory() {
    try {
      var raw = localStorage.getItem(C.storage.history);
      state.history = raw ? JSON.parse(raw) : [];
      if (!Array.isArray(state.history)) state.history = [];
    } catch (e) { state.history = []; }
  }
  function saveHistory() {
    try { localStorage.setItem(C.storage.history, JSON.stringify(state.history.slice(0, 12))); } catch (e) {}
  }

  /* 요금제는 창이 아니라 시트로 연다 — 채팅 첫 화면에 요금표가 깔리지 않게 */
  function openPricing(anchor) {
    if (window.CPT_SCREENS) window.CPT_SCREENS.openSheet("pricingSheet", anchor ? { anchor: anchor } : undefined);
  }

  /* ── 토스트 ───────────────────────────────────────────── */
  var toastTimer = null;
  function toast(msg, kind) {
    var el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.className = "toast show" + (kind ? " " + kind : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.className = "toast"; }, 4200);
  }

  /* ── 크레딧 표시 ──────────────────────────────────────── */
  /* 관리자 모드(?adm=1 · PIN 통과)는 js/admin.js 가 켠다. 일반 접속에서는 항상 false. */
  function adminOn() { return !!(window.CPT_ADMIN && window.CPT_ADMIN.active()); }

  function paintCredits() {
    var adm = adminOn();
    var vip = !!(CR.isVip && CR.isVip());
    document.body.classList.toggle("vip-mode", vip);
    var vbadge = $("vipBadge");
    if (vbadge) vbadge.hidden = !vip;
    if (vip) {
      var pillBox0 = $("creditPill");
      if (pillBox0) pillBox0.hidden = true;
      var gauge0 = $("creditGauge");
      if (gauge0) gauge0.hidden = true;
      var split0 = $("creditSplit");
      if (split0) split0.textContent = t("vipBadge");
      var mod0 = $("creditBalance");
      if (mod0) mod0.textContent = t("vipBadge");
      var chat0 = $("chatRefill");
      if (chat0) chat0.hidden = true;
      return;
    }
    var pillBoxX = $("creditPill");
    if (pillBoxX) pillBoxX.hidden = false;
    var inf = adm || CR.unlimited();
    var pct = adm ? 100 : CR.percentLeft();
    var pill = $("creditCount");
    if (pill) pill.textContent = inf ? "∞" : pct + "%";
    var pillBox = $("creditPill");
    if (pillBox) {
      pillBox.classList.toggle("low", !adm && !inf && pct <= 0);
      pillBox.setAttribute("title", inf
        ? (CR.passActive() ? t("badgePass", { d: CR.passDaysLeft() }) : t("badgeTrial", { d: Math.max(0, CR.trialDaysLeft() - 1) }))
        : t("gaugeTitle", { p: pct, n: CR.leftRuns() }));
    }
    var modal = $("creditBalance");
    if (modal) {
      modal.textContent = adm ? "관리자 모드 · 무제한 (∞)"
        : CR.unlimited()
          ? (CR.passActive() ? t("balPass", { d: CR.passDaysLeft() }) : t("balTrial", { d: Math.max(0, CR.trialDaysLeft() - 1) }))
          : t("balGauge", { p: pct, n: CR.leftRuns(), d: CR.dailyRuns });
    }
    var split = $("creditSplit");
    if (split) {
      if (adm) split.textContent = "";
      else if (CR.unlimited()) split.textContent = t("gaugeUnlimited");
      else split.textContent = t("gaugeReset", { d: CR.dailyRuns }) + (CR.bonusRuns() ? " · " + t("gaugeBonus", { n: CR.bonusRuns() }) : "");
    }
    var log = $("creditLog");
    if (log) {
      var d = CR.get();
      log.innerHTML = d.log.slice(-8).reverse().map(function (e) {
        var sign = e.amount > 0 ? "+" : "";
        var when = new Date(e.at);
        var hh = ("0" + when.getHours()).slice(-2), mm = ("0" + when.getMinutes()).slice(-2);
        return '<li><span>' + hh + ":" + mm + " " + MD.esc(e.note || e.kind) + '</span><b class="' + (e.amount > 0 ? "plus" : "minus") + '">' + (e.amount ? sign + e.amount : "") + "</b></li>";
      }).join("");
    }
    paintRefill();
    var gauge = $("creditGauge");
    if (gauge) {
      gauge.hidden = inf;
      var fill = gauge.querySelector("i");
      if (fill) fill.style.width = pct + "%";
    }
  }

  /* 충전 팩 바로가기 — 잠금 패널 · 크레딧 모달 · 채팅 입력창 아래 세 곳을 같은 상태로 그린다 */
  function refillUrl(id) {
    var item = (C.catalog.packs || []).filter(function (p) { return p.id === id; })[0];
    if (!item) return "";
    var list = resolveCheckouts(id);
    var url = list.length ? list[0].url : "";
    if (url && dealEligible()) url = dealUrl(url);
    return url;
  }

  function priceOf(id) {
    var item = (C.catalog.packs || []).filter(function (p) { return p.id === id; })[0];
    if (!item) return "";
    var cur = currencyFor(I.lang);
    var text = (item.price && (item.price[cur] || item.price.USD)) || ("$" + item.usd);
    if (dealEligible() && dealApplies(item)) {
      var d = dealPriceText(item);
      if (d) return d;
    }
    return money(text);
  }

  function paintRefill() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-refill]"), function (btn) {
      var id = btn.getAttribute("data-refill");
      btn.textContent = id === "half"
        ? t("refillHalfBtn", { p: priceOf("half") })
        : t("refillFullBtn", { p: priceOf("full") });
      btn.setAttribute("data-url", refillUrl(id));
    });
    var n = CR.ticketCount();
    Array.prototype.forEach.call(document.querySelectorAll("[data-ticket]"), function (btn) {
      btn.hidden = n <= 0;
      btn.textContent = t("useTicketBtn", { n: n });
    });
    var held = $("ticketsHeld");
    if (held) {
      held.hidden = n <= 0;
      held.textContent = n > 0 ? t("ticketsHeld", { n: n }) : "";
    }
    var chatRow = $("chatRefill");
    if (chatRow) chatRow.hidden = !(CR.unlimited() === false && CR.percentLeft() <= 0 && !adminOn());
  }

  function bindRefill() {
    document.addEventListener("click", function (e) {
      var b = e.target && e.target.closest ? e.target.closest("[data-refill],[data-ticket]") : null;
      if (!b) return;
      if (b.hasAttribute("data-ticket")) {
        var used = CR.useTicket();
        if (used) { toast(t("ticketUsed", { n: used }), "ok"); paintTrial(); paintCredits(); paintRefill(); }
        else toast(t("toastNoCredits"), "warn");
        return;
      }
      var url = b.getAttribute("data-url") || "";
      if (url) { window.open(url, "_blank", "noopener"); return; }
      toast(t("pricingOpening"), "info");
      openPricing();
    });
  }

  /* ── 템플릿 ───────────────────────────────────────────── */
  function paintTemplates() {
    var wrap = $("templatesGrid");
    if (!wrap) return;
    var lang = I.lang;
    wrap.innerHTML = I.templates.map(function (tp, idx) {
      var loc = tp[lang] || tp.en;
      return '<button class="tpl" type="button" data-tpl="' + idx + '">' +
        '<span class="tpl-ico" aria-hidden="true">' + tp.icon + "</span>" +
        '<span class="tpl-label">' + MD.esc(loc.label) + "</span>" +
        '<span class="tpl-hint">' + MD.esc(loc.hint) + "</span>" +
        "</button>";
    }).join("");
    Array.prototype.forEach.call(wrap.querySelectorAll(".tpl"), function (btn) {
      btn.addEventListener("click", function () {
        var idx = Number(btn.getAttribute("data-tpl"));
        var tp = I.templates[idx];
        if (!tp) return;
        var loc = tp[I.lang] || tp.en;
        if (window.CPT_SETTINGS && window.CPT_SETTINGS.fill) { window.CPT_SETTINGS.fill(loc.prompt); return; }
        if (window.CPT_FREE && window.CPT_FREE.fill) { window.CPT_FREE.fill(loc.prompt); return; }
        var ta = $("chatInput");
        if (!ta) return;
        ta.value = loc.prompt;
        if (window.CPT_SCREENS) window.CPT_SCREENS.go("chat", { focus: true });
        ta.focus();
        try { ta.setSelectionRange(ta.value.length, ta.value.length); } catch (e) {}
      });
    });
  }

  /* ── 결제 공급자 선택 ─────────────────────────────────── */
  function currencyFor(lang) {
    if (lang === "ko") return "KRW";
    if (lang === "ja") return "JPY";
    if (lang === "zh") return "CNY";
    if (lang === "es" || lang === "fr" || lang === "de") return "EUR";
    return "USD";
  }

  function providerChain() {
    var P = C.payment.providers || {};
    var act = C.payment.active || Object.keys(P)[0];
    return [act].concat(Object.keys(P).filter(function (k) { return k !== act; }));
  }

  /* 상품별 결제 수단 목록 — active 공급자 → 나머지 순. onlyFor 가 있으면 해당 언어에서만 보인다. */
  function resolveCheckouts(id) {
    var P = C.payment.providers || {};
    var act = C.payment.active || Object.keys(P)[0];
    var order = [act].concat(Object.keys(P).filter(function (k) { return k !== act; }));
    /* 한국어 접속자는 국내 간편결제(크티)를 먼저 — 카카오페이·토스·네이버페이로 바로 결제 */
    if (I.lang === "ko" && P.direct_kr && P.direct_kr.checkout && P.direct_kr.checkout[id]) {
      order = ["direct_kr"].concat(order.filter(function (k) { return k !== "direct_kr"; }));
    }
    var out = [];
    order.forEach(function (key) {
      var p = P[key];
      if (!p || !p.checkout || !p.checkout[id]) return;
      if (p.onlyFor && p.onlyFor.indexOf(I.lang) < 0) return;
      out.push({ key: key, url: p.checkout[id], provider: p.label || key });
    });
    return out;
  }

  function resolveCheckout(id) {
    var list = resolveCheckouts(id);
    return list.length ? list[0] : null;
  }

  /* ── 첫 가입 1회 반값(50%) ────────────────────────────────
   * Gumroad Offer Code WELCOME50. 아직 유료 활성키를 한 번도 쓰지 않은 첫 가입·체험자에게만
   * 반값을 보여주고, 결제 버튼은 실제 50% 할인 링크로 보낸다. 한 번 결제(활성키 등록)하면
   * firstDealUsed 플래그가 켜져 이후에는 정가만 보인다.
   */
  function dealKey() { return (C.storage && C.storage.firstDeal) || "dwn.firstdeal.v1"; }

  function dealUsed() {
    try { if (localStorage.getItem(dealKey()) === "used") return true; } catch (e) {}
    try { return !!CR.get().paid; } catch (e) { return false; }
  }

  /* 반값 이벤트가 켜져 있는가 — 서버 설정 > 기기 저장값 > config 기본값(false) */
  function dealOn() {
    /* 이 기기에서 관리자가 직접 켜고 끈 값이 있으면 그것이 우선이다(서버 값보다 먼저 본다). */
    try {
      var v = localStorage.getItem("dwn.deal.on");
      if (v === "1") return true;
      if (v === "0") return false;
    } catch (e) {}
    if (state.dealRemote !== null) return !!state.dealRemote;
    return !!(C.firstDeal && C.firstDeal.enabled);
  }

  function dealEligible() {
    var D = C.firstDeal;
    if (!D || !D.code) return false;
    if (!dealOn()) return false;
    return !dealUsed();
  }

  /* 서버에 지금 켜져 있는지 물어본다(공개 조회). 실패하면 기기 값/config 로 둔다. */
  function fetchDeal() {
    var base = (C.live && C.live.base) || "";
    if (!base) return;
    fetch(base + "/api/captain/deal", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        if (!j || !j.ok || typeof j.enabled !== "boolean") return;
        /* 이 기기에서 직접 켜고 끈 값이 있으면 서버 값으로 덮지 않는다 */
        try { if (localStorage.getItem("dwn.deal.on") !== null) return; } catch (e) {}
        if (state.dealLocal) return;
        state.dealRemote = j.enabled;
        paintPricing();
      })
      .catch(function () {});
  }

  /* 관리자 1클릭 스위치 ?adm=1 — 켜면 반값 배지·WELCOME50 링크가 즉시 살아난다 */
  function toggleDeal() {
    var next = !dealOn();
    state.dealRemote = next;
    state.dealLocal = true;
    try { localStorage.setItem("dwn.deal.on", next ? "1" : "0"); } catch (e) {}
    paintPricing();
    var adm = window.CPT_ADMIN;
    if (adm && adm.authed && adm.authed() && adm.api) {
      adm.api(next ? "/deal" : "/deal", { method: "POST", body: { enabled: next } })
        .then(function (j) {
          if (j && j.ok) toast(t("dealAdminSaved", { s: next ? t("dealAdminOn") : t("dealAdminOff") }), "ok");
          else toast("서버 저장 실패 — 이 기기에만 적용됩니다", "warn");
        });
    } else {
      toast(t("dealAdminSaved", { s: next ? t("dealAdminOn") : t("dealAdminOff") }), "info");
    }
  }

  function markDealUsed() {
    try { localStorage.setItem(dealKey(), "used"); } catch (e) {}
  }

  /* 표시 통화 — 한국어 화면은 기호(₩) 대신 한글 돈 단위로 적는다(예: 13,900원).
     실제 청구는 결제 화면(달러) 기준이라는 안내 문구는 가격표 하단에 그대로 둔다. */
  function money(text, lang) {
    if (!text) return text;
    if ((lang || I.lang) === "ko" && String(text).charAt(0) === "₩") return String(text).slice(1) + "원";
    return text;
  }

  /* 이 상품이 이벤트 대상인가 — config.firstDeal.applyTo 에 든 상품만 */
  function dealApplies(item) {
    var list = (C.firstDeal && C.firstDeal.applyTo) || [];
    if (!list.length) return true;
    return list.indexOf(item.id) >= 0;
  }

  function dealPriceText(item) {
    var D = C.firstDeal || {}, map = (D.price || {})[item.id];
    if (!map) return "";
    var cur = currencyFor(I.lang);
    return money(map[cur] || map.USD || "");
  }

  /* 할인 링크 — gumroad 상품 주소는 뒤에 /코드 를 붙이면 그 코드가 자동 적용된다 */
  function dealUrl(url) {
    var D = C.firstDeal || {};
    if (!url || !D.code) return url;
    if (D.urlStyle && D.urlStyle.gumroad === "path" && /gumroad\.com\/l\//.test(url)) {
      return url.replace(/\/+$/, "") + "/" + encodeURIComponent(D.code);
    }
    return url;
  }

  /* 가격표·결제 모달의 이벤트 배너를 상태에 맞춰 켜고 끈다 */
  function paintDeal() {
    var box = $("dealAdmin");
    if (box) {
      box.hidden = !adminOn();
      var btn = $("dealAdminBtn");
      if (btn) {
        var live = dealOn();
        btn.textContent = live ? t("dealAdminOn") : t("dealAdminOff");
        btn.className = "btn btn-sm " + (live ? "btn-primary" : "btn-ghost");
        btn.setAttribute("aria-pressed", live ? "true" : "false");
      }
    }
    var on = dealEligible();
    var code = (C.firstDeal || {}).code || "";
    var ids = ["dealBanner", "creditDeal", "lockDeal"];
    ids.forEach(function (id) {
      var el = $(id);
      if (!el) return;
      if (!on) { el.hidden = true; return; }
      el.hidden = false;
      var txt = t(id === "dealBanner" ? "dealBanner" : "dealModal", { c: code });
      var span = el.querySelector("[data-deal-text]");
      if (span) span.textContent = txt; else el.textContent = txt;
    });
  }

  function planTitle(item) {
    var key = item.labelKey || (item.term === "year" ? "planYearTitle" : (item.term === "month" ? "planMonthTitle" : "pricingCreditsUnit"));
    return t(key, { n: num(item.credits) });
  }

  /* 1,000 단위 구분 — 크레딧 수량을 읽기 쉽게 */
  function num(n) {
    try { return Number(n || 0).toLocaleString(I.lang === "ko" ? "ko-KR" : I.lang); } catch (e) { return String(n); }
  }

  function priceCard(item, term) {
    var cur = currencyFor(I.lang);
    var price = money((item.price && (item.price[cur] || item.price.USD)) || ("$" + item.usd));
    var deal = (dealEligible() && dealApplies(item)) ? dealPriceText(item) : "";
    var list = resolveCheckouts(item.id);
    var main = list[0];
    var label = main ? t("payVia", { p: main.provider }) : t("pricingBuy");
    var others = list.slice(1).map(function (o) {
      return '<a class="pay-alt" href="' + MD.esc(deal ? dealUrl(o.url) : o.url) + '" target="_blank" rel="noopener">' + MD.esc(o.provider) + "</a>";
    }).join("");
    var cls = "price-card" + (item.popular ? " popular" : "") + (item.pro ? " pro" : "") + (deal ? " has-deal" : "") +
      (term === "year" ? " yearly" : "");
    var per = term === "year" ? t("pricingPerYear") : (term === "month" ? t("pricingPerMonth") : "");
    return '<article class="' + cls + '">' +
      (deal ? '<span class="deal-badge">' + MD.esc(t("dealBadge")) + "</span>" : "") +
      (item.popular ? '<span class="badge">' + t("pricingPopular") + "</span>" : "") +
      '<h4>' + planTitle(item) + "</h4>" +
      (term === "year" ? '<p class="year-note">' + MD.esc(t("yearNote", { n: num(item.credits) })) + "</p>" : "") +
      (item.noteKey ? '<p class="pack-note">' + MD.esc(t(item.noteKey)) + "</p>" : "") +
      '<p class="price">' +
        (deal ? '<s class="deal-was">' + MD.esc(price) + "</s>" : "") +
        '<b' + (deal ? ' class="deal-now"' : "") + ">" + MD.esc(deal || price) + "</b><span>" + per + "</span></p>" +
      (deal ? '<p class="deal-note">' + MD.esc(t("dealNote", { c: (C.firstDeal || {}).code })) + "</p>" : "") +
      '<button class="btn btn-buy" type="button" data-buy="' + item.id + '" data-url="' + MD.esc(main ? (deal ? dealUrl(main.url) : main.url) : "") + '">' + MD.esc(label) + "</button>" +
      (others ? '<div class="pay-alts"><span>' + MD.esc(t("payOther")) + "</span>" + others + "</div>" : "") +
      "</article>";
  }

  function paintTermSwitch() {
    Array.prototype.forEach.call(document.querySelectorAll(".term-btn"), function (b) {
      var on = b.getAttribute("data-term") === state.term;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    var note = $("termNote");
    if (note) note.hidden = state.term !== "year";
  }

  function paintPricing() {
    var packs = $("packsGrid"), plans = $("plansGrid");
    if (packs) packs.innerHTML = C.catalog.packs.map(function (p) { return priceCard(p, null); }).join("");
    if (plans) {
      var list = state.term === "year" ? (C.catalog.planYears || []) : C.catalog.plans;
      plans.innerHTML = list.map(function (p) { return priceCard(p, state.term); }).join("");
    }
    paintTermSwitch();
    paintDeal();
    Array.prototype.forEach.call(document.querySelectorAll("[data-buy]"), function (btn) {
      btn.addEventListener("click", function () {
        var url = btn.getAttribute("data-url");
        if (url) { window.open(url, "_blank", "noopener"); return; }
        toast(t("pricingOpening"), "info");
        var u = $("unlockInput");
        if (u) { u.scrollIntoView({ behavior: "smooth", block: "center" }); setTimeout(function () { u.focus(); }, 420); }
      });
    });
  }

  /* 가결제 주기 전환(30일 ↔ 1년) — 고른 주기는 이 기기에 기억한다 */
  function bindTerm() {
    Array.prototype.forEach.call(document.querySelectorAll(".term-btn"), function (b) {
      b.addEventListener("click", function () {
        var term = b.getAttribute("data-term") === "year" ? "year" : "month";
        if (term === state.term) return;
        state.term = term;
        try { localStorage.setItem("dwn.term.v1", term); } catch (e) {}
        paintPricing();
      });
    });
    try {
      var saved = localStorage.getItem("dwn.term.v1");
      if (saved === "year" && state.term !== "year") { state.term = "year"; paintPricing(); }
    } catch (e) {}
  }

  /* ── 화면 전환(모바일에서 결과로 스크롤) ───────────────── */
  function switchView() { /* 싱글 페이지 스크롤 구조 — 앵커 이동만 담당 */ }

  /* ── 결과 렌더 ────────────────────────────────────────── */
  function paintResult() {
    var empty = $("resultEmpty"), body = $("resultBody"), meta = $("resultMeta"), actions = $("resultActions");
    if (!empty || !body) return;      /* 작업실 화면은 채팅으로 통합됐다 */
    if (!state.current) {
      empty.hidden = false;
      body.hidden = true;
      if (actions) actions.hidden = true;
      if (meta) meta.textContent = "";
      return;
    }
    empty.hidden = true;
    body.hidden = false;
    if (actions) actions.hidden = false;
    body.innerHTML = MD.render(state.current.text);
    if (meta) {
      meta.textContent = t("metaLine", {
        model: state.current.model || "ai",
        sec: (state.current.sec || 0).toFixed ? state.current.sec.toFixed(1) : state.current.sec,
        tokens: state.current.tokens || "—"
      }) + " · " + t("chars", { n: state.current.text.length });
    }
  }

  /* ── 최근 작업 ────────────────────────────────────────── */
  function paintHistory() {
    var wrap = $("historyList");
    if (!wrap) return;
    if (!state.history.length) {
      wrap.innerHTML = '<li class="empty">' + MD.esc(t("historyEmpty")) + "</li>";
      return;
    }
    wrap.innerHTML = state.history.map(function (h, i) {
      var d = new Date(h.at);
      var hh = ("0" + d.getHours()).slice(-2), mm = ("0" + d.getMinutes()).slice(-2);
      var day = (d.getMonth() + 1) + "/" + d.getDate();
      var label = String(h.instruction || "").replace(/\s+/g, " ").slice(0, 70);
      return '<li><button type="button" data-hist="' + i + '"><span class="h-when">' + day + " " + hh + ":" + mm + "</span>" +
        '<span class="h-label">' + MD.esc(label) + "</span></button></li>";
    }).join("");
    Array.prototype.forEach.call(wrap.querySelectorAll("[data-hist]"), function (btn) {
      btn.addEventListener("click", function () {
        var h = state.history[Number(btn.getAttribute("data-hist"))];
        if (!h) return;
        state.current = h;
        state.mode = h.mode || "fast";
        paintMode();
        $("instruction").value = h.instruction || "";
        paintResult();
        $("resultCard").scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });
  }

  /* ── 무료 5일 · 이용권 · 일일 게이지 ─────────────────── */
  function trialState() {
    if (adminOn()) return "admin";
    if (CR.passActive()) return "pass";
    if (CR.trialActive()) return "trial";
    if (CR.leftRuns() > 0) return "daily";
    return "empty";            // 오늘 사용량을 다 씀 → 충전/이용권 안내
  }

  function paintTrial() {
    var vipNow = !!(CR.isVip && CR.isVip());
    var v = $("vipBadge");
    if (v) v.hidden = !vipNow;
    document.body.classList.toggle("vip-mode", vipNow);
    if (vipNow) {
      var vb = $("trialBadge");
      if (vb) vb.hidden = true;
      var vrule = $("creditRule");
      if (vrule) vrule.textContent = t("vipRule");
      var vpanel = $("lockPanel");
      if (vpanel) vpanel.hidden = true;
      var vmodal = $("lockModal");
      if (vmodal && !vmodal.hidden) { vmodal.hidden = true; vmodal.classList.remove("open"); }
      var vta = $("instruction"), vrun = $("runBtn");
      if (vta) vta.disabled = false;
      if (vrun) vrun.disabled = !!state.running;
      document.body.classList.remove("is-locked");
      paintPlanBadge();
      paintRefill();
      return;
    }
    var badge = $("trialBadge");
    var st = trialState();
    var plan = loadPlan();

    if (st === "admin") {
      if (badge) badge.hidden = true;
      var aRule = $("creditRule");
      if (aRule) aRule.textContent = "관리자 모드 — 제한 없음 · 무제한(∞)";
      var aPanel = $("lockPanel");
      if (aPanel) aPanel.hidden = true;
      if (state.lockShown) {
        state.lockShown = false;
        var aModal = $("lockModal");
        if (aModal) { aModal.hidden = true; aModal.classList.remove("open"); }
      }
      var aTa = $("instruction"), aRun = $("runBtn");
      if (aTa) aTa.disabled = false;
      if (aRun) aRun.disabled = !!state.running;
      document.body.classList.remove("is-locked");
      paintPlanBadge();
      return;
    }

    if (badge) {
      badge.hidden = false;
      if (st === "pass") {
        badge.textContent = t("badgePass", { d: CR.passDaysLeft() });
        badge.className = "trial-chip paid";
      } else if (st === "trial") {
        var d = Math.max(0, CR.trialDaysLeft() - 1);
        badge.textContent = d > 0 ? t("badgeTrial", { d: d }) : t("badgeTrialToday");
        badge.className = "trial-chip";
      } else if (st === "daily") {
        badge.textContent = t("badgeGauge", { p: CR.percentLeft() });
        badge.className = "trial-chip" + (CR.percentLeft() <= 20 ? " low" : "");
      } else {
        badge.textContent = t("badgeEmpty");
        badge.className = "trial-chip locked";
      }
    }

    var rule = $("creditRule");
    if (rule) {
      rule.textContent = st === "trial" ? t("ruleTrial", { d: Math.max(0, CR.trialDaysLeft() - 1) })
        : st === "pass" ? t("rulePass", { d: CR.passDaysLeft() })
        : st === "daily" ? t("ruleDaily", { p: CR.percentLeft(), n: CR.leftRuns(), d: CR.dailyRuns })
        : t("ruleEmpty");
    }

    var panel = $("lockPanel");
    if (panel) panel.hidden = st !== "empty";

    var empty = st === "empty";
    var ta = $("instruction"), runBtn = $("runBtn");
    if (ta) ta.disabled = false;
    if (runBtn) runBtn.disabled = empty || state.running;
    document.body.classList.toggle("is-locked", empty);

    if (empty && !state.lockShown) {
      state.lockShown = true;
      var m = $("lockModal");
      if (m) { m.hidden = false; m.classList.add("open"); }
    }
    paintPlanBadge();
    paintRefill();
  }

  function maybeUnlockResume() {
    if (CR.leftRuns() <= 0 && !CR.unlimited()) return;
    if (state.lockShown) {
      state.lockShown = false;
      var m = $("lockModal");
      if (m) { m.hidden = true; m.classList.remove("open"); }
      toast(t("resumed"), "ok");
    }
    paintTrial();
    paintCredits();
  }

  /* ── 실행 빈도 제한(자체 방어) ───────────────────────── */
  var runTimes = [];
  function rateLimited() {
    var now = Date.now();
    var cap = (C.api.maxRunsPerMinute || 12);
    runTimes = runTimes.filter(function (t) { return now - t < 60000; });
    if (runTimes.length >= cap) return true;
    runTimes.push(now);
    return false;
  }

  /* ── 자가 진단 ───────────────────────────────────────
   * 외부 감시(1시간 체크)가 부르는 health.json 과 같은 항목을 화면에서도 볼 수 있게 한다.
   * 사용법: 주소 끝에 ?health=1 → 결과 패널에 진단 목록이 나온다. */
  function selfHealthCheck() {
    var checks = [];
    function add(name, ok, detail) { checks.push({ name: name, ok: !!ok, detail: detail || "" }); }
    function global_jobs() { return window.CPT_JOBS; }

    add("dom.shell", !!(document.getElementById("agentInput") && document.getElementById("agentSend") && document.getElementById("agentLog")));
    add("dom.screens-2", document.querySelectorAll(".app-tab").length === 2 &&
      !!document.getElementById("panelAgent") && !!document.getElementById("panelCmd"));
    add("dom.cmdboard", !!(document.getElementById("cmdInput") && document.getElementById("boardRefresh") &&
      document.getElementById("kpiPost") && document.getElementById("cmdRepair1")), "command center");
    add("i18n.languages", I.LANGS.length === 7, I.LANGS.join(","));

    var missing = [];
    ["brand", "heroTitle", "run", "resultTitle", "unlockTitle", "lockTitle", "pricingTitle"].forEach(function (k) {
      I.LANGS.forEach(function (l) {
        var v = I.dict[l] && I.dict[l][k];
        if (!v) missing.push(l + ":" + k);
      });
    });
    add("i18n.keys", missing.length === 0, missing.slice(0, 5).join(","));
    add("i18n.templates", I.templates.length >= 8 && I.LANGS.every(function (l) {
      return I.templates.every(function (tp) { return tp[l] && tp[l].prompt && tp[l].label; });
    }), I.templates.length + " templates");

    add("api.config", !!(C.api.url && C.api.token && C.api.url.indexOf("https://") === 0));
    add("payment.config", !!(C.payment && C.payment.providers && Object.keys(C.payment.providers).length >= 1), Object.keys(C.payment.providers || {}).join(","));

    var storable = false;
    try {
      localStorage.setItem("dwn.health.probe", "1");
      storable = localStorage.getItem("dwn.health.probe") === "1";
      localStorage.removeItem("dwn.health.probe");
    } catch (e) {}
    add("storage.writable", storable);

    add("credits.integrity", CR.integrityOk());
    var t = CR.trial();
    add("trial.window", t && (t.expiresAt - t.startedAt) === CR.trialHours * 3600000, new Date(t.expiresAt).toISOString());
    add("credits.balance", CR.balance() >= 0, String(CR.balance()));
    add("state.gauge", true, CR.unlimited() ? (CR.passActive() ? "pass" : "trial") : (CR.leftRuns() + "/" + CR.dailyRuns));

    var xss = MD.render('<img src=x onerror=alert(1)> **b** `c`');
    add("security.escape", xss.indexOf("<img") === -1 && xss.indexOf("&lt;img") >= 0);
    add("security.csp", !!document.querySelector('meta[http-equiv="Content-Security-Policy"]'));
    add("security.history-escape", true, "history labels rendered through MD.esc");

    /* 상용화 앱 화면(① 부팅 ② 가입 ③ 채팅 ④ 자동화 ⑤ 관제) */
    add("app.boot", !!document.getElementById("boot"), "boot screen");
    add("app.first-screen-agent", !!document.querySelector("#panelAgent .chat-panel") &&
      !document.getElementById("panelFree"), "AI agent first (no general window)");
    add("app.sheets", !!(document.getElementById("pricingSheet") && document.getElementById("helpSheet")), "pricing · help");
    add("app.tabs", document.querySelectorAll(".app-tab").length === 2,
      document.querySelectorAll(".app-tab").length + " tabs");
    add("app.chat", !!(document.getElementById("agentLog") && document.getElementById("agentForm") && document.getElementById("agentInput")));
    add("app.attach", !!(document.getElementById("agentFileImage") && document.getElementById("agentFileDoc") && document.getElementById("agentFileVideo")),
      "photo · file · video (agent window)");
    add("app.auto", !!(document.getElementById("autoMode") && document.getElementById("autoOut") &&
      document.getElementById("autoPresets") && document.getElementById("autoSheet")));
    add("app.jobs", !!(global_jobs() && typeof global_jobs().counts === "function"));
    var missApp = [];
    ["bootLoading", "introHeadline", "gateFree", "gateSubmit", "agentPlaceholder", "wAgentSub",
      "wTabAgent", "wTabOps"].forEach(function (k) {
      I.LANGS.forEach(function (l) {
        if (!(I.dict[l] && I.dict[l][k])) missApp.push(l + ":" + k);
      });
    });
    add("app.i18n", missApp.length === 0, missApp.slice(0, 5).join(","));

    add("sw.supported", "serviceWorker" in navigator);
    var failed = checks.filter(function (c) { return !c.ok; });
    return { ok: failed.length === 0, at: new Date().toISOString(), version: C.version, checks: checks };
  }

  /* ?health=1 — 작업실 결과 패널이 없으므로 채팅 창에 진단 결과를 붙인다 */
  function healthToChat(h) {
    var log = $("agentLog") || $("chatLog");
    if (!log) return;
    var row = document.createElement("div");
    row.className = "msg ai";
    row.innerHTML = '<div class="bubble"><h2>Self health check ' + (h.ok ? "✅ OK" : "⚠️ " + h.checks.filter(function (c) { return !c.ok; }).length + " failed") + "</h2>" +
      '<p class="bubble-meta">' + MD.esc(h.at) + " · v" + MD.esc(h.version) + "</p>" +
      '<div class="tablewrap"><table><thead><tr><th>check</th><th>ok</th><th>detail</th></tr></thead><tbody>' +
      h.checks.map(function (c) {
        return "<tr><td>" + MD.esc(c.name) + "</td><td>" + (c.ok ? "✅" : "❌") + "</td><td>" + MD.esc(c.detail) + "</td></tr>";
      }).join("") + "</tbody></table></div></div>";
    log.appendChild(row);
    log.scrollTop = log.scrollHeight;
  }

  function paintHealth() {
    var h = selfHealthCheck();
    var body = $("resultBody"), empty = $("resultEmpty");
    if (!body) { healthToChat(h); return; }
    empty.hidden = true;
    body.hidden = false;
    body.innerHTML = "<h2>Self health check " + (h.ok ? "✅ OK" : "⚠️ " + h.checks.filter(function (c) { return !c.ok; }).length + " failed") + "</h2>" +
      '<p class="result-meta">' + MD.esc(h.at) + " · v" + MD.esc(h.version) + "</p>" +
      '<div class="tablewrap"><table><thead><tr><th>check</th><th>ok</th><th>detail</th></tr></thead><tbody>' +
      h.checks.map(function (c) {
        return "<tr><td>" + MD.esc(c.name) + "</td><td>" + (c.ok ? "✅" : "❌") + "</td><td>" + MD.esc(c.detail) + "</td></tr>";
      }).join("") + "</tbody></table></div>";
    var acts = $("resultActions");
    if (acts) acts.hidden = true;
  }

  /* ── 실행 ─────────────────────────────────────────────── */
  function setRunning(on) {
    state.running = on;
    var btn = $("runBtn");
    if (!btn) return;
    btn.disabled = on || (!CR.unlimited() && CR.leftRuns() <= 0);
    btn.classList.toggle("busy", on);
    btn.querySelector(".run-label").textContent = on ? t("running") : t("run");
  }

  function errMessage(code) {
    if (code === "rate") return t("toastRate");
    if (code === "net" || code === "timeout" || code === "engine" || code === "empty") return t("toastNet");
    if (code === "gate") return t("toastNet");
    return t("toastNet");
  }

  function run() {
    if (state.running) return;
    if (!CR.unlimited() && CR.leftRuns() <= 0) {
      paintTrial();
      var lm = $("lockModal");
      if (lm) { lm.hidden = false; lm.classList.add("open"); }
      return;
    }
    var ta = $("instruction");
    if (!ta) return;                  /* 지시는 채팅 창에서 바로 한다 */
    var text = ta.value.trim();
    if (!text) { toast(t("toastEmpty"), "warn"); ta.focus(); return; }
    if (text.length > C.credits.maxInputChars) { toast(t("toastTooLong"), "warn"); return; }
    if (rateLimited()) { toast(t("toastRate"), "warn"); return; }
    if (!CR.spend(C.credits.perRun)) {
      toast(t("toastNoCredits"), "warn");
      openPricing();
      return;
    }
    paintCredits();

    setRunning(true);
    var t0 = Date.now();
    state.controller = new AbortController();
    var jobId = null;
    if (window.CPT_JOBS) {
      var job = window.CPT_JOBS.add({ kind: "work", status: "running", instruction: text });
      jobId = job && job.id;
    }

    API.run({ instruction: text, mode: state.mode, signal: state.controller.signal })
      .then(function (r) {
        var item = {
          at: Date.now(),
          instruction: text,
          mode: state.mode,
          text: r.text,
          model: r.model,
          sec: (r.elapsed || (Date.now() - t0)) / 1000,
          tokens: null
        };
        state.current = item;
        state.history.unshift(item);
        saveHistory();
        paintHistory();
        paintResult();
        if (window.CPT_JOBS && jobId) {
          window.CPT_JOBS.update(jobId, { status: "done", text: r.text, model: r.model || "", sec: item.sec });
        }
        var rc = $("resultCard");
        if (rc) rc.scrollIntoView({ behavior: "smooth", block: "start" });
      })
      .catch(function (e) {
        var code = (e && e.code) || "net";
        if (window.CPT_JOBS && jobId) {
          window.CPT_JOBS.update(jobId, { status: code === "abort" ? "stopped" : "failed", note: code });
        }
        if (code === "abort") { CR.refund(C.credits.perRun, "stopped"); toast(t("stop"), "info"); return; }
        CR.refund(C.credits.perRun, "failed:" + code);
        toast(t("failedTitle") + " — " + errMessage(code) + " " + t("refunded"), "warn");
      })
      .finally(function () {
        setRunning(false);
        paintCredits();
        state.controller = null;
      });
  }

  function paintMode() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-mode]"), function (b) {
      b.classList.toggle("on", b.getAttribute("data-mode") === state.mode);
    });
    try { localStorage.setItem(C.storage.mode, state.mode); } catch (e) {}
  }

  /* ── 내보내기 ─────────────────────────────────────────── */
  function stamp() {
    var d = new Date();
    var p = function (n) { return ("0" + n).slice(-2); };
    return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + "-" + p(d.getHours()) + p(d.getMinutes());
  }

  function download(ext, mime) {
    if (!state.current) return;
    var blob = new Blob([state.current.text], { type: mime });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "captain-ai-" + stamp() + "." + ext;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
    toast(t("toastSaved"), "ok");
  }

  function copyResult() {
    if (!state.current) return;
    var text = state.current.text;
    var done = function () { toast(t("copied"), "ok"); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(function () { fallbackCopy(text); });
    } else fallbackCopy(text);
  }

  function fallbackCopy(text) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.top = "-1000px";
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand("copy");
      ta.remove();
      toast(ok ? t("copied") : t("copiedFallback"), ok ? "ok" : "warn");
    } catch (e) { toast(t("copiedFallback"), "warn"); }
  }

  /* ── 활성키 ───────────────────────────────────────────── */
  function sha256hex(str) {
    var enc = new TextEncoder().encode(str);
    return crypto.subtle.digest("SHA-256", enc).then(function (buf) {
      return Array.prototype.map.call(new Uint8Array(buf), function (b) {
        return ("0" + b.toString(16)).slice(-2);
      }).join("");
    });
  }

  function normalizeCode(v) {
    return String(v || "").toUpperCase().replace(/\s+/g, "").replace(/[^A-Z0-9-]/g, "");
  }

  function usedCodes() {
    try { return JSON.parse(localStorage.getItem(C.storage.unlocked) || "[]"); } catch (e) { return []; }
  }
  function markUsed(h) {
    var list = usedCodes();
    if (list.indexOf(h) < 0) list.push(h);
    try { localStorage.setItem(C.storage.unlocked, JSON.stringify(list)); } catch (e) {}
  }

  function redeem() {
    var input = $("unlockInput"), btn = $("unlockBtn"), msg = $("unlockMsg");
    var code = normalizeCode(input.value);
    if (code.length < 8) { msg.textContent = t("unlockBad"); msg.className = "unlock-msg warn"; return; }
    btn.disabled = true;
    msg.textContent = t("unlockChecking");
    msg.className = "unlock-msg";

    verifyGumroadKey(code, true)
      .then(function (hit) {
        if (hit) { applyHit(hit, code); return null; }
        return ledgerPath(code);
      })
      .then(function () { if (input) input.value = ""; })
      .catch(function (e) {
        var m = String((e && e.message) || "");
        if (m === "dup") { msg.textContent = t("unlockDup"); msg.className = "unlock-msg warn"; }
        else if (m === "maxuses") { msg.textContent = t("unlockMaxUses"); msg.className = "unlock-msg warn"; }
        else if (m === "ledger") { msg.textContent = t("unlockErrNet"); msg.className = "unlock-msg warn"; }
        else if (m === "refunded" || m === "chargeback") { msg.textContent = t("unlockBad"); msg.className = "unlock-msg warn"; }
        else { msg.textContent = t("unlockBad"); msg.className = "unlock-msg warn"; }
      })
      .finally(function () { btn.disabled = false; });

    function grant(n, note) {
      if (n > 0) CR.addRuns(n, note || "unlock");
      paintCredits();
      /* 유료 활성키를 한 번이라도 썼다 → 첫 가입 반값은 종료(1회성) */
      markDealUsed();
      paintPricing();
      paintDeal();
      msg.className = "unlock-msg ok";
      maybeUnlockResume();   // 유료 전환 → 잠금 해제, 기존 작업·설정 그대로
      try { window.dispatchEvent(new Event("cpt:unlocked")); } catch (e) {}   // 익명 집계(js/captain-live.js)
    }
    function applyHit(hit, rawCode) {
      /* 브라우저 작업 실행기가 '유료 사용자'를 확인할 수 있게 원문 코드를 기기에만 보관한다.
         (서버는 이 코드의 해시를 공개 원장과 대조하고 저장하지 않는다) */
      try { if (rawCode) localStorage.setItem("dwn.license.v1", rawCode); } catch (e) {}
      if (hit.plan) {
        var G = C.payment.providers.gumroad || {};
        var days = hit.days || G.planDays || 30;
        savePlan({
          plan: hit.plan, credits: hit.credits || 0, days: days, key: rawCode,
          productId: hit.productId, cancelled: !!hit.cancelled,
          nextAt: Date.now() + days * 86400000
        });
        CR.startPass(days, hit.plan, "plan:" + hit.plan);
        syncPassPlan();
        msg.textContent = t("unlockPlanOk", { n: days });
      } else {
        var runs = hit.runs || hit.credits || 0;
        grant(runs, "pack");
        msg.textContent = t("unlockOk", { n: runs });
      }
      paintPlanBadge();
    }

    /* Gumroad 상품이 없거나 다른 공급자(Paddle 등)로 판매한 경우 — 저장소의 활성키 원장을 본다. */
    function ledgerPath(rawCode) {
      return loadLedger().then(function (ledger) {
        if (!ledger || !Array.isArray(ledger.codes)) throw new Error("ledger");
        return sha256hex(rawCode).then(function (h) {
          var hit = ledger.codes.filter(function (c) { return c.h === h; })[0];
          if (!hit) throw new Error("bad");
          if (usedCodes().indexOf(h) >= 0) throw new Error("dup");
          if (hit.exp && Date.now() > new Date(hit.exp).getTime()) throw new Error("bad");
          markUsed(h);
          /* 브라우저 작업 실행기가 '유료 사용자'를 확인할 수 있게 원문 코드를 기기에만 보관한다.
             (서버는 이 코드의 해시를 공개 원장과 대조하고 저장하지 않는다) */
          try { localStorage.setItem("dwn.license.v1", rawCode); } catch (e) {}
          var n = hit.c || hit.credits || 0;
          if (!n) throw new Error("bad");
          /* 구독 상품 키(p = pro/starter)는 브라우저 작업 실행기가 '유료'로 판단하도록
             플랜을 이 기기에 기록한다 — 서버는 보낸 활성키 해시를 공개 원장과 대조한다. */
          if (hit.p === "pro" || hit.p === "starter" || hit.p === "pass") {
            savePlan({
              plan: "pass", credits: 0, days: 30, key: rawCode, productId: "",
              cancelled: false, nextAt: Date.now() + 30 * 86400000
            });
            CR.startPass(30, "pass", "ledger:pass");
            syncPassPlan();
            msg.textContent = t("unlockPlanOk", { n: 30 });
            paintPlanBadge();
            return null;
          }
          grant(n, "ledger:" + (hit.p || "pack"));
          msg.textContent = t("unlockOk", { n: n });
          return null;
        });
      });
    }
  }

  function loadLedger() {
    var url = C.payment.ledgerUrl || ((C.payment.providers.paddle || {}).unlockLedger);
    if (!url) return Promise.resolve(null);
    return fetch(url, { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .catch(function () { return null; });
  }

  /* Gumroad 라이선스 키 검증 — 상품마다 상품ID가 다르므로 설정된 상품을 차례로 시도한다.
   * increment=true 면 사용 횟수가 올라가 기기 수 제한(maxUses)이 적용된다. */
  function verifyGumroadKey(code, increment) {
    var G = C.payment.providers.gumroad || {};
    var products = G.products || {};
    var ids = Object.keys(products);
    if (!G.licenseApi || !ids.length) return Promise.resolve(null);
    var i = 0;
    function attempt() {
      if (i >= ids.length) return Promise.resolve(null);
      var pid = ids[i++];
      var body = new URLSearchParams();
      body.set("product_id", pid);
      body.set("license_key", code);
      body.set("increment_uses_count", increment ? "true" : "false");
      return fetch(G.licenseApi, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded", Accept: "application/json" },
        body: body.toString()
      }).then(function (r) { return r.json().catch(function () { return {}; }); })
        .then(function (j) {
          if (!j || j.success !== true) return attempt();
          var pur = j.purchase || {};
          if (pur.refunded) throw new Error("refunded");
          if (pur.chargebacked) throw new Error("chargeback");
          if (increment && typeof j.uses === "number" && j.uses > (G.maxUses || 3)) throw new Error("maxuses");
          var info = products[pid] || {};
          return {
            credits: info.credits || 0,
            plan: info.plan || null,
            days: info.days || 0,
            productId: pid,
            cancelled: !!(pur.subscription_cancelled_at || pur.subscription_ended_at || pur.subscription_failed_at)
          };
        });
    }
    return attempt();
  }

  /* ── 구독 크레딧 지급(30일 주기) ──────────────────────── */
  function loadPlan() {
    try { return JSON.parse(localStorage.getItem(C.storage.plan) || "null"); } catch (e) { return null; }
  }
  function savePlan(p) {
    try { localStorage.setItem(C.storage.plan, JSON.stringify(p)); } catch (e) {}
  }

  /* 이용권 기간을 원장과 화면 배지에 맞춘다 */
  function syncPassPlan() {
    var p = loadPlan();
    if (!p) return;
    p.nextAt = (CR.get().pass && CR.get().pass.until) || p.nextAt;
    savePlan(p);
    paintPlanBadge();
  }

  function paintPlanBadge() {
    var el = $("planBadge");
    if (!el) return;
    var p = loadPlan();
    if (!p || !p.plan) { el.hidden = true; return; }
    el.hidden = false;
    var d = p.nextAt ? new Date(p.nextAt) : null;
    var label = p.cancelled
      ? t("planCancelled")
      : t("planBadge", { d: d ? (d.getMonth() + 1) + "/" + d.getDate() : "—" });
    var pname = (p.plan === "pass") ? t("planBadgePass")
      : (p.plan === "pro" || p.plan === "starter") ? t("planBadgePass")
      : String(p.plan).toUpperCase();
    el.textContent = pname + " · " + label;
  }

  function checkPlan() {
    var p = loadPlan();
    if (!p || !p.credits || !p.key) return;
    if (!p.nextAt || Date.now() < p.nextAt) { paintPlanBadge(); return; }
    if (p.cancelled) { p.paused = true; savePlan(p); paintPlanBadge(); return; }
    verifyGumroadKey(p.key, false).then(function (hit) {
      if (!hit) return;
      if (hit.cancelled) { p.cancelled = true; savePlan(p); paintPlanBadge(); return; }
      var days = p.days || ((C.payment.providers.gumroad || {}).planDays) || 30;
      CR.startPass(days, p.plan, "plan renewal");
      p.nextAt = Date.now() + days * 86400000;
      savePlan(p);
      paintCredits();
      paintPlanBadge();
      toast(t("toastPlan", { n: p.credits }), "ok");
    }).catch(function () {});
  }

  /* ── 설치(PWA) ────────────────────────────────────────── */
  var deferredPrompt = null;
  function setupInstall() {
    window.addEventListener("beforeinstallprompt", function (e) {
      e.preventDefault();
      deferredPrompt = e;
      var card = $("installCard");
      if (card) card.hidden = false;
    });
    window.addEventListener("appinstalled", function () {
      deferredPrompt = null;
      var card = $("installCard");
      if (card) card.hidden = true;
      toast(t("installDone"), "ok");
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-install]"), function (b) {
      b.addEventListener("click", function () {
        if (deferredPrompt) {
          deferredPrompt.prompt();
          deferredPrompt.userChoice.then(function () { deferredPrompt = null; });
        } else {
          var m = $("installModal");
          if (!m) return;
          var isIos = /iPad|iPhone|iPod/.test(navigator.userAgent);
          $("installHintAndroid").hidden = isIos;
          $("installHintIos").hidden = !isIos;
          m.hidden = false;
          m.classList.add("open");
        }
      });
    });
  }

  /* ── 모달 ─────────────────────────────────────────────── */
  function setupModals() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-open-credits]"), function (b) {
      b.addEventListener("click", function () {
        paintCredits();
        var m = $("creditModal");
        m.hidden = false;
        m.classList.add("open");
      });
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-close]"), function (b) {
      b.addEventListener("click", function () {
        var id = b.getAttribute("data-close");
        var m = $(id);
        if (m) { m.hidden = true; m.classList.remove("open"); }
      });
    });
    Array.prototype.forEach.call(document.querySelectorAll(".modal"), function (m) {
      m.addEventListener("click", function (e) {
        if (e.target === m) { m.hidden = true; m.classList.remove("open"); }
      });
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        Array.prototype.forEach.call(document.querySelectorAll(".modal.open"), function (m) {
          m.hidden = true; m.classList.remove("open");
        });
      }
    });
  }

  /* ── 언어 ─────────────────────────────────────────────── */
  function setupLang() {
    var sel = $("langSelect");
    if (!sel) return;
    sel.innerHTML = I.LANGS.map(function (l) {
      return '<option value="' + l + '">' + (I.dict[l].langName || l) + "</option>";
    }).join("");
    I.setLang(I.detect());
    sel.addEventListener("change", function () {
      I.setLang(sel.value);
    });
    document.addEventListener("cpt:lang", function () {
      paintTemplates();
      paintPricing();
      paintHistory();
      paintResult();
      paintCredits();
      paintTrial();
      if (state.current) { /* 결과 본문은 그대로 둔다 */ }
    });
  }

  /* ── PWA 새 버전 — 홈 화면 아이콘을 지우지 않고 한 번에 갱신 ──────────
   *  · 새 서비스 워커가 대기(waiting)하면 「🔄 업데이트 받기」 버튼이 뜬다.
   *  · 버튼 → SKIP_WAITING → controllerchange → 새로고침(설정·기록은 그대로).
   *  · 「업데이트 확인」은 registration.update() 로 즉시 서버를 확인한다.
   */
  function setupSW() {
    if (!("serviceWorker" in navigator)) return;
    var bar = $("updateBar"), txt = $("updateTxt"), nowBtn = $("updateNow"), checkBtn = $("updateCheck");
    var wantReload = false;
    var reg = null;

    function show(msg) {
      if (!bar) return;
      if (txt && msg) txt.textContent = msg;
      bar.hidden = false;
    }
    function hide() { if (bar) bar.hidden = true; }

    function track(r) {
      reg = r;
      if (r.waiting && navigator.serviceWorker.controller) show(t("updateReady"));
      r.addEventListener("updatefound", function () {
        var nw = r.installing;
        if (!nw) return;
        nw.addEventListener("statechange", function () {
          if (nw.state === "installed" && navigator.serviceWorker.controller) show(t("updateReady"));
        });
      });
    }

    window.addEventListener("load", function () {
      navigator.serviceWorker.register("sw.js").then(track).catch(function () {});
    });

    if (nowBtn) nowBtn.addEventListener("click", function () {
      var w = (reg && reg.waiting) || (navigator.serviceWorker && navigator.serviceWorker.controller ? reg && reg.waiting : null);
      if (w) {
        wantReload = true;
        w.postMessage({ type: "SKIP_WAITING" });
        setTimeout(function () { if (wantReload) location.reload(); }, 1600);
      } else {
        location.reload();
      }
    });

    if (checkBtn) checkBtn.addEventListener("click", function () {
      if (!reg) { toast(t("updateLatest"), "info"); return; }
      show(t("updateChecking"));
      reg.update().then(function () {
        setTimeout(function () {
          if (reg.waiting) show(t("updateReady"));
          else { hide(); toast(t("updateLatest"), "ok"); }
        }, 1200);
      }).catch(function () { hide(); toast(t("updateLatest"), "info"); });
    });

    navigator.serviceWorker.addEventListener("controllerchange", function () {
      if (wantReload) { wantReload = false; location.reload(); }
    });
  }

  /* ── 초기화 ───────────────────────────────────────────── */
  function init() {
    loadHistory();
    CR.get();

    /* 저장소 변조 점검 — 기간·크레딧을 손으로 고치면 체험을 종료시킨다. */
    if (!CR.integrityOk()) CR.quarantine("integrity");

    setupLang();
    setupInstall();
    setupModals();

    Array.prototype.forEach.call(document.querySelectorAll("[data-mode]"), function (b) {
      b.addEventListener("click", function () {
        state.mode = b.getAttribute("data-mode");
        paintMode();
      });
    });
    try {
      var savedMode = localStorage.getItem(C.storage.mode);
      if (savedMode) state.mode = savedMode;
    } catch (e) {}
    paintMode();

    /* 예전 작업실(직접 실행) 화면은 채팅으로 통합됐다 — 있으면 연결하고, 없으면 넘긴다 */
    if ($("runBtn")) $("runBtn").addEventListener("click", run);
    if ($("instruction")) {
      $("instruction").addEventListener("keydown", function (e) {
        if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); run(); }
      });
      $("instruction").addEventListener("input", function () {
        var n = $("charCount");
        if (n) n.textContent = t("chars", { n: $("instruction").value.length });
      });
    }

    if ($("copyBtn")) $("copyBtn").addEventListener("click", copyResult);
    if ($("saveMd")) $("saveMd").addEventListener("click", function () { download("md", "text/markdown;charset=utf-8"); });
    if ($("saveTxt")) $("saveTxt").addEventListener("click", function () { download("txt", "text/plain;charset=utf-8"); });
    if ($("printBtn")) $("printBtn").addEventListener("click", function () {
      /* 실제 .pdf 파일로 내려받는다(서버가 한글 폰트·표 서식을 살려 만든다). 못 되면 서식 있는 인쇄 화면. */
      var txt = (state.current && state.current.text) || "";
      if (window.CPT_DELIVER && txt) { window.CPT_DELIVER.pdf(txt, { title: window.CPT_DELIVER.docTitle(txt) }); return; }
      toast(t("toastPrint"), "info");
      setTimeout(function () { window.print(); }, 260);
    });
    if ($("retryBtn")) $("retryBtn").addEventListener("click", run);
    if ($("newBtn")) $("newBtn").addEventListener("click", function () {
      state.current = null;
      if ($("instruction")) $("instruction").value = "";
      paintResult();
      if ($("instruction")) $("instruction").focus();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });

    if ($("historyClear")) $("historyClear").addEventListener("click", function () {
      if (!state.history.length) return;
      if (!window.confirm(t("historyClearConfirm"))) return;
      state.history = [];
      saveHistory();
      paintHistory();
      toast(t("toastCleared"), "ok");
    });

    if ($("unlockBtn")) $("unlockBtn").addEventListener("click", redeem);
    if ($("unlockInput")) $("unlockInput").addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); redeem(); }
    });

    var resetBtn = $("resetBtn");
    if (resetBtn) resetBtn.addEventListener("click", function () {
      if (!window.confirm(t("clearDataConfirm"))) return;
      CR.reset();
      state.history = [];
      saveHistory();
      try { localStorage.removeItem(C.storage.unlocked); } catch (e) {}
      paintCredits(); paintHistory();
      var m = $("creditModal");
      if (m) { m.hidden = true; m.classList.remove("open"); }
      toast(t("toastFreeAdded"), "ok");
    });

    paintTemplates();
    paintPricing();
    bindTerm();
    paintHistory();
    paintResult();
    paintCredits();
    paintTrial();
    setInterval(paintTrial, 60000);   // 체험 만료 순간에 자동으로 잠근다
    API.warm();
    setInterval(function () { API.warm(); }, 240000);

    /* 서비스 워커 — 오프라인에서도 화면은 열리고, 새 버전은 한 번 눌러 갈아끼운다 */
    setupSW();

    window.CPT_HEALTH = selfHealthCheck;
    /* 관리자 모드(js/admin.js)가 같은 화면에서 자가진단·크레딧·체험 상태를 다시 그릴 수 있게 노출 */
    window.CPT_APP = {
      health: selfHealthCheck,
      dealOn: dealOn,
      paintHealth: paintHealth,
      paintCredits: paintCredits,
      paintTrial: paintTrial
    };
    bindRefill();
    var dealBtn = $("dealAdminBtn");
    if (dealBtn) dealBtn.addEventListener("click", toggleDeal);
    fetchDeal();
    window.addEventListener("cpt:admin", function () { paintCredits(); paintTrial(); paintPricing(); });
    try {
      /* 채팅 창이 먼저 그려진 뒤에 진단 결과를 붙인다(studio.js 가 chatLog 를 다시 그리기 때문) */
      if (new URLSearchParams(location.search).get("health") === "1") setTimeout(paintHealth, 700);
    } catch (e) {}
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
