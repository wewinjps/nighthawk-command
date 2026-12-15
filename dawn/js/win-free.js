/* Dawn AI — ① 일반 AI창 (순수 AI · 회원 무료 무제한)
 *
 *  피클 채팅창처럼 깔끔한 말풍선 · 읽기 편한 글자 크기(16px/1.78).
 *  · 스피커(읽어주기): 켜면 답변이 말과 글로 동시에 나오고, 말풍선마다 다시 듣기/정지.
 *  · 그림 생성: "그려줘" 하면 FLUX 로 그려 바로 보여주고 저장·공유.
 *  · 파일: 요청한 형식(.md .txt .html .csv .json .pdf)으로 만들어 저장.
 *  · 복사·부분선택·공유: 말풍선 텍스트는 언제나 드래그 선택되고, 드래그하면 복사 버튼이 뜬다.
 *  · 요금: 회원(가입 완료)은 크레딧 0 — 무제한.
 *  · 사진·동영상·PDF·문서를 첨부하면 게이트웨이로 실제 전달되어 AI 가 내용을 보고 답한다.
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};
  var I = global.CPT_I18N;
  var CR = global.CPT_CREDITS;
  var API = global.CPT_API;
  var CORE = global.CPT_CORE;
  var JOBS = global.CPT_JOBS;

  var t = function (k, v) { return I && I.t ? I.t(k, v) : k; };
  var $ = function (id) { return document.getElementById(id); };

  var K_MSGS = "dwn.free.msgs.v1";
  var MAX_MSGS = 40;

  var state = {
    msgs: [],
    atts: [],
    running: false,
    ctrl: null,
    queue: []
  };

  function registered() {
    try {
      var u = JSON.parse(localStorage.getItem((C.storage && C.storage.user) || "dwn.user.v1") || "null");
      return !!(u && u.nick);
    } catch (e) { return false; }
  }

  function freeUnlimited() { return registered() || CORE.adminOn() || CR.unlimited(); }

  /* ── 저장/복원 ─────────────────────────────────────────── */
  function loadMsgs() {
    try {
      var raw = JSON.parse(localStorage.getItem(K_MSGS) || "[]");
      if (Array.isArray(raw)) {
        state.msgs = raw.filter(function (m) { return m && m.role && (m.text || m.image); }).slice(-MAX_MSGS);
        state.msgs.forEach(function (m) { if (m.image) m.image = null; });   // 그림 원본은 다시 그리는 편이 안전
      }
    } catch (e) { state.msgs = []; }
  }
  function saveMsgs() {
    try {
      var slim = state.msgs.filter(function (m) { return !m.thinking; }).slice(-MAX_MSGS).map(function (m) {
        return { id: m.id, role: m.role, text: m.text || "", meta: m.meta || "", at: m.at || Date.now() };
      });
      localStorage.setItem(K_MSGS, JSON.stringify(slim));
    } catch (e) {}
  }

  /* ── 화면 ──────────────────────────────────────────────── */
  function emptyBlock() {
    var u = null;
    try { u = JSON.parse(localStorage.getItem((C.storage && C.storage.user) || "dwn.user.v1") || "null"); } catch (e) {}
    var title = (u && u.nick) ? t("chatGreet", { n: u.nick }) : t("chatEmptyTitle");
    var sugs = [
      { icon: "✍️", text: t("wSug1") },
      { icon: "📊", text: t("wSug2") },
      { icon: "🧾", text: t("wSug3") },
      { icon: "🖼", text: t("wSug4") }
    ];
    return '<div class="chat-empty">' +
      '<div class="chat-empty-mark"><img src="dawn/icons/mark-256.png" width="56" height="56" alt=""></div>' +
      '<b class="chat-empty-title">' + CORE.esc(title) + "</b>" +
      '<p class="chat-empty-body">' + CORE.esc(t("wFreeEmptyBody")) + "</p>" +
      '<div class="chat-sugs">' + sugs.map(function (s, i) {
        return '<button class="chat-sug" type="button" data-sug="' + i + '"><span>' + s.icon + "</span>" + CORE.esc(s.text) + "</button>";
      }).join("") + "</div></div>";
  }

  function paint(keepScroll) {
    var log = $("chatLog");
    if (!log) return;
    var atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 120;
    if (!state.msgs.length) {
      log.innerHTML = emptyBlock();
      bindSugs();
      return;
    }
    log.innerHTML = state.msgs.map(function (m) { return CORE.bubbleHtml(m, { label: t("wFreeLabel") }); }).join("");
    CORE.bindBubble(log, byId, {
      onStop: function () { stopRun(); },
      onWebRun: function (offer) { fillInput(offer.goal || offer.url); }
    });
    if (!keepScroll || atBottom) log.scrollTop = log.scrollHeight;
  }

  function bindSugs() {
    Array.prototype.forEach.call(document.querySelectorAll("#chatLog [data-sug]"), function (b) {
      b.addEventListener("click", function () {
        var map = [t("wSug1Prompt"), t("wSug2Prompt"), t("wSug3Prompt"), t("wSug4Prompt")];
        fillInput(map[Number(b.getAttribute("data-sug"))] || "");
      });
    });
  }

  function byId(id) {
    return state.msgs.filter(function (m) { return m.id === id; })[0] || null;
  }

  function fillInput(text) {
    var ta = $("chatInput");
    if (!ta) return;
    ta.value = String(text || "");
    autoGrow();
    try { ta.focus(); } catch (e) {}
  }

  function autoGrow() {
    var ta = $("chatInput");
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(190, ta.scrollHeight) + "px";
  }

  /* ── 크레딧·머리글 ─────────────────────────────────────── */
  function paintHead() {
    var chip = $("freeChip");
    if (chip) {
      var text;
      if (CR.isVip && CR.isVip()) text = t("wFreeVip");
      else if (CORE.adminOn()) text = t("wAdminFree");
      else if (registered()) text = t("wFreeMember");
      else if (CR.passActive()) text = t("wFreePass", { d: CR.passDaysLeft() });
      else if (CR.trialActive()) text = t("wFreeTrial", { d: Math.max(0, CR.trialDaysLeft() - 1) });
      else text = t("wFreeGauge", { n: CR.leftRuns() });
      chip.textContent = text;
      chip.className = "chip free";
    }
    var hint = $("chatHint");
    if (hint) hint.textContent = t("wFreeHint");
    CORE.paintTts();
  }

  /* ── 프롬프트 ─────────────────────────────────────────── */
  function sysExtra(text) {
    var lines = [
      "QUALITY BAR: You are Dawn AI, the general assistant of the Dawn AI app. The standard is a world-class expert who is precise, warm and fast — never a shallow one-line reply.",
      "Think first, then answer: work out what the user really needs, then give the deliverable itself.",
      "Depth: explain the reasoning that changes the answer, give concrete numbers, steps or examples, and end with the next action when useful. Do not pad with filler or repeat the question.",
      "Structure: short headline, then tight sections; tables for comparisons; numbered steps for procedures. Keep it readable on a phone.",
      "Creative work (novel, poem, script, lyrics, slogan, brand story, plan) must be original, vivid and finished — never a template with blanks.",
      "Never invent facts, prices, laws, statistics or citations. Mark anything uncertain as '확인 필요'.",
      "Answer in the same language as the user's message."
    ];
    var ext = requestedExt(text);
    if (ext === "json") lines.push("FILE REQUEST: the user wants a .json file. Answer with ONE valid JSON document inside a ```json code block (no comments, no trailing commas).");
    if (ext === "csv") lines.push("FILE REQUEST: the user wants a .csv file. Answer with a ```csv code block: a header row, comma separated, no markdown table.");
    if (ext === "html") lines.push("FILE REQUEST: the user wants a .html file. Answer with ONE self-contained runnable HTML document inside a ```html code block (inline CSS/JS, viewport meta, no external CDN).");
    if (ext === "md" || ext === "txt") lines.push("FILE REQUEST: the user wants a ." + ext + " file. Write the complete document as the answer.");
    if (ext === "pdf") lines.push("FILE REQUEST: the user wants a .pdf. Write a print-ready document: title, sections, tables, no chat-like phrasing.");
    if ($("chatTray") && state.atts.length) {
      lines.push("Attachments: the photo/video/PDF content and document text are provided with this message. Read them and answer from what they actually contain. If something could not be read, say so plainly instead of guessing.");
    }
    return lines.join("\n");
  }

  function requestedExt(text) {
    var s = String(text || "").toLowerCase();
    var m = /\.(md|markdown|txt|html|htm|csv|json|pdf)\b/.exec(s) || /(?:md|markdown|txt|text|html|csv|json|pdf)\s*(?:파일|형식|로|으로)/.exec(s);
    if (!m) return "";
    var v = (m[1] || m[0]).toLowerCase();
    if (v === "markdown") v = "md";
    if (v === "htm") v = "html";
    if (["md", "txt", "html", "csv", "json", "pdf"].indexOf(v) < 0) return "";
    /* 'PDF 로 읽어줘' 같은 요청은 파일 생성이 아니다 */
    if (v === "pdf" && !/(만들|생성|저장|내려|변환|작성|줘)/.test(s)) return "";
    return v;
  }

  /* ── 보내기 ───────────────────────────────────────────── */
  function send() {
    var ta = $("chatInput");
    var text = (ta && ta.value || "").trim();
    if (!text && !state.atts.length) { CORE.toast(t("toastEmpty"), "warn"); if (ta) ta.focus(); return; }
    if (text.length > ((C.credits && C.credits.maxInputChars) || 8000)) { CORE.toast(t("toastTooLong"), "warn"); return; }

    if (state.running) { state.queue.push({ text: text, atts: state.atts.slice() }); state.atts = []; paintTray(); if (ta) ta.value = ""; autoGrow(); CORE.toast(t("wQueued"), "info"); return; }

    var mine = state.atts.slice();
    state.atts = [];
    paintTray();
    if (ta) { ta.value = ""; autoGrow(); }
    runOne(text, mine);
  }

  function runOne(text, atts) {
    var um = { id: CORE.uid("u"), role: "user", text: text, atts: atts, at: Date.now() };
    var am = { id: CORE.uid("a"), role: "ai", thinking: true, stage: t("wThinking"), text: "" };
    state.msgs.push(um, am);
    paint();
    state.running = true;

    var job = JOBS ? JOBS.add({ kind: "chat", status: "running", instruction: text || t("wAttachOnly") }) : null;
    var t0 = Date.now();

    var finish = function () {
      state.running = false;
      saveMsgs();
      paint();
      CORE.paintTts();
      if (state.queue.length) {
        var next = state.queue.shift();
        setTimeout(function () { runOne(next.text, next.atts); }, 120);
      }
    };

    /* 그림 요청 — 사진/파일 없이 '그려줘'류면 곧장 그린다 */
    if (!atts.length && CORE.wantsImage(text)) {
      am.stage = t("wImgMaking");
      paint();
      CORE.generateImage(text).then(function (img) {
        am.thinking = false;
        am.image = img;
        am.text = t("wImgDone");
        am.meta = (img.engine || "FLUX") + " · " + img.w + "×" + img.h + " · " + (img.ms / 1000).toFixed(1) + "s";
        if (job && JOBS) JOBS.update(job.id, { status: "done", text: t("wImgDone"), sec: (Date.now() - t0) / 1000 });
        finish();
        if (CORE.tts.on) CORE.speak(t("wImgDoneSpoken", { p: img.prompt.slice(0, 120) }), am.id);
      }).catch(function (e) {
        am.thinking = false;
        am.error = t("wImgFail");
        am.warn = t("wImgFailHint");
        if (job && JOBS) JOBS.update(job.id, { status: "failed", note: "image" });
        finish();
      });
      return;
    }

    var useCredit = !freeUnlimited();
    if (useCredit && !CR.spend(1)) {
      am.thinking = false;
      am.error = t("toastNoCredits");
      state.running = false;
      if (global.CPT_SCREENS) global.CPT_SCREENS.openSheet("pricingSheet");
      paint();
      return;
    }
    if (global.CPT_APP && global.CPT_APP.paintCredits) global.CPT_APP.paintCredits();

    var content = CORE.contentFor(text || t("wAttachOnly"), atts);
    var media = CORE.hasMedia(atts);
    state.ctrl = new AbortController();

    API.chat({
      mode: "smart",
      maxTokens: media ? 4096 : 3200,
      temperature: 0.55,
      timeoutMs: media ? 100000 : 70000,
      signal: state.ctrl.signal,
      messages: [
        { role: "system", content: (API.system || "") + "\n\n" + sysExtra(text) },
        { role: "user", content: content }
      ]
    }).then(function (r) {
      var sec = (r.elapsed || (Date.now() - t0)) / 1000;
      am.thinking = false;
      am.text = r.text;
      am.meta = (r.model || "ai") + " · " + sec.toFixed(1) + "s · " + t("chars", { n: r.text.length });
      var ext = requestedExt(text);
      if (ext) {
        am.file = { ext: ext };
        am.warn = t("wFileReady", { e: ext });
      }
      var ph = (global.CPT_STUDIO && global.CPT_STUDIO.placeholders) ? global.CPT_STUDIO.placeholders(r.text) : [];
      if (ph && ph.length) am.warn = (am.warn ? am.warn + "\n" : "") + t("chatPlaceholderNote", { v: ph.join(", ") });
      if (job && JOBS) JOBS.update(job.id, { status: "done", text: r.text, model: r.model || "", sec: sec });
      finish();
      if (CORE.tts.on) CORE.speak(r.text, am.id);
    }).catch(function (e) {
      var code = (e && e.code) || "net";
      am.thinking = false;
      if (code === "abort") { am.error = t("stop"); }
      else if (code === "vision") { am.error = t("wVisionFail"); am.warn = t("wVisionHint"); }
      else if (code === "rate") { am.error = t("toastRate"); }
      else { am.error = t("failedTitle") + " — " + t("toastNet"); }
      if (useCredit) CR.refund(1, "chat:" + code);
      if (job && JOBS) JOBS.update(job.id, { status: code === "abort" ? "stopped" : "failed", note: code });
      if (global.CPT_APP && global.CPT_APP.paintCredits) global.CPT_APP.paintCredits();
      finish();
    });
  }

  function stopRun() {
    if (state.ctrl) { try { state.ctrl.abort(); } catch (e) {} }
  }

  /* ── 첨부 ─────────────────────────────────────────────── */
  function paintTray() {
    var tray = $("chatTray");
    if (!tray) return;
    if (!state.atts.length) { tray.hidden = true; tray.innerHTML = ""; return; }
    tray.hidden = false;
    tray.innerHTML = state.atts.map(function (a, i) {
      var inner = (a.kind === "image" || a.kind === "video")
        ? (a.thumb ? '<img src="' + a.thumb + '" alt="">' : '<span class="tray-ph">' + (a.kind === "image" ? "🖼" : "🎬") + "</span>")
        : '<span class="tray-ph">' + (a.kind === "pdf" ? "📕" : "📄") + "</span>";
      return '<span class="tray-item">' + inner +
        "<em>" + CORE.esc(a.name.length > 18 ? a.name.slice(0, 16) + "…" : a.name) + "</em>" +
        '<button type="button" class="tray-x" data-remove="' + i + '" aria-label="remove">✕</button></span>';
    }).join("");
    Array.prototype.forEach.call(tray.querySelectorAll("[data-remove]"), function (b) {
      b.addEventListener("click", function () {
        state.atts.splice(Number(b.getAttribute("data-remove")), 1);
        paintTray();
      });
    });
  }

  function addFiles(files, expect) {
    if (!files || !files.length) return;
    var room = CORE.MAX_FILES - state.atts.length;
    if (room <= 0) { CORE.toast(t("chatAttachMax", { n: CORE.MAX_FILES }), "warn"); return; }
    var list = Array.prototype.slice.call(files).slice(0, room).filter(function (f) {
      var lim = /^video\//.test(f.type || "") ? CORE.MAX_VIDEO_MB : CORE.MAX_IMAGE_MB;
      if (f.size > lim * 1024 * 1024) { CORE.toast(t("chatAttachBig", { n: lim }), "warn"); return false; }
      return true;
    });
    if (!list.length) return;
    CORE.addFiles(list, expect).then(function (arr) {
      arr.forEach(function (a) { if (a) state.atts.push(a); });
      paintTray();
      var okMedia = arr.filter(function (a) { return a.media; }).length;
      if (okMedia) CORE.toast(t("wAttachReady", { n: okMedia }), "ok");
      var bad = arr.filter(function (a) { return !a.media && a.kind !== "text"; })[0];
      if (bad) CORE.toast(t("wAttachMetaOnly"), "info");
    });
  }

  /* ── 읽어주기 토글 ─────────────────────────────────────── */
  function bindTts() {
    var b = $("ttsToggle");
    if (!b) return;
    b.addEventListener("click", function () {
      if (!CORE.tts.supported) { CORE.toast(t("wTtsNoSupport"), "warn"); return; }
      CORE.tts.on = !CORE.tts.on;
      if (!CORE.tts.on) CORE.stopSpeak();
      else {
        var last = state.msgs.slice().reverse().filter(function (m) { return m.role === "ai" && m.text && !m.thinking; })[0];
        if (last) CORE.speak(last.text, last.id);
      }
      CORE.paintTts();
    });
  }

  /* ── 초기화 ───────────────────────────────────────────── */
  function bind() {
    var form = $("chatForm");
    if (form) form.addEventListener("submit", function (e) { e.preventDefault(); send(); });

    var ta = $("chatInput");
    if (ta) {
      ta.addEventListener("input", autoGrow);
      ta.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); }
      });
      ta.addEventListener("paste", function (e) {
        var files = (e.clipboardData && e.clipboardData.files) || [];
        if (files.length) { e.preventDefault(); addFiles(files, ""); }
      });
    }

    var plus = $("chatPlus"), menu = $("chatAttachMenu");
    if (plus && menu) {
      plus.addEventListener("click", function (e) {
        e.stopPropagation();
        menu.hidden = !menu.hidden;
        plus.setAttribute("aria-expanded", menu.hidden ? "false" : "true");
      });
      document.addEventListener("click", function (e) {
        if (menu.hidden) return;
        if (menu.contains(e.target) || e.target === plus) return;
        menu.hidden = true;
        plus.setAttribute("aria-expanded", "false");
      });
      Array.prototype.forEach.call(menu.querySelectorAll("[data-attach]"), function (b) {
        b.addEventListener("click", function () {
          var kind = b.getAttribute("data-attach");
          var input = $(kind === "image" ? "fileImage" : kind === "file" ? "fileDoc" : "fileVideo");
          menu.hidden = true;
          plus.setAttribute("aria-expanded", "false");
          if (input) input.click();
        });
      });
    }
    [["fileImage", "image"], ["fileDoc", "file"], ["fileVideo", "video"]].forEach(function (p) {
      var el = $(p[0]);
      if (!el) return;
      el.addEventListener("change", function () { addFiles(el.files, p[1]); el.value = ""; });
    });

    var panel = $("panelFree"), drop = $("chatDrop");
    if (panel && drop) {
      ["dragenter", "dragover"].forEach(function (ev) {
        panel.addEventListener(ev, function (e) { e.preventDefault(); drop.hidden = false; });
      });
      ["dragleave", "dragend"].forEach(function (ev) {
        panel.addEventListener(ev, function (e) { if (e.target === panel || e.target === drop) drop.hidden = true; });
      });
      panel.addEventListener("drop", function (e) {
        e.preventDefault();
        drop.hidden = true;
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) addFiles(e.dataTransfer.files, "");
      });
    }

    var nb = $("freeNew");
    if (nb) nb.addEventListener("click", function () {
      if (!state.msgs.length) return;
      if (!global.confirm(t("chatClearConfirm"))) return;
      state.msgs = [];
      state.atts = [];
      paintTray();
      saveMsgs();
      paint();
    });

    bindTts();
    CORE.setupSelectionBar();
    document.addEventListener("cpt:lang", function () { paintHead(); paint(); });
    global.addEventListener("cpt:signup", paintHead);
    global.addEventListener("cpt:admin", paintHead);
    global.addEventListener("cpt:unlocked", paintHead);
    global.addEventListener("online", function () { API.warm(); });
  }

  function init() {
    if (!$("panelFree")) return;
    loadMsgs();
    bind();
    paintHead();
    paint();
    CORE.paintTts();
    autoGrow();
    setInterval(paintHead, 60000);
  }

  global.CPT_FREE = {
    send: send,
    runNow: function (text) { runOne(String(text || ""), []); },
    messages: function () { return state.msgs; },
    attachments: function () { return state.atts; },
    addFiles: addFiles,
    fill: fillInput,
    paint: paint
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(window);
