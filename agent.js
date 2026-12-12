/*! 캡틴 AI · 자율 에이전트 v1.0 (2026-12-12)
 *  6단계 루프 — 이해 → 계획 → 실행 → 관찰 → 검증 → 복구
 *  · 비용 0원: 앱이 이미 쓰는 무료 엔진(Gemini·Groq·OpenRouter·무키 백업)만 호출한다.
 *  · 키 평문 저장·노출 0건: 이 파일은 키를 읽지도 쓰지도 않는다. 엔진 호출은 앱 본체에 맡긴다.
 *  · 관리자 영역과 분리: 일반 화면에서만 열리는 사용자 기능이며 관리자 모드와 상태를 공유하지 않는다.
 *  · 권리: 이 파일의 저작권·사용권은 창작자(장평세 / MoneyArchiveLab)에게 있다.
 *  · 화면에 넣는 모든 값은 textContent 또는 앱의 마크다운 변환기(이스케이프 선행)로만 넣는다.
 */
(function () {
  "use strict";
  if (window.__CAPTAIN_AGENT__) return;
  window.__CAPTAIN_AGENT__ = "2.0.0";

  var VERSION = "2.0";
  var NS = "mas.agent.";
  var K = { prefs: NS + "prefs", last: NS + "last", hooks: NS + "hooks", hist: NS + "hist" };
  var GATE_SCORE = 78;          // 품질 게이트 통과 기준(100점)
  var MAX_REPAIR = 3;           // 단계별 재시도 상한
  var MAX_STEPS = 5;

  /* ═══════════════════════════ 0. 작은 도구 ═══════════════════════════ */
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, txt) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (txt != null) n.textContent = String(txt);
    return n;
  }
  function pad2(n) { return (n < 10 ? "0" : "") + n; }
  function hhmmss(t) { var d = new Date(t); return pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ":" + pad2(d.getSeconds()); }
  function dur(ms) { return ms >= 1000 ? (ms / 1000).toFixed(1) + "초" : Math.round(ms) + "ms"; }
  function lsGet(k, fb) { try { var v = localStorage.getItem(k); return v == null ? fb : JSON.parse(v); } catch (e) { return fb; } }
  function lsSet(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } }
  function clip(s, n) { s = String(s == null ? "" : s); return s.length > n ? s.slice(0, n) + "…" : s; }
  function has(re, s) { re.lastIndex = 0; var r = re.test(String(s || "")); re.lastIndex = 0; return r; }
  function fail(kind, msg, extra) {
    var e = new Error(msg || kind); e.kind = kind; if (extra) { for (var k in extra) e[k] = extra[k]; } return e;
  }
  function abortErr() { return fail("aborted", "사용자가 멈췄습니다."); }

  /* ═══════════════════════════ 1. 위험·법적·보안 규칙 ═══════════════════════════
     되돌리기 어려운 일(승인 게이트) / 쓸 수 없는 보증 표현(품질 감점) / 새면 안 되는 값(가림). */
  var RISK = [
    { id: "pay", label: "결제·송금·이체", re: /(결제|결재|송금|이체|입금|출금|충전|구매|주문|카드\s*결제|페이팔|계좌\s*이동)/ },
    { id: "pub", label: "외부 게시·발송", re: /(게시|발행|업로드|포스팅|전송|발송|보내기|공개|댓글\s*작성)/ },
    { id: "acc", label: "계정·비밀번호", re: /(비밀번호|패스워드|암호|로그인|인증번호|OTP|2단계\s*인증|회원가입|계정\s*(생성|삭제|변경))/ },
    { id: "pii", label: "개인정보 전송", re: /(주민등록|주민번호|계좌번호|전화번호|휴대폰\s*번호|집\s*주소|개인정보|여권번호|운전면허)/ },
    { id: "del", label: "삭제·취소·해지", re: /(삭제|취소|해지|탈퇴|폐기|환불|예약\s*취소)/ }
  ];
  function risksIn(text) {
    var t = String(text || "");
    return RISK.filter(function (r) { return r.re.test(t); });
  }

  var BANNED = [
    { re: /원금\s*보장/, label: "원금 보장" },
    { re: /(수익|이익)\s*보장/, label: "수익 보장" },
    { re: /확정\s*(수익|수익률)/, label: "확정 수익" },
    { re: /무조건\s*(오릅|오른|수익|성공|합격|당첨|1등)/, label: "무조건 보장" },
    { re: /100%\s*(보장|성공|합격|당첨|수익|환불)/, label: "100% 보장" },
    { re: /(부작용\s*(이|가)?\s*없|완치|치료\s*효과)/, label: "의료 효능 단정" },
    { re: /(합격|당선|입상|1등)\s*(을)?\s*(보장|확실)/, label: "당선·입상 보장" },
    { re: /(최저가|최고가|업계\s*1위)\s*보장/, label: "최저가 보장" },
    { re: /손실\s*(이|가)?\s*없(습니다|음|다|어요)/, label: "손실 없음 단정" }
  ];
  var HOLLOW = [
    /최선을\s*다하겠/, /도움이\s*(되었|되셨|될\s*것)/, /추가로\s*(궁금|필요)한\s*(점|사항)/,
    /말씀\s*주시면/, /물론입니다/, /결론적으로\s*말씀드리면/, /제가\s*도와드릴/, /아래와\s*같이\s*안내\s*드립니다/
  ];
  var SECRETS = [
    { re: /AIza[0-9A-Za-z_\-]{20,}/g, label: "구글 API 키" },
    { re: /gsk_[0-9A-Za-z]{20,}/g, label: "Groq 키" },
    { re: /sk-or-v1-[0-9a-f]{20,}/g, label: "OpenRouter 키" },
    { re: /sk-[0-9A-Za-z]{24,}/g, label: "API 키" },
    { re: /gh[pousr]_[0-9A-Za-z]{20,}/g, label: "GitHub 토큰" },
    { re: /Bearer\s+[0-9A-Za-z._\-]{24,}/g, label: "인증 토큰" }
  ];
  var PIIS = [
    { re: /\b\d{6}\s*-\s*\d{7}\b/g, label: "주민등록번호" },
    { re: /\b01[016789][-\s]?\d{3,4}[-\s]?\d{4}\b/g, label: "휴대폰 번호" },
    { re: /\b\d{3,6}-\d{2,6}-\d{4,8}\b/g, label: "계좌번호" },
    { re: /\b\d{4}[-\s]\d{4}[-\s]\d{4}[-\s]\d{4}\b/g, label: "카드번호" }
  ];

  /* 화면·로그·복사에 나가는 모든 글자에서 비밀·개인정보를 가린다. */
  function maskText(text) {
    var s = String(text == null ? "" : text), notes = [];
    SECRETS.forEach(function (p) {
      s = s.replace(p.re, function () { if (notes.indexOf(p.label + " 가림") < 0) notes.push(p.label + " 가림"); return "••••••(가림)"; });
    });
    PIIS.forEach(function (p) {
      s = s.replace(p.re, function (m) {
        if (notes.indexOf(p.label + " 가림") < 0) notes.push(p.label + " 가림");
        var t = m.replace(/\s/g, "");
        return t.slice(0, 3) + "••••" + t.slice(-2);
      });
    });
    return { text: s, notes: notes };
  }

  /* 문장이 같은 말을 되풀이하는 비율 → 남은 점수(0~5) */
  function repeatScore(s) {
    var parts = String(s || "").split(/[.。!?\n]/).map(function (x) { return x.trim(); }).filter(function (x) { return x.length >= 12; });
    if (parts.length < 3) return 5;
    var seen = {}, dup = 0;
    parts.forEach(function (p) { seen[p] = (seen[p] || 0) + 1; });
    Object.keys(seen).forEach(function (k) { if (seen[k] > 1) dup += seen[k] - 1; });
    var ratio = dup / parts.length;
    return ratio === 0 ? 5 : ratio <= 0.12 ? 4 : ratio <= 0.25 ? 2 : 0;
  }

  /* 100점 품질 게이트 — 공허한 답변·금칙어·반복·키 노출·개인정보를 자동 채점한다. */
  function scoreAnswer(text) {
    var s = String(text == null ? "" : text);
    var items = [];
    function push(key, label, got, max, note) { items.push({ key: key, label: label, got: Math.max(0, Math.round(got)), max: max, note: note || "" }); }

    var len = s.replace(/\s/g, "").length;
    var a = len >= 380 ? 20 : len >= 220 ? 17 : len >= 140 ? 13 : len >= 70 ? 8 : len > 0 ? 3 : 0;
    if (a >= 13 && /\d/.test(s)) a = Math.min(20, a + 2);
    push("len", "분량·구체성", a, 20, len + "자");

    var lines = s.split(/\n/).filter(function (x) { return x.trim(); });
    var structured = /(^|\n)\s*(#{1,3}\s|[-*•]\s|\d+[.)]\s|\|)/.test(s);
    push("struct", "구조", lines.length >= 3 && structured ? 15 : (lines.length >= 2 && structured) ? 12 : lines.length >= 2 ? 9 : structured ? 8 : 4, 15);

    var hollow = HOLLOW.filter(function (re) { return re.test(s); }).length;
    push("hollow", "공허한 표현", hollow === 0 ? 15 : hollow === 1 ? 10 : hollow === 2 ? 5 : 0, 15, hollow ? hollow + "건" : "");

    var banned = BANNED.filter(function (b) { return b.re.test(s); });
    push("legal", "법적 위험 표현", !banned.length ? 20 : banned.length === 1 ? 10 : banned.length === 2 ? 3 : 0, 20, banned.map(function (b) { return b.label; }).join("·"));

    var sec = SECRETS.filter(function (p) { return has(p.re, s); });
    push("secret", "키·비밀 노출", sec.length ? 0 : 15, 15, sec.map(function (p) { return p.label; }).join("·"));

    var pii = PIIS.filter(function (p) { return has(p.re, s); });
    push("pii", "개인정보", pii.length ? 0 : 10, 10, pii.map(function (p) { return p.label; }).join("·"));

    var rep = repeatScore(s);
    push("repeat", "반복", rep, 5, rep < 5 ? "같은 문장 반복" : "");

    var total = items.reduce(function (n, x) { return n + x.got; }, 0);
    return { score: Math.max(0, Math.min(100, total)), items: items, banned: banned, secrets: sec, pii: pii, hollow: hollow };
  }
  function lostPoints(sc) {
    return sc.items.filter(function (x) { return x.got < x.max; })
      .map(function (x) { return x.label + (x.note ? "(" + x.note + ")" : ""); });
  }

  /* ═══════════════════════════ 2. 어댑터 레지스트리 ═══════════════════════════
     window.CaptainAdapters — ① AI 모델 ② 나이트호크 현황/큐 ③ 외부 웹훅 슬롯 ④ 이관 카드.
     나중에 URL만 넣어 확장: CaptainAdapters.setWebhook("이름", "https://…") 후 계획에서 adapter: "webhook". */
  var Adapters = (function () {
    var map = Object.create(null);
    var kinds = { ai: "AI 모델", data: "데이터", remote: "외부 연결", handoff: "이관" };
    function register(a) {
      if (!a || typeof a.id !== "string" || typeof a.call !== "function") throw fail("bad_adapter", "어댑터 형식이 올바르지 않습니다(id·call 필요).");
      map[a.id] = { id: a.id, kind: a.kind || "ai", label: a.label || a.id, note: a.note || "", call: a.call };
      return a.id;
    }
    function get(id) { return map[id] || null; }
    function list() {
      return Object.keys(map).map(function (k) { var a = map[k]; return { id: a.id, kind: a.kind, kindLabel: kinds[a.kind] || a.kind, label: a.label, note: a.note }; });
    }
    function setWebhook(name, url) {
      var hooks = lsGet(K.hooks, {}) || {};
      if (!name || !url) { delete hooks[name || ""]; lsSet(K.hooks, hooks); return hooks; }
      if (!/^https:\/\/[^\s]+$/i.test(String(url))) throw fail("bad_url", "웹훅 주소는 https:// 로 시작해야 합니다.");
      hooks[String(name)] = String(url); lsSet(K.hooks, hooks); return hooks;
    }
    function webhooks() { return lsGet(K.hooks, {}) || {}; }
    return { register: register, get: get, list: list, setWebhook: setWebhook, webhooks: webhooks, kinds: kinds };
  })();
  window.CaptainAdapters = Adapters;

  /* ── ② 나이트호크 어댑터 — 4종 상태를 읽어 8트랙·엔진·막힌 건·대기열을 진단한다(읽기 전용) ── */
  var NH_BASE = "https://wewinjps.github.io/nighthawk-command/data/";
  var NH_REPO = "wewinjps/nighthawk-command";
  var NH_WF = "autopilot.yml";

  function nhNum(v, d) { var n = Number(v); return isFinite(n) ? n : (d || 0); }
  function nhGet(file) {
    return fetch(NH_BASE + file + "?t=" + Date.now(), { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }
  /* 4종 파일을 동시에 읽는다 — 하나가 없어도 나머지로 진단한다. */
  async function nhCollect() {
    var files = ["runs-status.json", "engines-status.json", "blocked-for-pickle.json", "pending-publish.json"];
    var res = await Promise.all(files.map(function (f) {
      return nhGet(f).catch(function (e) { return { __err: (e && e.message) || "연결 실패", __file: f }; });
    }));
    var out = { at: Date.now(), runs: res[0], engines: res[1], blocked: res[2], pending: res[3], errors: [] };
    ["runs", "engines", "blocked", "pending"].forEach(function (k, i) {
      if (out[k] && out[k].__err) { out.errors.push(files[i] + " " + out[k].__err); out[k] = null; }
    });
    return out;
  }
  function nhReport(d) {
    var L = [];
    var when = new Date(d.at);
    L.push("### 🛰️ 나이트호크 총괄 진단 (읽기 전용)");
    L.push("");
    L.push("읽은 시각 " + when.getFullYear() + "-" + pad2(when.getMonth() + 1) + "-" + pad2(when.getDate()) + " " + pad2(when.getHours()) + ":" + pad2(when.getMinutes()) +
      (d.runs && d.runs.generated_at ? " · 회차 기록 " + String(d.runs.generated_at).replace("T", " ").slice(0, 16) : ""));
    L.push("");

    var o = (d.runs && d.runs.overall) || {};
    var tracks = (d.runs && Array.isArray(d.runs.tracks)) ? d.runs.tracks : [];
    var ai = (d.engines && d.engines.ai) || {};
    var bN = d.blocked ? nhNum(d.blocked.count, (d.blocked.items || []).length) : null;
    var pN = d.pending ? (d.pending.items || []).length : null;
    var badTracks = tracks.filter(function (t) { return t && (t.state === "실패" || t.ok === false || (t.error && String(t.error).trim())); });

    var verdict = [];
    if (tracks.length) verdict.push("트랙 " + tracks.filter(function (t) { return t.state === "완료"; }).length + "/" + tracks.length + " 정상");
    if (ai.count || ai.ready) verdict.push("엔진 " + nhNum(ai.ready) + "/" + nhNum(ai.count) + " 연결");
    if (bN !== null) verdict.push("막힌 건 " + bN);
    if (pN !== null) verdict.push("대기열 " + pN);
    L.push("**판정 — " + (verdict.join(" · ") || "상태를 읽지 못했습니다") + "**" + (badTracks.length ? "  ·  ⚠ 트랙 오류 " + badTracks.length + "건" : ""));
    L.push("");

    if (tracks.length) {
      L.push("| 트랙 | 상태 | 진행 | 건수 |");
      L.push("|---|---|---|---|");
      tracks.forEach(function (t) {
        L.push("| " + (t.idx || "") + " " + String(t.name || "") + " | " + (t.state || "?") +
          (t.auto_recovered ? "(자동복구)" : "") + " | " + nhNum(t.percent) + "% | " + nhNum(t.done) + "/" + nhNum(t.target) + " |");
      });
      L.push("");
      if (badTracks.length) {
        L.push("**오류 트랙**");
        badTracks.slice(0, 4).forEach(function (t) { L.push("- " + (t.idx || "") + " " + String(t.name || "") + ": " + clip(String(t.error || t.state || "실패"), 160)); });
      } else L.push("- 오류 트랙: 없음");
      L.push("");
    }

    if (d.engines) {
      var list = Array.isArray(ai.engines) ? ai.engines : [];
      var ready = list.filter(function (e) { return /연결됨|가동/.test(String(e.state || "")); });
      var off = list.filter(function (e) { return /대기|필요|중지|오류|실패/.test(String(e.state || "")); });
      var totalAll = Math.max(list.length, nhNum(ai.count));
      L.push("**엔진** — AI " + ready.length + "/" + totalAll + " 연결 · 전체 " + nhNum(d.engines.engines_ready) + "/" + nhNum(d.engines.engines_total) +
        (off.length ? " · 연결 안 됨 " + off.length + "개(" + off.slice(0, 3).map(function (e) { return String(e.label || e.key || ""); }).join(", ") + ")" : ""));
      var fails = list.filter(function (e) { return nhNum(e.fail) > 0; });
      if (fails.length) L.push("- 최근 실패 기록: " + fails.slice(0, 3).map(function (e) { return (e.label || e.key) + "(" + e.fail + "회·" + clip(e.last_error || "", 40) + ")"; }).join(" · "));
      L.push("");
    }

    if (d.blocked) {
      var bi = (d.blocked.items || []).slice().sort(function (a, b) { return nhNum(b.waited_min) - nhNum(a.waited_min); });
      L.push("**막힌 건(피클 인계) — " + bi.length + "건**");
      bi.slice(0, 3).forEach(function (x) {
        L.push("- " + clip(String(x.title || x.id || ""), 70) + " · " + (x.platform || "") + " · 대기 " + nhNum(x.waited_min) + "분 · 사유: " + clip(String(x.reason || ""), 90));
      });
      if (!bi.length) L.push("- 없음");
      L.push("");
    }

    if (d.pending) {
      var pi = (d.pending.items || []).filter(function (x) { return x && x.status !== "완료"; });
      var urgent = pi.filter(function (x) { return x.urgent; });
      L.push("**대기열(발행 대기) — " + pi.length + "건" + (urgent.length ? " · 급함 " + urgent.length : "") + "**");
      pi.slice(0, 3).forEach(function (x) {
        L.push("- " + clip(String(x.title || x.id || ""), 70) + " · " + (x.platform || "") + " · 상태 " + (x.status || ""));
      });
      if (!pi.length) L.push("- 없음");
      L.push("");
    }

    if (d.errors.length) {
      L.push("**읽지 못한 파일**");
      d.errors.forEach(function (e) { L.push("- " + e); });
    }
    return L.join("\n");
  }

  Adapters.register({
    id: "nighthawk", kind: "data", label: "나이트호크 총괄 진단",
    note: "runs-status·engines-status·blocked-for-pickle·pending-publish 4종을 읽어 진단합니다(쓰기 없음).",
    call: async function (ctx) {
      var t0 = Date.now();
      var d = await nhCollect();
      var text = nhReport(d);
      var got = 4 - d.errors.length;
      return {
        text: text, data: d,
        engine: { provider: "nighthawk", model: "4 files", label: "나이트호크", ms: Date.now() - t0 },
        verified: got > 0, failmsg: got ? "" : "나이트호크 상태를 읽지 못했습니다"
      };
    }
  });

  /* ── ②-b 나이트호크 원격 실행 — 관리자 모드에서 연결한 PAT가 있을 때만, 승인 게이트 뒤에 ── */
  function patGet() { try { return sessionStorage.getItem("mas.agent.pat") || ""; } catch (e) { return ""; } }
  function patSet(v) {
    try {
      if (!v) { sessionStorage.removeItem("mas.agent.pat"); return ""; }
      sessionStorage.setItem("mas.agent.pat", String(v).trim());
      return String(v).trim();
    } catch (e) { return ""; }
  }
  function patTail() { var p = patGet(); return p ? p.slice(-4) : ""; }

  Adapters.register({
    id: "nighthawk.command", kind: "remote", label: "나이트호크 원격 실행",
    note: "관리자 모드에서 연결한 PAT로 autopilot.yml 을 workflow_dispatch 합니다(승인 후 1회).",
    call: async function (ctx) {
      var t0 = Date.now();
      var pat = patGet();
      var eng = { provider: "nighthawk", model: "workflow_dispatch", label: "나이트호크", ms: 0 };
      if (!pat) {
        return {
          text: "### 🔐 원격 실행이 연결되지 않았습니다\n\n- 나이트호크 자율 회차는 GitHub Actions 에서 돕니다. 이 앱에서 바로 돌리려면 관리자 모드에서 PAT(actions:write)를 연결해야 합니다.\n- 연결 전에는 위 진단대로 **직접 실행**하거나 피클에게 인계하세요.",
          engine: eng, verified: false, failmsg: "PAT 미연결"
        };
      }
      var speed = "turbo";
      try {
        var r = await fetch("https://api.github.com/repos/" + NH_REPO + "/actions/workflows/" + NH_WF + "/dispatches", {
          method: "POST",
          headers: { "Authorization": "Bearer " + pat, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json" },
          body: JSON.stringify({ ref: "main", inputs: { max_parallel: "8", speed_mode: speed } })
        });
        eng.ms = Date.now() - t0;
        var body = "";
        try { body = await r.text(); } catch (e) {}
        if (r.status === 204 || r.ok) {
          return {
            text: "### 🛰️ 나이트호크 원격 실행 — 접수됨\n\n- 대상: `" + NH_REPO + "` · `" + NH_WF + "` · ref `main` · 동시 8트랙 · turbo\n- 응답: HTTP " + r.status + " (GitHub 가 회차를 큐에 넣었습니다)\n- 확인: 1~2분 뒤 위 진단을 다시 돌리면 새 회차(`runs-status.json`)가 바뀝니다.\n- 이 실행은 취소가 번거로운 동작이므로 승인 게이트를 거쳤습니다.",
            engine: eng, verified: true, failmsg: ""
          };
        }
        var why = r.status === 401 ? "PAT가 만료됐거나 잘못됐습니다" : r.status === 403 ? "PAT 권한에 Actions 쓰기가 없습니다(actions:write 필요)" : r.status === 404 ? "저장소·워크플로를 찾지 못했습니다(PAT 저장소 권한 확인)" : "HTTP " + r.status;
        return { text: "### 🛰️ 원격 실행 실패\n\n- 사유: " + why + "\n- 응답 본문: " + clip(body, 200) + "\n- 직접 실행: https://github.com/" + NH_REPO + "/actions/workflows/" + NH_WF, engine: eng, verified: false, failmsg: why };
      } catch (e) {
        eng.ms = Date.now() - t0;
        return { text: "### 🛰️ 원격 실행 연결 실패\n\n- 사유: " + ((e && e.message) || "네트워크") + "\n- 직접 실행: https://github.com/" + NH_REPO + "/actions/workflows/" + NH_WF, engine: eng, verified: false, failmsg: "네트워크" };
      }
    }
  });

  /* ═══════════════════════════ 2-V2. 내보내기(PDF·PNG)·GitHub 쓰기 어댑터 ═══════════════════════════
     · pdf·image: 이미 나온 결과를 조판만 한다 — 엔진 호출 0회, 비용 0원, 0.1초.
     · github.write: 관리자 모드 + 이 탭의 PAT 가 둘 다일 때만 살아나고, 실행은 매번 승인 게이트 뒤에서만 한다. */
  var FONT_KR = "'Pretendard','Apple SD Gothic Neo','Malgun Gothic','Noto Sans KR',system-ui,sans-serif";
  var GOLD = "#C9A227", NAVY = "#0B1B33";
  var RIGHTS = "ⓒ 2026 MoneyArchiveLab · 저작권·재산권 100% 장평세 귀속";

  function ymd(d) { return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()); }
  function hhmm(d) { return pad2(d.getHours()) + ":" + pad2(d.getMinutes()); }

  /* 마크다운 기호를 걷어낸 '읽는 글' — 보고서·카드 조판용. */
  function plain(s) {
    return String(s == null ? "" : s)
      .replace(/```[\s\S]*?```/g, " ")
      .replace(/^\s{0,3}#{1,6}\s*/gm, "")
      .replace(/\*\*([^*]+)\*\*/g, "$1")
      .replace(/[*_`]/g, "")
      .replace(/^\s*[-–—•]\s+/gm, "")
      .replace(/^\s*\d+[.)]\s+/gm, "")
      .replace(/\|/g, " ")
      .replace(/[ \t]{2,}/g, " ")
      .replace(/^\s*&gt;\s?/gm, "")
      .trim();
  }
  function splitRow(line) {
    return String(line).trim().replace(/^\|/, "").replace(/\|$/, "")
      .split("|").map(function (c) { return clip(plain(c), 40); });
  }

  /* 카드에 넣을 핵심 3~5줄 — 결과의 목록·문장에서 뽑는다(지어내지 않는다). */
  function keyLines(sections, max) {
    var out = [];
    (sections || []).forEach(function (sec) {
      String((sec && sec.text) || "").split(/\n/).forEach(function (ln) {
        if (out.length >= (max || 5)) return;
        var t = String(ln).trim();
        if (!t || t.indexOf("|") >= 0 || /^#{1,6}\s/.test(t) || /^>/.test(t)) return;
        var m = t.match(/^(?:[-*•]|\d+[.)])\s+(.*)$/);
        var body = m ? m[1] : (/^[^:\s][^:]{7,89}$/.test(t) ? t : "");
        body = clip(plain(body).replace(/\s+/g, " "), 62);
        if (!body || body.length < 8) return;
        if (/^\[확인\s*필요/.test(body)) return;
        if (out.some(function (x) { return x === body || x.indexOf(body.slice(0, 14)) === 0; })) return;
        out.push(body);
      });
    });
    return out.slice(0, max || 5);
  }

  /* A4 보고서 모델 — 제목·메타·섹션·표·푸터. 실행 결과(run)가 없으면 저장된 긴 글을 ## 로 나눈다. */
  function reportModel(run, fallbackText) {
    run = run || {};
    var u = run.understanding || {};
    var now = new Date();
    var results = (run.results || []).map(function (r) {
      return { title: plain(r.title) || "결과", text: maskText(r.text).text, score: r.score };
    });
    if (!results.length && fallbackText) {
      String(fallbackText).split(/\n(?=##\s)/).forEach(function (p) {
        var m = p.match(/^##\s+([^\n]+)\n?([\s\S]*)$/);
        if (m) results.push({ title: plain(m[1]), text: m[2].trim() });
        else if (p.trim()) results.push({ title: "결과", text: p.trim() });
      });
    }
    var sum = run.summary || null;
    var scored = results.filter(function (r) { return typeof r.score === "number" && r.score > 0; });
    var avg = sum && sum.score != null ? sum.score
      : (scored.length ? Math.round(scored.reduce(function (n, r) { return n + r.score; }, 0) / scored.length) : (run.score || 0));
    var engines = (sum && sum.engines && sum.engines.length) ? sum.engines.join(" · ") : "무료 엔진";
    var meta = [
      { k: "작성일", v: ymd(now) + " " + hhmm(now) },
      { k: "산출물", v: clip(plain(u.deliverable || "보고서"), 58) },
      { k: "진행", v: sum ? (sum.done + "/" + sum.steps + "단계" + (sum.skipped ? " · 건너뜀 " + sum.skipped : "")) : results.length + "개 섹션" },
      { k: "품질", v: avg + "/100 (게이트 " + GATE_SCORE + "점)" },
      { k: "엔진", v: clip(engines, 34) },
      { k: "비용", v: "0원 · 광고·구독 없음" }
    ];

    var table = null, tblFrom = "";
    for (var i = 0; i < results.length && !table; i++) {
      var L = String(results[i].text).split(/\n/);
      for (var j = 0; j < L.length - 1; j++) {
        if (L[j].indexOf("|") >= 0 && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(L[j + 1])) {
          var head = splitRow(L[j]), rows = [], k = j + 2;
          while (k < L.length && L[k].trim().indexOf("|") >= 0) { rows.push(splitRow(L[k])); k++; }
          if (head.length >= 2) { table = { head: head, rows: rows.slice(0, 40) }; tblFrom = results[i].title; }
          break;
        }
      }
    }
    return {
      title: clip(plain(u.goal || run.task || "캡틴 AI 보고서"), 90),
      task: clip(plain(run.task || ""), 130),
      meta: meta, sections: results, table: table, tableFrom: tblFrom,
      at: now, rights: RIGHTS, ver: "v" + VERSION, score: avg
    };
  }

  /* 1080×1350 카드 모델 — 제목·부제·핵심 3~5줄·브랜드 푸터. */
  function cardModel(run, fallbackText) {
    var rep = reportModel(run, fallbackText);
    var lines = keyLines(rep.sections, 5);
    if (lines.length < 3) {
      rep.sections.forEach(function (s) {
        var t = clip(s.title, 46);
        if (t && lines.length < 3 && lines.indexOf(t) < 0) lines.push(t);
      });
    }
    if (lines.length < 3) {
      var all = rep.sections.map(function (s) { return String(s.text).replace(/\n/g, " "); }).join(" ");
      all.split(/[.!?。]\s*/).forEach(function (sv) {
        var t = clip(plain(sv), 64);
        if (t.length > 14 && lines.length < 3 && lines.indexOf(t) < 0) lines.push(t);
      });
    }
    while (lines.length < 3) lines.push("캡틴 AI가 단계별로 검증해 정리한 결과입니다");
    return {
      label: "CAPTAIN AI · RESULT CARD",
      title: clip(plain((run && run.understanding && run.understanding.goal) || (run && run.task) || "캡틴 AI"), 54),
      task: clip(plain((run && run.task) || ""), 66),
      lines: lines.slice(0, 5),
      score: rep.score, date: ymd(new Date()),
      brand: "MoneyArchiveLab",
      foot: "© 2026 MoneyArchiveLab · 장평세",
      rights: RIGHTS
    };
  }

  /* ── ⑤ PDF 보고서 어댑터 — 조판만 하고, 실행이 끝나면 화면이 A4 보기를 연다(0원·0.1초) ── */
  Adapters.register({
    id: "pdf", kind: "data", label: "PDF 보고서",
    note: "지금까지의 결과를 A4 보고서(제목·메타·표·본문·권리 푸터)로 조판해 인쇄·PDF 저장 화면을 엽니다.",
    call: async function (ctx) {
      var t0 = Date.now();
      var m = reportModel(ctx.run, ctx.task);
      ctx.run.export = { kind: "pdf", model: m, at: Date.now() };
      var text = [
        "## 📄 PDF 보고서 — 조판 완료", "",
        "- 표지 제목: **" + m.title + "**",
        "- 섹션 " + m.sections.length + "개 · 메타 " + m.meta.length + "항목 · 표 " + (m.table ? m.table.head.length + "열 × " + m.table.rows.length + "행" : "없음"),
        "- 판형: A4 세로 · 인쇄 여백 14mm · 푸터 `ⓒ 2026 MoneyArchiveLab`",
        "- 결과 카드의 **📄 PDF** 버튼으로 언제든 다시 열 수 있습니다. 브라우저 인쇄 창에서 \"PDF로 저장\"을 고르면 파일이 됩니다."
      ].join("\n");
      return { text: text, data: m, engine: { provider: "pdf", model: "a4", label: "PDF", ms: Date.now() - t0 }, verified: true, failmsg: "" };
    }
  });

  /* ── ⑥ 고해상도 PNG 카드 어댑터 — 1080×1350 캔버스 조판 ── */
  Adapters.register({
    id: "image", kind: "data", label: "PNG 이미지 카드",
    note: "결과를 1080×1350 프리미엄 카드로 그려 미리보기와 PNG 저장을 엽니다(엔진 호출 0회).",
    call: async function (ctx) {
      var t0 = Date.now();
      var m = cardModel(ctx.run, ctx.task);
      ctx.run.export = { kind: "png", model: m, at: Date.now() };
      var text = [
        "## 🖼️ 고해상도 PNG 카드 — 조판 완료", "",
        "- 판형: **1080 × 1350 (4:5)** · 딥네이비 + 골드 프리미엄",
        "- 제목: " + m.title,
        "- 핵심 " + m.lines.length + "줄" + m.lines.map(function (l) { return "\n  - " + l; }).join(""),
        "- 결과 카드의 **🖼️ PNG** 버튼으로 다시 열고 저장할 수 있습니다."
      ].join("\n");
      return { text: text, data: m, engine: { provider: "image", model: "1080x1350", label: "카드", ms: Date.now() - t0 }, verified: true, failmsg: "" };
    }
  });

  /* ── ⑦ GitHub 파일 커밋·이슈 — 관리자 모드 + 이 탭의 PAT, 매번 승인 게이트 ── */
  function ghAdmOn() { try { return !!(document.body && document.body.classList.contains("adm-ok")); } catch (e) { return false; } }
  function ghReady() { return ghAdmOn() && !!patGet(); }

  function ghParse(step) {
    var t = String((step && step.instruction) || "");
    var o = { repo: "", path: "", message: "", content: "", mode: "file", title: "", body: "", branch: "" };
    var given = (step && step.gh) || null;
    if (given) { for (var k in given) { if (given[k] != null && String(given[k]) !== "") o[k] = String(given[k]); } }
    function grab(re) { var m = t.match(re); return m ? String(m[1]).trim() : ""; }
    if (!o.repo) o.repo = grab(/(?:repo|저장소)\s*[:：=]\s*([A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+)/) || grab(/\b([A-Za-z0-9][A-Za-z0-9_.-]*\/[A-Za-z0-9][A-Za-z0-9_.-]*)\b/);
    if (!o.path) o.path = grab(/(?:path|경로|파일)\s*[:：=]\s*([^\s,，;:)]+)/);
    if (!o.message) o.message = grab(/(?:message|커밋\s*메시지|메시지|commit)\s*[:：=]\s*(.+)/);
    if (!o.branch) o.branch = grab(/(?:branch|브랜치)\s*[:：=]\s*([^\s,]+)/);
    if (!o.content) {
      var fence = t.match(/```[A-Za-z0-9_+-]*\n?([\s\S]*?)```/);
      if (fence) o.content = fence[1].replace(/\n$/, "");
    }
    if (!o.content) o.content = grab(/(?:content|내용|본문)\s*[:：=]\s*([\s\S]+)$/);
    if (!o.title) o.title = grab(/(?:제목|title)\s*[:：=]\s*(.+)/);
    if (o.mode === "issue" && !o.body) o.body = o.content || grab(/(?:본문|body)\s*[:：=]\s*([\s\S]+)$/);
    if (/이슈|issue/i.test(t) && !o.path) o.mode = "issue";
    if (o.mode === "issue" && !o.title) o.title = clip(o.message || plain(t.split("\n")[0]), 80);
    return o;
  }

  function b64utf8(s) {
    try { return btoa(unescape(encodeURIComponent(String(s)))); }
    catch (e) { throw fail("b64", "내용을 인코딩하지 못했습니다(크기·문자 확인)."); }
  }
  function ghApi(method, path, body) {
    return fetch("https://api.github.com" + path, {
      method: method,
      headers: {
        "Authorization": "Bearer " + patGet(),
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json"
      },
      body: body ? JSON.stringify(body) : undefined
    }).then(function (r) {
      return r.text().then(function (txt) {
        var j = null;
        try { j = JSON.parse(txt); } catch (e) {}
        return { status: r.status, ok: r.ok, json: j, text: txt };
      });
    });
  }
  function ghWhy(st) {
    if (st === 401) return "PAT가 만료됐거나 잘못됐습니다 — 관리자 모드에서 다시 연결하세요";
    if (st === 403) return "PAT 권한이 모자라거나 API 한도입니다(Contents·Issues 쓰기 권한 필요)";
    if (st === 404) return "저장소·경로를 찾지 못했습니다(PAT의 저장소 선택과 이름 확인)";
    if (st === 409) return "다른 곳에서 먼저 바뀌었습니다(sha 충돌) — 다시 실행하면 최신 위에 커밋합니다";
    if (st === 422) return "GitHub가 내용을 거부했습니다(경로·인코딩·크기 확인)";
    return "HTTP " + st;
  }

  Adapters.register({
    id: "github.write", kind: "remote", label: "GitHub 파일 커밋·이슈",
    note: "관리자 모드 + 이 탭의 PAT 일 때만. 승인 게이트에서 repo·path·커밋 메시지를 확인한 뒤 Contents API 로 기록합니다.",
    call: async function (ctx) {
      var t0 = Date.now();
      var eng = { provider: "github", model: "contents", label: "GitHub", ms: 0 };
      var g = ghParse(ctx.step);
      function out(title, lines, ok, why) {
        eng.ms = Date.now() - t0;
        return { text: ["### " + title, ""].concat(lines).join("\n"), engine: eng, verified: !!ok, failmsg: why || "" };
      }
      if (!ghReady()) {
        return out("🐙 GitHub 쓰기가 잠겨 있습니다", [
          "- 이 단계는 **관리자 모드**에서 PAT 를 연결했을 때만 실행됩니다(일반 화면에는 보이지 않습니다).",
          "- 여는 법: 로고를 2.5초 안에 5번 탭(또는 주소 뒤 `?adm=1`) → 관리자 암호 → 🤖 자율 에이전트 → 🔐 GitHub 연결.",
          "- 잠금 상태에서는 **아무것도 GitHub 에 쓰지 않았습니다**."
        ], false, "관리자 모드·PAT 필요");
      }
      if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(g.repo)) {
        return out("🐙 커밋을 시작하지 않았습니다 — 저장소가 없습니다", [
          "- `repo: 소유자/저장소` 형식으로 적어 주세요(예: `repo: wewinjps/captain-ai`).",
          "- 그래도 안 되면 관리자 모드의 🐙 GitHub 칸에서 직접 채워 실행하세요."
        ], false, "repo 누락");
      }
      if (g.mode !== "issue") {
        if (!g.path) return out("🐙 커밋을 시작하지 않았습니다 — 경로가 없습니다", ["- `path: 폴더/파일.md` 처럼 저장소 안 경로를 적어 주세요."], false, "path 누락");
        if (!String(g.content || "").trim()) return out("🐙 커밋을 시작하지 않았습니다 — 내용이 없습니다", ["- `content:` 뒤에 올릴 본문을 적거나 코드블록으로 넣어 주세요."], false, "content 누락");
        if (String(g.content).length > 120000) return out("🐙 커밋을 시작하지 않았습니다 — 내용이 너무 큽니다", ["- GitHub Contents API 는 한 번에 1MB 까지입니다. 이 앱은 안전하게 120KB 로 제한합니다."], false, "내용 초과");
        var secHit = SECRETS.filter(function (p) { return has(p.re, g.content); });
        if (secHit.length) {
          return out("🐙 커밋을 멈췄습니다 — 비밀값이 들어 있습니다", [
            "- 내용에서 " + secHit.map(function (p) { return p.label; }).join(" · ") + " 로 보이는 값이 발견됐습니다.",
            "- 저장소는 공개될 수 있습니다. 키를 빼고 다시 실행하세요. (아무것도 올리지 않았습니다)"
          ], false, "비밀값 포함");
        }
      }

      try {
        var meta = await ghApi("GET", "/repos/" + g.repo);
        if (!meta.ok) return out("🐙 저장소를 읽지 못했습니다", ["- 사유: " + ghWhy(meta.status), "- 응답: " + clip(plain(meta.text), 160)], false, ghWhy(meta.status));
        var branch = g.branch || (meta.json && meta.json.default_branch) || "main";

        if (g.mode === "issue") {
          var title = clip(String(g.title || "").trim(), 120) || "캡틴 AI 보고";
          var body = String(g.body || g.content || "").trim() || "(본문 없음)";
          var ir = await ghApi("POST", "/repos/" + g.repo + "/issues", { title: title, body: body });
          if (!ir.ok) return out("🐙 이슈를 만들지 못했습니다", ["- 사유: " + ghWhy(ir.status), "- 응답: " + clip(plain(ir.text), 160)], false, ghWhy(ir.status));
          return out("🐙 GitHub 이슈 생성 — 완료", [
            "- 저장소: `" + g.repo + "`",
            "- 이슈: " + title,
            "- 주소: " + ((ir.json && ir.json.html_url) || "(응답에 주소 없음)"),
            "- 이 실행은 승인 게이트를 거쳤습니다."
          ], true, "");
        }

        var cur = await ghApi("GET", "/repos/" + g.repo + "/contents/" + encodeURI(g.path) + "?ref=" + encodeURIComponent(branch));
        var sha = "";
        if (cur.ok && cur.json && cur.json.sha) sha = cur.json.sha;
        else if (cur.status !== 404) {
          return out("🐙 기존 파일을 확인하지 못했습니다", ["- 경로: `" + g.path + "`", "- 사유: " + ghWhy(cur.status)], false, ghWhy(cur.status));
        }
        var msg = clip(String(g.message || "").trim(), 200) || "docs: 캡틴 AI 보고서";
        var payload = { message: msg, content: b64utf8(g.content), branch: branch };
        if (sha) payload.sha = sha;
        var put = await ghApi("PUT", "/repos/" + g.repo + "/contents/" + encodeURI(g.path), payload);
        if (!put.ok) return out("🐙 커밋하지 못했습니다", [
          "- 저장소: `" + g.repo + "` · 경로: `" + g.path + "` · 브랜치: `" + branch + "`",
          "- 사유: " + ghWhy(put.status),
          "- 응답: " + clip(plain(put.text), 160)
        ], false, ghWhy(put.status));
        return out("🐙 GitHub 파일 커밋 — 완료", [
          "- 저장소: `" + g.repo + "` · 브랜치 `" + branch + "`",
          "- 경로: `" + g.path + "`" + (sha ? " (기존 파일 갱신)" : " (새 파일)"),
          "- 커밋: " + ((put.json && put.json.commit && put.json.commit.sha) || "").slice(0, 7) + " · " + msg,
          "- 주소: " + ((put.json && put.json.commit && put.json.commit.html_url) || "https://github.com/" + g.repo),
          "- 이 실행은 승인 게이트를 거쳤습니다."
        ], true, "");
      } catch (e) {
        if (e && e.kind === "aborted") throw e;
        return out("🐙 GitHub 연결 실패", ["- 사유: " + ((e && e.message) || "네트워크"), "- 잠시 뒤 다시 실행하거나 관리자 모드에서 PAT 를 다시 연결하세요."], false, "네트워크");
      }
    }
  });

  /* ── ③ 외부 웹훅 슬롯 — 주소만 등록하면 계획에서 부를 수 있다 ── */
  Adapters.register({
    id: "webhook", kind: "remote", label: "외부 웹훅(등록형)",
    note: "CaptainAdapters.setWebhook(이름, https 주소)로 등록한 곳에 요청을 보냅니다.",
    call: async function (ctx) {
      var t0 = Date.now();
      var hooks = Adapters.webhooks();
      var names = Object.keys(hooks);
      var want = (ctx.step && (ctx.step.hook || ctx.step.hookName)) || names[0] || "";
      if (!want || !hooks[want]) {
        return {
          text: "### 🔌 외부 웹훅이 아직 연결되지 않았습니다\n\n- 이 단계는 외부 도구(웹훅·MCP) 호출입니다.\n- 주소를 한 줄 등록하면 다음 실행부터 이 단계가 실제로 나갑니다: `CaptainAdapters.setWebhook(\"이름\", \"https://…\")`\n- 등록 전까지는 아래 지시만 남겨 둡니다: " + clip(ctx.step.instruction, 400),
          engine: { provider: "webhook", model: "none", label: "웹훅", ms: Date.now() - t0 }, verified: false, failmsg: "웹훅 미등록"
        };
      }
      try {
        var res = await fetch(hooks[want], {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ source: "captain-ai/agent", task: ctx.task, step: ctx.step.title, instruction: ctx.step.instruction, at: new Date().toISOString() })
        });
        var body = await res.text();
        var ok = res.ok;
        return {
          text: "### 🔌 웹훅 실행 — " + want + "\n\n- 응답: HTTP " + res.status + (ok ? " (정상)" : " (실패)") + "\n- 남은 지시: " + clip(ctx.step.instruction, 300) + "\n\n```\n" + clip(body, 800) + "\n```",
          engine: { provider: "webhook", model: want, label: "웹훅", ms: Date.now() - t0 }, verified: ok, failmsg: ok ? "" : "웹훅 응답 HTTP " + res.status
        };
      } catch (e) {
        return { text: "### 🔌 웹훅 연결 실패 — " + want + "\n\n- 사유: " + ((e && e.message) || "네트워크") + "\n- 이 단계는 나중에 다시 실행해야 합니다.", engine: { provider: "webhook", model: want, label: "웹훅", ms: Date.now() - t0 }, verified: false, failmsg: "웹훅 연결 실패" };
      }
    }
  });

  /* ── ④ 이관 카드 — 앱이 직접 할 수 없는 일(브라우저 조작·로그인·결제)을 정직하게 넘긴다 ── */
  Adapters.register({
    id: "handoff", kind: "handoff", label: "나이트호크·피클 이관",
    note: "정적 웹앱은 브라우저 자동화·결제를 대신할 수 없습니다. 실행 대신 지시서를 만듭니다.",
    call: async function (ctx) {
      var t0 = Date.now();
      var lines = [
        "### 🤝 이관 카드 — " + (ctx.step.title || "실행"),
        "",
        "- **왜 여기서 끝낼 수 없나**: 정적 웹앱은 다른 사이트에 로그인하거나 결제·게시를 대신할 수 없습니다. 그래서 실행하지 않고 지시서만 만듭니다.",
        "- **넘길 지시**: " + (ctx.step.instruction || ctx.step.title || ""),
        "- **맡길 곳**: 나이트호크 커맨드 센터(정해진 자동 업무) 또는 피클(대화로 처리)",
        "- **실행 전 확인**: 되돌리기 어려운 동작이므로 한 번 더 승인한 뒤 진행하세요.",
        "- **끝났는지 확인할 것**: " + (ctx.step.output ? String(ctx.step.output).slice(0, 200) : "실행 결과 화면·확인 메일"),
        ""
      ];
      if (ctx.understanding && ctx.understanding.risks && ctx.understanding.risks.length) {
        lines.push("- **함께 볼 위험**: " + ctx.understanding.risks.slice(0, 4).join(" · "));
      }
      return { text: lines.join("\n"), engine: { provider: "handoff", model: "card", label: "이관", ms: Date.now() - t0 }, verified: true, failmsg: "" };
    }
  });

  /* ═══════════════════════════ 3. 무료 엔진 호출 ═══════════════════════════
     앱이 이미 쓰는 엔진(ensAskDirect)에 그대로 물어본다. 이 파일은 키를 모른다. */
  function bridge() { return window.CaptainBridge || null; }
  function engineLabels() { var b = bridge(); return (b && b.labels) || {}; }
  function engineName(p) {
    var extra = { nighthawk: "나이트호크", handoff: "이관", webhook: "웹훅", pollinations: "무키 백업", pdf: "PDF", image: "카드", github: "GitHub" };
    var l = engineLabels();
    return l[p] || extra[p] || p || "엔진";
  }

  /* 엔진 쿨다운 — 402(한도)·429(한도)·401/403(키)으로 막힌 엔진은 90초간 다시 부르지 않는다.
     키가 하나도 없을 때 무키 백업만으로 4단계를 도는 동안 같은 오류를 수십 번 반복하는 것을 막는다. */
  var COOL = {};
  function coolDown(p) { COOL[p] = Date.now() + 90000; }
  function cooling(p) { return COOL[p] && COOL[p] > Date.now(); }
  function coolingMsg() {
    var left = 999;
    Object.keys(COOL).forEach(function (k) { if (COOL[k] > Date.now()) left = Math.min(left, Math.ceil((COOL[k] - Date.now()) / 1000)); });
    return "무료 엔진이 한도(429)·권한(401/402)으로 막혀 잠시 쉬는 중입니다" + (left < 999 ? " — 약 " + left + "초 뒤 다시 되거나, 왼쪽 ☰ > 설정에서 Gemini 무료 키 하나를 넣으면 바로 돕니다" : "") + ".";
  }

  async function aiCall(opts, ctx) {
    var b = bridge();
    if (!b || typeof b.ask !== "function") {
      throw fail("no_bridge", "앱 엔진 연결을 찾지 못했어요. 페이지를 새로고침해 주세요.");
    }
    var provs = ((typeof b.available === "function" ? b.available() : []) || []).filter(function (p) { return !cooling(p); });
    if (!provs.length) throw fail("cooling", coolingMsg());
    var order = provs.slice();
    if (opts.prefer && order.indexOf(opts.prefer) >= 0) {
      order = [opts.prefer].concat(order.filter(function (p) { return p !== opts.prefer; }));
    }
    var budget = Math.max(1, opts.budget || 4);
    var tries = [];
    var lastDetail = "";
    for (var i = 0; i < order.length; i++) {
      var p = order[i];
      var models = (typeof b.models === "function" ? b.models(p) : []) || [];
      var list = models.slice(0, opts.modelsPerProv || 2);
      for (var j = 0; j < list.length; j++) {
        if (tries.length >= budget) break;
        if (ctx && ctx.run && ctx.run.stop) throw abortErr();
        var t0 = Date.now(), r = null;
        try {
          r = await b.ask({
            id: "agent-" + (ctx && ctx.step ? ctx.step.idx : 0),
            provider: p, model: list[j], system: opts.system, messages: opts.messages,
            max_tokens: opts.maxTokens || 1400, timeout_ms: opts.timeoutMs || 22000
          });
        } catch (e) { r = { ok: false, detail: (e && e.message) || "연결 실패" }; }
        var ms = Date.now() - t0;
        var ok = !!(r && r.ok && String(r.text || "").trim());
        tries.push({ provider: p, model: list[j], ok: ok, ms: ms, detail: (r && r.detail) || "", status: r && r.status });
        if (ok) return { text: String(r.text).trim(), provider: p, model: (r.model || list[j]), ms: ms, tries: tries };
        lastDetail = (r && (r.detail || (r.status ? "HTTP " + r.status : ""))) || "응답 없음";
        if (r && (r.status === 401 || r.status === 402 || r.status === 403 || r.status === 429)) {
          coolDown(p);
          break;   // 한도·키 문제면 그 엔진은 건너뛰고 다음 엔진·다음 모델로
        }
      }
      if (tries.length >= budget) break;
    }
    throw fail("no_answer", "무료 엔진이 응답하지 않았어요." + (lastDetail ? " (" + lastDetail + ")" : ""), { tries: tries });
  }
  function triesNote(tries) {
    if (!tries || tries.length < 2) return "";
    return tries.length + "회 시도";
  }

  /* ═══════════════════════════ 4. 프롬프트 ═══════════════════════════ */
  var SYS_UNDERSTAND = [
    "너는 '캡틴 AI 자율 에이전트' 1단계 「이해」 담당이다.",
    "사용자의 작업 요청 하나를 읽고 목표·산출물·제약·위험을 구조화해 JSON 객체 하나만 출력한다.",
    "규칙:",
    "1) 설명·인사·코드펜스 없이 JSON 만 출력한다.",
    "2) 확인할 수 없는 사실은 추측하지 말고 risks 에 적는다.",
    "3) 6대 절대요건(최상급 품질 / 비용 0원 / 속전속결 / 법적 책임 0건 / 최고 보안 / 권리 귀속)을 constraints 에서 반드시 검토한다.",
    "4) 되돌리기 어려운 일(결제·송금·외부 게시·계정·비밀번호·개인정보 전송·삭제)이 필요하면 needsApproval 을 true 로 둔다.",
    "출력 형식:",
    '{"goal":"한 문장","deliverable":"완성되면 남는 것","constraints":["..."],"risks":["..."],"needsApproval":false,"approvalReasons":[],"keywords":["..."]}'
  ].join("\n");

  var SYS_PLAN = [
    "너는 '캡틴 AI 자율 에이전트' 2단계 「계획」 담당이다.",
    "1단계 이해 결과를 받아 2~5개 실행 단계로 나눈 JSON 객체 하나만 출력한다.",
    "어댑터는 다음 8개만 쓴다.",
    "- ai: 글쓰기·요약·분석·검수·문구·계획서처럼 이 앱 안에서 바로 되는 일",
    "- nighthawk: 나이트호크 현황·엔진·큐를 읽는 일",
    "- handoff: 실제 브라우저 조작·로그인·결제·게시처럼 이 앱이 직접 할 수 없는 일(지시서만 만든다)",
    "- webhook: 사용자가 등록한 외부 훅 호출",
    "- pdf: 결과를 A4 보고서로 내보내는 마지막 단계(엔진 호출 없음). 보고서·PDF·인쇄·문서 저장 요청이면 결과가 다 나온 뒤에 둔다.",
    "- image: 결과를 1080x1350 이미지 카드(PNG)로 만드는 마지막 단계(엔진 호출 없음). 카드·포스터·이미지·썸네일 요청이면 결과가 다 나온 뒤에 둔다.",
    "- github.write: 관리자 모드 PAT 가 있을 때만 쓰는 GitHub 파일 커밋·이슈. instruction 에 repo: 소유자/저장소, path: 경로, message: 커밋 메시지, content: 본문 을 반드시 적고 approval 을 true 로 둔다.",
    "규칙:",
    "1) 설명·코드펜스 없이 JSON 만 출력한다.",
    "2) 결제·송금·외부 게시·계정·개인정보 전송·삭제가 걸린 단계는 adapter 를 handoff 로 두고 approval 을 true 로 한다.",
    "3) 각 단계는 앞 단계 결과를 이어받는다. 마지막 단계는 스스로 검수 가능한 결과물이어야 한다.",
    "4) instruction 은 다음 모델이 바로 실행할 수 있게 한국어로 구체적으로 쓴다.",
    "출력 형식:",
    '{"steps":[{"title":"...","adapter":"ai","instruction":"...","output":"...","approval":false}]}'
  ].join("\n");

  var SYS_RUN = [
    "너는 '캡틴 AI 자율 에이전트' 3단계 「실행」 담당이다. 주어진 단계 지시를 실제 결과물로 만든다.",
    "규칙:",
    "1) 한국어로, 사용자가 바로 쓰거나 보낼 수 있는 형태로 쓴다.",
    "2) 앞 단계 결과가 있으면 이어받고 같은 설명을 반복하지 않는다.",
    "3) 확인되지 않은 숫자·가격·날짜·법령은 만들지 않는다. 필요한 값은 [확인 필요: …] 로 남긴다.",
    "4) 인사·서론·메타 설명(\"제가 도와드리겠습니다\") 없이 결과물만 쓴다.",
    "5) 마크다운을 쓴다(제목 ##, 목록 -, 굵게 **). 표는 값이 3개 이상일 때만 쓴다.",
    "6) 원금 보장·확정 수익·완치·1등 보장처럼 보증하는 표현은 쓰지 않는다."
  ].join("\n");

  /* 응답에서 JSON만 꺼낸다(코드펜스·설명이 섞여도). */
  function pickJson(text) {
    var s = String(text || "");
    var cands = [];
    var fence = s.match(/```(?:json)?\s*([\s\S]*?)```/i);
    if (fence) cands.push(fence[1]);
    cands.push(s);
    for (var i = 0; i < cands.length; i++) {
      var c = cands[i];
      var a = c.indexOf("{"), z = c.lastIndexOf("}");
      if (a < 0 || z <= a) continue;
      var body = c.slice(a, z + 1).replace(/[\u201c\u201d]/g, '"').replace(/,\s*([}\]])/g, "$1");
      try { return JSON.parse(body); } catch (e) { /* 다음 후보 */ }
    }
    return null;
  }
  function strList(v, max, len) {
    if (!Array.isArray(v)) return [];
    return v.filter(function (x) { return typeof x === "string" && x.trim(); })
      .slice(0, max).map(function (x) { return clip(x.trim(), len || 120); });
  }

  /* ═══════════════════════════ 5. 6단계 루프 ═══════════════════════════ */

  /* 작업 히스토리(localStorage) — 계획·로그·결과물을 남겨 다시 보거나 1클릭 재실행 */
  var HIST_MAX = 8;
  function histList() { var l = lsGet(K.hist, []); return Array.isArray(l) ? l.filter(function (x) { return x && x.id; }) : []; }
  function histSave(rec) {
    var l = histList().filter(function (x) { return x.id !== rec.id; });
    l.unshift(rec);
    lsSet(K.hist, l.slice(0, HIST_MAX));
  }
  function histGet(id) { return histList().filter(function (x) { return x.id === id; })[0] || null; }
  function histDrop(id) { lsSet(K.hist, histList().filter(function (x) { return x.id !== id; })); }
  function histClear() { lsSet(K.hist, []); }

  function fallbackUnderstanding(task, why) {
    var risk = risksIn(task);
    return {
      goal: clip(task, 120) || "요청 처리",
      deliverable: "요청에 대한 결과물",
      constraints: ["요청에 담긴 조건 그대로", "한국어 결과물"],
      risks: risk.length ? risk.map(function (r) { return r.label + " 포함" }) : ["AI 응답을 받지 못해 기본 해석으로 진행"],
      needsApproval: risk.length > 0,
      approvalReasons: risk.map(function (r) { return r.label; }),
      keywords: [],
      fallback: true, why: why || ""
    };
  }
  function normalizeUnder(j, task) {
    if (!j || typeof j !== "object") return null;
    var goal = typeof j.goal === "string" && j.goal.trim() ? clip(j.goal.trim(), 160) : "";
    if (!goal) return null;
    return {
      goal: goal,
      deliverable: clip(String(j.deliverable || "").trim(), 160),
      constraints: strList(j.constraints, 8, 100),
      risks: strList(j.risks, 6, 140),
      needsApproval: !!j.needsApproval,
      approvalReasons: strList(j.approvalReasons, 5, 80),
      keywords: strList(j.keywords, 8, 40),
      fallback: false
    };
  }
  function normalizePlan(j, task, under) {
    var raw = j && Array.isArray(j.steps) ? j.steps : null;
    if (!raw || !raw.length) return null;
    var steps = [];
    raw.slice(0, MAX_STEPS).forEach(function (s, i) {
      if (!s || typeof s !== "object") return;
      var title = clip(String(s.title || "").trim(), 90) || ("단계 " + (i + 1));
      var adapter = String(s.adapter || "ai").toLowerCase();
      if (["ai", "nighthawk", "nighthawk.command", "handoff", "webhook", "pdf", "report", "image", "github.write"].indexOf(adapter) < 0) adapter = "ai";
      var instruction = clip(String(s.instruction || title).trim(), 900);
      var rk = risksIn(title + " " + instruction);
      if (rk.length && adapter === "ai") adapter = "handoff";   // 되돌리기 어려운 일은 앱이 직접 하지 않는다
      steps.push({
        idx: i, title: title, adapter: adapter, instruction: instruction,
        output: clip(String(s.output || "").trim(), 140),
        approval: !!s.approval || rk.length > 0,
        risks: rk.map(function (r) { return r.label; })
      });
    });
    if (!steps.length) return null;
    if (steps.length < 2) {
      steps.push({ idx: steps.length, title: "결과 검수", adapter: "ai", instruction: "앞 단계 결과를 검수한다: 빠진 조건, 확인되지 않은 숫자, 법적 위험 표현, 바로 쓸 수 있는지.", output: "검수 의견", approval: false, risks: [] });
    }
    return { steps: steps };
  }

  async function phaseUnderstand(run) {
    var last = null;
    for (var i = 0; i < 2; i++) {
      var ask = "작업 요청: " + run.task;
      if (i) ask += "\n\n(앞선 답이 JSON 형식이 아니었다. 아래 형식의 JSON 객체 하나만, 다른 글자 없이 출력한다.)";
      var r = await aiCall({
        system: SYS_UNDERSTAND,
        messages: [{ role: "user", content: ask }],
        maxTokens: 700, timeoutMs: 20000, budget: 3, modelsPerProv: 1
      }, { run: run, step: null });
      last = r;
      var j = normalizeUnder(pickJson(r.text), run.task);
      if (j) return { under: j, engine: r, parsed: true };
    }
    return { under: null, engine: last, parsed: false };
  }
  async function phasePlan(run, under) {
    var info = {
      task: run.task,
      goal: under.goal,
      deliverable: under.deliverable,
      constraints: under.constraints,
      risks: under.risks,
      needsApproval: under.needsApproval
    };
    var last = null;
    for (var i = 0; i < 2; i++) {
      var content = "이해 결과:\n" + JSON.stringify(info) + "\n\n이 요청을 2~5단계 계획으로 나눠 JSON 으로만 답한다.";
      if (i) content += "\n\n(앞선 답을 JSON 으로 읽지 못했다. {" + '"steps":[…]' + "} 형태의 JSON 객체 하나만 출력한다.)";
      var r = await aiCall({
        system: SYS_PLAN, messages: [{ role: "user", content: content }],
        maxTokens: 1100, timeoutMs: 22000, budget: 3, modelsPerProv: 1
      }, { run: run, step: null });
      last = r;
      var p = normalizePlan(pickJson(r.text), run.task, under);
      if (p) return { plan: p, engine: r, parsed: true };
    }
    return { plan: null, engine: last, parsed: false };
  }

  function stepSystem(run, step) {
    var lines = [SYS_RUN, "", "[이번 작업] " + run.task];
    if (run.understanding) {
      lines.push("[목표] " + run.understanding.goal);
      if (run.understanding.deliverable) lines.push("[산출물] " + run.understanding.deliverable);
      if (run.understanding.constraints.length) lines.push("[지켜야 할 조건] " + run.understanding.constraints.join(" · "));
    }
    if (step.risks && step.risks.length) {
      lines.push("[주의] 이 단계는 " + step.risks.join("·") + " 가 걸린 일입니다. 실제 실행은 하지 말고, 사용자가 실행할 수 있는 문안·절차로만 씁니다.");
    }
    /* 대가성·면책 — 결과물 성격에 맞춰 문구를 넣게 한다(법적 책임 0건 요건). */
    var hay = String(run.task || "") + " " + String(step.instruction || "") + " " + String(step.title || "");
    if (/(쿠 팡|쿠팡|파트너스|제휴|어필리에이트|추천\s*코드|리퍼럴|프로모션|홍보|릴스|캡션|상품\s*링크)/.test(hay)) {
      lines.push("[대가성 고지] 이 결과물은 상품·서비스 링크나 추천 코드를 포함할 수 있습니다. 끝에 '이 글은 제휴·추천 링크를 포함하며, 구매 시 일정 수수료를 받을 수 있습니다' 취지의 고지를 한 줄 넣습니다.");
    }
    if (/(투자|주식|대출|보험|세금|연말정산|의료|진단|치료|소송|법률|지원금|공모전)/.test(hay)) {
      lines.push("[면책] 이 주제는 전문가 확인이 필요한 영역입니다. 결과물 끝에 '이 내용은 일반 정보이며, 결정 전 공식 안내나 전문가 확인이 필요합니다' 취지의 한 줄을 넣습니다. 확정 수익·당선·합격을 보장하는 표현은 쓸 수 없습니다.");
    }
    return lines.join("\n");
  }
  function stepPrompt(run, step, repair) {
    var parts = [];
    if (run.results.length) {
      var prev = run.results.filter(function (x) { return x && x.text; });
      if (prev.length) {
        parts.push("[앞 단계 결과]");
        prev.slice(-2).forEach(function (x) {
          parts.push("· " + x.title + "\n" + clip(maskText(x.text).text, 2600));
        });
        parts.push("");
      }
    }
    parts.push("[이번 단계] " + step.title);
    parts.push("[지시] " + step.instruction);
    if (step.output) parts.push("[남겨야 할 결과물] " + step.output);
    if (repair && repair.hint) {
      parts.push("");
      parts.push("[보완 지시] 이전 결과는 품질 게이트에서 " + repair.score + "점이었다. 감점 사유: " + repair.hint + ". 같은 실수를 반복하지 말고 다시 쓴다.");
      if (repair.prev) parts.push("[이전 결과 — 고쳐서 다시 쓴다]\n" + clip(repair.prev, 1400));
    }
    return parts.join("\n");
  }

  var REGEN = {
    id: "ai", kind: "ai", label: "무료 AI 앙상블",
    call: async function (ctx) {
      var r = await aiCall({
        system: stepSystem(ctx.run, ctx.step),
        messages: [{ role: "user", content: stepPrompt(ctx.run, ctx.step, ctx.repair) }],
        maxTokens: 2200, timeoutMs: 26000, budget: 4, modelsPerProv: 2,
        prefer: ctx.prefer
      }, ctx);
      return { text: r.text, engine: { provider: r.provider, model: r.model, label: engineName(r.provider), ms: r.ms }, tries: r.tries, verified: true, failmsg: "" };
    }
  };
  Adapters.register(REGEN);

  function adapterOf(step) {
    var id = String(step && step.adapter || "ai").toLowerCase();
    if (id === "report") id = "pdf";            // report 는 pdf 의 별칭
    return Adapters.get(id) || REGEN;
  }

  /* ── 작업 로그 ── */
  function logRun(run, view, phase, kind, msg, meta, status) {
    var e = { t: Date.now(), phase: phase, kind: kind, msg: msg, meta: meta || "", status: status || "" };
    run.log.push(e);
    if (view && view.log) view.log(e);
    return e;
  }

  async function runAgent(task, view, ctl, preset) {
    var run = ctl || {};
    run.task = String(task || "").trim();
    run.started = Date.now();
    run.log = []; run.results = []; run.repairs = 0; run.engines = [];
    run.understanding = null; run.plan = null; run.score = 0; run.stop = false; run.halted = "";
    if (!run.task) throw fail("empty", "맡길 일을 먼저 적어 주세요.");
    var t0 = Date.now();

    /* ① 이해 */
    view.phase(1); view.progress(8);
    var under = null, uEngine = null;
    if (preset && preset.under) {
      under = preset.under;
      logRun(run, view, 1, "done", under.goal, "관제 프리셋 · 공개 상태 4종", "ok");
      view.under(under);
      view.progress(18);
    } else {
    logRun(run, view, 1, "phase", "요청을 해석합니다 — 목표·제약·위험", "", "run");
    try {
      var u = await phaseUnderstand(run);
      under = u.under; uEngine = u.engine;
      if (!under) {
        logRun(run, view, 6, "repair", "이해 결과를 JSON 으로 읽지 못했습니다 — 기본 해석으로 계속합니다", "", "warn");
      }
    } catch (e) {
      if (e && e.kind === "aborted") throw e;
      logRun(run, view, 6, "repair", "무료 엔진이 답하지 못했습니다 — 기본 해석으로 계속합니다", e.message || "", "warn");
    }
    if (!under) {
      under = fallbackUnderstanding(run.task);
      if (uEngine) {
        run.repairs++;
        run.engines.push(uEngine.provider);
        logRun(run, view, 1, "done", "기본 해석으로 정리했습니다: " + under.goal, engineName(uEngine.provider) + " · " + dur(uEngine.ms), "warn");
      } else {
        logRun(run, view, 1, "done", "기본 해석으로 정리했습니다: " + under.goal, "엔진 없음", "warn");
      }
    } else {
      run.engines.push(uEngine.provider);
      logRun(run, view, 1, "done", under.goal, engineName(uEngine.provider) + " · " + dur(uEngine.ms) + (triesNote(uEngine.tries) ? " · " + triesNote(uEngine.tries) : ""), "ok");
    }
    run.understanding = under;
    view.under(under);
    view.progress(18);
    }

    /* ② 계획 */
    view.phase(2);
    var plan = null;
    if (preset && preset.plan) {
      plan = preset.plan;
      logRun(run, view, 2, "done", plan.steps.length + "단계 관제 계획을 세웠습니다", "관제 프리셋", "ok");
      view.plan(plan);
      view.progress(26);
    } else {
    logRun(run, view, 2, "phase", "2~5단계 계획을 세웁니다", "", "run");
    try {
      var pl = await phasePlan(run, under);
      plan = pl.plan;
      if (plan) {
        run.engines.push(pl.engine.provider);
        logRun(run, view, 2, "done", plan.steps.length + "단계 계획을 세웠습니다", engineName(pl.engine.provider) + " · " + dur(pl.engine.ms), "ok");
      }
    } catch (e) {
      if (e && e.kind === "aborted") throw e;
      logRun(run, view, 6, "repair", "계획을 AI로 세우지 못해 한 단계로 진행합니다", e.message || "", "warn");
    }
    if (!plan) {
      var fbAdapter = risksIn(run.task).length ? "handoff" : "ai";
      plan = { steps: [
        { idx: 0, title: "요청 수행", adapter: fbAdapter, instruction: run.task, output: "결과물", approval: risksIn(run.task).length > 0, risks: risksIn(run.task).map(function (r) { return r.label; }) },
        { idx: 1, title: "결과 검수", adapter: "ai", instruction: "앞 결과에서 빠진 조건, 확인되지 않은 숫자, 법적 위험 표현을 점검하고 고친다.", output: "검수 의견", approval: false, risks: [] }
      ] };
      run.repairs++;
      logRun(run, view, 2, "done", "기본 계획 2단계로 진행합니다", "복구 모드", "warn");
    }
    run.plan = plan;
    view.plan(plan);
    view.progress(26);
    }

    /* ③④⑤ 단계별 실행 → 관찰 → 검증 (필요하면 ⑥ 복구) */
    var stepBase = 26, stepSpan = 50;
    for (var i = 0; i < plan.steps.length; i++) {
      if (run.stop) throw abortErr();
      view.progress(Math.round(stepBase + stepSpan * (i / plan.steps.length)));
      var rr = await execStep(run, view, plan.steps[i], i, under);
      if (rr.halted) { run.halted = rr.halted; view.stepState(i, "bad"); break; }
      if (rr.skipped) { view.stepState(i, "skip"); continue; }
      if (rr.out) {
        run.results.push({ title: plan.steps[i].title, text: rr.out.text, score: rr.sc.score, engine: rr.out.engine, hint: rr.hint || "" });
        view.stepState(i, "done", rr.sc.score);
      } else view.stepState(i, "bad");
      view.progress(Math.round(stepBase + stepSpan * ((i + 1) / plan.steps.length)));
    }

    /* ⑥ 자기 성찰 — 검증에서 남은 구멍이 있으면 스스로 보완 단계를 만들어 최대 2회 더 돈다 */
    for (var ref = 0; ref < 2 && !run.halted; ref++) {
      if (run.stop) throw abortErr();
      var weak = run.results.filter(function (x) { return x.score < GATE_SCORE; });
      var planned = plan.steps.filter(function (s) { return !s.skipped; }).length;
      if (!weak.length && planned - run.results.length <= 0) break;
      var hints = weak.map(function (w) { return w.title + "(" + (w.hint || "품질 미달") + ")"; });
      var title = weak.length ? "보완 " + (ref + 1) + " — 품질 미달 부분 다시 쓰기" : "보완 " + (ref + 1) + " — 못 한 단계 대신하기";
      var instr = weak.length
        ? "앞 결과 중 다음이 품질 게이트에 미달했다 → " + hints.join(" / ") + ". 이 부분만 다시 써서 완성본을 만들고, 부족했던 항목(분량·구조·확인된 값)을 채운다. 확인되지 않은 숫자는 [확인 필요]로 남긴다."
        : "실행하지 못한 단계가 있다. 지금까지 결과로 그 목표를 대신 달성할 수 있는 내용을 만들어 완성본에 붙인다.";
      var st = { idx: plan.steps.length, title: title, adapter: "ai", instruction: instr, output: "보완 결과", approval: false, risks: [], reflect: true };
      plan.steps.push(st);
      if (view.planAppend) view.planAppend(st, plan.steps.length - 1);
      view.phase(6);
      logRun(run, view, 6, "repair", "자기 성찰 — " + title, weak.length ? hints.length + "건 미달" : "빠진 단계", "warn");
      var rres = await execStep(run, view, st, plan.steps.length - 1, under);
      if (rres.halted) { run.halted = rres.halted; view.stepState(plan.steps.length - 1, "bad"); break; }
      if (rres.out) {
        run.results.push({ title: st.title, text: rres.out.text, score: rres.sc.score, engine: rres.out.engine, hint: rres.hint || "" });
        view.stepState(plan.steps.length - 1, "done", rres.sc.score);
      } else view.stepState(plan.steps.length - 1, "bad");
      view.progress(78 + (ref + 1) * 5);
    }

    /* 결과 정리 */
    view.phase(5);
    view.progress(92);
    var body = [];
    run.results.forEach(function (r) {
      body.push("## " + r.title);
      body.push("");
      body.push(maskText(r.text).text);
      body.push("");
    });
    if (run.halted) {
      body.push("> ⏸ " + run.halted);
      body.push("> 지금까지 만든 결과는 위에 그대로 남아 있습니다. 키를 넣은 뒤 다시 실행하면 이어서 완성합니다.");
      body.push("");
    }
    if (!body.length) {
      body.push("## 실행 결과가 없습니다");
      body.push("");
      body.push("무료 엔진이 응답하지 않았거나 모든 단계가 거절되었습니다. 왼쪽 ☰ › 설정에서 무료 키(Gemini·Groq)를 확인한 뒤 다시 실행해 주세요.");
    }
    var finalText = body.join("\n");
    var avg = run.results.length ? Math.round(run.results.reduce(function (n, r) { return n + r.score; }, 0) / run.results.length) : 0;
    run.score = avg;
    var uniq = [];
    run.engines.forEach(function (p) { if (uniq.indexOf(p) < 0) uniq.push(p); });
    var sum = {
      goal: under.goal,
      steps: plan.steps.length,
      done: run.results.length,
      skipped: plan.steps.filter(function (s) { return s.skipped; }).length,
      reflection: plan.steps.filter(function (s) { return s.reflect; }).length,
      engines: uniq.map(engineName),
      score: avg,
      repairs: run.repairs,
      ms: Date.now() - run.started
    };
    view.progress(100);
    if (view.finish) view.finish(avg >= GATE_SCORE); else view.phase(5);
    logRun(run, view, 5, "done", "마무리 — " + sum.done + "/" + sum.steps + "단계 완료 · 평균 " + avg + "점", "복구 " + run.repairs + "회 · " + dur(sum.ms), avg >= GATE_SCORE ? "ok" : "warn");
    run.summary = sum;
    run.finalText = finalText;
    view.output(finalText, sum);
    return { run: run, text: finalText, summary: sum };
  }

  /* 한 단계를 끝까지 — 승인 게이트 → 실행 → 관찰 → 검증 → (미달 시) 복구 재시도 */
  async function execStep(run, view, step, i, under) {
    view.stepState(i, "run");
    if (step.approval && !step.approved) {
      view.phase(3);
      var why = (step.risks && step.risks.length ? step.risks : ((under && under.approvalReasons) || [])).slice(0, 4);
      var gateNote = "";
      if (String(step.adapter).toLowerCase() === "github.write") {
        var g0 = ghParse(step);
        why = [
          "저장소: " + (g0.repo || "(지정 안 됨)"),
          "경로: " + (g0.mode === "issue" ? "(이슈 생성)" : (g0.path || "(지정 안 됨)")),
          (g0.mode === "issue" ? "이슈 제목: " : "커밋 메시지: ") + clip(g0.mode === "issue" ? (g0.title || "(지정 안 됨)") : (g0.message || "(지정 안 됨)"), 80),
          "내용: " + (g0.content ? String(g0.content).replace(/\s/g, "").length + "자" : "(없음)")
        ].concat(why).slice(0, 6);
        gateNote = "이 단계는 GitHub 저장소에 실제로 기록합니다 — 되돌리려면 커밋 되돌리기가 필요합니다.";
      }
      logRun(run, view, 3, "gate", "승인 게이트 — 「" + step.title + "」은(는) 되돌리기 어려운 단계입니다", (why.join(" · ") || "결제·게시·계정"), "warn");
      var ans = await view.gate({ step: step, why: why, note: gateNote, plain: !!gateNote });
      if (run.stop) throw abortErr();
      if (ans.action === "reject") {
        logRun(run, view, 3, "warn", "거절하셨습니다 — 「" + step.title + "」은(는) 실행하지 않고 건너뜁니다", "", "warn");
        step.skipped = true;
        return { skipped: true };
      }
      if (ans.action === "edit" && ans.text) {
        step.instruction = clip(ans.text, 900);
        logRun(run, view, 3, "done", "지시를 고쳐서 다시 진행합니다", clip(ans.text, 90), "ok");
      } else {
        logRun(run, view, 3, "done", "승인하셨습니다 — 다음 단계로 진행합니다", "", "ok");
      }
      step.approved = true;
    }

    var attempt = 0, out = null, sc = null, engineInfo = null, lastHint = "", lastProv = null;
    while (attempt <= MAX_REPAIR) {
      if (run.stop) throw abortErr();
      view.phase(3);
      var ad = adapterOf(step);
      if (attempt === 0) logRun(run, view, 3, "phase", "「" + step.title + "」 실행 — " + ad.label, "", "run");
      var t1 = Date.now();
      var res = null;
      try {
        res = await ad.call({
          run: run, step: step, task: run.task, understanding: under,
          attempt: attempt, repair: attempt ? { hint: lastHint, score: sc ? sc.score : 0, prev: out ? out.text : "" } : null,
          prefer: attempt && lastProv ? nextProvider(lastProv) : null
        });
      } catch (e) {
        if (e && e.kind === "aborted") throw e;
        if (e && e.kind === "cooling") {
          logRun(run, view, 6, "bad", "엔진이 막혀 이 단계를 멈춥니다 — " + e.message, "", "bad");
          return { halted: e.message };
        }
        res = { text: "", verified: false, failmsg: (e && e.message) || "실행 실패", engine: null };
      }
      var ms = Date.now() - t1;
      if (res.engine && res.engine.provider !== "handoff") lastProv = res.engine.provider;

      /* ④ 관찰 */
      view.phase(4);
      var clean = maskText(res.text);
      var obs = "결과 " + clean.text.replace(/\s/g, "").length + "자";
      if (res.engine) obs += " · " + (res.engine.label || res.engine.provider) + " " + dur(ms);
      if (clean.notes.length) obs += " · " + clean.notes.join(", ");
      logRun(run, view, 4, "obs", "관찰 — " + obs, res.tries ? triesNote(res.tries) : "", res.text ? "ok" : "bad");

      /* ⑤ 검증 — 100점 품질 게이트 */
      view.phase(5);
      sc = scoreAnswer(res.text);
      var passed = !!res.text && (step.adapter === "ai" ? sc.score >= GATE_SCORE : (res.verified !== false || sc.score >= 60));
      logRun(run, view, 5, passed ? "ok" : "bad",
        "검증 — " + sc.score + "/100 " + (passed ? "통과" : "미달"),
        lostPoints(sc).length ? "감점: " + lostPoints(sc).slice(0, 3).join(" · ") : "감점 없음",
        passed ? "ok" : "bad");
      if (passed) {
        out = { text: res.text, engine: res.engine };
        engineInfo = res.engine;
        if (res.engine && res.engine.provider !== "handoff") run.engines.push(res.engine.provider);
        return { out: out, sc: sc, hint: "" };
      }

      /* ⑥ 복구 */
      attempt++;
      run.repairs++;
      lastHint = (lostPoints(sc).join(" · ") || res.failmsg || "응답이 비었습니다");
      if (attempt > MAX_REPAIR) {
        logRun(run, view, 6, "bad", "복구 한도를 넘었습니다 — 이 단계는 실패로 남깁니다", lastHint, "bad");
        return { out: res.text ? { text: res.text, engine: res.engine } : null, sc: sc, hint: lastHint };
      }
      view.phase(6);
      var nextP = nextProvider(lastProv);
      var changed = !!(nextP && lastProv && nextP !== lastProv);
      logRun(run, view, 6, "repair",
        "복구 " + attempt + "/" + MAX_REPAIR + " — " + (changed ? engineName(nextP) + " 엔진으로 바꿔" : "같은 엔진에 지시를 보강해") + " 다시 실행합니다",
        lastHint, "warn");
      out = res.text ? { text: res.text, engine: res.engine } : out;
    }
    return { out: out, sc: sc, hint: lastHint };
  }

  /* ── 도구 자동 라우팅(Tool Router) — 요청을 보고 어떤 어댑터가 필요한지 스스로 고른다 ── */
  var TOOL_HINTS = [
    { id: "nighthawk", re: /(나이트\s*호크|나이트호크|현황\s*판|진단|정검|엔진\s*상태|큐|대기열|막힌\s*건|회차|자율\s*회차)/ },
    { id: "nighthawk.command", re: /(원격\s*실행|워크\s*플로|workflow|액션\s*실행|다시\s*돌려|회차\s*실행|dispatch)/ },
    { id: "handoff", re: /(로그인|업로드|결제|송금|게시|접수|본인\s*인증|캐프챠|브라우저|화면\s*조작)/ },
    { id: "pdf", re: /(pdf|PDF|보고서|리포트|인쇄|출력물|문서로\s*(만들|저장|내보)|A4)/ },
    { id: "image", re: /(이미지|카드|포스터|배너|썸네일|png|PNG|짤|인포\s*그래픽|인포그래픽)/ },
    { id: "github.write", re: /(깃허브|github|GitHub|커밋|commit|이슈|issue|저장소|repo)/ }
  ];
  function routeTools(text) {
    var t = String(text || "");
    var out = [];
    TOOL_HINTS.forEach(function (h) { if (h.re.test(t)) out.push(h.id); });
    if (out.indexOf("nighthawk.command") >= 0 && !patGet()) out = out.filter(function (x) { return x !== "nighthawk.command"; });
    if (out.indexOf("github.write") >= 0 && !ghReady()) out = out.filter(function (x) { return x !== "github.write"; });
    if (out.indexOf("nighthawk.command") >= 0 && out.indexOf("nighthawk") < 0) out.unshift("nighthawk");
    if (!out.length) out.push("ai");
    var needsText = out.indexOf("pdf") >= 0 || out.indexOf("image") >= 0 || out.indexOf("github.write") >= 0;
    if (out.indexOf("nighthawk") >= 0 && out.indexOf("ai") < 0) out.push("ai");
    else if (needsText && out.indexOf("ai") < 0) out.unshift("ai");
    return out;
  }

  /* ── 나이트호크 총괄 관제 프리셋 — 한 번 누르면 6단계 루프가 그대로 돈다 ──
     읽기(②어댑터) → 분석 → 보수 문안·피클 인계 3줄 → (PAT 있을 때만) 원격 실행(승인 필요) */
  function nighthawkPreset(hasPat) {
    var steps = [
      { idx: 0, title: "나이트호크 상태 4종 읽기", adapter: "nighthawk",
        instruction: "runs-status·engines-status·blocked-for-pickle·pending-publish 4종을 읽어 진단표를 만든다(읽기만).",
        output: "8트랙·엔진·막힌 건·대기열 진단", approval: false, risks: [] },
      { idx: 1, title: "정상·오류 분석과 다음 조치", adapter: "ai",
        instruction: "아래 진단 데이터만 근거로 ① 8트랙에서 정상/오류인 것과 원인 ② 엔진 연결률과 빠진 엔진의 영향 ③ 막힌 건·대기열에서 지금 할 일을 골라 '다음 조치 3개'를 실행 순서로 쓴다. 데이터에 없는 값은 만들지 말고 [확인 필요]로 남긴다.",
        output: "분석 + 다음 조치 3개", approval: false, risks: [] },
      { idx: 2, title: "막힌 건 보수 + 피클 인계 3줄", adapter: "ai",
        instruction: "막힌 건 또는 대기열에서 가장 급한 1건을 골라 (1) 바로 올릴 수 있게 고친 문안을 100점 수준으로 쓰고, (2) 피클에게 그대로 복붙할 실행 지시를 정확히 3줄로 쓴다. 3줄은 번호 없이 줄바꿈으로 나누고, 각 줄은 '무엇을 / 어디에 / 끝나면 무엇을 남긴다' 순서로 쓴다.",
        output: "보수 문안 + 인계 3줄", approval: false, risks: [] }
    ];
    if (hasPat) {
      steps.push({ idx: 3, title: "나이트호크 자율 회차 원격 실행", adapter: "nighthawk.command",
        instruction: "autopilot.yml 을 workflow_dispatch 로 1회 실행한다(동시 8트랙·turbo).",
        output: "실행 접수 확인", approval: true, risks: ["원격 실행 — 자율 회차가 실제로 돌아 게시·커밋이 남는다"] });
    }
    return {
      under: {
        goal: "나이트호크 커맨드 센터 총괄 관제 — 8트랙·엔진·막힌 건·대기열을 진단하고 다음 조치를 정한다",
        deliverable: "진단 리포트 + 보수 문안/피클 인계 3줄" + (hasPat ? " + 원격 실행 접수" : ""),
        constraints: ["읽기는 공개 JSON만(쓰기 없음)", hasPat ? "원격 실행은 승인 후 1회" : "원격 실행 미연결 — 직접 실행 안내", "비용 0원", "키 평문 노출 0건"],
        risks: hasPat ? ["원격 실행은 자율 회차를 실제로 돌립니다"] : ["원격 실행 미연결 — GitHub Actions 에서 직접 실행해야 합니다"],
        needsApproval: hasPat,
        approvalReasons: hasPat ? ["나이트호크 원격 실행"] : [],
        keywords: ["나이트호크", "총괄", "관제"],
        fallback: false
      },
      plan: { steps: steps }
    };
  }

  function nextProvider(cur) {
    var b = bridge();
    var provs = (b && typeof b.available === "function" ? b.available() : []) || [];
    if (!provs.length) return null;
    if (!cur) return provs[0];
    var i = provs.indexOf(cur);
    return provs[(i + 1) % provs.length];
  }

  /* ═══════════════════════════ 6. 화면 ═══════════════════════════ */
  var PHASES = [
    { n: 1, key: "understand", label: "이해" },
    { n: 2, key: "plan", label: "계획" },
    { n: 3, key: "run", label: "실행" },
    { n: 4, key: "observe", label: "관찰" },
    { n: 5, key: "verify", label: "검증" },
    { n: 6, key: "repair", label: "복구" }
  ];
  var EXAMPLES = [
    "그린마트 12월 떡 소포장 POP 문구 5종 만들고 PDF 보고서로 저장",
    "진주면사무소국시집 블로그 글 1편 초안 쓰고 확인 필요한 값을 표시",
    "이번 주 할 일을 정리해서 오늘·내일 실행 순서로 나눠 줘"
  ];

  var UI = (function () {
    var root = null, built = false;
    var running = false, pendingGate = null, lastRun = null, lastSum = null;
    var refs = {};

    function svg(paths, size) {
      var s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      s.setAttribute("viewBox", "0 0 24 24");
      s.setAttribute("fill", "none");
      s.setAttribute("stroke", "currentColor");
      s.setAttribute("stroke-width", "1.9");
      s.setAttribute("stroke-linecap", "round");
      s.setAttribute("stroke-linejoin", "round");
      s.setAttribute("aria-hidden", "true");
      if (size) { s.setAttribute("width", size); s.setAttribute("height", size); }
      var p = document.createElementNS("http://www.w3.org/2000/svg", "path");
      p.setAttribute("d", paths);
      s.appendChild(p);
      return s;
    }

    function build() {
      if (built) return;
      built = true;
      root = el("section", "ag");
      root.id = "agentPanel";
      root.setAttribute("role", "dialog");
      root.setAttribute("aria-modal", "true");
      root.setAttribute("aria-label", "자율 에이전트");
      root.hidden = true;

      /* 상단 */
      var top = el("header", "ag-top");
      var close = el("button", "ag-icon");
      close.type = "button"; close.id = "agClose";
      close.setAttribute("aria-label", "닫기");
      close.appendChild(svg("M15 5l-7 7 7 7"));
      var tt = el("div", "ag-tt");
      tt.appendChild(el("b", null, "자율 에이전트"));
      refs.sub = el("span", null, "6단계 루프 · PDF·PNG·GitHub · 무료 엔진");
      tt.appendChild(refs.sub);
      var ver = el("span", "ag-ver", "AGENT v" + VERSION);
      top.appendChild(close); top.appendChild(tt); top.appendChild(ver);
      root.appendChild(top);

      /* 본문 */
      var body = el("div", "ag-body");

      /* 작업 입력 */
      var task = el("div", "ag-card ag-task");
      var lbl = el("div", "ag-lbl");
      lbl.appendChild(el("span", null, "무엇을 맡길까요?"));
      refs.engineState = el("em", "ag-engine", "엔진 확인 중…");
      lbl.appendChild(refs.engineState);
      task.appendChild(lbl);
      refs.input = el("textarea", "ag-inp");
      refs.input.id = "agInput";
      refs.input.rows = 3;
      refs.input.maxLength = 1200;
      refs.input.setAttribute("placeholder", "예) 그린마트 12월 떡 소포장 POP 문구 5종 만들고, 위험 표현까지 검수해줘");
      task.appendChild(refs.input);
      var chips = el("div", "ag-chips");
      EXAMPLES.forEach(function (ex) {
        var c = el("button", "ag-chip", ex);
        c.type = "button";
        c.addEventListener("click", function () { refs.input.value = ex; refs.input.focus(); });
        chips.appendChild(c);
      });
      task.appendChild(chips);
      var actions = el("div", "ag-actions");
      refs.run = el("button", "btn primary", "6단계로 실행");
      refs.run.type = "button"; refs.run.id = "agRun";
      refs.nh = el("button", "btn ag-nh", "🛰 나이트호크 총괄 점검");
      refs.nh.type = "button"; refs.nh.id = "agNighthawk";
      refs.stop = el("button", "btn", "중지");
      refs.stop.type = "button"; refs.stop.id = "agStop"; refs.stop.hidden = true;
      actions.appendChild(refs.run); actions.appendChild(refs.nh); actions.appendChild(refs.stop);
      task.appendChild(actions);
      refs.note = el("div", "ag-note");
      refs.note.id = "agNote"; refs.note.hidden = true;
      task.appendChild(refs.note);
      body.appendChild(task);

      /* 나이트호크 원격 실행 — 관리자 모드에서만 보이는 PAT 연결(일반 화면에는 CSS로 가림) */
      var pat = el("div", "ag-card ag-adm");
      pat.id = "agPatCard";
      var ph0 = el("div", "ag-h");
      ph0.appendChild(el("b", null, "🔐 나이트호크 원격 실행"));
      refs.patState = el("em", null, "미연결");
      ph0.appendChild(refs.patState);
      pat.appendChild(ph0);
      var pr = el("div", "ag-patrow");
      refs.patInput = el("input", "inp ag-pat-inp");
      refs.patInput.type = "password";
      refs.patInput.setAttribute("placeholder", "GitHub PAT (Actions 쓰기)");
      refs.patInput.setAttribute("autocomplete", "off");
      refs.patInput.setAttribute("spellcheck", "false");
      refs.patSave = el("button", "btn sm", "연결");
      refs.patSave.type = "button";
      refs.patDel = el("button", "btn sm", "해제");
      refs.patDel.type = "button";
      pr.appendChild(refs.patInput); pr.appendChild(refs.patSave); pr.appendChild(refs.patDel);
      pat.appendChild(pr);
      pat.appendChild(el("div", "ag-fine", "관리자 모드에서만 보입니다. PAT는 이 탭의 sessionStorage에만 있고 화면·로그·결과에 남지 않습니다. 원격 실행은 매번 승인 게이트를 거칩니다."));

      /* 🐙 GitHub 파일 커밋·이슈 — 관리자 + PAT 일 때만. 실행은 승인 게이트 뒤에서. */
      var ghc = el("div", "ag-gh");
      ghc.id = "agGhCard";
      var gh0 = el("div", "ag-h");
      gh0.appendChild(el("b", null, "🐙 GitHub 파일 커밋 · 이슈"));
      refs.ghState = el("em", null, "🛡️ 승인 게이트 필수");
      gh0.appendChild(refs.ghState);
      ghc.appendChild(gh0);
      var gr1 = el("div", "ag-gh-row");
      refs.ghMode = el("select", "inp ag-gh-mode");
      refs.ghMode.id = "agGhMode";
      [["file", "파일 커밋"], ["issue", "이슈 생성"]].forEach(function (p) {
        var o = document.createElement("option"); o.value = p[0]; o.textContent = p[1]; refs.ghMode.appendChild(o);
      });
      refs.ghRepo = el("input", "inp");
      refs.ghRepo.type = "text"; refs.ghRepo.id = "agGhRepo";
      refs.ghRepo.placeholder = "wewinjps/captain-ai";
      refs.ghRepo.value = "wewinjps/captain-ai";
      gr1.appendChild(refs.ghMode); gr1.appendChild(refs.ghRepo);
      ghc.appendChild(gr1);
      refs.ghPath = el("input", "inp"); refs.ghPath.type = "text"; refs.ghPath.id = "agGhPath";
      refs.ghPath.placeholder = "저장소 안 경로 · 예) docs/captain-report.md";
      refs.ghMsg = el("input", "inp"); refs.ghMsg.type = "text"; refs.ghMsg.id = "agGhMsg";
      refs.ghMsg.placeholder = "커밋 메시지 · 예) docs: 캡틴 AI 보고서";
      refs.ghTitle = el("input", "inp"); refs.ghTitle.type = "text"; refs.ghTitle.id = "agGhTitle";
      refs.ghTitle.placeholder = "이슈 제목"; refs.ghTitle.hidden = true;
      refs.ghBody = el("textarea", "ag-inp"); refs.ghBody.id = "agGhBody";
      refs.ghBody.rows = 4; refs.ghBody.maxLength = 20000;
      refs.ghBody.placeholder = "올릴 내용(마크다운) 또는 이슈 본문";
      refs.ghRun = el("button", "btn primary sm", "🐙 승인 후 실행");
      refs.ghRun.type = "button"; refs.ghRun.id = "agGhRun";
      ghc.appendChild(refs.ghPath); ghc.appendChild(refs.ghMsg); ghc.appendChild(refs.ghTitle); ghc.appendChild(refs.ghBody);
      var gact = el("div", "ag-actions");
      gact.appendChild(refs.ghRun);
      ghc.appendChild(gact);
      ghc.appendChild(el("div", "ag-fine", "실행을 누르면 🛡️ 승인 게이트가 저장소·경로·커밋 메시지를 다시 보여 줍니다. 승인 전에는 아무것도 올라가지 않습니다. 비밀값(키·토큰)이 섞인 내용은 커밋하지 않습니다."));
      pat.appendChild(ghc);
      body.appendChild(pat);

      /* 스테퍼 */
      var steps = el("div", "ag-card ag-steps");
      refs.rail = el("div", "ag-rail");
      refs.dots = [];
      PHASES.forEach(function (p) {
        var s = el("div", "ag-step");
        s.setAttribute("data-n", String(p.n));
        s.appendChild(el("span", "n", String(p.n)));
        s.appendChild(el("span", "l", p.label));
        refs.dots.push(s);
        refs.rail.appendChild(s);
      });
      steps.appendChild(refs.rail);
      var bar = el("div", "ag-bar");
      refs.bar = el("i");
      bar.appendChild(refs.bar);
      steps.appendChild(bar);
      body.appendChild(steps);

      /* 계획 */
      var plan = el("div", "ag-card ag-plan");
      plan.id = "agPlanCard"; plan.hidden = true;
      var ph = el("div", "ag-h");
      ph.appendChild(el("b", null, "계획"));
      refs.planMeta = el("em", null, "");
      ph.appendChild(refs.planMeta);
      plan.appendChild(ph);
      refs.und = el("div", "ag-und");
      plan.appendChild(refs.und);
      refs.planList = el("ol", "ag-plan-list");
      plan.appendChild(refs.planList);
      body.appendChild(plan);

      /* 로그 */
      var logCard = el("div", "ag-card ag-log");
      logCard.id = "agLogCard"; logCard.hidden = true;
      var lh = el("div", "ag-h");
      lh.appendChild(el("b", null, "작업 로그"));
      var lb = el("div", "ag-hb");
      var copyBtn = el("button", null, "복사"); copyBtn.type = "button"; copyBtn.id = "agLogCopy";
      var clearBtn = el("button", null, "초기화"); clearBtn.type = "button"; clearBtn.id = "agLogClear";
      lb.appendChild(copyBtn); lb.appendChild(clearBtn);
      lh.appendChild(lb);
      logCard.appendChild(lh);
      refs.rows = el("div", "ag-rows");
      refs.rows.id = "agLogRows";
      logCard.appendChild(refs.rows);
      body.appendChild(logCard);

      /* 결과 */
      var outCard = el("div", "ag-card ag-out");
      outCard.id = "agOutCard"; outCard.hidden = true;
      var oh = el("div", "ag-h");
      oh.appendChild(el("b", null, "결과"));
      var ob = el("div", "ag-hb");
      var ocopy = el("button", null, "복사"); ocopy.type = "button"; ocopy.id = "agOutCopy";
      var osave = el("button", null, ".md 저장"); osave.type = "button"; osave.id = "agOutSave";
      var opdf = el("button", null, "📄 PDF"); opdf.type = "button"; opdf.id = "agOutPdf";
      var opng = el("button", null, "🖼️ PNG"); opng.type = "button"; opng.id = "agOutPng";
      ob.appendChild(ocopy); ob.appendChild(osave); ob.appendChild(opdf); ob.appendChild(opng);
      oh.appendChild(ob);
      outCard.appendChild(oh);
      refs.outMd = el("div", "md ag-md");
      refs.outMd.id = "agOutMd";
      outCard.appendChild(refs.outMd);
      refs.sum = el("div", "ag-sum");
      refs.sum.id = "agSum"; refs.sum.hidden = true;
      outCard.appendChild(refs.sum);
      body.appendChild(outCard);

      /* 작업 히스토리 — 계획·로그·결과물을 남기고 1클릭 재실행 */
      var hist = el("div", "ag-card ag-hist");
      hist.id = "agHistCard"; hist.hidden = true;
      var hh = el("div", "ag-h");
      hh.appendChild(el("b", null, "작업 히스토리"));
      refs.histCount = el("em", null, "");
      hh.appendChild(refs.histCount);
      var hb = el("div", "ag-hb");
      var histClearBtn = el("button", null, "비우기"); histClearBtn.type = "button"; histClearBtn.id = "agHistClear";
      hb.appendChild(histClearBtn);
      hh.appendChild(hb);
      hist.appendChild(hh);
      refs.histList = el("div", "ag-hlist");
      refs.histList.id = "agHistList";
      hist.appendChild(refs.histList);
      body.appendChild(hist);

      root.appendChild(body);

      /* 승인 게이트 */
      var gate = el("div", "ag-gate");
      gate.id = "agGate"; gate.hidden = true;
      var gc = el("div", "ag-gate-c");
      gc.appendChild(el("div", "ag-gate-i", "🛡️"));
      gc.appendChild(el("h3", null, "승인 게이트"));
      refs.gateWhy = el("p", null, "");
      gc.appendChild(refs.gateWhy);
      refs.gateList = el("div", "ag-gate-l");
      gc.appendChild(refs.gateList);
      var ga = el("div", "ag-gate-a");
      refs.gateOk = el("button", "btn primary", "승인하고 계속"); refs.gateOk.type = "button"; refs.gateOk.id = "agGateOk";
      refs.gateEdit = el("button", "btn", "수정"); refs.gateEdit.type = "button"; refs.gateEdit.id = "agGateEdit";
      refs.gateNo = el("button", "btn danger", "거절"); refs.gateNo.type = "button"; refs.gateNo.id = "agGateNo";
      ga.appendChild(refs.gateOk); ga.appendChild(refs.gateEdit); ga.appendChild(refs.gateNo);
      gc.appendChild(ga);
      var ge = el("div", "ag-gate-edit");
      ge.hidden = true;
      refs.gateText = el("textarea", "ag-inp");
      refs.gateText.rows = 3;
      refs.gateText.setAttribute("placeholder", "이 단계를 어떻게 바꿀까요? 고친 지시로 다시 실행합니다.");
      var geOk = el("button", "btn primary", "이 지시로 다시 실행");
      geOk.type = "button";
      refs.gateBox = ge;
      ge.appendChild(refs.gateText); ge.appendChild(geOk);
      gc.appendChild(ge);
      gate.appendChild(gc);
      root.appendChild(gate);

      document.body.appendChild(root);

      /* 📄 A4 보고서 보기 — 인쇄하면 이 화면만 A4 로 나간다(본문 밖에 두어 앱 CSS와 섞이지 않게) */
      var rp = el("section", "agr");
      rp.id = "agReport"; rp.hidden = true;
      var rbar = el("div", "agr-bar");
      rbar.appendChild(el("span", "agr-bar-t", "📄 A4 보고서 미리보기"));
      refs.repPrint = el("button", "btn primary sm", "🖨 인쇄 / PDF 저장");
      refs.repPrint.type = "button"; refs.repPrint.id = "agrPrint";
      refs.repClose = el("button", "btn sm", "닫기");
      refs.repClose.type = "button"; refs.repClose.id = "agrClose";
      rbar.appendChild(refs.repPrint); rbar.appendChild(refs.repClose);
      rp.appendChild(rbar);
      var rscroll = el("div", "agr-scroll"); rscroll.id = "agrScroll";
      refs.repSheet = el("div", "agr-sheet"); refs.repSheet.id = "agrSheet";
      rscroll.appendChild(refs.repSheet);
      rp.appendChild(rscroll);
      document.body.appendChild(rp);

      /* 🖼️ PNG 카드 보기 — 1080×1350 캔버스 */
      var pg = el("section", "agpng");
      pg.id = "agPng"; pg.hidden = true;
      var pbar = el("div", "agr-bar");
      pbar.appendChild(el("span", "agr-bar-t", "🖼️ PNG 카드 1080×1350"));
      refs.pngSave = el("button", "btn primary sm", "🖼️ PNG 저장");
      refs.pngSave.type = "button"; refs.pngSave.id = "agPngSave";
      refs.pngClose = el("button", "btn sm", "닫기");
      refs.pngClose.type = "button"; refs.pngClose.id = "agPngClose";
      pbar.appendChild(refs.pngSave); pbar.appendChild(refs.pngClose);
      pg.appendChild(pbar);
      var pwrap = el("div", "agpng-w");
      refs.canvas = document.createElement("canvas");
      refs.canvas.id = "agPngCanvas"; refs.canvas.width = 1080; refs.canvas.height = 1350;
      refs.canvas.setAttribute("aria-label", "PNG 카드 미리보기");
      pwrap.appendChild(refs.canvas);
      pg.appendChild(pwrap);
      document.body.appendChild(pg);

      /* 이벤트 */
      close.addEventListener("click", closePanel);
      refs.run.addEventListener("click", function () { start(); });
      refs.nh.addEventListener("click", function () { start("nighthawk"); });
      refs.stop.addEventListener("click", stopRun);
      refs.patSave.addEventListener("click", patConnect);
      refs.patDel.addEventListener("click", function () { patSet(""); refs.patInput.value = ""; paintPat(); toast("원격 실행 연결을 해제했습니다"); });
      histClearBtn.addEventListener("click", function () {
        if (running) { toast("실행 중에는 비울 수 없습니다"); return; }
        histClear(); renderHist(); toast("히스토리를 비웠습니다");
      });
      copyBtn.addEventListener("click", copyLog);
      clearBtn.addEventListener("click", clearAll);
      ocopy.addEventListener("click", copyOut);
      osave.addEventListener("click", saveOut);
      opdf.addEventListener("click", function () { showReport(lastRun); });
      opng.addEventListener("click", function () { showCard(lastRun); });
      refs.repPrint.addEventListener("click", printReport);
      refs.repClose.addEventListener("click", function () { hideOverlay("agReport"); });
      refs.pngSave.addEventListener("click", function () { downloadPNG(refs.canvas); });
      refs.pngClose.addEventListener("click", function () { hideOverlay("agPng"); });
      refs.ghMode.addEventListener("change", paintGh);
      refs.ghRun.addEventListener("click", function () { if (running) { toast("실행 중입니다"); return; } start("github"); });
      window.addEventListener("resize", function () { if (refs.repSheet && document.getElementById("agReport") && !document.getElementById("agReport").hidden) fitReport(); });
      refs.gateOk.addEventListener("click", function () { settleGate({ action: "approve" }); });
      refs.gateNo.addEventListener("click", function () { settleGate({ action: "reject" }); });
      refs.gateEdit.addEventListener("click", function () {
        refs.gateBox.hidden = false;
        refs.gateText.focus();
      });
      geOk.addEventListener("click", function () {
        var t = refs.gateText.value.trim();
        if (!t) { refs.gateText.focus(); return; }
        settleGate({ action: "edit", text: t });
      });
      refs.input.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); start(); }
      });
      document.addEventListener("keydown", function (e) {
        if (e.key !== "Escape" || root.hidden) return;
        if (pendingGate) { settleGate({ action: "reject" }); return; }
        closePanel();
      });
    }

    /* ── 상태 반영 ── */
    function setPhase(n) {
      refs.dots.forEach(function (d, i) {
        var k = i + 1;
        d.classList.toggle("on", k === n);
        if (k < n && !d.classList.contains("bad")) d.classList.add("done");
      });
    }
    function setProgress(p) {
      p = Math.max(0, Math.min(100, p));
      refs.bar.style.width = p + "%";
      refs.bar.classList.remove("bad");
    }
    function stepState(i, st, score) {
      var n = refs.planList.children[i];
      if (!n) return;
      n.setAttribute("data-st", st);
      var tag = n.querySelector(".ag-st");
      if (!tag) return;
      tag.replaceChildren();
      var txt = st === "done" ? (score != null ? "완료 " + score + "점" : "완료")
        : st === "bad" ? "실패"
        : st === "skip" ? "건넌뜀"
        : st === "run" ? "진행 중" : "";
      if (txt) tag.appendChild(el("span", "ag-tag st-" + st, txt));
    }
    function finish(ok) {
      refs.dots.forEach(function (d) { d.classList.remove("on"); d.classList.add("done"); });
      if (!ok) {
        [4, 5].forEach(function (k) {
          var d = refs.dots[k];
          if (d) { d.classList.remove("done"); d.classList.add("bad"); }
        });
        refs.bar.classList.add("bad");
      }
    }
    function log(e) {
      refs.rows.appendChild(row(e));
      refs.rows.scrollTop = refs.rows.scrollHeight;
    }
    function row(e) {
      var r = el("div", "ag-row " + (e.status || ""));
      r.appendChild(el("span", "t", hhmmss(e.t)));
      var c = el("div", "c");
      c.appendChild(el("span", "k", e.phase ? String(e.phase) : "·"));
      var m = el("div", "m");
      m.appendChild(document.createTextNode(e.msg));
      if (e.meta) m.appendChild(el("span", "x", e.meta));
      c.appendChild(m);
      r.appendChild(c);
      return r;
    }
    function under(u) {
      document.getElementById("agPlanCard").hidden = false;
      refs.und.replaceChildren();
      refs.und.appendChild(el("div", "ag-goal", "🎯 " + u.goal));
      if (u.deliverable) refs.und.appendChild(el("div", "ag-sub", "남는 것 · " + u.deliverable));
      var box = el("div", "ag-flags");
      if (u.constraints && u.constraints.length) {
        u.constraints.slice(0, 6).forEach(function (c) { box.appendChild(el("span", "ag-f", c)); });
      }
      (u.risks || []).slice(0, 4).forEach(function (x) { box.appendChild(el("span", "ag-f risk", "⚠ " + x)); });
      if (box.children.length) refs.und.appendChild(box);
    }
    function planItem(s, i) {
      var li = el("li", "ag-pl");
      li.setAttribute("data-st", "wait");
      li.appendChild(el("span", "i", String(i + 1)));
      var b = el("div", "b");
      var t = el("div", "t");
      t.appendChild(document.createTextNode(s.title));
      var ADP = { ai: "AI", nighthawk: "진단", "nighthawk.command": "원격", handoff: "이관", webhook: "웹훅", pdf: "PDF", report: "PDF", image: "카드", "github.write": "GitHub" };
      var label = ADP[String(s.adapter).toLowerCase()] || "웹훅";
      t.appendChild(el("span", "ag-tag " + String(s.adapter).replace(".", "-"), label));
      if (s.approval) t.appendChild(el("span", "ag-tag gate", "승인 필요"));
      b.appendChild(t);
      var m = el("div", "m");
      m.appendChild(document.createTextNode(clip(s.instruction, 110)));
      m.appendChild(el("span", "ag-st"));
      b.appendChild(m);
      li.appendChild(b);
      return li;
    }
    function plan(p) {
      refs.planList.replaceChildren();
      refs.planMeta.textContent = p.steps.length + "단계 · 승인 필요 " + p.steps.filter(function (s) { return s.approval; }).length + "개";
      p.steps.forEach(function (s, i) { refs.planList.appendChild(planItem(s, i)); });
    }
    function planAppend(s, i) {
      refs.planList.appendChild(planItem(s, i));
      refs.planMeta.textContent = refs.planList.children.length + "단계 · 승인 필요 " + refs.planList.querySelectorAll(".ag-tag.gate").length + "개";
    }

    /* ── 승인 게이트 ── */
    function gate(req) {
      return new Promise(function (resolve) {
        pendingGate = resolve;
        refs.gateWhy.textContent = "「" + req.step.title + "」은(는) 되돌리기 어려운 단계입니다. 승인해야 다음으로 넘어갑니다.";
        refs.gateList.replaceChildren();
        var tail = req.plain ? "" : " — 실행 전에 한 번 더 확인합니다";
        (req.why.length ? req.why : ["되돌리기 어려운 동작"]).forEach(function (w) {
          refs.gateList.appendChild(el("span", null, "· " + w + tail));
        });
        refs.gateList.appendChild(el("span", null, req.note || "· 이 단계는 앱이 직접 결제·게시·로그인을 하지 않습니다. 문안과 절차만 만듭니다."));
        refs.gateBox.hidden = true;
        refs.gateText.value = "";
        refs.gateOk.disabled = false; refs.gateNo.disabled = false; refs.gateEdit.disabled = false;
        refs.gateEl = document.getElementById("agGate");
        refs.gateEl.hidden = false;
        refs.gateEl.classList.add("on");
      });
    }
    function settleGate(ans) {
      if (!pendingGate) return;
      var r = pendingGate;
      pendingGate = null;
      var g = document.getElementById("agGate");
      if (g) { g.classList.remove("on"); g.hidden = true; }
      r(ans);
      if (ans.action === "reject" && running) toast("단계를 건너뜁니다");
    }

    function toast(msg) {
      var t = document.getElementById("toast");
      if (t) { t.textContent = msg; t.classList.add("on"); setTimeout(function () { t.classList.remove("on"); }, 1800); }
    }

    /* ── 실행 ── */
    async function start(presetKey) {
      if (running) return;
      var preset = null, mode = "task", task = refs.input.value.trim();
      if (presetKey === "nighthawk") {
        var hasPat = !!patGet();
        preset = nighthawkPreset(hasPat);
        mode = "nighthawk";
        var d = new Date();
        task = "나이트호크 총괄 관제 — 8트랙·엔진·막힌 건·대기열 진단 (" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()) + " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ")";
        refs.input.value = task;
      } else if (presetKey === "github") {
        if (!ghReady()) { toast("관리자 모드에서 PAT 를 연결해야 GitHub 쓰기가 켜집니다"); return; }
        var gp = ghPreset();
        if (gp && gp.err) { toast(gp.err); return; }
        preset = { under: gp.under, plan: gp.plan };
        mode = "github";
        task = gp.under.goal;
        refs.input.value = task;
      } else {
        if (!task) { refs.input.focus(); toast("맡길 일을 적어 주세요"); return; }
      }
      var b = bridge();
      if (!b || typeof b.ask !== "function") {
        note("지금 페이지에서는 앱 엔진 연결을 찾지 못했어요. 새로고침(Ctrl+Shift+R) 후 다시 시도해 주세요.", true);
        return;
      }
      resetView();
      running = true;
      refs.run.disabled = true; refs.run.textContent = "실행 중…";
      refs.nh.disabled = true;
      refs.stop.hidden = false;
      refs.input.readOnly = true;
      var view = {
        phase: setPhase, progress: setProgress, log: log, under: under, plan: plan,
        planAppend: planAppend, stepState: stepState, gate: gate, output: output, finish: finish
      };
      runningRef = { stop: false };
      try {
        var res = await runAgent(task, view, runningRef, preset);
        lastRun = res.run; lastSum = res.summary;
        saveLast(res.run, res.text, res.summary, mode);
        lastRun = res.run;
        if (res.run && res.run.export) {
          if (res.run.export.kind === "pdf") { try { showReport(res.run); } catch (e) {} }
          else if (res.run.export.kind === "png") { try { showCard(res.run); } catch (e) {} }
        }
      } catch (e) {
        if (e && e.kind === "aborted") {
          setPhase(0);
          log({ t: Date.now(), phase: 0, msg: "사용자가 중지했습니다. 여기까지의 결과는 위에 남아 있습니다.", meta: "", status: "warn" });
        } else {
          refs.bar.classList.add("bad");
          log({ t: Date.now(), phase: 6, msg: "실행을 마치지 못했습니다 — " + ((e && e.message) || "알 수 없는 오류"), meta: (e && e.kind) || "", status: "bad" });
          note("무료 엔진이 응답하지 않았습니다. 왼쪽 ☰ › 설정에서 Gemini·Groq 무료 키를 확인하고 다시 실행해 주세요.", true);
        }
      } finally {
        running = false;
        refs.run.disabled = false; refs.run.textContent = "6단계로 실행";
        refs.nh.disabled = false;
        refs.stop.hidden = true;
        refs.input.readOnly = false;
        if (pendingGate) settleGate({ action: "reject" });
      }
    }
    function stopRun() {
      if (!running) return;
      if (pendingGate) settleGate({ action: "reject" });
      if (runningRef) runningRef.stop = true;
      refs.stop.textContent = "멈추는 중…";
      setTimeout(function () { refs.stop.textContent = "중지"; }, 1500);
    }
    var runningRef = null;

    function resetView() {
      refs.rows.replaceChildren();
      refs.planList.replaceChildren();
      refs.und.replaceChildren();
      document.getElementById("agPlanCard").hidden = true;
      document.getElementById("agLogCard").hidden = false;
      document.getElementById("agOutCard").hidden = true;
      refs.sum.hidden = true;
      refs.outMd.replaceChildren();
      note("", false);
      refs.dots.forEach(function (d) { d.classList.remove("on", "done", "bad"); });
      setProgress(2);
    }

    function output(text, sum, quiet) {
      var md = bridge();
      if (md && typeof md.md === "function") {
        refs.outMd.innerHTML = md.md(text);       // 앱 변환기가 먼저 이스케이프한다
      } else {
        refs.outMd.replaceChildren();
        String(text).split(/\n{2,}/).forEach(function (p) { refs.outMd.appendChild(el("p", null, p)); });
      }
      refs.sum.replaceChildren();
      refs.sum.hidden = false;
      var line = el("div");
      line.appendChild(el("b", null, "실행 요약 "));
      line.appendChild(document.createTextNode("· " + sum.done + "/" + sum.steps + "단계 완료" + (sum.skipped ? " (건너뜀 " + sum.skipped + ")" : "") + " · 평균 " + sum.score + "점 · 복구 " + sum.repairs + "회 · " + dur(sum.ms)));
      refs.sum.appendChild(line);
      var r = el("div", "r");
      (sum.engines.length ? sum.engines : ["엔진 없음"]).forEach(function (n) { r.appendChild(el("span", "pill", n)); });
      r.appendChild(el("span", "pill", "비용 0원"));
      refs.sum.appendChild(r);
      var n = el("div", "ag-rights", "결과물의 권리는 창작자(장평세 / MoneyArchiveLab)에게 있습니다. 0원·무료 엔진만 사용했습니다.");
      refs.sum.appendChild(n);
      document.getElementById("agOutCard").hidden = false;
      if (!quiet) { try { document.getElementById("agOutCard").scrollIntoView({ behavior: "smooth", block: "start" }); } catch (e) {} }
    }

    function note(msg, show) {
      refs.note.textContent = msg || "";
      refs.note.hidden = !show;
    }

    function copyLog() {
      var lines = [];
      Array.prototype.forEach.call(refs.rows.children, function (r) { lines.push((r.textContent || "").replace(/\s+/g, " ").trim()); });
      if (!lines.length) { toast("복사할 로그가 없습니다"); return; }
      copyText(lines.join("\n"), "작업 로그 " + lines.length + "줄을 복사했습니다");
    }
    function copyOut() {
      if (!lastText) { toast("복사할 결과가 없습니다"); return; }
      copyText(lastText, "결과를 복사했습니다");
    }
    var lastText = "";
    function saveOut() {
      if (!lastText) { toast("저장할 결과가 없습니다"); return; }
      var blob = new Blob([lastText], { type: "text/markdown;charset=utf-8" });
      var a = document.createElement("a");
      var d = new Date();
      a.href = URL.createObjectURL(blob);
      a.download = "캡틴AI-자율에이전트-" + d.getFullYear() + pad2(d.getMonth() + 1) + pad2(d.getDate()) + "-" + pad2(d.getHours()) + pad2(d.getMinutes()) + ".md";
      document.body.appendChild(a); a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
      toast(".md 파일로 저장했습니다");
    }

    /* ══════════ V2 · A4 보고서 보기 / 인쇄(PDF) ══════════ */
    function hideOverlay(id) {
      var n = document.getElementById(id);
      if (n) { n.hidden = true; n.classList.remove("on"); }
      document.body.classList.remove("ag-printing");
    }
    function showReport(run) {
      if (!built) build();
      var m = (run && run.export && run.export.model) || reportModel(run || lastRun, lastText);
      paintReport(m);
      var n = document.getElementById("agReport");
      if (!n) return;
      n.hidden = false; n.classList.add("on");
      fitReport();
      var sc = document.getElementById("agrScroll");
      if (sc) sc.scrollTop = 0;
      toast("A4 보고서를 열었습니다 — 🖨 인쇄 / PDF 저장");
    }
    function paintReport(m) {
      var sheet = refs.repSheet;
      if (!sheet) return;
      sheet.replaceChildren();
      sheet.appendChild(el("div", "agr-eye", "CAPTAIN AI · REPORT " + (m.ver || "")));
      sheet.appendChild(el("h1", "agr-title", m.title));
      if (m.task) sheet.appendChild(el("p", "agr-lede", "요청 — " + m.task));
      sheet.appendChild(el("div", "agr-rule"));

      var mt = el("table", "agr-meta"), tbody = el("tbody");
      for (var i = 0; i < m.meta.length; i += 2) {
        var tr = el("tr");
        [m.meta[i], m.meta[i + 1]].forEach(function (x) {
          if (!x) { tr.appendChild(el("th")); tr.appendChild(el("td")); return; }
          tr.appendChild(el("th", null, x.k));
          tr.appendChild(el("td", null, x.v));
        });
        tbody.appendChild(tr);
      }
      mt.appendChild(tbody);
      sheet.appendChild(mt);

      m.sections.forEach(function (sec, k) {
        var box = el("section", "agr-sec");
        var h = el("div", "agr-h2");
        h.appendChild(el("span", "agr-n", pad2(k + 1)));
        h.appendChild(el("span", "agr-ht", sec.title));
        box.appendChild(h);
        var bd = el("div", "agr-md");
        var b = bridge();
        if (b && typeof b.md === "function") bd.innerHTML = b.md(sec.text);   // 앱 변환기가 먼저 이스케이프한다
        else String(sec.text).split(/\n{2,}/).forEach(function (p) { bd.appendChild(el("p", null, p)); });
        box.appendChild(bd);
        sheet.appendChild(box);
      });

      if (m.table) {
        var tw = el("section", "agr-sec agr-tbl");
        var th = el("div", "agr-h2");
        th.appendChild(el("span", "agr-n", "표"));
        th.appendChild(el("span", "agr-ht", "요약 표" + (m.tableFrom ? " · " + m.tableFrom : "")));
        tw.appendChild(th);
        var tb = el("table"), thead = el("thead"), hr = el("tr");
        m.table.head.forEach(function (c) { hr.appendChild(el("th", null, c)); });
        thead.appendChild(hr); tb.appendChild(thead);
        var tbd = el("tbody");
        m.table.rows.forEach(function (r) {
          var row = el("tr");
          m.table.head.forEach(function (_, n) { row.appendChild(el("td", null, r[n] || "")); });
          tbd.appendChild(row);
        });
        tb.appendChild(tbd);
        tw.appendChild(tb);
        sheet.appendChild(tw);
      }

      var foot = el("footer", "agr-foot");
      foot.appendChild(el("div", "agr-rights", m.rights));
      foot.appendChild(el("div", "agr-fine", "발행 캡틴 AI " + (m.ver || "") + " · 무료 엔진 0원 · 키·개인정보 가림 처리 · 이 보고서의 권리는 창작자에게 있습니다."));
      sheet.appendChild(foot);
    }
    function fitReport() {
      var n = document.getElementById("agReport"), sheet = refs.repSheet, wrap = document.getElementById("agrScroll");
      if (!n || !sheet || !wrap) return;
      var avail = Math.max(240, (n.clientWidth || window.innerWidth || 360) - 16);
      var paper = 794;   // 210mm @96dpi
      var s = Math.min(1, avail / paper);
      sheet.style.transformOrigin = "top center";
      sheet.style.transform = "scale(" + s + ")";
      wrap.style.height = Math.ceil(sheet.offsetHeight * s + 20) + "px";
    }
    function printReport() {
      var n = document.getElementById("agReport");
      if (!n || n.hidden) { toast("먼저 📄 PDF 보고서를 열어 주세요"); return; }
      var done = function () {
        document.body.classList.remove("ag-printing");
        try { window.removeEventListener("afterprint", done); } catch (e) {}
      };
      try { window.addEventListener("afterprint", done); } catch (e) {}
      document.body.classList.add("ag-printing");
      setTimeout(function () {
        try { window.print(); } catch (e) { toast("이 브라우저에서는 인쇄 창을 열 수 없습니다"); }
        setTimeout(done, 1500);
      }, 80);
    }

    /* ══════════ V2 · 1080×1350 PNG 카드 ══════════ */
    function rrect(g, x, y, w, h, r) {
      g.beginPath();
      g.moveTo(x + r, y);
      g.lineTo(x + w - r, y); g.quadraticCurveTo(x + w, y, x + w, y + r);
      g.lineTo(x + w, y + h - r); g.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
      g.lineTo(x + r, y + h); g.quadraticCurveTo(x, y + h, x, y + h - r);
      g.lineTo(x, y + r); g.quadraticCurveTo(x, y, x + r, y);
      g.closePath();
    }
    function wrapLines(g, text, maxW, maxLines) {
      var words = String(text || "").split(/\s+/).filter(Boolean), lines = [], cur = "";
      function flush() { if (cur) { lines.push(cur); cur = ""; } }
      words.forEach(function (w) {
        var cand = cur ? cur + " " + w : w;
        if (g.measureText(cand).width <= maxW) { cur = cand; return; }
        flush();
        if (g.measureText(w).width <= maxW) { cur = w; return; }
        var chunk = "";
        String(w).split("").forEach(function (ch) {
          if (chunk && g.measureText(chunk + ch).width > maxW) { lines.push(chunk); chunk = ch; }
          else chunk += ch;
        });
        cur = chunk;
      });
      flush();
      if (!lines.length) lines = [""];
      if (maxLines && lines.length > maxLines) {
        lines = lines.slice(0, maxLines);
        var last = lines[maxLines - 1];
        lines[maxLines - 1] = (last.length > 1 ? last.slice(0, last.length - 1) : last) + "…";
      }
      return lines;
    }
    function drawCard(cnv, m) {
      var W = 1080, H = 1350;
      cnv.width = W; cnv.height = H;
      var g = cnv.getContext("2d");
      if (!g) return;
      g.clearRect(0, 0, W, H);
      g.textBaseline = "top";
      var bg = g.createLinearGradient(0, 0, W, H);
      bg.addColorStop(0, "#0A1729"); bg.addColorStop(0.55, "#0E2340"); bg.addColorStop(1, "#071120");
      g.fillStyle = bg; g.fillRect(0, 0, W, H);
      var rg = g.createRadialGradient(W * 0.84, H * 0.1, 30, W * 0.84, H * 0.1, 780);
      rg.addColorStop(0, "rgba(201,162,39,0.20)"); rg.addColorStop(1, "rgba(201,162,39,0)");
      g.fillStyle = rg; g.fillRect(0, 0, W, H);
      g.strokeStyle = "rgba(201,162,39,0.55)"; g.lineWidth = 2;
      rrect(g, 44, 44, W - 88, H - 88, 26); g.stroke();
      g.strokeStyle = "rgba(255,255,255,0.07)"; g.lineWidth = 1;
      rrect(g, 58, 58, W - 116, H - 116, 20); g.stroke();

      var pad = 96, maxW = W - pad * 2;
      g.fillStyle = GOLD; g.font = "700 24px " + FONT_KR;
      try { g.letterSpacing = "4px"; } catch (e) {}
      g.fillText(m.label || "CAPTAIN AI · RESULT CARD", pad, 104);
      try { g.letterSpacing = "0px"; } catch (e) {}
      g.fillStyle = GOLD; g.fillRect(pad, 150, 96, 3);

      g.fillStyle = "#FFFFFF"; g.font = "800 62px " + FONT_KR;
      var y = 194;
      wrapLines(g, m.title, maxW, 3).forEach(function (ln) { g.fillText(ln, pad, y); y += 76; });

      if (m.task) {
        g.fillStyle = "#9FB6D2"; g.font = "500 27px " + FONT_KR;
        y += 8;
        wrapLines(g, m.task, maxW, 2).forEach(function (ln) { g.fillText(ln, pad, y); y += 40; });
      }

      y += 24;
      g.strokeStyle = "rgba(255,255,255,0.14)"; g.lineWidth = 1;
      g.beginPath(); g.moveTo(pad, y); g.lineTo(W - pad, y); g.stroke();
      y += 32;
      g.fillStyle = GOLD; g.font = "700 23px " + FONT_KR;
      g.fillText("핵심 " + m.lines.length + "가지", pad, y);
      y += 48;

      g.font = "500 31px " + FONT_KR;
      var limit = H - 250;
      var measured = m.lines.map(function (ln) { return wrapLines(g, ln, maxW - 42, 2); });
      var need = measured.reduce(function (n, l) { return n + l.length * 42; }, 0);
      var gap = measured.length > 1
        ? Math.min(60, Math.max(16, Math.round((limit - y - need) / measured.length)))
        : 18;
      measured.forEach(function (lines) {
        if (y > limit) return;
        g.fillStyle = GOLD;
        g.beginPath(); g.arc(pad + 7, y + 15, 6, 0, Math.PI * 2); g.fill();
        g.fillStyle = "#E9F0F8";
        lines.forEach(function (t) {
          if (y > limit) return;
          g.fillText(t, pad + 34, y); y += 42;
        });
        y += gap;
      });

      /* 남는 아래 공간 — 골드 톤 엠블럼으로 채워 허전하지 않게 */
      var rest = (H - 250) - y;
      if (rest > 128) {
        var cx = W / 2, cy = y + rest / 2 - 14, rr = Math.max(46, Math.min(132, rest / 2 - 22));
        g.save();
        g.globalAlpha = 0.22;
        g.strokeStyle = GOLD; g.lineWidth = 2;
        g.beginPath(); g.arc(cx, cy, rr, 0, Math.PI * 2); g.stroke();
        g.beginPath(); g.arc(cx, cy, rr - 14, 0, Math.PI * 2); g.stroke();
        g.fillStyle = GOLD;
        g.beginPath();
        g.moveTo(cx, cy - rr + 34); g.lineTo(cx + 22, cy); g.lineTo(cx, cy + rr - 34); g.lineTo(cx - 22, cy);
        g.closePath(); g.fill();
        g.globalAlpha = 0.34;
        g.font = "700 20px " + FONT_KR; g.textAlign = "center";
        try { g.letterSpacing = "5px"; } catch (e) {}
        g.fillText("CAPTAIN AI", cx, cy + rr + 26);
        try { g.letterSpacing = "0px"; } catch (e) {}
        g.textAlign = "left";
        g.restore();
      }

      var fy = H - 190;
      g.strokeStyle = "rgba(201,162,39,0.5)"; g.lineWidth = 2;
      g.beginPath(); g.moveTo(pad, fy); g.lineTo(W - pad, fy); g.stroke();
      g.fillStyle = "#FFFFFF"; g.font = "700 33px " + FONT_KR;
      g.fillText(m.brand || "MoneyArchiveLab", pad, fy + 26);
      g.textAlign = "right";
      g.fillStyle = "#8FA8C6"; g.font = "500 24px " + FONT_KR;
      g.fillText(m.date || "", W - pad, fy + 34);
      g.textAlign = "left";
      g.fillStyle = "#7F97B4"; g.font = "500 21px " + FONT_KR;
      g.fillText(m.foot || "", pad, fy + 76);
      if (m.score) {
        var bx = W - pad - 214, by = 96;
        g.strokeStyle = "rgba(201,162,39,0.7)"; g.lineWidth = 2;
        rrect(g, bx, by, 214, 56, 28); g.stroke();
        g.fillStyle = GOLD; g.font = "700 22px " + FONT_KR; g.textAlign = "center";
        g.fillText("QUALITY " + m.score, bx + 107, by + 17);
        g.textAlign = "left";
      }
    }
    function showCard(run) {
      if (!built) build();
      var m = (run && run.export && run.export.model) || cardModel(run || lastRun, lastText);
      drawCard(refs.canvas, m);
      var n = document.getElementById("agPng");
      if (!n) return;
      n.hidden = false; n.classList.add("on");
      toast("1080×1350 카드를 만들었습니다 — 🖼️ PNG 저장");
    }
    function downloadPNG(cnv) {
      if (!cnv) return;
      var d = new Date();
      var name = "캡틴AI-카드-" + ymd(d).replace(/-/g, "") + "-" + hhmm(d).replace(":", "") + ".png";
      try {
        cnv.toBlob(function (b) {
          if (!b) { toast("PNG를 만들지 못했습니다 — 다시 시도해 주세요"); return; }
          var a = document.createElement("a");
          a.href = URL.createObjectURL(b);
          a.download = name;
          document.body.appendChild(a); a.click();
          setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 900);
          toast("🖼️ PNG 카드(1080×1350)를 저장했습니다");
        }, "image/png");
      } catch (e) { toast("이 브라우저에서는 PNG 저장을 지원하지 않습니다"); }
    }

    /* ══════════ V2 · GitHub 쓰기(관리자 + PAT + 승인 게이트) ══════════ */
    function paintGh() {
      if (!refs.ghMode) return;
      var issue = refs.ghMode.value === "issue";
      refs.ghPath.hidden = issue;
      refs.ghTitle.hidden = !issue;
      refs.ghState.textContent = ghReady() ? "🛡️ 승인 게이트 필수 · PAT 연결됨" : "🛡️ 승인 게이트 필수 · PAT 미연결";
    }
    function ghPreset() {
      var mode = refs.ghMode.value === "issue" ? "issue" : "file";
      var g = {
        repo: refs.ghRepo.value.trim(), mode: mode,
        path: mode === "file" ? refs.ghPath.value.trim() : "",
        message: refs.ghMsg.value.trim(),
        title: mode === "issue" ? refs.ghTitle.value.trim() : "",
        content: refs.ghBody.value
      };
      if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(g.repo)) return { err: "저장소를 소유자/저장소 형식으로 적어 주세요" };
      if (mode === "file" && !g.path) return { err: "저장할 파일 경로를 적어 주세요" };
      if (!String(g.content).trim()) return { err: "올릴 내용을 적어 주세요" };
      if (mode === "issue" && !g.title) g.title = clip(plain(g.content.split("\n")[0]), 80);
      if (!g.message) g.message = mode === "issue" ? "chore: 캡틴 AI 이슈" : "docs: 캡틴 AI 보고서";
      var instr = "repo: " + g.repo + ", " + (mode === "issue" ? "issue" : "path: " + g.path) + ", message: " + g.message;
      return {
        under: {
          goal: "GitHub " + (mode === "issue" ? "이슈 생성" : "파일 커밋") + " — " + g.repo + (g.path ? " / " + g.path : ""),
          deliverable: mode === "issue" ? "GitHub 이슈 주소" : "GitHub 커밋 주소",
          constraints: ["관리자 모드 + 이번 탭 PAT", "승인 게이트 필수", "비밀값 0건", "비용 0원"],
          risks: ["GitHub 저장소에 실제로 기록됩니다"],
          needsApproval: true, approvalReasons: ["GitHub 원격 쓰기"], keywords: ["github", "commit"], fallback: false
        },
        plan: { steps: [{
          idx: 0, title: mode === "issue" ? "GitHub 이슈 생성" : "GitHub 파일 커밋",
          adapter: "github.write", instruction: instr, output: "커밋·이슈 주소",
          approval: true, risks: ["GitHub 저장소에 실제로 기록됩니다"], gh: g
        }] }
      };
    }

    function copyText(text, done) {
      var ok = function () { toast(done); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(ok, function () { legacyCopy(text, ok); });
      } else legacyCopy(text, ok);
    }
    function legacyCopy(text, done) {
      try {
        var ta = document.createElement("textarea");
        ta.value = text; ta.style.position = "fixed"; ta.style.top = "-1000px";
        document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove(); done();
      } catch (e) { toast("복사하지 못했습니다 — 길게 눌러 선택해 주세요"); }
    }
    function clearAll() {
      if (running) { toast("실행 중에는 지울 수 없습니다"); return; }
      resetView();
      lastText = ""; lastRun = null; lastSum = null;
      try { localStorage.removeItem(K.last); } catch (e) {}
      toast("지금 화면의 로그와 결과를 지웠습니다(히스토리는 남아 있습니다)");
    }

    /* 지난 실행 저장·복원 + 히스토리 */
    function record(run, text, sum, mode) {
      return {
        id: "h" + run.started.toString(36),
        at: run.started, mode: mode || "task",
        task: clip(run.task, 240),
        log: run.log.slice(-80).map(function (e) { return { t: e.t, phase: e.phase, msg: clip(e.msg, 200), meta: clip(e.meta, 80), status: e.status }; }),
        und: run.understanding,
        plan: run.plan ? { steps: run.plan.steps.map(function (s) { return { title: s.title, adapter: s.adapter, instruction: clip(s.instruction, 130), output: s.output || "", approval: !!s.approval, skipped: !!s.skipped }; }) } : null,
        text: clip(text, 12000), sum: sum, score: run.score || 0
      };
    }
    function saveLast(run, text, sum, mode) {
      lastText = text;
      var rec = record(run, text, sum, mode);
      histSave(rec);
      lsSet(K.last, rec);
      renderHist();
      return rec;
    }
    function loadRecord(rec) {
      if (!rec) return toast("불러올 기록이 없습니다");
      resetView();
      lastRun = { started: rec.at, task: rec.task || "", understanding: rec.und || null };
      lastText = rec.text || "";
      lastMode = rec.mode || "task";
      refs.input.value = rec.task || "";
      document.getElementById("agLogCard").hidden = false;
      (rec.log || []).forEach(function (e) { refs.rows.appendChild(row(e)); });
      if (rec.und) under(rec.und);
      if (rec.plan && rec.plan.steps) { plan(rec.plan); document.getElementById("agPlanCard").hidden = false; }
      if (rec.text) output(rec.text, rec.sum || { steps: 0, done: 0, skipped: 0, score: rec.score || 0, repairs: 0, engines: [], ms: 0 }, true);
      setProgress(100);
      refs.dots.forEach(function (d) { d.classList.add("done"); });
      log({ t: Date.now(), phase: 0, msg: "히스토리(" + hhmmss(rec.at) + ")를 불러왔습니다. 그대로 다시 돌리려면 실행을 누르세요.", meta: rec.mode === "nighthawk" ? "관제" : "일반", status: "" });
    }
    function restore() {
      var last = histList()[0] || lsGet(K.last, null);
      if (!last || !last.at) return;
      loadRecord(last);
    }
    var lastMode = "task";
    function renderHist() {
      var card = document.getElementById("agHistCard");
      if (!card) return;
      var list = histList();
      refs.histList.replaceChildren();
      card.hidden = !list.length;
      refs.histCount.textContent = list.length ? list.length + "건 · 최근 " + hhmmss(list[0].at) : "";
      list.forEach(function (rec) {
        var rowEl = el("div", "ag-hrow");
        var t = el("div", "ag-ht");
        t.appendChild(el("b", null, (rec.mode === "nighthawk" ? "🛰 " : "") + clip(rec.task || "", 60)));
        t.appendChild(el("span", null, hhmmss(rec.at) + " · " + (rec.sum && rec.sum.done ? rec.sum.done + "/" + rec.sum.steps + "단계" : "기록") + " · " + (rec.score || 0) + "점"));
        rowEl.appendChild(t);
        var a = el("button", "btn sm", "다시 보기"); a.type = "button";
        a.addEventListener("click", function () { if (running) return toast("실행 중에는 불러올 수 없습니다"); loadRecord(rec); });
        var b = el("button", "btn sm", "재실행"); b.type = "button";
        b.addEventListener("click", function () {
          if (running) return toast("실행 중입니다");
          refs.input.value = rec.task || "";
          start(rec.mode === "nighthawk" ? "nighthawk" : null);
        });
        var x = el("button", "ag-hx", "✕"); x.type = "button";
        x.setAttribute("aria-label", "이 기록 지우기");
        x.addEventListener("click", function () { histDrop(rec.id); renderHist(); });
        var acts = el("div", "ag-ha");
        acts.appendChild(a); acts.appendChild(b); acts.appendChild(x);
        rowEl.appendChild(acts);
        refs.histList.appendChild(rowEl);
      });
    }

    /* PAT 연결(관리자 모드) */
    function paintPat() {
      var p = patGet();
      refs.patState.textContent = p ? "연결됨 · 끝 " + p.slice(-4) : "미연결";
      refs.patDel.hidden = !p;
      paintGh();
    }
    async function patConnect() {
      var v = refs.patInput.value.trim();
      if (!v) { refs.patInput.focus(); return; }
      if (v.length < 20) { toast("PAT가 짧습니다 — 다시 확인해 주세요"); return; }
      refs.patSave.disabled = true; refs.patSave.textContent = "확인 중…";
      try {
        var r = await fetch("https://api.github.com/repos/" + NH_REPO, { headers: { "Authorization": "Bearer " + v, "Accept": "application/vnd.github+json" } });
        if (r.ok) {
          patSet(v);
          refs.patInput.value = "";
          paintPat();
          toast("원격 실행을 연결했습니다. 실행마다 승인 게이트가 뜹니다.");
        } else {
          toast(r.status === 401 ? "PAT가 올바르지 않습니다" : "이 PAT로 저장소를 읽을 수 없습니다 (HTTP " + r.status + ")");
        }
      } catch (e) {
        toast("확인하지 못했습니다 — 네트워크를 확인해 주세요");
      } finally {
        refs.patSave.disabled = false; refs.patSave.textContent = "연결";
      }
    }

    function engineLine() {
      var b = bridge();
      if (!b) return "앱 엔진 연결 없음 · 새로고침 필요";
      var av = (typeof b.available === "function" ? b.available() : []) || [];
      if (!av.length) return "무료 엔진 없음";
      var names = av.map(engineName).join(" · ");
      var noKey = av.length === 1 && av[0] === "pollinations";
      return noKey ? "키 없음 · 무키 백업만 (느림)" : names + " 준비됨";
    }

    /* 열고 닫기 */
    function open() {
      build();
      if (!root.hidden) return;
      lsSet(NS + "seen", true);
      var b0 = document.getElementById("agentBtn");
      if (b0) b0.classList.remove("ag-new");
      root.hidden = false;
      root.classList.add("on");
      document.body.classList.add("body-ag");
      refs.engineState.textContent = engineLine();
      paintPat();
      renderHist();
      if (!refs.rows.children.length) {
        restore();
        if (!refs.rows.children.length) { setProgress(0); }
      }
      var b = bridge();
      var noKey = b && typeof b.available === "function" && (b.available() || []).join() === "pollinations";
      if (noKey && refs.note.hidden) {
        note("지금은 무료 키가 없어 무키 백업(Pollinations)으로만 돌아요. 45초에 1회 한도라 6단계가 중간에 멈출 수 있어요. 왼쪽 ☰ › 설정에서 Gemini 무료 키 하나만 넣으면 훨씬 빨라져요.", true);
      }
      try { refs.input.focus({ preventScroll: true }); } catch (e) {}
    }
    function closePanel() {
      if (!root) return;
      if (pendingGate) settleGate({ action: "reject" });
      root.hidden = true;
      root.classList.remove("on");
      document.body.classList.remove("body-ag");
    }
    function isOpen() { return !!(root && !root.hidden); }

    return { build: build, open: open, close: closePanel, isOpen: isOpen, start: start, refs: refs, _log: log, showReport: showReport, showCard: showCard, printReport: printReport };
  })();

  /* ═══════════════════════════ 7. 부트 — 상단 버튼에 연결 ═══════════════════════════ */
  function boot() {
    UI.build();
    var btn = document.getElementById("agentBtn");
    if (btn) {
      if (!lsGet(NS + "seen", false)) btn.classList.add("ag-new");
      btn.addEventListener("click", function () { UI.isOpen() ? UI.close() : UI.open(); });
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  /* 실행 중 참조(중지용) — runAgent 내부 run 객체를 밖에서 멈출 수 있게 */
  window.CaptainAgent = {
    version: VERSION,
    open: function () { UI.open(); },
    close: function () { UI.close(); },
    adapters: Adapters.list,
    run: async function (task) {
      return runAgent(task, {
        phase: function () {}, progress: function () {}, log: function () {}, under: function () {},
        plan: function () {}, stepState: function () {}, output: function () {}, finish: function () {}, gate: async function () { return { action: "approve" }; }
      }, { stop: false });
    },
    score: function (text) { return scoreAnswer(text); },
    mask: function (text) { return maskText(text); },
    risks: function (text) { return risksIn(text).map(function (r) { return r.label; }); },
    route: function (text) { return routeTools(text); },
    report: function (run, text) { return reportModel(run, text); },
    card: function (run, text) { return cardModel(run, text); },
    gh: function (step) { return ghParse(step); },
    githubReady: function () { return ghReady(); },
    openReport: function (run) { UI.showReport(run); },
    openCard: function (run) { UI.showCard(run); },
    nighthawk: async function () { return nhCollect(); },
    history: function () { return histList(); },
    pat: { set: patSet, has: function () { return !!patGet(); }, tail: patTail }
  };
})();
