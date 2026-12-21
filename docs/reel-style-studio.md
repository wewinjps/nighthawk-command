# 릴스 스타일 스튜디오 — 참고 릴스를 '내 스타일 규칙'으로 (2026-12-21)

인스타 릴스 `@dragon_makers` (`https://www.instagram.com/reels/DhMxpQsTKD0/`, 60초) 가 소개한
**구글 안티그래비티 + 무료 도구 4개** 4단계 방법을 우리 0원 파이프라인에 그대로 옮긴 것.

## 릴스가 소개한 내용 (프레임 판독)

| 단계 | 제목 | 내용 |
|---|---|---|
| 후킹 | — | "구글이 방금 클로드 끝내버렸어요" → **구글 안티그래비티**(에이전트 IDE, 무료) |
| 1단계 | 폴더 만들기 · 세 칸만 나누기 | 작업 폴더(`릴스 공장`) 아래 **원본 영상 / 스타일 참고 / 완성본** 세 칸 |
| 2단계 | 무료 도구 4개 · 말로 설치하기 | ① **하이퍼프레임스**(HyperFrames, HeyGen 오픈소스 HTML→MP4 모션) ② **FFmpeg**(컷 편집) ③ **위스퍼**(Whisper 자막) ④ **Edge TTS**(목소리). 안티그래비티에 "이걸로 영상 작업실 만들어줘" → 승인 |
| 3단계 | 스타일 정하기 | `스타일 참고` 폴더에 내 릴스 2~3개 → AI가 **화면 전환·움직임·소리**를 분석 → **스타일 문서**(빠른 화면 전환, 통통 튀는 글씨, 팩 하는 효과음) → `내 스타일 규칙`으로 저장 → 다음 영상도 같은 스타일 |
| 4단계 | 한 문장 보내기 · 릴스 한 편 끝 | `녹음.mp3` 를 붙이고 "이 녹음으로 우리 스타일 릴스 만들어줘" 한 문장 → 릴스 한 편 완성 |
| CTA | — | "무료 영상 작업실 자료집"(설치/스타일 분석/릴스 만들기 프롬프트). 공개 댓글은 대부분 "구글" 요청 — 공개 Q&A·프롬프트 본문은 댓글창에 없었음 |

## 우리 파이프라인 대조

| 릴스 기법 | 기존 `repos/nighthawk-command` | 이번에 반영 |
|---|---|---|
| 세 칸 작업실 | 없음 (`/tmp/cinema_*` 임시 workdir) | `reel_style.init_workspace` — `원본 영상/스타일 참고/완성본` + README |
| 컷 편집(FFmpeg) | `cinema.py` (ffmpeg xfade 전환) | 스타일의 컷 리듬(전환 초·종류·글자 페이드)을 `cinema.render(style=)`가 따름 |
| 모션(하이퍼프레임스) | `cinema.py` Pillow 키네틱 타이포 + 켄번즈 + 펀치 인 (동일 계열 자체 엔진) | 스타일 `motion.scale` 로 무빙 강도 조절 |
| 자막(위스퍼) | 없음 — TTS 문장 타이밍으로 자막 | `reel_style.transcribe` (faster-whisper 로컬 무료) — 녹음을 받아써 **장면 분할** + `하단 자막 띠`(핵심어 강조·팝) |
| 목소리(Edge TTS) | 이미 `cinema.py` 내장 (`edge_tts`) | 녹음 모드는 **원본 녹음 그대로** 내레이션으로 사용(덕킹·-14 LUFS 마스터 유지) |
| 스타일 문서·규칙 저장 | 채널별 고정 테마만 | `reel_style.analyze` → `style.json` + `스타일 문서.md` + 복붙용 프롬프트 3종 + 프리셋 저장 |
| Gemini 무료 AI | `human_voice.py`/`factory_engines.py` 에서 사용 중 | `reel_style.gemini_style_notes` — 스타일 문서 문장화(무료 등급, 키 없으면 계산값 규칙으로 폴백) |
| 팩 하는 효과음 | 없음 | `reel_style.add_sfx` — numpy 합성 `pop`/`whoosh`/`tick`, 장면 전환·구절 등장에 자동 배치 |
| 한 문장/녹음 → 완성본 | 문안(script) 필요 | `reel_studio.render --audio 녹음.mp3` |

## 스타일 측정 방법 (참고 릴스 1개당)

- **컷 리듬**: 10fps·48×84 흑백 프레임 차분의 적응 문턱 피크(페이드/xfade 는 ffmpeg scene 점수 0.3 에 안 걸림 — 우리 릴스 실측 0.02~0.03) → 컷 시각, 10초당 컷, 평균 컷 길이, 플래시 비율
- **모션**: 샘플 프레임 간 평균 차분 → `motion.scale`(0.8~2.2)
- **색감**: 밝기·대비·채도·색온도·주색 → `contrast/saturation/gamma/grain/vignette`
- **소리**: RMS 포락선으로 온셋·타격음 밀도, 자기상관 BPM(60~180), 통합 라우드니스
- **말**: Whisper(기본 `small`, 로컬 캐시 — 같은 3문장 실측: tiny 2.4초·오타 3 / base 5.8초·오타 2 / small 17초·오타 0) 세그먼트·단어 시각 → 초당 단어 수, 장면 분할. 빠른 반복은 `--whisper tiny`, 환경변수 `REEL_WHISPER_MODEL`

## 쓰는 법

```bash
# 1) 작업실 만들기 (원본 영상 / 스타일 참고 / 완성본)
python3 scripts/reel_style.py init "릴스 공장/2026-12-21-첫편"

# 2) 스타일 참고/ 에 릴스 2~3개 넣고 분석 → style.json · 스타일 문서.md · 프롬프트 3종
python3 scripts/reel_style.py analyze "릴스 공장/2026-12-21-첫편" --name "내스타일"
python3 scripts/reel_style.py presets          # 내장 프리셋: punch_studio · cinema_calm · finance_fast · book_warm

# 3) 녹음 하나로 완성본
python3 scripts/reel_studio.py render "릴스 공장/2026-12-21-첫편" \
  --audio "릴스 공장/2026-12-21-첫편/원본 영상/녹음.mp3" --title "구글 툴로 릴스 자동화"

# 대본(script.json)·한 줄(--head) 로도 가능 (Edge TTS 내레이션)
python3 scripts/reel_studio.py render <작업실> --head "첫 문장입니다. 두 번째 문장입니다." --title "제목"

# 기존 시네마 엔진 직접 호출 · 유튜브 4채널에도 스타일 적용
python3 scripts/cinema.py --selftest --no-images --style punch_studio --out /tmp/t.mp4
REEL_STYLE=punch_studio python3 scripts/yt_channels.py --dry-run --channel haebom_studio
python3 scripts/yt_channels.py --dry-run --channel haebom_studio --style punch_studio
```

## 바뀐 파일

- **새 파일** `scripts/reel_style.py` — 세 칸 작업실, 참고 릴스 측정, 스타일 문서(style.json·md·프롬프트), 프리셋 4종, Whisper 받아쓰기, Gemini 무료 스타일 문장화, 효과음 합성·믹스, 하단 자막 띠(팝·핵심어 강조)
- **새 파일** `scripts/reel_studio.py` — 녹음(Whisper) 또는 대본(Edge TTS) 하나로 완성본 렌더 + meta.json
- **새 파일** `scripts/test_reel_style.py` — 회귀 테스트 7종
- **새 파일** `docs/reel-style-studio.md` — 이 문서
- `scripts/cinema.py` — `render(..., style=None)` · `render_scene(..., style=None)` · `join_scenes(..., transitions=None)` 추가: 스타일이 있으면 컷 전환 초·종류, 글자 페이드, 무빙 강도, 색보정(eq/vignette/grain), 하단 자막 띠(팝), 효과음 이벤트를 적용. **style=None 이면 기존 상수와 동일**. ffmpeg 레이어 입력에 `-threads 1`(1080×1920 PNG 레이어 다중 오버레이 시 `Cannot allocate memory` 방지). 장면 캐시에 `.style` 표시를 붙여 스타일이 바뀌면 다시 렌더.
- `scripts/yt_channels.py` — `REEL_STYLE` 환경변수 또는 채널 설정 `style`, CLI `--style` 로 cinema 에 스타일 전달(없으면 기존과 동일)

## 검증 (2026-12-21)

- `python3 scripts/reel_style.py selftest` → 폴더·style.json·문서·빠른 템포·자막 띠·효과음 믹스 모두 `ok: true`
- `python3 scripts/test_reel_style.py` → 7개 테스트 PASS (프리셋 정규화, 세 칸 작업실, 합성 참고 릴스 분석, 우리 커피 릴스 컷 검출, 자막 띠/효과음, 시네마 스타일 렌더 검증)
- `python3 scripts/reel_studio.py selftest` → 합성 참고 릴스→스타일→Edge TTS 녹음→Whisper→13.3초 완성본(1080×1920 h264+aac, 검증 통과, 자막 띠·팝·효과음 9개)
- `python3 scripts/cinema.py --selftest --no-images --style punch_studio` → 17.9초, 검증 통과(-13.7 LUFS, motion 0.95)
- `REEL_STYLE=punch_studio ... yt_channels.make("haebom_studio", hb-01)` → cinema 경유 렌더·검증 통과
- 기본값(style 없음) `cinema.py --selftest --no-images` → 이전과 동일하게 통과 (무손상)

## 원칙

- 0원: 모든 도구 무료·로컬(ffmpeg, numpy, Pillow, faster-whisper, edge-tts, Gemini 무료 등급 선택)
- 저작권: 참고 릴스의 **편집 문법 수치**(컷 간격·모션 강도·색감·소리 밀도)만 차용 — 문구·캐릭터·영상·음원 복제 0건, 효과음·BGM 자체 합성
- 발행 전 완성본 확인: 기존 규칙대로 `완성본/` 영상을 사람이 보고 승인 후 올린다.
