# 📚 고서·전자책 0원 공장 규칙 (2026-12-23 정비본)

나이트호크 고서 0원 공장(`scripts/classics_engine.py` · `scripts/classics_policy.py` · `.github/workflows/classics.yml`)이
따르는 단일 기준 문서다. 설정 원본은 아래 data 파일이고, 이 문서는 그 요약과 게이트 위치를 적는다.

| 원본 설정 | 내용 |
|---|---|
| `data/classics-quality-standards.json` | 고서 품질 기준 (단권·100쪽+·영어 기본·1:1 음성·표지·내지·육안 검수) |
| `data/classics-exclusions.json` | 중복 제외 목록 — Muse AI 기존 25권(확인 20종)·기제작본·선행 5종 |
| `data/gpb-original-track.json` | Google Play Books 전용 트랙 `gpb_original_only` (고서 0건, 자체 창작 실용 단행본 3트랙) |
| `data/classics-distribution.json` | 국가·언어·포맷별 판매처 매트릭스 (GPB·Kobo 등은 blocked_platforms) |

## 1. 고서 품질 기준 (타협 0%)

| 기준 | 강제 내용 | 게이트 |
|---|---|---|
| 단권 1권 | 분책·시리즈·몇부작(Part / Vol. / 1부 / 2부작 / Box Set) 금지 — 제목·슬러그·메타데이터에서 차단 | `classics_policy.multi_volume_markers` · `is_single_volume` |
| 100쪽+ | 실제 PDF 페이지 수 `pages >= 100`. 글꼴 13pt 초과·줄간격 2.0배 초과·여백 100pt 초과·페이지당 120단어 미만이면 차단 | `pages_gate` · `density_gate` · `typography_violations` |
| 영어 단일 기본 | 기본 언어 `en`. 한 파일 안 다국어 혼재 금지(모국어 글자 비중 95% 이상). 다른 국가에서는 UI만 자동 전환하고 본문·음성은 판본 언어 1:1 | `language_mix_violations` · `detect_script_lang` |
| 언어별 1:1 음성 | 판본 언어 = TTS 보이스 로케일(edge-tts 접두)·Web Speech `lang`. 자연 성우 톤(기계식 TTS 금지), -14 LUFS | `audio_lang_violations` · `voice_matches_lang` |
| 출판사급 표지+내지 | 클래식 양장·금박·보태니컬/조각 감성의 고해상도 앞표지(1400×1980)·썸네일·3D 목업 + 하프타이틀·타이틀·판권·쪽번호 연동 TOC·챕터 오프너·드롭캡·러닝 헤더·하단 쪽번호. 최종 PDF 주요 페이지 4~6장 육안 검수 PASS | `quality_standards_violations()` |

## 2. 중복 제외 목록 (`data/classics-exclusions.json`)

Muse AI 기존 고전 25권 중 확인된 20종 + 기존 제작본(명상록·월든) + 선행 5종 시리즈는 **다시 만들지 않는다**.

- 오만과 편견 · 프랑켄슈타인 · 이상한 나라의 앨리스 · 셜록 홈즈 · 드라큘라 · 월든 · 죄와 벌 · 노란 벽지 · 작은 아씨들 ·
  크리스마스 캐럴 · 도리언 그레이 · 위대한 개츠비 · 지킬과 하이드 · 제인 에어 · 군주론 · 폭풍의 언덕 · 허클베리 핀 ·
  보물섬 · 타임머신 · 빨간 머리 앤 · 명상록(기제작) · 생각하는 대로 · 부자의 과학 · 하루 24시간을 쓰는 법 · 다이아몬드 밭 · 인생의 짧음에 대하여
- `classics_engine.refresh_catalog()` 가 `classics.json` 항목을 대조해 걸리면 `status="excluded"`, `excluded_by=<id>` 로 표시한다.
- 다음 차례(`classics-state.json next`)·요청 큐(`classics-requests.json`)·제작 대상에서 뺀다. 이미 만든 `produced` 항목은 그대로 둔다.
- 나머지 5종(25 − 20)은 대표 확인 후 이 파일에 추가한다 — 추정으로 채우지 않는다.

## 3. Google Play Books 전용 트랙 `gpb_original_only` (`data/gpb-original-track.json`)

GPB 파트너 계정은 비승인(`suspended_appeal`)·고서(퍼블릭 도메인) 정책 위반 상태다.

- **고서(퍼블릭 도메인) 0건 차단** — `gpb_original_only_violations()` 가 `public_domain=true`·`origin∈{public_domain,classics,gutenberg,translation}` 를 차단한다.
- **100% 자체 창작 실용 단행본 100쪽+** 만 올린다 (`self_authored=true`, `origin="original"`, `pages>=100`, 단권).
- 3트랙:
  1. `gpb-track-1` — 1인 사업자·소상공인 마진/세금/운영
  2. `gpb-track-2` — AI·무인 자동화·생산성 플레이북
  3. `gpb-track-3` — 한국 생활·부동산·금융 체크리스트
- 형태는 `ebook_only`(전자책만). `data/classics-distribution.json` 의 고서 매트릭스·제출 패키지에는 GPB 가 들어가지 않는다.
- 실제 GPB 업로드는 파트너 계정 상태 확인·로그인 1회가 사람 몫이며, 공장은 설정·게이트까지만 준비한다.

## 4. 회귀 테스트

```
python3 scripts/test_classics_policy.py     # 정책 게이트 (단권·100쪽·언어·음성·매트릭스 + 제외·품질·GPB)
python3 scripts/test_classics_engine.py     # 고서 파이프라인 (카탈로그·산출물·페이지·큐)
```
