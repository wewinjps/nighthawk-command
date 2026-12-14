# SNS 채널 연결 실측 — 페이스북 · 스레드 · 유튜브 4채널 (2026-12-13)

공식 API 만 쓴다. 로그인·매크로·세션 쿠키 복제 없음. 키는 `vault`와 `GitHub Secrets` 에만 있고 저장소에는 이름만 있다.
**피클 앱·AI 비서·친추/추천코드 홍보는 생성도 발행도 하지 않는다**(`scripts/content_policy.py`, `security_gate.promo_blocked`).

---

## 1. 페이스북 페이지 — 연결 완료 (실게시 가능)

| 항목 | 값 |
| --- | --- |
| 페이지 | **머니아카이브랩** · `1507113559152434` (팔로워 0) |
| 앱 | `MoneyArchiveLab Publisher` · App ID `1541301931292530` |
| 토큰 | 시스템 사용자 `nighthawk-publisher`(`122100462411579970`) — **만료 없음** |
| 스코프(실측) | `pages_show_list` · `instagram_basic` · `instagram_content_publish` · `pages_read_engagement` · **`pages_manage_posts`** · `public_profile` |
| 저장 위치 | vault `META_ACCESS_TOKEN` · GitHub Secrets `META_ACCESS_TOKEN` · `FACEBOOK_PAGE_ID` |

**막혀 있던 원인과 해결(2026-12-13)**
- 기존 토큰에 `pages_manage_posts` 가 없어 `POST /{page}/feed` 가 `(#200)` 으로 거부됐다.
  (Graph 메시지: "posting to a page requires both pages_read_engagement and pages_manage_posts")
- Meta 개발자 콘솔 → 앱 → 이용 사례에 **「페이지의 모든 부분 관리」** 를 추가하고 `pages_manage_posts` 를 **표준 액세스**로 추가(심사 불필요).
- Business 설정 → 시스템 사용자 → **토큰 재발급**(위 스코프 5개 유지 + pages_manage_posts). 이후 Instagram(`hamster.711739`) 도 같은 토큰으로 정상.

**검증(실호출)**
- `POST /1507113559152434/feed` + `published=false` → **200** `1507113559152434_122098638225581643` (관리자 전용 초안) → 즉시 **삭제 200**. 공개 피드에는 아무 것도 올리지 않았다.
- `GET /{page}?fields=name` → 200. `GET /{page}/feed` 는 `#10`(pages_read_engagement **고급** 액세스 필요) — **읽기는 안 되고 쓰기는 된다**. 카드 발행에는 영향 없음.

**코드**
```
python3 scripts/social_publish.py --facebook --message "문구" --link https://... [--image https://...]
python3 scripts/social_crosspost.py --status      # 준비 상태·후보 수
python3 scripts/social_crosspost.py --dry-run     # 카드만 만들고 게시 안 함
python3 scripts/social_crosspost.py --live        # GitHub Actions 안에서만 실제 게시
```

---

## 2. 스레드(Threads) — 앱 준비 완료 · **계정 동의 1단계 남음**

| 항목 | 값 |
| --- | --- |
| 대상 계정 | `@hamster.711739` (Instagram 비즈니스 계정과 같은 사람의 Threads) |
| Threads 앱 ID | `1503059968464665` (`MoneyArchiveLab Publisher` 의 Threads 앱) |
| 앱 시크릿 | vault `THREADS_APP_SECRET` (대시보드에서 vault 로 직접 캡처) |
| 권한 | `threads_basic`(테스트 준비 완료) + `threads_content_publish`(추가 완료) |
| 리디렉션 콜백 URL | `https://wewinjps.github.io/nighthawk-command/privacy.html` (저장 완료) |

**실측 결과(막힌 지점, 정확한 문구)**
```
GET https://threads.net/oauth/authorize?client_id=1503059968464665&redirect_uri=…&scope=threads_basic,threads_content_publish&response_type=code
→ 1349245 "Invalid Request: The user has not accepted the invite to test the app."
```
= **앱이 개발 모드라, 대상 Threads 계정이 'Threads 테스터' 초대를 수락해야** 토큰이 나온다.

**남은 1단계(사람이 해야 하는 일)**
1. 개발자 콘솔 → 앱 → **앱 역할 → Threads 테스터** 에 대상 계정의 Facebook 개발자 계정을 추가(초대 발송).
2. 그 계정의 Threads 앱에서 **초대 수락**.
3. 그 뒤 개발자 콘솔 → Threads 이용 사례 → 설정 → **사용자 토큰 생성기** 에서 장기 토큰(60일)을 한 번에 발급 →
   `vault capture-secret THREADS_ACCESS_TOKEN --click <생성 버튼>` → GitHub Secrets 등록 → `scripts/social_crosspost.py --status` 가 `ready: true` 로 바뀐다.

> ⚠️ 개인 Threads(`ps._.1982`)를 테스터로 넣으면 그 계정으로 토큰이 나온다 — **대상은 `@hamster.711739` 의 Threads** 여야 한다.
> 누가 어느 계정인지 확정되지 않아 초대는 보내지 않았다(계정 선택은 대표 몫).

**코드**: `social_publish.threads_publish()` (컨테이너 → 12초 대기 → `threads_publish`), `threads_probe()`. 토큰이 들어오면 위 `social_crosspost.py` 가 그대로 돌아간다.

---

## 3. 유튜브 4채널 — 채널별 컨셉 엔진 완성 · 토큰 1/4

| 채널 | 채널 ID | 계정 | 토큰 env | 현재 |
| --- | --- | --- | --- | --- |
| **Haebom Studio** (`@haebom.studio`) | `UC1aFEGEGIhqMEPNaHsW4egg` | wewinjps@gmail.com | `YOUTUBE_REFRESH_TOKEN` | **연결됨** (구독 2 · 영상 32) |
| **해피트리Music** (`@해피트리music`) | `UC4cQt1L8MTdHUtU_gUlVC1g` | wewinjps100458@gmail.com | `YOUTUBE_REFRESH_TOKEN_HAPPYTREE` | **토큰 없음** |
| **Elysian Healing Music** (`@elysian1004music`) | `UCJdK5nlAcw4nQr6YFQuXjeQ` | vudtpvudtp@naver.com | `YOUTUBE_REFRESH_TOKEN_ELYSIAN` | **토큰 없음** |
| **마음백과** (`@maeumbaekgwa`) | `UCG81Uwh3Yx_fMdt6AdCYqmw` | wewinjps1@gmail.com | `YOUTUBE_REFRESH_TOKEN_MAEUM` | **토큰 없음** |

- `channels?mine=true` 실측: 현재 refresh token 은 **Haebom Studio 한 채널만** 돌려준다(같은 계정의 브랜드 채널이 아니라 **각자 다른 Google 계정**).
- 그래서 나머지 3채널은 **각 계정으로 OAuth 동의 1회** → refresh token 을 위 env 로 넣어야 한다(클라이언트는 같은 것 사용: `621484276433-…apps.googleusercontent.com`).
- 7일 만료 문제(테스트 모드)는 그대로다 — 7일마다 재승인 1회.

**채널별 컨셉 규칙** — `data/youtube-channels.json`
| 채널 | 컨셉 | 색/폰트 | 오디오 | 문안 |
| --- | --- | --- | --- | --- |
| Haebom Studio | 글로벌 TOP50 재테크·생산성·AI 도구 숏폼 | 짙은 초록 · 나눔고딕 | soft_focus (패드+저역 펄스) | 생산성·AI·고정비 4편 |
| 해피트리Music | 수면·집중·명상 앰비언트/로파이 | 밤색 남색 · 나눔고딕 | ambient_night (화음 패드+벨+노이즈 베드) | 밤·숨·집중 4편 |
| Elysian | 영문 글로벌 감성·자기계발 | 자주/로즈골드 · IBM Plex | lofi_piano (아르페지오+패드) | 영문 4편 |
| 마음백과 | 심리·인간관계·위로 | 갈색/베이지 · 나눔고딕 | warm_calm (패드+벨) | 진단·치료 단정 없는 4편 |

**생성·검증 규칙(업로드 전 전부 통과해야 함)** — `scripts/yt_channels.py`
1. **번들 폰트**: `assets/fonts/` 의 실제 한글 TTF 4종(나눔고딕 Bold/Regular, IBM Plex Sans KR Bold/Regular). OS 폰트 대체 없음 → 없으면 중단.
2. **글자 커버리지**: fontTools cmap 으로 문안의 모든 글자가 폰트에 있는지 확인(두부 □ 차단).
3. **글자 픽셀**: 글자만 뺀 배경 이미지와 픽셀 비교 → 텍스트 면적 **0.5% 이상**(빈 슬라이드 차단).
4. **오디오**: numpy 로 화음·멜로디·노이즈 베드를 합성(무음 금지) → ffprobe aac 스트림 + volumedetect 피크 > -30dB·평균 > -50dB.
5. **영상**: h264 1080×1920 · 15~61초 · **인코딩된 프레임에서도 글자 픽셀 0.4% 이상**.
6. **문안**: content_policy(피클·AI비서·친추 금지) + security_gate(개인정보·실명) + TOP50(해당 채널).

**실측(2026-12-13, dry-run 4편 생성)**
```
[yt] haebom_studio 생성·검증 통과 — 20.0초, 글자 [0.0183, 0.0164, 0.0207, 0.0159], 오디오 {'mean_db': -24.3, 'max_db': -10.4}
[yt] happytree_music 생성·검증 통과 — 20.0초, 글자 [0.0184, 0.0135, 0.0191, 0.0207], 오디오 {'mean_db': -17.9, 'max_db': -3.3}
[yt] elysian 생성·검증 통과 — 20.0초, 글자 [0.017, 0.0221, 0.0245, 0.0264], 오디오 {'mean_db': -18.9, 'max_db': -4.5}
[yt] maeum 생성·검증 통과 — 20.0초, 글자 [0.017, 0.0326, 0.0184, 0.0179], 오디오 {'mean_db': -23.0, 'max_db': -8.5}
```

**실행**
```
python3 scripts/yt_channels.py --fonts            # 번들 폰트 커버리지
python3 scripts/yt_channels.py --status           # 채널별 토큰·연결 실측 → data/youtube-channels-status.json
python3 scripts/yt_channels.py --dry-run --all    # 4채널 생성+검증(업로드 없음)
python3 scripts/yt_channels.py --live --channel happytree_music
```
GitHub Actions: `.github/workflows/yt-channels.yml` (12:30 / 19:00 / 21:30 KST 3회).
**업로드 스위치**: 저장소 변수 `YT4_LIVE=true` **그리고** `data/social-upload-pause.json` 없음 — 둘 다여야 실제 업로드, 아니면 검증만.

---

## 4. 틱톡 — 「단가헌터 · PRICE HUNT」 표준 (2026-12-14 확정)

생필품 **단가 비교** 전문 채널. 컨셉 한 줄: **"같은 돈 내고 3배 손해 보지 마세요"**. 브랜드색은 노랑 `#FFD400` + 검정.

| 항목 | 값 |
| --- | --- |
| 계정 | `@dangahunter_kr` — 2026-12-14 20:37 `@user4879720395752` 에서 변경 완료 (LINE `wewinjps` 로그인, 웹은 TikTok Studio 로 운영) |
| 아이디 변경 제한 | 틱톡 정책상 **30일에 1회** — 다음 변경 가능일 **2027-01-13경** |
| 선점된 핸들 | `@dangahunter` 는 타 계정(「단가사냥꾼」, 같은 단가 비교 컨셉·팔로워 48)이 사용 중 → `dangahunter_kr` 선택 |
| 계정 유형 | **개인 계정(2026-12-14 기준)**. 무료 비즈니스 계정 전환과 프로필 웹사이트(클릭) 링크는 **틱톡 앱에서만** 가능 — 데스크톱 `tiktok.com/setting` 에는 계정 유형 항목이 없고, 웹사이트 필드도 앱 전용 |
| 표시 이름 | 2026-12-18 쿨다운 뒤 `단가헌터 · PriceCut` 로 변경(그 전에는 기존 이름 유지) |
| 소개글 | `같은 돈 내고 3배 손해 보지 마세요 🏷️ 최저 단가·직구 링크 👇` / `litt.ly/moneyarchivelab` / `쿠팡파트너스 수수료 받습니다` (77/80자) |
| 프로필 표지 | `deliverables/tiktok-dangahunter/profile-cover.png` (1080×1080, 영수증·바코드·가격표) |
| 쿠팡파트너스 채널 | 2026-12-14 `내 정보 관리 → 웹사이트 목록` 에서 옛 `@user4879720395752` 삭제 · `https://www.tiktok.com/@dangahunter_kr` 추가(스크린샷 첨부) 후 저장 완료 |
| 1호 | <https://www.tiktok.com/@dangahunter_kr/video/7719117486024609044> (29.6초 · 1080×1920 · 2026-12-14 20:18) |

**남은 앱 작업 (대표님 폰, 2026-12-14 부터 대기)**
1. 프로필 → ☰ → 설정 및 개인 정보 → **계정** → **비즈니스 계정으로 전환** → 카테고리 쇼핑·소매(또는 미디어)
2. 프로필 편집 → **웹사이트** 칸에 `https://litt.ly/moneyarchivelab` (`https://` 포함 — 빼면 글자로만 저장됨)
3. 2026-12-18 이후 표시 이름을 `단가헌터 · PriceCut` 로 변경

**영상 골격 (매 회차 20~30초, 9:16 1080×1920)**
1. **0~4초 훅** — 결론부터. "같은 주방세제, 1L 값 2배" 처럼 단위와 배수를 한 문장에, 숫자 2개를 화면에 동시에 띄운다.
2. **4~7초 공식** — `단가 = 가격 ÷ 용량` 한 장.
3. **7~19초 사례 2개** — 실제 판매처 화면 가격 + 단가 표. 최저 단가 행은 노랑 하이라이트 + `최저 단가` 배지.
4. **19~23초 규칙** — `1L당 · 100g당 · 1개당` 칩 3개로 마무리 규칙 제시.
5. **23~28초 CTA** — 프로필 링크(`litt.ly/moneyarchivelab`) + 공정위 대가성 고지 + 가격 기준일.
6. **28~30초 엔드카드** — 워드마크 + "1L당 · 100g당 · 1개당".

**지키는 규칙**
- 가격은 **판매처 화면에서 직접 읽은 값만** 쓴다. 확인하지 못한 값은 화면에 `YYYY.MM.DD 쿠팡 표시가 기준` 과 `지금은 다를 수 있음`을 함께 적는다.
- **같은 단위·같은 카테고리끼리만** 비교한다(주방세제 vs 주방세제). 다른 상품군을 섞어 "N배"라고 말하지 않는다.
- 정가·할인율이 아니라 **단가**로 결론 낸다. 할인율이 높은데 단가가 비싼 사례가 가장 좋은 첫 소재다.
- 대가성 고지(쿠팡파트너스)는 **영상 자막 · 설명란 · 소개글 3곳 모두**에 넣는다.
- 내레이션은 `edge-tts` 의 `ko-KR-HyunsuMultilingualNeural`(pitch -2Hz, 장면마다 rate -12~0%) 을 쓰고, 대본은 `scripts/human_voice.py` 가 입말로 다시 쓴다. **기계식 TTS 금지**(문장부호마다 1초씩 비우는 InJoon 낭독은 2026-12-15 폐기). 배경음은 생성 음원을 -20dB 이하로 깔고 음성에 리미터를 건다.
- 렌더 뒤 **프레임을 캡처해 자막 겹침·잘림을 눈으로 검수**한 다음 올린다.

**제작 파이프라인** — `deliverables/tiktok-dangahunter/build/`
```
python3 build/tts.py                      # 내레이션 6줄 + 길이 JSON
python3 build/render.py                   # PIL 프레임 → ffmpeg (video-silent.mp4)
ffmpeg … adelay+amix+loudnorm …           # 음성·BGM 믹스 → dangahunter-ep01.mp4
```
표지 재생성: `python3 build/make_cover_final.py` → `deliverables/tiktok-dangahunter/profile-cover.png`

**채널 정리 이력** — 2026-12-14 이전 게시물 1건(`video/7718089949819522325`)은 새 컨셉 시작 전 삭제(원본 mp4는 `downloads/` 에 보관, 30일 내 활동 센터에서 복원 가능).

---

## 5. 안전장치(공통)

- `data/social-upload-pause.json` 이 있으면 인스타·유튜브·페이스북·스레드 **모두 게시 중지**(생성·검증은 계속).
- 하루 상한 `scripts/platform_rate_guard.py`: 인스타 2 · 유튜브(채널별) 1 · 페이스북 4 · 스레드 4 · 핀터레스트 3 · 틱톡 3, 같은 문구 복사 금지.
- 실게시는 GitHub Actions 안에서만(러너 밖 실행은 자동 차단).

---

## 5. 유튜브 4채널 역할·마음백과 판매 연동·인스타 부계정 규칙 (2026-12-14)

역할 고정과 실행 규칙은 [youtube-4channels-roles.md](youtube-4channels-roles.md) 가 단일 문서다.
요약: Haebom=공모전 전용 · 해피트리=수면 롱폼+쇼츠 · ELYSIAN=3~4분 창작곡 롱폼+쇼츠 · 마음백과=1분 생활심리/명저 → 도서·전자책 즉시 구매(영상 CTA+설명란+고정 댓글).
인스타는 부계정 `@hamster.711739` 만 쓰고(개인 계정 금지), 상품은 `scripts/ig_reels.py` 로 카드형 12초 릴스를 만든다. 하루 상한 2건을 넘기면 게시하지 않고 `data/ig-reels-queue.json` 1순위로 대기한다.
