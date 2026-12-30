# Revision 3 채보 비교 · 2026-12-30

**실곡 E1/E2/SW6/E4 BLOCKED. 모델과 기본 악보 격자는 유지한다.** 프로젝트 MP4와 기존 input은 SHA-256 f8fba4bfb1244c4ed2a920e6182dea21fe8f3250654efc0d2a7843738d051332로 동일했다. 실제 개별 녹음과 동기화된 사용자 정답이 0세트다. 분리 WAV, 자동 생성 MIDI·악보, 편곡, 합성 결과는 실곡 정답에서 제외했다. 편집 기록이 없어 사람의 수정 횟수는 전부 미측정(null)이다. FP와 FN 합계로 대체하지 않았다.

## 결과와 채택 판단

[악기·음색별 실측표](revision3-results.md)는 기존 합성 10구간 150초에서 입력과 정답의 SHA-256을 대조한 결과다. E1은 정답 개별 신호를 주는 진단용 대조군이다. 홀드아웃 원시 시작 F1의 두 악기 평균은 E1 0.906, E2 0.159, SW6 0.300, E4 0.336이다. 믹스 세 경로 모두 R2의 평균 0.75와 파트별 0.65 기준에 미달했다. 실제 녹음의 판정은 별도로 BLOCKED다.

- 같은 Basic Pitch에서 E1 대비 E2는 기타 49개 중 21개가 건반으로 이동하고 27개가 사라졌다. 양자화 전에 이미 손실됐다. 분리와 그 출력에 대한 검출기의 반응을 구별하려면 실제 정답 stem이 필요하다.
- SW6는 기타 검출 0개, 건반은 지속 EP에서만 21개가 맞았다. 분리 직후 파형은 저장하지 않았으므로 SW6가 기타를 전부 제거했다고 단정할 수 없다. E4는 10구간 전체 토큰에 기타 프로그램이 없었고 홀드아웃에서 기타 32개를 건반으로 잘못 배정했다. 건반의 높은 재현율에도 FP가 40개다. 단순 합성 파형의 음색과 실제 악기 사이의 차이가 큰 한계다.
- 기존 → 새 격자에서 E1 기타 0.385 → 0.860, 건반 0.961 → 0.951이다. E2 기타 0.036 → 0.035, 건반 0.286 → 0.282다. 격자 변경으로 믹스 귀속 문제가 해결되지 않았고 건반에서 소폭 하락했다. 새 격자는 실험으로 유지한다. 기본 경로에는 원시 검출 보관과 가사 분리만 반영했다.
- 비용은 별도 프로세스의 10구간 경과시간 합과 Windows peak working set이다. 초기 모델 로드와 파일 읽기·검출·원시 저장을 포함하고 인터프리터 시작, 평가, PDF는 제외했다. E4 토큰 저장도 포함한다. E1/E2/E4는 순차 재실행해 원래 구간별 raw와 새 격자 지표가 일치함을 확인했다. SW6 초기 일부는 E4 및 테스트와 겹쳤으므로 동일 부하의 정밀 속도비로 사용하지 않는다. 초기 병행 E4는 160.60초, 단독 E4는 82.62초였다.

## 실행 전 검토와 범위

- [YourMT3 소스](https://github.com/mimbres/YourMT3)의 GPL-3.0과 [공식 가중치](https://huggingface.co/mimbres/YourMT3)의 Apache-2.0 표기를 구별했다. [비공식 ONNX](https://huggingface.co/ONLY4DarkKnight/YourMT3-plus-onnx)의 YPTF.MoE+Multi noPS, mc13_256_g4_all_v7_mt3f_sqr_rms_moe_wf4_n8k2_silu_rope_rp_b36_nops/last.ckpt 변환본을 사용했다. 이 변환본과 로컬 디코더 결과에만 적용한다. 공식 PyTorch 실행과의 동등성은 미검증이다. 16 kHz 모노, 32767 샘플, 13채널 직접 추론 후 tie를 연결했다. 프로그램 그룹 24·30은 기타, 0·2·80·88은 건반으로 집계했다. 그 외 악기는 이번 두 파트 평가에서 배제했다.
- [BS-RoFormer SW6 ONNX](https://huggingface.co/koidn/bs-roformer-sw-onnx) FP32 709,285,114바이트, [원본 미러](https://huggingface.co/enerjazzer/BS-ROFO-SW-Fixed)의 BS-Rofo-SW-Fixed.ckpt 출처. 원본 라이선스가 명시되지 않아 재배포와 기본 채택을 보류한다. 44.1 kHz 스테레오, 588800 샘플 청크, 50% 중첩, Hann 2048/512, 복소 마스크 4·5번만 복원 후 E1/E2와 같은 Basic Pitch 0.4.0을 적용했다. 공개 SHA256SUMS와 대조했다.
- Windows, Python 3.13, torch CPU, ONNX Runtime CPUExecutionProvider 4스레드. 두 ONNX 후보는 이 환경에서 실제 실행했다. Intel Arc에서 CUDA 사용 불가. DirectML과 NVIDIA GPU, 원본 학습 환경의 Windows 호환성은 미검증이며 VRAM 측정값도 없다. 외부 추론·음원 요청·업로드·유료 서비스 없이 공개 모델 파일과 형식만 수신했다. 모델은 무시되는 data/revision3 아래에만 있다. revision3/direct.py와 run.py에 사용 파일별 SHA-256을 고정했다.

## 시간축 실측

같은 보컬과 반주에 기존 ASR 201단어와 재실행 ASR 209단어를 교차 적용했다. 기존 분할 경로는 689개와 709개로 (시작, 길이, 음높이) 다중집합에서 41개 삭제·61개 추가였다. 새 경로는 425개와 425개, 삭제·추가 0개였다. 가사 앵커는 478개와 497개로 달랐다. 음표 개수 감소는 분할 제거 효과다. 가사나 음높이 정확도는 미측정이다. 코드 분석과 양손 편곡에는 가사 없는 음표를 전달한다. 기존 저장 악보는 재생성하지 않았다. Revision 2 보관 목록 29개 파일의 해시 변화는 0개다.

기타 원시 검출은 초 단위 시작·종료를, 드럼은 절대 샘플 위치를 새 생성 시 performance-<sha256>.json에 저장한다. 프로젝트 raw.json과 구분된다. 드럼은 선택한 시작점 이후의 타격만 포함한다. 가사·편집·양자화가 원시 파일을 덮어쓰지 않는다. 건반 기본 악보는 여전히 편곡이다. 보컬·베이스의 기존 격자 추출에는 새로운 타격 정밀도를 주장할 수 없다.

비교용 backend/timing.py는 tempoMap의 [절대 초, BPM] 구간을 적분한다. 4분음표당 8칸에서 양 끝을 독립 반올림하고 최소 1칸을 둔다. 스트럼·동시음·중복음마다 sourceIndex로 원시 시각을 찾는다. 격자에서 같은 칸으로 표시될 수 있다. 템포 변화 자동 검출은 검증하지 않았다. 기존 실곡 추정값 105 BPM을 고정한 무정답 감사에서 기타 raw 1122개가 기존 1018개, 새 투영 1122개였다. 건반 raw 580개가 기존 520개, 새 투영 580개였다. 잘못 검출한 음도 남으므로 개수 보존은 정확도나 가독성의 증거가 아니다.

## 재현

프로젝트 루트 PowerShell에서 실행한다. 기존 폴더를 덮어쓰지 않도록 새 이름을 사용한다. 모델 파일이 없다면 위 모델 카드의 해당 버전과 해시가 일치하는 로컬 파일이 필요하다. SW6는 data/revision3/bs_roformer_sw6.onnx, E4는 data/revision3/ymt/ 아래 encoder.onnx, decoder_step.onnx, vocab.json, ort_infer.py를 읽는다.

```powershell
$py = '.venv/Scripts/python'
$m = 'data/quality/signals/manifest.json'
$root = 'data/revision3/' + [guid]::NewGuid().ToString()
foreach ($name in 'E1','E2','E4','SW6') {
    & $py -m revision3.run $name $m "$root/$name"
    if ($LASTEXITCODE) { throw $name }
}
& $py -m revision3.report $m "$root/report" "$root/E1" "$root/E2" "$root/E4" "$root/SW6"
.venv/Scripts/python -m revision3.audit data/projects/acc840d7-ed7e-4faa-aba4-5a72d7078d22 data/quality/E0-f8dcccc4bac5-1798615505705913800/work/words-v5.json data/quality/real-ff40aac40fa8-1798615873058780300
& $py -m unittest discover -s tests
```

기존 R2 격자까지 함께 평가하는 명령은 다음과 같다.

```powershell
& $py -m revision3.report $m "data/revision3/report-$([guid]::NewGuid())" data/quality/E1-d9f7ee08d885-1798615748010215000 data/quality/E2-6054dae76ccb-1798615784339141300 data/revision3/E4 data/revision3/SW6
& $py -m revision3.tables data/revision3/final data/revision3/current
```

## 다음 검증 자료

사용 권한이 있는 동일 테이크의 15~30초 구간별 mix.wav, 실제 기타 guitar.wav, 실제 건반 piano.wav를 같은 시작·길이·샘플레이트의 stereo PCM16으로 제공한다. 악기 부재가 확인된 구간만 해당 무음 트랙을 쓴다. 클린·디스토션과 피아노·EP·신스 각각 개발용과 별도 곡의 홀드아웃, 두 곡 이상 풀밴드, 유니즌·스트럼·페달 지속·템포 변화가 필요하다. 자동 채보를 검수한 정답 또는 정렬된 MIDI와 실측 타격·종료 초, 페달 해제 기준, 박자와 템포 변경점을 함께 제공한다.

[기존 manifest 형식](quality-decisions.md)에 각 구간별 timbres 배열 [기타 음색, 건반 음색]을 추가한다. 허용 표기는 clean/distortion, piano/ep/synth이고 부재는 null이다. labels.json은 instrument(guitar 또는 piano), pitch(MIDI 정수), start/end(구간 시작 기준 초)를 가진 배열이다. tempoMap은 선택 항목이다. 모델별 출력에 대해 동일 검수자가 음표 추가·삭제·음높이·시작·길이·파트 변경을 한 건씩 기록하고, 검수 완료한 경우만 grid32Edits에 엔진별 기타·건반 횟수를 넣는다. 예를 들어 {"E4":{"guitar":3,"piano":2}}처럼 기록한다. 이 예시는 실측값이 아니다. 합성과 실곡은 별도 manifest로 실행한다.

