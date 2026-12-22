# 번들 폰트 고지 (assets/fonts)

발행 카드·슬라이드 렌더링은 **이 폴더의 폰트만** 쓴다. OS 기본 폰트에 의존하면 러너에 한글 폰트가 없을 때
글자가 두부(□)로 나오거나 빈 카드가 나가기 때문이다(2026-12-13 대표 지시).

| 파일 | 폰트 | 라이선스 | 용도 |
| --- | --- | --- | --- |
| `NanumGothic-Bold.ttf` | 나눔고딕 Bold | SIL Open Font License 1.1 | 제목 |
| `NanumGothic-Regular.ttf` | 나눔고딕 Regular | SIL Open Font License 1.1 | 본문·출처 |
| `IBMPlexSansKR-Bold.ttf` | IBM Plex Sans KR Bold | SIL Open Font License 1.1 | 영문 제목·숫자 |
| `IBMPlexSansKR-Regular.ttf` | IBM Plex Sans KR Regular | SIL Open Font License 1.1 | 영문 본문 |
| `LiberationSerif-Regular.ttf` | Liberation Serif Regular | SIL Open Font License 1.1 | 영어 고서 본문 (2026-12-22) |
| `LiberationSerif-Bold.ttf` | Liberation Serif Bold | SIL Open Font License 1.1 | 영어 고서 제목·소제목 |
| `LiberationSerif-Italic.ttf` | Liberation Serif Italic | SIL Open Font License 1.1 | 영어 고서 리드문·표지 |

OFL 1.1 은 재배포·번들·상업적 사용을 허용한다(폰트 파일 자체를 단독 판매하는 것만 금지).
폰트 이름·저작권 표기는 원본 파일 메타데이터에 그대로 남아 있다.

검증: `python3 scripts/yt_channels.py --fonts` 가 채널에 쓰는 한글 폰트(NanumGothic · IBMPlexSansKR)의 실제 글자 커버리지(한글·영문·숫자)를 확인한다. 한글 글리프가 없는 영문 전용 폰트(LiberationSerif — 영어 고서 조판용 · 유튜브 4채널 렌더에는 미사용)는 `"scope": "latin"` 으로 라틴 문자·숫자만 확인한다(2026-12-23).
