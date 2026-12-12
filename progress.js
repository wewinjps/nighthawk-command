/* 나이트호크 — 🛰 실시간 작업 현황판 (진행률 % · 트랙별 상태 · 최근 기록 · 동시 실행/속도 설정)
   읽는 것: data/runs-status.json(합치기 잡이 남긴 최종 기록) + GitHub 공개 API(실행 중 잡·단계)
   0원 원칙: GitHub 공개 API 인증 없이 읽는다. 토큰은 '실행 버튼'을 누를 때만, 이 기기에 저장된 것만 쓴다. */
(function () {
  "use strict";

  var REPO = "wewinjps/nighthawk-command";
  var BRANCH = "main";
  var WF = "autopilot.yml";
  var SET_KEY = "nh.ap.settings.v1";
  var PAT_KEY = "nh.gh.pat";              // 오토파일럿 탭과 같은 토큰(발행에도 쓰는 것)
  var API_TTL_IDLE = 120000;              // 실행 중이 아닐 때: 2분에 1회(공개 API 시간당 60회 보호)
  var API_TTL_LIVE = 20000;               // 실행 중: 20초
  var STATUS_TTL = 30000;                 // 상태 파일: 30초

  var TRACKS = [
    { key: "monitor", name: "앱·채널 점검", target: 17 },
    { key: "content", name: "콘텐츠·블로그", target: 9 },
    { key: "brief", name: "일일 브리핑", target: 2 },
    { key: "affiliate", name: "쿠팡·해외제휴", target: 10 },
    { key: "youtube", name: "유튜브 3채널", target: 3 },
    { key: "contests", name: "공모전 패키지", target: 4 },
    { key: "discovery", name: "수익 발굴", target: 5 },
    { key: "pop", name: "POP 틀", target: 3 }
  ];

  var $ = function (s, r) { return (r || document).querySelector(s); };
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } }

  var timeFmt = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
  var dtFmt = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month: "2-digit", day: "2-digit", hour12: false, hour: "2-digit", minute: "2-digit" });
  function hhmmss(iso) {
    var d = iso ? new Date(iso) : new Date();
    if (isNaN(d.getTime())) return "—";
    return timeFmt.format(d).replace(/^24/, "00");
  }
  function mmddhhmm(iso) {
    var d = iso ? new Date(iso) : new Date();
    if (isNaN(d.getTime())) return "—";
    return dtFmt.format(d);
  }

  var state = {
    status: null,
    live: null,           // {run, jobs, percent, current}
    settings: loadSettings(),
    lastStatusAt: 0,
    lastApiAt: 0,
    apiErrs: 0,
    apiBlockedUntil: 0
  };

  function loadSettings() {
    var def = { max_parallel: 8, speed_mode: "always" };
    try {
      var raw = JSON.parse(lsGet(SET_KEY) || "null");
      if (raw && typeof raw === "object") {
        return {
          max_parallel: Math.max(1, Math.min(20, parseInt(raw.max_parallel, 10) || 8)),
          speed_mode: ["always", "standard", "fast", "turbo"].indexOf(raw.speed_mode) >= 0 ? raw.speed_mode : "always"
        };
      }
    } catch (e) { /* 기본값 */ }
    return def;
  }
  function saveSettings() { lsSet(SET_KEY, JSON.stringify(state.settings)); }

  /* ── GitHub 공개 API — ETag 로 바뀐 것만 받는다(한도 보호) ── */
  var apiCache = {};
  function apiGet(path) {
    var url = "https://api.github.com" + path;
    var headers = { "Accept": "application/vnd.github+json" };
    var hit = apiCache[path];
    if (hit && hit.etag) headers["If-None-Match"] = hit.etag;
    return fetch(url, { headers: headers, cache: "no-store" }).then(function (r) {
      if (r.status === 304 && hit) return hit.body;
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json().then(function (body) {
        var etag = r.headers.get("ETag");
        if (etag) apiCache[path] = { etag: etag, body: body };
        return body;
      });
    });
  }

  function jobPct(job) {
    if (!job) return 0;
    if (job.status === "completed") return 100;
    var steps = job.steps || [];
    if (!steps.length) return job.status === "in_progress" ? 8 : (job.status === "queued" ? 2 : 0);
    var done = 0;
    for (var i = 0; i < steps.length; i++) {
      if (steps[i].status === "completed") done++;
      else if (steps[i].status === "in_progress") done += 0.5;
    }
    var p = Math.round(100 * done / steps.length);
    return Math.max(4, Math.min(97, p));
  }

  function jobLabel(name) {
    if (name === "gate") return "회차 판단(게이트)";
    if (name === "finalize") return "합치기(자율 완결)";
    if (name.indexOf("track-") === 0) {
      var k = name.slice(6);
      for (var i = 0; i < TRACKS.length; i++) if (TRACKS[i].key === k) return TRACKS[i].name;
    }
    return name;
  }

  function computeLive(run, jobs) {
    if (!run) return null;
    var st = run.status;
    if (st !== "in_progress" && st !== "queued" && st !== "waiting") return null;
    var list = (jobs && jobs.jobs) || [];
    if (!list.length) {
      return { run: run, jobs: [], percent: st === "queued" ? 3 : 8, current: st === "queued" ? "회차 대기 중" : "잡 준비 중" };
    }
    var sum = 0, cur = "";
    for (var i = 0; i < list.length; i++) {
      var j = list[i];
      sum += jobPct(j);
      if (!cur && j.status === "in_progress") cur = jobLabel(j.name);
    }
    var pct = Math.round(sum / list.length);
    if (!cur) {
      var doneAll = list.every(function (j) { return j.status === "completed" || j.conclusion; });
      cur = doneAll ? "합치기 마무리" : "다음 트랙 대기";
    }
    return { run: run, jobs: list, percent: pct, current: cur };
  }

  /* ── 화면 ── */
  function setBadge(text, cls) {
    var el = $("#pbState");
    if (!el) return;
    el.textContent = text;
    el.className = "pb-badge is-" + cls;
  }

  function render() {
    if (!$("#progressBoard")) return;
    var s = state.status || {};
    var o = s.overall || {};
    var live = state.live;
    var percent = live ? live.percent : (typeof o.percent === "number" ? o.percent : 0);
    // 실행 중인데 모든 잡이 끝나 보이는 순간(합치기 마무리)에도 100%로 단정하지 않는다.
    if (live && live.run && live.run.status === "in_progress" && percent >= 100) percent = 99;

    var pEl = $("#pbPercent");
    if (pEl) pEl.textContent = percent;
    var bar = $("#pbBar");
    if (bar) bar.style.width = Math.max(0, Math.min(100, percent)) + "%";
    var board = $("#progressBoard");
    if (board) board.className = "block board" + (live ? " is-live" : (o.state === "자율 완료" || o.state === "자동 복구 완료" ? " is-done" : ""));

    if (live) {
      setBadge("실행 중", "live");
    } else if (o.state) {
      setBadge(o.state, (o.state === "부분 완료" || o.state === "부분 실행") ? "warn" : "done");
    } else {
      setBadge("대기 중", "idle");
    }

    var tag = $("#pbRunTag");
    function evLabel(e) {
      return e === "workflow_dispatch" ? "수동" : (e === "local" ? "로컬 시험" : "정기");
    }
    if (tag) {
      var t = "";
      if (live) {
        t = "LIVE · " + evLabel(live.run.event) + " 회차";
      } else if (s.run && s.generated_at) {
          t = evLabel(s.run.event) + " · " + (((s.settings || {}).always_run === false) ? speedLabel(s.run.speed_mode) : "무조건 실행") + " · " + (s.run.max_parallel || 8) + "트랙";
      }
      tag.textContent = t;
      tag.hidden = !t;
    }

    var now = $("#pbNow");
    if (now) {
      if (live) {
        now.textContent = "▶ " + live.current + " 진행 중";
      } else if (o.state) {
        now.textContent = "마지막 회차 " + o.state + " — " + (((s.settings || {}).always_run === false)
          ? ("다음 회차는 " + speedLabel((s.settings || {}).speed_mode) + " 간격으로 자동 시작")
          : "간격 건너뛰기 없음 · 5분 트리거마다 8트랙 풀가동");
      } else {
        now.textContent = "첫 회차를 기다리는 중입니다 (자동 실행 5분마다 후보 · 설정 간격에 맞춰 실제 실행)";
      }
    }
    var counts = $("#pbCounts");
    if (counts) {
      var pub = s.published || {};
      var pend = s.pending || {};
      var pubBits = "🌐 라이브 배포 " + (pub.today || 0) + "개(이번 회차 " + (pub.this_run || 0) + "개)" +
        " · 📮 올릴 준비 " + (pend.pending || 0) + "건";
      if (live) {
        var doneJ = live.jobs.filter(function (j) { return j.status === "completed"; }).length;
        counts.textContent = pubBits + " · 잡 " + doneJ + "/" + (live.jobs.length || 9) + " 완료 · 🦅 나이트 가동";
      } else if (o.state) {
        counts.textContent = pubBits + " · 품질 " + (o.quality || 0) + "% · 트랙 " +
          (o.tracks_done || 0) + "/" + (o.tracks_total || 0) + " 정상 · 🦅 나이트 완료";
      } else {
        counts.textContent = "—";
      }
    }
    var when = $("#pbWhen");
    if (when) {
      when.textContent = (live ? "실행 중 · " : "갱신 ") + hhmmss(new Date().toISOString()) + " KST";
    }
    var hint = $("#pbHint");
    if (hint && live) {
      hint.innerHTML = "지금 <b>" + esc(live.run.display_title || live.run.name || "Nighthawk Autopilot") + "</b> 회차가 돌고 있습니다. " +
        '아래 막대는 GitHub Actions 의 실제 잡·단계 진행률입니다. <a class="block-link" href="' + esc(live.run.html_url || "#") +
        '" target="_blank" rel="noopener">실행 로그 열기 →</a>';
    } else if (hint && s.run && s.run.url) {
      hint.innerHTML = "트랙 8개가 <b>동시에</b> 돌고, 마지막 <b>합치기</b> 잡이 결과를 한 파일로 모아 100%로 끝냅니다. " +
        '<a class="block-link" href="' + esc(s.run.url) + '" target="_blank" rel="noopener">마지막 실행 로그 →</a>';
    }

    renderTracks(live);
    renderLog();
    renderSettingsForm();
  }

  function speedLabel(mode) {
    if (mode === "always") return "무조건 매 회차 실행(최대)";
    return mode === "turbo" ? "최대 10분" : (mode === "fast" ? "고속 15분" : "표준 30분");
  }
  /* 워크플로 입력(speed_mode)은 표준/고속/최대 10분 세 가지 choice 만 받는다(워크플로 파일은
     GitHub App 에 workflows 권한이 없어 고칠 수 없다). 게이트는 어느 값이든 무조건 실행하므로
     '무조건 매 회차'는 turbo 로 보내도 동작이 같다. */
  function dispatchMode(mode) {
    return mode === "always" ? "turbo" : mode;
  }

  function renderTracks(live) {
    var box = $("#pbTracks");
    if (!box) return;
    var rows = [];
    var byKey = {};
    var st = (state.status && state.status.tracks) || [];
    for (var i = 0; i < st.length; i++) byKey[st[i].key] = st[i];

    var liveJobs = {};
    if (live) {
      for (var j = 0; j < live.jobs.length; j++) liveJobs[live.jobs[j].name] = live.jobs[j];
    }

    for (var t = 0; t < TRACKS.length; t++) {
      var tr = TRACKS[t];
      var srow = byKey[tr.key] || {};
      var lj = liveJobs["track-" + tr.key];
      var pct, stt, cls, done, target, note;
      if (lj) {
        pct = jobPct(lj);
        if (lj.status === "completed") { stt = lj.conclusion === "success" ? "완료" : "복구"; cls = lj.conclusion === "success" ? "done" : "warn"; }
        else if (lj.status === "in_progress") { stt = "진행"; cls = "live"; }
        else if (lj.status === "queued" || lj.status === "waiting") { stt = "대기"; cls = "idle"; }
        else { stt = "건너뜀"; cls = "idle"; pct = 0; }
        done = srow.done || 0;
        target = srow.target || tr.target;
        note = lj.status === "in_progress" ? "지금 실행 중" : "";
      } else if (srow.state) {
        pct = typeof srow.percent === "number" ? srow.percent : 100;
        stt = srow.state; cls = srow.state === "완료" ? "done" : (srow.state === "자동 복구" ? "warn" : "idle");
        done = srow.done || 0;
        target = srow.target || tr.target;
        note = srow.elapsed_ms ? (Math.round(srow.elapsed_ms / 100) / 10) + "초" : "";
        if (srow.error) note = "오류: " + srow.error;
      } else {
        pct = 0; stt = "대기"; cls = "idle"; done = 0; target = tr.target; note = "";
      }
      rows.push({ name: tr.name, pct: pct, state: stt, cls: cls, done: done, target: target, note: note, key: tr.key, actor: srow.actor || "night" });
    }

    /* 합치기 잡 — 실행 중일 때만 한 줄 더 */
    if (live) {
      var fj = liveJobs["finalize"];
      if (fj) {
        rows.push({
          name: "합치기(자율 완결)", pct: jobPct(fj),
          state: fj.status === "completed" ? (fj.conclusion === "success" ? "완료" : "확인 필요") : (fj.status === "in_progress" ? "진행" : "대기"),
          cls: fj.status === "completed" ? "done" : "live", done: 0, target: 0, note: "", key: "finalize", actor: "night"
        });
      }
    }

    var html = "";
    var A = window.NH_ACTOR;
    var offMap = (window.NH_TRACKS && window.NH_TRACKS.coreOff) ? window.NH_TRACKS.coreOff() : {};
    for (var r = 0; r < rows.length; r++) {
      var x = rows[r];
      if (offMap[x.key] && !live) { x.state = "꺼짐"; x.cls = "idle"; }
      html += '<div class="pb-tr' + (offMap[x.key] ? " is-off" : "") + '">' +
        '<span class="pb-tr-act">' + (A ? A.icon(x.actor || "night", { title: (x.name || "") + " · " + A.label(x.actor || "night") }) : "") + '</span>' +
        '<span class="pb-tr-name">' + esc(x.name) + '</span>' +
        '<span class="pb-tr-bar"><i class="' + x.cls + '" style="width:' + Math.max(0, Math.min(100, x.pct)) + '%"></i></span>' +
        '<span class="pb-tr-pct">' + x.pct + '%</span>' +
        '<span class="pb-tr-st ' + x.cls + '">' + esc(x.state) + '</span>' +
        '<span class="pb-tr-n">' + (x.target ? x.done + "/" + x.target : "") + '</span>' +
        '<span class="pb-tr-note">' + esc(x.note || "") + "</span>" +
        "</div>";
    }
    box.innerHTML = html;
  }

  function renderLog() {
    var tb = $("#pbLogTable");
    if (!tb) return;
    var s = state.status || {};
    var hist = (s.history || []).slice().reverse().slice(0, 8);
    var note = $("#pbLogNote");
    if (note) note.textContent = hist.length ? "최근 " + hist.length + "회차" : "기록 없음";

    var head = '<thead><tr><th>회차</th><th>결과</th><th>성공률</th><th>소요</th><th>생성</th><th>복구</th></tr></thead>';
    var body = "";
    if (!hist.length) {
      body = '<tr><td colspan="6" class="pb-empty">아직 기록이 없습니다. 첫 병렬 회차가 끝나면 여기에 쌓입니다.</td></tr>';
    } else {
      for (var i = 0; i < hist.length; i++) {
        var h = hist[i];
        var ok = h.state === "자율 완료";
        body += "<tr>" +
          "<td>" + esc(mmddhhmm(h.at)) + "</td>" +
          '<td><span class="pb-dot ' + (ok ? "ok" : (h.state === "자동 복구 완료" ? "warn" : "bad")) + '"></span>' + esc(h.state || "-") + "</td>" +
          "<td>" + (h.success_rate == null ? "—" : h.success_rate + "%") + "</td>" +
          "<td>" + (h.elapsed_s == null ? "—" : h.elapsed_s + "초") + "</td>" +
          "<td>" + (h.produced == null ? "—" : h.produced + "건") + "</td>" +
          "<td>" + (h.auto_recovered ? h.auto_recovered + "트랙" : "없음") + "</td>" +
          "</tr>";
      }
    }
    tb.innerHTML = head + "<tbody>" + body + "</tbody>";
  }

  function renderSettingsForm() {
    var sel = $("#pbParallel");
    if (sel && !sel.options.length) {
      for (var i = 1; i <= 8; i++) {
        var o = document.createElement("option");
        o.value = String(i);
        o.textContent = i + "트랙" + (i === 8 ? " (전체)" : "");
        sel.appendChild(o);
      }
    }
    if (sel) sel.value = String(state.settings.max_parallel);
    var sp = $("#pbSpeed");
    if (sp) {
      var btns = sp.querySelectorAll("button[data-speed]");
      for (var b = 0; b < btns.length; b++) {
        btns[b].classList.toggle("is-on", btns[b].getAttribute("data-speed") === state.settings.speed_mode);
        btns[b].setAttribute("aria-checked", btns[b].getAttribute("data-speed") === state.settings.speed_mode ? "true" : "false");
      }
    }
  }

  function setOut(msg, tone) {
    var el = $("#pbSetOut");
    if (!el) return;
    el.textContent = msg;
    el.className = "hint" + (tone ? " " + tone : "");
  }
  /* 토큰 권한이 막혔을 때 바로 해결할 수 있는 1클릭 링크 (#31012) */
  function tokHelp() {
    return '<span class="tok-help">' +
      '<a href="https://github.com/settings/tokens/new?scopes=repo,workflow&description=Nighthawk-Command" target="_blank" rel="noopener">🔑 repo·workflow 체크된 토큰 만들기</a>' +
      '<a href="https://github.com/wewinjps/nighthawk-command/actions/workflows/autopilot.yml" target="_blank" rel="noopener">▶ GitHub Actions 직접 열기</a>' +
      '</span>';
  }
  function setOutRich(msg, tone, help) {
    var el = $("#pbSetOut");
    if (!el) return;
    el.innerHTML = esc(msg) + (help ? tokHelp() : "");
    el.className = "hint" + (tone ? " " + tone : "");
  }
  function isPermDenied(why) {
    var w = String(why || "").toLowerCase();
    return w.indexOf("not accessible") >= 0 || w.indexOf("actions:write") >= 0 || w.indexOf("resource not") >= 0 || w.indexOf("forbidden") >= 0;
  }

  /* ── 저장소 설정 파일(data/autopilot-settings.json) 쓰기 — 토큰 있을 때만 ── */
  function pushSettingsFile() {
    var token = (lsGet(PAT_KEY) || "").trim();
    if (!token) return Promise.resolve({ ok: false, why: "no-token" });
    var api = "https://api.github.com/repos/" + REPO + "/contents/data/autopilot-settings.json";
    var headers = { Authorization: "token " + token, Accept: "application/vnd.github+json" };
    return fetch(api, { headers: headers, cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : { sha: null }; })
      .then(function (cur) {
        var body = {
          schema: 1,
          speed_mode: state.settings.speed_mode,
          max_parallel: state.settings.max_parallel,
          updated_at: new Date().toISOString(),
          applied_by: "ui",
          note: "화면의 동시 실행·속도 설정. 게이트 잡이 이 값을 읽어 정기 실행 간격을 맞춥니다."
        };
        var b64 = btoa(unescape(encodeURIComponent(JSON.stringify(body, null, 2) + "\n")));
        var payload = { message: "chore(autopilot): 화면 설정 — " + speedLabel(state.settings.speed_mode) + " · " + state.settings.max_parallel + "트랙", content: b64, branch: BRANCH };
        if (cur && cur.sha) payload.sha = cur.sha;
        return fetch(api, {
          method: "PUT",
          headers: { Authorization: "token " + token, Accept: "application/vnd.github+json", "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        }).then(function (res) {
          if (res.ok) return { ok: true };
          return res.json().then(function (j) { return { ok: false, why: (j && j.message) || ("HTTP " + res.status) }; });
        });
      })
      .catch(function (e) { return { ok: false, why: String((e && e.message) || e) }; });
  }

  function dispatch() {
    var token = (lsGet(PAT_KEY) || "").trim();
    if (!token) {
      setOutRich("GitHub 토큰이 없어 여기서 실행을 걸 수 없습니다. ⚙️ 설정 → 3번 GitHub PAT 칸에 토큰(repo·workflow)을 넣으면 이 버튼이 바로 회차를 띄웁니다. 지금은 GitHub Actions에서 Run workflow 로 실행할 수 있습니다.", "warn", true);
      return Promise.resolve(false);
    }
    setOut("회차를 띄우는 중…");
    var url = "https://api.github.com/repos/" + REPO + "/actions/workflows/" + WF + "/dispatches";
    return fetch(url, {
      method: "POST",
      headers: { Authorization: "token " + token, Accept: "application/vnd.github+json", "Content-Type": "application/json" },
      body: JSON.stringify({ ref: BRANCH, inputs: { max_parallel: String(state.settings.max_parallel), speed_mode: dispatchMode(state.settings.speed_mode) } })
    }).then(function (res) {
      if (res.status === 204) {
        setOut("✅ " + speedLabel(state.settings.speed_mode) + " · " + state.settings.max_parallel + "트랙으로 회차를 띄웠습니다. 20~40초 뒤 위 진행률이 움직입니다.");
        state.lastApiAt = 0;
        setTimeout(refreshApi, 20000);
        setTimeout(refreshApi, 45000);
        setTimeout(refreshStatus, 90000);
        return true;
      }
      return res.json().then(function (j) {
        var msg = (j && j.message) || ("HTTP " + res.status);
        if (res.status === 404 || res.status === 403 || isPermDenied(msg)) {
          setOutRich("실행 요청이 거절됐습니다: " + msg + " — 토큰에 repo + workflow(actions:write) 권한이 필요합니다. 아래 링크로 바로 만들거나, Actions에서 직접 실행하세요.", "warn", true);
        } else {
          setOut("실행 요청이 거절됐습니다: " + msg, "warn");
        }
        return false;
      });
    }).catch(function (e) {
      setOutRich("실행 요청 실패: " + String((e && e.message) || e), "warn", true);
      return false;
    });
  }

  /* ── 읽기 ── */
  function loadStatus() {
    state.lastStatusAt = Date.now();
    return fetch("data/runs-status.json?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) {
        if (d && typeof d === "object") {
          state.status = d;
          if (d.settings && !lsGet(SET_KEY)) {
            state.settings.max_parallel = d.settings.max_parallel || 8;
            state.settings.speed_mode = d.settings.speed_mode || "standard";
          }
          render();
        }
      })
      .catch(function () {
        if (!state.status) { state.status = null; render(); }
      });
  }

  function refreshApi() {
    state.lastApiAt = Date.now();
    if (state.apiBlockedUntil && Date.now() < state.apiBlockedUntil) { render(); return Promise.resolve(null); }
    return apiGet("/repos/" + REPO + "/actions/workflows/" + WF + "/runs?per_page=3")
      .then(function (d) {
        var runs = (d && d.workflow_runs) || [];
        if (!runs.length) { state.live = null; render(); return null; }
        var latest = runs[0];
        if (latest.status === "in_progress" || latest.status === "queued" || latest.status === "waiting") {
          return apiGet("/repos/" + REPO + "/actions/runs/" + latest.id + "/jobs?per_page=20")
            .then(function (j) {
              state.live = computeLive(latest, j);
              state.apiErrs = 0;
              render();
              return true;
            })
            .catch(function () { state.live = null; render(); return null; });
        }
        state.live = null;
        state.apiErrs = 0;
        render();
        return null;
      })
      .catch(function (e) {
        state.apiErrs++;
        state.live = null;
        if (/40[13]|429/.test(String(e && e.message))) state.apiBlockedUntil = Date.now() + 10 * 60000;
        render();
        return null;
      });
  }

  /* ── 주기 갱신 ── */
  var statusTimer = null, apiTimer = null;
  function scheduleStatus() {
    clearTimeout(statusTimer);
    statusTimer = setTimeout(function () {
      if (document.hidden) { scheduleStatus(); return; }
      loadStatus().then(scheduleStatus);
    }, STATUS_TTL);
  }
  function scheduleApi() {
    clearTimeout(apiTimer);
    var ttl = state.live ? API_TTL_LIVE : API_TTL_IDLE;
    apiTimer = setTimeout(function () {
      if (document.hidden) { scheduleApi(); return; }
      refreshApi().then(scheduleApi);
    }, ttl);
  }

  function init() {
    if (!$("#progressBoard")) return;
    renderSettingsForm();
    loadStatus().then(scheduleStatus);
    refreshApi().then(scheduleApi);

    var rf = $("#pbRefresh");
    if (rf) rf.addEventListener("click", function () { state.lastStatusAt = 0; loadStatus(); refreshApi(); });

    var sel = $("#pbParallel");
    if (sel) sel.addEventListener("change", function () {
      state.settings.max_parallel = Math.max(1, Math.min(20, parseInt(sel.value, 10) || 8));
      saveSettings();
      renderSettingsForm();
      setOut("동시 실행 " + state.settings.max_parallel + "트랙으로 저장했습니다. [설정 저장]을 누르면 저장소에도 남습니다.");
    });

    var sp = $("#pbSpeed");
    if (sp) sp.addEventListener("click", function (e) {
      var b = e.target.closest ? e.target.closest("button[data-speed]") : null;
      if (!b) return;
      state.settings.speed_mode = b.getAttribute("data-speed");
      saveSettings();
      renderSettingsForm();
      setOut("속도 " + speedLabel(state.settings.speed_mode) + "으로 저장했습니다.");
    });

    var sv = $("#pbSave");
    if (sv) sv.addEventListener("click", function () {
      /* 1) 먼저 이 기기에 저장하고 화면에 바로 적용한다 — 토큰이 없어도 버튼이 '실패'처럼 보이지 않게. */
      saveSettings();
      renderSettingsForm();
      setOut("✅ 이 기기에 저장했고 화면에 바로 적용했습니다 — " + speedLabel(state.settings.speed_mode) + " · " + state.settings.max_parallel + "트랙. 저장소에도 남기는 중…");
      if (!(lsGet(PAT_KEY) || "").trim()) {
        setOutRich("이 기기에 저장·적용했습니다. 다른 기기·다음 자동 실행까지 맞추려면 GitHub PAT가 필요합니다(권한 repo·workflow).", "warn", true);
        return;
      }
      /* 2) 토큰이 있으면 저장소 설정 파일에도 남긴다(실패해도 위 로컬 적용은 그대로). */
      pushSettingsFile().then(function (r) {
        if (r.ok) setOut("✅ 이 기기 + 저장소에 저장했습니다. 다음 자동 실행부터 " + speedLabel(state.settings.speed_mode) + " · " + state.settings.max_parallel + "트랙으로 돕니다.");
        else if (r.why === "no-token") setOutRich("이 기기에 저장·적용했습니다. GitHub PAT를 넣으면 저장소에도 남습니다.", "warn", true);
        else if (isPermDenied(r.why)) setOutRich("이 기기에는 저장·적용했습니다. 저장소 반영은 토큰 권한 때문에 막혔습니다 — " + r.why + " (repo + workflow 권한이 필요합니다)", "warn", true);
        else setOutRich("이 기기에는 저장·적용했습니다. 저장소 반영만 실패: " + r.why, "warn", false);
      });
    });

    var tb = $("#pbTurbo");
    if (tb) tb.addEventListener("click", function () {
      state.settings.speed_mode = "turbo";
      state.settings.max_parallel = 8;
      saveSettings();
      renderSettingsForm();
      pushSettingsFile().then(function () { dispatch(); });
    });

    document.addEventListener("visibilitychange", function () {
      if (document.hidden) return;
      if (Date.now() - state.lastStatusAt > STATUS_TTL) loadStatus();
      if (Date.now() - state.lastApiAt > 15000) refreshApi();
    });

    /* 20분 넘게 아무 갱신이 없으면(잠자기·백그라운드) 한 번 더 당긴다 */
    setInterval(function () {
      if (document.hidden) return;
      if (Date.now() - state.lastStatusAt > 120000) loadStatus();
      if (Date.now() - state.lastApiAt > (state.live ? 60000 : 300000)) refreshApi();
    }, 60000);
  }

  window.NH_PROGRESS = { render: render, state: state };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
