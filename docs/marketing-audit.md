# 🔎 마케팅 점검 (`scripts/marketing_audit.py`) — 오픈소스 규칙 흡수

2026-12-21 대표 지시(#56856 클로드 플러그인 20종 이미지)로, GitHub에 실제로 공개된
오픈소스 스킬 저장소 6곳의 **카피·전환율(CRO)·SEO·가상 구매자 검증·UI 다듬기·SNS 훅**
규칙을 우리 말로 요약·재구성해 파이프라인에 넣었다. 원문 코드는 복사하지 않았고,
원문 라이선스·저작권 표시는 `docs/third-party/`에 그대로 보관한다.

## 1. 실제로 확인한 저장소 (2026-12-21 GitHub API 조회)

| 저장소 | 라이선스 | 확인 시점 ★ | 흡수한 내용 | 라이선스 원문 |
|---|---|---|---|---|
| `coreyhaines31/marketingskills` | MIT (© 2025 Corey Haines) | 67,534 | CRO 프레임워크 7축·카피라이팅 원칙·AI-tell 금지 목록·7 sweeps·SEO 감사·offer | `docs/third-party/marketingskills-LICENSE.txt` |
| `AgriciDaniel/claude-seo` | MIT (© 2026 agricidaniel) | 36,462 | SEO 감사 우선순위(기술→온페이지→콘텐츠→AI 검색), answer-first, E-E-A-T, llms.txt·GEO, 측정 못 한 값 null | `docs/third-party/claude-seo-LICENSE.txt` |
| `Jakeschincariol/founder-skill` | MIT (© 2026 Jake Schincariol) | 6,937 | `founder-consumer` 가상 구매자 100명 패널(페르소나 카드·같은 피치·집계·정직한 한계) | `docs/third-party/founder-skill-LICENSE.txt` |
| `pbakaus/impeccable` | Apache-2.0 (© 2025 Paul Bakaus) | 129,114 | 표면 모드(Persuade·Operate·Read·Experience), critique·audit·polish, 렌더 확인·브리프 우선 | `docs/third-party/impeccable-LICENSE.txt` |
| `Leonxlnx/taste-skill` | MIT (© 2026 Leonxlnx) | 131,926 | 3초 오퍼·한 가지 주제·버튼 라벨 2~4단어·오류 문구·AI 장식 덜어내기·플레인 카피 | `docs/third-party/taste-skill-LICENSE.txt` |
| `charlie947/social-media-skills` | MIT (© 2026 Charlie Hills) | 4,991 | 17개 스킬 중 `hook-generator`(40자 2줄·6각도)·`post-writer`·`post-scorer`(5항목 1~10점) | `docs/third-party/social-media-skills-LICENSE.txt` |

> 참고: 20종 이미지 가운데 `hyperframes`(heygen-com, Apache-2.0), `anthropics/skills`(공개 저장소, 라이선스 파일 없음),
> `obra/superpowers`(MIT), `mattpocock/skills`(MIT), `upstash/context7`(MIT), `thedotmack/claude-mem`(Apache-2.0),
> `affaan-m/everything-claude-code`→`affaan-m/ECC`(MIT), `AgriciDaniel/claude-blog`(MIT)도 존재 확인.
> 이번 흡수 대상은 위 6곳(마케팅·카피·SEO·가상 구매자·UI)이다. 나머지는 필요할 때 추가 검토.

## 2. 데이터 — `data/marketing-audit-checklist.json`

- 카테고리 6개 · 체크 64개: `copy`(17) · `cro`(10) · `seo`(12) · `buyer`(8) · `ui`(12) · `social`(5).
- 각 체크: `id`, `title`, `prompt`(사람이 확인할 질문), `severity`(high/medium/low), 선택적 `auto`(자동 점검 규칙 id).
- 출처(`sources`): repo·url·license·copyright·사용 스킬을 기록.
- `--verify`: 라이선스 허용 목록(MIT/Apache-2.0/CC0-1.0/BSD-3-Clause)·출처·id 접두사·카테고리 3개 이상·auto 규칙 존재를 검사.

## 3. 사용법

```bash
python3 scripts/marketing_audit.py --verify                      # 체크리스트 데이터 검증
python3 scripts/marketing_audit.py --checklist                   # 전체 체크리스트 출력
python3 scripts/marketing_audit.py --checklist copy,seo          # 일부 카테고리
python3 scripts/marketing_audit.py --text draft.md               # 카피 문안 자동 점검
python3 scripts/marketing_audit.py --html index.html             # HTML 자동 점검
python3 scripts/marketing_audit.py --url https://example.com/    # URL 점검 + robots/sitemap/llms.txt
python3 scripts/marketing_audit.py --buyer brief.json --quick    # 가상 구매자 20명 패널(기본 100명)
python3 scripts/test_marketing_audit.py                          # 회귀 검사 14개
```

`--json`으로 기계가 읽을 결과를 받을 수 있고, `--score-only`는 `점수/등급` 한 줄만 출력한다.

### 자동 점검 항목

- 카피: 대조 공개문(`It's not X, it's Y`, `단순한 ~가 아니라`) · 상투어(`Unlock the power of`, `혁신적인`…) · 자문자답·콜론 공개 · 엠대시 · 약한 강조어 · 뜬구름 어휘 · 긴 문장(영어 25단어/한국어 70자 초과) · 수동태/피동 · 약한 CTA(`Submit`, `신청`, `더보기`…)
- SEO/HTML: 타이틀 길이(15~60자) · 메타 설명(50~160자) · H1 1개 · viewport/lang/canonical/OG · 이미지 alt · JSON-LD · (URL 모드) robots.txt·sitemap.xml·llms.txt
- CRO: 버튼·CTA 존재/약한 문구 · 입력 칸 과다(7개 이상 경고) · 신뢰 신호(후기·리뷰·환불·FAQ·전화번호)
- 점수: 100에서 시작, fail −15/−8/−3, warn −7/−4/−2 (high/medium/low), 등급 A≥85·B≥70·C≥55·D. **휴리스틱 점수이므로 사람 체크리스트를 함께 본다.**

예: 저장소의 `index.html`을 점검하면 H1 없음·이미지 alt 5개 누락·JSON-LD 없음 등 실제 개선점이 잡힌다(61/100 C, 2026-12-21).

## 4. 가상 구매자 검증 (`founder-consumer` 흡수)

1. 브리프 JSON: `business`, `target`, `product`, `price_krw`, `promise`, `proof`, `where`.
2. `--buyer brief.json` → 구매자 카드 100장(빠른 모드는 20장, 같은 시드면 같은 카드). 5개 원형 — 실속형·비교검색형·신뢰중시형·얼리어답터·회의론자.
3. 에이전트가 10명씩 웨이브로 구매자 역할을 돌려 `buys / 첫 달 구매 수 / 이유 / 주 이의 / 바꾸면 / 가격 4문항`을 받아 `summarize_panel()`로 집계한다.
4. **정직한 한계**: 시뮬레이션 구매자는 LLM이라 동조 편향이 강하다 → 구매율은 **상한선**으로만 본다. 실제 사람(웨이트리스트·선판매·가격 걸린 랜딩)으로 확인한다. 패널의 말을 고객 후기로 쓰지 않는다.

## 5. 정직한 한계 · 주의

- 국내 문구 패턴(한국어 정규식)은 오탐이 있을 수 있어 `warn`으로만 점수에 반영한다.
- URL 조회는 `--url`을 줬을 때만 1회씩(최대 3MB) 요청한다. 실패는 '확인 불가'로 표시하며 지어내지 않는다.
- 가상 구매자 패널은 '판단 보조'다. 실제 결제·전환 데이터 대체가 아니다.
- 원문 저장소 규칙을 그대로 복제하지 않고 요약·재구성했다. 라이선스 원문은 `docs/third-party/`에 보관하며, 원문을 더 가져올 때는 해당 라이선스 조건(MIT 고지·Apache NOTICE)을 지킨다.
