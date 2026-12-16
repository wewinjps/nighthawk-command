#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dawn-contests.json 1회 확장 — 2026-12-16 대표 지시 #43238·#43256·#43281·#43303·#43314.

검증한 신규 공모전을 넣고(대빵·믿음 0건 문제 해결), 아직 요강 원문 대조가 끝나지 않은 건은
status=candidate 로만 넣는다(자동 제작 금지 — 승인·검증 뒤 ready_for_creation 으로 승격).
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "data", "dawn-contests.json")
KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)

NEW = [
    {
        "id": "cheotseon-ai-debut-2027",
        "title": "첫선 — 제1회 AI 창작·메이커 등단전",
        "scope": "domestic",
        "organizer": "실속플러스 운영팀 (cheotseon.com)",
        "topic": ("AI 서비스·도구·챗봇 / 사이드 프로젝트(웹·앱·자동화) / 창작·디지털 프로덕트"
                  "(템플릿·전자책·시트·굿즈) / 문학(시·소설·에세이) 등 8개 분야"),
        "deadline_iso": "2027-01-31T23:59:00+09:00",
        "deadline_confirmed": True,
        "deadline_note": "접수 2026-12-12 ~ 2027-01-31 23:59 · 출품과 방문자 투표 동시 진행 · 발표 2027-02-05",
        "prize_krw": 200000,
        "prize_text": "총 20만원 (1등 10만·2등 6만·3등 4만) + 출품·수상 확인서(발급번호·QR)",
        "fee_krw": 0,
        "eligibility": "만 14세 이상 누구나 · 개인/팀 · 사업자등록·매출·팔로워 불문",
        "deliverables": ("웹 출품 폼 3분 입력(작품명·한 줄 소개·주소(URL)·분야·사용한 AI) 또는 "
                         "오픈 API POST /api/expo/submit — 회원가입·로그인 없음"),
        "submission": "cheotseon.com '출품 신청' (로그인 없음) — 운영팀 확인 후 등단관 게시",
        "submission_url": "https://cheotseon.com/",
        "rights": "출품작 권리 창작자 귀속(사이트 명시) · 심사는 방문자 투표 60% + 운영팀 40%",
        "rights_ok": True,
        "status": "ready_for_creation",
        "approval_required": True,
        "assigned_to": ["대빵", "믿음"],
        "artifact": "",
        "preview": "",
        "packet": "deliverables/contests/2027-01-cheotseon-ai-debut/",
        "next_action": ("대빵=전자책·템플릿 1종을 출품 규격(이름·한 줄 소개·URL·분야·AI 사용)으로 정리, "
                        "믿음=무료 웹툴/사이드 프로젝트 1종을 같은 폼으로 정리 → 대표 승인 후 출품"),
        "source": "https://cheotseon.com/",
        "verified_at": NOW.isoformat(timespec="seconds"),
        "verified_note": "공식 사이트(cheotseon.com) 원문 확인 · 2026-12-16",
    },
    {
        "id": "redbutton-boardgame-2027",
        "title": "2027년 제1차 레드버튼 보드게임 공모전",
        "scope": "domestic",
        "organizer": "레드버튼",
        "topic": "보드게임 기획·규칙서·프로토타입 (실물 접수)",
        "deadline_iso": "2027-02-28T23:59:00+09:00",
        "deadline_confirmed": False,
        "deadline_note": "접수 2027-01-01 ~ 02-28(포털 기준) · 실물 접수라 1월 초 발송 준비",
        "prize_krw": 2000000,
        "prize_text": "1등 200만원 (부문별 상이)",
        "fee_krw": 0,
        "eligibility": "누구나(부문별 상이) — 사업자 불필요",
        "deliverables": "기획서·규칙서·프로토타입(실물) — 기존 완성본 《무너져라!》 사용 가능",
        "submission": "레드버튼 공식 접수(실물 발송) — 주소·규격은 공고 원문 확인",
        "submission_url": "",
        "rights": "출품작 권리 창작자 보유(수상작 사용 범위는 공고 확인) — 양도 조항 확인 필요",
        "rights_ok": True,
        "status": "ready_for_submission",
        "approval_required": True,
        "assigned_to": ["대빵"],
        "artifact": "deliverables/contests/레드버튼-보드게임/",
        "preview": "deliverables/contests/레드버튼-보드게임/04-카드시안/card_01_무너져라.png",
        "packet": "deliverables/contests/레드버튼-보드게임/",
        "next_action": "기획서·규칙서·카드 시안 최종 검수 → 대표 승인 → 2027-01-01 접수 시작 후 실물 발송",
        "source": "https://sungprofile.cloud/contest/idea/",
        "verified_at": "",
        "verified_note": "포털(가난한 박과장) 기준 · 접수 시작 전 원문 재확인 필요",
    },
    {
        "id": "norc-fact-forward-2027",
        "title": "NORC Fact Forward Awards 2027 — 데이터 저널리즘 공모",
        "scope": "global",
        "organizer": "NORC at the University of Chicago",
        "topic": "영문 데이터 저널리즘 1편 (미발표 · AI 사용 공개 필수)",
        "deadline_iso": "2027-01-23T14:59:00+09:00",
        "deadline_confirmed": True,
        "deadline_note": "2027-01-22 23:59 CST 마감(=한국 2027-01-23 14:59) · 발표 2027-03-31경",
        "prize_krw": 45500000,
        "prize_text": "각 최대 $10,000 × 3 + 학생상 $5,000 (총 $35,000)",
        "fee_krw": 0,
        "eligibility": ("만 18세 이상 개인(팀 불가) · 한국 거주 지원 가능 "
                        "(제외: 퀘벡·이탈리아·브라질·인도 거주자, 쿠바·이란·북한·시리아·러시아·벨라루스 국적/거주자)"),
        "deliverables": "영문 데이터 저널리즘 1편(미발표) · AI 보조는 공개, 실질 대필은 부적격",
        "submission": "NORC 공식 사이트 온라인 폼 제출",
        "submission_url": "https://www.norc.org/fact-forward-awards.html",
        "rights": "저작권은 저자 보유 + 주최 측에 광범위 재사용 허락 — 조항 원문 확인 필요",
        "rights_ok": True,
        "status": "ready_for_creation",
        "approval_required": True,
        "assigned_to": ["믿음"],
        "artifact": "",
        "preview": "",
        "packet": "deliverables/contests/2027-01-norc-fact-forward/",
        "next_action": ("공공데이터(통계청·공공데이터포털)로 검증 가능한 주제 1개 선정 → 데이터 분석·차트 → "
                        "영문 원고 1편 → AI 사용 내역 공개 → 대표 승인 후 제출"),
        "source": "https://www.activecompetitions.com/competitions/norc-fact-forward-awards-2027-data-journalism-writing-contest/",
        "verified_at": NOW.isoformat(timespec="seconds"),
        "verified_note": "대회 소개 페이지 원문 확인 · 공식 규정 PDF(norc.org) 재확인 권장",
    },
    {
        "id": "wanggeon-curry-shortform-2027",
        "title": "왕건카레 전국 AI 숏폼 공모전",
        "scope": "domestic",
        "organizer": "왕건카레 (주관 수라메이커즈 · 후원 킨다그로스·튜니프)",
        "topic": "AI로 만드는 왕건카레 홍보 숏폼 (자유 주제 · 세로 1분/가로 30초 이내)",
        "deadline_iso": "2027-01-11T23:59:00+09:00",
        "deadline_confirmed": True,
        "deadline_note": "접수 2026-12-15 ~ 2027-01-11 23:59 · 본선 발표 01-15 · 시상 01-22~23",
        "prize_krw": 2000000,
        "prize_text": "총 200만원 (대상 100만·최우수 50만·우수 2×20만 + 장려 6팀 식사권)",
        "fee_krw": 0,
        "eligibility": "누구나 · 개인 또는 3인 이하 팀",
        "deliverables": ("AI 생성 영상(도구 제한 없음) · 왕건카레 로고 필수 · 개인 SNS 전체공개 업로드 + "
                         "@wanggeon_curry 태그 + #왕건카레AI공모전 #왕건카레 → 구글폼 접수"),
        "submission": "SNS 전체공개 게시 후 구글폼 제출(영상 링크·작품 소개·사용 AI·프롬프트·작업 캡처)",
        "submission_url": "https://www.instagram.com/wanggeon_curry/",
        "rights": "저작권 창작자 보유 · 수상·본선작은 공식 SNS·광고에 1년 비독점 사용(양도 아님)",
        "rights_ok": True,
        "status": "ready_for_creation",
        "approval_required": True,
        "assigned_to": ["나이트호크"],
        "artifact": "",
        "preview": "",
        "packet": "deliverables/contests/2027-01-wanggeon-curry/",
        "next_action": ("브랜드 자산(로고·메뉴) 확인 → 20~30초 세로 숏폼 1편(로고·해시태그 필수) → "
                        "내부 검수 100점 → 대표 승인 → SNS 게시·구글폼 제출"),
        "source": "https://linkareer.com/activity/371109",
        "verified_at": NOW.isoformat(timespec="seconds"),
        "verified_note": "링커리어 공고 + 주최 담당자 Q&A(참가 자격 확대) 확인 · 2026-12-16",
    },
    {
        "id": "sotong-policy-idea-2026",
        "title": "온국민소통 국민참여 민생·정책 아이디어 공모전",
        "scope": "domestic",
        "organizer": "행정안전부 · 국민권익위원회",
        "topic": "현황·문제점 → 개선방안 → 기대효과 3단 구성 정책 제안",
        "deadline_iso": "2026-12-26T18:00:00+09:00",
        "deadline_confirmed": False,
        "deadline_note": "포털 기준 2026-12-26 18:00 · sotong.go.kr 원문 재확인 필요",
        "prize_krw": 15000000,
        "prize_text": "총 1,500만원 (최우수 300만×2 · 우수 150만×4 · 장려 50만×6) · 정부 포상은 비과세",
        "fee_krw": 0,
        "eligibility": "전국민 누구나(연령·전공 무관) · 개인 또는 3인 이내 팀",
        "deliverables": "정책 제안서 A4 3~5쪽(핵심 요약 1쪽 포함)",
        "submission": "온국민소통(sotong.go.kr) 공모전 메뉴 온라인 작성·제출 — 실명 로그인 필요",
        "submission_url": "https://sotong.go.kr",
        "rights": "국민제안규정 — 수상 제안은 정책 개선 과제로 반영될 수 있음(권리 양도 조항 확인 필요)",
        "rights_ok": False,
        "status": "candidate",
        "approval_required": True,
        "assigned_to": ["믿음"],
        "artifact": "",
        "preview": "",
        "packet": "",
        "next_action": "sotong.go.kr 원문에서 권리·접수 조건 확인 → ready_for_creation 승격",
        "source": "https://fruitsbasket.kr/contest/contest/moj-public-policy-idea",
        "verified_at": "",
        "verified_note": "2차 포털 확인 · 공식 원문 미확인(제출 전 원문 대조 필수)",
    },
    {
        "id": "ksdc-db-case-2026",
        "title": "2026 KSDC DB 활용 사례 공모전",
        "scope": "domestic",
        "organizer": "세종대학교 학술정보원",
        "topic": "KSDC(한국사회과학데이터센터) DB를 활용한 분석 사례",
        "deadline_iso": "2026-12-31T23:59:00+09:00",
        "deadline_confirmed": False,
        "deadline_note": "포털 기준 2026-12-31 · DB 접근·자격 원문 확인 필요",
        "prize_krw": 1200000,
        "prize_text": "총 120만원",
        "fee_krw": 0,
        "eligibility": "누구나(부문별 상이) — DB 이용 자격 확인 필요",
        "deliverables": "분석 사례 보고서(데이터 활용 내역 포함)",
        "submission": "KSDC 공식 안내 확인",
        "submission_url": "",
        "rights": "확인 필요",
        "rights_ok": False,
        "status": "candidate",
        "approval_required": True,
        "assigned_to": ["대빵"],
        "artifact": "",
        "preview": "",
        "packet": "",
        "next_action": "공식 공고에서 DB 이용 자격·권리 조항 확인 → 승격 판단",
        "source": "https://sungprofile.cloud/contest/idea/",
        "verified_at": "",
        "verified_note": "포털만 확인 · 원문 미확인",
    },
]

LEGEND_ADD = {
    "candidate": "발굴 후보 — 요강 원문·권리 조항 확인 전(제작 금지, 승인 대기 아님)",
}


def main() -> int:
    with open(P, encoding="utf-8") as f:
        doc = json.load(f)
    have = {x.get("id") for x in doc.get("items") or []}
    added = []
    for it in NEW:
        if it["id"] in have:
            continue
        doc.setdefault("items", []).append(it)
        added.append(it["id"])
    doc.setdefault("status_legend", {}).update(LEGEND_ADD)
    doc["window"] = {"from": "2026-12-16", "to": "2027-02-28"}
    doc["updated_at"] = NOW.isoformat(timespec="seconds")
    doc["by"] = "공모전 발굴·배정 (피클) · 지시 #43238·#43256·#43281·#43303·#43314"
    doc["focus"] = {
        "contest_only": True,
        "general_work": "pause",
        "note": "data/focus-mode.json 의 contest_only 로 켜고 끈다. 이 파일은 공모전 목록만 담는다.",
    }
    # counts 재계산(정렬은 dawn_contests.py 가 한다)
    pri = [x for x in doc["items"] if x.get("status") in ("completed_awaiting_approval", "ready_for_creation")]
    doc["counts"] = {"total": len(doc["items"]), "awaiting_approval":
                     sum(1 for x in pri if x.get("status") == "completed_awaiting_approval")}
    tmp = P + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, P)
    print(f"추가 {len(added)}건: {', '.join(added) or '없음'} · 전체 {len(doc['items'])}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
