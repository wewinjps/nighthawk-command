# 🎁 이벤트 스윕 (`scripts/event_sweep.py`) — 고액 경품·공식 이벤트·실사용 체험단

2026-12-21 대표 지시(#56851 "너 경품당첨.이벤트참가.댓글달기.후기 이런거로 나 돈벌게 해줘")로 만든
**발굴 → 검증 → 초안 → 마감 관리** 원장이다.

- 원장: `data/event-opportunities.json` (사람이 공식 페이지로 확인한 항목만 들어간다)
- 스캐너: `scripts/event_sweep.py` (읽기·검증·출력 전용, 외부 호출 없음)
- 회귀 검사: `scripts/test_event_sweep.py`

## 기준 (대표 지시 그대로)

1. **체감 가치 5만 원 이상** — 최고 경품 기준(1천 원짜리 저수익 스팸·낚시 제외).
2. **공식만** — 공식 브랜드·기관 페이지 / 공식 계정 / 공식 폼. 제3자 정리글은 교차 확인용으로만.
3. **창작 공모** — 사연·문구·네이밍·아이디어·퀴즈·설문은 공식 폼으로 자체 창작 초안을 만든다(표절·타인 권리 침해 금지, 글자수 제한 자동 확인).
4. **실사용 체험단** — 제품을 먼저 받아 **실제로 쓴 뒤** 후기. 협찬 표기·유지 기간 준수. 미사용·과장·허위 후기 절대 금지.
5. **무차별 SNS 댓글 봇 금지** — 매크로·다계정·자동응모·AI 자동 댓글 금지. SNS 공개 댓글·팔로우·앱 로그인·방문·결제·실사용 약정이 필요한 항목은 **맞춤 초안과 공식 링크만 준비**하고 `requires_approval=true`로 표시해 대표님 승인 후 실행한다.
6. **참가비 0원** — 참가비·이용료를 요구하면 자격 미달. 식사 같은 자발적 소비는 `purchase_required` 위험 플래그로 표시만 한다.

## 항목 스키마 (요약)

| 키 | 뜻 |
|---|---|
| `id` | 고유 id (kebab-case) |
| `title` / `organizer` / `channel` / `category` | 이벤트명·주최·채널·분류(`sns_comment`, `app_event`, `visit_event`, `creative_form`, `trial_review`, `shopping_cart_event`) |
| `value_krw` / `value_basis` / `prizes[]` / `total_winners` | 최고 경품 가액(숫자)·근거·경품 목록·총 당첨 인원 |
| `start_at` / `deadline` / `announced_at` | 기간·마감(ISO, KST)·발표일 |
| `official_url` / `apply_url` / `source_urls[]` | 공식 페이지·응모 폼·교차 확인 출처 |
| `eligibility` / `how_to_enter[]` | 대상·참여 방법 |
| `cost_krw` / `effort_minutes` | 비용·예상 소요(분) |
| `risk_flags[]` / `requires_approval` / `approval_reason` | 위험 플래그·승인 필요 여부·이유 |
| `status` / `verified_at` / `verification_note` | 상태(`open_verified`·`closed`·`hold`)·확인일·어디서 무엇을 확인했는지 |
| `draft` | `{format, fields[{label,text,max_chars?}], alternatives[], notes}` — 맞춤 초안·주의 메모 |
| `form_spec[]` / `angles[]` | (창작 공모) 폼 항목·글자수 제한·작성 각도 → `--skeleton`이 골격 생성 |

## 사용법

```bash
python3 scripts/event_sweep.py                        # 오늘(KST) 열린 적격 항목 표
python3 scripts/event_sweep.py --today 2026-12-21
python3 scripts/event_sweep.py --report               # Markdown 상세 보고서(초안·검증 메모 포함)
python3 scripts/event_sweep.py --json                 # 오늘 열린 항목 JSON
python3 scripts/event_sweep.py --top 5
python3 scripts/event_sweep.py --draft <id>           # 항목 하나의 맞춤 초안
python3 scripts/event_sweep.py --skeleton <id>        # 창작 공모 초안 골격 자동 생성
python3 scripts/event_sweep.py --verify               # 원장·정책·글자수 검증
python3 scripts/event_sweep.py --qualify cands.json   # 웹 검색 후보 목록 적격성 판정
python3 scripts/test_event_sweep.py                   # 회귀 검사 12개
```

## 새 항목 넣는 순서 (매일 14:20 스케줄 `💎 돈 되는 지원금·이벤트 자동 탐색`)

1. 공식 페이지/공식 계정/공식 폼을 직접 열어 마감·경품·조건·대상·제외 조건을 확인한다(못 본 값은 '확인 필요').
2. `data/event-opportunities.json`의 `items`에 항목 추가 — `verified_at`·`verification_note`·`source_urls` 필수.
3. 맞춤 초안을 직접 쓴다(댓글은 실제 문장, 창작 공모는 글자수 제한 확인, 체험단은 협찬 표기 안내).
4. `python3 scripts/event_sweep.py --verify` → `python3 scripts/test_event_sweep.py` 통과 확인.
5. 스케줄 폴더의 `notes.md`에 날짜·제목·마감·링크를 기록한다(중복 안내 방지).
6. SNS 댓글·앱 로그인·방문·결제·실사용 약정은 **대표님 [참가] 선택 후** 실행한다.

## 점수·정렬

- 표는 마감 오름차순. `priority_score()`는 참고용(가액 로그×10 + 마감 임박 + 손 적게 드는 정도).
- D-day 표시: `D-n` / `D-DAY`, 마감 지난 항목은 자동으로 목록에서 빠진다(`--all`로 확인 가능).

## 검증(`--verify`)이 잡는 것

- 필수 필드 누락, id 중복, 알 수 없는 category, 5만 원 미만, 공식 URL 아님, 참가비 > 0
- 금지 플래그(`macro_or_bot`, `multi_account`, `fake_review`, `unverified_operator`)
- 승인 필요 플래그가 있는데 `requires_approval=false`이거나 `approval_reason` 없음
- 초안 글자수 초과(`max_chars`)·빈 초안·TODO 자리표시자, 체험단인데 협찬 표기 안내 없음
- `deadline` 파싱 실패, `start_at` > `deadline`, `verification_note` 없음
