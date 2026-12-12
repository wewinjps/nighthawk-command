# 공식 SNS 발행 API 연결 (2026-12-13)

유튜브·핀터레스트·인스타그램에 **공식 API로만** 무인 발행하기 위한 연결 기록. 비공식 크롤링·매크로·세션 쿠키 복제는 쓰지 않는다. 키는 `vault`와 `GitHub Secrets`에만 있고 저장소에는 이름만 있다.

## 1. 유튜브 — 연결 완료 (실업로드 검증)

| 항목 | 값 |
| --- | --- |
| Google 계정 | `wewinjps@gmail.com` (표시 이름 Studio Haebom) |
| Cloud 프로젝트 | `Default Gemini Project` · `gen-lang-client-0665999849` |
| API | YouTube Data API v3 — **사용 설정 완료** |
| OAuth 동의화면 | 앱 이름 `MoneyArchiveLab`, External, 게시 상태 **테스트 중**, 테스트 사용자 `wewinjps@gmail.com` |
| OAuth 클라이언트 | `nighthawk-youtube-playground` (웹 애플리케이션), 리디렉션 `https://developers.google.com/oauthplayground` |
| 클라이언트 ID | `621484276433-nspcndddvi00v9t6auoqs9cj8t30giq8.apps.googleusercontent.com` |
| 스코프 | `youtube.upload`, `youtube.readonly` |
| 대상 채널 | **Haebom Studio** `UC1aFEGEGIhqMEPNaHsW4egg` |
| Secrets | `YOUTUBE_CLIENT_ID` · `YOUTUBE_CLIENT_SECRET` · `YOUTUBE_REFRESH_TOKEN` (등록 완료) |
| vault | `YOUTUBE_CLIENT_SECRET` · `YOUTUBE_REFRESH_TOKEN` |

검증(2026-12-13):
- refresh token → access token 재발급 200, `scope` = youtube.upload + youtube.readonly
- `channels?mine=true` → Haebom Studio, 영상 31개
- 실제 업로드 3회 성공(요청한 공개범위 그대로 반영: `private`→비공개, `unlisted`→일부공개)
- `videos.update`/`videos.delete`는 **403 insufficient scopes** — `youtube.upload`만으로는 공개상태 변경·삭제 불가. 필요하면 `https://www.googleapis.com/auth/youtube` 추가 동의 1회.

한계(확인된 사실):
- 앱이 `테스트 중`이라 **refresh token 7일 만료**(토큰 응답 `refresh_token_expires_in: 604799`). 7일마다 재승인 1회 필요.
- 영구화하려면 앱 게시가 필요한데, 게시하려면 브랜딩(로고·홈페이지·개인정보처리방침·**소유 도메인 인증**)이 필요하다. 현재 계정에 인증 가능한 도메인이 없다.
- 업로드 영상이 무조건 비공개로 고정되는 현상은 **없었다**(unlisted 요청이 그대로 unlisted).

## 2. 핀터레스트 — 앱 생성 완료 · 심사 대기

| 항목 | 값 |
| --- | --- |
| 개발자 계정 | `MoneyArchiveLab` (비즈니스 계정, 이메일 인증 완료) |
| 앱 | `MoneyArchiveLab Pin API` · **App ID 1654146** |
| 상태 | **Trial 액세스 대기 중** (검토 전), 앱 보안 비밀번호·리디렉션 URI는 승인 후 사용 가능 |
| 신청 유형 | 개인 API 액세스(개인용 단일 사용), 사용 사례: 핀 만들기 및 일정, 독자: 크리에이터 |
| 개인정보처리방침 | `https://wewinjps.github.io/nighthawk-command/privacy.html` |
| 실측 결과 | 토큰 생성은 되지만 `/v5/user_account`·`/v5/boards` → **401** `Your application consumer type is not supported` = 승인 전에는 API 호출 불가 |

필요한 것: Pinterest의 Trial/Standard 액세스 심사 통과. 표준 핀이 **다른 사용자에게도 보이려면 Standard 액세스**가 필요하고, Trial은 작성자 본인에게만 보인다.

## 3. 인스타그램 — 계정 전제 미충족

| 항목 | 값 |
| --- | --- |
| 현재 인스타 | `ps._.1982` (Ps Jang, 팔로워 1,286, 링크 litt.ly/moneyarchivelab) — **프로페셔널(비즈니스/크리에이터) 계정 아님**(카테고리 표기 없음) |
| Facebook | `Ps Jang` 로그인됨, 페이지 존재 |
| Meta 개발자 | `developers.facebook.com/apps` 접근 시 개발자 홈으로 돌아감 = **개발자 등록/앱 없음** |
| 게시 요건 | 인스타 **프로페셔널 계정** + **Facebook 페이지 연결** + Meta 앱 + `instagram_content_publish` (앱 개발 모드에서는 앱 역할 보유 계정만 게시 가능) |

결정이 필요한 것: 어느 인스타 계정을 발행 대상으로 삼을지. 개인 `ps._.1982`를 프로페셔널로 전환하는 것과, 2026-12-11 방침대로 홍보용 부계정을 새로 만들어 프로페셔널+페이지 연결하는 것은 결과가 다르다.

## 4. 코드

`scripts/social_publish.py`

```
python3 scripts/social_publish.py --status
python3 scripts/social_publish.py --youtube v.mp4 --title "제목" --desc "설명" --privacy private|unlisted|public
python3 scripts/social_publish.py --pinterest --board-id <id> --image <url> --title "핀" --link <url>
python3 scripts/social_publish.py --instagram --image <url> --caption "문구"
```

## 5. 남은 한 가지 — Actions env 등록

`.github/workflows/autopilot.yml`의 `env:` 블록에 아래를 넣어야 Actions 회차에서 위 스크립트가 키를 본다. 이 저장소에 연결된 GitHub App에는 `workflows` 쓰기 권한이 없어(그리고 CI PAT에도 해당 권한이 없어) 푸시가 거부됐다. **workflows 권한이 있는 사람이 한 번 추가해야 한다.**

```yaml
  YOUTUBE_CLIENT_ID: ${{ secrets.YOUTUBE_CLIENT_ID }}
  YOUTUBE_CLIENT_SECRET: ${{ secrets.YOUTUBE_CLIENT_SECRET }}
  YOUTUBE_REFRESH_TOKEN: ${{ secrets.YOUTUBE_REFRESH_TOKEN }}
  PINTEREST_ACCESS_TOKEN: ${{ secrets.PINTEREST_ACCESS_TOKEN }}
  PINTEREST_REFRESH_TOKEN: ${{ secrets.PINTEREST_REFRESH_TOKEN }}
  PINTEREST_CLIENT_ID: ${{ secrets.PINTEREST_CLIENT_ID }}
  PINTEREST_CLIENT_SECRET: ${{ secrets.PINTEREST_CLIENT_SECRET }}
  META_ACCESS_TOKEN: ${{ secrets.META_ACCESS_TOKEN }}
  IG_USER_ID: ${{ secrets.IG_USER_ID }}
```

유튜브 3종은 Secrets에 이미 등록돼 있어, 위 3줄만 들어가면 그 즉시 무인 업로드가 돈다.
