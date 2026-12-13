/* 🦅 무인 생산 라인 — GitHub Actions 가 2시간마다 만든 data/auto-content.json 을 그린다.
   콘텐츠 45건 · 스토어 입구 18건 · 공모전 패키지 36건 · 영업 발굴 18건 · 유튜브 3채널 24건 ·
   쿠팡파트너스 2트랙 8건(중점) · 해외 제휴·광고수익 2건 · 브리핑 2건 = 회차당 핵심 묶음 33건(2026-12-12 재편).
   카드 하나에 ▸초안 → ▸실행 → ▸점검을 합쳐 넣고, 올릴 곳·순서·품질 점수를 함께 보여준다.
   같은 재료라도 다른 작업 카드로 만든다. 모든 수익화 분야(번역 명저·굿즈·이모티콘·스톡·숏폼·웹툴·
   노션/엑셀·프롬프트·블로그/핀 유입·공모전·스토어 입구·외주·마트/국시집·쿠팡 제휴)가 매 회차 나온다.
   유튜브는 Haebom Studio(공모전 전용)를 뺀 3채널(해피트리Music·Elysian Healing Music·마음백과)만
   롱폼·곡·숏츠 패키지로 만든다.
   쿠팡은 회차마다 상품을 바꿔 ①국내 직구 트랙(로켓직구 릴스·네이버/티스토리/핀터레스트/인스타/틱톡 복붙·리틀리 링크)과
   ②해외 K-상품 트랙(영문 포스트 X/스레드/페북/블로그·올리브영 글로벌/Jolse/StyleKorean 제휴·배송·통관 점검)을 만들고 고지 문구를 자동 삽입한다.
   + 마트 POP 신규 틀 3종(텍스트 전용·사진형·계절/특정데이·이미지 테마)을 매 회차 더 만들고
   data/pop-templates-queue.json 에 쌓는다(29건 숫자에는 포함하지 않는다).
   앱·채널 헬스체크(15곳)는 여기서 그리지 않는다 — '모니터링' 화면(live.js) 담당. */
(function () {
  "use strict";
  var CACHE_KEY = "nh.content.v3";
  var ORDER = ["content", "storefront", "contest", "growth", "youtube", "coupang", "affiliate", "brief"];
  var TITLE = {
    content: "무인 수익 콘텐츠·카피",
    storefront: "스토어 입구·전환 업그레이드",
    contest: "고상금 공모전 1등 패키지",
    growth: "신규 수익·영업 발굴",
    youtube: "유튜브 3채널 자동 제작 (롱폼·곡·숏츠)",
    coupang: "🛒 쿠팡파트너스 2트랙 — 최우선 중점 (①국내 직구 · ②해외 K-상품)",
    affiliate: "🛍️ 해외 제휴·광고수익 무인화 (아마존·K-뷰티·네트워크·추가 사이트)",
    brief: "오늘의 계산 브리핑"
  };
  var EMOJI = { content: "✍️", storefront: "🛒", contest: "🏆", growth: "🚀", youtube: "🎬", coupang: "🛒", affiliate: "🛍️", brief: "🧮" };
  var $ = function (s) { return document.querySelector(s); };

  /* POP 틀 생성 주기 표기 — 서버가 보낸 cadence_label 을 먼저 쓰고, 없으면 시간으로 계산한다.
     (2026-12-13 대표 지시: POP 신규 틀은 주 1회. 화면에 '이틀' 같은 옛 표기를 남기지 않는다) */
  function popCadence(info) {
    info = info || {};
    if (info.cadence === "이번 회차에 새로 생성") return "이번 회차 생성";
    if (info.cadence_label) return info.cadence_label;
    var h = Number(info.interval_hours || 0);
    if (!h) return "—";
    if (h % 168 === 0) return "주 " + (h / 168) + "회";
    if (h % 24 === 0) return (h / 24) + "일에 1회";
    return h + "시간에 1회";
  }

  function safeGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function safeSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function inline(s) {
    return esc(s)
      .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
      .replace(/`(.+?)`/g, "<code>$1</code>");
  }
  function mdToHtml(md) {
    var lines = String(md || "").split("\n");
    var out = [];
    var i = 0;
    while (i < lines.length) {
      var l = lines[i];
      // ``` 울타리 코드 — 복붙용 문안을 그대로 담는다.
      if (/^\s*```/.test(l)) {
        i++;
        var codeLines = [];
        while (i < lines.length && !/^\s*```/.test(lines[i])) { codeLines.push(lines[i]); i++; }
        if (i < lines.length) i++;
        out.push('<pre class="md">' + esc(codeLines.join("\n")) + "</pre>");
        continue;
      }
      if (/^\s*\|/.test(l)) {
        var rows = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) { rows.push(lines[i]); i++; }
        var cells = rows.filter(function (r) { return !/^\s*\|[\s|:-]+\|\s*$/.test(r); })
          .map(function (r) {
            return r.trim().replace(/^\||\|$/g, "").split("|").map(function (c) { return c.trim(); });
          });
        if (cells.length) {
          var html = "<div class=\"tblwrap\"><table><thead><tr>";
          cells[0].forEach(function (c) { html += "<th>" + inline(c) + "</th>"; });
          html += "</tr></thead><tbody>";
          cells.slice(1).forEach(function (r) {
            html += "<tr>" + r.map(function (c) { return "<td>" + inline(c) + "</td>"; }).join("") + "</tr>";
          });
          out.push(html + "</tbody></table></div>");
        }
        continue;
      }
      if (/^\s*[-*]\s+/.test(l)) {
        var items = [];
        while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*]\s+/, "")); i++;
        }
        out.push("<ul>" + items.map(function (x) { return "<li>" + inline(x) + "</li>"; }).join("") + "</ul>");
        continue;
      }
      if (/^\s*\d+\.\s+/.test(l)) {
        var oitems = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          oitems.push(lines[i].replace(/^\s*\d+\.\s+/, "")); i++;
        }
        out.push("<ol>" + oitems.map(function (x) { return "<li>" + inline(x) + "</li>"; }).join("") + "</ol>");
        continue;
      }
      if (/^>\s?/.test(l)) {
        var qs = [];
        while (i < lines.length && /^>\s?/.test(lines[i])) {
          qs.push(lines[i].replace(/^>\s?/, "")); i++;
        }
        out.push("<blockquote>" + qs.map(inline).join("<br>") + "</blockquote>");
        continue;
      }
      if (!l.trim()) { i++; continue; }
      out.push("<p>" + inline(l) + "</p>");
      i++;
    }
    return out.join("");
  }

  function categoryOf(it) {
    if (it.category) return it.category;
    return "brief";
  }

  function renderCard(it, open) {
    var card = document.createElement("details");
    card.className = "feedcard pcard";
    if (open) card.open = true;
    var A = window.NH_ACTOR;
    var tags = (it.tags || []).slice(0, 4).map(function (t) {
      return '<span class="tagchip">' + esc(t) + "</span>";
    }).join("");
    /* 누가 기획·제작했고 누가 마무리하는지 — 카드마다 한 번에 보이게 */
    var who = A ? A.pair(it, { xs: true }) : "";
    var meta = [];
    if (it.wave_label) meta.push("🧩 " + it.wave_label);
    if (it.est_min) meta.push("⏱ " + it.est_min + "분");
    if (it.deadline) meta.push("📅 " + String(it.deadline).slice(0, 10));
    if (it.prize) meta.push("💰 " + it.prize);
    var cta = (it.cta || []).map(function (c, idx) {
      return '<a class="cta' + (idx === 0 ? " primary" : "") + '" href="' + esc(c.url) + '" target="_blank" rel="noopener">' +
        esc(c.label) + " ↗</a>";
    }).join("");
    card.innerHTML =
      '<summary class="pcard-sum">' +
        '<span class="fkind">' + esc(it.kind || "초안") + "</span>" +
        '<span class="pcard-title">' + esc(it.title) + "</span>" +
        '<span class="pcard-open" aria-hidden="true">＋</span>' +
      "</summary>" +
      '<div class="pmeta">' + who + meta.map(function (m) { return "<span>" + esc(m) + "</span>"; }).join("") + tags + "</div>" +
      '<div class="feed-body" hidden></div>' +
      '<div class="feed-cta">' + cta + "</div>";
    // 회차 33건이 한 화면에 들어오므로 본문은 펼칠 때 처음 한 번만 그립니다(폰에서 버벅임 방지).
    var bodyEl = card.querySelector(".feed-body");
    var drawn = false;
    var draw = function () {
      if (drawn || !bodyEl) return;
      bodyEl.innerHTML = mdToHtml(it.body);
      drawn = true;
    };
    card.addEventListener("toggle", function () {
      if (!card.open) return;
      draw();
      bodyEl.hidden = false;
    });
    if (open) { draw(); bodyEl.hidden = false; }
    if (window.NH_ITEM && window.NH_ITEM.fromFeed) {
      try { window.NH_ITEM.attach(card, window.NH_ITEM.fromFeed(it, it.made_at || "")); } catch (e) {}
    }
    return card;
  }

  function whoLine(cat) {
    var A = window.NH_ACTOR;
    if (!A) return "";
    var made = (cat === "contest" || cat === "content" || cat === "storefront") ? "captain" : "night";
    return '<span class="prod-who">' + A.badge(made, { xs: true, made: true }) + A.badge("pickle", { xs: true }) + "</span>";
  }

  /* ISO 시각 → 'M/D HH:MM' (KST) */
  function fmtKST(iso) {
    try {
      var dt = new Date(iso);
      if (isNaN(dt.getTime())) return String(iso);
      return new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }).format(dt);
    } catch (e) { return String(iso); }
  }

  function renderSummary(d) {
    var box = $("#prodSummary");
    if (!box) return;
    var p = d.production || {};
    var c = p.counts || {};
    var total = p.total_this_run || (d.items || []).length;
    var chips = [
      ["총", total + "건"],
      ["콘텐츠", (c.content || 0) + "건"],
      ["스토어 입구", (c.storefront || 0) + "건"],
      ["공모전", (c.contest || 0) + "건"],
      ["발굴", (c.growth || 0) + "건"],
      ["유튜브", (c.youtube || 0) + "건"],
      ["쿠팡 제휴", (c.coupang || 0) + "건"],
      ["해외 제휴", (c.affiliate || 0) + "건"],
      ["브리핑", (c.brief || 0) + "건"]
    ];
    /* 생산 숫자만 커 보이던 칩(오늘 누적·전체 누적 = 회차×33)은 뺐다.
       대신 '실제로 올려서 끝낸 것'과 '오늘 만든 고유 카드'를 앞에 둔다(2026-12-12 지시). */
    var rt = (d.daily_report || {}).totals || {};
    if (rt.done != null) chips.push(["오늘 실제 완료", (rt.done || 0) + "건", "is-done"]);
    if (rt.done_auto != null) chips.push(["무인 반영", (rt.done_auto || 0) + "회", "is-auto"]);
    if (rt.produced != null) chips.push(["오늘 고유 카드", (rt.produced || 0) + "건", "is-mute"]);
    if (p.pop) {
      var pc = p.pop;
      chips.push(["POP 틀", (pc.count_this_run || 0) + "건"]);
      chips.push(["POP 주기", popCadence(pc)]);
      chips.push(["POP 창고", (pc.queue_total || 0) + "종"]);
      if (pc.next_pop_gen_at) chips.push(["POP 다음 생성", fmtKST(pc.next_pop_gen_at), "is-mute"]);
    }
    box.innerHTML = '<div class="prod-chips">' + chips.map(function (x) {
      return '<span class="prod-chip ' + esc(x[2] || "") + '"><small>' + esc(x[0]) + "</small><b>" + esc(x[1]) + "</b></span>";
    }).join("") + "</div>" +
      '<p class="prod-note">' + esc((p.note || "회차마다 맞춤형으로 만듭니다.")) +
      (p.runs_today ? " · 오늘 " + esc(p.runs_today) + "회차" : "") +
      (d.slot != null ? " · 회차 #" + esc(d.slot) : "") +
      " · 같은 카드는 회차가 돌아도 한 번만 셉니다." + "</p>";
  }

  function renderYoutubeRoles(d) {
    var yt = (d.production || {}).youtube || {};
    var chs = yt.channels || [];
    if (!chs.length) return null;
    var md = "| 채널 | 계정 | 역할 | 자동 제작 |\n|---|---|---|---|\n" + chs.map(function (c) {
      return "| **" + c.name + "** | " + (c.account || "") + " | " + (c.role || "") +
        " | " + (c.produce ? "롱폼 + 곡 + 숏츠" : "제외 (공모전 전용)") + " |";
    }).join("\n");
    var sec = document.createElement("section");
    sec.className = "prod-group";
    sec.innerHTML = '<div class="prod-group-head"><h4>🎬 유튜브 4채널 역할</h4><span>' +
      chs.length + "곳</span></div>" +
      '<div class="feed-body">' + mdToHtml(md) + "</div>" +
      (yt.note ? '<p class="prod-note">' + esc(yt.note) + "</p>" : "");
    return sec;
  }

  function renderGroups(d) {
    var box = $("#prodGroups");
    if (!box) return;
    box.innerHTML = "";
    var roles = renderYoutubeRoles(d);
    if (roles) box.appendChild(roles);
    var items = d.items || [];
    var buckets = { content: [], storefront: [], contest: [], growth: [], youtube: [], coupang: [], affiliate: [], brief: [] };
    items.forEach(function (it) {
      var c = categoryOf(it);
      if (!buckets[c]) buckets[c] = [];
      buckets[c].push(it);
    });
    // 예전 저장본(opportunities) 호환 — 발굴 묶음으로 붙인다.
    (d.opportunities || []).forEach(function (o) {
      buckets.growth.push({
        kind: o.domain, title: o.angle, category: "growth",
        body: "**첫 단계** " + (o.first_step || "") + "\n\n**0원 이유** " + (o.why_free || ""),
        cta: o.where ? [{ label: "관련 페이지 열기", url: o.where }] : [],
        tags: [o.scope === "GLOBAL" ? "글로벌" : "국내"]
      });
    });
    ORDER.forEach(function (cat) {
      var list = buckets[cat] || [];
      if (!list.length) return;
      if (cat === "coupang") {
        // 쿠팡은 2트랙 — 국내 직구(로켓직구)와 해외 K-상품을 나눠 그린다.
        var TRACKS = [
          ["국내 직구", "🇰🇷 국내 직구 트랙 (로켓직구 · 인스타·틱톡 부계정, 네이버·티스토리·핀터레스트)"],
          ["해외 K-상품", "🌍 해외 K-상품 트랙 (한국→해외 실제 배송 · 페이스북·스레드·X·영문 블로그)"]
        ];
        TRACKS.forEach(function (t) {
          var part = list.filter(function (it) { return (it.track || "") === t[0]; });
          if (!part.length) return;
          var tsec = document.createElement("section");
          tsec.className = "prod-group";
          tsec.innerHTML = '<div class="prod-group-head"><h4>' + esc(t[1]) +
            "</h4>" + whoLine("coupang") + "<span>" + part.length + "건</span></div>";          var tfeed = document.createElement("div");
          tfeed.className = "feed";
          part.forEach(function (it, i) { tfeed.appendChild(renderCard(it, i === 0)); });
          tsec.appendChild(tfeed);
          box.appendChild(tsec);
        });
        return;
      }
      var sec = document.createElement("section");
      sec.className = "prod-group";
      sec.innerHTML = '<div class="prod-group-head"><h4>' + EMOJI[cat] + " " + esc(TITLE[cat]) +
        "</h4>" + whoLine(cat) + "<span>" + list.length + "건</span></div>";
      var feed = document.createElement("div");
      feed.className = "feed";
      list.forEach(function (it, i) { feed.appendChild(renderCard(it, i === 0)); });
      sec.appendChild(feed);
      box.appendChild(sec);
    });
    // 마트 POP 틀 — 주 1회 3종(2026-12-13 지시). 만드는 회차가 아니면 '다음 생성 시각'만 보여 준다.
    var pops = d.pop_templates || [];
    var popInfo = (d.production && d.production.pop) || d.pop || {};
    if (pops.length || popInfo.interval_hours) {
      var q = popInfo.queue_total || 0;
      var psec = document.createElement("section");
      psec.className = "prod-group";
      var head = pops.length
        ? pops.length + "건 새로 생성" + (q ? " · 창고 " + q + "종" : "")
        : popCadence(popInfo) + " 생성 주기 — 이번 회차는 새로 만들지 않음" +
          (popInfo.next_pop_gen_at ? " · 다음 " + fmtKST(popInfo.next_pop_gen_at) : "") +
          (q ? " · 창고 " + q + "종" : "");
      psec.innerHTML = '<div class="prod-group-head"><h4>🖼️ 마트 POP 틀</h4>' + whoLine("pop") + "<span>" + esc(head) + "</span></div>";
      if (pops.length) {
        var pfeed = document.createElement("div");
        pfeed.className = "feed";
        pops.forEach(function (it, i) { pfeed.appendChild(renderCard(it, i === 0)); });
        psec.appendChild(pfeed);
      }
      box.appendChild(psec);
    }
  }

  function render(d) {
    var head = $("#contentWhen");
    if (head) {
      var when = d.generated_at ? new Date(d.generated_at) : null;
      var t = "";
      try {
        t = when ? new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit", hour12: false }).format(when) : "";
      } catch (e) { t = ""; }
      head.textContent = (d.edition || "") + (t ? " " + t : "") + " · " + (d.runner === "github-actions" ? "무인 생성" : "수동 생성");
    }
    var note = $("#contentHow");
    if (note) note.textContent = d.how || "";
    var legal = $("#contentLegal");
    if (legal) {
      legal.textContent = (d.notice || "") + " (금칙어 검사: 위험 표현 " + ((d.legal && d.legal.hits) || []).length + "건)";
    }
    renderSummary(d);
    renderGroups(d);
  }

  function load() {
    fetch("data/auto-content.json?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (d) { safeSet(CACHE_KEY, JSON.stringify(d)); render(d); })
      .catch(function () {
        var raw = safeGet(CACHE_KEY);
        if (raw) { try { render(JSON.parse(raw)); return; } catch (e) {} }
        var box = $("#prodGroups");
        if (box) box.innerHTML = '<p class="hint">첫 무인 생성이 끝나면 여기에 이번 회차 산출물이 채워집니다.</p>';
      });
  }

  function init() {
    load();
    setInterval(load, 30 * 60 * 1000);
    var btn = $("#prodRefresh");
    if (btn) btn.addEventListener("click", function () {
      btn.classList.add("is-spin");
      load();
      setTimeout(function () { btn.classList.remove("is-spin"); }, 900);
    });
    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState === "visible") load();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
