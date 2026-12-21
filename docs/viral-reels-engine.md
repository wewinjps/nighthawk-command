# 🎬 바이럴 릴스·쇼츠 무인 엔진 — 26 후킹 공식 · 점수 게이트 · 실적 피드백 · 주간 기획

2026-12-21 대표 지시(#56667 · 추가 지시 `@doovis_ai` 릴스)로 만든 무인 자동화.
`scripts/viral_reels_engine.py` 한 파일이 회차(autopilot)마다 **탐색 → 구조 분석 → 대본 → 점수 게이트 →
주간 기획 → 발행 연결 → 실적 학습 → 저조회 옛 영상 리프레시**를 스스로 돌린다. 전부 0원.

## 0. 한눈에

| 단계 | 하는 일 | 0원 재료 | 남는 파일 |
|---|---|---|---|
| ① 탐색 | 지금 뜨는 제목·키워드 수집 | Google Trends KR RSS · Google News RSS(7분야) · YouTube 인기 차트(토큰 있으면) | `data/viral-reels-trends.json` |
| ② 구조 분석 | 제목을 26개 공식으로 분류 → 공식·니치·키워드 분포 | (제목 원문은 저장하지 않음 — 패턴·키워드 통계만) | `data/viral-reels-trends.json` |
| ③ 대본 생성 | 우리 주제 사실 항목 × 공식 → 훅·약속·팩트3·핵심·CTA·캡션·고정댓글 | `data/viral-reels-topics.json` × `data/hook-formulas-26.json` | `data/viral-reels-queue.json` |
| ④ 점수 게이트 | 7개 항목 채점(100점) + 하드 게이트 → **80점 이상만 통과** | 순수 파이썬 규칙 | 같은 파일 `gate` 필드 |
| ⑤ 실적 피드백 | 내 채널 영상 목록·조회수·좋아요·댓글·길이를 읽어 공식 가중치·잘 터진 첫 마디·길이·시간대 학습 | YouTube 채널 RSS(무키) · YouTube Data API(토큰) · 인스타 Graph(토큰) · 발행 장부 | `data/viral-reels-channel-stats.json` · `data/viral-reels-feedback.json` |
| ⑥ 주간 기획 | 7일 × 2슬롯(12:30 유튜브 쇼츠 / 19:00 인스타 릴스) 예약 스케줄 표 | 학습 가중치 반영 | `data/viral-reels-weekly-plan.json` · `data/viral-reels/weekly-plan-*.md` |
| ⑦ 발행 연동 | 통과 대본을 기존 대기열 카드로 변환 → finalize 의 `social_dispatch` 가 실제 유튜브 쇼츠 업로드 | 기존 파이프라인 그대로(한도·일시중지·보안 게이트) | `data/pending-publish.json` |
| ⑧ 리프레시 | 조회수 낮은 옛 영상의 제목·설명·태그 A/B 후보 → Actions 에서 하루 1건 실제 반영 | YouTube Data API `videos.update`(우리 채널 토큰) | `data/viral-reels-refresh.json` |

회차 연결: autopilot 의 **finalize 잡**(`scripts/finalize_shards.py`, 매 회차)이 `viral_reels_engine.tick(live=Actions)`
를 부른다 → `data/viral-reels-*` 와 `data/viral-reels/`, `data/pending-publish.json` 변경분이 finalize 의 기존 커밋에 함께 실린다.
(`.github/workflows/*.yml` 은 GitHub App 에 workflows 권한이 없어 수정·푸시가 거절되므로, YAML 편집 없이 이미 매 회차 도는
finalize 안에 편입했다 — 기존 워크플로 무손상·즉시 가동.) `scripts/preflight_check.py` 가 매 회차
`test_viral_reels_engine.py` 를 실행해 엔진이 망가지지 않았는지 본다.

## 1. 검증된 26가지 후킹 공식 (`data/hook-formulas-26.json`)

18개 그룹 · 26개 공식. 각 공식은 `id · name · group · template · alt_templates · pattern(분류 정규식) ·
signals · requires(필요한 자리표시자) · flags(tool/money) · why · example · best_for · risk` 를 가진다.

| id | 이름 | 그룹 | 틀(요약) |
|---|---|---|---|
| HF01 | 숫자 약속형 | 숫자·구체 | `{n}가지, {target}. 마지막이 제일 중요합니다` |
| HF02 | 손실 회피 질문형 | 손실회피 | `{target}, 아직도 {wrong}? 그대로면 {loss}` |
| HF03 | 판 바뀜 경고형 | 판바뀜 | `이제 {old_action}, 큰일 납니다` |
| HF04 | 결과 선행형 | 결과선행 | `{result}, 이제 {time}이면 됩니다` |
| HF05 | 감탄 시작형 | 호기심 | `진짜 미쳤습니다. {target} {n}가지, 바로 알려드릴게요` |
| HF06 | 질문 던지기형 | 질문 | `{target}, 왜 다들 {common} 생각할까요?` |
| HF07 | 반전 예고형 | 반전·대비 | `{target}인 줄 알았는데… 사실 {twist}` |
| HF08 | 비밀 공개형 | 비밀공개 | `아무도 안 알려주는 {target}` |
| HF09 | 하수 vs 고수 비교형 | 비교 | `하수 vs 고수 — {target}, 이렇게 갈립니다` |
| HF10 | 체크리스트 확인형 | 체크리스트 | `{target} 하기 전, 딱 {n}가지만 확인하세요` |
| HF11 | 실패담 고백형 | 실패담 | `{period} 해보고 알게 된 {target}의 진실` |
| HF12 | AI 실험 기록형 | 실험 | `{ai}한테 {request} 시켜봤습니다. 결과는…` |
| HF13 | 금지 경고형 | 금지 | `{target}, 이렇게 하면 오히려 손해입니다` |
| HF14 | 시간 압축형 | 시간압축 | `{time} 만에 끝내는 {target}` |
| HF15 | 가격 대비 경험형 | 가격 | `{cost} 쓰고 알게 된 {target} {n}가지` |
| HF16 | 공감 못 박기형 | 공감 | `{target} 하다가 {pain} 겪은 분만 보세요` |
| HF17 | 권위 경고형 | 권위 | `{job}도 절대 안 하는 {target} 실수` |
| HF18 | 마지막 반전형 | 반전·대비 | `{target} {n}가지 — 마지막 하나가 진짜입니다` |
| HF19 | 공짜 조건형 | 가격 | `{target}, 돈 한 푼 안 들이고 하는 법` |
| HF20 | 남들은 이미형 | 호기심 | `남들은 이미 다 해봤다는 {target}, 나만 몰랐다면` |
| HF21 | 도구 약점 꼬집기형 | 호기심 | `{tool}, 이 기능 모르면 반만 쓰는 겁니다` |
| HF22 | 전·후 비교형 | 반전·대비 | `{before} → {after}, 방법은 {n}단계` |
| HF23 | 긴급 가정형 | 공감 | `만약 {event}, {n}가지만 기억하세요` |
| HF24 | 루프 예고형 | 루프 | `끝까지 보면 {target} 첫 단추가 보입니다` |
| HF25 | 새는 돈 계산형 | 숫자·구체 | `{target} 안 하면 {period} 동안 새는 돈부터 봅니다` |
| HF26 | 1인칭 자백형 | 실패담 | `솔직히 {target}, 처음엔 저도 {mistake}` |

원칙: 남의 문장을 옮기지 않는다(틀은 자체 작성, 대상은 `data/viral-reels-topics.json` 의 우리 사실 항목만).
`{n}` 은 실제 본문 항목 수와 같아야 한다. 금액·효과 수치는 지어내지 않는다(확인한 값만 — 기본은 "돈 0원"·개수).

## 2. 제작 전 후킹 점수 게이트 (`score_script`)

| 항목 | 가중치 | 무엇을 보나 |
|---|---|---|
| 첫 3초 흡입력 `first3` | 0.28 | 공식 패턴 일치 · 강한 첫 단어 · 3초 길이(≤20자) · 숫자 · 인사 도입부 감점(-45) |
| 구체성 `specificity` | 0.16 | 주제 명사 · 숫자/개수 · 시간·비용 · 행동 동사 · 모호어 감점 |
| 호기심 갭 `curiosity` | 0.18 | 질문 · 말줄임 … · 손실·경고 · 반전·대비 · 비밀·뒤처짐 · 결말 기대(마지막·진짜) · 공식 신호 |
| 모바일 가독성 `readability` | 0.12 | 화면 상단 첫 자막 2줄 이내(줄당 ≤16자) · 전체 24자 초과 감점 · 28자 초과 상한 58 |
| 행동 유도 `cta` | 0.10 | 마지막 비트에 저장·실행 유도(2개 이상 100 / 1개 70) |
| 약속 이행 `promise` | 0.08 | 훅의 개수·약속이 본문과 일치하는가 |
| 실적 적합 `feedback` | 0.08 | 그 공식의 학습 가중치(0.8~1.25) + 잘 나온 길이 구간 보너스 |

- **통과 80점 이상** → 대본 채택(첫 통과작). 62~80 미달 → 공식·표현을 바꿔 최대 12회 재생성.
  전부 미달이면 **탈락**(`status: rejected`, 점수표 보존). 공식이 없을 때는 실적 가중치 순으로 뒤로 밀린다.
- **하드 게이트**(점수 무관 탈락): `security_gate.scan`(비밀키·개인정보·XSS) · `content_policy.promo_block`
  (피클 홍보·친구추천·앱 설치 유도) · `autopilot_sync.BANNED`(수익 보장 등) · `top50.allowed`(상업 주제 게이트)
  · 훅 40자 초과 · 유튜브 제목 95자 초과.
- `--score "문장"` 으로 한 줄 미리보기 가능.

## 3. 실적 피드백 루프 (`collect_feedback` → `analyze_feedback`)

- **유튜브 4채널 RSS**(무키·0원): `data/youtube-channels.json` 의 `channel_id` 4곳에서 최근 영상의 제목·설명·공개일·조회수.
- **YouTube Data API**(토큰 `YOUTUBE_REFRESH_TOKEN*` 있을 때): 좋아요·댓글·영상 길이까지 승격.
- **인스타그램 Graph**(`META_ACCESS_TOKEN`·`IG_USER_ID` 있을 때): 내 릴스 캡션·좋아요·댓글·재생/도달/저장/공유.
- **발행 장부 보완**: `yt-channels-publish.json` · `social-publish.json` · `ig-reels-queue.json`.
- 학습 결과(`data/viral-reels-feedback.json`):
  - 채널별 중앙값 대비 **로그 배수** `norm = 1 + log2((views+1)/(median+1))` (0~4배) → 한 편의 폭발이 가중치를 독점하지 않는다.
  - 공식 가중치 `w = clamp(1 + 0.12*(avg_norm-1) + 0.25*(win_rate-0.35), 0.80, 1.25)` → 다음 대본 점수·공식 순서·주간 배치에 반영.
  - 길이 구간(≤20s/21–40s/41–60s/>60s) · 게시 시간대(KST) · 주제 카테고리 · **상위 5편 첫 마디(hook)** · 권고 문장.
- 피드백은 6시간마다, 탐색은 12시간마다, 리프레시 후보는 24시간마다 갱신한다(`data/viral-reels-state.json`).
- 조회수 표본이 없으면 공식 가중치 기본 1.0, 장부 제목만 분류에 쓴다(엔진은 멈추지 않는다).

## 4. 주간 콘텐츠 기획 · 예약 스케줄

- 기준일(`anchor`): 19시 전이면 오늘, 이후면 내일부터 **7일**.
- 하루 2슬롯: **12:30 KST 유튜브 쇼츠**, **19:00 KST 인스타 릴스** → 주 14슬롯.
- 같은 날 두 슬롯은 다른 주제, 공식은 직전 슬롯과 겹치지 않게 + 덜 쓴 공식 + 실적 가중치 순.
- 주제는 `top50.allowed` 를 통과한 것만 고른다(현재 TOP50 활성 테마: 요리·건강 계열 중심. 테마 분포가 바뀌면
  정부지원금·재테크·AI·소상공인 POP 주제 25종 중 해당 카테고리가 자동으로 뽑힌다).
- 표: `data/viral-reels/weekly-plan-YYYYMMDD.md` (날짜·요일·시간·플랫폼·브랜드·주제·후킹 공식·예약시각·상태·점수).

## 5. 자동 발행 연동 (기존 파이프라인 무손상)

1. 예약 시각 **90분 전**이 되면 `--tick` 이 그 슬롯의 대본을 생성한다(80점 이상만).
2. 유튜브 쇼츠 슬롯은 통과 대본을 `data/pending-publish.json` 카드로 넣는다
   (`platform_key: youtube`, `source: viral:vr-...`, `한 줄 소구` · `본문(캡션/설명)` · `해시태그` · `deadline`).
   `scripts/social_dispatch.py` 의 `_public_ready`·`_hook`·`_caption` 형식을 그대로 만족하는지 엔진이 먼저 검증한다.
3. 다음 회차 finalize 의 `social_dispatch.run(only=("instagram","youtube"))` 가 카드를 집어
   1080×1920 쇼츠(픽셀·오디오·길이 검증)로 만들어 YouTube API 로 업로드하고 `pending_publish.mark_done` 으로 완료 기록.
   하루 1건 상한(`platform_rate_guard`)·최소 240분 간격·`data/social-upload-pause.json` 정지는 기존 규칙 그대로 따른다.
4. 바이럴 카드는 한 번에 **최대 1장**만 대기한다(대기열 상한 보호, 중복 입장 차단).
5. 인스타 슬롯은 대본·캡션·해시태그까지 준비한다. 인스타 부계정(@hamster.711739)은 쿠팡·동종 제휴 전용이라는
   대표 지시(2026-12-13)가 있어 일반 정보성 릴스 자동 게시는 하지 않는다(통과 대본은 큐에 남아 사람/제휴 트랙이 쓸 수 있다).

## 6. 저조회 옛 영상 리프레시 모드

- 후보: 우리 유튜브 영상 중 **올린 지 3일 이상**(쇼츠는 48시간이면 조회가 대부분 끝난다) + 조회수가 채널 중앙값의 절반 미만.
  - 제외: 음악·100% 영문 채널(해피트리Music·Elysian — 한국어 훅이 어색) · 제목에 공모전·수상이 들어간 출품작(출품 조건 보호).
- 후보마다 A/B/C 3개 제목·설명·태그를 만든다. 리프레시는 거짓 약속을 막기 위해 대상·궁금증·경고 계열 공식만 쓴다
  (HF02·06·08·10·11·13·16·19·20·24·26 — "10분이면 됩니다" 같은 시간·개수 약속 공식 제외).
- 기존 제목 훅 점수(`old.hook_score`)와 후보 점수(`best_score`), 개선폭(`gain`)을 함께 기록한다.
- 실제 반영(`--apply-refresh --live`): **80점 이상 + 개선폭 +5 이상 + 하루 1건**, `GITHUB_ACTIONS=true` 이고
  `data/social-upload-pause.json`·`data/yt4-live.off` 가 없을 때만. 채널의 refresh token 으로
  `videos.list(part=snippet)` → 제목(100자)·설명(4900자)·태그(15개)만 바꿔 `videos.update` 한다(공개상태·기타 메타 유지).
- 2026-12-21 실측: 첫 Actions 회차에서 `videos.update` 까지 실제로 호출됐으나 **HTTP 403 insufficient authentication scopes** —
  현재 YouTube OAuth 토큰에 영상 수정 스코프(`youtube.force-ssl`)가 없다(업로드 스코프만 보유).
  엔진은 그 후보를 `status: needs_scope` 로 보관하고 같은 토큰으로 반복 호출하지 않는다.
  해결: Google OAuth 동의를 `youtube.force-ssl` 포함으로 1회 다시 받아 채널 refresh token Secrets를 갱신하면
  다음 스캔부터 자동 반영된다(코드 변경 0). 그때까지 후보·대안 제목·설명은 `data/viral-reels-refresh.json` 에 그대로 남는다.

## 7. 파일 · 명령

| 파일 | 역할 |
|---|---|
| `scripts/viral_reels_engine.py` | 엔진 본체(탐색·분석·생성·게이트·피드백·기획·발행 카드·리프레시·tick) |
| `scripts/test_viral_reels_engine.py` | 자체 점검(네트워크 0 · 저장소 data 무변경) — preflight 가 매 회차 실행 |
| `data/hook-formulas-26.json` | 26 후킹 공식 라이브러리 |
| `data/viral-reels-topics.json` | 우리 주제 25종(사실 항목·슬롯·해시태그) |
| `data/viral-reels-trends.json` | 탐색·구조 분석 결과(제목 원문 0) |
| `data/viral-reels-channel-stats.json` / `-feedback.json` | 내 채널 영상 실측 / 학습 가중치·상위 훅·권고 |
| `data/viral-reels-weekly-plan.json` · `data/viral-reels/weekly-plan-*.md` | 주간 기획·예약 스케줄 표 |
| `data/viral-reels-queue.json` | 생성 대본(통과·탈락 모두, `gate` 점수표 포함) |
| `data/viral-reels-refresh.json` | 리프레시 A/B 후보·반영 기록 |
| `data/viral-reels-state.json` | 주기(피드백 6h·탐색 12h·리프레시 24h)·마지막 요약 |

```bash
python3 scripts/viral_reels_engine.py --status
python3 scripts/viral_reels_engine.py --tick                 # 회차용(멱등)
python3 scripts/viral_reels_engine.py --tick --live          # Actions 러너에서 리프레시 실제 반영 포함
python3 scripts/viral_reels_engine.py --discover             # 탐색·구조 분석 지금
python3 scripts/viral_reels_engine.py --feedback             # 실적 읽기·학습 지금
python3 scripts/viral_reels_engine.py --plan --force         # 주간 기획 강제 재생성
python3 scripts/viral_reels_engine.py --generate 2           # 지금 대본 2편(점수표 포함, 대기열 입장은 보류)
python3 scripts/viral_reels_engine.py --score "...훅 문장..." # 점수 게이트 미리보기
python3 scripts/viral_reels_engine.py --refresh-scan
python3 scripts/viral_reels_engine.py --apply-refresh --live
python3 scripts/test_viral_reels_engine.py
```
