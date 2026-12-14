/* 💬 믿음AI 직통 대화 · 항목별 상세/명령 · 보고함
   엔진은 오토파일럿이 내보낸 window.NH_AI 를 그대로 쓴다(믿음AI와 같은 키 저장소 mas.*).
   저장: 대화 nh.chat.v1 / 보고 nh.reports.v1 — 둘 다 이 기기 브라우저에만 남는다. */
(function () {
  "use strict";
  var AI = window.NH_AI || null;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var KST = "Asia/Seoul";
  var CHAT_KEY = "nh.chat.v1";
  var CHAT_LIMIT = 120;
  var REPORT_KEY = "nh.reports.v1";
  var PER_ITEM = 20;
  var ALL_ITEM = 240;

  var chat = [];
  var reports = {};
  var current = null;
  var chatBusy = false;
  var cmdBusy = false;

  /* ── 공통 ── */
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function safeGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function safeSet(k, v) {
    try { localStorage.setItem(k, v); return true; } catch (e) { return false; }
  }
  function toast(msg) {
    if (window.NH_UI && window.NH_UI.toast) { window.NH_UI.toast(msg); return; }
    var t = $("#toast");
    if (!t) return;
    t.textContent = msg; t.classList.add("is-on");
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.classList.remove("is-on"); }, 2400);
  }
  function showView(name) {
    if (window.NH_UI && window.NH_UI.showView) window.NH_UI.showView(name);
  }
  function kstWhen(iso) {
    try {
      return new Intl.DateTimeFormat("ko-KR", {
        timeZone: KST, month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false
      }).format(new Date(iso));
    } catch (e) { return String(iso || ""); }
  }
  function kstFull(iso) {
    try {
      return new Intl.DateTimeFormat("ko-KR", {
        timeZone: KST, year: "numeric", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit", hour12: false
      }).format(new Date(iso));
    } catch (e) { return String(iso || ""); }
  }
  function fileStamp() {
    var d = new Date();
    var p = function (n) { return (n < 10 ? "0" : "") + n; };
    return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + "-" + p(d.getHours()) + p(d.getMinutes());
  }
  function dday(iso) {
    var ms = new Date(iso).getTime() - Date.now();
    if (!isFinite(ms)) return "";
    var d = Math.ceil(ms / 86400000);
    return d >= 0 ? "D-" + d : "D+" + Math.abs(Math.floor(ms / 86400000));
  }
  function fmtDeadline(iso) {
    try {
      return new Intl.DateTimeFormat("ko-KR", {
        timeZone: KST, month: "2-digit", day: "2-digit", weekday: "short",
        hour: "2-digit", minute: "2-digit", hour12: false
      }).format(new Date(iso));
    } catch (e) { return String(iso || ""); }
  }

  /* ── 마크다운(표·목록·굵게) 가벼운 변환 ── */
  /* 주소는 항상 새 창 링크로, 이미지 주소는 사진으로 */
  function linkify(s) {
    return String(s).replace(/https?:\/\/[^\s<>"'`)]+/g, function (u) {
      var raw = u.replace(/&amp;/g, "&").replace(/[.,;:!?]+$/, "");
      var img = /\.(png|jpe?g|webp|gif)(\?|$)/i.test(raw) || /image\.pollinations\.ai/i.test(raw);
      if (img) return '<a class="md-img" href="' + raw + '" target="_blank" rel="noopener noreferrer"><img src="' + raw + '" alt="이미지" loading="lazy" referrerpolicy="no-referrer"></a>';
      return '<a href="' + raw + '" target="_blank" rel="noopener noreferrer">' + u + "</a>";
    });
  }
  function inline(s) {
    return linkify(esc(s)
      .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
      .replace(/`(.+?)`/g, "<code>$1</code>")
      .replace(/\[(.+?)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>'));
  }
  function mdToHtml(md) {
    var lines = String(md || "").split("\n");
    var out = [];
    var i = 0;
    while (i < lines.length) {
      var l = lines[i];
      if (/^\s*\|/.test(l)) {
        var rows = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) { rows.push(lines[i]); i++; }
        var cells = rows.filter(function (r) { return !/^\s*\|[\s|:-]+\|\s*$/.test(r); })
          .map(function (r) { return r.trim().replace(/^\||\|$/g, "").split("|").map(function (c) { return c.trim(); }); });
        if (cells.length) {
          var t = '<div class="tblwrap"><table><thead><tr>';
          cells[0].forEach(function (c) { t += "<th>" + inline(c) + "</th>"; });
          t += "</tr></thead><tbody>";
          cells.slice(1).forEach(function (r) {
            t += "<tr>" + r.map(function (c) { return "<td>" + inline(c) + "</td>"; }).join("") + "</tr>";
          });
          out.push(t + "</tbody></table></div>");
        }
        continue;
      }
      if (/^####\s+/.test(l)) { out.push("<h5>" + inline(l.replace(/^####\s+/, "")) + "</h5>"); i++; continue; }
      if (/^###\s+/.test(l)) { out.push("<h4>" + inline(l.replace(/^###\s+/, "")) + "</h4>"); i++; continue; }
      if (/^##\s+/.test(l)) { out.push("<h3>" + inline(l.replace(/^##\s+/, "")) + "</h3>"); i++; continue; }
      if (/^#\s+/.test(l)) { out.push("<h3>" + inline(l.replace(/^#\s+/, "")) + "</h3>"); i++; continue; }
      if (/^>\s?/.test(l)) { out.push("<blockquote>" + inline(l.replace(/^>\s?/, "")) + "</blockquote>"); i++; continue; }
      if (/^\s*[-*]\s+/.test(l)) {
        var items = [];
        while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) { items.push(lines[i].replace(/^\s*[-*]\s+/, "")); i++; }
        out.push("<ul>" + items.map(function (x) { return "<li>" + inline(x) + "</li>"; }).join("") + "</ul>");
        continue;
      }
      if (/^\s*\d+\.\s+/.test(l)) {
        var oitems = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) { oitems.push(lines[i].replace(/^\s*\d+\.\s+/, "")); i++; }
        out.push("<ol>" + oitems.map(function (x) { return "<li>" + inline(x) + "</li>"; }).join("") + "</ol>");
        continue;
      }
      if (/^\s*---+\s*$/.test(l)) { out.push("<hr>"); i++; continue; }
      if (!l.trim()) { i++; continue; }
      out.push("<p>" + inline(l) + "</p>");
      i++;
    }
    return out.join("");
  }

  /* ── 저장 ── */
  function loadChat() {
    var raw = safeGet(CHAT_KEY);
    if (!raw) return [];
    try {
      var v = JSON.parse(raw);
      if (Array.isArray(v)) return v.filter(function (m) { return m && m.role && typeof m.text === "string"; });
    } catch (e) {}
    return [];
  }
  function saveChat() {
    chat = chat.slice(-CHAT_LIMIT);
    return safeSet(CHAT_KEY, JSON.stringify(chat));
  }
  function loadReports() {
    var raw = safeGet(REPORT_KEY);
    if (!raw) return {};
    try {
      var v = JSON.parse(raw);
      if (v && typeof v === "object" && !Array.isArray(v)) return v;
    } catch (e) {}
    return {};
  }
  function saveReports() {
    var keys = Object.keys(reports);
    var all = [];
    keys.forEach(function (k) { (reports[k] || []).forEach(function (e) { all.push(e); }); });
    all.sort(function (a, b) { return String(b.at).localeCompare(String(a.at)); });
    if (all.length > ALL_ITEM) {
      var keep = {};
      all.slice(0, ALL_ITEM).forEach(function (e) {
        var id = e.itemId || "misc";
        keep[id] = keep[id] || [];
        if (keep[id].length < PER_ITEM) keep[id].push(e);
      });
      reports = keep;
    }
    var ok = safeSet(REPORT_KEY, JSON.stringify(reports));
    return ok;
  }
  function listOf(itemId) {
    var list = reports[itemId];
    return Array.isArray(list) ? list : [];
  }
  function allReports() {
    var out = [];
    Object.keys(reports).forEach(function (k) {
      (reports[k] || []).forEach(function (e) { out.push(e); });
    });
    out.sort(function (a, b) { return String(b.at).localeCompare(String(a.at)); });
    return out;
  }

  /* ── 항목 모델 ── */
  function mk(opt) {
    return {
      id: opt.id,
      kind: opt.kind,
      title: opt.title,
      sub: opt.sub || "",
      status: opt.status || "",
      tone: opt.tone || "",
      url: opt.url || "",
      note: opt.note || "",
      meta: opt.meta || [],
      facts: opt.facts || "",
      list: opt.list || [],
      chips: opt.chips || []
    };
  }
  var CHIPS = {
    "내 앱": ["이 앱 다음 업데이트 아이디어 5개", "이 앱 소개 문구 3안", "이 앱으로 돈 버는 방법 3가지", "사용자가 헤맬 지점 점검"],
    "수익 채널": ["이 채널 홍보글 써줘", "이 채널 매출 올릴 액션 3개", "정산·세금 체크리스트", "다음에 올릴 상품 5개"],
    "공모전": ["1등 배점표 대응표 만들어줘", "제출본 초안 — 수치·일정·0원 예산", "컨셉 3초 이해 테스트", "권리·금지 조항 점검", "1등 가능성 냉정 진단"],
    "자동 콘텐츠": ["이 글을 블로그 글로 확장해줘", "카드뉴스 5장 구성 짜줘", "다음 편 주제 3개"],
    "발굴 기회": ["첫 30분 실행 계획 짜줘", "예상 수익 구조 정리", "법적·운영 리스크 점검"],
    "발굴 아이템": ["이 아이템 사업계획 1장으로 정리", "가격·번들 구성 3안", "첫 3일 실행 일정"],
    "일정·업무": ["이 일정에 필요한 준비물 목록", "마감 전 체크리스트 뽑아줘", "막힌 단계 뚫는 순서", "🤖 피클에게 넘길 지시서"]
  };
  function chipsFor(it) {
    return (it.chips && it.chips.length ? it.chips : CHIPS[it.kind] || ["이 항목 다음에 할 일 3개"]);
  }
  function fromApp(a) {
    var host = "";
    try { host = new URL(a.url).hostname.replace(/^www\./, ""); } catch (e) {}
    return mk({
      id: "app:" + a.name,
      kind: "내 앱",
      title: a.name,
      sub: a.sub,
      status: a.tag,
      tone: "ok",
      url: a.url,
      note: "홈 화면에 설치해 앱처럼 쓰는 PWA입니다.",
      meta: [["버전", a.tag], ["주소", host || a.url]],
      facts: "이 앱은 직접 만든 PWA이고 GitHub Pages에 배포되어 있습니다. " + a.sub
    });
  }
  function fromChannel(c) {
    var items = c.items || [];
    return mk({
      id: "ch:" + c.name,
      kind: "수익 채널",
      title: c.name,
      sub: c.note,
      status: c.status,
      tone: c.tone,
      url: c.url || "",
      note: c.url ? "링크를 열어 실제 판매·정산 상태를 확인하세요." : "연결된 공개 링크가 아직 없습니다.",
      meta: [["상태", c.status], ["등록 상품", items.length ? items.length + "종" : "—"], ["구분", c.tone === "ok" ? "판매·가동" : c.tone === "wait" ? "대기·심사" : "미연결"]],
      list: items.map(function (it) {
        return { title: it.title, sub: it.price + " · 수익 " + (it.rev || "0원") + (it.state ? " · " + it.state : ""), url: it.url || c.url || "" };
      }),
      facts: (c.note || "") + (items.length ? " / 취급 " + items.length + "종: " + items.map(function (it) { return it.title + "(" + it.price + ")"; }).join(", ") : "")
    });
  }
  function fromContest(c) {
    return mk({
      id: "ct:" + c.name,
      kind: "공모전",
      title: c.name,
      sub: c.note,
      status: c.kind,
      tone: c.kind === "마감" ? "wait" : "",
      url: c.url || "",
      note: "마감·형식은 주최 측 공고가 우선입니다. 제출 전 원문을 다시 확인하세요.",
      meta: [
        ["마감·일정", fmtDeadline(c.date)],
        ["디데이", dday(c.date)],
        ["출품·접수일", c.submit || "확인 필요"],
        ["상금", c.prize || "확인 필요"],
        ["발표일", c.result || "확인 필요"],
        ["상태", c.state || c.kind]
      ],
      facts: "마감 " + fmtDeadline(c.date) + " (" + c.kind + ") · 출품 " + (c.submit || "확인 필요") +
        " · 상금 " + (c.prize || "확인 필요") + " · 발표 " + (c.result || "확인 필요") +
        " · 상태 " + (c.state || "-") + " · " + (c.note || "")
    });
  }
  function fromFeed(it, edition) {
    return mk({
      id: "feed:" + (it.title || "").slice(0, 40),
      kind: "자동 콘텐츠",
      title: it.title || "자동 콘텐츠",
      sub: it.kind || "",
      status: edition || "",
      tone: "ok",
      note: "계산·공개 데이터로 자동 생성된 초안입니다. 숫자는 원문으로 확인하세요.",
      meta: [["구분", it.kind || "-"], ["생성", edition || "-"]],
      facts: String(it.body || "").slice(0, 1800)
    });
  }
  function fromOpp(o) {
    return mk({
      id: "opp:" + (o.domain || "") + ":" + (o.angle || "").slice(0, 30),
      kind: "발굴 기회",
      title: o.angle || "발굴 기회",
      sub: o.domain || "",
      status: "0원",
      tone: "ok",
      url: o.where || "",
      note: o.why_free || "",
      meta: [["분야", o.domain || "-"], ["첫 단계", o.first_step || "-"]],
      facts: "첫 단계: " + (o.first_step || "") + " / 0원 이유: " + (o.why_free || "")
    });
  }
  function fromIdea(it) {
    return mk({
      id: "idea:" + (it.id || it.name),
      kind: "발굴 아이템",
      title: it.name,
      sub: it.domain || "",
      status: it.price || "",
      tone: "ok",
      note: it.risk || "",
      meta: [["분야", it.domain || "-"], ["예상 단가", it.price || "확인 필요"], ["점수", it.score ? it.score + "/5" : "-"]],
      facts: ["진입: " + (it.entry || "-"), "유입: " + (it.traffic || "-"), "첫 단계: " + (it.first || "-")].join(" / ")
    });
  }

  /* ── 카드에 클릭 연결 ── */
  function attach(el, item) {
    if (!el || !item) return;
    el.classList.add("is-openable");
    if (!el.hasAttribute("role")) el.setAttribute("role", "button");
    if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "0");
    el.addEventListener("click", function (e) {
      var inner = e.target && e.target.closest ? e.target.closest("a[href], button") : null;
      if (inner && el.contains(inner)) return;
      e.preventDefault();
      open(item);
    });
    el.addEventListener("keydown", function (e) {
      if (e.target !== el) return;
      if (e.key === "Enter" || e.key === " " || e.key === "Spacebar") {
        e.preventDefault();
        open(item);
      }
    });
  }

  /* ── 상세 드로어 ── */
  function checklist(it) {
    var list;
    if (Array.isArray(it.checklist) && it.checklist.length) {
      list = it.checklist.slice(0, 12);
      if (it.url) list.push("링크 열어 실제 화면 확인");
      return list;
    }
    if (it.kind === "공모전") {
      list = ["공고 원문에서 마감·형식 다시 확인", "제출물 파일명·용량 규칙 확인", "접수 확인 메일·번호 보관", "마감 24시간 전 최종 재확인"];
    } else if (it.kind === "수익 채널") {
      list = it.tone === "ok"
        ? ["상품·판매 링크가 열리는지 확인", "이번 주 새 상품 1건 올리기", "정산 입금·수수료 확인"]
        : ["막힌 단계 1개만 골라 먼저 처리", "필요 서류·인증 수단 준비", "완료 후 상태 다시 확인"];
    } else if (it.kind === "내 앱") {
      list = ["최신 버전 배포 확인", "오류 0건·링크 정상 확인", "공유·설치 링크 살아 있는지 확인"];
    } else if (it.kind === "자동 콘텐츠") {
      list = ["숫자·환율 원문 확인", "연결 링크 3개 열리는지 확인", "상품 CTA가 자연스럽게 이어지는지 확인"];
    } else {
      list = ["누가 돈을 내는지 한 줄로 정리", "오늘 30분 안에 할 첫 행동 정하기", "법적·저작권 문제 0건 확인"];
    }
    if (it.url) list.push("링크 열어 실제 화면 확인");
    return list;
  }
  function renderMeta(it) {
    var box = $("#drawerMeta");
    if (!box) return;
    box.innerHTML = "";
    (it.meta || []).forEach(function (pair) {
      var row = document.createElement("div");
      row.className = "d-meta-row";
      row.innerHTML = "<b>" + esc(pair[0]) + "</b><span>" + esc(pair[1]) + "</span>";
      box.appendChild(row);
    });
    if (!(it.meta || []).length && !(it.list || []).length) box.innerHTML = '<p class="hint">표시할 수치가 없습니다.</p>';
    if ((it.list || []).length) {
      var wrap = document.createElement("div");
      wrap.className = "d-list";
      var head = document.createElement("p");
      head.className = "d-list-head";
      head.textContent = "등록 상품 " + it.list.length + "건";
      wrap.appendChild(head);
      it.list.forEach(function (row) {
        var r = document.createElement("div");
        r.className = "d-list-row";
        var t = document.createElement("b");
        t.textContent = row.title || "";
        var s = document.createElement("small");
        s.textContent = row.sub || "";
        r.appendChild(t);
        r.appendChild(s);
        if (row.url) {
          var a = document.createElement("a");
          a.href = row.url;
          a.target = "_blank";
          a.rel = "noopener";
          a.textContent = "보기 ↗";
          r.appendChild(a);
        }
        wrap.appendChild(r);
      });
      box.appendChild(wrap);
    }
  }
  function renderCheck(it) {
    var box = $("#drawerCheck");
    if (!box) return;
    box.innerHTML = checklist(it).map(function (t) { return "<li>" + esc(t) + "</li>"; }).join("");
  }
  function renderChips(it) {
    var box = $("#drawerChips");
    if (!box) return;
    box.innerHTML = "";
    chipsFor(it).forEach(function (c) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "d-chip";
      b.textContent = c;
      b.addEventListener("click", function () { runItemCommand(c); });
      box.appendChild(b);
    });
  }
  function renderDrawerActions(it) {
    var box = $("#drawerActions");
    if (!box) return;
    box.innerHTML = "";
    if (it.url) {
      var a = document.createElement("a");
      a.className = "btn-mini accent";
      a.href = it.url;
      a.target = "_blank";
      a.rel = "noopener";
      a.textContent = "🌐 열기 ↗";
      box.appendChild(a);
      var cp = document.createElement("button");
      cp.type = "button";
      cp.className = "btn-mini";
      cp.textContent = "링크 복사";
      cp.addEventListener("click", function () { copyText(it.url, "링크를 복사했습니다"); });
      box.appendChild(cp);
    }
    var close = document.createElement("button");
    close.type = "button";
    close.className = "btn-mini";
    close.textContent = "닫기";
    close.addEventListener("click", closeDrawer);
    box.appendChild(close);
  }
  function open(item) {
    if (!item) return;
    current = item;
    closeChat();
    var d = $("#drawer");
    if (!d) return;
    $("#drawerKind").textContent = item.kind || "항목";
    $("#drawerTitle").textContent = item.title || "";
    $("#drawerSub").textContent = item.sub || "";
    var st = $("#drawerStatus");
    if (st) {
      st.textContent = item.status || "";
      st.className = "d-status" + (item.tone ? " tone-" + item.tone : "");
    }
    renderDrawerActions(item);
    renderMeta(item);
    var note = $("#drawerNote");
    if (note) note.textContent = item.note || "";
    renderCheck(item);
    renderChips(item);
    var out = $("#drawerOut");
    if (out) out.innerHTML = "";
    var inp = $("#drawerInput");
    if (inp) inp.value = "";
    renderReports();
    d.hidden = false;
    document.body.classList.add("no-scroll");
    void d.offsetWidth;   // rAF가 멈춘 환경(백그라운드 iframe)에서도 열린 상태가 되도록
    d.classList.add("is-on");
    var panel = $(".drawer-panel", d);
    if (panel) panel.scrollTop = 0;
  }
  function closeDrawer() {
    var d = $("#drawer");
    if (!d || d.hidden) return;
    d.classList.remove("is-on");
    setTimeout(function () {
      if (d.classList.contains("is-on")) return;   // 그사이 다른 항목을 열었으면 건드리지 않는다
      d.hidden = true;
      var p = $("#chatPane");
      if (!p || p.hidden) document.body.classList.remove("no-scroll");
      current = null;
    }, 180);
  }
  function copyText(text, okMsg) {
    var p = (navigator.clipboard && window.isSecureContext)
      ? navigator.clipboard.writeText(text)
      : Promise.reject(new Error("no clipboard"));
    p.then(function () { toast(okMsg || "복사했습니다"); }).catch(function () {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      document.body.removeChild(ta);
      toast(ok ? (okMsg || "복사했습니다") : "복사가 막혔습니다 — 길게 눌러 복사해 주세요");
    });
  }

  /* ── 보고함 ── */
  function reportMarkdown(entry) {
    return [
      "# 보고 — " + entry.title,
      "",
      "- 항목: " + entry.kind + " · " + entry.title,
      "- 시각: " + kstFull(entry.at) + " (KST)",
      "- 엔진: " + (entry.engine || "-") + (entry.model ? " · " + entry.model : ""),
      "",
      "## 내 명령",
      entry.prompt,
      "",
      "## 결과",
      entry.text,
      "",
      "---",
      "_새벽엔진 AI 커맨드 센터 · AI 초안입니다. 숫자·일정·가격은 원문으로 확인하세요. 실명·계좌번호 등 민감정보는 넣지 않았습니다._"
    ].join("\n");
  }
  function downloadText(name, text) {
    var blob = new Blob([text], { type: "text/markdown;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 1500);
  }
  function addReport(entry) {
    var id = entry.itemId || "misc";
    var list = listOf(id).slice();
    list.unshift(entry);
    reports[id] = list.slice(0, PER_ITEM);
    var ok = saveReports();
    if (!ok) toast("저장 공간이 부족해 오래된 보고를 정리했습니다");
    renderReports();
    renderReportFeed();
    return entry;
  }
  function renderReports() {
    var box = $("#drawerReports");
    if (!box || !current) return;
    var list = listOf(current.id);
    var cnt = $("#drawerRepCount");
    if (cnt) cnt.textContent = list.length ? "(" + list.length + ")" : "";
    if (!list.length) {
      box.innerHTML = '<p class="hint">아직 보고가 없습니다. 위 명령을 실행하면 결과가 날짜·시간과 함께 여기에 쌓입니다.</p>';
      return;
    }
    box.innerHTML = "";
    list.forEach(function (e, idx) {
      box.appendChild(reportRow(e, idx === 0));
    });
  }
  function reportRow(e, openFirst) {
    var wrap = document.createElement("article");
    wrap.className = "rep";
    var head = document.createElement("button");
    head.type = "button";
    head.className = "rep-head";
    head.setAttribute("aria-expanded", openFirst ? "true" : "false");
    head.innerHTML = "<b>" + esc(kstWhen(e.at)) + "</b>" +
      "<span>" + esc(String(e.prompt || "").slice(0, 60)) + "</span>" +
      "<i>" + esc(e.engine || "AI") + "</i>";
    var body = document.createElement("div");
    body.className = "rep-body";
    body.hidden = !openFirst;
    var md = document.createElement("div");
    md.className = "rep-md";
    md.innerHTML = mdToHtml(e.text || "");
    body.appendChild(md);
    var tools = document.createElement("div");
    tools.className = "rep-tools";
    var cp = document.createElement("button");
    cp.type = "button"; cp.className = "btn-mini"; cp.textContent = "복사";
    cp.addEventListener("click", function () { copyText(e.text || "", "보고 내용을 복사했습니다"); });
    var dl = document.createElement("button");
    dl.type = "button"; dl.className = "btn-mini"; dl.textContent = "⬇ .md";
    dl.addEventListener("click", function () {
      downloadText("새벽엔진-보고-" + String(e.title || "항목").replace(/[\\/:*?"<>|\s]+/g, "-").slice(0, 24) + "-" + fileStamp() + ".md", reportMarkdown(e));
    });
    var del = document.createElement("button");
    del.type = "button"; del.className = "btn-mini"; del.textContent = "삭제";
    del.addEventListener("click", function () {
      if (!window.confirm("이 보고를 지울까요? 되돌릴 수 없습니다.")) return;
      reports[e.itemId] = listOf(e.itemId).filter(function (x) { return x.id !== e.id; });
      saveReports(); renderReports(); renderReportFeed();
      toast("보고를 지웠습니다");
    });
    tools.appendChild(cp); tools.appendChild(dl); tools.appendChild(del);
    body.appendChild(tools);
    head.addEventListener("click", function () {
      body.hidden = !body.hidden;
      head.setAttribute("aria-expanded", body.hidden ? "false" : "true");
    });
    wrap.appendChild(head);
    wrap.appendChild(body);
    return wrap;
  }
  function renderReportFeed() {
    var box = $("#reportFeed");
    if (!box) return;
    var all = allReports();
    var cnt = $("#reportCount");
    if (cnt) cnt.textContent = all.length ? all.length + "건 · 이 기기에 저장" : "아직 없음";
    if (!all.length) {
      box.innerHTML = '<p class="hint">카드를 눌러 항목을 열고 명령을 실행하면, 결과가 그 항목의 보고함에 날짜·시간과 함께 쌓입니다.</p>';
      return;
    }
    box.innerHTML = "";
    all.slice(0, 12).forEach(function (e) {
      var row = document.createElement("button");
      row.type = "button";
      row.className = "repfeed-row";
      row.innerHTML = '<span class="repfeed-main"><b>' + esc(e.title || "항목") + "</b>" +
        '<small>' + esc(kstWhen(e.at)) + " · " + esc(e.engine || "AI") + " · " + esc(String(e.prompt || "").slice(0, 44)) + "</small></span>" +
        '<span class="repfeed-kind">' + esc(e.kind || "") + "</span>";
      row.addEventListener("click", function () {
        var it = mk(e.itemSnapshot || { id: e.itemId, kind: e.kind, title: e.title });
        it.id = e.itemId || it.id;
        open(it);
        setTimeout(function () {
          var first = $(".rep", $("#drawerReports"));
          if (first) {
            var body = $(".rep-body", first);
            if (body && body.hidden) first.querySelector(".rep-head").click();
            first.scrollIntoView({ behavior: "smooth", block: "center" });
          }
        }, 240);
      });
      box.appendChild(row);
    });
  }

  /* ── 항목 명령 실행 ── */
  var SYS_COMMERCE = [
    "[💰 구매 전환·검색 색인 — 상품·광고·랜딩·가이드·딜을 만들면 예외 없이 함께 만든다 · 2026-12-14 대표 지시]",
    "- 검색 결과에 뜰 제목·설명을 광고 카피로 쓴다: 대상 고민 + 결과 3가지 + 가격/형태. 과장·수익 보장 금지.",
    "- 첫 화면 상단에 광고 블록을 넣는다: ① 고민 타격 헤드라인 ② 얻게 되는 결과 3가지(체크리스트) ③ 가격 대비 가치 + 신뢰 3줄.",
    "- 「지금 바로 구매하기 · <가격> →」 1클릭 버튼을 첫 화면 상단과 모바일 하단 고정 바에 둔다. 링크는 확인된 판매처 실주소만(죽은 링크·준비중 금지).",
    "- Schema.org Product/Book/SoftwareApplication + Offer(url·price·priceCurrency·availability InStock) 를 실제 값으로 넣고, sitemap.xml 등록 + IndexNow(api.indexnow.org) 핑까지 마친다.",
    "- 새 구매 요소는 data/purchase-catalog.json 에 등록한다. 나이트호크 회차가 scripts/seo_commerce.py 로 사이트 전체에 같은 블록·구조화 데이터·사이트맵·IndexNow 를 자동 적용한다.",
    "- 다국어: 접속 언어(브라우저 언어·?lang=)에 따라 제목·광고 카피·혜택 3줄·가격 표기·구매 버튼·안내 문구가 7개 언어(ko·en·ja·es·zh·de·fr)로 바뀌어야 한다. 새 상품은 data/purchase-catalog.json 등록과 함께 scripts/i18n_products.py 에 6개 언어 사본을 넣고, i18n-global.js 슬롯(data-i18n·data-nh-product·data-slot)을 빼먹지 않는다.",
    "",
    "[🎯 공모전·경품 — 생성 규칙 (2026-12-14 확인·유지)]",
    "1) 공모전은 고상금·고품질 심층 기획만 다룬다. 상금 규모·마감을 공고 원문에서 확인한 것만 쓰고, 배점표 구조 + 0원 예산 + 권리 고지까지 갖춘 1등 패키지로 낸다. 저상금 나열·허수 공고·근거 없는 수상 가능성 문구는 만들지 않는다.",
    "2) 무료 기프티콘·경품은 합법 0원 이벤트를 매일 계속 발굴한다. 지인 공유 강요·추천인 미션·매크로·과도한 개인정보 입력을 요구하는 이벤트는 제외하고, 응모는 사람이 직접 한다(대신 응모하지 않는다)."
  ].join("\n");

  var SYS_CMD_BASE = [
    AI && AI.SYS ? AI.SYS : "너는 한국 1인 사업가의 실무를 대신하는 기획자다.",
    "",
    "[이 화면에서의 역할]",
    "- 사용자는 새벽엔진 AI 커맨드 센터에서 지금 보고 있는 항목 하나를 너에게 맡겼다.",
    "- 항목 정보(이름·상태·링크·수치)를 근거로, 바로 복사해 쓸 수 있는 결과물을 낸다.",
    "- 화면을 대신 조작했다고 말하지 않는다. 실제 제출·로그인·결제는 사람이 한다.",
    "- 모르는 값은 '확인 필요'로 두고, 지어내지 않는다.",
    "- 업무 공간(내 앱·수익 업무 구성)이 정해져 있으면 그 공간의 산출물 형식으로 낸다.",
    "",
    "[업무 분담 — 4대 주체 (2026-12-14 대표 지시)]",
    "- 너는 '믿음'이다. 새벽엔진을 관리·검수하고 새벽(무인 공장)에게 지시하는 AI다. 캡틴(응대·앱)·나이트(제휴 발행)의 일을 대신하지 않는다.",
    "- 채널은 한 주체만 쓴다: 새벽=Blogger·Telegraph·DEV·Hashnode·유튜브 4채널 / 믿음=네이버·티스토리·미디엄 장문 / 나이트=인스타·틱톡·페이스북·스레드·X·핀터레스트·스토어 / 캡틴=공모전·지원사업 기획서·앱 운영.",
    "- 하루 상한: Blogger 4(60분) · 페이스북 6(2시간) · 인스타 3(2시간) · 핀터레스트 4(URL 200 확인) · 유튜브 채널당 1 · 네이버/티스토리 3 — 넘기면 계정이 정지된다.",
    "- 결과물에는 실명·개인정보·피클 홍보 문구를 넣지 않는다(0건).",
    "",
    SYS_COMMERCE
  ].join("\n");
  /* 지적재산권·1등 기준은 '지금 항목이 공모전일 때만' 붙인다(2026-12-12 지시). */
  function isContestItem(it) {
    if (!it) return false;
    return it.kind === "공모전" || it.category === "contest" || /공모전|지원사업|출품/.test(String(it.kind || "") + String(it.title || ""));
  }
  function sysCmd(it) {
    var V = ((window.NH || {}).captainRules || {}).voice || "";   // 화법 지침(캡틴 AI 와 같은 문장)
    if (!isContestItem(it)) return [V, SYS_CMD_BASE].filter(Boolean).join("\n\n");
    return [V, SYS_CMD_BASE, "[공모전 항목 — 1등 퀄리티 기준]\n" +
      (AI && AI.CONTEST_STD ? AI.CONTEST_STD :
        "① 첫눈에 이해되는 현실성(난해한 설정 금지) ② 심사 배점표 구조 ③ 실제 수치·일정·0원 예산 ④ 권리 고지 문단 필수 ⑤ 권리 이전형은 대표 승인 전 진행 금지"),
      "[지적재산권 — 공모전·지원사업 산출물에만 적용]\n" +
      (AI && AI.IP_GUARD ? AI.IP_GUARD : "출품작·기획서에 권리 고지 문단을 넣고, 주최 측 귀속·독점 조항이 있으면 대표 승인 전 제출하지 않는다.")]
      .filter(Boolean).join("\n\n");
  }

  function ctxBlock(it) {
    var lines = ["[지금 항목]", "· 종류: " + it.kind, "· 이름: " + it.title];
    if (it.sub) lines.push("· 설명: " + it.sub);
    if (it.status) lines.push("· 상태: " + it.status);
    if (it.note) lines.push("· 메모: " + it.note);
    if (it.url) lines.push("· 링크: " + it.url);
    if ((it.meta || []).length) {
      lines.push("· 핵심 수치: " + it.meta.map(function (m) { return m[0] + " " + m[1]; }).join(" / "));
    }
    if (it.facts) lines.push("· 상세: " + it.facts);
    lines.push("", "[커맨드 센터 현황]");
    try { lines.push(AI ? AI.factsBlock() : "현황 정보 없음"); } catch (e) { lines.push("현황 정보 없음"); }
    return lines.join("\n");
  }
  function noKeyHint(where) {
    return '<div class="key-hint">무료 키가 아직 없습니다. <b>오토파일럿 → 1. 키 연결</b>에서 Gemini·Groq·OpenRouter 중 하나를 넣으면 바로 답합니다.' +
      '<button type="button" class="btn-mini" data-goto-keys="1">키 연결로 이동</button></div>';
  }
  function bindKeyHint(box) {
    var b = $("[data-goto-keys]", box);
    if (!b) return;
    b.addEventListener("click", function () {
      closeDrawer();
      showView("autopilot");
      var el = $("#kGemini");
      if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  }
  function runItemCommand(prompt) {
    if (!current) return;
    var p = String(prompt || "").trim();
    if (!p) { toast("명령을 입력해 주세요"); return; }
    if (cmdBusy) { toast("아직 생성 중입니다"); return; }
    var out = $("#drawerOut");
    if (!out) return;
    if (!AI || !AI.engines().length) {
      out.innerHTML = noKeyHint();
      bindKeyHint(out);
      return;
    }
    cmdBusy = true;
    var form = $("#drawerForm");
    var btn = form ? $("button[type=submit]", form) : null;
    if (btn) { btn.disabled = true; btn.textContent = "생성 중…"; }
    out.innerHTML = '<div class="d-run"><i class="sdot run"></i><span>「' + esc(p.slice(0, 50)) + "」 실행 중…</span></div>";
    var user = ctxBlock(current) + "\n\n[내 명령]\n" + p +
      "\n\n[출력 조건]\n- 한국어 마크다운\n- 바로 복사해 쓸 수 있는 완성본(인사말·설명 빼고)\n" +
      "- 숫자·일정·가격은 '확인 필요' 표시\n- 요청받지 않은 '다음에 할 일'·추가 제안은 붙이지 않는다\n";
    (AI.callEnsemble || AI.callAI)(sysCmd(current), user).then(function (res) {
      return (AI.polish ? AI.polish(sysCmd(current), user, res && res.text) : Promise.resolve(null))
        .catch(function () { return null; })
        .then(function (pol) {
      var clean = AI.sanitize(pol ? pol.text : res.text);
      var entry = {
        id: "r" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5),
        at: new Date().toISOString(),
        itemId: current.id,
        kind: current.kind,
        title: current.title,
        prompt: p,
        text: clean.text,
        engine: (res.engine || "") + (pol ? " · ✍️ 문체 정제" : ""),
        model: res.model || "",
        hits: clean.hits || 0,
        itemSnapshot: {
          id: current.id, kind: current.kind, title: current.title, sub: current.sub,
          status: current.status, tone: current.tone, url: current.url, note: current.note, meta: current.meta
        }
      };
      addReport(entry);
      out.innerHTML = '<div class="d-result"><div class="d-result-head"><b>결과</b><span>' +
        esc((res.engine || "") + (pol ? " · ✍️ 문체 정제" : "")) + (clean.hits ? " · 위험 표현 " + clean.hits + "건 자동 교정" : "") + "</span></div>" +
        '<div class="rep-md">' + mdToHtml(clean.text) + "</div>" +
        '<div class="rep-tools"><button type="button" class="btn-mini" id="dCopy">복사</button>' +
        '<button type="button" class="btn-mini" id="dDl">⬇ .md</button>' +
        '<button type="button" class="btn-mini accent" id="dPickle">🤖 피클에게 바로 처리 요청</button>' +
        (current.url ? '<a class="btn-mini" href="' + esc(current.url) + '" target="_blank" rel="noopener">🌐 직접 인증 열기</a>' : '') +
        '</div></div>';
      bindResultTools(entry);
        });
    }).catch(function (err) {
      var msg = String((err && err.message) || err);
      out.innerHTML = '<div class="d-err"><b>실행 실패</b><span>' + esc(msg).replace(/\n/g, "<br>") + "</span>" +
        errActionsHtml("drawer", !!current.url) + "</div>";
      bindErrActions(out, msg, p, { target: "새벽엔진 항목 · " + current.title, url: current.url || "" });
    }).then(function () {
      cmdBusy = false;
      if (btn) { btn.disabled = false; btn.textContent = "▶ 실행"; }
    });
  }
  function bindResultTools(entry) {
    var pk = $("#dPickle");
    if (pk) pk.addEventListener("click", function () {
      var extra = {
        target: "새벽엔진 항목 · " + (entry.title || ""),
        url: (entry.itemSnapshot && entry.itemSnapshot.url) || ""
      };
      var text = pickleDirective("믿음AI 결과를 실제로 제출·실행하는 단계가 필요함", entry.prompt || entry.title, extra);
      copyText(text, "피클에 넘길 3줄 요청을 복사했습니다 — 채팅에 붙여넣으세요");
    });
    var cp = $("#dCopy");
    if (cp) cp.addEventListener("click", function () { copyText(entry.text, "결과를 복사했습니다"); });
    var dl = $("#dDl");
    if (dl) dl.addEventListener("click", function () {
      downloadText("새벽엔진-보고-" + String(entry.title || "항목").replace(/[\\/:*?"<>|\s]+/g, "-").slice(0, 24) + "-" + fileStamp() + ".md", reportMarkdown(entry));
    });
  }

  /* ── 직통 대화 ── */
  /* ── 지적재산권 규칙은 '공모전·지원사업 맥락일 때만' 붙인다 (2026-12-12 대표 지시) ──
     전에는 SYS_CHAT 에 IP_GUARD 전문이 상시 들어가 공모전과 무관한 대화에서도 지재권 문구가 반복됐다. */
  var IP_TRIGGER = /공모전|지원사업|출품|웅모|심사|공고|접수|지원금|참가신청|제안서|기획서/;
  function ipGuardFor(text) {
    if (!IP_TRIGGER.test(String(text || ""))) return "";
    var A = window.NH_AI || {};
    return ["", "[공모전·지원사업 산출물 — 해당할 때만 적용]",
      "- 산출물 끝에 권리 고지를 글자 그대로 넣는다: \"" + (A.IP_NOTICE || "지적재산권·아이디어·사업권·법적 승계권은 100% 창작자 장평세(대표)와 ㈜선행에 귀속됩니다.") + "\"",
      "- 주최 측에 권리 귀속·양도·독점·2차 이용·출품만으로 이전 조항이 있으면 제출·접수·서명·메일을 진행하지 말고 대표에게 먼저 묻는다."
    ].join("\n");
  }
  /* 지금 화면/구성에 맞는 업무 공간 — 해당 공간의 산출물 형식으로 답하게 한다 */
  function spaceLine() {
    var view = (document.querySelector(".view.is-active") || {}).id || "";
    var SP = (window.NH && window.NH.revenue) || [];
    if (view === "view-apps") return "[지금 업무 공간] 📱 내 앱 — 앱 하나의 수정안(화면·파일·바뀔 문구·코드 원문)만 낸다. 가동 감시·경비 보고는 하지 않는다.";
    if (view === "view-revenue") return "[지금 업무 공간] 💼 수익 업무 — 9개 구성(①쿠팡 2트랙 ②블로그 ③유튜브 ④전자책 ⑤공모전 ⑥영업 ⑦피클 추천 ⑧글로벌 무인자동화 ⑨해외 제휴·광고수익) 중 질문이 가리키는 구성만 다루고, 올릴 곳·순서·붙여넣을 완성본까지 낸다.";
    if (view === "view-reports") return "[지금 업무 공간] 📋 업무 보고 — 오늘 완료·업로드·제출한 것과 남은 업로드 대기를 구분해 근거(링크·접수번호)와 함께 정리한다.";
    if (view === "view-contests") return "[지금 업무 공간] 🏆 고상금 공모전 — 제출 본문 1등 기준(한 문장 정의 → 이용자 하루 → 작동 3단계·배점표·0원 예산·권리 고지)으로 답한다.";
    return "";
  }


  var SYS_CHAT_BASE = [
    AI && AI.SYS ? AI.SYS : "너는 한국 1인 사업가의 실무를 돕는 AI 비서다.",
    "",
    "[최우선 — 이번 요청만]",
    "- 이번 질문에 직접 요청받은 내용만 정확하고 깔끔하게 답한다. 묻지 않은 일은 하지 않는다.",
    "- 과거에 한 번 했던 작업(카톡 요약본, 파일 생성, 후속 제안)을 요청받지 않았는데 습관적으로 반복·첨부하지 않는다.",
    "- 밝고 예의 바른 존댓말로 핵심만 간결하게 쓴다. 서론·결론·반복 설명을 줄인다.",
    "- 링크를 알려 달라는 요청에는 파일(.md 등)을 만들거나 다운로드 카드를 붙이지 않고, 바로 누를 수 있는 https:// 주소를 한 줄로 쓴다.",
    "- 실사 사진이 필요한 요청(마트 POP·상품 사진 등)에는 가짜 SVG·이모티콘 그림을 그리지 않고, 실사 이미지 주소(https://image.pollinations.ai/prompt/<영문 장면 설명>?model=flux&nologo=true)를 한 줄로 낸다. 요청에 없는 '구매링크 클릭'·'바로가기' 버튼은 넣지 않는다.",
    "",
    "[이 화면에서의 역할]",
    "- 너는 새벽엔진 AI 커맨드 센터에 내장된 '믿음AI 직통 대화'다. 사용자는 마트 점장이면서 온라인 판매·공모전을 병행하는 1인 사업자다.",
    "- 질문에는 먼저 결론을 2~4줄로 말하고, 필요하면 목록·표로 정리한다.",
    "- 시키면 결과물을 바로 완성해 준다. 길게 설명하지 않는다.",
    "- 너는 화면을 직접 누르지 않는다. 로그인·결제·제출은 사용자나 피클이 한다.",
    "- 현황에 없는 사실은 지어내지 말고 '확인 필요'라고 한다.",
    "- 상태·빨간불·오류를 묻거나 진단을 시키면 [자동 점검 상세]의 실제 값(HTTP 코드·응답시간·사유·주소)만 근거로 짚는다. '환율·잔액·트래픽' 같은 다른 항목으로 원인을 추측하지 않는다. 사유가 없으면 '점검 파일에 사유가 없다'고 말하고, 503·타임아웃이고 주소가 onrender.com이면 Render 무료 티어 슬립(15분 미사용 → 첫 요청 20~45초)을 원인으로 제시한다.",
    "- 빨간불이면 '무엇이 / 몇 초에 / 어떤 코드로 / 왜(상세의 사유)' 4가지를 먼저 1줄씩 쓰고, 그다음 고칠 방법(재시도·타임아웃 늘리기·링크 수정)을 쓴다.",
    "- 이 화면에는 '5. 셀프 업데이트'가 있다. 내가 기능 추가·수정을 시키면 먼저 대상 파일과 바꿀 곳을 정해 주고, 화면의 [① 패치안 만들기]로 넘기면 믿음AI가 실제 파일을 고쳐 GitHub에 반영한다.",
    "- 엔진은 Gemini · Groq · ChatGPT(GitHub Models) · OpenRouter · 무키 백업(Pollinations) 순으로 쓴다. 키가 없으면 무키 백업으로 답한다고 밝힌다.",
    "- 공모전·지원사업 아이디어·출품작을 물으면 1등 기준으로 답한다: ① 첫눈에 이해되는 현실성(난해한 비유·뜬금없는 설정 금지) ② 심사 배점표 구조(문제 정의·차별성·실현 가능성·파급효과) ③ 실제 수치·일정·0원 예산 ④ 산출물 끝에 '권리 고지' 문단(지적재산권·아이디어·사업권·법적 승계권 100% 창작자 장평세(대표)·㈜선행 귀속) 필수 ⑤ 주최 측에 권리가 넘어가는 권리 이전·독점·2차 이용 조항이 있으면 제출·접수·메일 발송을 멈추고 대표에게 먼저 묻고 승인 뒤에만 실행.",
    "- 위 ④⑤는 공모전·지원사업 산출물에만 적용한다(2026-12-11 절대 원칙). 일반 대화·앱·업무 지시에서는 지적재산권 문구를 꺼내지 않는다.",
    "",
    SYS_COMMERCE
  ].join("\n");
  /* 창작 요청 판별 — 영상·음악·소설·웹툰·전자책 (2026-12-15 대표 지시: 창작의 최상모델) */
  var CREATIVE_TRIGGER = /릴스|쇼츠|숏폼|영상|광고\s*영상|대본|스토리보드|음악|작곡|가사|음반|싱글|OST|BGM|멜로디|소설|스토리|웹툰|시나리오|전자책|원고|캐릭터/;
  function creativeRuleFor(text) {
    if (!CREATIVE_TRIGGER.test(String(text || ""))) return "";
    var R = (window.NH && window.NH.captainRules) || {};
    return R.creative || "";
  }
  function sysChat(text) {
    // 믿음AI 5.5.0 개선 프롬프트(NH.captainRules)를 먼저 깔고, 이 화면 규칙을 뒤에 붙인다.
    // 2026-12-13: 화법 지침(voice)을 캡틴 AI 와 같은 문장으로 추가.
    // 2026-12-15: 창작 요청이면 창작 디렉터 규칙을 '앞'에 붙인다(이번 요청에만).
    var R = (window.NH && window.NH.captainRules) || {};
    return [creativeRuleFor(text), (R.base || ""), (R.agent || ""), (R.voice || ""), SYS_CHAT_BASE, spaceLine(), ipGuardFor(text)]
      .filter(Boolean).join("\n\n");
  }

  var CHAT_CHIPS = ["🌅 아침 브리핑", "오늘 브리핑 3줄", "마감 임박 3건만", "이번 주 돈 되는 일", "공모전 1등 가능한 것만", "가장 급한 공모전 제출본 1등 초안", "「그때우리」 숙제 진행", "지금 막힌 것 뚫는 순서"];
  function renderChatChips() {
    var box = $("#chatChips");
    if (!box) return;
    box.innerHTML = "";
    CHAT_CHIPS.forEach(function (c) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "chat-chip";
      b.textContent = c;
      b.addEventListener("click", function () {
        if (c.indexOf("아침 브리핑") >= 0) { showBriefing(); return; }
        sendChat(c);
      });
      box.appendChild(b);
    });
  }
  function chatRow(m) {
    var row = document.createElement("div");
    row.className = "chat-row " + (m.role === "user" ? "me" : "ai");
    var bub = document.createElement("div");
    bub.className = "chat-bubble";
    if (m.role === "user") {
      bub.innerHTML = esc(m.text).replace(/\n/g, "<br>");
    } else {
      bub.innerHTML = mdToHtml(m.text);
      var meta = document.createElement("div");
      meta.className = "chat-meta";
      meta.innerHTML = '<span>' + esc(m.engine || "믿음AI") + " · " + esc(kstWhen(m.at)) + "</span>" +
        '<button type="button" class="chat-copy" aria-label="복사">복사</button>' +
        '<button type="button" class="chat-copy" data-pk="ans" aria-label="피클에게 처리 요청">🤖 피클</button>';
      meta.querySelector(".chat-copy").addEventListener("click", function () { copyText(m.text, "복사했습니다"); });
      var pkb = meta.querySelector('[data-pk="ans"]');
      if (pkb) pkb.addEventListener("click", function () {
        var q = "";
        for (var i = chat.length - 1; i >= 0; i--) { if (chat[i] === m || chat[i].text === m.text) { q = i > 0 ? chat[i - 1].text : ""; break; } }
        var text = pickleDirective("답은 나왔지만 실제 제출·로그인·배포 단계가 필요함", q || m.text, { target: "새벽엔진 직통 대화", url: firstUrl(q) });
        copyText(text, "피클에 넘길 3줄 요청을 복사했습니다 — 채팅에 붙여넣으세요");
      });
      bub.appendChild(meta);
    }
    row.appendChild(bub);
    return row;
  }
  function renderChat() {
    var log = $("#chatLog");
    if (!log) return;
    log.innerHTML = "";
    if (!chat.length) {
      log.innerHTML = '<div class="chat-empty"><b>무엇이든 여기서 바로 시키세요.</b>' +
        "<p>이 화면의 앱·채널·공모전·발굴 아이템을 알고 답합니다. 결과는 이 기기에 저장됩니다.</p></div>";
      return;
    }
    chat.forEach(function (m) { log.appendChild(chatRow(m)); });
    scrollChat();
  }
  /* 2026-12-13 대표 지시: "AI 답변은 질문 바로 밑에서부터" —
     마지막 질문 말풍선을 화면 위쪽에 고정하고, 답변은 그 직하단에서 자라게 본다(긴 답변도 시선이 이어진다). */
  function scrollChat() {
    var log = $("#chatLog");
    if (!log) return;
    var me = null, rows = log.querySelectorAll(".chat-row.me");
    if (rows.length) me = rows[rows.length - 1];
    if (!me) { log.scrollTop = log.scrollHeight; return; }
    var target = me.offsetTop - 8;
    var max = Math.max(0, log.scrollHeight - log.clientHeight);
    log.scrollTop = Math.max(0, Math.min(max, target));
  }
  function appendChat(m) {
    chat.push(m);
    saveChat();
    var log = $("#chatLog");
    if (!log) return;
    var empty = $(".chat-empty", log);
    if (empty) empty.remove();
    log.appendChild(chatRow(m));
    scrollChat();
  }
  function typingRow() {
    var row = document.createElement("div");
    row.className = "chat-row ai";
    row.id = "chatTyping";
    row.innerHTML = '<div class="chat-bubble is-typing"><i></i><i></i><i></i><span>믿음AI가 쓰는 중…</span></div>';
    return row;
  }
  function engineState() {
    var el = $("#chatEngineState");
    if (!el) return;
    if (!AI) { el.textContent = "AI 엔진을 불러오지 못했습니다"; return; }
    var g = AI.geminiKeys().length, q = AI.groqKey() ? 1 : 0, o = AI.orKey() ? 1 : 0;
    var h = (function () { try { return (localStorage.getItem("mas.ghKey") || localStorage.getItem("nh.gh.pat") || "").trim() ? 1 : 0; } catch (e) { return 0; } })();
    var parts = [];
    if (g) parts.push("Gemini " + g);
    if (q) parts.push("Groq");
    if (h) parts.push("ChatGPT(GitHub)");
    if (o) parts.push("OpenRouter");
    if (parts.length) {
      el.textContent = "연결됨 · " + parts.join(" · ");
      el.classList.toggle("is-off", false);
      return;
    }
    /* 2026-12-15 대표 지적: 이 기기에 키가 없어도 서버 보관 키로 도는 초고속 엔진이 있으면
       '키 없음'이 아니다. 실제로 게이트웨이에 닿는지 확인해서 상태를 적는다. */
    if (!AI.proxyOn || !AI.proxyOn()) {
      el.textContent = "키 없음 — 무키 백업으로 답합니다";
      el.classList.toggle("is-off", true);
      return;
    }
    el.textContent = "⚡ 초고속 엔진 확인 중…";
    el.classList.toggle("is-off", false);
    AI.proxyHealth(7000).then(function (ok) {
      el.textContent = ok ? "⚡ 초고속 엔진 연결됨" : "⚠ 초고속 응답 없음 — 무키 백업으로 답합니다";
      el.classList.toggle("is-off", !ok);
    });
  }
  function statusDigest() {
    var D = window.NH || {};
    var apps = D.apps || [], ch = D.channels || [], ct = D.contests || [];
    var okCh = ch.filter(function (c) { return c.tone === "ok"; }).length;
    var waitCh = ch.filter(function (c) { return c.tone !== "ok"; }).length;
    var now = Date.now();
    var soon = ct.filter(function (c) { return new Date(c.date).getTime() > now; })
      .sort(function (a, b) { return new Date(a.date) - new Date(b.date); }).slice(0, 3);
    var ideas = 0, feed = 0;
    try { ideas = (JSON.parse(localStorage.getItem("nh.ideas.v1") || "[]") || []).length; } catch (e) {}
    try { feed = (JSON.parse(localStorage.getItem("nh.auto.runs") || "[]") || []).length; } catch (e) {}
    var reps = 0;
    try { reps = (JSON.parse(localStorage.getItem("nh.reports.v1") || "[]") || []).length; } catch (e) {}
    var fx = "";
    var check = "기록 없음";
    try {
      var live = JSON.parse(localStorage.getItem("nh.live.v1") || "null");
      var m = (live && live.metrics) || {};
      if (m.fx && m.fx.usd_krw) fx = " · 환율 " + m.fx.usd_krw + "원";
      if (m.blog && m.blog.posts) fx += " · 블로그 " + m.blog.posts + "편";
      if (live && live.summary) {
        check = (live.summary.up || 0) + "/" + (live.summary.total || 0) + " 정상";
        var dn = live.summary.down_names || [];
        if (!dn.length) {
          var bad = (live.targets || []).filter(function (t) { return !t.ok; });
          dn = bad.map(function (t) { return t.name; });
        }
        if (dn.length) check += " · 응답 없음: " + dn.join(", ");
      }
    } catch (e) {}
    var lines = [
      "**지금 돌아가는 것 (" + (D.asOf || "기록") + ")**",
      "",
      "| 구역 | 현황 |",
      "|---|---|",
      "| 내 앱 | " + apps.length + "개 (" + apps.map(function (a) { return a.name; }).join(" · ") + ") |",
      "| 자동 점검 | " + check + " |",
      "| 수익 채널 | " + ch.length + "곳 — 정상 " + okCh + " · 대기/진행 " + waitCh + " |",
      "| 공모전·일정 | " + ct.length + "건 기록" + fx + " |",
      "| 자동 콘텐츠 | 이 기기 실행 기록 " + feed + "건 |",
      "| 발굴 아이템 | " + ideas + "건 |",
      "| 항목 보고 | " + reps + "건 누적 |",
      ""
    ];
    if (soon.length) {
      lines.push("**가장 가까운 일정 3건**");
      soon.forEach(function (c) {
        var d = Math.ceil((new Date(c.date).getTime() - now) / 86400000);
        lines.push("- " + c.name + " (" + (c.kind || "일정") + ") — D-" + d + " · " + String(c.date).slice(0, 10));
      });
      lines.push("");
    }
    lines.push("**다음에 할 일** — `/업데이트` 로 화면·기능을 직접 고치고, 오토파일럿으로 오늘 결과물을 만들고, 토큰을 넣었으면 바로 발행합니다. 막힌 건은 항목 카드의 🤖 피클에게 맡기기로 넘기세요.");
    return lines.join("\n");
  }

  function localCommand(text) {
    var m = /^\/([가-힣A-Za-z]+)/.exec(text.trim());
    if (!m) return false;
    var cmd = m[1];
    var map = {
      "앱": "apps", "채널": "channels", "공모전": "contests", "오토": "autopilot",
      "오토파일럿": "autopilot", "메모": "desk", "명령": "desk", "대시보드": "dash", "홈": "dash",
      "일정": "ops", "업무": "ops"
    };
    if (cmd === "도움" || cmd === "help") {
      appendChat({ role: "ai", at: new Date().toISOString(), engine: "앱 안내", text: "**바로 되는 것**\n- 아무 질문이나 입력: 현황 기반 답변\n- `/현황`: 앱·수익채널·공모전·발굴 전체 요약\n- `/업데이트`: 셀프 업데이트(기능 추가·수정) 열기\n- `/앱` `/채널` `/공모전` `/오토` `/메모` `/대시보드`: 화면 이동\n- `/지우기`: 대화 비우기\n- 카드를 누르면 그 항목 전용 명령·보고함이 열립니다." });
      return true;
    }
    if (cmd === "현황" || cmd === "status") {
      appendChat({ role: "ai", at: new Date().toISOString(), engine: "현황 집계", text: statusDigest() });
      return true;
    }
    if (cmd === "브리핑" || cmd === "brief") {
      showBriefing(false);
      return true;
    }
    if (cmd === "업데이트" || cmd === "update") {
      showView("autopilot");
      var ub = document.getElementById("upBlock");
      if (ub) ub.scrollIntoView({ behavior: "smooth", block: "center" });
      appendChat({ role: "ai", at: new Date().toISOString(), engine: "앱 안내", text: "**셀프 업데이트**를 열었습니다. 대상 파일과 바꿀 내용을 적고 [① 패치안 만들기] → 확인 → [② GitHub에 반영] 순서로 누르면 이 화면이 바로 바뀝니다. 토큰이 없으면 🤖 피클에게 맡기기를 쓰세요." });
      return true;
    }
    if (cmd === "지우기" || cmd === "clear") { clearChat(); return true; }
    var v = map[cmd];
    if (v) {
      showView(v);
      appendChat({ role: "ai", at: new Date().toISOString(), engine: "앱 안내", text: "**" + cmd + "** 화면을 열었습니다." });
      return true;
    }
    return false;
  }
  /* ── 막혔을 때: 🤖 피클에게 바로 처리 요청 / 🌐 직접 인증 열기 ── */
  function firstUrl(text) {
    var m = String(text || "").match(/https?:\/\/[^\s)\]"'<>]+/);
    return m ? m[0] : "";
  }
  function enginesLine() {
    var AI = window.NH_AI || {};
    var parts = [];
    try {
      if (AI.geminiKeys && AI.geminiKeys().length) parts.push("Gemini " + AI.geminiKeys().length);
      if (AI.groqKey && AI.groqKey()) parts.push("Groq");
      if (AI.orKey && AI.orKey()) parts.push("OpenRouter");
      var gh = "";
      try { gh = (localStorage.getItem("mas.ghKey") || localStorage.getItem("nh.gh.pat") || "").trim(); } catch (e) {}
      if (gh) parts.push("ChatGPT(GitHub Models)");
    } catch (e) {}
    return parts.length ? parts.join(" · ") : "없음(무키 백업)";
  }
  function oneLine(s, n) {
    return String(s == null ? "" : s).replace(/\s+/g, " ").trim().slice(0, n || 140);
  }
  /* 피클 채팅에 붙여넣기만 하면 바로 실행되는 3줄 요청 — 대상 / 막힘 / 부탁 */
  function pickleDirective(cause, question, extra) {
    var target = (extra && extra.target) || "새벽엔진";
    var url = (extra && extra.url) || firstUrl(question) || "";
    return [
      "[피클] " + target + " — " + (oneLine(question, 120) || "지금 막힌 것 바로 처리해줘"),
      "· 막힘: " + (oneLine(cause, 110) || "원인 미상") + (url ? " · " + url : ""),
      "· 부탁: 원인 확인해 끝까지 처리하고 결과만 3줄로. 조건 0원·전화 금지·키는 저장소에 금지."
    ].join("\n");
  }
  function errActionsHtml(idp, hasUrl) {
    return '<div class="chat-err-acts">' +
      '<button type="button" class="btn-mini accent" data-pk="' + idp + '">🤖 피클에게 바로 처리 요청</button>' +
      (hasUrl ? '<button type="button" class="btn-mini" data-auth="' + idp + '">🌐 직접 인증 열기</button>' : "") +
      "</div>";
  }
  function bindErrActions(scope, cause, question, extra) {
    var pk = scope.querySelector("[data-pk]");
    if (pk) pk.addEventListener("click", function () {
      copyText(pickleDirective(cause, question, extra), "피클에 보낼 3줄 요청을 복사했습니다 — 채팅에 붙여넣으세요");
    });
    var au = scope.querySelector("[data-auth]");
    if (au) au.addEventListener("click", function () {
      var u = (extra && extra.url) || "";
      if (!u) { toast("열 주소를 찾지 못했습니다"); return; }
      window.open(u, "_blank", "noopener");
    });
  }

  function sendChat(raw) {
    var input = $("#chatInput");
    var text = String(raw != null ? raw : (input ? input.value : "")).trim();
    if (!text) return;
    if (chatBusy) { toast("아직 답을 쓰고 있습니다"); return; }
    if (input && raw == null) { input.value = ""; autoGrow(); }
    appendChat({ role: "user", at: new Date().toISOString(), text: text });
    if (localCommand(text)) return;
    /* 🛰 지휘실 명령 — 회차 실행·속도·보류 재시도·성능 업글·신규 분야는
       AI 답변으로 흘리지 않고 실제 실행으로 연결한다(2026-12-14 대표 지시). */
    if (window.HQ && typeof window.HQ.isCommand === "function" && window.HQ.isCommand(text)) {
      var q = $("#chatInput");
      if (q && raw == null) { q.value = ""; autoGrow(); }
      var log0 = $("#chatLog");
      var typing0 = typingRow();
      if (log0) { log0.appendChild(typing0); scrollChat(); }
      window.HQ.route(text).then(function (ans) {
        typing0.remove();
        if (!ans) return;
        appendChat({ role: "ai", at: new Date().toISOString(), text: ans, engine: "지휘실 · 실제 실행" });
      }).catch(function (err) {
        typing0.remove();
        appendChat({ role: "ai", at: new Date().toISOString(), text: "지휘실 명령을 처리하지 못했습니다 — " + String((err && err.message) || err), engine: "지휘실" });
      });
      return;
    }
    var log = $("#chatLog");
    if (!AI || !AI.engines().length) {
      log.appendChild((function () {
        var r = document.createElement("div");
        r.className = "chat-row ai";
        r.innerHTML = '<div class="chat-bubble is-err">' + noKeyHint() + "</div>";
        bindKeyHint(r);
        return r;
      })());
      scrollChat();
      return;
    }
    chatBusy = true;
    var send = $("#chatSend");
    if (send) send.disabled = true;
    var typing = typingRow();
    log.appendChild(typing);
    scrollChat();

    var recent = chat.slice(-9, -1).map(function (m) {
      return (m.role === "user" ? "나: " : "AI: ") + String(m.text).slice(0, 500);
    }).join("\n");
    var view = (document.querySelector(".view.is-active") || {}).id || "";
    var user = [
      "[오늘·현황]",
      (function () { try { return AI.factsBlock(); } catch (e) { return "현황 정보 없음"; } })(),
      "",
      "[지금 화면] " + view.replace("view-", ""),
      recent ? "\n[최근 대화]\n" + recent : "",
      "",
      "[내 말]",
      text
    ].join("\n");

    (AI.callEnsemble || AI.callAI)(sysChat(text), user).then(function (res) {
      // ✨ 2단 추론·문체 정제 — 1차 답을 최상위 무료 모델이 한 번 더 다듬는다(실패하면 1차 그대로).
      return (AI.polish ? AI.polish(sysChat(text), user, res && res.text) : Promise.resolve(null))
        .catch(function () { return null; })
        .then(function (pol) {
          var clean = AI.sanitize(pol ? pol.text : res.text);
          typing.remove();
          appendChat({
            role: "ai", at: new Date().toISOString(), text: clean.text,
            engine: (res.engine || "AI") + (pol ? " · ✍️ 문체 정제" : "") + (clean.hits ? " · 교정 " + clean.hits : "")
          });
        });
    }).catch(function (err) {
      typing.remove();
      var msg = String((err && err.message) || err);
      var url = firstUrl(text);
      var r = document.createElement("div");
      r.className = "chat-row ai";
      r.innerHTML = '<div class="chat-bubble is-err"><b>답을 받지 못했습니다</b><span>' +
        esc(msg).replace(/\n/g, "<br>") + "</span><small>오토파일럿 → 1. 키 연결에서 엔진 상태를 확인하거나, 바로 피클에게 넘기세요.</small>" +
        errActionsHtml("chat", !!url) + "</div>";
      bindErrActions(r, msg, text, { target: "새벽엔진 직통 대화", url: url });
      log.appendChild(r);
      scrollChat();
    }).then(function () {
      chatBusy = false;
      if (send) send.disabled = false;
      engineState();
    });
  }
  function clearChat() {
    if (!chat.length) { toast("대화가 비어 있습니다"); return; }
    if (!window.confirm("대화 내역을 비울까요? 되돌릴 수 없습니다.")) return;
    chat = [];
    saveChat();
    renderChat();
    toast("대화를 비웠습니다");
  }
  function openChat() {
    closeDrawer();
    var p = $("#chatPane");
    if (!p) return;
    p.hidden = false;
    document.body.classList.add("no-scroll");
    void p.offsetWidth;
    p.classList.add("is-on");
    var fab = $("#chatFab");
    if (fab) fab.setAttribute("aria-expanded", "true");
    var topBtn = $("#chatTopBtn");
    if (topBtn) topBtn.setAttribute("aria-expanded", "true");
    engineState();
    renderChat();
    setTimeout(function () { var i = $("#chatInput"); if (i && window.innerWidth > 700) i.focus(); }, 200);
  }
  function closeChat() {
    var p = $("#chatPane");
    if (!p || p.hidden) return;
    p.classList.remove("is-on");
    setTimeout(function () {
      p.hidden = true;
      if ($("#drawer") && $("#drawer").hidden) document.body.classList.remove("no-scroll");
    }, 180);
    var fab = $("#chatFab");
    if (fab) fab.setAttribute("aria-expanded", "false");
    var topBtn = $("#chatTopBtn");
    if (topBtn) topBtn.setAttribute("aria-expanded", "false");
  }
  function autoGrow() {
    var i = $("#chatInput");
    if (!i) return;
    i.style.height = "auto";
    i.style.height = Math.min(132, i.scrollHeight) + "px";
  }

  /* ── 아침 브리핑 — 12/1부터 지금까지를 날짜·우선도 순으로 한 장에 ──
     AI에게 넘기는 재료이자, 키가 없어도 그대로 읽는 정답지다(수치는 data.js·live-status.json 실값). */
  function money(l) { return String(l == null ? "" : l).replace(/\s+/g, " ").trim(); }
  function ddayNum(iso) {
    var t = new Date(iso).getTime();
    if (!isFinite(t)) return null;
    return Math.ceil((t - Date.now()) / 86400000);
  }
  function dd(iso) {
    var d = ddayNum(iso);
    if (d === null) return "—";
    return d >= 0 ? "D-" + d : "D+" + Math.abs(d);
  }
  function briefLive() {
    try { return JSON.parse(localStorage.getItem("nh.live.v1") || "null"); } catch (e) { return null; }
  }
  function morningBriefing() {
    var D = window.NH || {};
    var ct = (D.contests || []).slice();
    var chs = D.channels || [];
    var open = ct.filter(function (c) { return ddayNum(c.date) !== null && ddayNum(c.date) >= 0; });
    var today = open.filter(function (c) { return ddayNum(c.date) === 0; }).length;
    var week = open.filter(function (c) { return ddayNum(c.date) <= 7; }).length;
    var done = ct.filter(function (c) { return /접수|제출 완료|출품 완료|Pending|대기|판매중/.test(String(c.state || "")); }).length;
    var listings = 0, maxNo = 0;
    chs.forEach(function (c) {
      (c.items || []).forEach(function (it) {
        listings++;
        var m = /(\d+)\s*호/.exec(String(it.title || ""));
        if (m) maxNo = Math.max(maxNo, parseInt(m[1], 10));
      });
    });
    var live = briefLive();
    var when = new Intl.DateTimeFormat("ko-KR", { timeZone: KST, dateStyle: "full", timeStyle: "short" }).format(new Date());
    var L = [];
    L.push("# 🌅 아침 브리핑 — " + when + " (KST)");
    L.push("");
    L.push("**한 줄 요약** · 공모전 " + ct.length + "건 추적(오늘 마감 " + today + " · 이번 주 " + week + ") · 전자책 " + maxNo + "권·등록 " + listings + "건(판매 0원) · 무인 점검 " + (live && live.summary ? live.summary.up + "/" + live.summary.total + " 정상" : "기록 대기"));
    L.push("");

    /* ① 공모전·지원사업 — 발표일 임박순(없으면 마감순) */
    var rows = ct.slice().sort(function (a, b) {
      function k(x) { var r = new Date(x.result || "").getTime(); return isFinite(r) ? r : (new Date(x.date).getTime() + 9e12); }
      return k(a) - k(b);
    });
    L.push("## ① 공모전·지원사업 " + ct.length + "건 (발표일 임박순)");
    L.push("");
    L.push("| 발표일 | 이름 | 상금 | 마감·일정 | 출품일 | 상태 | 확인 |");
    L.push("|---|---|---|---|---|---|---|");
    rows.forEach(function (c) {
      L.push("| " + (c.result || "확인 필요") + " | " + c.name + " | " + (c.prize || "확인 필요") + " | " +
        (c.kind === "일정" ? "일정 " : "마감 ") + dd(c.date) + "(" + String(c.date).slice(5, 10) + ") | " +
        (c.submit || "—") + " | " + (c.state || c.kind) + " | " + (c.url ? "[열기](" + c.url + ")" : "—") + " |");
    });
    L.push("");
    L.push("> 상태·상금은 내부 기록이고 주최 측 공고가 우선입니다. 표시가 '확인 필요'면 공고 원문에서 확인해야 합니다.");
    L.push("");

    /* ② 전자책·디지털 상품 — 채널별 권별 가격·수익·링크 */
    L.push("## ② 전자책·디지털 상품 (" + maxNo + "권 · 등록 " + listings + "건 · 판매 0원)");
    L.push("");
    chs.forEach(function (c) {
      if (!(c.items || []).length) return;
      L.push("### " + c.name + " — " + c.items.length + "종 · " + c.status + (c.url ? " · " + c.url : ""));
      c.items.forEach(function (it) {
        L.push("- " + it.title + " · " + it.price + " · 수익 " + (it.rev || "0원") + " · " + (it.state || "") + (it.url ? " · " + it.url : ""));
      });
      L.push("");
    });
    var blogs = chs.filter(function (c) { return !(c.items || []).length; });
    if (blogs.length) {
      L.push("### 콘텐츠 채널");
      blogs.forEach(function (c) { L.push("- " + c.name + " · " + c.status + " · " + (c.note || "")); });
      L.push("");
    }

    /* ③ 무인 가동 */
    L.push("## ③ 24시간 무인 가동");
    if (live && live.summary) {
      L.push("- " + live.summary.up + "/" + live.summary.total + " 정상 · 평균 " + live.summary.avg_ms + "ms · 점검 " + kstFull(live.generated_at));
      if (live.summary.down_names && live.summary.down_names.length) L.push("- 응답 없음: " + live.summary.down_names.join(", "));
      (live.targets || []).slice(0, 16).forEach(function (t) {
        L.push("- " + (t.ok ? "🟢" : "🔴") + " " + t.name + " · " + (t.status || "응답없음") + " · " + t.ms + "ms" + (t.note ? " · " + t.note : ""));
      });
    } else {
      L.push("- 점검 기록(data/live-status.json)을 아직 읽지 못했습니다.");
    }
    L.push("");

    /* ④ 오늘 챙길 것 */
    L.push("## ④ 오늘 챙길 것");
    (D.tasks || []).forEach(function (t) { L.push("- [ ] " + t.text + (t.due ? " (" + t.due + ")" : "")); });
    (D.contests || []).filter(function (c) { return ddayNum(c.date) !== null && ddayNum(c.date) >= 0 && ddayNum(c.date) <= 3; })
      .forEach(function (c) { L.push("- [ ] " + c.name + " — " + dd(c.date) + " 마감, " + (c.state || "") + (c.url ? " · " + c.url : "")); });
    L.push("");
    L.push("---");
    L.push("_금액·일정은 각 사이트 원문이 우선입니다. 이 브리핑은 기기에 저장된 기록과 실측 점검값만으로 만듭니다._");
    return L.join("\n");
  }
  function showBriefing(echo) {
    openChat();
    if (echo !== false) appendChat({ role: "user", at: new Date().toISOString(), text: "🌅 아침 브리핑 — 12/1부터 지금까지 전부 정리해줘" });
    appendChat({
      role: "ai", at: new Date().toISOString(), engine: "믿음AI 브리핑 · 자동 집계",
      text: morningBriefing()
    });
  }

  /* ── 시작 ── */
  function init() {
    chat = loadChat();
    reports = loadReports();
    renderChat();
    renderChatChips();
    engineState();
    renderReportFeed();

    var fab = $("#chatFab");
    if (fab) fab.addEventListener("click", function () {
      var p = $("#chatPane");
      if (p && !p.hidden) closeChat(); else openChat();
    });
    var close = $("#chatClose");
    if (close) close.addEventListener("click", closeChat);
    var nw = $("#chatNew");
    if (nw) nw.addEventListener("click", clearChat);

    var form = $("#chatForm");
    if (form) form.addEventListener("submit", function (e) { e.preventDefault(); sendChat(); });
    var input = $("#chatInput");
    if (input) {
      input.addEventListener("input", autoGrow);
      input.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
          e.preventDefault();
          sendChat();
        }
      });
    }

    var dclose = $("#drawerClose");
    if (dclose) dclose.addEventListener("click", closeDrawer);
    var scrim = $("[data-drawer-close]");
    if (scrim) scrim.addEventListener("click", closeDrawer);

    var dform = $("#drawerForm");
    if (dform) dform.addEventListener("submit", function (e) {
      e.preventDefault();
      var v = $("#drawerInput").value;
      runItemCommand(v);
    });
    var dinput = $("#drawerInput");
    if (dinput) dinput.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        runItemCommand(dinput.value);
      }
    });

    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape") return;
      if ($("#drawer") && !$("#drawer").hidden) closeDrawer();
      else closeChat();
    });

    var all = $("#reportAll");
    if (all) all.addEventListener("click", function () {
      var list = allReports();
      if (!list.length) { toast("아직 보고가 없습니다"); return; }
      var md = "# 새벽엔진 보고함 — 전체\n\n- 내려받은 시각: " + kstFull(new Date().toISOString()) + " (KST)\n";
      list.forEach(function (e) {
        md += "\n---\n\n" + reportMarkdown(e) + "\n";
      });
      downloadText("새벽엔진-보고함-전체-" + fileStamp() + ".md", md);
    });
  }

  window.NH_ITEM = {
    attach: attach,
    open: open,
    close: closeDrawer,
    mk: mk,
    fromApp: fromApp,
    fromChannel: fromChannel,
    fromContest: fromContest,
    fromFeed: fromFeed,
    fromOpp: fromOpp,
    fromIdea: fromIdea
  };
  window.NH_CHAT = { open: openChat, close: closeChat, send: sendChat, brief: function () { showBriefing(true); }, briefing: morningBriefing };
  /* 지휘실(HQ)이 결과를 대화에 남기는 연결점 — 지시·관제·실행 결과를 같은 흐름에 붙인다. */
  window.NH_CHAT_SAY = function (text) {
    appendChat({ role: "ai", at: new Date().toISOString(), text: String(text == null ? "" : text), engine: "지휘실" });
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
