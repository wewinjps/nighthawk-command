#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""⚙️ 2026-12-24 에코 개편 회귀 시험 — 네트워크 0회.

  python3 scripts/test_echo_upgrade.py

무엇을 보는가
  [1] 에코 7호: telegraph 0건/일 중단(paused) · cloudflare_pages·devto 0건/일 중단(2026-12-27 #72281 빈 템플릿 헛발행 중지)
  [2] 인스타 레인 상한: crosspost 2건 상한(쿠팡 릴스 몫 1건 확보) · 총 상한 3건 유지
  [3] 에코 1호: 쿠팡 릴스 새 제목 — 0뷰 도배 패턴 제거 · 25~45자 후킹 + 끝 [광고] #Shorts ·
      설명란에 공정위 고지·AI 생성 미디어 포함·번호 허브 검색 안내 100% 유지
  [4] 판매처 게이트 LIVE_SELLABLE_3 — A등급 5조건 증빙 없으면 0곳 · B/C/D/E 는 A로 안 셈 ·
      카테고리별 3곳 미만 PAUSED_NO_LIVE_SELLABLE_3
  [5] 예상 순이익 공식 — <=0 또는 미검증(누락)은 생산 보류
  [6] 에코 4호 Winner 감사 — REVENUE_CONFIRMED 만 WINNER(현재 0) · 0뷰 업로드 7일 미만은
      OPTIMIZE_AND_CONTINUE/WARMING_UP · 숙성 후 무반응만 REWRITE_NEEDED
  [7] fleet-live-board.json — 게이트·정직 KPI·에코 4호 winner_summary 반영
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import platform_rate_guard as G       # noqa: E402
import coupang_reel_upload as CRU     # noqa: E402
import storefront_gate as SG          # noqa: E402
import winner_audit as WA             # noqa: E402
import fleet_spillover as FS          # noqa: E402

KST = timezone(timedelta(hours=9))
fails: list[str] = []


def ok(cond: bool, label: str) -> None:
    print(("  ✅ " if cond else "  ❌ ") + label)
    if not cond:
        fails.append(label)


def main() -> int:
    print("[1] 에코 7호 — telegraph·cloudflare_pages·devto 0건/일 중단")
    t = G.cap("telegraph")
    ok(t["daily"] == 0 and t.get("paused") is True, "telegraph daily=0 · paused")
    v = G.check("telegraph", "제목", "본문")
    ok((not v["ok"]) and "무유입" in v["reason"] and "2026-12-24" in v["reason"],
       f"telegraph 발행 차단 + 사유 기록({v.get('reason', '')[:40]}…)")
    for k in ("cloudflare_pages", "devto"):
        c = G.cap(k)
        ok(c["daily"] == 0 and c.get("paused") is True, f"{k} 0건/일 중단(빈 템플릿 헛발행 차단)")
        ok("#72281" in (c.get("paused_reason", "") + c.get("why", "")), f"{k} 사유에 2026-12-27 #72281 대표 지시 기록")
        vv = G.check(k, "제목", "본문")
        ok((not vv["ok"]) and vv["rules"][-1]["rule"] == "paused", f"{k} 발행 차단(paused)")
    for k in ("blogger", "tistory", "naver_blog", "instagram", "facebook", "threads"):
        ok(int(G.cap(k)["daily"] or 0) > 0 and not G.cap(k).get("paused"), f"{k} 꾸준 누적 유지")

    print("\n[2] 인스타 레인 상한 — crosspost 2건 / 총 3건")
    # 실제 장부(data/platform-rate-guard.json)를 건드리지 않게 임시 파일로 바꾼다 — 테스트가 지나간 뒤 원복.
    _orig_guard = G.GUARD
    _tmpd = tempfile.mkdtemp(prefix="guard-")
    G.GUARD = os.path.join(_tmpd, "rate-guard.json")
    led = {"days": {G.today(): {"instagram": {"count": 0, "items": []}}}}
    def _rewind(hours: int = 5) -> None:
        for it in led["days"][G.today()]["instagram"]["items"]:
            it["at"] = (datetime.now(KST) - timedelta(hours=hours)).isoformat(timespec="seconds")

    for i in range(2):
        chk = G.check("instagram", f"카드 {i}", f"본문 {i}", d=led, lane="crosspost")
        ok(chk["ok"], f"crosspost {i + 1}건째 통과")
        G.record("instagram", f"cx{i}", f"카드 {i}", f"본문 {i}", url=f"https://i/{i}", d=led, lane="crosspost")
        _rewind()
    chk3 = G.check("instagram", "카드 3", "본문 3", d=led, lane="crosspost")
    ok((not chk3["ok"]) and chk3["rules"][-1]["rule"] == "lane_cap",
       f"crosspost 3건째 레인 상한으로 막힘({chk3['reason'][:46]})")
    # 예약 자리: 다른 레인(dispatch)은 crosspost 2건 이후 막히고, 쿠팡 릴스 몫 1건은 남는다
    dp = G.check("instagram", "다른 카드", "본문 다른", d=led, lane="dispatch", media="video")
    ok((not dp["ok"]) and dp["rules"][-1]["rule"] == "lane_reserve",
       f"다른 레인은 예약 자리(쿠팡 릴스 몫 1건)를 건드리지 못한다({dp['reason'][:40]})")
    # 같은 날 다른 레인(쿠팡 릴스)은 들어갈 수 있어야 한다 — 제휴라 링크 포함
    rl = G.check("instagram", "쿠팡 릴스 6", "프로필 링크에서 확인! 꿀팁노트 허브 https://wewinjps.github.io/captain-command/links/?q=6 이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
                 d=led, lane="coupang_reel", category="coupang", media="video")
    ok(rl["ok"], f"같은 날 쿠팡 릴스 레인은 통과({rl.get('reason') or 'ok'})")
    G.record("instagram", "rl6", "쿠팡 릴스 6", "본문 릴스 6", url="https://i/rl6", d=led, lane="coupang_reel")
    _rewind()
    total = G.check("instagram", "쿠팡 릴스 7", "프로필 링크 https://wewinjps.github.io/captain-command/links/?q=7 이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
                    d=led, lane="coupang_reel", category="coupang", media="video")
    ok(not total["ok"] and "상한" in total["reason"], "총 상한 3건은 그대로 막힌다")
    G.GUARD = _orig_guard

    print("\n[3] 에코 1호 — 새 쿠팡 릴스 제목(0뷰 도배 제거)")
    pack = json.load(open(os.path.join(ROOT, "data", "coupang-reel-pack.json"), encoding="utf-8"))["videos"]
    ok(len(pack) >= 18, f"팩 영상 {len(pack)}편")
    for v in sorted(pack, key=lambda x: int(x["no"])):
        p = CRU.build_youtube(v)
        title = p["title"]
        body = title.rsplit(" [광고]", 1)[0]
        cond = (not title.startswith("(AI활용)")) and ("검색👆" not in title) and title.endswith("[광고] #Shorts") \
            and 25 <= len(body) <= 45
        if not cond:
            ok(False, f"#{v['no']:02d} 제목 규격 위반: {title!r} ({len(body)}자)")
        desc = p["text"]
        legal = ("쿠팡 파트너스 활동의 일환으로" in desc and "AI 생성 미디어 포함" in desc
                 and v["hub_deeplink"] in desc and "검색" in desc and "[광고]" in desc)
        if not legal:
            ok(False, f"#{v['no']:02d} 설명란 법적 표시 누락")
    ok(True, "18편 전부 — 새 제목 규격(25~45자 후킹 + [광고] #Shorts) · 설명란 법적 표시 100%")
    sample = CRU.build_youtube([x for x in pack if int(x["no"]) == 6][0])
    ok("초코파이" in sample["title"] and "3,337원" in sample["title"], f"#06 샘플 제목: {sample['title']}")
    ok("6번 검색" in sample["text"] or "6번 검색" in sample["title"], "번호 허브 검색 안내가 설명란에 유지")
    ok(CRU.build_youtube.__code__.co_consts is not None
       and "contains_synthetic_media=True" in open(os.path.join(HERE, "coupang_reel_upload.py"), encoding="utf-8").read(),
       "YouTube 업로드 API 에 containsSyntheticMedia=true 플래그 유지")

    print("\n[4] 판매처 게이트 LIVE_SELLABLE_3")
    tmp = tempfile.mkdtemp(prefix="sfgate-")
    os.makedirs(os.path.join(tmp, "data"), exist_ok=True)
    g0 = SG.build(tmp)
    ok(g0["source_present"] is False and g0["all_paused"] is True, "장부 없음 → A등급 0곳 · 전 카테고리 중단(정직)")
    ok(all(c["status"] == "PAUSED_NO_LIVE_SELLABLE_3" for c in g0["categories"].values()), "카테고리 상태 PAUSED_NO_LIVE_SELLABLE_3")
    # 2곳 A + 3곳 B/C/D/E(이름만) → 여전히 중단(A로 안 섞음)
    doc = {"storefronts": [
        {"name": "Gumroad", "category": "ebook", "grade": "A",
         "checks": {"login": True, "seller_approved": True, "listing": True, "payment": True, "settlement": True}},
        {"name": "Payhip", "category": "ebook", "grade": "A",
         "checks": {"login": True, "seller_approved": True, "listing": True, "payment": True, "settlement": True}},
        {"name": "CTEE", "category": "ebook", "status": "LIVE_PAYABLE"},
        {"name": "Groble", "category": "ebook", "grade": "B"},
        {"name": "StreetLib", "category": "ebook", "grade": "E"},
    ]}
    json.dump(doc, open(os.path.join(tmp, "data", "verified-storefronts.json"), "w", encoding="utf-8"), ensure_ascii=False)
    g1 = SG.build(tmp)
    eb = g1["categories"]["ebook"]
    ok(eb["a_grade_count"] == 2 and eb["non_a_count"] == 3 and eb["passed"] is False,
       "A 2곳 + 비A 3곳 → 여전히 2/3 중단(비A 를 A로 섞지 않음)")
    doc["storefronts"].append({"name": "Groble", "category": "ebook", "grade": "A",
                               "checks": {"login": True, "seller_approved": True, "listing": True,
                                          "payment": True, "settlement": True}})
    json.dump(doc, open(os.path.join(tmp, "data", "verified-storefronts.json"), "w", encoding="utf-8"), ensure_ascii=False)
    g2 = SG.build(tmp)
    ok(g2["categories"]["ebook"]["passed"] is True and g2["categories"]["ebook"]["status"] == "PASS",
       "A 3곳 확보 → 전자책 카테고리 PASS")
    ok(g2["categories"]["audiobook"]["passed"] is False, "오디오북은 여전히 중단(카테고리별 독립)")
    # LIVE_PAYABLE 이어도 5조건 증빙 없으면 A 아님
    ok(SG.grade_of({"status": "LIVE_PAYABLE"})["a_grade"] is False, "LIVE_PAYABLE 만으로는 A 아님(5조건 증빙 필요)")
    # 에코 게이트
    eg = SG.echo_gate({"store_categories": ["ebook"]}, g2)
    ok(eg["status"] == "READY_SELLABLE", "에코 게이트: 전자책 PASS → READY_SELLABLE")
    eg2 = SG.echo_gate({"store_categories": ["ebook", "audiobook"]}, g2)
    ok(eg2["status"] == "PARTIAL" and eg2["blocked_categories"] == ["audiobook"], "일부만 통과 → PARTIAL")
    eg3 = SG.echo_gate({"store_categories": []}, g2)
    ok(eg3["status"] == "NOT_APPLICABLE", "판매처 불요 트랙 → NOT_APPLICABLE")

    print("\n[5] 예상 순이익 공식 — <=0·미검증 보류")
    e1 = SG.expected_net_profit(price=10000, platform_fee=1000, payment_fee=300,
                                production_cost=2000, api_cost=0, ad_cost=500)
    ok(e1["ok"] and e1["value_krw"] == 6200 and e1["verdict"] == "OK", f"공식 계산 {e1['value_krw']}원")
    e2 = SG.expected_net_profit(price=1000, platform_fee=600, payment_fee=200,
                                production_cost=500, api_cost=0, ad_cost=0)
    ok(not e2["ok"] and e2["verdict"] == "HOLD_NON_POSITIVE", "<=0 → HOLD_NON_POSITIVE")
    e3 = SG.expected_net_profit(price=10000, platform_fee=1000, payment_fee=None,
                                production_cost=2000, api_cost=0, ad_cost=0)
    ok(not e3["ok"] and e3["verdict"] == "HOLD_UNVERIFIED", "값 누락 → HOLD_UNVERIFIED")

    print("\n[6] 에코 4호 Winner 감사 — REVENUE_CONFIRMED 만 WINNER")
    now = datetime(2026, 12, 24, 8, 0, tzinfo=KST)
    c_hot = WA.classify(921, 1, 3, title="이 문자, 누르면 끝? — 피싱 문자 3초 구별법")
    ok(c_hot["verdict"] == "TRAFFIC_PROVEN", "조회 921회 → TRAFFIC_PROVEN(승자 아님)")
    c_new = WA.classify(0, 0, 2, title="(AI활용) 👆5번 검색👆 네스카페 100g당 7,575원 [광고] #Shorts")
    ok(c_new["verdict"] == "OPTIMIZE_AND_CONTINUE", "업로드 2일 차 0뷰 옛 제목 → OPTIMIZE_AND_CONTINUE(실패 아님)")
    c_warm = WA.classify(0, 0, 3, title="새 후킹 제목 [광고] #Shorts")
    ok(c_warm["verdict"] == "WARMING_UP", "업로드 3일 차 0뷰(새 제목) → WARMING_UP")
    c_old0 = WA.classify(0, 0, 20, title="새 후킹 제목 [광고] #Shorts")
    ok(c_old0["verdict"] == "REWRITE_NEEDED", "숙성 14일 초과 0뷰 → REWRITE_NEEDED")
    c_win = WA.classify(0, 0, 30, revenue_confirmed=True, title="x")
    ok(c_win["verdict"] == "WINNER", "REVENUE_CONFIRMED → WINNER")
    # 실제 장부로 만든 감사 — 현재 실매출 0
    a = WA.build(now_dt=now)
    ok(a["winner_count"] == 0 and a["revenue_confirmed"] is False, "현재 실매출 0 → WINNER 0건 정직 표기")
    ok([f["stage"] for f in a["funnel"]] == list(WA.FUNNEL_STAGES), "퍼널 7단계 순서")
    ok(a["funnel"][0]["value"] > 0 and a["funnel"][-1]["value"] == 0, "TRAFFIC 실측 있음 · NET_PROFIT 0")
    reels = [r for r in a["coupang_reels"] if r["channel"] == "youtube"]
    ok(len(reels) >= 5 and all(r["verdict"] == "OPTIMIZE_AND_CONTINUE" for r in reels[:5]),
       "쿠팡 릴스 #1~#5 → OPTIMIZE_AND_CONTINUE")
    ok(any(r["channel"] == "maeum" and r["views"] > 2000 for r in a["channel_rollups"]),
       "마음 채널 조회 실측 반영")
    ok(any(r["channel"] == "happytree_music" and r["views"] > 2000 for r in a["channel_rollups"]),
       "해피트리Music 조회 실측 반영")

    print("\n[7] fleet-live-board.json — 게이트·정직 KPI 통합")
    b = FS.build_board()
    s = b["summary"]
    ok(s["storefront_gate_code"] == "LIVE_SELLABLE_3", "요약에 LIVE_SELLABLE_3 게이트")
    ok(s["paused_channel_keys"] == ["cloudflare_pages", "devto", "telegraph"] and s["paused_channels"] == 3,
       "0건/일 중단 채널 3곳: cloudflare_pages·devto·telegraph")
    ok(s["paused_0_per_day"] == ["cloudflare_pages", "devto", "telegraph"] and s["steady_1_per_day"] == [],
       "0/일 중단=cloudflare_pages·devto·telegraph · 1/일 유지=0곳")
    ok(s["winner_count"] == 0 and s["revenue_confirmed"] == 0 and s["net_revenue_krw"] == 0,
       "WINNER 0 · REVENUE_CONFIRMED 0 · 실매출 0원 정직 표기")
    ok(s["optimize_and_continue"] == 5, "옵티마이즈앤컨티뉴 5건(쿠팡 릴스 #1~#5)")
    ok(b.get("storefront_gate", {}).get("hard_gate") == "LIVE_SELLABLE_3", "보드에 storefront_gate 블록")
    ok(len(b.get("honest_kpi", {}).get("funnel") or []) == 7, "보드에 honest_kpi 퍼널 7단계")
    e4 = [e for e in b["echoes"] if e["echo_no"] == 4][0]
    ok(e4.get("winner_summary", {}).get("winner_count") == 0 and isinstance(e4.get("head_role"), dict),
       "에코 4호 winner_summary 유지 + head_role")
    heads = (b.get("heads") or {}).get("heads") or []
    ok([h.get("code") for h in heads] == ["K1", "K2", "K3", "K4", "K5", "K6"], "6대 머리 K1~K6")
    k6 = heads[-1]
    ok(k6.get("app") == "캡틴 AI" and (k6.get("kpi") or {}).get("winner_count") == 0 and (k6.get("kpi") or {}).get("revenue_confirmed") == 0,
       "K6 캡틴 AI = 수익관제·승자복제 · WINNER 0 정직 표기")
    ok(all(e.get("flexible_slot") is True and (e.get("hand_pair") or {}).get("A") and (e.get("hand_pair") or {}).get("B")
           for e in b["echoes"]), "에코 10손 전부 flexible_slot=true · hand_pair(업무 A+B)")
    ok(sum(1 for e in b["echoes"] if (e.get("production_gate_9") or {}).get("status") == "HOLD_GATE") >= 1,
       "9조건 PRODUCTION_GATE → HOLD_GATE 산출")
    ok(b["echoes"][0]["hand_pair"] == {"A": "엑셀 자동화", "B": "Notion 템플릿"}, "에코 1호 손 = 엑셀 자동화 + Notion 템플릿")
    ok([e["market_code"] for e in b["echoes"]] == ["A", "B", "C", "RESEARCH", "H", "F", "G", "D", "E", "CHANNEL_HEALTH"],
       "16대 시장코드 A~H + RESEARCH + CHANNEL_HEALTH")
    e1 = [e for e in b["echoes"] if e["echo_no"] == 1][0]
    ok(e1.get("gate_status") == "PAUSED_NO_STORE" and e1.get("gate_code") == "PAUSED_NO_LIVE_SELLABLE_3",
       "에코 1호 판매처 게이트 상태 노출")
    ok(bool(e1.get("pair_rule")), "에코 1호 숏폼1+롱폼1 짝꿍 규칙 메타데이터")
    ok(all(e.get("gate_status") for e in b["echoes"]), "10대 전부 gate_status 산출")
    ch = {c["key"]: c for c in b["external_channels"]}
    ok(ch["telegraph"].get("paused") is True and ch["telegraph"]["live"] is False, "보드 채널: telegraph 중단·live 아님")
    ok(ch["cloudflare_pages"]["cap"] == 0 and ch["devto"]["cap"] == 0
       and ch["cloudflare_pages"].get("paused") is True and ch["devto"].get("paused") is True,
       "보드 채널: cloudflare·devto cap 0 · paused")

    print("\n[8] 공모전 3대 무중복 잠금 · sme-shortform 패스")
    import dawn_contests as DC
    import contest_scout as CS
    doc = DC.load()
    da = DC.dedup_audit(doc)
    ok(da["duplicate_ids"] == 0 and da["duplicate_urls"] == 0 and da["multi_owner"] == 0 and da["owner_missing"] == 0,
       f"duplicate_ids={da['duplicate_ids']}, duplicate_urls={da['duplicate_urls']}, multi_owner={da['multi_owner']}")
    ids = {x.get("id") for x in doc.get("items") or []}
    ok("sme-shortform-2026-ongoing" not in ids, "sme-shortform-2026-ongoing items 에서 제거")
    ex = [e for e in (doc.get("excluded") or []) if e.get("id") == "sme-shortform-2026-ongoing"
          or "지역 중소기업 숏폼" in str(e.get("title") or "")]
    ok(any("지역중소기업숏폼패쓰" in str(e.get("reason") or "") for e in ex), "excluded 이동 + 사유 기록(지역중소기업숏폼패쓰)")
    ok(all(x.get("focus_group") == "contest_3" and isinstance(x.get("owner"), str) for x in doc.get("items") or []),
       "모든 공모전 focus_group=contest_3 · 단일 owner(문자열)")
    sub = [x for x in doc.get("items") or [] if x.get("status") in ("submitted", "submitted_partial")]
    ok(len(sub) >= 59 and all(x.get("owner") == DC.SUBMITTED_LOCKED for x in sub), f"기제출 {len(sub)}건 SUBMITTED_LOCKED 읽기 전용")
    # 단일 owner 강제: 같은 ID 에 대빵·캡틴이 동시에 점유하면 multi_owner 로 잡힌다
    forged = {"items": [{"id": "x1", "title": "가짜 중복 대회", "status": "ready_for_creation", "scope": "domestic",
                         "owner": ["대빵 AI", "캡틴 AI"], "assigned_to": ["대빵", "캡틴"],
                         "source": "https://example.com/a", "submission_url": "https://example.com/a"}]}
    ok(DC.dedup_audit(forged)["multi_owner"] >= 1, "두 owner 동시 점유 → multi_owner 검출")
    # 같은 공식 URL + 같은 제목이면 duplicate_urls
    forged2 = {"items": [
        {"id": "a", "title": "2027 부산 AI 영상 공모전", "status": "submitted", "scope": "domestic", "owner": DC.SUBMITTED_LOCKED,
         "source": "https://example.com/busan-ai", "submission_url": "https://example.com/busan-ai"},
        {"id": "b", "title": "2027 부산 AI 영상 공모전", "status": "submitted", "scope": "domestic", "owner": DC.SUBMITTED_LOCKED,
         "source": "https://example.com/busan-ai?utm=1", "submission_url": "https://example.com/busan-ai/"}]}
    ok(DC.dedup_audit(forged2)["duplicate_urls"] >= 1 and DC.dedup_audit(forged2)["duplicate_titles"] >= 1,
       "같은 공식 URL+같은 제목 → duplicate_urls 검출")
    # 스카우트 중복 스킵: 제외된 공모전 제목도 막는다
    r = CS.dup_reason("2026 지역 중소기업 숏폼 영상 공모전 「우리 지역 알짜 챔피언」", doc["items"] + doc["excluded"], set())
    ok(bool(r), f"스카우트가 패스된 공모전을 다시 안 들여온다({r[:30]})")

    print("\n" + ("✅ 통과" if not fails else "❌ 실패 %d건: %s" % (len(fails), "; ".join(fails))))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
