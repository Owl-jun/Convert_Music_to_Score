# Revision 2 · E0 기준선

2026-12-30, Windows 11 26200, Python 3.13.15, FFmpeg 9.1, torch/torchaudio 2.8 CPU 4 threads, demucs 4.0.1, faster-whisper 1.2.1 int8, ONNX Runtime 1.32 CPU 3 threads, NumPy 2.6.0, Verovio 6.5.0. GPU 사용 안 함. VRAM 미측정.

**실곡 정확도 BLOCKED.** 로컬 v4 프로젝트에 정렬된 원본 멀티트랙, MIDI, 검수 정답이 없다. 앱이 만든 분리 WAV·가사·편집본을 정답으로 쓰지 않았다.

## 보존과 범위

- 작업 전 backend/*.py, app.py를 data/quality/v4에 복사하고 v4-before.json 및 project-before.json에 해시 기록. 프로젝트 state.json, input, 스템, 캐시 및 PDF의 기존 파일 해시 재검사 결과 일치. 앱 DB 갱신이나 사용자 악보 재생성 없이 별도 경로에서 실행했다.
- 기존 piano의 RH는 멜로디, LH는 저음 복사였다. backend/sheets.py의 piano_arrangement에서 별도 이벤트로 복제하고 provenance=arrangement, derivedFrom, review_required와 원본 건반 미실행 상태를 기록한다. E0는 arrangement.json으로 격리하고 원본 건반 F1은 정의하지 않는다. 구 저장본은 마이그레이션하지 않고 출력 시 편곡으로 표시한다. 기타 1·2는 통합 기타로만 취급한다.
- 입력은 사용자 제공 Opus 48,000 Hz 2채널 197.454초. v4 설정 105 BPM, 4/4, 시작 0초, 사용자가 지정한 E major, 확장 화성 켬. 원본 SHA-256, 모델별 전체 해시와 버전, 코드 해시는 각 실행 폴더 config.json 참조. 입력 파일과 라벨은 Git 제외 영역에만 둔다.

## 모델과 전처리

| 단계 | 고정 설정 | 가중치 SHA-256 앞 12자 |
|---|---|---|
| HDemucs HIGH MUSDB PLUS | 44.1 kHz stereo, 8초, 중첩 1초 → vocals/bass/drums/other 16 kHz mono PCM16 | a004b2790d73 |
| Whisper small | 한국어, 단어 시간, 1차 및 빈 구간 재검토, 단어 확률 ≥0.5 | 3e305921506d |
| HTDemucs 6s | 5c90dfd2, 44.1 kHz stereo, 7.8초, 중첩 1초, E0 guitar만 16 kHz mono PCM16 | 34c22ccb381c |
| Basic Pitch 0.4.0 ONNX | 22.05 kHz mono, 256 hop, 중앙 128프레임, 기타 MIDI 40~88 | 2c3c1d144bfa |

시작점 ≥0.53, 다음 9프레임 중 5개 이상 >0.35, 피크 ≥0.48, 종료 탐색 0.29, RMS 기준 max(0.0015, 전체 표준편차 × 0.055). 16분음표별 상위 6음, 최고 강도의 0.63 이상, 음 길이 중앙값과 다음 타격 제한. 추가 기본값은 data/quality/v4 스냅샷 참조. 모델 재설치나 외부 자료 수집 없이 실행했다.

## 실측

| 단계 | 저장 캐시 사용(초) | 캐시 없는 격리 실행(초) |
|---|---:|---:|
| 원본 디코드 | 기존 mix 사용 | 0.756 |
| HDemucs | 기존 4트랙 | 71.278 |
| 가사 | 로드 0.002 | 103.570 |
| HTDemucs | 기존 기타 | 90.360 |
| 기타 활성값 | 로드 0.007 | 4.668 |
| BPM | 0.553 | 0.570 |
| 채보·악보화 | 2.108 | 2.615 |
| MusicXML 4파트 합계 | 0.017 | 0.016 |
| Python peak working set | 164,777,984 B | 2,950,840,320 B |

cold 단계 합계 273.833초. 파일 복사, 일부 I/O, PDF, 하위 프로세스 RAM 제외. 단일 실행이며 일부 실험과 CPU 사용 시간이 겹친다. 속도 우열을 판단하지 않는다.

**재현성**. 캐시 사용 시 4파트 시작·길이·음정·동시음·가사와 코드 기호 일치. cold에서는 코드와 기타·베이스·드럼 이벤트가 일치했으나 리드 이벤트의 완전 일치는 FAIL. 최초 관측 차이는 HDemucs WAV 4개의 최대 1 PCM16 단위다. 기타 WAV와 Basic Pitch 배열은 바이트 일치했다. 가사 캐시 단어 수 201 → 209, 리드 이벤트 689 → 709, 경계 대칭차 38개. 모든 tick의 음높이는 일치했다. 파형 미세 차이와 ASR 실행 차이의 인과는 확정하지 않았다.

## 재현

프로젝트 루트 PowerShell, 설치된 가상환경과 모델을 사용한다. --cold는 새 작업 폴더에 입력을 복사한다. 시간 측정과 해시를 포함해 매번 새 폴더를 만든다. 수정된 프로젝트로 다시 실행하면 그 버전의 설정을 읽는다.

```powershell
$py = '.\.venv\Scripts\python.exe'
$project = 'data/projects/acc840d7-ed7e-4faa-aba4-5a72d7078d22'
& $py -m quality.baseline $project
& $py -m quality.baseline $project --cold
& $py -m quality.real $project
```

이번 data/quality 하위 폴더
- E0-ee830b770b1b-1798615494732219200 (캐시)
- E0-f8dcccc4bac5-1798615505705913800 (cold, work/ 아래 중간 산출물)
- real-ff40aac40fa8-1798615873058780300 (실곡 E2 무정답 진단)

이전 E0는 그리드 이전 모든 악기의 독립 raw 이벤트를 저장하지 않았다. E0 점수에서 초 단위 원본을 역산하지 않았다. 비교용 기타 raw는 합성 E0에서만 디코더의 양자화 직전 후보를 기록한다. 실곡 E2의 raw는 새 실험 결과다.
