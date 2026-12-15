/* 새벽 AI — 산출물 내보내기(진짜 PDF · HTML 파일 · 공유 링크)
 *
 * 2026-12-15 라이브 검증에서 드러난 두 결함을 고친다.
 *   ① 'PDF · 인쇄'가 마크다운 원문 인쇄창만 열던 문제
 *      → 서버(/api/report/pdf)가 한글 폰트·표·제목 서식이 살아 있는 실제 .pdf 파일을 만들어 내려준다.
 *        서버에 못 닿으면(오프라인) 서식 있는 인쇄 화면으로 물러선다(원문 그대로 인쇄는 하지 않는다).
 *   ② 채팅 산출물에 'HTML 파일로 받기·바로 보기·공유 링크'가 없던 문제
 *      → 코드블록에서 실행 가능한 HTML/SVG 를 찾아 파일 저장 · 새 창 미리보기 · 공유 링크를 만든다.
 *        공유 링크는 0원·계정 없이 열리는 주소다(share.html#p=...). 받는 사람도 그대로 열어 쓸 수 있다.
 *
 * 원칙: 비용 0원 · 외부 유료 변환 서비스 없음 · 원문을 서버에 저장하지 않음(요청 처리 후 폐기)
 */
(function (global) {
  "use strict";
  var C = global.CPT_CONFIG || {};
  var MD = global.CPT_MD;
  var I = global.CPT_I18N;

  function t(k, v) { return I ? I.t(k, v) : k; }
  function esc(s) { return MD ? MD.esc(s) : String(s == null ? "" : s); }

  function toast(msg, kind) {
    var el = document.getElementById("toast");
    if (!el) return;
    el.textContent = msg || "";
    el.className = "toast show" + (kind ? " " + kind : "");
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { el.className = "toast"; }, 4200);
  }

  function reportUrl() {
    var r = (C.report && C.report.url) || "";
    if (r) return r;
    var base = String((C.api && C.api.url) || "").replace(/\/api\/v1\/.*$/, "");
    return base ? base + "/api/report/pdf" : "";
  }

  function stamp() {
    var d = new Date(), p = function (n) { return ("0" + n).slice(-2); };
    return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + "-" + p(d.getHours()) + p(d.getMinutes());
  }

  function slug(s, max) {
    return String(s || "").replace(/[\\/:*?"<>|\r\n\t]+/g, "-").replace(/\s+/g, " ").trim().slice(0, max || 48) || "captain-ai";
  }

  /* 문서 제목 — 첫 제목(# …) → 첫 줄 → 기본값 */
  function docTitle(markdown) {
    var s = String(markdown || "");
    var m = s.match(/^\s*#{1,3}\s+(.+)$/m);
    if (m) return m[1].replace(/[*_`]/g, "").trim().slice(0, 80);
    var line = s.trim().split("\n")[0] || "";
    line = line.replace(/[*_`#>]/g, "").trim();
    return line.slice(0, 80);
  }

  /* ── 파일 저장 ───────────────────────────────────────── */
  function saveBlob(blob, name) {
    var a = document.createElement("a");
    var url = URL.createObjectURL(blob);
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 1200);
  }

  function saveFile(name, content, mime) {
    saveBlob(new Blob([content], { type: mime || "text/plain;charset=utf-8" }), name);
  }

  /* ── 진짜 PDF ────────────────────────────────────────── */
  /* pdf(markdown, {title, meta}) → Promise<{ok, bytes?, mode}> */
  function pdf(markdown, opts) {
    opts = opts || {};
    var title = opts.title || docTitle(markdown) || "captain-ai";
    var url = reportUrl();
    var body = JSON.stringify({
      markdown: String(markdown || "").slice(0, 240000),
      title: title,
      meta: opts.meta || "",
      filename: slug(title, 60)
    });
    toast(t("pdfMaking"), "info");

    function fallback(why) {
      printDoc(markdown, title);
      toast(why === "offline" ? t("pdfPrintFallback") : t("pdfFailedFallback"), "warn");
      return { ok: false, mode: "print", why: why };
    }

    if (!url) return Promise.resolve(fallback("nourl"));
    if (global.navigator && navigator.onLine === false) return Promise.resolve(fallback("offline"));

    var ctrl = new AbortController();
    var timer = setTimeout(function () { ctrl.abort(); }, 40000);
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Proxy-Token": (C.api && C.api.token) || "" },
      body: body,
      signal: ctrl.signal,
      cache: "no-store"
    }).then(function (res) {
      clearTimeout(timer);
      if (!res.ok) throw new Error("HTTP " + res.status);
      var bytes = Number(res.headers.get("X-Pdf-Bytes") || 0);
      return res.blob().then(function (blob) {
        if (!blob || blob.size < 800) throw new Error("empty");
        saveBlob(blob, slug(title, 60) + "-" + stamp() + ".pdf");
        toast(t("pdfSaved", { kb: Math.round(blob.size / 1024) }), "ok");
        return { ok: true, bytes: bytes || blob.size, mode: "pdf" };
      });
    }).catch(function (e) {
      clearTimeout(timer);
      var why = (e && e.name === "AbortError") ? "timeout" : "net";
      return fallback(why);
    });
  }

  /* 서버에 못 닿을 때: 서식이 살아 있는 인쇄 화면(원문 그대로 인쇄가 아니다) */
  function printDoc(markdown, title) {
    var w = global.open("", "_blank");
    if (!w) { toast(t("printBlocked"), "warn"); return false; }
    var body = MD ? MD.render(markdown) : "<pre>" + esc(markdown) + "</pre>";
    var html = '<!doctype html><html lang="' + (document.documentElement.lang || "ko") + '"><head><meta charset="utf-8">' +
      '<meta name="viewport" content="width=device-width,initial-scale=1"><title>' + esc(title || "Dawn AI") + "</title>" +
      "<style>@page{size:A4;margin:16mm 15mm}" +
      'body{font-family:-apple-system,"Noto Sans KR","Malgun Gothic",sans-serif;color:#16202f;line-height:1.72;max-width:186mm;margin:0 auto;padding:8mm 4mm;font-size:10.6pt;word-break:keep-all}' +
      "h1{font-size:20pt;margin:0 0 .5em;color:#0d1b33} h2{font-size:15pt;margin:1.3em 0 .5em;color:#12315c;border-bottom:1px solid #e3e8f0;padding-bottom:.25em}" +
      "h3{font-size:12.6pt;margin:1.1em 0 .4em;color:#1c3b6b} h4{font-size:11pt;margin:1em 0 .3em}" +
      "p{margin:0 0 .7em;text-align:justify} ul,ol{margin:0 0 .8em;padding-left:1.3em} li{margin-bottom:.25em}" +
      "strong{font-weight:700} code{background:#f2f5fa;padding:1px 4px;border-radius:4px;font-size:.94em}" +
      "pre{background:#f6f8fb;border:1px solid #dfe5ee;border-radius:6px;padding:8px 10px;white-space:pre-wrap;font-size:9pt;line-height:1.55}" +
      "table{border-collapse:collapse;width:100%;font-size:9.3pt;margin:0 0 .9em} th,td{border:1px solid #cfd7e3;padding:5px 7px;text-align:left;vertical-align:top}" +
      "th{background:#eef2f8} blockquote{border-left:3px solid #b0853c;margin:0 0 .8em;padding:.2em 0 .2em 10px;color:#4a5568}" +
      "hr{border:0;border-top:1px solid #dde3ec;margin:1.1em 0} a{color:#1a4fb4;word-break:break-all}" +
      ".tablewrap{overflow:visible} .print-foot{margin-top:14px;font-size:8.4pt;color:#8a94a6;border-top:1px solid #e3e8f0;padding-top:6px}</style></head><body>" +
      body + '<p class="print-foot">Dawn AI · MoneyArchiveLab · ' +
      new Date().toLocaleDateString("ko-KR") + "</p></body></html>";
    w.document.open();
    w.document.write(html);
    w.document.close();
    setTimeout(function () { try { w.focus(); w.print(); } catch (e) {} }, 420);
    return true;
  }

  /* ── HTML 산출물 찾기 ───────────────────────────────── */
  function looksHtml(lang, code) {
    lang = String(lang || "").toLowerCase();
    if (lang === "html" || lang === "htm" || lang === "xhtml" || lang === "svg") return true;
    if (lang && ["js", "javascript", "ts", "typescript", "css", "json", "md", "markdown",
      "py", "python", "sh", "bash", "sql", "yaml", "yml", "xml", "diff", "text", "txt"].indexOf(lang) >= 0) return false;
    var head = String(code || "").slice(0, 600);
    if (/<!doctype html|<html[\s>]/i.test(head)) return true;
    var tags = (String(code || "").match(/<[a-z][\w-]*/gi) || []).length;
    return tags >= 8 && /<(style|script|body|div|main|section)[\s>]/i.test(head);
  }

  function artifacts(text) {
    var out = [];
    var re = /```([a-zA-Z0-9+#-]*)[ \t]*\r?\n([\s\S]*?)```/g, m;
    while ((m = re.exec(String(text || "")))) {
      if (looksHtml(m[1], m[2])) out.push({ lang: (m[1] || "html").toLowerCase(), code: m[2] });
    }
    /* 응답이 토큰 한도에서 잘리면 코드블록이 닫히지 않는다 — 그래도 실행 파일로 건진다 */
    var src = String(text || "");
    if (((src.match(/```/g) || []).length) % 2 === 1) {
      var at = src.lastIndexOf("```");
      var rest = src.slice(at + 3);
      var nl = rest.indexOf("\n");
      if (nl >= 0) {
        var lg = rest.slice(0, nl).trim().toLowerCase();
        var body = rest.slice(nl + 1);
        if (looksHtml(lg, body) && body.trim().length > 80) {
          out.push({ lang: lg || "html", code: body, partial: true });
        }
      }
    }
    if (!out.length) {
      var s = src.trim();
      if (/^<!doctype html/i.test(s) || /^<html[\s>]/i.test(s)) out.push({ lang: "html", code: s });
    }
    return out;
  }

  /* 실행 가능한 HTML 로 다듬기 — 휴대폰에서 열리도록 viewport·charset 를 반드시 넣는다 */
  function polishHtml(code) {
    var s = String(code || "");
    var isSvg = /^\s*<svg[\s>]/i.test(s);
    if (isSvg) {
      return '<!doctype html><html lang="ko"><head><meta charset="utf-8">' +
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>SVG</title>' +
        '<style>html,body{margin:0;display:grid;place-items:center;min-height:100vh;background:#fff}</style></head><body>' + s + "</body></html>";
    }
    if (!/<!doctype/i.test(s.slice(0, 200))) s = "<!doctype html>\n" + s;
    if (!/<html[\s>]/i.test(s)) {
      s = '<html lang="ko"><head><meta charset="utf-8"></head><body>' + s + "</body></html>";
    }
    if (!/<meta[^>]+charset/i.test(s)) {
      s = s.replace(/<head([^>]*)>/i, '<head$1><meta charset="utf-8">');
      if (!/<meta[^>]+charset/i.test(s)) s = s.replace(/<html([^>]*)>/i, '<html$1><head><meta charset="utf-8"></head>');
    }
    if (!/<meta[^>]+viewport/i.test(s)) {
      s = s.replace(/<head([^>]*)>/i, '<head$1><meta name="viewport" content="width=device-width,initial-scale=1">');
    }
    if (!/<title>/i.test(s)) s = s.replace(/<head([^>]*)>/i, "<head$1><title>Dawn AI</title>");
    return s;
  }

  function artifactTitle(html, fallback) {
    var m = String(html || "").match(/<title[^>]*>([^<]{1,120})<\/title>/i);
    var h = String(html || "").match(/<h1[^>]*>([^<]{1,120})<\/h1>/i);
    return (m && m[1].trim()) || (h && h[1].trim()) || fallback || "captain-ai";
  }

  /* ── 공유 링크 (0원 · 계정 없이 누구나 열림) ─────────── */
  function b64url(bytes) {
    var bin = "", i;
    for (i = 0; i < bytes.length; i += 1) bin += String.fromCharCode(bytes[i]);
    return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }

  function deflate(bytes) {
    if (!global.CompressionStream) return Promise.resolve(null);
    try {
      var cs = new CompressionStream("deflate-raw");
      var stream = new Blob([bytes]).stream().pipeThrough(cs);
      return new Response(stream).arrayBuffer().then(function (buf) { return new Uint8Array(buf); })
        .catch(function () { return null; });
    } catch (e) { return Promise.resolve(null); }
  }

  function encode(html) {
    var bytes = new TextEncoder().encode(html);
    return deflate(bytes).then(function (packed) {
      if (packed && packed.length && packed.length < bytes.length) return "z1." + b64url(packed);
      return "u1." + b64url(bytes);
    });
  }

  function shareUrl(html) {
    var base = new URL("share.html", location.href).href;
    return encode(html).then(function (payload) {
      if (payload.length > 24000) {
        var e = new Error("too_long"); e.code = "too_long"; e.size = payload.length; throw e;
      }
      return base + "#p=" + payload;
    });
  }

  function openShare(html) {
    toast(t("shareMaking"), "info");
    return shareUrl(html).then(function (u) {
      /* noopener 를 주면 돌려받는 창 핸들이 null 이라 '차단됐다'고 착각한다 → 핸들을 받는다.
       * 공유 페이지(share.html)는 opener 를 쓰지 않으므로 안전하다. */
      var w = null;
      try { w = global.open(u, "_blank"); } catch (e) { w = null; }
      if (!w) { copy(u); }
      return u;
    }).catch(function (e) {
      if (e && e.code === "too_long") {
        toast(t("shareTooLong"), "warn");
        saveFile("captain-ai-" + stamp() + ".html", html, "text/html;charset=utf-8");
      } else {
        toast(t("shareFailed"), "warn");
      }
      return "";
    });
  }

  function copy(text) {
    var done = function () { toast(t("shareCopied"), "ok"); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(function () { prompt(t("shareCopyManual"), text); });
    } else {
      try {
        var ta = document.createElement("textarea");
        ta.value = text; ta.style.position = "fixed"; ta.style.top = "-1000px";
        document.body.appendChild(ta); ta.select();
        var ok = document.execCommand("copy");
        ta.remove();
        if (ok) done(); else prompt(t("shareCopyManual"), text);
      } catch (e) { prompt(t("shareCopyManual"), text); }
    }
  }

  /* ── 산출물 버튼 줄 ──────────────────────────────────── */
  /* HTML 코드블록이 있는 답변에 붙는 한 줄: 파일 · 미리보기 · 공유 · PDF */
  function artifactBar(m) {
    var list = artifacts(m && m.text);
    if (!list.length) return "";
    var a = list[0];
    var html = polishHtml(a.code);
    var title = artifactTitle(html, "captain-ai");
    return '<div class="artbar" data-art="' + m.id + '">' +
      '<span class="artbar-tag">' + esc(t("artTag")) + "</span>" +
      '<button type="button" data-artact="dl">' + esc(t("artDownload")) + "</button>" +
      '<button type="button" data-artact="view">' + esc(t("artPreview")) + "</button>" +
      '<button type="button" data-artact="share">' + esc(t("artShare")) + "</button>" +
      '<button type="button" data-artact="pdf">' + esc(t("autoOutPdf")) + "</button>" +
      '<span class="artbar-name">' + esc(title) + (a.partial ? " · " + esc(t("artPartialTag")) : "") + "</span>" +
      (a.partial ? '<span class="artbar-warn">' + esc(t("artPartial")) + "</span>" : "") +
      "</div>";
  }

  function bindArtifactBar(root, getMsg) {
    Array.prototype.forEach.call(root.querySelectorAll("[data-artact]"), function (btn) {
      btn.addEventListener("click", function () {
        var bar = btn.closest("[data-art]");
        if (!bar) return;
        var m = getMsg(bar.getAttribute("data-art"));
        if (!m) return;
        var list = artifacts(m.text);
        if (!list.length) { toast(t("artNone"), "warn"); return; }
        var html = polishHtml(list[0].code);
        var name = slug(artifactTitle(html, "captain-ai"), 40) + "-" + stamp() + ".html";
        var act = btn.getAttribute("data-artact");
        if (act === "dl") {
          saveFile(name, html, "text/html;charset=utf-8");
          toast(t("toastSaved"), "ok");
        } else if (act === "view") {
          /* 앱 페이지의 CSP 가 인라인 스크립트를 막으므로, CSP 없는 share.html 로 띄운다(실행 결과 그대로) */
          openShare(html);
        } else if (act === "share") {
          toast(t("shareMaking"), "info");
          shareUrl(html).then(function (u) {
            copy(u);
          }).catch(function (e) {
            if (e && e.code === "too_long") {
              toast(t("shareTooLong"), "warn");
              saveFile(name, html, "text/html;charset=utf-8");
            } else toast(t("shareFailed"), "warn");
          });
        } else if (act === "pdf") {
          pdf(m.text, { title: artifactTitle(html, docTitle(m.text)) });
        }
      });
    });
  }

  global.CPT_DELIVER = {
    pdf: pdf,
    printDoc: printDoc,
    artifacts: artifacts,
    polishHtml: polishHtml,
    saveFile: saveFile,
    saveBlob: saveBlob,
    shareUrl: shareUrl,
    openShare: openShare,
    copy: copy,
    slug: slug,
    stamp: stamp,
    docTitle: docTitle,
    artifactTitle: artifactTitle,
    artifactBar: artifactBar,
    bindArtifactBar: bindArtifactBar,
    reportUrl: reportUrl
  };
})(window);
