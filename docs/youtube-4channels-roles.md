# 유튜브 4채널 역할 고정 · 마음백과 판매 연동 · 인스타 부계정 릴스 규칙

2026-12-14 대표 지시(19:58)를 저장소에 영구 반영했고, **2026-12-21 대표 지시(#56929·#56947·#56952)로
음악 통합(해피트리Music)과 실버버튼 도전 채널(Elysian 개편)을 반영**했다. 코드는 이 문서의 규칙을 기준으로 돈다.

## 1. 채널 역할 (고정 · 2026-12-21 개편)

| 채널 | 핸들 | 계정 | 역할 | 오늘부터의 실행 규칙 |
| --- | --- | --- | --- | --- |
| **Haebom Studio** | `@haebom.studio` | wewinjps@gmail.com | **공모전 출품작 전용** | 공모전·해커톤 제출 영상만 올린다. 일상 콘텐츠·쇼츠 정기 발행 없음. `contest_only: true` |
| **해피트리Music** | `@해피트리music` | wewinjps100458@gmail.com | **음악 전량 통합** — 수면·명상·힐링 앰비언트/로파이 롱폼 + 3~4분 트렌디 창작곡(롱폼) + 훅 쇼츠 + 리릭 비디오 | 30분 트랙 × 6 = 3시간 재생목록 + `scripts/song_video.py`(3~4분 창작곡 롱폼 + 같은 곡 훅 쇼츠) + `scripts/lyric_video.py`(리릭 비디오). 곡은 `music` 명령으로 100% 새로 생성 |
| **Elysian** (YouTube 표시 이름은 Elysian Healing Music) | `@elysian1004music` | vudtpvudtp@naver.com | **실버버튼(10만 구독자) 도전 — 글로벌 AI 반전·미스터리 & 임팩트 숏폼** | 25~40초 · 영문 메인 + 다국어 자막(en·ko·ja·es) · 첫 3초 강한 시각 후킹 + 7비트 클리프행어/반전 루프 + 구독 유도 CTA. `impact_mystery_7beat` 문안을 `mystery_impact` 스타일로 렌더 |
| **마음백과** | `@maeumbaekgwa` | wewinjps1@gmail.com | **1분 생활심리·명저 인사이트 → 도서·전자책 즉시 구매 연동** | 영상 CTA 장면 + 설명란 + 고정 댓글이 **같은 구매 링크**를 쓴다 |

채널별 컨셉·색·폰트·오디오·문안 규칙·주간 슬롯의 단일 출처는 `data/youtube-channels.json` 이고, 이 문서의 표는 요약이다.

### 1.1 Elysian — 실버버튼 도전 포맷 (`impact_mystery_7beat`)

- **길이** 25~40초 (7비트 × 약 4초, 내레이션 길이에 맞춰 자동).
- **7비트 구조**: ① HOOK(첫 3초 — 결론의 절반을 화면에 먼저 던지는 시각 후킹) → ②~⑤ 비트 1~4(사건 전개) → ⑥ TWIST(반전) → ⑦ PART 2? (첫 장면으로 되돌아가는 클리프행어 루프 + 구독 CTA).
- **언어**: 화면 메인은 영문(`head`·`sub`·`say`), 자막 트랙은 en·ko·ja·es 4개(장면마다 `ko`·`ja`·`es` 번역 줄), 제목·설명 현지화도 ko·ja·es.
- **렌더 스타일**: `reel_style.py` 프리셋 `mystery_impact` — HUD 스캔라인 배경, 0.18초 반전 컷(슬라이드·와이프), 하단 자막 띠 팝, '톡' 틱 효과음, 모션 1.42배.
- **소리**: 영문 신경망 음성(en-US-AndrewNeural) 내레이션 + 합성 BGM 고정 분위기(`audio.mood: motivation_emotional`).
- **주간 슬롯**: 매일 19:00 KST, 월~일 7개 케이스(`weekly_slots`: photo/camera · clock/time · night bus · building/elevator · voice/message · found object · weekly twist recap).
- **AI 생성물 공개**: 업로드 시 YouTube Data API `status.containsSyntheticMedia: True` 를 항상 보낸다(아래 6절).

### 1.2 해피트리Music — 음악 전량 통합

- 수면·명상·힐링 앰비언트/로파이 롱폼(30분 트랙 × 6 = 3 Hours 재생목록) + 숏폼(`ht-01~04`, `ht-05~08`).
- **3~4분 트렌디 창작곡 롱폼 + 같은 곡 훅 쇼츠** (`song` 블록: 180~240초, 훅 쇼츠 30초) — `scripts/song_video.py` (기본 프로필 `happytree_music`).
- **리릭 비디오** — `scripts/lyric_video.py --channel happytree_music` (채널 설정의 `lyric_video.preset: glass_soft` · `pattern: glass` 를 자동으로 빌린다).
- **주간 슬롯**: 매일 21:30 KST — 월/금 30분 앰비언트 롱폼, 화/일 앰비언트 숏폼, 수/토 창작곡 롱폼(+훅 쇼츠), 목 리릭 비디오.

## 2. 마음백과 — 책·전자책이 영상에서 바로 팔리게

대표 지시: *"맘페카 같은 경우에는 책하고 연동해서 바로 판매도 이루어질 수 있게끔 설계를 해야 되겠지."*

한 편이 완성되는 조건(코드로 강제):

1. **영상 안 CTA 장면** — `book_shorts.build_script()` 가 `kind: "cta"` 장면을 한 장 더 넣고, `render_book_slide()` 가 책 카드·구매 장면에 **금색 구매 버튼**(`지금 구매 ↓ 설명란 · 고정 댓글`)을 그린다.
2. **설명란** — `_book_cta()` 가 ①자체 전자책 바로 구매(있으면) ②책 구입·목록(리틀리) ③쿠팡 도서 검색 ④제휴 고지 순으로 넣는다.
3. **고정 댓글** — `book_comment()` 가 설명란과 **같은 링크**를 댓글창에 남긴다(인스타·틱톡은 캡션 링크가 안 눌리므로 첫 댓글이 동선).
4. **책별 링크** — `data/book-bank.json` 의 `ebook` 블록이 그 책의 자체 전자책 상품을 가리킨다. 지금 연결된 것: `bk-shortlife`(세네카) → `ct-seneca`(인생은 왜 이렇게 짧은가 완역, 9,900원, `https://ctee.kr/item/store/122043`). 나머지 책은 `shop.html` 전체 목록으로 보낸다.
5. **제휴 고지** — 쿠팡 도서 검색 링크는 제휴이며, 고지 문구가 설명란·댓글에 고정으로 들어간다.

## 3. 해피트리Music — 창작곡·리릭 비디오 저작권·상업화

- **곡 생성 경로**: `music` 명령(자체 생성 모델). 외부 음원·샘플·커버를 쓰지 않으므로 유튜브 Content ID·저작권 클레임 대상이 없다.
- **권리**: 생성된 곡은 대표(사용자)가 채널 운영 목적으로 자유롭게 쓰고 **상업화(광고 수익·유료 판매·OST 사용)** 할 수 있다. 곡마다 생성 프롬프트·가사·파일을 `deliverables/` 에 남겨 제작 이력을 증빙한다.
- **하지 않는 것**: 스톡 음원 사이트에 음원 자체를 재판매(재라이선스)하는 행위. 생성 서비스 약관상 재판매 조항을 확인하기 전까지 보류한다. (지금 파는 것은 **영상·음원 파일이 아니라 채널 콘텐츠와 광고 수익**이다.)
- **영상**: `scripts/song_video.py` — 생성 이미지 + 천천히 움직이는 카메라 + 타이틀/엔드 카드, 오디오는 `loudnorm(-14 LUFS, TP -1dB)` 통과. 롱폼 1920×1080, 쇼츠 1080×1920(훅 32초). 리릭 비디오는 `scripts/lyric_video.py`(단어별 강조 + 박자 펄스).

## 4. 해피트리Music — 롱폼 파이프라인

`scripts/longform_ambient.py`

```
python3 scripts/longform_ambient.py --minutes 30 \
  --title "3 AM Rain — Sleep in 30 Minutes" --style ambient_night --out <폴더>
```

- 5분 베드를 서로 다른 시드로 합성 → 2초 크로스페이드로 30분 연결(끊김 0).
- 화면은 2400×1350 그림을 아주 느리게 훑는 crop 이동(정지 영상 아님). 5분 조각으로 인코딩 후 concat — 한 번에 30분을 인코딩하면 프로세스가 죽는 것을 실측으로 확인했다.
- 30분 트랙 6편이 모이면 `3 Hours Rain` 재생목록으로 묶는다. 쇼츠는 기존 `scripts/yt_channels.py` 라인이 계속 담당한다.

## 5. 인스타 부계정 `@hamster.711739` — 고급 카드형 릴스

- **개인 계정 `@ps._.1982` 는 손대지 않는다.** 부계정만 쓴다.
- **형식**: `scripts/ig_reels.py` — 검정·금색 팔레트, 얇은 선, 큰 제목 한 줄, 작은 정보 한 줄. 4장면(훅 → 이유 → 가격 → 프로필 링크) 12초, 자체 생성 BGM.
- **대상 상품**: `deals.html` 카드 id(쿠팡 파트너스 단축 링크). 예: `dk07` 스타벅스 홀빈 8,510원.
- **고지**: 화면 하단 + 캡션에 `쿠팡파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.` 고정.
- **발행**: `social_publish.instagram_publish_reel(video_url, caption, comment)` — 영상은 저장소 Pages 의 공개 URL 이어야 한다(`reels/` 폴더에 올리고 push → `https://wewinjps.github.io/nighthawk-command/reels/<파일>`).
- **상한**: 인스타 하루 2건(`data/platform-rate-guard.json`). 상한에 걸리면 실제 게시하지 않고 **다음 슬롯 1순위**로 대기열(`data/ig-reels-queue.json`)에 넣는다.

## 6. 업로드 컴플라이언스 (2026-12-21 #56974)

### 6.1 AI 생성물 공개 — `status.containsSyntheticMedia: True`

- YouTube Data API v3 `videos.insert` 의 `status.containsSyntheticMedia`(Altered or Synthetic content 공개,
  2024-10-30 추가 · `part=snippet,status` 에 status 포함)를 **모든 업로드에 True 로 보낸다**.
  우리 영상은 전부 AI 생성·합성물이다(자동 문안 · TTS 음성 · 합성 BGM · 생성 이미지).
- 구현: `scripts/social_publish.youtube_upload(..., contains_synthetic_media=True)` 가
  `status: {privacyStatus, selfDeclaredMadeForKids, containsSyntheticMedia}` 를 만든다.
  호출부(`yt_channels.publish`, `social_dispatch` 2곳, `maeum_queue.process`, `publish_adapters.youtube`)도 True 를 명시한다.
- API 가 이 필드를 400 으로 거부하면 그 필드만 빼고 한 번 더 시도하고 `synthetic_media_flag: "rejected_by_api"` 로 기록한다(조용히 사라지지 않음).
- 쓰기 응답이 돌려주는 `status.containsSyntheticMedia` 를 `contains_synthetic_media` 로 발행 장부·결과에 남긴다.
- 자체 점검: `scripts/test_yt_compliance.py`.

### 6.2 반복성·저품질(inauthentic content) 차단 — 다양성 게이트

- `yt_channels.diversity_gate()` — 최근 30일 같은 채널 업로드 기록(`yt-channels-publish.json` · `yt-rendered.json`)과 비교:
  같은 문안 id 14일 재사용 금지, 제목 유사도(Jaccard) ≥ 0.90 차단, 설명 유사도 ≥ 0.90 차단,
  장면 헤드라인 유사도 ≥ 0.90 차단, 태그 세트 완전 동일은 경고.
  `next_script()` 는 게이트를 통과하는 문안만 고르고, 쓸 수 있는 문안이 없으면 같은 영상을 다시 올리지 않고 건너뛴다.
- `platform_rate_guard.check()` — 같은 날 같은 문구 지문(`same_text`) 차단은 채널 공통(유튜브 포함).
  단, 같은 제목 30일 반복 차단(`title_repeat`)은 블로그 채널에만 적용되고 유튜브·유튜브 4채널에는 없어서 위 게이트로 메운다.

## 7. 업로드 토큰 현황 (2026-12-14 20:40 실측)

| 채널 | 토큰 env | 상태 |
| --- | --- | --- |
| Haebom Studio | `YOUTUBE_REFRESH_TOKEN` | **연결됨** — `force-ssl` 포함 (2026-12-21 재동의) |
| 해피트리Music | `YOUTUBE_REFRESH_TOKEN_HAPPYTREE` | **연결됨** — 2026-12-21 `wewinjps100458@gmail.com` OAuth (영상 23편) |
| ELYSIAN SOUND | `YOUTUBE_REFRESH_TOKEN_ELYSIAN` | 없음 — `vudtpvudtp@naver.com` Google 로그인 미보유(비밀번호 없음) |
| 마음백과 | `YOUTUBE_REFRESH_TOKEN_MAEUM` | **연결됨** — `force-ssl` 포함 (2026-12-21 재동의, 영상 11편) |

OAuth 는 **각 채널의 Google 계정으로 1회 동의**해야 한다(클라이언트는 Haebom 과 동일: `621484276433-…apps.googleusercontent.com`, 리디렉션 `https://developers.google.com/oauthplayground`). 2026-12-21 기준 앱 게시 상태는 **프로덕션(미인증)** 이라 refresh token 7일 만료는 없다. 스코프는 `youtube.force-ssl` + `youtube.upload` + `youtube.readonly` 3개를 한 번에 요청한다. 동의 절차: 인증 URL을 브라우저로 열어 해당 계정 선택 → 동의 → 리디렉션된 `code` 를 `https://oauth2.googleapis.com/token` 에서 교환 → `refresh_token` 을 GitHub Secrets 의 위 env 와 vault 에 등록.

> Elysian 에 이미 올라가 있던 기존 음악 영상(11편)의 비공개/일부공개 전환과 채널명·핸들 변경은
> 대표님 확인 후 YouTube Studio 에서 처리한다(2026-12-21 보고 시 확인 요청). 기존 영상은 삭제하지 않는다.
