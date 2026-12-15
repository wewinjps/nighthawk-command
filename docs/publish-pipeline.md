# 외부 발행 파이프 점검표 (2026-12-15)

나이트호크가 만든 글·영상이 **실제로 외부 사이트에 올라갔는지**를 회차마다 확인하는 기준.
"회차가 돌았다"와 "물건이 나갔다"는 다르다. 2026-12-15 대표 지적
("뭔가 하는 양이 적다? 실질적 올린 양이 왜 이렇게 적지?") 뒤에 만든 점검표다.

## 자동 지표

| 파일 | 필드 | 뜻 |
|---|---|---|
| `data/pipeline-health.json` | `alerts` | 비어 있지 않으면 파이프 정체. 1시간 감시(`check.sh`)가 이 값을 보고 깨어난다 |
| ″ | `external.ready_channels` / `sent_today_total` | 키가 연결돼 실제로 나갈 수 있는 채널 / 오늘 나간 건수 |
| ″ | `channels.<키>.sent_today` / `last_error` / `cap` | 채널별 오늘 건수·마지막 실패 사유·하루 상한 |
| ″ | `files.results_ledger.updated_at` / `age_min` / `today_count` | 원장 신선도(90분 초과면 stale) |
| `data/results-ledger.json` | `updated_at`, `today_count`, `items_today` | 가입한 외부 사이트에 실제로 올라간 것만 센 실적 |
| `data/publish-adapters.json` | `ready`, `adapters[].ready/auto/missing` | 어댑터 준비 수·자동 업로드 여부·빠진 키 이름 |
| `data/external-publish.json` | `days.{YYYY-MM-DD}.{채널}` | 채널별 오늘 실제 발행 건수(성공만) |
| `data/platform-rate-guard.json` | `days.{날짜}.{채널}.items[]` | 모든 실제 발행의 URL·시각·지문(가장 빠짐없는 원천) |

## 파이프가 "붙었는데 안 도는" 흔한 원인 4가지

1. **Secrets 에는 있는데 워크플로 `env:` 에 이름이 없다** → 러너에서 늘 빈 값. (2026-12-15 Telegraph 가 정확히 이 상태였다. `٭Autopilot` env 목록에 이름이 없으면 값은 절대 프로세스에 도달하지 않는다.)
2. **한도 계산이 '회차당 1건'과 '하루 상한'을 같은 변수로 씀** → 한 번 보내면 그날 내내 건너뛴다. (external_publish 에서 분리함)
3. **원장 생성 스크립트가 워크플로에 없다** → 로컬에서 손으로 돌린 시점에 멈춘다. (지금은 finalize 가 매 회차 실행)
4. **피드 항목에 본문이 없음** → RSS 자동수입형 채널(DEV.to)이 전부 `failed` 로 버린다. (feed.xml/atom.xml/feed.json 에 요약 추가)

## 확인 순서 (사람이 볼 때)

```bash
gh run list -R wewinjps/nighthawk-command -L 3                     # 회차 돌았나
gh run view <run-id> -R wewinjps/nighthawk-command --log | grep "외부 발행"   # 채널별 사유
curl -s https://wewinjps.github.io/nighthawk-command/data/pipeline-health.json | python3 -m json.tool
```

## 채널 현황 (2026-12-15 기준)

| 채널 | 방식 | 상태 |
|---|---|---|
| Telegraph | 공식 API(무료·무키 가입) | **가동** 하루 5건 상한 · 20분 간격 |
| GitHub Pages·피드·IndexNow | 무키 | 가동 |
| Blogger | mail-to-blogger + 피드 확인 | 가동(오늘 2건) |
| Instagram·Facebook·YouTube | Meta/Google 공식 API | 가동 |
| DEV.to | RSS 자동수입(무키) | 수입 실패 원인 수정, 다음 수입 주기에 확인 |
| Hashnode | GraphQL API | **막힘** — 2026-05-13부터 API 는 Pro($5/월) 전용. 무료 플랜엔 API 없음 |
| Pinterest | v5 API | **막힘** — 앱 생성+OAuth 토큰(표준 접근 심사) 필요 |
| Threads | Graph API | 대기 — `THREADS_ACCESS_TOKEN` 없음 |
| Cloudflare Pages | API | 대기 — `CLOUDFLARE_API_TOKEN`·`ACCOUNT_ID` 없음 |
