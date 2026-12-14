/* 🤖→🦅 지시실(Command Room) — 믿음이 새벽(새벽엔진)에게 지시하고 결과를 바로 보는 전체 화면 공간
   2026-12-14 대표 지시: "믿음이가 새벽이 명령하는창도 동일하게 … 일반창처럼 업글해서 크게 만들어줘 답답해"
   · 좁은 모달/서랍이 아니라 화면 전체(100%)를 쓰는 공간이다. 왼쪽 = 지시 입력·대화, 오른쪽 = 실행·보고.
   · 모바일(430px)에서는 한 줄로 쌓이고, 입력창은 일반 채팅창과 같은 높이로 크게 잡는다.
   · 값은 공개 JSON(data/*.json)만 읽는다 — 없는 숫자는 '—'. 지시 전송은 window.NH_CHAT.send 로 넘긴다.
   · 이 파일은 화면만 담당한다(CSS 도 스스로 주입). 다른 화면·데이터를 바꾸지 않는다. */
(function () {
  "use strict";
  if (window.NH_CMDROOM) return;
  var BASE = "data/";
  var LS_DRAFT = "nh.cmdroom.draft.v1";
  var LS_LOG = "nh.cmdroom.log.v1";
  var CHIPS = [
    { t: "오늘 실적 요약", m: "오늘 실적을 주체별(새벽·믿음·나이트·캡틴)로 나눠서 요약해줘. 생산·라이브·게시·접수 숫자는 data/performance.json 기준으로." },
    { t: "끊긴 곳 점검", m: "지금 분야 연쇄(data/sector-chain.json)에서 끊긴 곳과 다음 회차에 이어서 할 일을 정리해줘." },
    { t: "제재 위험 점검", m: "지금 플랫폼 안전 한도에서 상한에 닿은 채널과 남은 여력을 표로 보여줘. 넘긴 곳이 있으면 바로 멈춰." },
    { t: "공모전 진행", m: "진행 중인 공모전의 마감·발표일과 지금 필요한 마무리 작업을 정리해줘." },
    { t: "회차 실행", m: "나이트호크 회차를 지금 한 번 돌려줘. 실행 전에 상한·중복을 먼저 확인하고 결과를 보고해." }
  ];

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function el(t, c, h) { var n = document.createElement(t); if (c) n.className = c; if (h != null) n.innerHTML = h; return n; }
  function readLS(k, d) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } }
  function writeLS(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
  function fetchJson(name) {
    return fetch(BASE + name + "?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .catch(function () { return null; });
  }
  function num(v) { return (v == null || v === "" || isNaN(Number(v))) ? "—" : Number(v).toLocaleString("ko-KR"); }

  /* ── 스타일 — 일반 에이전트 창과 같은 결(전체 화면·큰 입력창) ── */
  var CSS = ''
    + '.cr{position:fixed;inset:0;z-index:99;display:none;flex-direction:column;background:#0B1220;color:#E8EEF6}'
    + '.cr.on{display:flex}'
    + '.cr-bar{flex:0 0 auto;display:flex;align-items:center;gap:10px;padding:calc(12px + env(safe-area-inset-top)) 18px 12px;background:#0E1B2E;border-bottom:1px solid rgba(255,255,255,.1)}'
    + '.cr-bar b{font-size:16px}.cr-bar .cr-sub{font-size:12px;color:#93A4BD}'
    + '.cr-bar .cr-right{margin-left:auto;display:flex;align-items:center;gap:8px}'
    + '.cr-pill{font-size:11.5px;padding:4px 10px;border-radius:999px;background:rgba(56,189,120,.16);color:#7FE0A8;border:1px solid rgba(56,189,120,.4)}'
    + '.cr-x{height:34px;padding:0 12px;border-radius:10px;border:1px solid rgba(255,255,255,.16);background:#16263D;color:#D8E2EE;font-size:13px}'
    + '.cr-body{flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,.85fr);gap:18px;padding:18px 18px 12px;overflow:hidden}'
    + '.cr-col{min-width:0;min-height:0;display:flex;flex-direction:column;gap:14px;overflow:auto;padding-right:2px}'
    + '.cr-card.cr-grow{flex:1;min-height:200px;display:flex;flex-direction:column}'
    + '.cr-card.cr-grow .cr-log{flex:1;max-height:none}'
    + '.cr-card{background:#111B2C;border:1px solid rgba(255,255,255,.09);border-radius:16px;padding:16px 18px}'
    + '.cr-card h3{margin:0 0 10px;font-size:14.5px;display:flex;align-items:center;gap:8px}'
    + '.cr-card h3 small{font-weight:500;font-size:11.5px;color:#93A4BD}'
    + '.cr-chips{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 12px}'
    + '.cr-chip{font-size:12.5px;padding:7px 11px;border-radius:999px;border:1px solid rgba(255,255,255,.16);background:#16263D;color:#D8E2EE;cursor:pointer}'
    + '.cr-chip:hover{border-color:rgba(124,232,176,.5)}'
    + '.cr-input{width:100%;box-sizing:border-box;min-height:168px;resize:vertical;border-radius:14px;border:1px solid rgba(255,255,255,.16);background:#0B1220;color:#E8EEF6;padding:14px 15px;font-size:15px;line-height:1.7;font-family:inherit}'
    + '.cr-input:focus{outline:none;border-color:rgba(124,232,176,.55)}'
    + '.cr-actions{display:flex;align-items:center;gap:10px;margin-top:12px;flex-wrap:wrap}'
    + '.cr-send{height:44px;padding:0 20px;border-radius:12px;border:1px solid #7CE8B0;background:#7CE8B0;color:#08231A;font-weight:800;font-size:14px;cursor:pointer}'
    + '.cr-ghost{height:44px;padding:0 16px;border-radius:12px;border:1px solid rgba(255,255,255,.16);background:#16263D;color:#D8E2EE;font-size:13px;cursor:pointer}'
    + '.cr-hint{font-size:11.5px;color:#7E8DA4}'
    + '.cr-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:10px}'
    + '.cr-kpi{background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.07);border-radius:12px;padding:11px 12px}'
    + '.cr-kpi em{display:block;font-style:normal;font-size:11px;color:#93A4BD}'
    + '.cr-kpi strong{display:block;font-size:21px;margin-top:2px}'
    + '.cr-row{display:flex;align-items:center;gap:8px;font-size:12.5px;padding:7px 0;border-bottom:1px dashed rgba(255,255,255,.08)}'
    + '.cr-row .t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}'
    + '.cr-who{font-size:11px;padding:2px 7px;border-radius:999px;background:rgba(124,232,176,.14);color:#7FE0A8;white-space:nowrap}'
    + '.cr-log{display:flex;flex-direction:column;gap:10px;max-height:38vh;overflow:auto}'
    + '.cr-msg{border-radius:12px;padding:10px 12px;font-size:13px;line-height:1.65;background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.07)}'
    + '.cr-msg.me{background:rgba(124,232,176,.1);border-color:rgba(124,232,176,.3)}'
    + '.cr-msg .st{display:block;font-size:11px;color:#93A4BD;margin-top:4px}'
    + '.cr-empty{font-size:12.5px;color:#7E8DA4;padding:8px 0}'
    + '.cr-foot{flex:0 0 auto;padding:8px 18px calc(10px + env(safe-area-inset-bottom));font-size:11.5px;color:#7E8DA4;border-top:1px solid rgba(255,255,255,.08)}'
    + '@media (max-width:900px){.cr-body{grid-template-columns:1fr;gap:12px;padding:12px 12px 8px;overflow:auto}'
    + '.cr-col{overflow:visible}.cr-input{min-height:140px;font-size:16px}.cr-log{max-height:none}'
    + '.cr-bar b{font-size:15px}.cr-bar .cr-sub{display:none}}'
    + '@media (max-width:430px){.cr-body{padding:10px 10px 8px}.cr-card{padding:13px 14px;border-radius:14px}.cr-send{flex:1}}';

  function ensure() {
    if (document.getElementById("cmdRoom")) return;
    if (!document.getElementById("crCss")) {
      var st = el("style"); st.id = "crCss"; st.textContent = CSS; document.head.appendChild(st);
    }
    var box = el("section", "cr"); box.id = "cmdRoom"; box.setAttribute("aria-label", "믿음 → 새벽 지시실");
    box.innerHTML = ''
      + '<div class="cr-bar"><b>🤖 믿음 → 🦅 새벽 지시실</b>'
      + '<span class="cr-sub">지시하고, 실행·보고를 같은 화면에서 봅니다</span>'
      + '<div class="cr-right"><span class="cr-pill" id="crState">연결 확인 중</span>'
      + '<button class="cr-x" id="crClose" type="button">닫기</button></div></div>'
      + '<div class="cr-body">'
      + '  <div class="cr-col">'
      + '    <div class="cr-card"><h3>📝 지시 입력 <small>Ctrl/⌘+Enter 로 보내기 · 초안은 이 기기에 저장</small></h3>'
      + '      <div class="cr-chips" id="crChips"></div>'
      + '      <textarea class="cr-input" id="crInput" placeholder="예) 오늘 남은 상한 안에서 영문 가이드 2편만 올리고, 실적은 주체별로 정리해줘"></textarea>'
      + '      <div class="cr-actions"><button class="cr-send" id="crSend" type="button">새벽에게 지시 보내기</button>'
      + '        <button class="cr-ghost" id="crCopy" type="button">지시서 복사</button>'
      + '        <span class="cr-hint" id="crHint">보낸 지시와 결과는 아래에 순서대로 쌓입니다.</span></div></div>'
      + '    <div class="cr-card cr-grow"><h3>💬 지시·응답 <small id="crLogNote"></small></h3><div class="cr-log" id="crLog"></div></div>'
      + '  </div>'
      + '  <div class="cr-col">'
      + '    <div class="cr-card"><h3>📊 실행 현황 <small id="crWhen">—</small></h3><div class="cr-kpis" id="crKpis"></div>'
      + '      <div id="crTracks" style="margin-top:10px"></div></div>'
      + '    <div class="cr-card"><h3>👥 주체별 실적 <small>이전 누적 + 오늘부터</small></h3><div id="crActors"></div></div>'
      + '    <div class="cr-card"><h3>💵 8대 수익 사냥꾼 데스크 <small id="crDeskWhen"></small></h3><div id="crDesk"></div></div>'
      + '    <div class="cr-card"><h3>🔗 분야 연쇄 <small id="crGapNote"></small></h3><div id="crSectors"></div></div>'
      + '  </div>'
      + '</div>'
      + '<div class="cr-foot">자동화는 문안·순서·한도 계산까지. 로그인·게시 버튼은 사람이 누릅니다. 개인정보·실명·피클 홍보 0건.</div>';
    document.body.appendChild(box);

    var chips = box.querySelector("#crChips");
    CHIPS.forEach(function (c) {
      var b = el("button", "cr-chip", esc(c.t)); b.type = "button";
      b.addEventListener("click", function () { var i = box.querySelector("#crInput"); i.value = c.m; i.focus(); saveDraft(); });
      chips.appendChild(b);
    });
    box.querySelector("#crClose").addEventListener("click", close);
    box.querySelector("#crSend").addEventListener("click", send);
    box.querySelector("#crCopy").addEventListener("click", copyInstruction);
    var inp = box.querySelector("#crInput");
    inp.value = readLS(LS_DRAFT, "") || "";
    inp.addEventListener("input", saveDraft);
    inp.addEventListener("keydown", function (e) {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") { e.preventDefault(); send(); }
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") close(); });
  }

  function saveDraft() {
    var i = document.getElementById("crInput");
    if (i) writeLS(LS_DRAFT, i.value);
  }

  function logList() { var v = readLS(LS_LOG, []); return Array.isArray(v) ? v : []; }
  function pushLog(text, status) {
    var L = logList();
    L.unshift({ at: new Date().toISOString(), text: text, status: status || "" });
    writeLS(LS_LOG, L.slice(0, 40));
    renderLog();
  }
  function renderLog() {
    var box = document.getElementById("crLog"); if (!box) return;
    var L = logList();
    if (!L.length) { box.innerHTML = '<div class="cr-empty">아직 보낸 지시가 없습니다. 위 입력창에 지시를 쓰고 <b>새벽에게 지시 보내기</b>를 누르면 여기에 쌓입니다.</div>'; return; }
    box.innerHTML = L.map(function (x) {
      var t = "";
      try { t = new Date(x.at).toLocaleTimeString("ko-KR", { hour12: false, hour: "2-digit", minute: "2-digit" }); } catch (e) {}
      return '<div class="cr-msg me">' + esc(String(x.text).slice(0, 600)) +
        '<span class="st">' + esc(t) + " · " + esc(x.status || "") + "</span></div>";
    }).join("");
  }

  function send() {
    var i = document.getElementById("crInput");
    var text = (i && i.value || "").trim();
    if (!text) { hint("지시할 내용을 먼저 적어 주세요."); return; }
    var status;
    if (window.NH_CHAT && typeof window.NH_CHAT.send === "function") {
      try { window.NH_CHAT.send(text); status = "전송됨 — AI 대화에서 답이 이어집니다"; }
      catch (e) { status = "보관됨 — AI 대화가 닫혀 있어 이 기기에 저장"; }
    } else {
      status = "보관됨 — 이 화면의 대화 엔진을 못 찾았습니다(새로고침 뒤 다시)";
    }
    pushLog(text, status);
    hint(status);
    /* 대화가 열리면 지시가 그대로 들어가므로 입력창은 비우고 초안도 지운다 */
    if (status.indexOf("전송됨") === 0) { i.value = ""; saveDraft(); }
  }

  function copyInstruction() {
    var i = document.getElementById("crInput");
    var text = (i && i.value || "").trim();
    if (!text) { hint("복사할 지시가 없습니다."); return; }
    var done = function () { hint("지시서를 복사했습니다 — 메일에 붙여 넣어도 됩니다."); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, fallback);
    else fallback();
    function fallback() {
      try { i.select(); document.execCommand("copy"); done(); } catch (e) { hint("복사가 막혔습니다 — 직접 선택해 주세요."); }
    }
  }
  function hint(msg) { var h = document.getElementById("crHint"); if (h) h.textContent = msg; }

  function row(html) { return html; }
  function render(rs, chain, divi, perf, guard, desk) {
    var box = document.getElementById("crRoom") || document.getElementById("cmdRoom");
    var state = document.getElementById("crState");
    var ok = !!rs;
    if (state) { state.textContent = ok ? "실시간 연결" : "데이터 대기"; state.style.opacity = ok ? "1" : ".7"; }

    var today = (rs && rs.today) || {};
    var ov = (rs && rs.overall) || {};
    var kp = document.getElementById("crKpis");
    if (kp) {
      kp.innerHTML = ''
        + kpi("회차 진행", (ov.percent != null ? ov.percent + "%" : "—"), (ov.state || "—"))
        + kpi("이번 회차 생산", num(ov.done), "목표 " + num(ov.target))
        + kpi("오늘 라이브", num(today.direct_live), "배포 페이지")
        + kpi("오늘 완료", num(today.done), "게시·제출 " + num(today.done_exec))
        + kpi("대기열", num(today.queued), "로그인 필요 " + num(today.blocked_login));
    }
    var when = document.getElementById("crWhen");
    if (when) when.textContent = rs && rs.generated_at ? "갱신 " + String(rs.generated_at).slice(5, 16).replace("T", " ") : "—";
    var tr = document.getElementById("crTracks");
    if (tr) {
      var tracks = (rs && rs.tracks) || [];
      tr.innerHTML = tracks.slice(0, 10).map(function (t) {
        return '<div class="cr-row"><span class="t">' + esc(t.name || t.key) + "</span>" +
          '<span class="cr-who">' + esc(whoName(t.actor || "")) + "</span>" +
          '<span style="min-width:44px;text-align:right">' + esc(String(t.percent != null ? t.percent + "%" : "—")) + "</span></div>";
      }).join("") || '<div class="cr-empty">트랙 기록을 아직 못 읽었습니다.</div>';
    }

    /* 주체별 실적 — performance.json (이전/오늘) */
    var ac = document.getElementById("crActors");
    if (ac) {
      var actors = (perf && perf.actors) || [];
      var sb = (perf && perf.since_block) || {};
      ac.innerHTML = (actors.length
        ? '<div class="cr-row" style="font-size:11.5px;color:#93A4BD"><span class="t">주체</span><span style="min-width:58px;text-align:right">이전</span><span style="min-width:58px;text-align:right">오늘부터</span><span style="min-width:58px;text-align:right">누적</span></div>' +
          actors.map(function (a) {
            return '<div class="cr-row"><span class="t">' + esc(a.emoji + " " + a.name) + "</span>" +
              '<span style="min-width:58px;text-align:right">' + num(a.baseline) + "</span>" +
              '<span style="min-width:58px;text-align:right">' + num(a.since) + "</span>" +
              '<span style="min-width:58px;text-align:right"><b>' + num(a.total) + "</b></span></div>" +
              '<div style="font-size:11.5px;color:#7E8DA4;margin:-2px 0 6px">' +
              esc(Object.keys(a.total_metrics || {}).filter(function (k) { return a.total_metrics[k]; })
                .map(function (k) { return k + " " + a.total_metrics[k]; }).join(" · ") || "기록 없음") + "</div>";
          }).join("")
        : '<div class="cr-empty">실적 원장(data/performance.json)을 아직 못 읽었습니다. 무인 회차가 한 번 돌면 채워집니다.</div>');
      if (sb && sb.label && actors.length) {
        ac.insertAdjacentHTML("afterbegin", '<div style="font-size:11.5px;color:#93A4BD;margin-bottom:6px">기준선 ' +
          esc(String((perf.baseline || {}).frozen_at || "").slice(0, 16).replace("T", " ")) + " · " + esc(sb.label) + "</div>");
      }
    }

    /* 분야 연쇄 — 담당 주체까지 */
    var sc = document.getElementById("crSectors");
    if (sc) {
      var sectors = (chain && chain.sectors) || [];
      sc.innerHTML = sectors.map(function (s) {
        return '<div class="cr-row"><span class="t">' + esc(s.order + ". " + s.name) + "</span>" +
          '<span class="cr-who">' + esc(s.owner || "") + "</span>" +
          '<span style="min-width:52px;text-align:right">' + esc(String(s.count != null ? s.count + "건" : "—")) + "</span>" +
          '<span style="min-width:44px;text-align:right;color:' + (s.state === "완료" ? "#7FE0A8" : "#E7C66A") + '">' + esc(s.state) + "</span></div>";
      }).join("") || '<div class="cr-empty">연쇄 기록을 아직 못 읽었습니다.</div>';
    }
    /* 💵 8대 수익 사냥꾼 데스크 — 역할 8 + 달러 채널 7곳 (data/revenue-desk.json) */
    var dk = document.getElementById("crDesk");
    var dkw = document.getElementById("crDeskWhen");
    if (dk) {
      if (!desk) {
        dk.innerHTML = '<div class="cr-empty">데스크 파일(data/revenue-desk.json)을 아직 못 읽었습니다. 무인 회차가 한 번 돌면 채워집니다.</div>';
      } else {
        var dt = desk.totals || {}, dh = desk.head || {};
        dk.innerHTML = '<div class="cr-kpis" style="margin-bottom:8px">' +
          kpi("확정 액션", num(dt.confirmed), "등록·제출 가능") +
          kpi("사람 손 필요", num(dt.waiting_human), "지갑·계정") +
          kpi("달러 채널", num(dt.venues), "이번 회차 " + num(dt.cards_this_run)) +
          kpi("열린 공모전", num(dt.contests_open), "$5,000+ " + num(dt.whales)) + '</div>' +
          (desk.roles || []).map(function (r) {
            return '<div class="cr-row"><span class="t">' + esc(r.emoji + " " + r.name) + "</span>" +
              '<span style="font-size:11.5px;color:#93A4BD;text-align:right">' + esc(r.now) + '</span></div>';
          }).join('') +
          ((dh.confirmed || []).length
            ? '<div style="margin-top:8px;font-size:11.5px;color:#7FE0A8">' + (dh.confirmed || []).slice(0, 3).map(function (a) {
                return "✅ " + esc(a.action) + " — " + esc(a.who);
              }).join("<br>") + '</div>' : '') +
          ((dh.waiting_human || []).length
            ? '<div style="margin-top:6px;font-size:11.5px;color:#E7C66A">' + (dh.waiting_human || []).slice(0, 2).map(function (a) {
                return "⏳ " + esc(a.action) + " — 막힘: " + esc(a.blocked_by);
              }).join("<br>") + '</div>' : '');
      }
      if (dkw) dkw.textContent = desk ? ("갱신 " + String(desk.updated_at || "").slice(5, 16).replace("T", " ") + " · 회차 " + (desk.slot == null ? "—" : desk.slot)) : "—";
    }

    var gap = document.getElementById("crGapNote");
    if (gap) {
      var g = (chain && chain.gaps) || [];
      gap.textContent = g.length ? "끊긴 곳 " + g.length + " · 다음 " + (((chain || {}).next || {}).key || "—") : "끊긴 곳 없음";
    }
  }
  function kpi(label, value, sub) {
    return '<div class="cr-kpi"><em>' + esc(label) + "</em><strong>" + esc(value) + "</strong>" +
      '<span style="font-size:11px;color:#7E8DA4">' + esc(sub) + "</span></div>";
  }

  /* 기록에는 nighthawk 안의 이름(나이트=무인 회차, 캡틴=내부 AI)이 적혀 있다 —
     화면에는 사람이 아는 이름(새벽·믿음)으로 바꿔 보여 준다. */
  function whoName(v) {
    var s = String(v || "").trim();
    if (s === "나이트" || s === "night") return "🦅 새벽";
    if (s === "캡틴" || s === "captain") return "🤖 믿음";
    if (s === "새벽" || s === "dawn") return "🦅 새벽";
    if (s === "믿음" || s === "faith") return "🤖 믿음";
    return s || "—";
  }

  function load() {
    return Promise.all([
      fetchJson("runs-status.json"), fetchJson("sector-chain.json"),
      fetchJson("division-of-labor.json"), fetchJson("performance.json"), fetchJson("platform-guard.json"),
      fetchJson("revenue-desk.json")
    ]).then(function (r) {
      render(r[0], r[1], r[2], r[3], r[4], r[5]);
      return r;
    });
  }

  function open() {
    ensure();
    var n = document.getElementById("cmdRoom");
    n.classList.add("on");
    document.body.style.overflow = "hidden";
    renderLog();
    load();
    if (window.NH_CMDROOM) window.NH_CMDROOM.isOpen = true;
    var i = document.getElementById("crInput");
    if (i && window.matchMedia && window.matchMedia("(min-width: 901px)").matches) i.focus();
  }
  function close() {
    var n = document.getElementById("cmdRoom");
    if (n) n.classList.remove("on");
    document.body.style.overflow = "";
    if (window.NH_CMDROOM) window.NH_CMDROOM.isOpen = false;
    saveDraft();
  }

  window.NH_CMDROOM = { open: open, close: close, load: load };

  /* 진입점 — 상단 버튼. 없으면 조용히 넘긴다(다른 화면에서도 이 파일을 써도 되게) */
  function bind() {
    var b = document.getElementById("cmdRoomBtn");
    if (b) b.addEventListener("click", open);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bind);
  else bind();
})();
