/* 믿음AI 오토파일럿 — 무료 키(Gemini·Groq·OpenRouter)로 여러 단계를 스스로 이어 쓰는 실행기.
   키는 믿음AI와 같은 저장소(mas.keys / mas.groqKey / mas.orKey)를 쓴다. 같은 주소라 그대로 공유된다.
   원칙: 0원(무료 키만) · 법적 위험 표현 차단 · 실명 미노출 · 로그인/결제는 피클이 처리. */
(function () {
  "use strict";
  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var RUNS_KEY = "nh.auto.runs";
  var IDEAS_KEY = "nh.ideas.v1";
  var LIVE_KEY = "nh.live.v1";
  var running = false;
  var discovering = false;
  var dead = {};

  /* ── 법적 안전 장치 ── */
  var REPLACE = [
    [/고수익\s*보장/g, "고수익을 약속하지 않음"],
    [/수익\s*보장/g, "수익을 약속하지 않음"],
    [/원금\s*보장/g, "원금을 약속하지 않음"],
    [/확정\s*수익/g, "확정되지 않은 수익"],
    [/투자\s*권유/g, "정보 제공"],
    [/100%\s*수익/g, "수익은 보장되지 않음"],
    [/손실\s*없/g, "손실 가능성도 있음"],
    [/매수/g, "관심 목록에 담기"],
    [/매도/g, "정리 검토"],
    [/목표가/g, "참고 가격"],
    [/손절/g, "위험 관리 기준"],
    [/익절/g, "이익 실현 기준"],
    [/수익보장/g, "수익을 약속하지 않음"],
    [/원금보장/g, "원금을 약속하지 않음"]
  ];
  function sanitize(text) {
    var hits = 0;
    var out = String(text || "");
    REPLACE.forEach(function (pair) {
      out = out.replace(pair[0], function () { hits++; return pair[1]; });
    });
    return { text: out, hits: hits };
  }
  var DISCLAIMER = "\n\n---\n\n> **법적 안내** — 이 글은 AI가 만든 초안입니다. 숫자·일정·가격은 원문 공고나 정산 화면으로 확인한 뒤 쓰세요. " +
    "실명·계좌번호·주민등록번호는 넣지 않았고 브랜드명(머니아카이브랩)만 씁니다. 투자·세무 판단은 전문가 상담이 필요하며, 이 문서는 매매 판단이나 수익을 약속하지 않습니다.\n";

  /* ── 키 (믿음AI 호환) ── */
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } }
  function geminiKeys() {
    var out = [];
    try {
      var a = JSON.parse(lsGet("mas.keys") || "[]");
      if (Array.isArray(a)) out = a.filter(function (x) { return typeof x === "string" && x.trim(); }).map(function (x) { return x.trim(); });
    } catch (e) {}
    if (!out.length) {
      var legacy = (lsGet("mas.key") || "").trim();
      if (legacy) out = [legacy];
    }
    return out.slice(0, 5);
  }
  function groqKey() { return (lsGet("mas.groqKey") || "").trim(); }
  function orKey() { return (lsGet("mas.orKey") || "").trim(); }

  /* 2026-12-11 실호출 재확인(무료 키): 3.1 flash-lite 0.39초로 가장 빠름 · 3.5 flash 3.1초 · 3.5 flash-lite 7.6초.
     flash-lite-latest·3.8 flash·flash-latest는 20초 넘게 무응답이라 뒤로 뺐다. llama-3.3은 퇴역(404). */
  var GEMINI_MODELS = ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.6-flash", "gemini-flash-lite-latest", "gemini-3.8-flash", "gemini-3.7-flash", "gemini-flash-latest"];
  var GROQ_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"];
  var GH_MODELS = ["openai/gpt-4o", "openai/gpt-4.1", "openai/gpt-4o-mini"];
  /* 2026-12-11 실호출: nemotron-3-nano 1.6초(본문 정상) → nemotron-3.5-lightning 1.7~4.4초.
     gemma-4-26b는 업스트림 공유 풀 429, lfm-3·muse-ember는 본문이 비어(finish=length) 뒤로. */
  var OR_MODELS = ["nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "nvidia/nemotron-3.5-lightning:free", "google/gemma-4-26b-a4b-it:free", "nvidia/nemotron-3-ultra-550b-a55b:free", "liquid/lfm-3-1.7b:free"];

  function ghKey() { return (lsGet("mas.ghKey") || lsGet("nh.gh.pat") || "").trim(); }

  /* ⚡ 초고속 전용 게이트웨이(2026-12-14) — 키는 Render 서버에만 있고 이 페이지에는 없다.
     대표님 폰에 키가 하나도 없어도 '무키 백업(45초에 1회)' 대신 1초대 엔진으로 돈다. */
  var PROXY = {
    url: "https://donjul-api.onrender.com/api/v1/chat/completions",
    warm: "https://donjul-api.onrender.com/api/ai/warm",
    token: "FklXY-saxtpIB4tanzAVCmU1",
    models: ["gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-3.6-flash"],
    lastWarm: 0
  };
  function proxyWarm(force) {
    var t = Date.now();
    if (!force && t - (PROXY.lastWarm || 0) < 240000) return;
    PROXY.lastWarm = t;
    try { fetch(PROXY.warm, { mode: "cors", cache: "no-store" }).catch(function () {}); } catch (e) {}
  }
  /* 서버 게이트웨이(초고속 엔진)가 지금 이 기기에서 실제로 닿는지 — 화면 배지용.
     2026-12-15 대표 지적: 기기에 키가 없다고 '키 없음'으로 보이면 안 된다(서버 키로 돈다). */
  var proxyAlive = null, proxyCheckedAt = 0;
  function proxyOn() {
    return engines().some(function (e) { return e.engine === "proxy"; });
  }
  function proxyHealth(ms) {
    if (!proxyOn()) return Promise.resolve(false);
    var t = Date.now();
    if (proxyAlive !== null && t - proxyCheckedAt < 300000) return Promise.resolve(proxyAlive);
    return fetchTimeout(PROXY.warm + (PROXY.warm.indexOf("?") < 0 ? "?" : "&") + "t=" + t,
                        { mode: "cors", cache: "no-store" }, ms || 7000)
      .then(function (r) { return r.json(); })
      .then(function (j) {
        proxyAlive = !!(j && j.ok !== false && ((j.gemini || 0) + (j.groq || 0) > 0));
        proxyCheckedAt = Date.now();
        return proxyAlive;
      })
      .catch(function () { proxyAlive = false; proxyCheckedAt = Date.now(); return false; });
  }
  try {
    proxyWarm(true);
    setInterval(function () { if (!document.hidden) proxyWarm(false); }, 240000);
    document.addEventListener("visibilitychange", function () { if (!document.hidden) proxyWarm(false); });
  } catch (e) {}

  function engines() {
    var list = [];
    geminiKeys().forEach(function (k, i) {
      list.push({ id: "gemini" + i, engine: "gemini", label: "Gemini #" + (i + 1), key: k, models: GEMINI_MODELS });
    });
    if (groqKey()) list.push({ id: "groq", engine: "groq", label: "Groq", key: groqKey(), models: GROQ_MODELS });
    if (ghKey()) list.push({ id: "github", engine: "github", label: "ChatGPT(GitHub Models)", key: ghKey(), models: GH_MODELS });
    if (orKey()) list.push({ id: "openrouter", engine: "openrouter", label: "OpenRouter", key: orKey(), models: OR_MODELS });
    /* 키가 하나도 없으면 서버 보관 키로 도는 초고속 엔진을 **맨 앞**에 둔다.
       (무키 백업은 IP당 45초 1회라 단계마다 멈춘다 — 마지막 구급차로만 남긴다.) */
    if (!list.length) list.push({ id: "proxy", engine: "proxy", label: "초고속 엔진", key: "", models: PROXY.models });
    list.push({ id: "pollinations", engine: "pollinations", label: "무키 백업", key: "", models: ["openai"] });
    return list;
  }

  function fetchTimeout(url, opts, ms) {
    var ctl = new AbortController();
    var timer = setTimeout(function () { ctl.abort(); }, ms);
    opts = opts || {};
    opts.signal = ctl.signal;
    return fetch(url, opts).finally(function () { clearTimeout(timer); });
  }

  /* 응답 본문의 오류 사유를 짧게 붙인다(키 자체는 절대 출력하지 않는다). */
  function httpErr(res) {
    return res.text().then(function (t) {
      var msg = "";
      try {
        var j = JSON.parse(t);
        msg = (j.error && (j.error.message || j.error.status)) || (j.message || "");
      } catch (e) {
        msg = String(t || "").slice(0, 120);
      }
      msg = String(msg).replace(/\s+/g, " ").slice(0, 90);
      return new Error("HTTP " + res.status + (msg ? " · " + msg : ""));
    }).catch(function () { return new Error("HTTP " + res.status); });
  }

  function geminiBody(system, user, ground) {
    var body = {
      system_instruction: { parts: [{ text: system }] },
      contents: [{ role: "user", parts: [{ text: user }] }],
      generationConfig: { temperature: 0.75, maxOutputTokens: 4096 }
    };
    if (ground) body.tools = [{ google_search: {} }];   // Gemini 검색 그라운딩(무료 티어에서 되면 사용)
    return body;
  }

  function callGemini(eng, model, system, user, ground) {
    var url = "https://generativelanguage.googleapis.com/v1beta/models/" + encodeURIComponent(model) +
      ":generateContent?key=" + encodeURIComponent(eng.key);

    function once(useGround) {
      return fetchTimeout(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(geminiBody(system, user, useGround))
      }, 90000).then(function (res) {
        if (res.status === 400 && useGround) return once(false);   // 그라운딩 미지원 → 일반 호출로 폴백
        if (!res.ok) return httpErr(res).then(function (e) { throw e; });
        return res.json().then(function (body) {
          var cand = (body.candidates || [])[0] || {};
          var parts = (cand.content && cand.content.parts) || [];
          var text = parts.map(function (p) { return p.text || ""; }).join("").trim();
          if (!text) throw new Error("빈 응답");
          var gm = cand.groundingMetadata || body.groundingMetadata;
          var sources = [];
          if (gm && Array.isArray(gm.groundingChunks)) {
            gm.groundingChunks.forEach(function (c) {
              if (c.web && c.web.uri) sources.push({ title: c.web.title || "", url: c.web.uri });
            });
          }
          return { text: text, sources: sources.slice(0, 4), grounded: !!gm };
        });
      });
    }
    return once(!!ground);
  }

  function callOpenAI(eng, model, system, user) {
    var url = eng.engine === "proxy"
      ? PROXY.url
      : eng.engine === "groq"
      ? "https://api.groq.com/openai/v1/chat/completions"
      : eng.engine === "github"
        ? "https://models.github.ai/inference/chat/completions"
        : eng.engine === "pollinations"
          ? "https://text.pollinations.ai/openai"
          : "https://openrouter.ai/api/v1/chat/completions";
    var headers = { "Content-Type": "application/json" };
    if (eng.key) headers["Authorization"] = "Bearer " + eng.key;
    if (eng.engine === "proxy") headers["X-Proxy-Token"] = PROXY.token;   // 키는 서버에만
    if (eng.engine === "openrouter") {
      headers["HTTP-Referer"] = "https://wewinjps.github.io/nighthawk-command/";
      headers["X-Title"] = "Nighthawk Command Center";
    }
    if (eng.engine === "github") {
      headers["Accept"] = "application/json";
      headers["X-GitHub-Api-Version"] = "2022-11-28";
    }
    return fetchTimeout(url, {
      method: "POST",
      headers: headers,
      body: JSON.stringify({
        model: model,
        messages: [{ role: "system", content: system }, { role: "user", content: user }],
        temperature: 0.75,
        max_tokens: 4096
      })
    }, 90000).then(function (res) {
      if (!res.ok) return httpErr(res).then(function (e) { throw e; });
      return res.json();
    }).then(function (body) {
      var text = String((((body.choices || [])[0] || {}).message || {}).content || "").trim();
      if (!text) throw new Error("빈 응답");
      return text;
    });
  }

  /* 한 엔진 안에서 모델을 차례로 시도한다(엔진 하나 = 초안 한 곳). */
  function callEngine(eng, system, user, opts) {
    var ground = !!(opts && opts.ground);
    function tryModel(j) {
      if (j >= eng.models.length) return Promise.reject(new Error(eng.label + " · 사용할 모델이 없습니다"));
      var model = eng.models[j];
      return (eng.engine === "gemini"
        ? callGemini(eng, model, system, user, ground)
        : callOpenAI(eng, model, system, user).then(function (text) { return { text: text, sources: [], grounded: false }; })
      ).then(function (r) {
        return { text: r.text, sources: r.sources || [], grounded: !!r.grounded, engine: eng.label, model: model, provider: eng.engine };
      }).catch(function (err) {
        var msg = String((err && err.message) || err);
        if (/HTTP 401|HTTP 403/.test(msg)) dead[eng.id] = true;      // 키 거부만 엔진 사망 처리(429는 다음 모델로)
        if (/HTTP 429/.test(msg)) dead[eng.id + "|429"] = true;
        return tryModel(j + 1);
      });
    }
    return tryModel(0);
  }

  function callAI(system, user, opts) {
    var list = engines().filter(function (e) { return !dead[e.id]; });
    if (!list.length) return Promise.reject(new Error("무료 키도 없고 무키 백업도 응답하지 않습니다. 위 칸에 Gemini·Groq·OpenRouter 키를 넣어 주세요."));
    var errors = [];
    function note(label, msg) {
      var clean = String(msg).replace(/\s+/g, " ").trim();
      if (/API key not valid|API_KEY_INVALID|invalid api key/i.test(clean)) clean = "키가 유효하지 않습니다(새 키 필요)";
      var line = label + " · " + clean;
      if (errors.indexOf(line) < 0) errors.push(line);
    }
    function tryEngine(i) {
      if (i >= list.length) {
        return Promise.reject(new Error("모든 엔진이 응답하지 않았습니다.\n" + errors.slice(0, 6).join("\n")));
      }
      var eng = list[i];
      return callEngine(eng, system, user, opts).catch(function (err) {
        note(eng.label, String((err && err.message) || err));
        return tryEngine(i + 1);
      });
    }
    return tryEngine(0);
  }

  /* ── 4축 병렬 초안 → 교차검증 → 통합 (믿음AI와 같은 방식) ──
     키가 2개 이상이면 성격이 다른 두 엔진이 동시에 답하고, 주 엔진이 하나로 합친다.
     키가 1개면 그 엔진으로 즉답(추가 지연 0). 보조 초안은 12초에서 끊는다. */
  var ENS_MS = 12000;
  function callEnsemble(system, user, opts) {
    var list = engines().filter(function (e) { return !dead[e.id] && e.engine !== "pollinations"; });
    if (list.length < 2) return callAI(system, user, opts);
    var primary = list[0];
    var secondary = list.filter(function (e) { return e.engine !== primary.engine; })[0] || list[1];
    var draftSystem = system + "\n\n[역할] 너는 이 요청을 맡은 전문가다. 확인된 사실과 근거를 중심으로 사용자가 바로 쓸 수 있는 완성된 답안만 쓰고, 다른 AI나 비교 이야기는 하지 않는다.";
    var a = callEngine(primary, system, user, opts).then(function (r) { return { ok: true, r: r }; }).catch(function (e) { return { ok: false, e: e }; });
    var b = Promise.race([
      callEngine(secondary, draftSystem, user, {}).then(function (r) { return { ok: true, r: r }; }).catch(function (e) { return { ok: false, e: e }; }),
      new Promise(function (res) { setTimeout(function () { res({ ok: false, e: new Error("보조 초안 시간 초과") }); }, ENS_MS); })
    ]);
    return Promise.all([a, b]).then(function (pair) {
      var A = pair[0], B = pair[1];
      if (!A.ok && !B.ok) {
        /* 키 엔진이 모두 막혔을 때(키 만료·지역 차단·한도)에도 답이 나오게 무키 백업까지 내린다.
           믿음AI의 0원 원칙: 유료 결제 없이도 이 화면의 초안은 나와야 한다. */
        return callAI(system, user, opts).catch(function () { return Promise.reject(A.e); });
      }
      if (!A.ok) return B.r;
      if (!B.ok) return Object.assign({}, A.r, { engine: A.r.engine + " (단일)", note: "보조 엔진 응답 없음" });
      var synthSystem = system + "\n\n[역할] 너는 여러 AI의 답안을 교차검증해 '하나의 최종 답안'을 쓰는 편집자다. 독자가 이 답 하나만 읽고 바로 행동할 수 있게 쓴다.";
      var synthUser = "[요청]\n" + user + "\n\n[답안 A · " + A.r.engine + " " + A.r.model + "]\n" + String(A.r.text).slice(0, 5000) +
        "\n\n[답안 B · " + B.r.engine + " " + B.r.model + "]\n" + String(B.r.text).slice(0, 5000) +
        "\n\n[규칙] 1. 공통된 사실을 뼈대로. 2. 다른 부분은 근거가 분명한 쪽 채택, 확실치 않으면 '확인 필요'. 3. 빠진 주의점·예외를 보완. 4. 비교·메타 설명 없이 최종 답안만. 5. 한국어.";
      return callEngine(primary, synthSystem, synthUser, {}).then(function (s) {
        return { text: s.text, sources: A.r.sources || [], grounded: false,
          engine: "⚡ " + A.r.engine + "+" + B.r.engine, model: s.model, ensemble: true,
          drafts: [{ engine: B.r.engine, model: B.r.model, text: String(B.r.text).slice(0, 1200) }] };
      }).catch(function () { return A.r; });
    });
  }

  /* ── 실시간 공개 데이터 조회 (키 없이, CORS 허용된 곳만) ── */
  function research(query) {
    var q = encodeURIComponent(query || "money tips");
    var jobs = [];
    jobs.push(fetchTimeout("https://hn.algolia.com/api/v1/search?query=" + q + "&tags=story&hitsPerPage=4", {}, 9000)
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        if (!j) return null;
        return {
          kind: "Hacker News",
          items: (j.hits || []).slice(0, 4).map(function (h) {
            return { title: h.title || "", url: h.url || ("https://news.ycombinator.com/item?id=" + h.objectID), meta: (h.points || 0) + "점 · " + String(h.created_at || "").slice(0, 10) };
          })
        };
      }).catch(function () { return null; }));
    jobs.push(fetchTimeout("https://api.github.com/search/repositories?q=" + q + "&sort=stars&per_page=3", {}, 9000)
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        if (!j) return null;
        return {
          kind: "GitHub",
          items: (j.items || []).slice(0, 3).map(function (x) {
            return { title: x.full_name, url: x.html_url, meta: (x.stargazers_count || 0) + "★ · " + String(x.description || "").slice(0, 70) };
          })
        };
      }).catch(function () { return null; }));
    return Promise.all(jobs).then(function (list) {
      var out = list.filter(function (x) { return x && x.items && x.items.length; });
      if (!out.length) return { text: "", items: [] };
      var lines = [];
      var flat = [];
      out.forEach(function (g) {
        lines.push("· " + g.kind);
        g.items.forEach(function (it) {
          lines.push("  - " + it.title + " (" + it.meta + ")");
          flat.push(it);
        });
      });
      return { text: lines.join("\n"), items: flat.slice(0, 6) };
    });
  }

  /* ── 사실 재료 ── */
  function dday(iso) {
    var ms = new Date(iso).getTime() - Date.now();
    if (!isFinite(ms)) return "";
    var d = Math.ceil(ms / 86400000);
    return d >= 0 ? "D-" + d : "지남";
  }
  function factsBlock() {
    var D = window.NH || {};
    var out = [];
    out.push("오늘: " + new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", dateStyle: "full" }).format(new Date()) + " (KST)");
    var soon = (D.contests || []).filter(function (c) {
      var t = new Date(c.date).getTime() - Date.now();
      return t > 0 && t < 21 * 86400000;
    }).sort(function (a, b) { return new Date(a.date) - new Date(b.date); }).slice(0, 6);
    if (soon.length) {
      out.push("3주 안 일정(내부 기록): " + soon.map(function (c) {
        return c.name + "(" + c.kind + " " + dday(c.date) + ")";
      }).join(", "));
    }
    var health = healthLines();
    if (health.length) { out.push(""); out.push("[자동 점검 상세 — scripts/autopilot_sync.py 의 실측값]"); }
    health.forEach(function (l) { out.push(l); });
    if (D.channels) out.push("수익 채널 " + D.channels.length + "곳 운영 중");
    return out.join("\n");
  }

  /* ── 자동 점검 상세 — 빨간불(응답 없음)의 실제 코드·사유를 그대로 프롬프트에 넣는다.
     믿음AI가 '환율·잔액' 같은 다른 항목을 추측하지 않게 하는 근거가 된다. ── */
  function liveWhen(iso) {
    try {
      return new Intl.DateTimeFormat("ko-KR", {
        timeZone: "Asia/Seoul", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit", hour12: false
      }).format(new Date(iso));
    } catch (e) { return String(iso || ""); }
  }
  function downHint(t) {
    var note = String(t.note || "");
    var render = /\.onrender\.com/i.test(String(t.url || ""));
    if (render && (!t.status || t.status >= 500)) {
      return "Render 무료 티어 슬립(15분 미사용 시 잠들고 첫 요청 20~45초) 가능성 — 재시도·타임아웃 45초로 해결";
    }
    if (!t.status) return "연결 자체가 안 됨(타임아웃·DNS·서버 다운) — 주소·서버 상태 확인 필요";
    if (t.status === 404) return "주소가 바뀌었거나 삭제됨 — 링크 수정 필요";
    if (t.status === 429) return "요청 한도 초과(레이트 리밋) — 잠시 뒤 재시도하면 정상인 경우가 많음";
    if (t.status >= 500) return "서버 오류(5xx) — 사이트 쪽 장애, 우리 쪽 문제 아님";
    if (t.status >= 400) return "권한·경로 문제(4xx) — 주소·공개 설정 확인 필요";
    return note || "사유 미기록";
  }
  function healthLines() {
    var live = null;
    try { live = JSON.parse(lsGet(LIVE_KEY) || "null"); } catch (e) { live = null; }
    if (!live || !live.summary || !(live.targets || []).length) {
      return ["자동 점검 기록 없음 — 이 기기가 data/live-status.json 을 아직 못 읽었습니다."];
    }
    var s = live.summary || {};
    var ts = live.targets || [];
    var ok = ts.filter(function (t) { return t.ok; });
    var down = ts.filter(function (t) { return !t.ok; });
    var out = [];
    out.push("점검 시각 " + liveWhen(live.generated_at) + " · " + (live.runner === "github-actions" ? "GitHub Actions 무인 실행" : "수동 실행") +
      " · " + (s.up || 0) + "/" + (s.total || ts.length) + " 정상 · 평균 " + (s.avg_ms || 0) + "ms");
    out.push("정상 " + ok.length + "곳: " + ok.map(function (t) {
      return t.name + " " + (t.status || "?") + " " + t.ms + "ms";
    }).join(" · "));
    if (down.length) {
      out.push("응답 없음 " + down.length + "곳: " + down.map(function (t) { return t.name; }).join(", "));
      down.forEach(function (t) {
        var note = String(t.note || "");
        var why = note && note !== ("HTTP " + t.status) ? " · 사유 " + note : "";
        out.push("· " + t.name + " → " + (t.status ? "HTTP " + t.status : "응답 없음") + " · " + (t.ms || 0) + "ms" +
          why + " · " + t.url);
        out.push("   진단: " + downHint(t));
      });
    } else {
      out.push("응답 없음 0곳 — 15곳 모두 정상 응답");
    }
    var api = ts.filter(function (t) { return t.id === "donjul-api"; })[0];
    if (api && api.api && api.api.ok) out.push("돈줄 API 정상 · build " + (api.api.build || "?"));
    var b = (live.metrics && live.metrics.blog) || {};
    if (b.posts) out.push("영문 블로그 " + b.posts + "편 발행됨");
    var ti = (live.metrics && live.metrics.tistory) || {};
    if (ti.posts) out.push("티스토리 " + ti.posts + "편 발행됨");
    var fx = (live.metrics && live.metrics.fx) || {};
    if (fx.usd_krw) out.push("환율 USD/KRW " + fx.usd_krw);
    return out;
  }
  window.NH_HEALTH = { lines: healthLines, hint: downHint };

  var TASK_QUERY = {
    ebook: "digital product selling checklist",
    pin: "pinterest traffic tips",
    blog: "연말정산 지원금",
    gig: "freelance proposal template",
    contest: "AI hackathon 2026",
    brief: "AI automation small business"
  };

  var LINKS = [
    "그로블 전자책 4종 — https://www.groble.im/products/kWwmFx",
    "크티 전자책 13종 — https://ctee.kr/place/moneyarchivelab",
    "부크크 종이책 — https://bookk.co.kr/bookStore/6b0f51847c32e1dbc536acc3",
    "검로드 $9 트래커 — https://moneyarchivelab.gumroad.com",
    "돌파구 외주(자막·사업계획서) — https://dolpagu.com",
    "무료 계산기 10종 — https://wewinjps.github.io/moneytools/"
  ].join("\n- ");

  var SYS = [
    "너는 한국 1인 사업가(마트 점장 겸 온라인 판매자)의 실무를 대신하는 카피라이터이자 기획자다.",
    "규칙:",
    "1) 모르는 숫자·일정·가격은 지어내지 말고 '확인 필요'라고 표시한다.",
    "2) 과장·허위·보장 표현을 쓰지 않는다. 특히 매매 판단, 수익 보장, 원금 보장, 확정 수익 같은 표현은 절대 쓰지 않는다.",
    "3) 한국어로, 바로 복사해 쓸 수 있는 완성된 형태로 쓴다.",
    "4) 마크다운으로 쓰고, 표가 유용한 곳에는 표를 쓴다.",
    "5) 실명·계좌번호·주민등록번호 같은 민감정보는 쓰지 않는다. 브랜드명은 '머니아카이브랩'만 쓴다.",
    "6) 구매·문의로 이어지는 문장은 사용자가 판매·홍보 문구를 요청했을 때만 넣는다(강매·과장 금지, 요청 없으면 넣지 않는다).",
    "6-1) 이번에 요청받은 것만 쓴다. 요청받지 않은 카톡 요약본·파일·후속 제안을 습관적으로 덧붙이지 않는다. 링크는 파일이 아니라 https:// 주소로 쓴다.",
    "7) 사이트·API의 빨간불(응답 없음)·오류를 설명할 때는 [자동 점검 상세]의 실제 HTTP 코드·응답시간·사유만 근거로 쓴다. 확인되지 않은 원인(환율·잔액·서버 증설 등)을 추측해 단정하지 않고, 503·타임아웃이면 'Render 무료 서버 슬립(콜드 스타트)'처럼 상세에 적힌 사유만 말한다.",
    "8) 지적재산권은 공모전·지원사업 출품작·약관을 다룰 때만 적용한다. 그때는 권리 고지 문단을 넣고, 주최 측에 권리가 넘어가는 공모전은 대표 승인 없이 진행하지 않는다 — [지적재산권] 블록을 따른다. 일반 대화·앱·업무 지시에서는 지재권 문구를 꺼내지 않는다."
  ].join("\n");

  /* ── 지적재산권·법적 승계권 보호 원칙 (2026-12-11 대표 지시) ──
     대표 원문: "공모전할 때 모든 지적재산권이나 아이디어 법적 상속권 같은 내 것임을 증명하는 내용을 꼭 포함하라.
                공모전에 써서 뺏기는 거면 나에게 묻고 실행해야 한다는 거 믿음에게 꼭 심어둬"
     문구 원본은 data.js 의 window.NH.ipPolicy 하나이다. 없으면 아래 기본 문구를 쓴다. */
  var IPP = (window.NH && window.NH.ipPolicy) || {};
  var IP_NOTICE = IPP.notice ||
    "본 출품작에 대한 저작권(2차적 저작물 작성권 포함)·산업재산권, 아이디어·기획·노하우, 사업권 및 그 수익은 100% 창작자 장평세(대표)에게 귀속되며, ㈜선행(설립 예정 법인)과 창작자의 법정 상속인에게 승계됩니다. 주최·주관 기관은 수상 공표·수상작 소개·홍보 목적 범위 안에서만 이용할 수 있고, 별도 서면 동의 없이 2차적 이용·상업화·제3자 제공·독점 사용을 할 수 없습니다.";
  var IP_GATE_LIST = (IPP.gate && IPP.gate.length) ? IPP.gate :
    ["출품작 저작권(2차적 이용권 포함)의 주최 측 귀속·양도", "아이디어·기획의 무상 사용·2차 활용",
     "독점·전용 실시", "출품·응모만으로 권리가 넘어가는 조항", "향후 사업권·활용 범위 제한"];

  /* 공모전·지원사업 출품에 항상 붙는 절대 원칙 — 오토파일럿·직통 대화·항목 명령이 모두 쓴다
     (window.NH_AI.IP_GUARD). CONTEST_STD 끝에도 붙여 어떤 경로로 호출해도 빠지지 않게 한다. */
  var IP_GUARD = [
    "[지적재산권·법적 승계권 — 공모전·지원사업이면 어떤 작업에도 항상 적용 · 2026-12-11 대표 지시]",
    "1) 권리 고지 필수 — 출품작·기획서·제안서·발표자료·신청서·제출 메일처럼 글과 파일이 들어가는 모든 산출물에 아래 '권리 고지' 문단을 글자 그대로 넣는다. 이 문단이 빠진 산출물은 미완성으로 보고 스스로 다시 채워 쓴다.",
    "권리 고지: \"" + IP_NOTICE + "\"",
    "2) 권리 이전형 판정 — 공고·이용약관·참가 동의서에 다음 중 하나라도 있으면 '권리 이전형'으로 판정한다: " + IP_GATE_LIST.join(" / ") + ".",
    "3) 권리 이전형은 대표 승인 전 절대 금지 — 아이디어 정리·초안·기획서 작성·제출·접수·서명·메일 발송 등 어떤 형태로도 임의로 진행하지 않는다. 진행하려면 먼저 대표에게 (공모전명 | 주최 | 상금·혜택 | 문제 조항 원문 | 넘어가는 권리 범위 | 선택지: 조항 삭제 요청·비독점 협의·포기)를 표로 정리해 묻고, 대표가 '진행'이라고 명시적으로 승인한 뒤에만 실행한다.",
    "4) 조항을 확인하지 못했거나 문구가 예매하면 '확인 필요 — 권리 이전형으로 간주'로 처리하고 승인 전에는 진행하지 않는다.",
    "5) 대표 승인이 난 경우에도 산출물에 1)의 권리 고지를 넣고, 보고에 '대표 승인: 날짜·방법'을 한 줄로 남긴다."
  ].join("\n");

  /* ── 공모전 출품작 '1등 퀄리티' 공통 기준 — 다섯 가지를 모두 채운 결과만 통과 ──
     오토파일럿(공모전 작업)·직통 대화·항목 명령이 같은 문구를 쓴다(window.NH_AI.CONTEST_STD). */
  var CONTEST_STD = [
    "[공모전 출품작 1등 기준] 아래 5개를 모두 채운 결과만 낸다. 하나라도 비면 그 부분을 다시 써서 채운다.",
    "① 첫눈에 이해 — 난해한 은유·뜬금없는 설정 금지(예: 비무장지대의 양봉업자). 제목 한 줄만 읽어도 '누가·무엇으로·어떻게'가 보여야 한다. 순서는 한 문장 정의 → 실제 이용자 1명의 하루 → 작동 3단계. 비유는 쓰지 않거나 한 번만 쓴다.",
    "② 배점표 구조 — 공고의 평가 항목을 그대로 표로 옮긴다: 문제 정의 | 차별성 | 실현 가능성 | 사회적·경제적 파급효과(+공고에 있으면 창의성·완성도·지속가능성) + 배점 + 우리 답변 + 근거 + 예상 득점. 빈칸을 남기지 않고 배점이 큰 항목에 분량을 더 준다.",
    "③ 제출 가능 완성도 — 실제 수치(시장·이용자·단가, 근거가 없으면 '확인 필요'), 주 단위 일정표(1~4주·2~3개월·6개월), 0원 실행 예산표(항목 | 금액 | 0원인 이유: 무료 티어·자체 제작·기존 보유 자산), 담당과 산출물까지 적는다.",
    "④ 권리 고지 — 산출물 끝에 아래 '권리 고지' 문단을 글자 그대로 넣는다. 금지: 남의 이미지·폰트·음원·캐릭터·상표, 출처 불명 AI 생성물, 실명·계좌·주민번호 같은 민감정보, 수상·수익 보장 표현, 중복 출품 금지 위반.",
    "⑤ 권리 이전형 게이트 — 주최 측에 권리 귀속·2차 이용·독점 조항이 있으면 출품을 멈추고 대표 승인을 받는다(아래 [지적재산권] 원칙).",
    "",
    IP_GUARD
  ].join("\n");

  var PRODUCTS = [
    "「2026~2027 지원금·연말정산 실전 가이드」 9,900원 (A4 23쪽)",
    "「2026~2027 전세·월세·보증금 사기예방 체크북」 9,900원 (A4 23쪽)",
    "「2027 주식 기술적분석 실전 교과서」 9,900원 (A4 26쪽, 도해 17개)",
    "「미국주식·배당주 절세 & 월배당 가이드 2027」 9,900원",
    "번역 명저 『생각이 사람을 만든다』 $8 · 『부자가 되는 과학』 $9"
  ].join("\n- ");

  var TASKS = [
    {
      id: "ebook", name: "전자책·상품 홍보글", desc: "상품 선정 → 블로그형 홍보글 → SNS 카피 → 판매 페이지", hot: true,
      steps: [
        { t: "상품·타깃", p: function (c) {
          return "아래 상품 중 하나를 골라 판매글을 준비하세요.\n\n[상품]\n- " + PRODUCTS + "\n\n[링크]\n- " + LINKS +
            "\n\n[재료]\n" + c.facts + "\n\n[출력]\n1. 고른 상품과 이유\n2. 사는 사람(구체적 상황 2가지)\n" +
            "3. 이 상품이 줄이는 불편 3개\n4. 9,900원의 근거(분량·구성 대비)\n5. 사지 않을 사람 1명과 이유";
        } },
        { t: "블로그형 홍보글", p: function (c) {
          return "아래 준비로 블로그에 올릴 홍보글을 쓰세요.\n\n" + c.prev[0] + "\n\n[조건]\n- 1,200자 이상\n" +
            "- 도입은 광고가 아니라 정보로 시작(독자가 겪는 상황 2문장)\n- 중반에 실제로 얻는 것(목차·분량·예시)\n" +
            "- 과장·보장 금지, 숫자는 '확인 필요' 표시\n- 마지막에 상품 링크 1개와 무료 도구 링크 1개를 자연스럽게";
        } },
        { t: "SNS 카피 3종", p: function (c) {
          return "아래 글을 SNS용으로 줄이세요.\n\n" + c.prev[1].slice(0, 2500) + "\n\n[출력]\n" +
            "1. 인스타그램 캡션(첫 줄 훅 + 3줄 + 해시태그 8개)\n2. 스레드/엑스 1안(280자 이내)\n" +
            "3. 카카오톡 단체방 공유 1안(3줄, 링크 자리 표시)";
        } },
        { t: "판매 페이지 문구", p: function (c) {
          return "아래 내용으로 판매 페이지에 넣을 문구를 정리하세요.\n\n" + c.prev[1].slice(0, 2500) + "\n\n[구성]\n" +
            "1. 헤드라인 3안(각 25자 이내)\n2. 구성·분량·형식 안내\n3. 이런 분께 맞습니다 / 맞지 않습니다\n" +
            "4. 자주 묻는 질문 3개(전달 방식·환불·업데이트)\n5. 구매 전 확인 문장 1줄(가격·환불 규정은 확인 필요로 표시)";
        } }
      ]
    },
    {
      id: "pin", name: "핀·SNS 고전환 카피", desc: "핀 5종 → 해시태그·보드 → 클릭 유도", hot: true,
      steps: [
        { t: "핀 5종 기획", p: function (c) {
          return "핀터레스트에 올릴 핀 5종을 기획하세요.\n\n[재료]\n" + c.facts + "\n\n[링크]\n- " + LINKS +
            "\n\n[조건]\n- 주제는 돈 관리·연말정산·대출·부업 중\n- 각 핀: 제목(100자 이내, 검색어 포함), 설명(300자 이내), 이미지에 넣을 문구(12자 이내), 연결 링크";
        } },
        { t: "해시태그·보드", p: function (c) {
          return "아래 핀들을 보드에 배치하세요.\n\n" + c.prev[0] + "\n\n[출력]\n1. 보드 3개 이름과 각 보드에 넣을 핀\n" +
            "2. 핀마다 해시태그 6개(검색량 많은 일반어 + 구체어 섞기)\n3. 같은 핀을 블로그·인스타에 재활용하는 방법 2줄";
        } },
        { t: "클릭 유도 문구", p: function (c) {
          return "아래 핀의 클릭을 높일 문구를 만드세요.\n\n" + c.prev[0] + "\n\n[출력]\n" +
            "1. 이미지 안 문구 대안 5개(각 10자 이내)\n2. 설명 첫 문장 5개(각 40자 이내)\n3. 저장·클릭을 부르는 마지막 문장 3개";
        } }
      ]
    },
    {
      id: "blog", name: "블로그 초안", desc: "주제 → 목차 → 본문 → 제목·태그 → 검수",
      steps: [
        { t: "주제·타깃", p: function (c) {
          return "블로그 글 주제를 하나 고르세요.\n\n[재료]\n" + c.facts + "\n\n[조건]\n" +
            "- 독자: 30~50대 직장인·자영업자\n- 후보군: 2027 연말정산·지원금·대출·보험·절약·부업\n" +
            "- 검색해서 들어올 만한 질문 형태\n\n[출력]\n1. 주제(한 문장)\n2. 검색 의도 2줄\n3. 한 줄 약속\n4. 다른 각도 1가지\n5. 키워드 5개";
        } },
        { t: "목차·구조", p: function (c) {
          return "아래 주제로 목차를 만드세요.\n\n" + c.prev[0] + "\n\n[조건]\n- H2 5~7개, 각 H2 아래 핵심 2~3개\n" +
            "- 숫자·기한이 들어갈 자리 표시\n- 확인 필요 항목 표시\n\n[출력] 목차만";
        } },
        { t: "본문 초안", p: function (c) {
          return "아래 목차대로 본문을 쓰세요.\n\n[주제]\n" + c.prev[0] + "\n\n[목차]\n" + c.prev[1] + "\n\n[조건]\n" +
            "- 2,000자 이상\n- 도입 3문장 안에 결론\n- 표 1개 이상\n- 근거 없는 값은 '예시' 표시\n" +
            "- '결론적으로' 같은 상투적 표현 금지\n- 마지막에 오늘 바로 할 일 3개";
        } },
        { t: "제목·메타·태그", p: function (c) {
          return "아래 글의 제목과 메타를 만드세요.\n\n[본문]\n" + c.prev[2].slice(0, 3000) + "\n\n[출력]\n" +
            "1. 제목 5안(각 30자 이내)\n2. 메타 2안(각 80자 이내)\n3. 태그 10개\n4. 썸네일 문구 3안(각 12자 이내)";
        } },
        { t: "검수·발행 체크", p: function (c) {
          return "아래 글을 발행 전 검수하세요.\n\n[본문]\n" + c.prev[2].slice(0, 3000) + "\n\n[출력]\n" +
            "1. 사실 확인 필요 항목 표(항목 | 왜 | 확인처)\n2. 고칠 표현 3개와 대체 문장\n3. 발행 체크리스트 5줄";
        } }
      ]
    },
    {
      id: "gig", name: "돌파구·크몽 제안·응대", desc: "문의 응대 템플릿 → 제안서 → 견적·일정", hot: true,
      steps: [
        { t: "문의 응대 템플릿", p: function (c) {
          return "외주 플랫폼(돌파구·크몽)에서 자막 번역·사업계획서·업무자동화 주문이 들어왔을 때 쓸 응대 문구를 만드세요.\n\n[재료]\n" + c.facts +
            "\n\n[출력] 문의 유형 5개마다\n- 첫 답장(3줄)\n- 확인할 것 3가지\n- 일정·수정 범위 안내\n- 마무리 문장\n\n" +
            "유형: ①가격 문의 ②일정 문의 ③자료가 부족한 주문 ④수정 요청 ⑤환불·취소 요청";
        } },
        { t: "제안서 초안", p: function (c) {
          return "아래 응대 기준으로 사업계획서 작성 외주 제안서 1건을 쓰세요.\n\n" + c.prev[0].slice(0, 2000) +
            "\n\n[구성]\n1. 고객 상황 요약(빈칸 표시)\n2. 제공 범위(쪽수·항목·자료 조사 범위)\n3. 진행 일정(영업일 기준)\n" +
            "4. 수정 2회 포함 기준\n5. 고객이 준비할 자료\n6. 비용 안내 문구(금액은 확인 필요)\n\n[조건] 700자 이상, 정중하고 간결하게";
        } },
        { t: "견적·일정 안내", p: function (c) {
          return "아래 제안서를 기준으로 견적·일정 안내 문장을 만드세요.\n\n" + c.prev[1].slice(0, 2500) + "\n\n[출력]\n" +
            "1. 견적 안내 3줄(금액·포함 범위·결제 시점)\n2. 일정표(접수→초안→수정→납품)\n3. 추가 요청 시 규칙\n4. 납품 후 확인 요청 문장";
        } }
      ]
    },
    {
      id: "contest", name: "공모전 1등 출품작", desc: "공고 해부 → 컨셉 1안 확정 → 배점표 기획 → 제출본·권리 점검", hot: true,
      steps: [
        { t: "공고 해부", p: function (c) {
          return "공모전 공고를 심사위원 관점으로 해부하세요.\n\n[재료]\n" + c.facts + "\n\n[기준]\n" + CONTEST_STD +
            "\n\n[출력]\n1. 제출 요건표: 마감(일시·시각) | 제출 형식·분량 | 참가 자격 | 상금·발표일 | 금지·유의 사항\n" +
            "2. 심사 배점: 항목 | 배점 | 심사위원이 실제로 보는 것 | 감점 요인 (공고에 배점이 없으면 '추정' 표시)\n" +
            "3. 1등을 가르는 한 가지: 상위 3팀과 나머지를 나누는 기준 1개\n" +
            "4. 버려야 할 접근 2개와 이유(난해한 컨셉·설명이 필요한 기획 등)\n" +
            "5. 이미 가진 자산(앱 6종·전자책 6종·블로그 3개·0원 운영 경험) 중 그대로 쓸 수 있는 것 3개";
        } },
        { t: "컨셉 3안 → 1안 확정", p: function (c) {
          return "아래 공고 해부로 컨셉 3안을 만들고 1안을 확정하세요.\n\n" + c.prev[0] + "\n\n[기준]\n" + CONTEST_STD +
            "\n\n[출력]\n1. 3안 각각: 제목(설명 없이 이해되는 한 줄) / 누구의 어떤 문제 / 작동 3단계 / 배점 항목 중 강한 칸 2개 / 6개월 실현성(상·중·하)\n" +
            "2. 3초 테스트: 제목만 보고 옆 사람이 설명할 수 있는가(통과·실패 + 이유)\n" +
            "3. 확정 1안과 이유(배점 합계 기준), 버린 2안의 이유 1줄씩";
        } },
        { t: "배점표 기획서", p: function (c) {
          return "아래 확정 1안으로 제출 본문을 쓰세요.\n\n" + c.prev[1].slice(0, 4000) + "\n\n[기준]\n" + CONTEST_STD +
            "\n\n[구성]\n1. 한 문장 정의 + 제목 3안\n" +
            "2. 문제 정의: 누가·얼마나 겪는지, 근거 수치(없으면 '확인 필요')\n" +
            "3. 실제 이용자 1명의 하루(이름·상황·앱을 켜고 끄는 장면 3개)\n" +
            "4. 작동 3단계 + 화면 흐름\n" +
            "5. 차별성: 기존 대안 2개와 비교표(항목 | 기존 | 우리)\n" +
            "6. 실행 계획: 주 단위 표(1~4주 / 2~3개월 / 6개월) — 담당 | 산출물 | 검증 지표\n" +
            "7. 0원 예산표: 항목 | 금액 | 0원인 이유(무료 티어·자체 제작·기존 보유)\n" +
            "8. 기대 효과: 사회적·경제적 파급효과를 숫자로(가정과 계산식 함께 표시)\n" +
            "9. 리스크 3개와 대응\n\n[조건] A4 2~3쪽, 표 중심, 형용사 최소화";
        } },
        { t: "제출본·권리 점검", p: function (c) {
          return "아래 기획을 제출용으로 압축하고 권리·금지 조항을 점검하세요.\n\n" + c.prev[2].slice(0, 5000) + "\n\n[기준]\n" + CONTEST_STD +
            "\n\n[출력]\n1. 300자 요약(심사위원이 처음 읽는 문단)\n" +
            "2. 배점 대응표: 평가 항목 | 배점 | 우리 답변 1~3줄 | 근거 자료 | 예상 득점 — 모든 칸을 채움\n" +
            "3. 발표용 1장 요약 6줄: 문제·해결·차별·실행·효과·요청\n" +
            "4. 예상 질문 5개와 30초 답변(약점을 찌르는 질문 포함)\n" +
            "5. 권리 점검(빠지면 미완성): ① 아래 '권리 고지' 문단을 글자 그대로 복사해 산출물 끝에 넣는다 → \"" + IP_NOTICE + "\" " +
            "② 주최 측 조항 판정표: 조항 | 원문 발취 | 권리 이전형 여부(O/X) | 근거 — 저작권 귀속·양도 / 2차 이용 / 독점·전용 / 출품만으로 이전 / 사업권 제한을 각 1줄\n" +
            "③ 판정이 'O' 하나라도 있으면 맨 앞에 '⚠️ 권리 이전형 — 대표 승인 전 제출 금지'를 쓰고, 대표에게 물을 표(공모전명 | 주최 | 상금·혜택 | 문제 조항 원문 | 넘어가는 권리 | 선택지)를 붙인다\n" +
            "④ 우리 쪽 위험 요소(이미지·폰트·음원·AI물·민감정보·중복 출품) 각 1줄\n" +
            "6. 제출 체크리스트 8개(파일명·용량·형식·서명·접수 확인 메일 포함)";
        } }
      ]
    },
    {
      id: "storefront", name: "스토어 입구·전환율 업그레이드", desc: "입구 진단 → 상세페이지 카피 → 미리보기·번들 → 적용·모니터링", hot: true,
      steps: [
        { t: "입구 5문항 진단", p: function (c) {
          return "아래 스토어들의 '입구'(프로필·배너·상품명·첫 이미지·상세 첫 3줄)를 심사하세요.\n\n[스토어]\n- " + LINKS +
            "\n\n[진단 5문항 — 스토어별 O/X와 근거 1줄]\n" +
            "1. 스크롤 없이 '무엇을·얼마에'가 보이는가\n2. 첫 이미지가 상품 그 자체인가(로고·풍경 아님)\n" +
            "3. 상세 첫 3줄에 혜택·형식·대상이 있는가\n4. 다음 상품(번들·상위)으로 가는 링크가 있는가\n" +
            "5. 전달 방식·환불이 결제 버튼 근처에 있는가\n\n" +
            "[출력]\n1. 스토어별 점수표(5점 만점) + 잃고 있는 구매자 유형 1줄\n2. 이번 주에 고칠 스토어 1곳과 이유(가장 많은 X, 가장 큰 금액)\n" +
            "3. 고치지 않을 것 2개와 이유(효과 대비 시간)";
        } },
        { t: "상세페이지 카피 3안", p: function (c) {
          return "아래 진단에서 고른 스토어의 대표 상품 상세페이지를 다시 쓰세요.\n\n" + c.prev[0] + "\n\n[상품]\n- " + PRODUCTS +
            "\n\n[구성 — 이 순서 고정]\n1. 한 줄 약속(25자 이내) 3안\n2. 혜택 3줄(각 40자 이내, 형용사 대신 행동·결과)\n" +
            "3. 이 안에 들어 있는 것: 목차·시트·분량을 표로\n4. 대상 독자 1문장 + 해당 없으면 사지 말라는 1문장\n" +
            "5. FAQ 3개(형식·기기·환불·업데이트 중 3개)\n6. 다음 상품 연결 1줄(번들 또는 상위 상품, 링크 자리 표시)\n\n" +
            "[조건] 보장·과장 금지. 숫자는 확인한 것만. 실명·계좌 금지.";
        } },
        { t: "미리보기·번들·가격", p: function (c) {
          return "아래 카피에 맞춰 미리보기와 가격 사다리를 정리하세요.\n\n" + c.prev[1].slice(0, 3000) + "\n\n[출력]\n" +
            "1. 미리보기 이미지 3장 지시서: 무엇을 캡처할지(화면·영역) · 넣을 문구 1줄 · 누르는 이유\n" +
            "2. 번들 구성 1개: 묶을 상품 2~3개 | 합산가 | 번들가 | 절약액 | 문구 1줄\n" +
            "3. 가격 사다리 표: $3 입문 → $9 본체 → $14 번들 → $19 상위 → $29 올인원 (각 단계가 다음 단계를 파는 이유 1줄)\n" +
            "4. 첫 구매자가 가장 먼저 볼 상품 1개와 그 이유";
        } },
        { t: "적용·모니터링", p: function (c) {
          return "아래 개선안을 실제로 붙일 수 있는 작업 지시서로 바꾸세요.\n\n" + c.prev[1].slice(0, 2500) + "\n\n[출력]\n" +
            "1. 붙여넣을 위치 순서: 사이트 | 화면 | 필드명 | 넣을 문구(그대로 복사 가능)\n" +
            "2. 피클에게 넘길 로그인·업로드 지점만 따로(나머지는 무인으로 처리)\n" +
            "3. 적용 전 측정값과 적용 후 7일 뒤 볼 숫자(방문·상품 클릭·결제·문의)\n" +
            "4. 되돌리기 기준: 이 숫자가 나빠지면 원래 문구로 복구\n" +
            "5. 이번 회차 결과를 다음 회차에 넘길 1줄 메모";
        } }
      ]
    },
    {
      id: "brief", name: "오늘의 브리핑", desc: "현황 → 우선순위 3 → 피클 지시서",
      steps: [
        { t: "현황 정리", p: function (c) {
          return "아래 실제 기록만 근거로 현재 상황을 정리하세요. 없는 사실은 만들지 마세요.\n\n[재료]\n" + c.facts +
            "\n\n[출력]\n1. 상태 3줄 요약\n2. 마감 가까운 일 3개\n3. 막힌 일(기록에 있는 것만)\n4. 오늘 확인할 숫자";
        } },
        { t: "우선순위 3", p: function (c) {
          return "아래 현황으로 오늘 할 일 3개만 정하세요.\n\n" + c.prev[0] + "\n\n[기준]\n1) 마감 3일 안 2) 돈이 바로 들어오는 것 3) 30분 안에 끝나는 것\n\n" +
            "[출력] 각 항목: 무엇을 | 왜 지금 | 예상 소요 | 첫 5분 행동";
        } },
        { t: "피클 전달 지시서", p: function (c) {
          return "아래 우선순위를 피클(메인 AI 비서)에게 넘길 실행 지시서로 바꾸세요.\n\n" + c.prev[1] + "\n\n[형식] 항목마다\n" +
            "- 목표(한 문장)\n- 어디서(사이트)\n- 무엇을 누른다(3~6단계)\n- 필요한 것\n- 로그인·캡차·결제 지점 표시\n\n" +
            "[조건] 전화 업무는 하지 않는다. 전화가 필요하면 '불가'로 표시.";
        } }
      ]
    }
  ];

  /* ── 다분야 발굴 ── */
  var DOMAINS = [
    { id: "digital", name: "디지털 상품", angle: "전자책·템플릿·번역·체크리스트" },
    { id: "tool", name: "AI 마이크로 웹툴", angle: "계산기·생성기·변환기 (정적 페이지)" },
    { id: "b2b", name: "B2B 외주", angle: "사업계획서·자막·자동화·크롤링" },
    { id: "global", name: "글로벌 공모전", angle: "해커톤·AI 영상·디자인 어워드" },
    { id: "kr", name: "국내 공모전·지원사업", angle: "지자체·공공기관·상금" },
    { id: "seo", name: "SEO·제휴 틈새", angle: "검색 유입·핀·비교 콘텐츠" },
    { id: "local", name: "소상공인·실생활 자동화", angle: "마트·가게·부모님 가게 운영 도구" }
  ];
  function todayDomains() {
    var day = Math.floor(Date.now() / 86400000);
    var picks = [];
    for (var i = 0; i < 3; i++) picks.push(DOMAINS[(day * 3 + i) % DOMAINS.length]);
    return picks;
  }

  function el(tag, cls, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    return e;
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function toast(msg) {
    var t = $("#toast");
    if (!t) return;
    t.textContent = msg;
    t.classList.add("is-on");
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.classList.remove("is-on"); }, 2400);
  }

  /* ── 키 화면 ── */
  function renderKeyState() {
    var box = $("#keyState");
    if (!box) return;
    var g = geminiKeys().length, q = groqKey() ? 1 : 0, o = orKey() ? 1 : 0, h = ghKey() ? 1 : 0;
    var parts = [];
    if (g) parts.push('<b class="ok">Gemini ' + g + "개</b>");
    else parts.push('<b class="no">Gemini 없음</b>');
    parts.push(q ? '<b class="ok">Groq 연결</b>' : '<b class="no">Groq 없음</b>');
    parts.push(h ? '<b class="ok">ChatGPT(GitHub) 연결</b>' : '<b class="no">ChatGPT 없음</b>');
    parts.push(o ? '<b class="ok">OpenRouter 연결</b>' : '<b class="no">OpenRouter 없음</b>');
    var onProxy = proxyOn();
    box.innerHTML = parts.join(' <span class="sep">·</span> ') + ' <span class="sep">·</span> ' +
      (onProxy ? '<b class="ok" id="proxyBadge">⚡ 초고속 엔진 연결 중…</b>'
               : '<b class="ok">무키 백업 대기</b>');
    if (onProxy) {
      proxyHealth(7000).then(function (ok) {
        var b = $("#proxyBadge");
        if (!b) return;
        b.className = ok ? "ok" : "no";
        b.textContent = ok ? "⚡ 초고속 엔진 연결됨" : "초고속 응답 없음 · 무키 백업";
      });
    }
    /* 서버 게이트웨이가 있으면 이 기기에 키가 없어도 자동화를 돌린다(전에는 키 없으면 버튼이 잠겼다) */
    var ready = g + q + h + o > 0 || onProxy;
    ["#runAuto", "#runDiscover"].forEach(function (sel) {
      var b = $(sel);
      if (b) b.disabled = !ready || running || discovering;
    });
    var hint = $("#keyHint");
    if (hint) {
      hint.textContent = ready
        ? (g + q + h + o > 0
            ? "이 기기에 저장된 키로만 호출합니다. 믿음AI와 같은 저장소(mas.*)라 두 앱이 함께 씁니다."
            : "이 기기에는 키가 없지만 서버 보관 키로 도는 ⚡초고속 엔진으로 바로 돌아갑니다(키 입력 불필요).")
        : "키가 없어도 무키 백업(Pollinations)으로 답합니다. 믿음AI에 키를 넣었다면 같은 주소라 자동으로 잡힙니다.";
    }
  }

  function bindKeys() {
    function save(which) {
      if (which === "gemini") {
        var inp = $("#kGemini");
        var vals = (inp.value || "").split(/[\s,]+/).filter(function (s) { return s.length > 20; });
        if (!vals.length) { toast("키 형식이 아닙니다"); return; }
        var cur = geminiKeys();
        vals.forEach(function (v) { if (cur.indexOf(v) < 0 && cur.length < 5) cur.push(v); });
        lsSet("mas.keys", JSON.stringify(cur));
        lsSet("mas.key", cur[0] || "");
        inp.value = "";
        toast("Gemini 키 " + cur.length + "개 저장 — 믿음AI와 공유됩니다");
      } else if (which === "groq") {
        var g = ($("#kGroq").value || "").trim();
        if (!g) { toast("Groq 키를 넣어 주세요"); return; }
        lsSet("mas.groqKey", g);
        $("#kGroq").value = "";
        toast("Groq 키 저장");
      } else if (which === "gh") {
        var hk = ($("#kGh").value || "").trim();
        if (hk.length < 20) { toast("GitHub 토큰 형식이 아닙니다"); return; }
        lsSet("mas.ghKey", hk);
        lsSet(PAT_KEY, hk);         // 발행에도 같은 토큰을 쓴다(하나로 둘 다)
        $("#kGh").value = "";
        renderPatState();
        toast("GitHub 토큰 저장 — ChatGPT(GitHub Models) + 웹 발행이 함께 켜졌습니다");
      } else {
        var o = ($("#kOr").value || "").trim();
        if (!o) { toast("OpenRouter 키를 넣어 주세요"); return; }
        lsSet("mas.orKey", o);
        $("#kOr").value = "";
        toast("OpenRouter 키 저장");
      }
      dead = {};
      renderKeyState();
    }
    var b1 = $("#kGeminiSave"), b2 = $("#kGroqSave"), b3 = $("#kOrSave"), b4 = $("#kGhSave");
    if (b1) b1.addEventListener("click", function () { save("gemini"); });
    if (b2) b2.addEventListener("click", function () { save("groq"); });
    if (b3) b3.addEventListener("click", function () { save("or"); });
    if (b4) b4.addEventListener("click", function () { save("gh"); });
    var pull = $("#keyPull");
    if (pull) pull.addEventListener("click", function () {
      renderKeyState();
      toast("믿음AI 저장소(mas.*)를 다시 읽었습니다");
    });
  }

  function renderTaskPick() {
    var box = $("#taskPick");
    if (!box) return;
    box.innerHTML = "";
    TASKS.forEach(function (t, i) {
      var lab = el("label", "pick");
      lab.innerHTML = '<input type="checkbox" value="' + t.id + '"' + (i === 0 ? " checked" : "") + ">" +
        "<span><b>" + esc(t.name) + (t.hot ? ' <span class="fkind">수익</span>' : "") + "</b><small>" + esc(t.desc) + "</small></span>";
      box.appendChild(lab);
    });
    var all = $("#pickAll");
    if (all) all.addEventListener("click", function () {
      var boxes = $$("#taskPick input[type=checkbox]");
      var every = boxes.every(function (b) { return b.checked; });
      boxes.forEach(function (b) { b.checked = !every; });
      all.textContent = every ? "전체 선택" : "전체 해제";
    });
  }

  /* ── 저장·내려받기 ── */
  function mdHeader(label) {
    var d = new Intl.DateTimeFormat("ko-KR", {
      timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", hour12: false
    }).format(new Date());
    return "# 새벽엔진 오토파일럿 — " + (label || "실행 기록") + "\n\n- 실행 시각: " + d + " (KST)\n" +
      "- 만든 곳: 새벽엔진 AI 커맨드 센터 (무료 키로 이 기기에서 직접 호출)\n" +
      "- 주의: AI 초안입니다. 숫자·일정·가격은 원문 공고로 확인한 뒤 쓰세요.\n";
  }
  function stamp() {
    var d = new Date();
    var p = function (n) { return (n < 10 ? "0" : "") + n; };
    return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + "-" + p(d.getHours()) + p(d.getMinutes());
  }
  function download(name, text) {
    var blob = new Blob([text], { type: "text/markdown;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 1500);
  }
  function saveRun(label, md) {
    var runs = [];
    try { runs = JSON.parse(lsGet(RUNS_KEY) || "[]"); } catch (e) {}
    if (!Array.isArray(runs)) runs = [];
    runs.unshift({ id: "r" + Date.now().toString(36), at: new Date().toISOString(), label: label, md: md });
    lsSet(RUNS_KEY, JSON.stringify(runs.slice(0, 6)));
    renderArchive();
  }
  function renderArchive() {
    var box = $("#autoArchive");
    if (!box) return;
    var runs = [];
    try { runs = JSON.parse(lsGet(RUNS_KEY) || "[]"); } catch (e) {}
    if (!Array.isArray(runs) || !runs.length) {
      box.innerHTML = '<p class="hint">아직 저장된 실행이 없습니다. 위에서 과제를 고르고 ▶ 오토파일럿을 켜 보세요.</p>';
      return;
    }
    box.innerHTML = "";
    runs.forEach(function (r) {
      var row = el("div", "arow");
      var when = "";
      try {
        when = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(r.at));
      } catch (e) { when = r.at; }
      row.innerHTML = "<span><b>" + esc(r.label) + "</b><small>" + when + " · " + (r.md || "").length.toLocaleString() + "자</small></span>";
      var right = el("span", "arow-btn");
      var open = el("button", "btn-mini", "보기");
      open.type = "button";
      open.addEventListener("click", function () {
        var out = $("#autoResult");
        if (out) {
          out.innerHTML = '<div class="res-head"><b>결과</b><span></span></div><pre class="md">' + esc(r.md) + "</pre>";
          out.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      });
      var dl = el("button", "btn-mini", "내려받기");
      dl.type = "button";
      dl.addEventListener("click", function () { download("새벽엔진-오토파일럿-" + stamp() + ".md", r.md); });
      right.appendChild(open);
      right.appendChild(dl);
      row.appendChild(right);
      box.appendChild(row);
    });
  }

  /* ── 진행 표시 ── */
  function addStepRow(container, label) {
    if (!container) return null;
    var row = el("div", "srow");
    row.innerHTML = '<i class="sdot wait"></i><span>' + esc(label) + "</span><b>대기</b>";
    container.appendChild(row);
    return row;
  }
  function setStep(row, state, note) {
    if (!row) return;
    var dot = row.querySelector(".sdot");
    var b = row.querySelector("b");
    dot.className = "sdot " + (state === "run" ? "run" : state === "ok" ? "" : state === "err" ? "bad" : "wait");
    b.textContent = note || (state === "run" ? "생성 중" : state === "ok" ? "완료" : state === "err" ? "실패" : "대기");
    row.classList.toggle("is-run", state === "run");
  }

  function collectSelection() {
    return $$("#taskPick input[type=checkbox]").filter(function (b) { return b.checked; })
      .map(function (b) { return TASKS.filter(function (t) { return t.id === b.value; })[0]; })
      .filter(Boolean);
  }

  /* ── 실행 ── */
  function run() {
    if (running) return;
    var picks = collectSelection();
    if (!picks.length) { toast("과제를 하나 이상 골라 주세요"); return; }
    if (!engines().length) { toast("무료 키를 먼저 넣어 주세요"); return; }
    running = true;
    var btn = $("#runAuto");
    btn.textContent = "■ 실행 중…";
    renderKeyState();
    var prog = $("#autoProgress");
    prog.innerHTML = "";
    var out = $("#autoResult");
    out.innerHTML = "";
    var state = $("#autoState");
    state.textContent = "가동 중";

    var facts = factsBlock();
    var md = mdHeader(picks.map(function (p) { return p.name; }).join(" · "));
    var started = Date.now();
    var okSteps = 0, allSteps = 0, sanitized = 0;
    var sources = [];
    picks.forEach(function (p) { allSteps += p.steps.length; });

    var chain = Promise.resolve();
    picks.forEach(function (task) {
      var prev = [];
      var taskFacts = facts;
      md += "\n---\n\n## " + task.name + "\n";
      var rrow = addStepRow(prog, task.name + " · 실시간 근거 수집 (HN·GitHub)");
      chain = chain.then(function () {
        setStep(rrow, "run");
        return research(TASK_QUERY[task.id] || task.name).then(function (r) {
          if (r.text) {
            taskFacts = facts + "\n\n[실시간 공개 자료 · " + new Date().toISOString().slice(0, 10) + "]\n" + r.text +
              "\n(위 자료는 참고용이고, 숫자·효과는 그대로 옮기지 말고 '확인 필요'로 둔다)";
            r.items.forEach(function (it) { sources.push(it); });
          }
          setStep(rrow, "ok", r.items.length ? r.items.length + "건 근거" : "근거 없이 진행");
        }).catch(function () {
          setStep(rrow, "ok", "건너뜀");
        });
      });
      task.steps.forEach(function (step, i) {
        var row = addStepRow(prog, task.name + " · " + (i + 1) + "단계 " + step.t);
        chain = chain.then(function () {
          setStep(row, "run");
          var t0 = Date.now();
          return callAI(SYS, step.p({ facts: taskFacts, prev: prev }), { ground: i === 0 }).then(function (res) {
            var clean = sanitize(res.text);
            sanitized += clean.hits;
            (res.sources || []).forEach(function (s) { sources.push({ title: s.title || s.url, url: s.url, meta: "Gemini 검색" }); });
            prev.push(clean.text);
            okSteps++;
            md += "\n### " + (i + 1) + ". " + step.t + "\n\n" + clean.text + "\n";
            setStep(row, "ok", (Math.round((Date.now() - t0) / 100) / 10) + "s · " + res.engine + (res.grounded ? " · 검색" : ""));
            state.textContent = okSteps + "/" + allSteps + " 완료";
          }).catch(function (err) {
            var msg = String((err && err.message) || err);
            md += "\n### " + (i + 1) + ". " + step.t + "\n\n> 실패: " + msg + "\n";
            setStep(row, "err", "실패");
            throw err;
          });
        });
      });
    });

    chain.then(function () {
      var seenSrc = {};
      var uniqSrc = sources.filter(function (s) { if (!s || !s.url || seenSrc[s.url]) return false; seenSrc[s.url] = 1; return true; });
      if (uniqSrc.length) {
        md += "\n\n### 참고 자료 (자동 수집)\n" + uniqSrc.slice(0, 8).map(function (s) {
          return "- [" + (s.title || s.url) + "](" + s.url + ")" + (s.meta ? " — " + s.meta : "");
        }).join("\n") + "\n";
      }
      md += "\n---\n\n_새벽엔진 오토파일럿 · " + Math.round((Date.now() - started) / 1000) + "초 · " + okSteps + "/" + allSteps + "단계";
      md += sanitized ? " · 위험 표현 " + sanitized + "건 자동 교정_" : "_";
      md += DISCLAIMER;
      lastResult.md = md;
      lastResult.title = picks.map(function (p) { return p.name; }).join(" · ") + " · " + new Date().toISOString().slice(0, 10);
      out.innerHTML = '<div class="res-head"><b>결과</b><span class="hint"></span></div><pre class="md">' + esc(md) + "</pre>";
      var tools = el("div", "res-tools");
      var dl = el("button", "btn-primary", "⬇ .md 내려받기");
      dl.type = "button";
      dl.addEventListener("click", function () { download("새벽엔진-오토파일럿-" + stamp() + ".md", md); });
      var cp = el("button", "btn-ghost", "복사");
      cp.type = "button";
      cp.addEventListener("click", function () {
        (navigator.clipboard && window.isSecureContext ? navigator.clipboard.writeText(md) : Promise.reject())
          .then(function () { toast("복사했습니다"); })
          .catch(function () { toast("복사가 막혔습니다 — 길게 눌러 복사해 주세요"); });
      });
      var send = el("button", "btn-ghost", "피클에 넘기기");
      send.type = "button";
      send.addEventListener("click", function () {
        var req = "오토파일럿 결과를 실제로 실행해줘. 아래는 이 기기에서 만든 초안이야.\n\n" +
          "1) 마감 임박 일정부터 처리하고, 로그인·캡차·결제가 필요한 단계는 네가 이어서 끝내줘.\n" +
          "2) 결과는 실행 여부와 함께 짧게 보고해줘.\n\n---\n" + md.slice(0, 6000);
        (navigator.clipboard && window.isSecureContext ? navigator.clipboard.writeText(req) : Promise.reject())
          .then(function () { toast("지시서를 복사했습니다 — 채팅에 붙여넣으세요"); })
          .catch(function () { toast("복사가 막혔습니다"); });
      });
      tools.appendChild(dl);
      tools.appendChild(cp);
      var pubBtn = el("button", "btn-primary", "📤 웹에 발행");
      pubBtn.type = "button";
      pubBtn.addEventListener("click", function () {
        publish(md, lastResult.title).catch(function () {});
      });
      tools.appendChild(pubBtn);
      tools.appendChild(send);
      out.appendChild(tools);
      saveRun(picks.map(function (p) { return p.name; }).join(" · "), md);
      state.textContent = "완료 " + okSteps + "/" + allSteps;
      download("새벽엔진-오토파일럿-" + stamp() + ".md", md);
    }).catch(function (err) {
      out.innerHTML = '<p class="hint">중단됐습니다: ' + esc(String((err && err.message) || err)) +
        "</p><p class=\"hint\">키·한도를 확인하고 다시 눌러 주세요.</p>";
      state.textContent = "중단";
      renderKeyState();
    }).then(function () {
      running = false;
      btn.textContent = "▶ 오토파일럿 가동";
      renderKeyState();
    });
  }

  /* ── 발굴 ── */
  function ideas() {
    var list = [];
    try { list = JSON.parse(lsGet(IDEAS_KEY) || "[]"); } catch (e) {}
    return Array.isArray(list) ? list : [];
  }
  function saveIdeas(list) { lsSet(IDEAS_KEY, JSON.stringify(list.slice(0, 60))); }

  var IDEA_SYS = SYS + "\n7) 출력은 반드시 JSON 배열만. 설명·인사·코드펜스 없이 배열만 쓴다.";

  function parseIdeas(text, domain) {
    var t = String(text || "").replace(/```json/gi, "").replace(/```/g, "").trim();
    var start = t.indexOf("[");
    var end = t.lastIndexOf("]");
    if (start < 0 || end <= start) return [];
    var arr;
    try { arr = JSON.parse(t.slice(start, end + 1)); } catch (e) { return []; }
    if (!Array.isArray(arr)) return [];
    return arr.slice(0, 3).map(function (x) {
      return {
        name: String(x.name || x.이름 || "").slice(0, 80),
        domain: domain.name,
        price: String(x.price || x.단가 || "").slice(0, 60),
        entry: String(x.entry || x.진입 || "").slice(0, 200),
        traffic: String(x.traffic || x.유입 || "").slice(0, 200),
        first: String(x.first_step || x.first || x.첫단계 || "").slice(0, 200),
        risk: String(x.risk || x.리스크 || "").slice(0, 200),
        score: Number(x.score || 0) || 0
      };
    }).filter(function (x) { return x.name; });
  }

  function renderIdeas() {
    var box = $("#ideaBox");
    if (!box) return;
    var list = ideas();
    if (!list.length) {
      box.innerHTML = '<p class="hint">아직 발굴한 아이템이 없습니다. 위 🔍 버튼을 누르면 오늘 차례 분야부터 훑습니다.</p>';
      return;
    }
    box.innerHTML = "";
    list.slice(0, 12).forEach(function (it) {
      var card = el("article", "idea");
      card.innerHTML =
        '<div class="idea-top"><span class="idea-name">' + esc(it.name) + "</span>" +
        '<span class="idea-dom">' + esc(it.domain) + "</span></div>" +
        '<div class="idea-grid">' +
        "<div><b>예상 단가</b><span>" + esc(it.price || "확인 필요") + "</span></div>" +
        "<div><b>진입 방법</b><span>" + esc(it.entry || "-") + "</span></div>" +
        "<div><b>유입 동선</b><span>" + esc(it.traffic || "-") + "</span></div>" +
        "<div><b>첫 단계</b><span>" + esc(it.first || "-") + "</span></div>" +
        "<div><b>주의</b><span>" + esc(it.risk || "-") + "</span></div>" +
        "</div>";
      var foot = el("div", "idea-foot");
      var cp = el("button", "btn-mini", "첫 단계 복사");
      cp.type = "button";
      cp.addEventListener("click", function () {
        var text = it.name + " — 첫 단계: " + (it.first || "") + "\n예상 단가: " + (it.price || "확인 필요") +
          "\n진입: " + (it.entry || "") + "\n유입: " + (it.traffic || "");
        (navigator.clipboard && window.isSecureContext ? navigator.clipboard.writeText(text) : Promise.reject())
          .then(function () { toast("복사했습니다 — 믿음AI에 붙여넣으세요"); })
          .catch(function () { toast("복사가 막혔습니다"); });
      });
      var del = el("button", "btn-mini", "삭제");
      del.type = "button";
      del.addEventListener("click", function () {
        saveIdeas(ideas().filter(function (x) { return x.id !== it.id; }));
        renderIdeas();
      });
      foot.appendChild(cp);
      foot.appendChild(del);
      card.appendChild(foot);
      if (window.NH_ITEM) window.NH_ITEM.attach(card, window.NH_ITEM.fromIdea(it));
      box.appendChild(card);
    });
  }

  function renderDomains(today) {
    var box = $("#discDomains");
    if (!box) return;
    box.innerHTML = "";
    DOMAINS.forEach(function (d) {
      var s = el("span", "dom" + (today && today.some(function (t) { return t.id === d.id; }) ? " on" : ""));
      s.textContent = d.name;
      box.appendChild(s);
    });
    var when = $("#discWhen");
    if (when && today) when.textContent = "오늘 차례: " + today.map(function (t) { return t.name; }).join(" · ");
  }

  function discover() {
    if (discovering) return;
    if (!engines().length) { toast("무료 키를 먼저 넣어 주세요"); return; }
    discovering = true;
    renderKeyState();
    var today = todayDomains();
    var prog = $("#discProgress");
    prog.className = "card prog";
    prog.innerHTML = "";
    var found = [];
    var chain = Promise.resolve();

    today.forEach(function (d) {
      var row = addStepRow(prog, "발굴 · " + d.name + " (" + d.angle + ")");
      chain = chain.then(function () {
        setStep(row, "run");
        var prompt = [
          "아래 분야에서 오늘 바로 시작할 수 있는 수익 아이템 후보를 3개 뽑고, 각각을 JSON으로 정리하세요.",
          "",
          "[분야] " + d.name + " — " + d.angle,
          "[조건] 돈 0원, 사업자 없이 개인으로 가능, 법적·저작권 문제 0건(남의 콘텐츠·상표·이미지 사용 금지), 온라인만으로 진행",
          (d.id === "global" || d.id === "kr")
            ? "[공모전 분야 추가 조건] 허수·전시성 공고 제외, 참가 자격과 심사 배점이 공개된 곳만. risk 칸에 '권리 귀속·중복 출품·참가 자격' 확인 항목을 넣고, entry 칸은 접수 페이지에서 실제로 누를 순서로 쓰세요."
            : "",
          "[재료]",
          factsBlock(),
          "",
          "보유 자산: 앱 6종, 전자책 5종(9,900원), 영문 블로그 20편, 티스토리 14편, 핀터레스트, 겔로드·크티·부크크·그로블 판매처, 외주 프로필(돌파구·크몽).",
          "",
          "[출력 형식] 아래 키를 가진 JSON 배열 3개만 출력:",
          'name, domain(분야명), price(예상 단가·원화 또는 달러), entry(진입 방법 3단계 요약), traffic(유입 동선), first_step(오늘 30분 안에 할 첫 행동), risk(법적·운영 주의 1줄), score(1~5)',
          "",
          "숫자 근거가 없으면 '확인 필요'라고 쓰세요."
        ].join("\n");
        return callAI(IDEA_SYS, prompt).then(function (res) {
          var got = parseIdeas(res.text, d);
          got.forEach(function (x) {
            var c1 = sanitize(x.name + " " + x.entry + " " + x.traffic + " " + x.first + " " + x.risk);
            Object.assign(x, {
              id: "i" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5),
              at: new Date().toISOString(),
              name: sanitize(x.name).text, entry: sanitize(x.entry).text, traffic: sanitize(x.traffic).text,
              first: sanitize(x.first).text, risk: sanitize(x.risk).text
            });
            found.push(x);
          });
          setStep(row, got.length ? "ok" : "err", got.length ? got.length + "건 · " + res.engine : "해석 실패");
        }).catch(function (err) {
          setStep(row, "err", String((err && err.message) || err).slice(0, 18));
        });
      });
    });

    chain.then(function () {
      if (found.length) {
        saveIdeas(found.concat(ideas()));
        renderIdeas();
        toast(found.length + "건 발굴 — 기회 보관함에 담았습니다");
      } else {
        toast("이번에는 뽑지 못했습니다. 다시 눌러 보세요");
      }
    }).then(function () {
      discovering = false;
      renderKeyState();
    });
  }

  /* ── 즉시 실행 ①: GitHub 로 직접 발행 ── */
  var PAT_KEY = "nh.gh.pat";
  var PUB_KEY = "nh.posts.v1";
  var GH_OWNER = "wewinjps";
  var GH_REPO = "nighthawk-command";
  var GH_BRANCH = "main";
  var lastResult = { md: "", title: "" };

  function pat() { return (lsGet(PAT_KEY) || "").trim(); }
  function b64utf8(str) {
    var bytes = new TextEncoder().encode(str);
    var bin = "";
    for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin);
  }
  function posts() {
    var list = [];
    try { list = JSON.parse(lsGet(PUB_KEY) || "[]"); } catch (e) {}
    return Array.isArray(list) ? list : [];
  }
  function savePost(p) { lsSet(PUB_KEY, JSON.stringify([p].concat(posts()).slice(0, 20))); }

  function mdToHtmlSimple(md) {
    var lines = String(md || "").split("\n");
    var out = [];
    var i = 0;
    var bold = function (s) {
      return esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
        .replace(/\[(.+?)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    };
    while (i < lines.length) {
      var l = lines[i];
      if (/^\s*\|/.test(l)) {
        var rows = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) { rows.push(lines[i]); i++; }
        var cells = rows.filter(function (r) { return !/^\s*\|[\s|:-]+\|\s*$/.test(r); })
          .map(function (r) { return r.trim().replace(/^\||\|$/g, "").split("|").map(function (c) { return c.trim(); }); });
        if (cells.length) {
          var t = "<div class=\"tw\"><table><thead><tr>";
          cells[0].forEach(function (c) { t += "<th>" + bold(c) + "</th>"; });
          t += "</tr></thead><tbody>";
          cells.slice(1).forEach(function (r) { t += "<tr>" + r.map(function (c) { return "<td>" + bold(c) + "</td>"; }).join("") + "</tr>"; });
          out.push(t + "</tbody></table></div>");
        }
        continue;
      }
      if (/^###\s+/.test(l)) { out.push("<h3>" + bold(l.replace(/^###\s+/, "")) + "</h3>"); i++; continue; }
      if (/^##\s+/.test(l)) { out.push("<h2>" + bold(l.replace(/^##\s+/, "")) + "</h2>"); i++; continue; }
      if (/^#\s+/.test(l)) { out.push("<h2>" + bold(l.replace(/^#\s+/, "")) + "</h2>"); i++; continue; }
      if (/^>\s?/.test(l)) { out.push("<blockquote>" + bold(l.replace(/^>\s?/, "")) + "</blockquote>"); i++; continue; }
      if (/^\s*[-*]\s+/.test(l)) {
        var items = [];
        while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) { items.push(lines[i].replace(/^\s*[-*]\s+/, "")); i++; }
        out.push("<ul>" + items.map(function (x) { return "<li>" + bold(x) + "</li>"; }).join("") + "</ul>");
        continue;
      }
      if (/^\s*\d+\.\s+/.test(l)) {
        var oit = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) { oit.push(lines[i].replace(/^\s*\d+\.\s+/, "")); i++; }
        out.push("<ol>" + oit.map(function (x) { return "<li>" + bold(x) + "</li>"; }).join("") + "</ol>");
        continue;
      }
      if (/^---+$/.test(l.trim())) { out.push("<hr>"); i++; continue; }
      if (!l.trim()) { i++; continue; }
      out.push("<p>" + bold(l) + "</p>");
      i++;
    }
    return out.join("\n");
  }

  function postHtml(title, md) {
    var stampTxt = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", dateStyle: "long" }).format(new Date());
    return "<!doctype html>\n<html lang=\"ko\"><head><meta charset=\"utf-8\">" +
      '<meta name="viewport" content="width=device-width, initial-scale=1">' +
      "<title>" + esc(title) + "</title>" +
      '<meta name="description" content="' + esc(String(md).replace(/[#>*`\[\]]/g, " ").replace(/\s+/g, " ").slice(0, 120)) + '">' +
      '<meta name="theme-color" content="#070b16">' +
      "<style>body{margin:0;background:#070b16;color:#e8eefc;font:16px/1.75 -apple-system,'Apple SD Gothic Neo','Malgun Gothic',system-ui,sans-serif}" +
      "main{max-width:760px;margin:0 auto;padding:40px 20px 80px}h1{font-size:26px;line-height:1.3;margin:0 0 6px}h2{font-size:19px;margin:30px 0 8px;color:#fff}" +
      "h3{font-size:16px;margin:22px 0 6px;color:#cfe3ff}p{margin:0 0 10px;color:#c2cfe6}ul,ol{padding-left:20px;color:#c2cfe6}li{margin:3px 0}" +
      "a{color:#56c4ff}blockquote{margin:12px 0;padding:10px 14px;border-left:3px solid #ffb020;background:#121a2b;color:#9fb0cf;font-size:14px}" +
      "hr{border:0;border-top:1px solid #1d2942;margin:26px 0}.tw{overflow-x:auto}table{border-collapse:collapse;font-size:14px;margin:8px 0}" +
      "th,td{border-bottom:1px solid #1d2942;padding:7px 10px;text-align:left}th{color:#8fa3c4}" +
      ".meta{font-size:12.5px;color:#7a8aa8;margin:8px 0 26px}" +
      ".cta{display:flex;gap:8px;flex-wrap:wrap;margin:28px 0 10px;padding-top:16px;border-top:1px solid #1d2942}" +
      ".cta a{display:inline-block;padding:9px 14px;border-radius:10px;border:1px solid #223050;text-decoration:none;font-size:13.5px;font-weight:700}" +
      ".cta a.p{background:linear-gradient(135deg,#ffc24a,#ff9d0a);color:#1a1200;border-color:transparent}" +
      "footer{margin-top:34px;font-size:12px;color:#66748f;line-height:1.7}" +
      "</style></head><body><main>" +
      "<h1>" + esc(title) + "</h1>" +
      '<p class="meta">머니아카이브랩 · ' + esc(stampTxt) + "</p>" +
      mdToHtmlSimple(md) +
      '<div class="cta">' +
      '<a class="p" href="https://www.groble.im/products/kWwmFx" target="_blank" rel="noopener">전자책 4종 보기 ↗</a>' +
      '<a href="https://ctee.kr/place/moneyarchivelab" target="_blank" rel="noopener">크티 전자책 13종</a>' +
      '<a href="https://wewinjps.github.io/moneytools/" target="_blank" rel="noopener">무료 계산기 10종</a>' +
      '<a href="https://wewinjps.github.io/nighthawk-command/" target="_blank" rel="noopener">새벽엔진 AI 커맨드 센터</a>' +
      "</div>" +
      "<footer>이 글은 AI가 만든 초안을 사람이 확인해 발행한 것입니다. 숫자·일정·가격은 원문으로 확인하세요. " +
      "실명·계좌번호 등 민감정보는 넣지 않았습니다. 투자·세무 판단은 전문가 상담이 필요하며 이 글은 매매 판단이나 수익을 약속하지 않습니다.</footer>" +
      "</main></body></html>";
  }

  function slug() {
    var d = new Date();
    var p = function (n) { return (n < 10 ? "0" : "") + n; };
    return "auto-" + d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + "-" + p(d.getHours()) + p(d.getMinutes()) +
      "-" + Math.random().toString(36).slice(2, 6);
  }

  function publish(md, title) {
    if (!md) { toast("먼저 오토파일럿을 돌려 결과를 만드세요"); return Promise.reject(new Error("no result")); }
    if (!pat()) { toast("GitHub 토큰을 넣으면 바로 발행됩니다"); return Promise.reject(new Error("no token")); }
    var name = slug();
    var path = "posts/" + name + ".html";
    var out = $("#pubOut");
    if (out) out.textContent = "발행 중…";
    return fetch("https://api.github.com/repos/" + GH_OWNER + "/" + GH_REPO + "/contents/" + path, {
      method: "PUT",
      headers: {
        "Authorization": "token " + pat(),
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        message: "post: " + String(title).slice(0, 60),
        content: b64utf8(postHtml(title, md)),
        branch: GH_BRANCH
      })
    }).then(function (res) {
      return res.json().then(function (j) { return { ok: res.ok, status: res.status, j: j }; });
    }).then(function (r) {
      if (!r.ok) throw new Error((r.j && r.j.message) || ("HTTP " + r.status));
      var url = "https://wewinjps.github.io/" + GH_REPO + "/" + path;
      savePost({ title: title, url: url, at: new Date().toISOString() });
      renderPosts();
      if (out) out.innerHTML = '발행 완료 — <a href="' + esc(url) + '" target="_blank" rel="noopener">' + esc(url) + "</a><br><span class=\"hint\">GitHub Pages 반영까지 1~2분 걸릴 수 있습니다.</span>";
      toast("발행했습니다 — 1~2분 뒤 열립니다");
      return url;
    }).catch(function (err) {
      if (out) out.textContent = "발행 실패: " + String((err && err.message) || err);
      throw err;
    });
  }

  function renderPosts() {
    var box = $("#pubList");
    if (!box) return;
    var list = posts();
    if (!list.length) { box.innerHTML = '<p class="hint">아직 발행한 글이 없습니다.</p>'; return; }
    box.innerHTML = list.map(function (p) {
      return '<a class="cta" href="' + esc(p.url) + '" target="_blank" rel="noopener">' + esc(p.title).slice(0, 40) + " ↗</a>";
    }).join("");
  }

  function renderPatState() {
    var box = $("#ghState");
    if (!box) return;
    var t = pat();
    box.innerHTML = t
      ? '<b class="ok">GitHub 토큰 등록됨 (끝 ' + esc(t.slice(-4)) + ')</b> — 웹 발행 + ChatGPT(GitHub Models) 동시에 켜짐'
      : '<b class="no">GitHub 토큰 없음</b> — 6시간 자동 발행(Actions)과 수동 실행 안내로 대체합니다';
  }

  function briefText() {
    var picks = collectSelection().map(function (t) { return t.name; });
    var D = window.NH || {};
    var list = (D.contests || []).slice().sort(function (a, b) { return new Date(a.date) - new Date(b.date); });
    var near = list.filter(function (c) { return new Date(c.date).getTime() > Date.now(); }).slice(0, 2);
    var lines = [
      "[실행 브리프] 새벽엔진 AI 커맨드 센터",
      "",
      "· 요청: 아래 일을 실제로 끝까지 실행해줘. 로그인·캡차·결제가 필요한 단계도 네가 이어서 처리해.",
      "· 이번 과제: " + (picks.length ? picks.join(", ") : "오늘 브리핑"),
      "· 마감 임박: " + (near.length ? near.map(function (c) { return c.name + "(" + c.kind + ")"; }).join(", ") : "기록 없음"),
      "· 전화 업무: 하지 않음",
      "· 결과 보고: 무엇을 했는지 / 막힌 곳 / 다음에 필요한 것 3줄",
      ""
    ];
    if (lastResult.md) {
      lines.push("· 참고: 이 기기에서 만든 초안이 있어. 첨부 대신 아래 요약을 봐.");
      lines.push(String(lastResult.md).slice(0, 1200));
    }
    return lines.join("\n");
  }

  function copyText(text, okMsg) {
    (navigator.clipboard && window.isSecureContext ? navigator.clipboard.writeText(text) : Promise.reject())
      .then(function () { toast(okMsg || "복사했습니다"); })
      .catch(function () { toast("복사가 막혔습니다 — 길게 눌러 복사해 주세요"); });
  }

  function renderExec() {
    var box = $("#execList");
    if (!box) return;
    var items = (window.NH && window.NH.exec) || [];
    box.innerHTML = "";
    if (!items.length) {
      box.innerHTML = '<p class="hint">대기 건이 없습니다.</p>';
      return;
    }
    items.forEach(function (it) {
      var card = el("article", "execrow");
      card.innerHTML = '<div class="exec-top"><b>' + esc(it.title) + "</b>" +
        (it.due ? '<span class="task-due">' + esc(it.due) + "</span>" : "") + "</div>" +
        '<p class="hint">' + esc(it.note || "") + "</p>";
      var btns = el("div", "exec-btns");

      if (it.url) {
        var open = el("a", "btn-mini", "🌐 접수창 바로 열기");
        open.href = it.url;
        open.target = "_blank";
        open.rel = "noopener";
        btns.appendChild(open);
      }

      var copyBtn = el("button", "btn-mini", "📋 제출용 원고·항목 복사");
      copyBtn.type = "button";
      copyBtn.addEventListener("click", function () {
        var text = [
          "[제출용 원고 · 새벽엔진]",
          "제목: " + (it.draftTitle || it.title),
          "요약: " + (it.draftSummary || ""),
          "본문: " + (it.draftBody || ""),
          it.due ? "마감: " + it.due : "",
          it.url ? "링크: " + it.url : "",
          "※ 숫자·일정은 원문 공고로 확인"
        ].filter(Boolean).join("\n");
        copyText(text, "제출용 원고를 복사했습니다");
      });
      btns.appendChild(copyBtn);

      var hand = el("button", "btn-mini accent", "🤖 피클에게 인증·접수 맡기기");
      hand.type = "button";
      hand.addEventListener("click", function () {
        var prompt = "이 건을 인증·접수까지 끝내줘: " + it.title +
          (it.due ? " (마감 " + it.due + ")" : "") +
          (it.url ? " — " + it.url : "") +
          (it.note ? " / 상태: " + it.note : "") +
          " / 원고: " + (it.draftTitle || "") + " · " + (it.draftSummary || "") +
          ". 로그인·캡차는 네가 처리하고, 끝나면 한 일·막힌 곳·다음 필요사항 3줄로 보고해줘.";
        copyText(prompt, "피클에 넘길 명령을 복사했습니다 — 채팅에 붙여넣으세요");
      });
      btns.appendChild(hand);

      card.appendChild(btns);
      box.appendChild(card);
    });
  }

  function init() {
    renderExec();
    renderKeyState();
    bindKeys();
    renderTaskPick();
    renderArchive();
    renderIdeas();
    renderDomains(todayDomains());
    var btn = $("#runAuto");
    if (btn) btn.addEventListener("click", run);
    var disc = $("#runDiscover");
    if (disc) disc.addEventListener("click", discover);
    var noticeCopy = $("#handoffCopy");
    if (noticeCopy) noticeCopy.addEventListener("click", function () {
      var msg = "로그인·캡차·결제가 필요한 실제 제출을 대신 끝내줘. 오늘 마감이 가까운 것부터 처리하고, 결과를 짧게 보고해줘.";
      (navigator.clipboard && window.isSecureContext ? navigator.clipboard.writeText(msg) : Promise.reject())
        .then(function () { toast("요청 문장을 복사했습니다"); })
        .catch(function () { toast("복사가 막혔습니다"); });
    });

    var ps = $("#kPatSave");
    if (ps) ps.addEventListener("click", function () {
      var v = ($("#kPat").value || "").trim();
      if (v.length < 20) { toast("토큰 형식이 아닙니다"); return; }
      lsSet(PAT_KEY, v);
      lsSet("mas.ghKey", v);      // 같은 토큰으로 ChatGPT(GitHub Models)도 쓴다
      $("#kPat").value = "";
      renderPatState();
      renderKeyState();
      toast("토큰 저장 — 발행 + ChatGPT 둘 다 켜졌습니다");
    });
    var pcl = $("#kPatClear");
    if (pcl) pcl.addEventListener("click", function () {
      // 4종 공통 토큰 키를 함께 지운다 — 한 앱에서 '연결 해제'했는데 다른 앱이 옛 토큰을
      // 계속 들고 있으면 401 이 반복되고 원인을 찾기 어렵다(2026-12-15 충돌 감사).
      try { [PAT_KEY, "mas.ghKey", "mas.gh.pat", "cap.gh.pat"].forEach(function (k) { localStorage.removeItem(k); }); } catch (e) {}
      renderPatState();
      renderKeyState();
      toast("토큰을 지웠습니다");
    });
    var pub = $("#pubBtn");
    if (pub) pub.addEventListener("click", function () {
      publish(lastResult.md, lastResult.title || "오토파일럿 결과").catch(function () {});
    });
    var brief = $("#briefBtn");
    if (brief) brief.addEventListener("click", function () { copyText(briefText(), "실행 브리프를 복사했습니다"); });
    var testBtn = $("#keyTest");
    if (testBtn) testBtn.addEventListener("click", function () {
      var out = $("#keyTestOut");
      if (out) out.textContent = "확인 중…";
      dead = {};
      callAI("테스트", "한국어로 '연결됨'이라고만 답하세요.", {}).then(function (r) {
        if (out) out.textContent = "정상 · " + r.engine + " (" + r.model + ")";
      }).catch(function (err) {
        if (out) out.textContent = "실패 · " + String((err && err.message) || err);
      });
    });
    renderPatState();
    renderPosts();
  }

  /* ══ ✨ 2단 추론·문체 정제 (Deep Think Polish) ═════════════════════════════
     1차 초안(교차검증·통합) 뒤에 최상위 무료 모델이 한 번 더 다듬는다.
      ① 한국어 문체 자연스러움 ② 구체적 수치·실행력 ③ 빈말·과장 제거
     · 240자 미만 짧은 답은 건너뛴다(속도·0원 원칙).
     · 정제 실패·분량 급감·오류 문구면 1차 답을 그대로 올린다(무중단).
     · 캡틴 AI(index.html ensPolish)·에이전트(agent.js polish)와 같은 기준 문장을 쓴다. */
  var POLISH_SYS = [
    "너는 한국어 최종 윤문 편집자다. 앞사람이 쓴 답안을 '그대로 보낼 수 있는 최종 답'으로 다듬는다.",
    "다듬는 기준(우선순위 순):",
    "1) 첫 줄이 결론·핵심이 되게 고친다. 인사·서론·'물론입니다'·'도움이 되셨길 바랍니다'·'아래와 같습니다'·'~에 대해 안내드립니다'·'결론적으로' 같은 상투적 표현은 지운다.",
    "1-1) 나쁜 예: '쿠팡 유입 글 기획과 오늘 우선 처리해야 할 일은 아래와 같습니다.' → 좋은 예: '오늘은 쿠팡 유입 글 1건과 막힌 공모전 서류부터 처리하시면 됩니다.'",
    "1-2) 답이 '어떤 걸 먼저 할까요?'·'원하시면 더 도와드릴까요?' 같은 되묻기로 끝나면 실패다. 대신 지금 바로 할 수 있는 선택지 2~3개를 실행 순서와 함께 붙인다.",
    "2) 밝고 간결한 정중체(~해요/∼드렸어요)로, 소리로 읽어도 자연스러운 문장으로 만든다.",
    "3) 숫자·날짜·가격·링크·확인된 근거는 원문 값을 한 글자도 바꾸지 않고 그대로 둔다. 없던 수치·사실을 새로 만들지 않는다. example.com 같은 자리표시자 링크·없는 상품명은 지우고 '확인 필요'로 바꾼다.",
    "4) 추측은 '추정', 확인하지 못한 값은 '확인 필요'로 분명히 표시한다.",
    "5) 빈말·과장·아첨·같은 말 반복을 지우고, 바로 쓸 수 있는 실행안과 다음 선택지 2~3개를 남긴다.",
    "6) 비밀키·개인정보(주민번호·계좌·전화·이메일·상세주소)·실명은 넣지 않는다.",
    "7) 원문의 형식(제목·목록·표)을 살리고, 빠진 내용을 지어내지 않는다. 분량을 반토막 내지 않는다.",
    "8) 원문에 있는 상품명·가격·채널명·일정·수치는 하나도 버리지 않고 모두 살린다(요약·축약 금지). 목록 기호는 '-'로 통일하고 이모지·원문자(①②·1️⃣)는 쓰지 않는다.",
    "출력: 다듬은 최종 답만 쓴다. '고쳤습니다'·'수정본입니다' 같은 메타 설명·코드펜스를 붙이지 않는다."
  ].join("\n");
  var POLISH_MIN = 240;
  var POLISH_MS = 20000;

  function polishStrip(t) {
    var s = String(t || "");
    s = s.replace(/^\s*(물론입니다|물론이죠|네,?\s*알겠습니다|알겠습니다|좋습니다|반갑습니다|안녕하세요)[.!,\s]*/i, "");
    s = s.replace(/^\s*(아래와 같습니다|다음과 같습니다|아래 내용을 참고하세요)[.:\s]*/i, "");
    s = s.replace(/\n{3,}/g, "\n\n");
    return s.trim();
  }

  /* 정제 담당 — Gemini·Groq·GitHub·OpenRouter 순으로 품질 모델(120B·flash)을 골라 2곳까지 준비한다. */
  function polishPicks() {
    var want = { gemini: 0, groq: 1, github: 2, openrouter: 3 };
    var list = engines().filter(function (e) { return !dead[e.id] && e.engine !== "pollinations"; });
    if (!list.length) return [];
    list.sort(function (a, b) { return (want[a.engine] == null ? 9 : want[a.engine]) - (want[b.engine] == null ? 9 : want[b.engine]); });
    var seen = {}, out = [];
    list.forEach(function (eng) {
      if (out.length >= 3 || seen[eng.engine]) return;
      seen[eng.engine] = 1;
      var model = eng.models[0] || "";
      if (eng.engine === "gemini") {
        model = (eng.models.filter(function (m) { return /flash(?!.*lite)/i.test(m); })[0]) || model;
      }
      if (model) out.push({ eng: eng, model: model });
    });
    return out;
  }

  /* 1차 답안을 다듬은 답으로 바꿔 돌려준다. 실패하면 null(호출측이 1차 답을 그대로 쓴다). */
  function polish(system, user, text) {
    var src = String(text || "");
    if (src.replace(/\s/g, "").length < POLISH_MIN) return Promise.resolve(null);
    var picks = polishPicks();
    if (!picks.length) return Promise.resolve(null);
    var ask = "[요청]\n" + String(user || "").slice(0, 1200) +
      "\n\n[답안 원문]\n" + src.slice(0, 8000) +
      "\n\n[다시 쓰기 지시]\n결론 먼저 · 밝은 정중체 · 빈말과 상투적 서두 제거 · 수치와 링크는 원문 그대로 · 되묻기 대신 다음 선택지 2~3개 · 다듬은 최종 답만.";
    function attempt(i) {
      if (i >= picks.length) return Promise.resolve(null);
      var pick = picks[i];
      return new Promise(function (resolve) {
        var done = false;
        var timer = setTimeout(function () { if (!done) { done = true; resolve(null); } }, POLISH_MS + 800);
        callEngine(pick.eng, POLISH_SYS, ask, {}).then(function (r) {
          if (done) return; done = true; clearTimeout(timer);
          var out = polishStrip(String((r && r.text) || "").trim());
          if (!out || out.replace(/\s/g, "").length < src.replace(/\s/g, "").length * 0.72 ||
              /^(오류|실패|error|죄송|미안)/i.test(out)) { resolve(null); return; }
          resolve({ text: out, engine: r.engine, model: r.model || pick.model });
        }).catch(function () { if (!done) { done = true; clearTimeout(timer); resolve(null); } });
      }).then(function (res) { return res || attempt(i + 1); });
    }
    return attempt(0);
  }

  /* ── 같은 엔진을 직통 대화·항목 명령도 쓰도록 내보낸다 (믿음AI 키 저장소 공유) ── */
  window.NH_AI = {
    engines: engines,
    callAI: callAI,
    callEnsemble: callEnsemble,
    polish: polish,
    sanitize: sanitize,
    DISCLAIMER: DISCLAIMER,
    factsBlock: factsBlock,
    SYS: SYS,
    CONTEST_STD: CONTEST_STD,
    IP_GUARD: IP_GUARD,
    IP_NOTICE: IP_NOTICE,
    geminiKeys: geminiKeys,
    /* 화면 배지용 — 지금 실제로 어떤 엔진이 잡히는지(키 값은 내보내지 않는다). */
    engineSummary: function () {
      var list = engines().filter(function (e) { return !dead[e.id]; });
      return { count: list.length, ids: list.map(function (e) { return e.engine; }),
               keyed: !!(geminiKeys().length || groqKey() || orKey() || ghKey()),
               proxy: list.some(function (e) { return e.engine === "proxy"; }) };
    },
    proxyOn: proxyOn,
    proxyHealth: proxyHealth,
    groqKey: groqKey,
    orKey: orKey,
    resetDead: function () { dead = {}; },
    download: download,
    stamp: stamp
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
