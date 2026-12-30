# 개발 로그
2026-12-30 명세 전체 검토. 상위 Git 루트 C:/work/side, 프로젝트에는 명세만 존재. Windows 26200, Python 3.13.15, Node 24.22, Intel Arc 130V, CUDA 도구 없음.
0. FFmpeg 표준화, CPU 대역 분리와 단음 추정, MusicXML 및 벡터 PDF를 합성 신호로 검증한다.
1. 검증한 경로를 로컬 프로젝트 저장소, 작업 큐, 재생 및 다운로드 화면으로 연결한다.
2. 원본 분리 보존, 편집 이력과 파트 선택, 편곡을 검증한다.
3. 모바일, 캐시, 취소와 복구를 점검한다. 실제 음악과 모델 평가는 별도 대기.
Phase 0 신호 경로 통과. python poc.py → data/{30,180}/signal.wav, 0.wav, 1.wav, raw.json, score.musicxml, score.pdf. PyMuPDF 직접 SVG 변환 시 빈 악보와 기호 오류 발생. Edge 인쇄로 교체 후 3페이지 렌더 확인. AI·실곡 대기. Phase 1 착수.
Phase 1 로컬 Flask + 기본 JS 선택. 단일 CPU 큐, 프로젝트별 JSON 원자 교체, 파일 SHA 기반 동일 프로젝트 재열기. python -m unittest discover -s tests -v 2건 통과(4형식, 손상 파일, 재사용, 삭제, SVG). 샌드박스 TemporaryDirectory ACL 오류로 UUID 테스트 폴더 사용. 브라우저 다운로드 검증 예정. Phase 2 편집 착수.
Phase 2 부분 구현. 3건 통과. 테스트 중 임시 업로드 파일 ResourceWarning 관찰. 마디 분할, 단일 파트, PATCH 충돌 및 원본 불변 검증. 편곡은 보류. Phase 3 일부 모바일 회귀 점검 시작.
Phase 3 부분 검증. 첫 E2E에서 요청 스레드가 Verovio 빌드 머신 글꼴 경로를 참조해 preview 500 발생. setDefaultResourcePath로 수정. node tests/browser.mjs 재실행 통과. 360px Edge 터치 에뮬레이션에서 업로드, 가로 폭, 45→47 수정, Undo/Redo, 저장, 재열기, SVG, PDF 200 확인. data/edited.pdf를 PNG로 열어 첫 음 변경 확인. 실제 모바일과 재생 청취 미검증.
테스트 요청 스트림 명시적 close 후 ResourceWarning 해소. docs/tests.log 5건 성공. pip check 정상. PowerShell 가상환경 ensurepip 실패로 --without-pip 및 호스트 pip --python 사용.
AT-01 통과(오디오 트랙 MP4 포함), AT-02/03 신호만 검증, AT-04/05 마디 합과 편집 일부, AT-06 미실행, AT-07 총보와 수정본 확인(개별은 XML만), AT-08 동일 파일 재사용, AT-09 에뮬레이션만, AT-10 손상 파일 및 대기 취소만, AT-11 프로젝트 삭제와 잘못된 경로 확인, AT-12 대기.
다음 작업은 권한 있는 실곡과 기준 악보 확보, 분리 모델의 라이선스·CPU 호환성 및 자원 비교 후 어댑터 선정, 드럼 전용 검출과 박자 추정이다. 이후 동적 파트 편곡, 마디 기준점, 다성 편집, PDF 비동기화, 캐시 분리, LAN/PWA 검증 필요. AI와 GPU 실험은 미실행이며 전체 P0 미완료.

2026-12-30 YouTube URL 입력 및 POST /youtube 구현. 영상 ID로 기존 프로젝트 → 직접 연결 파일 → data/youtube 보관함 순서로 조회한다. 외부 영상 수집 없이 로컬 파일로 분석한다. 미연결 시 422, 잘못된 호스트 400. FFmpeg 합성 영상+440 Hz MP4로 URL 단독 분석, MIDI 69 검출, 링크 별칭, 삭제 및 파일 재연결 확인. API 포함 6건 통과(docs/tests.log), node --check frontend/main.js 통과. 신규 폼 브라우저 E2E는 미실행.

## 합주 악보 5종
2026-12-30. backend/sheets.py에서 기존 mix.wav를 사용해 8분음표 격자 멜로디와 베이스, 주파수 대역별 타격, 장·단3화음 추정을 수행한다. 피아노 양손과 기타 3화음은 규칙 편곡. app.py의 POST /projects/{id}/sheets로 백그라운드 생성 후 variants에 독립 저장한다. frontend에서 마디·박·음명, 코드 교정 및 동시음 편집 지원.
초기 검토에서 긴 곡 25줄이 한 페이지에 몰리는 오류 → 4마디 단위 줄바꿈과 명시적인 페이지 구분 적용. 고정 120 BPM 4/4로 보관된 197초 입력을 읽기 전용 검증. 5종 계산 0.841초(렌더 제외, 1회), lead/piano/drums/bass/guitar 각각 4/7/4/4/4 페이지 SVG. 코드 표기 15→33/198구간. 나머지 165구간 미확인. 표기 수는 정확도 지표가 아니다. 기존 프로젝트는 변경하지 않았다.
7개 자동 테스트 통과. 360px 터치 E2E로 5종 전환과 Cmaj7 수정 저장 확인. check_sheets.py 초기 인쇄에서 긴 저음이 잘게 끊어지는 사례 발견. 저역 피크 추정과 지속음 병합, 피아노 중괄호 적용. 악기별 분리, 자동 박자 추정, 레퍼런스 기반 정확도 평가는 미완료.

## BPM 자동 측정 · URL 기능 삭제 · 스케일 기반 코드 추정
2026-12-30. backend/tempo.py에서 스펙트럼 변화량의 자기상관으로 BPM 추정. 기존 프로젝트는 처음 열 때 별도 작업으로 측정하고 편집 데이터는 유지한다. URL 폼, 라우트, 보관함 조회와 사용 안내 제거. 기존 음원 파일은 보존했다.
backend/tonality.py, backend/sheets.py에서 배음과 음정 연속성, 선율과 저음의 지속 시간, 원음 크로마를 활용해 24개 장단조를 비교하고 구간별 3화음 후보에 조성 및 베이스 근거를 가산한다. 조표와 스케일 표시 추가. 보컬 분리는 미구현이다.
초기 200 BPM → 100 BPM 오류는 반주기 근거를 반영해 수정. 단일 입력 프로필 정규화와 가변 BPM 마디 테스트 수정. docs/tests.log 8건 성공. 60~200 BPM 중 10개 클릭 신호, 무음, 지속음, 저장본 유지, URL 404, 장단조, 모호한 화음, 조표 검증. node tests/browser.mjs 360px Edge 성공(96 BPM 자동 입력 및 재적용, URL 폼 부재, 5종 전환, 편집, PDF).
약 197초 로컬 입력 읽기 전용 실행에서 105 BPM, E major 추정. 112/173구간 코드 표기. 120 BPM 고정 비교 33/198→130/198. 추정 수는 정확도가 아니며 기준 악보 검증은 대기. 새 알고리즘 사용 시 기존 5종은 사용자 확인 후 재생성한다.

## 보컬 가사·실제 음원 분리·다이아토닉 제약
2026-12-30 HDemucs 4분리 + Whisper small 한국어 로컬 인식 설치 및 기존 스테레오 원본 실행. scripts/install-ai.ps1과 requirements-ai.txt 추가. 최초 전 구간 누락 및 후렴 반복 인식 실패를 확인하고 단어 점수, 보컬 에너지, 짧은 구간 재시도 및 원음 재검토를 적용했다. 후반 160~190초는 여전히 불완전하다. 가사 없는 간주에 반주 선율만 표기하고 한글 폰트 등록, 16분음표 빔, 가사 편집 및 분리 트랙 듣기 적용.
기존 프로젝트 v1은 프로젝트 내 before-ai.json 보존, v2에 분리 결과 반영. 105 BPM E major 추정, 자동 코드 143/173, 미확인 30. 일곱 다이아토닉 3화음 이외의 자동 표기 없음. 478개 음표에 가사 배치, 반주 선율 음표 76개에는 자동 가사 없음. 개별 기타·건반 분리와 정답 대비 검증은 미완료.
python -m unittest discover -s tests -v 11건 통과. node tests/browser.mjs 360px 한글 가사 저장·표시 및 조성 지정 통과. 실제 분리 캐시 사용 POST /sheets와 4개 WAV Range 206 확인. 기존 서버는 코드 재시작 필요.

## v4 화성·기타·드럼
2026-12-30 v3 상태를 프로젝트 폴더 before-band-v3.json에 보관한 뒤 v4로 갱신. lead/piano/bass 음표 동일성 및 guitar.wav HTTP 206 확인. 모달 인터체인지, 다음 화음으로 해결되는 V7 및 SubV7, 다이아토닉 7화음 평가와 수동 코드 교정, 선택 구간 재생 추가. E major 105 BPM 조건에서 173개 구간 중 다이아토닉 151, 미확인 20, 차용 후보 1, 세컨더리 후보 1, SubV7 후보 0. 4마디와 54마디는 사람의 확인 필요.
기타는 HTDemucs 6s 별도 추출 및 Basic Pitch ONNX 적용. 기타 683개 시작 위치 중 동시음 255개. 드럼은 16분음표 타격과 대역별 에너지 검출로 변경해 시작 위치 569개. 추정 이벤트 수는 정확도 지표가 아니다. 기타와 드럼 각 7쪽, 멜로디 6쪽의 *-v4.pdf를 렌더링해 확인. 원본 프로젝트 자료와 분리 캐시는 data/projects 아래에 유지.
python -m unittest discover -s tests -v 14개 성공, python benchmark_drums.py 실행, node tests/browser.mjs 모바일 회귀 성공, pip check 통과. 실곡 정답 악보 비교, 탐·심벌 자동 분류, 기타 파트별 분리 및 전조 대응은 남은 과제.
Revision 2 시작. 0-A 우선 검토. data/quality/v4 소스 스냅샷, project-before.json 원본·캐시·편집 해시 기록. 기존 197초 입력에 검수 라벨 및 독립 정답 스템 없음. 실곡 정확도 BLOCKED. E0 → 평가기 → E1/E2 순서로 격리 실행.
E0 캐시 재현. piano_arrangement 분리, 복사본 파생 출처 명시, 저장본 변경 없음. 105 BPM 및 4파트 이벤트와 코드 기호 일치. 실곡 품질 BLOCKED. 격리 cold 재실행 시작. 다음은 정답 평가기.
평가기 단위검사 5건 실행. 일대일 매칭·오프셋·동음·오귀속·무음·드럼·SI-SDRi 검증. 정답 없는 실곡에는 적용하지 않음. 진단용 독립 신호 및 E1/E2 준비.
E1 15초 합성 신호 10개 개별 스템 분석 완료. clean 기타 7 정답 12 검출 7 일치, piano 정답 21개 21 일치. 합성 진단만 허용. 설정 고정 후 E2 동일 혼합물의 동시 기타/건반 분리 시작.

## Revision 2 · 진단 종료
2026-12-30 E0 cached 일치, cold 리드 이벤트 완전 동일성 FAIL. 실곡 정확도 BLOCKED. E1/E2 진단은 기존 모델로 수행했고 default 변경 및 신규 모델·서비스 도입 없음. 실제 건반과 v4 편곡을 분리했으며 기존 사용자 프로젝트 파일의 SHA-256을 대조했다.
합성 held-out 4건 raw 피치+onset macro F1 E1 0.906 → E2 0.159 (합성 기준 미달 FAIL). E1 기타 raw 0.860 → 악보화 0.385. 분리와 그리드 손실을 별도로 확인했다. 실제 밴드에서 같은 원인인지 확인할 정답은 없다. E2 미채택. 공통 악기 오귀속, 누설, 무음, 단계별 trace는 data/quality에 저장.
실곡 197초 E2에서 기타·피아노를 한 번의 6-source 경로에서 독립 추출해 48kHz stereo로 저장했다. 동음 79쌍은 삭제하지 않고 검토 후보로 남겼다. 실곡 오류율, 전문 AMT 비교, 전 파트 raw·LAN 검증은 미완료. 단위/API 19건, 360px 로컬 편집 회귀, 격리 PDF 출력은 기능 검증에 한정한다.
재현 및 다음 입력은 docs/quality-baseline.md, docs/quality-benchmark.md, docs/quality-decisions.md 참조. 우선 실제 동시 연주 15~30초의 정렬된 믹스·기타·건반 원트랙 및 검수 라벨 요청.

## Revision 3 — 2026-12-30
실녹음 개별 트랙과 사용자 정답 미확보로 실곡 E1/E2 BLOCKED. 기존 분리 WAV는 정답에서 제외. R2 평가기와 결과는 읽기 전용으로 사용한다.
가사 A/B 재생에서 689/709개로 달라지던 멜로디가 425/425개로 고정됐다. 프로젝트 29개 파일 해시 변화 0. E4 합성 홀드아웃 기타 0, 건반 0.672. SW6 CPU 추론 진행 중.
