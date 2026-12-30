# Revision 2 · E1/E2 측정

**실곡 BLOCKED · 합성 E2 기준 미달 FAIL · 제품 채택 보류.** 아래 F1은 단순 신호 발생기가 지정한 이벤트에 한정된다. 원곡 재현이나 실제 악기 성능을 뜻하지 않는다.

## 실험 통제

15초 44.1 kHz stereo PCM16 10건. dev 6건은 독립 감쇠음, 피아노형, 중첩, 왜곡음+EP형, 드럼+저음만, 완전 무음이다. held-out 4건은 동음, 왜곡음+신스형과 타격·저음·보컬 대역 신호를 합한 band, 28ms 간격 strum, EP형 지속음이다. 독립 테스트 신호에 붙인 이름이다. 실제 기타·피아노·보컬 녹음이나 페달 데이터가 아니다. 120 BPM, 4/4, 시작 0초 고정. 분할은 생성 전 고정, 결과 확인 후 임계값 튜닝 없음. 합성음의 음색 계열이 분할 간 일부 겹치므로 곡 단위 일반화 검증이 아니다.

- E0 기타 대조군은 E2와 같은 HTDemucs 추론에서 얻은 기타만 v4 mono 16k PCM16 경로로 처리했다. 결과를 기존 guitar.transcribe와 대조했다. 건반 편곡은 제외했다. 별도 v4 전체 재현은 quality-baseline.md 참조.
- E1은 혼합 전 독립 정답 스템이다. E2는 같은 혼합 WAV에서 6-source 모델의 같은 forward 결과로 guitar와 piano를 함께 추출했다. float32 stereo NPY와 청취용 PCM16 WAV를 입력 레이트로 보존했다. 모델 내부 44.1kHz와 AMT용 22.05kHz 사이 리샘플링은 고역을 복구하지 않는다.
- E1/E2는 Basic Pitch와 같은 디코더를 사용했다. 기타 MIDI 40~88, 건반 21~108. 음역 외 신호를 다른 악기로 옮기지 않는다. 건반 전문 모델은 NOT RUN. 악기 구분은 스템에서 오며 AMT가 악기를 알아내지 않는다. E0→E2의 차이는 주로 입력 전처리이며 새 분리 모델과의 비교가 아니다.
- ±50ms, 동일 악기·MIDI 또는 드럼 종류, 최대 개수 일대일 매칭. offset 열은 onset 조건에 더해 |종료 오차| ≤ max(50ms, 정답 길이×0.2). 각 악기에서 전체 케이스 TP/FP/FN을 합쳐 F1을 구한 뒤 두 악기의 산술 평균을 계산했다. 정답과 예측 모두 없을 때 F1은 null, 한쪽만 있으면 0이다. 분모가 없는 P 또는 R은 null이다. 오귀속은 동일 악기 매칭 후 남은 정답과 타 악기 예측의 대응이며, 이미 맞힌 정답에 붙은 추가 예측은 중복이다.
- 각 실험별 config.json과 케이스 result.json에 해시, 환경, 시간과 프로세스 누적 최고 메모리를 남겼다. 매번 새 폴더에서 실행하고 이전 예측을 재사용하지 않는다. 모델 인스턴스는 프로세스 내 재사용한다. 입력·라벨 해시, 코드·설정·모델 해시를 포함하는 cacheKey를 기록한다.

## 합성 실측

| 분할 / 실험 | 기타 raw F1 | 건반 raw F1 | raw macro | 종료 포함 macro | 악보화 macro | 악보화 종료 포함 |
|---|---:|---:|---:|---:|---:|---:|
| dev E0 | 0.000 | — | — | — | — | — |
| dev E1 | 0.824 | 1.000 | 0.912 | 0.912 | 0.912 | 0.735 |
| dev E2 | 0.000 | 0.823 | 0.411 | 0.397 | 0.411 | 0.411 |
| held-out E0 | 0.036 | — | — | — | — | — |
| held-out E1 | 0.860 | 0.951 | 0.906 | 0.862 | 0.673 | 0.597 |
| held-out E2 | 0.035 | 0.282 | 0.159 | 0.100 | 0.161 | 0.054 |

| held-out raw | 정답 | 예측 | TP | FP | FN | P | R |
|---|---:|---:|---:|---:|---:|---:|---:|
| E0 기타 |49|6|1|5|48|0.167|0.020|
| E1 기타 |49|65|49|16|0|0.754|1.000|
| E1 건반 |49|54|49|5|0|0.907|1.000|
| E2 기타 |49|8|1|7|48|0.125|0.020|
| E2 건반 |49|36|12|24|37|0.333|0.245|

E2 raw 오귀속 행렬

| 정답 | 기타 검출 | 건반 검출 | 미검출 |
|---|---:|---:|---:|
| 기타 |1|21|27|
| 건반 |0|12|37|

별도로 기타 과검출 7, 건반 과검출 2, 기타 정답에 건반 중복 1. E1 오귀속 0. E2 무음 및 drums_bass에서 기타·건반 false notes는 모두 0. 무음 출력 RMS 0/0, drums_bass RMS 0.0000111/0.0000254.

| 사례 | 기타 SI-SDRi dB | 건반 SI-SDRi dB | 건반→기타 누설 dB | 기타→건반 누설 dB |
|---|---:|---:|---:|---:|
| overlap | -4.86 | +0.64 | -78.23 | -1.01 |
| distortion_ep | -1.76 | +0.68 | -72.63 | -2.14 |
| unison | -18.07 | -15.95 | -23.98 | -12.08 |
| band | -48.29 | -1.81 | -47.86 | -15.40 |

채널별 DC 제거 후 펼친 두 채널의 참조 투영으로 SI-SDR을 계산하고 혼합물 SI-SDR을 뺐다. 누설은 타 악기에서 목표 성분을 직교 제거하고 남은 벡터에 대한 추정 출력의 투영 계수 절댓값을 dB로 나타낸 진단값이다. 동음·다른 음원의 상관으로 영향을 받는다. 무음·완전 일치로 분모가 0이거나 분리 불가능한 공선 성분은 null이다. 작은 누설 값도 목표음 자체가 사라졌다면 좋은 결과가 아니다.

E1 10건 경과 합 19.77초 / peak 290,516,992 B. E2 및 짝지은 E0 합 105.38초 / peak 2,042,236,928 B. E2 분리 합 88.95초. 파일 프로브, 프로세스 시작, PDF 등 제외. CPU, VRAM 미측정.

## 재현

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m unittest discover -s tests -v
# signals 폴더가 없는 신규 환경에서만 최초 1회 생성
if (!(Test-Path data/quality/signals)) { & $py -m quality.fixtures }
& $py -m quality.bench E1
& $py -m quality.bench E2
# 다음은 이번 실행을 다시 집계하는 경로. 새 실행은 각 명령이 출력한 폴더로 바꾼다.
$e1 = 'data/quality/E1-d9f7ee08d885-1798615748010215000'
$e2 = 'data/quality/E2-6054dae76ccb-1798615784339141300'
& $py -m quality.report $e1 $e2
& $py -m quality.audit data/quality/signals/manifest.json $e1 $e2
& $py -m quality.evaluate data/quality/signals/unison/labels.json "$e2/unison/E2/raw.json" data/quality/unison-eval.json --parts guitar piano
# 새 실행 폴더에서만 실행. 기존 PDF는 덮어쓰지 않는다.
# & $py -m quality.export $e1 $e2
```

- data/quality/signals/manifest.json, 각 케이스 labels.json 및 정답 WAV. 별도 정답은 --manifest 경로와 --split dev 또는 --split held-out 사용.
- 각 run의 metrics.csv, 케이스별 time.json, result.json, E1 또는 E0/E2 하위 raw.json, quantized.json, score.json, review.json, MusicXML, PDF. raw는 시작/끝 초 단위며 재양자화하지 않고 별도 파일에 기록한다.
- data/quality/comparison-291ea7f0fcb0-1798615915629950900/{summary.json,comparison.csv,separation.csv}
- data/quality/trace-a867bec4c846-1798617531898490800/{summary.json,trace.csv}
- offline Edge 출력 후 56 PDF 87쪽 열기와 래스터화 확인. 페이지 내용·정확도와 무관하며 정밀 레이아웃 검수나 청취를 대체하지 않는다. 서버·편집·저장 테스트를 포함한 unittest 19건 실행. 기존 tests/browser.mjs의 격리 복사본 node data/quality/regression.mjs에서 127.0.0.1:5081만 허용하고 360px 업로드, Undo/Redo, 가사 편집, 저장·재열기와 PDF 다운로드를 확인했다. LAN 회귀는 NOT RUN.

