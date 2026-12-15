/* Dawn AI — 3창 공용 엔진 (2026-12-15)
 *
 *  일반 AI창(js/win-free.js) · AI 에이전트창(js/win-agent.js) · 커맨드센터(js/win-cmd.js)가 함께 쓴다.
 *
 *  담당
 *   ① 첨부 진짜 읽기 — 사진(픽셀) · 동영상(영상 파일 또는 핵심 프레임) · PDF · 문서/코드를
 *      donjul-api 게이트웨이로 그대로 보낸다. AI 가 내용을 실제로 보고 답한다(멀티모달).
 *   ② 말풍선 · 복사/부분선택/공유 · 파일(.md .txt .html .csv .json .pdf) 저장 · 그림 생성.
 *   ③ 읽어주기(TTS) · 에이전트 크레딧(1회 = 1/30).
 *
 *  원칙: 첨부 원본은 사용자가 쓰는 요청에만 쓰고 서버에 저장하지 않는다.
 *        첨부를 읽지 못했으면 '읽었다'고 답하지 않는다(정직).
 */
(function (global) {
  "use strict";

  var C = global.CPT_CONFIG || {};
  var I = global.CPT_I18N;
  var MD = global.CPT_MD;
  var API = global.CPT_API;
  var CR = global.CPT_CREDITS;

  function t(k, v) { return I && I.t ? I.t(k, v) : k; }
  function $(id) { return document.getElementById(id); }
  function esc(s) { return MD ? MD.esc(s) : String(s == null ? "" : s); }
  function uid(p) { return (p || "m") + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }

  var toastTimer = null;
  function toast(msg, kind) {
    var el = $("toast");
    if (!el) return;
    el.textContent = msg || "";
    el.className = "toast show" + (kind ? " " + kind : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.className = "toast"; }, 4200);
  }

  function adminOn() { return !!(global.CPT_ADMIN && global.CPT_ADMIN.active()); }

  /* ══ 첨부 ═════════════════════════════════════════════════════════════ */
  var MAX_FILES = 6;
  var MAX_IMAGE_MB = 30;
  var MAX_VIDEO_MB = 80;
  var MAX_TEXT_CHARS = 14000;
  var IMG_SEND_PX = 1024;         // AI 로 보내는 사진 긴 변(픽셀) — 무료 등급 한도 안에서 화질 유지
  var FRAME_SEND_PX = 768;
  var VIDEO_INLINE_MB = 5;        // 동영상 파일을 그대로 보내는 상한(Gemini 가 음성·장면을 직접 본다)
  var PDF_INLINE_MB = 5;

  function kb(n) {
    if (!n) return "0B";
    if (n < 1024) return n + "B";
    if (n < 1048576) return (n / 1024).toFixed(1) + "KB";
    return (n / 1048576).toFixed(1) + "MB";
  }

  function readDataUrl(file) {
    return new Promise(function (res) {
      var fr = new FileReader();
      fr.onload = function () { res(String(fr.result || "")); };
      fr.onerror = function () { res(""); };
      fr.readAsDataURL(file);
    });
  }

  function splitDataUrl(url) {
    var m = /^data:([^;,]+);base64,(.*)$/s.exec(String(url || ""));
    if (!m) return null;
    return { mime: m[1], b64: m[2] };
  }

  function drawToJpeg(img, maxPx, quality) {
    try {
      var w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
      var r = Math.min(1, maxPx / Math.max(w, h));
      var c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(w * r));
      c.height = Math.max(1, Math.round(h * r));
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      return { url: c.toDataURL("image/jpeg", quality || 0.86), w: c.width, h: c.height };
    } catch (e) { return null; }
  }

  function readImage(file) {
    return new Promise(function (resolve) {
      var url = URL.createObjectURL(file);
      var img = new Image();
      img.onload = function () {
        var big = drawToJpeg(img, IMG_SEND_PX, 0.86);
        var small = drawToJpeg(img, 320, 0.72);
        URL.revokeObjectURL(url);
        if (!big) {
          return resolve({ kind: "image", name: file.name, size: file.size, type: file.type, undecodable: true, media: null });
        }
        resolve({
          kind: "image", name: file.name, size: file.size, type: file.type,
          w: img.naturalWidth, h: img.naturalHeight,
          thumb: small ? small.url : big.url,
          media: { mime: "image/jpeg", b64: big.url.split(",")[1], w: big.w, h: big.h },
          note: "image"
        });
      };
      img.onerror = function () {
        URL.revokeObjectURL(url);
        resolve({ kind: "image", name: file.name, size: file.size, type: file.type, undecodable: true, media: null });
      };
      img.src = url;
    });
  }

  function grabFrame(video, atSec, maxPx) {
    return new Promise(function (res) {
      var done = false;
      function finish(v) { if (!done) { done = true; res(v); } }
      try {
        var w = video.videoWidth || 16, h = video.videoHeight || 9;
        var r = Math.min(1, maxPx / Math.max(w, h));
        var c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(w * r));
        c.height = Math.max(1, Math.round(h * r));
        c.getContext("2d").drawImage(video, 0, 0, c.width, c.height);
        finish(c.toDataURL("image/jpeg", 0.82).split(",")[1]);
      } catch (e) { finish(""); }
      setTimeout(function () { finish(""); }, 2600);
      try { video.currentTime = atSec; } catch (e) {}
    });
  }

  function readVideo(file) {
    return new Promise(function (resolve) {
      var url = URL.createObjectURL(file);
      var v = document.createElement("video");
      v.preload = "auto"; v.muted = true; v.playsInline = true;
      var settled = false;
      function finish(extra) {
        if (settled) return;
        settled = true;
        URL.revokeObjectURL(url);
        resolve(Object.assign({
          kind: "video", name: file.name, size: file.size, type: file.type,
          dur: v.duration || 0, w: v.videoWidth || 0, h: v.videoHeight || 0,
          frames: [], thumb: "", media: null
        }, extra || {}));
      }
      v.onloadeddata = function () {
        (async function () {
          var frames = [];
          var d = v.duration || 0;
          var stops = d > 0 ? [0.02, 0.3, 0.6, 0.88].map(function (p) { return Math.max(0.02, d * p); }) : [0.02];
          for (var i = 0; i < stops.length; i++) {
            var b64 = await grabFrame(v, stops[i], FRAME_SEND_PX);
            if (b64) frames.push({ b64: b64, at: stops[i] });
            await new Promise(function (r) { setTimeout(r, 120); });
          }
          var thumb = frames[0] ? "data:image/jpeg;base64," + frames[0].b64 : "";
          /* 작은 동영상은 파일 자체를 보낸다 — Gemini 가 장면과 음성(말소리)을 함께 이해한다 */
          if (file.size <= VIDEO_INLINE_MB * 1024 * 1024 && /^video\//.test(file.type || "")) {
            var du = await readDataUrl(file);
            var sp = splitDataUrl(du);
            finish({
              thumb: thumb, frames: frames,
              media: sp ? { mime: sp.mime, b64: sp.b64, video: true } : null,
              note: "video-inline"
            });
            return;
          }
          finish({
            thumb: thumb, frames: frames,
            media: frames.length ? { mime: "image/jpeg", b64: frames[0].b64, frames: frames } : null,
            note: frames.length ? "video-frames" : "video-meta"
          });
        })();
      };
      v.onerror = function () { finish({ undecodable: true }); };
      setTimeout(function () { if (!settled) finish({ undecodable: true }); }, 9000);
      v.src = url;
    });
  }

  function readPdf(file) {
    if (file.size > PDF_INLINE_MB * 1024 * 1024) {
      return Promise.resolve({ kind: "pdf", name: file.name, size: file.size, type: file.type, media: null, note: "pdf-too-big" });
    }
    return readDataUrl(file).then(function (du) {
      var sp = splitDataUrl(du);
      return {
        kind: "pdf", name: file.name, size: file.size, type: file.type,
        thumb: "", media: sp ? { mime: "application/pdf", b64: sp.b64 } : null,
        note: sp ? "pdf-inline" : "pdf-fail"
      };
    });
  }

  function readTextFile(file) {
    return new Promise(function (resolve) {
      var fr = new FileReader();
      fr.onload = function () {
        var txt = String(fr.result || "");
        var binary = txt.indexOf("\u0000") >= 0;
        if (binary) return resolve({ kind: "other", name: file.name, size: file.size, type: file.type, binary: true });
        resolve({
          kind: "text", name: file.name, size: file.size, type: file.type,
          text: txt.slice(0, MAX_TEXT_CHARS), truncated: txt.length > MAX_TEXT_CHARS, chars: txt.length
        });
      };
      fr.onerror = function () { resolve({ kind: "other", name: file.name, size: file.size, type: file.type }); };
      fr.readAsText(file.slice(0, Math.min(file.size, MAX_TEXT_CHARS * 4)));
    });
  }

  var TEXT_EXT = /\.(txt|md|markdown|csv|tsv|json|jsonl|log|html?|css|js|mjs|cjs|ts|tsx|jsx|py|rb|java|kt|go|rs|c|h|cpp|cs|php|sh|bash|zsh|sql|ya?ml|toml|ini|cfg|env|xml|svg|srt|vtt|rtf)$/i;

  function readAny(file, expect) {
    var type = String(file.type || "");
    if (expect === "image" || /^image\//i.test(type)) return readImage(file);
    if (expect === "video" || /^video\//i.test(type)) return readVideo(file);
    if (/^application\/pdf$/i.test(type) || /\.pdf$/i.test(file.name)) return readPdf(file);
    if (/^text\//i.test(type) || TEXT_EXT.test(file.name)) return readTextFile(file);
    return Promise.resolve({ kind: "other", name: file.name, size: file.size, type: file.type });
  }

  /* 첨부 설명(사람이 읽는 부분) — AI 가 '무엇을 받았는지' 정확히 알게 한다 */
  function attachSummary(atts) {
    if (!atts || !atts.length) return "";
    var out = [t("wAttachHead")];
    atts.forEach(function (a, i) {
      var n = "[" + (i + 1) + "] " + a.kind + ' · "' + a.name + '" · ' + kb(a.size);
      if (a.kind === "image") {
        n += (a.w ? " · " + a.w + "x" + a.h : "");
        n += a.media ? " · " + t("wAttachImgRead") : " · " + t("wAttachImgNoRead");
      } else if (a.kind === "video") {
        n += (a.dur ? " · " + a.dur.toFixed(1) + "s" : "") + (a.w ? " · " + a.w + "x" + a.h : "");
        if (a.note === "video-inline") n += " · " + t("wAttachVidFull");
        else if (a.frames && a.frames.length) n += " · " + t("wAttachVidFrames", { n: a.frames.length });
        else n += " · " + t("wAttachVidNoRead");
      } else if (a.kind === "pdf") {
        n += a.media ? " · " + t("wAttachPdfRead") : " · " + t("wAttachPdfNoRead");
      } else if (a.kind === "text") {
        n += " · " + (a.truncated ? t("wAttachTextCut", { n: a.chars }) : t("wAttachTextFull", { n: a.chars }));
      } else {
        n += " · " + t("wAttachMetaOnly");
      }
      out.push(n);
    });
    var texts = atts.filter(function (a) { return a.kind === "text" && a.text; });
    texts.forEach(function (a) {
      out.push("");
      out.push('<<< file: "' + a.name + '" >>>');
      out.push(a.text);
      out.push("<<< end >>>");
    });
    return out.join("\n");
  }

  /* OpenAI 형식 content 배열(텍스트 + 사진/PDF/동영상) 만들기 */
  function contentFor(text, atts) {
    var parts = [];
    var head = attachSummary(atts);
    var body = (head ? head + "\n\n" : "") + t("wUserInstruction") + "\n" + String(text || "");
    parts.push({ type: "text", text: body });
    (atts || []).forEach(function (a) {
      if (!a.media) return;
      if (a.kind === "image") {
        parts.push({ type: "image_url", image_url: { url: "data:" + a.media.mime + ";base64," + a.media.b64 } });
      } else if (a.kind === "pdf") {
        parts.push({ type: "file", file: { filename: a.name, mime_type: a.media.mime, data_base64: a.media.b64 } });
      } else if (a.kind === "video") {
        if (a.note === "video-inline" && a.media) {
          parts.push({ type: "file", file: { filename: a.name, mime_type: a.media.mime, data_base64: a.media.b64 } });
        } else if (a.media && a.media.frames) {
          a.media.frames.slice(0, 4).forEach(function (f, i) {
            parts.push({ type: "image_url", image_url: { url: "data:image/jpeg;base64," + f.b64 } });
          });
        }
      }
    });
    return parts;
  }

  function hasMedia(atts) {
    return (atts || []).some(function (a) { return !!a.media; });
  }

  function addFiles(list, expect) {
    var files = Array.prototype.slice.call(list || []);
    return Promise.all(files.map(function (f) { return readAny(f, expect); })).then(function (arr) {
      return arr.filter(Boolean);
    });
  }

  /* ══ 읽어주기(TTS) ════════════════════════════════════════════════════ */
  var TTS = {
    on: false,
    speakingId: "",
    lastSpoken: "",
    supported: (typeof global.speechSynthesis !== "undefined" && typeof global.SpeechSynthesisUtterance !== "undefined")
  };
  var LANG_TAG = { ko: "ko-KR", en: "en-US", ja: "ja-JP", zh: "zh-CN", es: "es-ES", fr: "fr-FR", de: "de-DE" };

  function plainText(md) {
    return String(md || "")
      .replace(/```[\s\S]*?```/g, " ")
      .replace(/`([^`]*)`/g, "$1")
      .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
      .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
      .replace(/^[>\s]*[-*+]\s+/gm, "")
      .replace(/^#{1,6}\s+/gm, "")
      .replace(/[*_~|]/g, "")
      .replace(/\n{2,}/g, "\n")
      .trim();
  }

  function speak(text, id) {
    if (!TTS.supported) { toast(t("wTtsNoSupport"), "warn"); return false; }
    stopSpeak();
    var body = plainText(text).slice(0, 6000);
    if (!body) return false;
    try {
      var u = new global.SpeechSynthesisUtterance(body);
      u.lang = LANG_TAG[(I && I.lang) || "ko"] || "ko-KR";
      u.rate = 1.02; u.pitch = 1;
      var voices = global.speechSynthesis.getVoices ? global.speechSynthesis.getVoices() : [];
      var v = voices.filter(function (x) { return (x.lang || "").toLowerCase().indexOf(u.lang.slice(0, 2).toLowerCase()) === 0; })[0];
      if (v) u.voice = v;
      u.onend = function () { TTS.speakingId = ""; paintTts(); };
      u.onerror = function () { TTS.speakingId = ""; paintTts(); };
      TTS.speakingId = id || "";
      TTS.lastSpoken = body.slice(0, 400);
      global.speechSynthesis.speak(u);
      paintTts();
      return true;
    } catch (e) { return false; }
  }

  function stopSpeak() {
    try { if (TTS.supported) global.speechSynthesis.cancel(); } catch (e) {}
    TTS.speakingId = "";
    paintTts();
  }

  function paintTts() {
    var b = $("ttsToggle");
    if (!b) return;
    b.setAttribute("aria-pressed", TTS.on ? "true" : "false");
    b.classList.toggle("speaking", !!TTS.speakingId);
    var lab = b.querySelector(".tts-label") || b.querySelectorAll("span")[1];
    if (lab) lab.textContent = TTS.on ? t("wSpeakOn") : t("wSpeakOff");
  }

  /* ══ 그림 생성(Pollinations FLUX · 0원) ═══════════════════════════════ */
  var IMG_VERB = /(그려|그림|이미지|일러스트|로고|포스터|배너|썸네일|아이콘|사진.*(만들|생성)|draw|paint|image|illustration|logo|poster|banner|thumbnail|icon|render)/i;
  var IMG_MAKE = /(만들|생성|그려|그려줘|뽑아|제작|draw|make|create|generate|render|design)/i;

  function wantsImage(text) {
    var s = String(text || "");
    if (!IMG_VERB.test(s) || !IMG_MAKE.test(s)) return false;
    if (/이미지\s*(가|를)?\s*(뭐|무엇|어떻게)/.test(s)) return false;
    return true;
  }

  function imageSize(text) {
    var s = String(text || "");
    if (/(세로|포스터|인물|스토리|릴스|틱톡|쇼츠|portrait|vertical|poster)/i.test(s)) return { w: 1024, h: 1536 };
    if (/(가로|배너|와이드|유튜브|썸네일|landscape|wide|banner|youtube|thumbnail)/i.test(s)) return { w: 1536, h: 1024 };
    return { w: 1024, h: 1024 };
  }

  function imageEndpoint() {
    var base = String((C.api && C.api.url) || "").replace(/\/api\/v1\/.*$/, "");
    return base ? base + "/api/image/generate" : "";
  }

  var PROMPT_SYS = [
    "You are a world-class prompt engineer for the FLUX text-to-image model.",
    "Rewrite the user's request as ONE English prompt of at most 70 words.",
    "Include: main subject, important details, style, lighting, camera/lens, color mood, and quality tags (ultra detailed, high resolution).",
    "Return only the prompt text. No quotes, no explanation, no line breaks."
  ].join(" ");

  function toEnglishPrompt(text) {
    return API.chat({
      mode: "fast",
      maxTokens: 220,
      temperature: 0.4,
      timeoutMs: 22000,
      messages: [
        { role: "system", content: PROMPT_SYS },
        { role: "user", content: String(text || "").slice(0, 1200) }
      ]
    }).then(function (r) {
      var s = String(r.text || "").replace(/^["'`\s]+|["'`\s]+$/g, "").split("\n")[0];
      return s.length > 6 ? s : "";
    }).catch(function () { return ""; });
  }

  function generateImage(text) {
    var size = imageSize(text);
    var url = imageEndpoint();
    if (!url) return Promise.reject(new Error("nourl"));
    return toEnglishPrompt(text).then(function (en) {
      var prompt = en || (String(text || "").replace(/[^\w\s가-힣.,'-]/g, " ") + ", ultra detailed, professional lighting, high resolution");
      var t0 = Date.now();
      /* 무료 엔진은 45초에 1장이라 402/503 이 온다 — 서버가 알려 준 대기시간만큼 기다렸다가 한 번 더 시도한다 */
      function attempt(n) {
        return fetch(url, {
          method: "POST",
          cache: "no-store",
          headers: { "Content-Type": "application/json", "X-Proxy-Token": (C.api && C.api.token) || "" },
          body: JSON.stringify({ prompt: prompt, width: size.w, height: size.h, steps: 4, format: "json" })
        }).then(function (res) {
          return res.json().catch(function () { return {}; }).then(function (j) {
            if (!res.ok || !j || !j.ok || !j.b64) {
              if (n < 1 && (j && j.code) === "free_limit") {
                /* 서버 공유 IP 한도면 기다리지 않고 사용자 회선 폴백으로 넘긴다 */
                var limit = new Error("img"); limit.code = "free_limit"; limit.retryAfter = 45;
                throw limit;
              }
              if (n < 1) {
                var wait = Math.max(8, Math.min(50, Number(j && j.retry_after) || 20));
                toast(t("wImgWait", { s: wait }), "info");
                return new Promise(function (r) { setTimeout(r, wait * 1000); }).then(function () { return attempt(n + 1); });
              }
              var e = new Error("img");
              e.code = (j && j.code) || "img";
              e.retryAfter = Number(j && j.retry_after) || 45;
              e.prompt = prompt;
              e.size = size;
              throw e;
            }
            var head = String(j.b64).slice(0, 8);
            var mime = head.charAt(0) === "/" ? "image/jpeg" : (head.slice(0, 4) === "UklGR" ? "image/webp" : "image/png");
            return {
              dataUrl: "data:" + mime + ";base64," + j.b64,
              prompt: prompt,
              english: !!en,
              engine: j.model || j.engine || "flux",
              w: size.w, h: size.h,
              ms: Date.now() - t0
            };
          });
        });
      }
      return attempt(0);
    }).catch(function (err) {
      /* 서버(공유 IP)가 45초 한도에 걸렸으면, 사용자 회선에서 직접 한 장 받아 본다(같은 FLUX). */
      if (!err || (err.code !== "free_limit" && err.code !== "img")) throw err;
      var p = err.prompt || String(text || "");
      var sz = err.size || imageSize(text);
      var direct = "https://image.pollinations.ai/prompt/" + encodeURIComponent(p.slice(0, 480)) +
        "?width=" + sz.w + "&height=" + sz.h + "&nologo=true&model=flux&seed=" + Math.floor(Math.random() * 1000000);
      return new Promise(function (resolve, reject) {
        var im = new Image();
        var to = setTimeout(function () { reject(err); }, 75000);
        im.onload = function () {
          clearTimeout(to);
          resolve({ dataUrl: direct, remote: true, prompt: p, english: true, engine: "FLUX", w: sz.w, h: sz.h, ms: Date.now() - t0 });
        };
        im.onerror = function () { clearTimeout(to); reject(err); };
        im.src = direct;
      });
    });
  }

  /* ══ 복사 · 선택 · 공유 ═══════════════════════════════════════════════ */
  function copyText(text) {
    var s = String(text || "");
    if (!s) return Promise.resolve(false);
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(s).then(function () { toast(t("copied"), "ok"); return true; })
        .catch(function () { return fallbackCopy(s); });
    }
    return Promise.resolve(fallbackCopy(s));
  }

  function fallbackCopy(text) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed"; ta.style.top = "-1000px";
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand("copy");
      ta.remove();
      toast(ok ? t("copied") : t("copiedFallback"), ok ? "ok" : "warn");
      return ok;
    } catch (e) { toast(t("copiedFallback"), "warn"); return false; }
  }

  function selectionText() {
    try { return String(global.getSelection ? global.getSelection().toString() : ""); } catch (e) { return ""; }
  }

  function copySelection() {
    var s = selectionText();
    if (!s.trim()) { toast(t("wSelectFirst"), "warn"); return; }
    copyText(s);
  }

  function selectNodeText(node) {
    if (!node) return false;
    try {
      var range = document.createRange();
      range.selectNodeContents(node);
      var sel = global.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      return true;
    } catch (e) { return false; }
  }

  /* 드래그 선택 → 바로 복사 버튼(부분복사 도우미) */
  var selBar = null;
  function hideSelBar() { if (selBar) selBar.hidden = true; }
  function setupSelectionBar() {
    if (selBar) return;
    selBar = document.createElement("div");
    selBar.className = "sel-bar";
    selBar.hidden = true;
    selBar.innerHTML = '<span class="sel-n"></span><button type="button">' + esc(t("wCopySel")) + "</button>";
    document.body.appendChild(selBar);
    selBar.querySelector("button").addEventListener("click", function () { copySelection(); hideSelBar(); });
    function maybeShow() {
      var s = selectionText();
      if (!s.trim()) { hideSelBar(); return; }
      var sel = global.getSelection();
      if (!sel.rangeCount) { hideSelBar(); return; }
      var rect = sel.getRangeAt(0).getBoundingClientRect();
      if (!rect || (!rect.width && !rect.height)) { hideSelBar(); return; }
      var n = selBar.querySelector(".sel-n");
      if (n) n.textContent = s.trim().length + t("wCharsUnit");
      selBar.hidden = false;
      var top = Math.max(8, rect.top - 48);
      var left = Math.min(global.innerWidth - 150, Math.max(8, rect.left + rect.width / 2 - 60));
      selBar.style.top = top + "px";
      selBar.style.left = left + "px";
    }
    document.addEventListener("mouseup", function (e) {
      if (selBar && selBar.contains(e.target)) return;
      setTimeout(maybeShow, 10);
    });
    document.addEventListener("touchend", function (e) {
      if (selBar && selBar.contains(e.target)) return;
      setTimeout(maybeShow, 60);
    });
    document.addEventListener("keyup", function (e) {
      if (e.key === "Escape") { hideSelBar(); return; }
      if (e.shiftKey || e.key === "a" || e.key === "Home" || e.key === "End") setTimeout(maybeShow, 10);
    });
    document.addEventListener("mousedown", function (e) {
      if (selBar && selBar.contains(e.target)) return;
      hideSelBar();
    });
    /* 말풍선 안에서 Ctrl/Cmd+A → 그 말풍선 전체 선택(브라우저 기본은 문서 전체라서) */
    document.addEventListener("keydown", function (e) {
      if (!(e.key === "a" || e.key === "A") || !(e.ctrlKey || e.metaKey)) return;
      var el = document.activeElement;
      if (el && (el.tagName === "TEXTAREA" || el.tagName === "INPUT")) return;   // 입력창은 기본 동작
      var b = e.target && e.target.closest ? e.target.closest(".bubble") : null;
      if (!b) return;
      e.preventDefault();
      selectNodeText(b);
    });
  }

  function sharePayload(text) {
    var s = String(text || "");
    if (navigator.share) {
      return navigator.share({ text: s.slice(0, 6000), title: (C.brand && C.brand.name) || "Dawn AI" })
        .then(function () { return "shared"; })
        .catch(function () { return "cancel"; });
    }
    return copyText(s).then(function (ok) { return ok ? "copied" : "fail"; });
  }

  /* ══ 파일 저장 ════════════════════════════════════════════════════════ */
  function stamp() {
    var d = new Date(), p = function (n) { return ("0" + n).slice(-2); };
    return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + "-" + p(d.getHours()) + p(d.getMinutes());
  }

  function slug(s, n) {
    return String(s || "").replace(/[\\/:*?"<>|\r\n\t]+/g, "-").replace(/\s+/g, " ").trim().slice(0, n || 40) || "captain-ai";
  }

  function downloadBlob(blob, name) {
    var a = document.createElement("a");
    var u = URL.createObjectURL(blob);
    a.href = u; a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(u); a.remove(); }, 1200);
  }

  function mdTableToCsv(md) {
    var lines = String(md || "").split("\n");
    var start = -1;
    for (var i = 0; i < lines.length; i++) {
      if (/^\s*\|.+\|\s*$/.test(lines[i]) && i + 1 < lines.length && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1])) { start = i; break; }
    }
    if (start < 0) return "";
    var rows = [];
    for (var j = start; j < lines.length; j++) {
      if (!/^\s*\|.*\|\s*$/.test(lines[j])) break;
      if (j === start + 1) continue;             // 구분선
      var cells = lines[j].trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(function (c) {
        return c.trim().replace(/\*\*|`/g, "");
      });
      rows.push(cells);
    }
    if (!rows.length) return "";
    return rows.map(function (r) {
      return r.map(function (c) {
        return /[",\n]/.test(c) ? '"' + c.replace(/"/g, '""') + '"' : c;
      }).join(",");
    }).join("\n");
  }

  function fenced(text, lang) {
    var re = new RegExp("```" + lang + "[ \\t]*\\r?\\n([\\s\\S]*?)```", "i");
    var m = re.exec(String(text || ""));
    return m ? m[1] : "";
  }

  function htmlDoc(text, title) {
    var body = MD ? MD.render(text) : "<pre>" + esc(text) + "</pre>";
    return '<!doctype html><html lang="' + ((I && I.lang) || "ko") + '"><head><meta charset="utf-8">' +
      '<meta name="viewport" content="width=device-width,initial-scale=1"><title>' + esc(title || "Dawn AI") + "</title>" +
      "<style>body{font-family:-apple-system,'Noto Sans KR','Malgun Gothic',sans-serif;color:#16202f;line-height:1.75;max-width:820px;margin:0 auto;padding:28px 18px}" +
      "h1{font-size:26px}h2{font-size:20px;border-bottom:1px solid #e6ebf3;padding-bottom:4px}code{background:#f2f5fa;padding:1px 5px;border-radius:4px}" +
      "pre{background:#f6f8fb;border:1px solid #e3e8f0;border-radius:8px;padding:12px;overflow:auto}" +
      "table{border-collapse:collapse;width:100%}th,td{border:1px solid #cfd7e3;padding:6px 9px;text-align:left}" +
      "th{background:#eef2f8}blockquote{border-left:3px solid #b0853c;margin:0;padding-left:12px;color:#4a5568}</style></head><body>" +
      body + "<hr><p style=\"font-size:11px;color:#8a94a6\">Dawn AI · MoneyArchiveLab · " + new Date().toLocaleDateString() + "</p></body></html>";
  }

  function makeFile(text, ext, titleHint) {
    var s = String(text || "");
    var title = (global.CPT_DELIVER && global.CPT_DELIVER.docTitle(s)) || titleHint || "captain-ai";
    var name = slug(title, 46) + "-" + stamp() + "." + ext;
    if (ext === "md") return { name: name, mime: "text/markdown;charset=utf-8", content: s };
    if (ext === "txt") return { name: name, mime: "text/plain;charset=utf-8", content: plainText(s) || s };
    if (ext === "html") {
      var code = fenced(s, "html");
      var html = code ? (global.CPT_DELIVER ? global.CPT_DELIVER.polishHtml(code) : htmlDoc(code, title)) : htmlDoc(s, title);
      return { name: name, mime: "text/html;charset=utf-8", content: html };
    }
    if (ext === "csv") {
      var csv = fenced(s, "csv") || mdTableToCsv(s);
      if (!csv) {
        csv = "내용\n" + s.split("\n").map(function (l) { return /[",]/.test(l) ? '"' + l.replace(/"/g, '""') + '"' : l; }).join("\n");
      }
      return { name: name, mime: "text/csv;charset=utf-8", content: csv };
    }
    if (ext === "json") {
      var raw = fenced(s, "json").trim();
      var out = null;
      if (raw) { try { out = JSON.stringify(JSON.parse(raw), null, 2); } catch (e) {} }
      if (!out) { try { out = JSON.stringify(JSON.parse(s.trim()), null, 2); } catch (e) {} }
      if (!out) out = JSON.stringify({ title: title, created: new Date().toISOString(), content: s }, null, 2);
      return { name: name, mime: "application/json;charset=utf-8", content: out };
    }
    return { name: name, mime: "text/plain;charset=utf-8", content: s };
  }

  function saveFile(text, ext) {
    if (ext === "pdf") {
      if (global.CPT_DELIVER) { global.CPT_DELIVER.pdf(String(text || ""), {}); return; }
      toast(t("toastPrint"), "info");
      return;
    }
    var f = makeFile(text, ext);
    downloadBlob(new Blob([f.content], { type: f.mime }), f.name);
    toast(t("toastSaved") + " · " + f.name, "ok");
  }

  /* ══ 말풍선 렌더 ══════════════════════════════════════════════════════ */
  function attChips(atts) {
    if (!atts || !atts.length) return "";
    return '<div class="bubble-atts">' + atts.map(function (a) {
      if (a.kind === "image" || a.kind === "video") {
        return '<figure class="att att-img">' + (a.thumb ? '<img src="' + a.thumb + '" alt="">' : "") +
          "<figcaption>" + esc(a.name) + " · " + kb(a.size) + "</figcaption></figure>";
      }
      return '<span class="att att-file">📄 ' + esc(a.name) + " · " + kb(a.size) + "</span>";
    }).join("") + "</div>";
  }

  function actsHtml(m, opts) {
    if (m.role !== "ai" || m.thinking) return "";
    if (m.error && !m.text) return "";
    var b = [];
    if (m.text || m.doc) {
      if (TTS.supported) {
        b.push('<button type="button" data-act="speak">🔊 ' + esc(t("wSpeakPlay")) + "</button>");
      }
      b.push('<button type="button" data-act="copy">⧉ ' + esc(t("wCopyAll")) + "</button>");
      b.push('<button type="button" data-act="select">✂ ' + esc(t("wCopySel")) + "</button>");
      b.push('<button type="button" data-act="share">↗ ' + esc(t("wShare")) + "</button>");
      b.push('<span class="file-sep">' + esc(t("wSaveAs")) + "</span>");
      ["md", "txt", "html", "csv", "json", "pdf"].forEach(function (ext) {
        b.push('<button type="button" data-act="file" data-ext="' + ext + '">.' + ext + "</button>");
      });
    }
    return '<div class="bubble-acts">' + b.join("") + "</div>";
  }

  function imageCard(m) {
    if (!m.image) return "";
    var im = m.image;
    return '<figure class="img-card" data-img="' + m.id + '">' +
      '<img src="' + im.dataUrl + '" alt="" loading="lazy">' +
      "<figcaption><b>" + esc(im.engine || "FLUX") + "</b> · " + im.w + "×" + im.h + " · " + esc(im.prompt).slice(0, 110) +
      '<button class="img-btn" type="button" data-imgact="save">' + esc(t("wImgSave")) + "</button>" +
      '<button class="img-btn" type="button" data-imgact="share">' + esc(t("wImgShare")) + "</button>" +
      '<button class="img-btn" type="button" data-imgact="open">' + esc(t("wImgOpen")) + "</button></figcaption></figure>";
  }

  function bubbleHtml(m, opts) {
    opts = opts || {};
    var isUser = m.role === "user";
    var body = "";
    if (m.thinking) {
      body = '<div class="thinking"><i></i><i></i><i></i><span>' + esc(m.stage || t("chatThinking")) + "</span></div>";
    } else {
      if (m.error) body += '<p class="bubble-err">' + esc(m.error) + "</p>";
      if (m.text) body += '<div class="bubble-md">' + (MD ? MD.render(m.text) : esc(m.text)) + "</div>";
      body += imageCard(m);
      if (m.task && global.CPT_BROWSER) body += '<div class="bt-data chat-bt">' + global.CPT_BROWSER.dataHtml(m.task) + "</div>";
      if (m.warn) body += '<p class="bubble-warn">' + esc(m.warn).replace(/\n/g, "<br>") + "</p>";
      if (m.meta) body += '<p class="bubble-meta">' + esc(m.meta) + "</p>";
      if (global.CPT_DELIVER && m.text) body += global.CPT_DELIVER.artifactBar(m);
      if (m.offer) {
        body += '<div class="bubble-offer"><button type="button" data-webrun="' + m.id + '">' + esc(t("chatWebOfferBtn")) +
          "</button><span>" + esc(t("chatWebOffer")) + "</span></div>";
      }
    }
    if (isUser) {
      return '<div class="msg me" data-id="' + m.id + '"><div class="bubble">' +
        (m.text ? '<div class="bubble-text">' + esc(m.text) + "</div>" : "") +
        attChips(m.atts) + "</div></div>";
    }
    return '<div class="msg ai" data-id="' + m.id + '">' +
      '<div class="who"><img src="dawn/icons/mark-256.png" width="20" height="20" alt=""><b>' +
      esc(opts.label || t("chatLabelAi")) + "</b></div>" +
      '<div class="bubble' + (m.error && !m.text ? " bad" : "") + '">' + body + actsHtml(m, opts) + "</div></div>";
  }

  /* 말풍선 안 버튼 동작 연결 */
  function bindBubble(root, getMsg, opts) {
    opts = opts || {};
    Array.prototype.forEach.call(root.querySelectorAll("[data-act]"), function (btn) {
      btn.addEventListener("click", function () {
        var box = btn.closest(".msg");
        var m = box ? getMsg(box.getAttribute("data-id")) : null;
        if (!m) return;
        var act = btn.getAttribute("data-act");
        var out = m.doc || m.text || "";
        if (act === "copy") copyText(out);
        else if (act === "select") {
          var target = box.querySelector(".bubble-md") || box.querySelector(".bubble");
          if (selectNodeText(target)) toast(t("wSelected"), "ok");
        } else if (act === "share") {
          sharePayload(out).then(function (r) {
            if (r === "copied") toast(t("wShareCopied"), "ok");
          });
        } else if (act === "speak") {
          if (TTS.speakingId === m.id) stopSpeak();
          else speak(out, m.id);
        } else if (act === "file") {
          saveFile(out, btn.getAttribute("data-ext"));
        } else if (act === "stop") {
          if (opts.onStop) opts.onStop(m);
        }
      });
    });
    Array.prototype.forEach.call(root.querySelectorAll("[data-imgact]"), function (btn) {
      btn.addEventListener("click", function () {
        var fig = btn.closest("[data-img]");
        if (!fig) return;
        var m = getMsg(fig.getAttribute("data-img"));
        if (!m || !m.image) return;
        var act = btn.getAttribute("data-imgact");
        if (act === "open") {
          try { var w = global.open(); if (w) w.document.write('<img src="' + m.image.dataUrl + '" style="max-width:100%">'); } catch (e) {}
        } else if (act === "save") {
          if (m.image.remote) {
            try { var w = global.open(m.image.dataUrl, "_blank"); if (w) toast(t("wImgSaveHint"), "info"); } catch (e) {}
            return;
          }
          fetch(m.image.dataUrl).then(function (r) { return r.blob(); }).then(function (b) {
            downloadBlob(b, "captain-ai-" + stamp() + ".png");
            toast(t("toastSaved"), "ok");
          }).catch(function () { toast(t("wImgFail"), "warn"); });
        } else if (act === "share") {
          sharePayload(m.image.prompt).then(function (r) { if (r === "copied") toast(t("wShareCopied"), "ok"); });
        }
      });
    });
    Array.prototype.forEach.call(root.querySelectorAll("[data-webrun]"), function (btn) {
      btn.addEventListener("click", function () {
        var m = getMsg(btn.getAttribute("data-webrun"));
        if (!m || !m.offer || !opts.onWebRun) return;
        var o = m.offer;
        m.offer = null;
        opts.onWebRun(o, m);
      });
    });
    if (global.CPT_DELIVER) global.CPT_DELIVER.bindArtifactBar(root, getMsg);
  }

  /* ══ 에이전트 크레딧 — 1회 = 1/30 크레딧 ═══════════════════════════════ */
  var K_AG = "dwn.agent.credit.v1";
  var PER_RUN_UNITS = 1;      // 1 unit = 1/30 credit
  var UNITS_PER_CREDIT = 30;

  function agRead() {
    try {
      var d = JSON.parse(localStorage.getItem(K_AG) || "null");
      if (d && typeof d === "object") return { units: Number(d.units) || 0, runs: Number(d.runs) || 0, spent: Number(d.spent) || 0 };
    } catch (e) {}
    return { units: 0, runs: 0, spent: 0 };
  }
  function agWrite(d) { try { localStorage.setItem(K_AG, JSON.stringify(d)); } catch (e) {} }

  function agentCostUnits() { return PER_RUN_UNITS; }

  function agentUsable() {
    if (adminOn()) return true;
    if (CR.unlimited()) return true;
    return CR.leftRuns() >= 1;
  }

  /* units 를 청구한다 — 30 units 가 모이면 크레딧 1개를 실제로 차감한다(=1/30 수준). */
  function agentCharge(units) {
    var d = agRead();
    d.runs += 1;
    d.units += Math.max(1, Math.floor(units || PER_RUN_UNITS));
    d.spent = Math.round((d.spent + (units || PER_RUN_UNITS) / UNITS_PER_CREDIT) * 1000) / 1000;
    var charged = 0;
    while (d.units >= UNITS_PER_CREDIT) {
      if (CR.unlimited() || adminOn()) { d.units -= UNITS_PER_CREDIT; continue; }
      if (!CR.spend(1)) break;
      d.units -= UNITS_PER_CREDIT;
      charged += 1;
    }
    agWrite(d);
    return { paid: charged, state: d };
  }

  function agentCreditText() {
    return (PER_RUN_UNITS / UNITS_PER_CREDIT).toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
  }

  function agentSpentText() {
    var d = agRead();
    return (d.spent || 0).toFixed(2);
  }

  global.CPT_CORE = {
    t: t, esc: esc, toast: toast, uid: uid, kb: kb,
    readAny: readAny, addFiles: addFiles, attachSummary: attachSummary, contentFor: contentFor, hasMedia: hasMedia,
    MAX_FILES: MAX_FILES, MAX_IMAGE_MB: MAX_IMAGE_MB, MAX_VIDEO_MB: MAX_VIDEO_MB,
    tts: TTS, speak: speak, stopSpeak: stopSpeak, paintTts: paintTts, plainText: plainText,
    wantsImage: wantsImage, generateImage: generateImage, imageSize: imageSize,
    copyText: copyText, copySelection: copySelection, selectNodeText: selectNodeText,
    setupSelectionBar: setupSelectionBar, sharePayload: sharePayload,
    makeFile: makeFile, saveFile: saveFile, downloadBlob: downloadBlob, stamp: stamp, slug: slug,
    bubbleHtml: bubbleHtml, bindBubble: bindBubble, actsHtml: actsHtml,
    agentCharge: agentCharge, agentUsable: agentUsable, agentCostUnits: agentCostUnits,
    agentCreditText: agentCreditText, agentSpentText: agentSpentText, agRead: agRead,
    adminOn: adminOn
  };
})(window);
