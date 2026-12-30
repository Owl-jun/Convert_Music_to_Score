# NODE Score — Codex 개발 지시서

> 이 문서는 프로젝트의 요구사항 및 Codex 작업 지시서이다.
> Codex는 단순한 설계안 작성에서 멈추지 말고, 현재 저장소에 실제 구현·검증·문서화를 수행하라.
> 프로젝트 이름 NODE Score는 임시 명칭이며 이후 변경 가능하도록 한다.

## 0-A. Revision 2 — 채보 정확도 회복 (2026-12-30, 최우선)

기존 제품 요구사항(로컬/모바일 웹, 악보 편집, PDF)은 유지한다. 이 절은 기존 §3~8의 분석 방법·단계 진입·인수 기준에 우선한다. 실제 채보 품질을 확보하기 전에는 신규 기능, UI 확대, 속도 최적화에 집중하지 않는다. 기존 소스·사용자 수정·원본·캐시는 보존한다.

### 1. 현재 구현의 확인된 문제
- backend/stems.py의 HDemucs 4-source는 vocals/bass/drums/other만 반환한다. other는 건반이 아니다. backend/guitar.py의 HTDemucs 6s는 guitar만 추출하며, piano stem은 독립 채보하지 않는다. 모노화/16kHz 처리로 공간 및 고역 정보가 소실될 수 있다.
- backend/sheets.py에서 piano RH는 melody, LH는 bass를 복사한다. 실제 건반 채보가 아닌 편곡 초안이므로 원본 채보로 표시하면 안 된다. 기타 1/2도 독립적으로 분리되지 않았으면 통합 기타/미확인으로 표기한다.
- docs/benchmark.md의 드럼 F1 0.979는 합성 191타에 대한 결과다. 실곡 다성음/악기 분리·드럼 클래스·화성·보컬/베이스 정확도는 정답이 없어 미측정이다. 실행 성공, 음표 수, 코드 표기율, PDF 생성, 단위테스트 통과를 품질 성공으로 간주하지 않는다.

### 2. Phase A/B — 재현·정답·평가기
- 기존 v4 파이프라인을 baseline E0으로 재현하고 모델 ID/weight hash, 버전, 전처리, 입력 sample rate/channels, thresholds, cache 사용 여부, CPU/GPU 및 stage별 시간을 기록한다. 기존 결과를 덮어쓰지 않는다.
- 사용자 직접 제공/사용 권한 있는 로컬 입력과 정답 멀티트랙 또는 사용자가 제공한 MIDI/직접 확인한 음표·드럼 타격 라벨로 reference를 만든다. 외부 음원/악보를 검색·다운로드하거나 누락된 음악을 복원하지 않는다. 원본·정답을 외부로 전송하거나 Git에 올리지 않는다. 비용·유료 GPU/API·외부 전송 없음.
- 독립 기타, 독립 건반, 기타+건반 중첩/동음, clean/distortion/피아노/EP/신스, 드럼+베이스, 전체 밴드, 무음/없는 악기 등 최소 6개 15~30초 케이스를 준비한다. dev/held-out을 나누고 반복 튜닝은 dev에서만 수행한다. 정답 없는 197초 기존 입력은 정성/속도 검증용이다. 정답 미확보 시 실곡 수치 품질 BLOCKED.
- 분리된 stereo/native-rate stem, raw seconds 기반 NoteEvent JSON, BPM/beat/downbeat/meter, quantized ScoreEvent/MusicXML, PDF를 동일 시간축으로 기록한다. 실패 구간에서 오류가 최초 발생한 단계(분리, 음표 검출, 악기 할당, 박자/악보화)를 찾는다.

### 3. Phase C/D — 통제 실험과 개선
- E0 현재 코드 baseline; E1 정답 개별 stem→현재 및 특화 AMT; E2 동일 6-source separator 실행에서 guitar와 piano 모두 추출→고정 AMT; E3 기존 분리→대체 AMT; E4 mix-direct 다중악기 AMT 후보; E5 최선 조합; E6 교차 검증; E7 raw→기존/개선 악보화 비교. 각 실험은 같은 정답/입력/평가기 사용. E1이 나쁘면 채보 우선, E1이 좋고 E2가 나쁘면 분리 우선. 후보 모델은 공식 지원 악기·라이선스·가용 weight·CPU/Windows 호환성 확인 후 1개씩 비교한다.
- 분리 시 stereo/native rate 유지; 채보 모델 요구에 한해 별도로 리샘플링. Basic Pitch는 단일 악기 다성음 검출이며 악기 분류기가 아니다. piano 모델을 모든 건반 음색에 일반화하지 않는다. 다른 모델의 other에서 guitar를 단순 차감해 건반으로 단정 금지. 실제 지원되는 piano/guitar 전문 분리 및 multi-instrument AMT 후보를 비교하되 성능 보장은 하지 않는다.
- source events와 편곡 events를 독립 저장하고 provenance 및 review_required를 남긴다. 동일 음정/시각이 두 stem에 존재해도 실제 unison일 수 있으므로 무조건 중복 삭제 금지. 분리/직접 AMT 결과 일치, 타이밍·원음 에너지 근거를 비교; 다른 모델 점수를 동일 확률처럼 합산하지 않는다. 모호한 경우 후보 악기와 이유를 남기고 사용자가 수정. 음역/운지/화성은 약한 근거이며 비화성음·차용화음·실제 연주 내용을 강제 변경하지 않는다.
- raw seconds의 onset/offset/pitch와 drum class는 불변 저장. quantization은 별도, tempoMap/downbeat 확인 및 수동 수정. 드럼은 킥/스네어/하이햇과 탐/심벌 구분, 동시타/연속타·블리드 검증. 기타 화음·스트럼/sustain와 건반 다성음/페달을 개별 검증한다. 원본 재생·스템 A/B·구간 loop와 low-confidence 검토, 기존 Undo/Redo/PDF를 유지한다.

### 4. Quality Gates (잠정 목표이며 달성치가 아님)
| 항목 | 평가 방법/초기 기준 |
| --- | --- |
| 분리 | 실제 정렬된 stem 기준 SI-SDRi, 기타↔건반 bleed, 무음 stem 출력 RMS/false notes; baseline 대비 비교 |
| 악기별 노트 | pitch+onset ±50ms one-to-one P/R/F1, offset max(50ms, duration×20%) 별도, raw/quantized 비교 |
| 기타+건반 실제 held-out | instrument-aware macro F1 ≥0.75, 각 F1 ≥0.65, 오귀속/중복 confusion matrix 별도 |
| 드럼/베이스/보컬 | 핵심 3 drum class macro onset F1 ≥0.80; bass/vocal onset+pitch F1 ≥0.80; 탐/심벌과 가사 별도 |
| 후보 채택 | baseline 대비 held-out F1 +0.05 이상 또는 높은 품질에서 0.02 이내 동등+효율 향상; 다른 핵심 파트 0.02 초과 하락 보류 |
| 최종 | 실제 full-band 2개 이상 청취/악보 대조, 수정 횟수와 주요 오류 기록, 기존 편집/저장/PDF/LAN 회귀 테스트, 사용자 표본 확인 |

미측정은 NOT RUN/BLOCKED, 목표 미달은 FAIL. 실제 정답 기준을 확보하기 전 PASS 금지. 무음 구간 F1을 억지로 1로 만들지 않는다. 정답 없는 합성/실곡 결과는 평가 범위를 명시한다. 사용자 수정 사항을 분석 재실행이 자동으로 덮어쓰지 않는다.

### 5. 산출물과 실행 프롬프트
- docs/quality-baseline.md, docs/quality-benchmark.md, docs/quality-decisions.md 및 재현 가능한 benchmark CLI/manifest/JSON/CSV. 각 run의 모델·설정·온셋/음정/악기별 지표·오귀속·실행 시간/peak RAM/VRAM·미측정 근거·결과를 기록. source hash+preprocess+model hash/config+pipeline version으로 캐시를 분리한다. 실험 자료는 gitignore 영역.
- 먼저 E0 재현, 평가기 구축, E1/E2 단기 검증. 그 결과로 다음 모델을 선택한다. 원인 확인 없는 대규모 리팩터링/모델 설치/임계값 난사 금지. 실곡 정확도가 측정되기 전 기본값을 변경하지 않는다. 실제 테스트 자료가 부족할 때는 평가 틀을 완성한 뒤 필요한 사용자 제공 stem/MIDI/라벨 구간을 정확히 요청한다.

**Codex 다음 작업 프롬프트:** 현재 Node_Score 프로젝트의 NODE_SCORE_CODEX_SPEC.md 0-A Revision 2를 최우선으로 적용하라. v4 코드를 보존하고 기존 가짜 건반 채보를 실제 채보와 구분한다. E0 기준선/평가기부터 구현 및 재현하고 E1/E2로 기존 기타·건반 혼동의 원인을 분리한다. 정확도 미측정/실패를 숨기지 말고 실측 지표, 정답 유무, 제한사항, 재현 명령과 결과 파일을 docs에 남겨라. 자료 부족 시 가용한 진단과 평가기는 먼저 완료하고 사용자에게 필요한 입력을 보고하라. 품질 기준 통과 전 UI나 신규 기능을 확장하지 말라. 외부 음원 수집, 복원, 사용자 자료 외부 전송, 추가 비용 금지.

## 0. 작업 원칙

- 기존 저장소가 있다면 먼저 구조, AGENTS.md, README, Git 상태, 실행 환경을 파악하라. 기존 변경사항을 임의로 삭제하거나 덮어쓰지 마라.
- 빈 저장소라면 아래 구조를 기준으로 초기화하라. Windows 11 개발 PC를 우선 고려하되, Linux/WSL2에서도 실행 가능하도록 한다.
- OS, Python, Node.js, FFmpeg, CUDA/GPU/VRAM 및 디스크 공간을 점검하라. GPU가 없는 경우 CPU 모드를 제공하되, 성능이 낮을 수 있음을 명시하라.
- 필수 의존성은 실제 호환 버전을 확인하고 lockfile 또는 고정된 요구사항 파일로 관리하라. AI 모델을 무조건 여러 개 설치하지 말고 PoC 결과에 따라 선택하라.
- 개발자는 추가 유료 API, 유료 GPU 서버, 외부 서비스, 공개 인터넷 배포를 기본적으로 사용하지 않는다. 비용 발생 또는 외부 전송이 필요한 변경은 사전 확인을 받아라.
- 사용자 업로드 음원·영상만 분석한다. 외부에서 음악을 검색·다운로드하지 않는다. 실제 입력에 없는 연주를 원본 검출 결과로 가장하지 않고 불확실한 부분은 표시한다.
- 정상 동작을 가장하는 Mock 결과, 랜덤 악보, 샘플 데이터 기반의 가짜 성공을 완성품으로 제출하지 않는다. 테스트용 Mock은 명시적으로 분리한다.
- 각 단계에서 구현 → 테스트 → 실행 결과 기록 → 다음 단계 순으로 진행한다. 막히면 원인과 재현 방법, 대안을 남겨라. 실패를 숨기지 마라.
- 사용자 확인이 필요한 경우가 아니라면 기본값을 선택하여 계속 진행하되, 중요한 설계 결정을 ADR 또는 개발 로그에 기록하라.

## 1. 제품 목표

업로드한 음원 또는 영상에서 악기별 연주를 분석하고, 사용자가 원하는 합주 악기 구성에 맞춰 악보를 생성·수정·PDF로 내보내는 개인용 웹 애플리케이션.

특히 직장인 밴드 합주 준비에 실제 활용 가능해야 한다. AI 채보 정확도가 낮은 부분은 사용자가 원음 및 분리 음원을 들으며 수정할 수 있어야 한다.

### 기본 사용자 시나리오

1. 프로젝트 생성 및 MP3/WAV/FLAC/MP4 업로드.
2. BPM, 박자, 마디 위치 및 음원 분리 진행.
3. 감지된 악기와 각 트랙의 미리 듣기, 분석 상태 표시.
4. 목표 악기 구성 및 편곡 모드 선택.
5. 악기별 자동 채보와 파트 재배치 수행.
6. 악보와 음원을 함께 확인하며 음표, 리듬, 마디 등을 편집.
7. 개별 악보 및 선택 파트 총보를 PDF로 저장.
8. 프로젝트를 다시 열어 수정하고, 재분리 없이 파트 구성을 변경.

## 2. 기능 요구사항

| ID | 요구사항 | 우선순위 |
| --- | --- | --- |
| FR-01 | 오디오/영상 파일 업로드 및 FFmpeg 기반 오디오 추출·표준화 | P0 |
| FR-02 | 보컬·드럼·베이스·기타·건반·기타 음원 분리 및 개별 재생 | P0 |
| FR-03 | 악기별 자동 채보(음정, 시작/종료 시점 또는 드럼 타격 이벤트) | P0 |
| FR-04 | BPM, 박자, 마디 정렬, 템포·박자 사용자 보정 | P0 |
| FR-05 | 목표 악기 추가/삭제/선택, 동일 악기 우선 유지 및 대체 편곡 | P0 |
| FR-06 | 오선보와 드럼 악보, 악보 조회·확대 및 편집 | P0 |
| FR-07 | 개별 악보 및 총보 PDF 출력(인쇄 가능한 품질) | P0 |
| FR-08 | 프로젝트 저장/재열기, 분석 결과 캐시, 작업 진행률·실패·취소 처리 | P0 |
| FR-09 | PC 및 모바일 반응형 UI, LAN 접속, 설치형 PWA 옵션 | P0 |
| FR-10 | 기타/베이스 TAB 표시 및 운지 편집 | P1 |
| FR-11 | 원본·분리 음원과 악보 커서 동기화, 선택 구간 반복 재생 | P1 |
| FR-12 | 불확실한 채보 구간 표시 및 검토 완료 상태 저장 | P1 |
| FR-13 | 다중 기타 파트의 독립 분리 또는 명시적인 파트 분배 | P1 |
| FR-14 | 변박·변속·복잡한 주법·다양한 추가 악기 지원 | P2 |

MIDI·MusicXML은 내부 데이터 교환 및 악보 렌더링에 활용하되 사용자용 다운로드 기능은 초기 요구사항이 아니다. 최종 제공 형식은 PDF를 우선한다.

### 2.1 기본 악기 및 편곡

- 기본 프리셋: 보컬, 드럼, 베이스, 일렉기타 1, 일렉기타 2, 건반.
- 사용자 구성은 고정 6트랙이 아니라 악기 추가/삭제가 가능한 자료구조로 구현한다.
- 기타 1/2 구분은 실제 별도 소스가 확인되지 않으면 독립 분리 성공으로 표시하지 않는다. 같은 기타 스템의 검출 노트를 역할별로 재배치하거나 사용자가 직접 분리 자료를 업로드할 수 있게 한다.
- 같은 악기가 검출되면 가능한 한 그 파트를 유지하고 다른 악기 파트 대체는 부족한 경우에만 시행한다.
- 예: 입력에서 검출된 피아노·스트링 파트를 목표 건반으로 배치하거나 어쿠스틱 기타 파트를 일렉기타의 음역·주법에 맞춰 변환.
- 하나의 악기가 여러 파트를 담당하는 경우 동시 연주 가능 음수, 음역, 화음, 리듬 및 연주 가능성을 검토한다.
- 원곡 충실형 / 일반 합주형 / 간소화형 3개 모드. P0에서는 먼저 규칙 기반 재배치와 단순화로 시작하고, 생성 AI를 붙이기 전 품질을 검증한다.
- 편곡 결과는 원본 채보와 구분하여 저장하고 파트 매핑, 보정 및 생략 내역을 확인할 수 있어야 한다.
- 입력에서 확인할 수 없는 부분은 미확인/검토 필요 상태로 남기고 사용자의 직접 입력을 허용한다.

### 2.2 악보 수정 UI

P0 편집기는 적어도 다음 기능을 실제로 수행해야 한다.

- 음표 선택, 추가/삭제, 음높이 변경, 시작 위치·음길이 변경
- 쉼표 삽입, 마디 내 박자에 맞춘 리듬 정렬(quantization)
- 드럼 타격 종류 수정(킥, 스네어, 하이햇, 탐, 심벌 등; 미확인 타격 허용)
- BPM·박자와 마디 시작 위치 수정
- 파트 이름 변경, 파트별 표시/숨김
- Undo/Redo, 저장, 재열기 후 편집 결과 유지
- PC 마우스 및 키보드 조작과 모바일 터치 조작
- P1: 원음/스템 재생 위치와 악보 커서 연동, 루프 재생, 기타 TAB 운지 수정

오선보 렌더러를 곧바로 완전한 편집 엔진으로 간주하지 않는다. 초기에 음표 선택 + 속성 패널 및 이벤트 편집기를 구현하고, 원본 Score Document를 갱신하여 악보를 다시 렌더하는 방식을 우선한다.

### 2.3 PDF 출력

- 개별 파트 PDF 및 선택된 파트 총보 PDF를 지원한다.
- A4 기본, 여백·페이지 나눔·마디 번호·악기 이름·곡 제목·템포·박자 표시.
- 드럼 기호 및 기타 TAB은 해당 악보 형식에서 정상 표현되어야 한다.
- 편집된 최신 상태를 출력해야 하며, 브라우저 화면 캡처를 페이지에 붙이는 방식보다는 벡터 악보 렌더링 및 인쇄 가능한 PDF를 우선한다.
- PDF를 실제로 열어 마디 잘림, 음표·오선 겹침, 글꼴 누락 및 페이지 넘김을 검증한다.

## 3. 권장 기술 구조 (PoC 결과에 따라 변경 가능)

| 계층 | 1차 후보 | 역할 |
| --- | --- | --- |
| Frontend | React + TypeScript + Vite | 반응형 웹, PWA, 편집 UI |
| Backend | Python + FastAPI | API, 분석 Job 관리, 프로젝트 저장 |
| Audio | FFmpeg / librosa | 추출, 정규화, 시간축 분석 |
| Separation adapter | Demucs 6-source 또는 검증된 대체 모델 | 악기 분리 |
| Pitched transcription adapter | Basic Pitch 또는 검증된 다중 악기/악기별 모델 | 음정 및 시간 이벤트 분석 |
| Drum transcription adapter | 드럼 전용 검출/분류 모델 | 킥/스네어/하이햇 등 타격 이벤트 검출 |
| Notation | music21 / MusicXML + OpenSheetMusicDisplay 또는 Verovio | 악보 데이터 변환 및 렌더링 |
| PDF export | 검증된 악보 렌더러 + headless PDF 출력 | 개별 파트, 총보 PDF |
| Persistence | SQLite + 로컬 프로젝트 디렉터리 | 메타데이터, 이벤트, 원본, 스템, PDF |

의존성 및 모델의 현재 호환성, 라이선스, 가용성, 유지보수 상태를 확인하고 실제 입력 테스트로 선정한다. 특히 일반 음정 채보기를 드럼 채보 용도로 그대로 사용하지 말 것. 피아노/기타의 분리 및 다성음 정확도는 모델에 따라 다르며 보장할 수 없다.

### 권장 저장소 구조

```text
node-score/
  README.md
  AGENTS.md
  .gitignore
  .env.example
  frontend/
  backend/
    app/
      api/
      domain/
      adapters/
        separation/
        transcription/
        drums/
        notation/
      services/
      jobs/
    tests/
  scripts/
  tests/e2e/
  docs/
    architecture.md
    requirements.md
    test-plan.md
    progress.md
    decisions/
    benchmark.md
  data/                  # gitignore: 사용자 음원, 캐시, DB, 출력
  models/                # gitignore: 모델 파일
```

### 핵심 데이터 모델

- Project: id, title, createdAt, sourceAssetId, tempoMap, meterMap, revision.
- Asset: 파일 ID, hash, mimeType, duration, 저장 경로.
- Stem: instrumentType, sourceId, 분리 모델/버전, fileId, 상태.
- NoteEvent: id, partId, pitchMidi 또는 drumType, startSeconds, durationSeconds, velocity(추정값), confidence(모델이 제공하는 경우), provenance, reviewState.
- ScoreEvent: timeline tick, duration tick, voice, pitch/drum mapping, rest/notation metadata.
- Part: id, name, instrument, role, sourceStemIds, events, arrangement metadata.
- ScoreDocument: tempoMap, meterMap, measures, parts, revision, edit history.
- Job: id, projectId, stage, progress, status, error, createdAt, updatedAt.

원본 시간(초 단위)과 악보 시간(ticks/박자)은 구분한다. 사용자 편집 시 원본 분석 결과는 보존한다. Confidence가 없으면 임의의 정확도 수치를 생성하지 않는다.

### API 설계 예시

- POST /api/projects
- POST /api/projects/{id}/assets
- POST /api/projects/{id}/analysis
- GET /api/jobs/{id}
- POST /api/jobs/{id}/cancel
- GET /api/projects/{id}/stems
- GET /api/projects/{id}/score
- POST /api/projects/{id}/arrangements
- PATCH /api/projects/{id}/score (revision 기반 충돌 방지)
- POST /api/projects/{id}/export/pdf
- GET /api/projects/{id}/exports/{exportId}
- DELETE /api/projects/{id}
- GET /api/health

Long-running inference는 HTTP 요청 안에서 블로킹하지 않고 background worker/queue에서 수행한다. 상태 조회 API를 우선 구현하고 필요하면 SSE로 개선한다.

## 4. 성능·운영·보안 요구사항

- 사용자의 Windows PC에서 개발·실행. 브라우저로 접속하는 프론트엔드와 로컬 AI 처리 백엔드 구성. 같은 Wi-Fi 내 스마트폰 접근을 우선 지원한다.
- 외부 접속은 추후 인증·HTTPS·VPN/터널 등 안전한 방식을 별도 설정한다. 기본적으로 서비스가 공용 인터넷에 노출되지 않도록 한다.
- PWA는 HTTPS 등 설치 조건 및 모바일 플랫폼 차이를 README에 명시한다. 동일 LAN HTTP에서 일반 웹 UI 접속과 설치형 PWA는 구분한다.
- CUDA 우선, CPU fallback. 지원되는 모델에 한해 FP16 등 최적화. VRAM 부족에 대한 chunk 크기 조정 및 오류 안내.
- 모델 lazy load/재사용, 제한된 동시 GPU Job, 악기별 후처리 병렬화, 메모리와 임시 파일 정리.
- cache key = source SHA-256 + 분석 설정 + 모델 버전. 목표 악기 구성만 변경 시 분리/채보를 재실행하지 않는다.
- 업로드 파일 형식 및 크기 검증, 안전한 파일명/경로, 업로드와 출력 파일에 프로젝트별 접근 제어, 로컬 데이터 삭제 기능.
- 모바일 업로드 실패/네트워크 단절/서버 중단 시 명확한 상태 제공. 작업 재열기 및 결과 재사용.
- 목표 성능은 하드웨어 확인 후 설정한다. 초기 벤치마크 대상은 30초 및 3~5분 입력. 총 소요 시간, 각 단계 시간, peak RAM/VRAM, 장치, 모델/정밀도, 실패 횟수를 기록한다.
- 수치가 측정되지 않았다면 목표값 또는 미측정이라고 표시하라. 실시간/몇 초 처리 등을 근거 없이 주장하지 마라.

## 5. 개발 단계 및 완료 조건

### Phase 0 — 환경 확인 및 기술 검증 (최우선)

- 환경과 기존 저장소 점검, dependency compatibility 및 GPU 가용성 확인.
- 사용자 제공 테스트 음원 또는 원본·사용 권한이 있는 테스트 자료로 실제 분리/채보 PoC 실행.
- 테스트 자료가 아직 없으면 공개된 사용 가능 조건의 비보호 테스트 자료 또는 단순 신호/검출 이벤트 fixture로 파이프라인을 검증하고, 실제 음악 품질 검증은 대기 상태 표시. 보호된 음악을 외부에서 수집하지 않는다.
- 스템 분리부터 채보·MusicXML 변환·PDF까지 최소 경로를 우선 검증.
- 모델별 실패 사례 및 시간·자원 사용량 기록, 선택한 모델과 선정 이유 작성.
- 각 모델 adapter의 반환 형식과 오류 형식을 통일.

완료 조건: 실제 실행 명령, 로그, 생성 파일(테스트용 스템·악보·PDF), 재현 방법이 있으며 Mock과 실제 AI 실행 결과를 구별한다.

### Phase 1 — 실행 가능한 수직 MVP

- 프로젝트 생성/업로드 → 분석 Job → 스템 재생 → 채보 → 악보 화면 → 실제 PDF 다운로드를 한 경로로 연결.
- 기본 화면: 프로젝트 목록, 업로드 화면, 분석 상태, 스튜디오(파트 목록/악보/플레이어), 내보내기.
- 분석에 실패하면 구체적인 실패 원인과 재시도 방법을 표시한다.
- 보컬/베이스 등 상대적으로 단순한 파트를 우선 검증하고 드럼 전용 모듈 연결. 지원되지 않는 악기의 상태를 명확히 표시.

### Phase 2 — 편집·편곡 및 밴드 사용성

- 목표 악기 구성 선택, 원본 파트 유지 및 기존 이벤트 기반 대체/분배 로직.
- 악보 편집, Undo/Redo, revision 저장 및 PDF 재생성.
- 드럼 기호와 기타/건반의 다성·음역 처리 개선.
- 불확실 구간 표시, 파트 매핑 확인 및 테스트.

### Phase 3 — 모바일·최적화

- 화면 폭 360px 이상 모바일 UX, 터치 조작 및 파일 업로드 테스트.
- LAN 접속 가이드, PWA 옵션, GPU/CPU 실행 프로파일.
- 캐시, Job 취소/재시도, 파일 정리 및 장시간 작업 안정성.
- 실제 테스트 환경의 성능 비교, 병목 개선 및 회귀 테스트.

## 6. 테스트 및 인수 기준

| ID | 검증 항목 | 통과 조건 |
| --- | --- | --- |
| AT-01 | 실제 업로드 | MP3/WAV/MP4 중 각각 정상 처리, 비지원 파일은 오류 |
| AT-02 | 실제 분리 | 입력에서 실제 분리된 오디오 파일 생성 및 재생 가능 |
| AT-03 | 실제 채보 | 데이터 기반 이벤트 생성, 빈 결과/미지원 파트 처리 |
| AT-04 | 악보 정렬 | 마디 길이와 리듬이 유효하고 표기 오류 없음 |
| AT-05 | 사용자 편집 | 음표 변경 및 삭제가 화면과 저장 결과에 반영, Undo/Redo 동작 |
| AT-06 | 편곡 | 같은 악기 유지 및 대체 매핑, 원본 분석 데이터 보존 |
| AT-07 | PDF | 개별 악보·총보 정상 열림, 수정 사항 반영, 페이지 잘림 없음 |
| AT-08 | 캐시 | 동일 입력·설정 및 구성 변경 시 불필요한 재분석 없음 |
| AT-09 | 모바일 | 360px 화면에서 핵심 흐름 수행, 가로 넘침/버튼 조작 문제 없음 |
| AT-10 | 복구 | 잘못된 파일, 모델 오류, 메모리 부족, 작업 취소가 정상 처리 |
| AT-11 | 데이터 삭제 | 프로젝트 삭제 및 관련 파일·캐시 처리, 경로 이탈 방지 |
| AT-12 | 실제 음악 품질 | 제공된 기준 악보와 비교 가능한 경우 note onset/pitch F1 및 드럼 클래스별 검출 지표 기록; 목표 악보가 없으면 사람이 구간별 검토 |

각 테스트에 실제 결과, 환경, 증거 파일 및 한계를 남길 것. 단위 테스트, API 통합 테스트 및 브라우저 E2E 테스트를 가능한 범위에서 자동화한다. GPU/모델 또는 실제 음악 테스트가 불가능하면 Pass로 기록하지 않고 Blocked/Not Run으로 표시.

## 7. 배포·실행 산출물

- README: 설치, 모델 다운로드(모델만), 실행, 종료, 모바일 LAN 접속, 문제 해결.
- Windows PowerShell 실행/설치 스크립트 및 Linux/WSL 실행 방법. Python 가상환경과 Node lockfile 사용.
- 직접 실행 가능하고 실제 동작하는 앱 소스코드, 테스트 및 검증 기록.
- .env.example, .gitignore(원본 음원·영상, 모델, 비밀키, 출력 제외).
- docs/progress.md: 단계별 완료/미완료, 제약 및 다음 작업.
- docs/benchmark.md: 측정 결과 및 비교.
- 악보 PDF 샘플(허용된 테스트 입력에서 생성한 것).

## 8. Codex에 대한 실행 지시

위 요구사항을 프로젝트의 기준으로 삼아 다음 작업을 지금 시작하라.

1. 현재 저장소/환경을 먼저 확인하고 docs/progress.md에 구체적인 구현 계획을 기록하라.
2. Phase 0부터 진행하고 실제 기술 검증에 성공한 구성으로 MVP를 만들어라.
3. 우선순위 P0를 충족하는 사용자 경로를 가장 먼저 완성하라. 불가능한 기능은 구현된 것처럼 표시하지 마라.
4. 모든 작업 후 현재 저장소의 실행 명령, 테스트 결과, 남은 과제와 실제 파일 경로를 알려라.
5. 중단이 필요한 필수 조건이 생기지 않는 한 계획서나 UI 목업만 제출하지 말고 실제 구현을 진행하라.
6. 구현 범위가 한 세션을 초과하면 동작하는 작은 단위로 완료하고 다음 세션에서 이어갈 수 있도록 진행 상태를 기록하라.

판단 기준: 화려한 UI보다 실제 음원 → 실제 악보 → 사용자 수정 → 실제 PDF의 정확성과 재현성이 우선이다.
