/* 나이트호크 셀프 업데이트 — 캡틴 AI가 이 화면의 실제 파일을 고쳐 GitHub에 바로 반영한다.
   원칙: ① 패치안(찾을 문자열 → 바꿀 문자열)만 만들고 ② 사람이 확인해 누를 때만 커밋한다.
         ③ 자바스크립트는 문법 검사를 통과해야만 반영한다. ④ 원본은 이 기기에 백업한다.
         ⑤ 토큰이 없으면 '피클에게 맡기기'용 명령만 만든다. (토큰은 절대 외부로 보내지 않는다) */
(function () {
  "use strict";
  var REPO = "wewinjps/nighthawk-command";
  var BRANCH = "main";
  var PAT_KEY = "nh.gh.pat";
  var BACKUP_KEY = "nh.up.backups";
  var FILES = ["index.html", "app.js", "chat.js", "autopilot.js", "data.js", "styles.css", "live.js", "content.js"];

  var $ = function (s) { return document.querySelector(s); };
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function pat() { try { return (localStorage.getItem(PAT_KEY) || "").trim(); } catch (e) { return ""; } }
  function toast(msg) {
    var t = document.getElementById("toast");
    if (!t) { console.log(msg); return; }
    t.textContent = msg;
    t.classList.add("on");
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.classList.remove("on"); }, 2600);
  }
  function b64utf8(s) {
    var bytes = new TextEncoder().encode(s), bin = "";
    for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin);
  }
  function utf8b64(b64) {
    var bin = atob(String(b64).replace(/\s+/g, "")), bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder().decode(bytes);
  }

  var S = { file: "", original: "", updated: "", edits: [], summary: "", request: "", ok: false };

  function out(html, tone) {
    var box = $("#upOut");
    if (!box) return;
    box.className = "hint" + (tone ? " " + tone : "");
    box.innerHTML = html;
  }
  function setState(html) {
    var box = $("#upState");
    if (box) box.innerHTML = html;
  }
  function button(id, on, label) {
    var b = $(id);
    if (!b) return;
    b.disabled = !on;
    if (label) b.textContent = label;
  }

  /* ── ① 패치안 ── */
  function sysPrompt() {
    return [
      "너는 '나이트호크 AI 커맨드 센터'라는 정적 웹앱(HTML+JS+CSS, 서버 없음)의 유지보수 엔지니어다.",
      "사용자가 요청한 변경을 '현재 파일'에 정확히 적용하는 패치를 만든다.",
      "",
      "[규칙]",
      "1. 출력은 JSON 하나만. 설명·인사·코드펜스 없이 `{`로 시작한다.",
      "2. 형식: {\"summary\":\"한 줄 요약\",\"edits\":[{\"find\":\"현재 파일에 있는 문자열 그대로\",\"replace\":\"바꿀 문자열\",\"why\":\"이유 한 줄\"}]}",
      "3. find 는 현재 파일에 **한 번만** 나오는 충분히 긴 문자열이어야 한다(주변 줄 포함). 공백·들여쓰기·기호를 원문 그대로 복사한다.",
      "4. 파일 전체를 다시 쓰지 않는다. 필요한 곳만 바꾼다. 기존 기능·다른 화면을 깨뜨리는 변경은 하지 않는다.",
      "5. 위험한 것(외부 스크립트 삽입, eval, localStorage 키 변경, 실명·계좌·토큰 하드코딩, 원격 전송)은 넣지 않는다.",
      "6. 바꿀 곳이 없으면 edits 를 빈 배열로 두고 summary 에 이유를 쓴다.",
      "7. index.html/styles.css 를 고칠 때는 기존 클래스·구조를 재사용하고, 모바일 390px에서 가로 넘침이 생기지 않게 한다."
    ].join("\n");
  }

  function parseJson(text) {
    var t = String(text || "").trim();
    t = t.replace(/^```(?:json)?/i, "").replace(/```$/, "").trim();
    var a = t.indexOf("{"), b = t.lastIndexOf("}");
    if (a < 0 || b <= a) throw new Error("JSON을 찾지 못했습니다");
    return JSON.parse(t.slice(a, b + 1));
  }

  function countOf(hay, needle) {
    if (!needle) return 0;
    var n = 0, i = 0;
    while (true) {
      var k = hay.indexOf(needle, i);
      if (k < 0) break;
      n++; i = k + needle.length;
      if (n > 3) break;
    }
    return n;
  }

  function syntaxOk(file, text) {
    if (!/\.js$/.test(file)) return { ok: true, msg: "문법 검사 없음(HTML/CSS)" };
    try {
      new Function(text);          // 실행하지 않고 파싱만 한다
      return { ok: true, msg: "자바스크립트 문법 통과" };
    } catch (e) {
      return { ok: false, msg: "자바스크립트 문법 오류: " + (e && e.message) };
    }
  }

  function plan() {
    var AI = window.NH_AI;
    var file = ($("#upFile") || {}).value || "";
    var req = (($("#upReq") || {}).value || "").trim();
    if (!req) { out("바꿀 내용을 먼저 적어 주세요.", "bad"); return; }
    if (!AI) { out("AI 엔진을 불러오지 못했습니다. 새로고침해 주세요.", "bad"); return; }
    if (FILES.indexOf(file) < 0) { out("대상 파일을 골라 주세요.", "bad"); return; }

    button("#upPlan", false, "패치안 만드는 중…");
    button("#upApply", false);
    out("파일을 읽고 캡틴 AI에게 패치를 요청하는 중…");
    setState("작업 중…");

    fetch(file + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("파일을 읽지 못했습니다(HTTP " + r.status + ")"); return r.text(); })
      .then(function (text) {
        S.file = file; S.original = text; S.request = req; S.edits = []; S.updated = ""; S.ok = false;
        var user = "[대상 파일] " + file + "\n\n[현재 파일 내용 — ``` 사이는 파일 그대로]\n```\n" + text +
          "\n```\n\n[내 요청]\n" + req + "\n\n[JSON으로만 답해]";
        return AI.callAI(sysPrompt(), user);
      })
      .then(function (res) {
        var j = parseJson(res.text);
        var edits = Array.isArray(j.edits) ? j.edits : [];
        S.summary = String(j.summary || "").slice(0, 200);
        var out2 = S.original;
        var rows = [], bad = 0;
        edits.forEach(function (e, i) {
          var find = String(e.find == null ? "" : e.find);
          var rep = String(e.replace == null ? "" : e.replace);
          var n = countOf(out2, find);
          var okEdit = n === 1 && find.length >= 8;
          if (okEdit) out2 = out2.replace(find, rep);
          else bad++;
          rows.push('<div class="up-edit ' + (okEdit ? "ok" : "bad") + '">' +
            "<b>" + (okEdit ? "✓" : "✕") + " 수정 " + (i + 1) + "</b> " + esc(e.why || "") +
            (okEdit ? "" : "<br><span>파일에서 이 부분을 한 번만 찾지 못했습니다(" + n + "곳).</span>") +
            '<pre class="up-pre">- ' + esc(find.slice(0, 300)) + "\n+ " + esc(rep.slice(0, 300)) + "</pre></div>");
        });
        S.edits = edits; S.updated = out2;
        var syn = syntaxOk(S.file, out2);
        S.ok = edits.length > 0 && bad === 0 && syn.ok && out2 !== S.original;

        setState("<b class=\"ok\">패치안 도착</b> — " + esc(S.summary || req) + " · 엔진 " + esc(res.engine || "AI") + " / " + esc(res.model || ""));
        out(rows.join("") +
          '<div class="up-syn ' + (syn.ok ? "ok" : "bad") + '">' + (syn.ok ? "✓ " : "✕ ") + esc(syn.msg) + "</div>" +
          (S.ok
            ? '<div class="up-go">마음에 들면 <b>② GitHub에 반영</b>을 누르세요 — 1~2분 뒤 사이트에 반영됩니다. 원본은 이 기기에 백업됩니다.</div>'
            : '<div class="up-go bad">반영할 수 없는 패치입니다. 요청을 더 구체적으로 적고 다시 만들어 주세요. (찾는 문자열이 여러 곳이거나, 바뀐 내용이 없거나, 문법 오류)</div>'));
        button("#upApply", S.ok, "② GitHub에 반영");
      })
      .catch(function (err) {
        out("패치안을 만들지 못했습니다 · " + esc((err && err.message) || err), "bad");
        setState("실패");
        button("#upApply", false, "② GitHub에 반영");
      })
      .then(function () { button("#upPlan", true, "① 패치안 만들기"); });
  }

  /* ── 원본 백업(이 기기) ── */
  function backup(file, text) {
    try {
      var list = JSON.parse(localStorage.getItem(BACKUP_KEY) || "[]");
      if (!Array.isArray(list)) list = [];
      list.unshift({ file: file, at: new Date().toISOString(), text: text });
      localStorage.setItem(BACKUP_KEY, JSON.stringify(list.slice(0, 4)));
    } catch (e) {}
  }

  /* ── ② GitHub 반영 ── */
  function apply() {
    if (!S.ok) { out("먼저 패치안을 만들어 주세요.", "bad"); return; }
    var token = pat();
    if (!token) {
      out("GitHub 토큰이 없습니다. 위 <b>3. 즉시 실행</b>의 GitHub PAT 칸에 넣으면 바로 반영되고, 같은 토큰으로 ChatGPT(GitHub Models)도 함께 켜집니다. 토큰 없이 진행하려면 <b>🤖 피클에게 맡기기</b>를 누르세요.", "bad");
      return;
    }
    if (apply._busy) return;
    apply._busy = true;
    button("#upApply", false, "반영 중…");
    var url = "https://api.github.com/repos/" + REPO + "/contents/" + S.file;
    var headers = { "Authorization": "token " + token, "Accept": "application/vnd.github+json", "Content-Type": "application/json" };
    fetch(url + "?ref=" + BRANCH, { headers: headers })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j && j.message || ("HTTP " + r.status)); return j; }); })
      .then(function (j) {
        return fetch(url, {
          method: "PUT", headers: headers,
          body: JSON.stringify({
            message: "self-update(" + S.file + "): " + String(S.summary || S.request).slice(0, 60),
            content: b64utf8(S.updated),
            sha: j.sha,
            branch: BRANCH
          })
        });
      })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j && j.message || ("HTTP " + r.status)); return j; }); })
      .then(function (j) {
        backup(S.file, S.original);
        var commit = (j.commit && j.commit.sha || "").slice(0, 7);
        out('<div class="up-go ok"><b>반영 완료</b> — ' + esc(S.file) + " · 커밋 " + esc(commit) +
          "<br>GitHub Pages가 1~2분 안에 새 화면을 올립니다. 새로고침하면 바뀐 화면이 보입니다.</div>", "");
        setState('<b class="ok">반영됨</b> — ' + esc(S.file) + " · " + esc(S.summary || ""));
        toast("반영했습니다 — 1~2분 뒤 새 화면이 열립니다");
        button("#upApply", false, "반영됨");
        S.ok = false;
      })
      .catch(function (err) {
        out("반영하지 못했습니다 · " + esc((err && err.message) || err) + "<br>토큰 권한(Contents: Read and write)을 확인하거나 🤖 피클에게 맡기기를 쓰세요.", "bad");
        button("#upApply", true, "② GitHub에 반영");
      })
      .then(function () { apply._busy = false; });
  }

  /* ── 🤖 피클에게 맡기기 ── */
  function handoff() {
    var file = ($("#upFile") || {}).value || "index.html";
    var req = (($("#upReq") || {}).value || "").trim();
    if (!req) { out("바꿀 내용을 먼저 적어 주세요.", "bad"); return; }
    var lines = [
      "나이트호크 커맨드 센터(deliverables/pages-nighthawk-command/)를 업데이트해줘.",
      "· 대상 파일: " + file,
      "· 요청: " + req
    ];
    if (S.summary && S.file === file) {
      lines.push("· 내가 화면에서 만든 패치안 요약: " + S.summary + " (수정 " + S.edits.length + "곳)");
      lines.push("· 위 패치를 참고하되 네가 실제 파일을 확인하고 적용해.");
    }
    lines.push("· 반영 후 콘솔 오류 0건, 390×844·1280×800 가로 넘침 0건을 확인하고 GitHub Pages에 푸시해줘.");
    lines.push("· API 키 평문은 절대 커밋하지 마.");
    var text = lines.join("\n");
    (navigator.clipboard && window.isSecureContext ? navigator.clipboard.writeText(text) : Promise.reject())
      .then(function () { out("<div class=\"up-go ok\"><b>피클에 넘길 명령을 복사했습니다.</b> 채팅에 붙여넣으면 피클이 파일을 직접 고쳐 커밋합니다.</div>"); toast("명령을 복사했습니다 — 채팅에 붙여넣으세요"); })
      .catch(function () {
        out('<div class="up-go"><b>복사가 막혔습니다.</b> 아래 문장을 길게 눌러 복사해 채팅에 붙여넣으세요.<pre class="up-pre">' + esc(text) + "</pre></div>");
      });
  }

  function init() {
    var f = $("#upFile");
    if (f && !f.options.length) {
      FILES.forEach(function (name) {
        var o = document.createElement("option");
        o.value = name; o.textContent = name; f.appendChild(o);
      });
    }
    var p = $("#upPlan"), a = $("#upApply"), h = $("#upHand");
    if (p) p.addEventListener("click", plan);
    if (a) a.addEventListener("click", apply);
    if (h) h.addEventListener("click", handoff);
    var hint = $("#keyHint");
    if (hint) hint.setAttribute("data-up", "1");
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();

  window.NH_UPDATE = { plan: plan, apply: apply, handoff: handoff, state: S };
})();
