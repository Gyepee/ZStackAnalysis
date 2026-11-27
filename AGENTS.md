# ZStackAnalysis 작업 규칙

상위 [헌법](../AGENTS.md)을 따른다. 공통 데이터·설정 접근은 [DataGovernance](../DataGovernance/README.md)에서 시작한다.
Z-stack 작업 전에는 장비 사실(`facts_rig.md`)을 읽는다. FOV 크기 보정과 분석 산출물은 이 부처에 둔다.
공유 정렬 입력은 DataLibrary에 있을 수 있지만 원시 Z-stack 입력은 데이터 주소록(`../DataGovernance/facts_data_address_book.md`)을 따른다.

## 신원과 출처 (가장 중요)

- 모든 실행에 동물 ID, 촬영일, scan ID, session ID, 원본 경로, 해당되면 원본 채널, 원본 파일 신원을 기록한다. 입력이 여럿이면 모든 입력과 그 순서·역할을 기록한다.
- 모든 실행에 분석 파이프라인을 명시한다: 파이프라인 이름, 개발 상태, 방법 설명, 코드 버전, 해석된 전체 설정, 분석 시각. 결과를 막연히 "Z-stack 분석"이라고만 부르지 않는다.
- 데이터 신원과 파이프라인 신원을 실행 폴더, manifest·설정 사본, QC 기록, 그림 제목·메타데이터, 비교표에 모두 남긴다. 기억이나 주변 폴더 맥락 없이도 결과를 추적할 수 있어야 한다.
- 동물·날짜·scan/session·원본 역할·채널·파이프라인 중 하나라도 없거나 모호하면 실행·비교하지 않고 먼저 해결한다. 일정표나 파일 이름만으로 추정하지 말고 실제 업로드 파일과 메타데이터를 읽는다.
- 실행끼리 비교하기 전에 동물·촬영 묶음과 파이프라인·설정이 같은지 확인한다. 개발 중인 파이프라인의 다른 버전은 동등성을 시험하기 전까지 다른 방법으로 취급하고, 차이를 비교표에 적는다.

## 위치와 출력

- 폴더 구성과 실행·출력 규칙은 README.md(「무엇이 어디 있나」, 「실행·출력 규칙」)에 있다. 코드는 `src/`, 출력은 `results|scratch/<script>/<animal>_<date>_<label>/`이며 `src/output_rules.py`가 강제한다.
- 다른 실험자(aeltona, yoshikih)의 데이터는 `results|scratch/collab/<operator>/<script>/…`에만 둔다. FOV 크기 측정은 `fov_size_calibration/<date>_<rig>_<objective>/`에 둔다.
- 결정 사항은 `rules_zstack.md`, 열린 질문은 `questions_open.md`에 있다.
- 개발 중 실행·그림·실험 방법은 이 부처에 둔다. LabGraph에는 개발 산출물을 쓰지 않고, 골라서 시험을 마친 최종 결과만 넘긴다.

## 방법 원칙

- 스택은 밝기가 아니라 프레임 간 상관으로 판단하고, 주장마다 쓸 수 있는 깊이를 함께 적는다(자세한 기준은 `rules_zstack.md`).
- 기본 기준 영상은 쓸 수 있는 모든 프레임의 평면별 픽셀 중앙값(median)이다.
- 프레임과 중앙값 사이 상관은 기술용 QC다. 프레임을 조용히 버리지 않는다.
- 평균 투영(mean projection)을 기본으로 보여 주고, 최대 투영(max projection)은 비교용임을 분명히 표시할 때만 쓴다.
- 이 작업 흐름을 축 방향 움직임 보정이나 3차원 움직임 보정이라고 부르지 않는다.
- 출력에 ScanImage Z 좌표와 물리적 복셀 간격을 보존한다.
- 렌더·비교·공간에 관한 서술 전에는 `facts_rig.md`를 읽는다(장비별 원시 TIFF 뒤집힘 축, 대물렌즈와 축 방향 PSF, XY 픽셀 크기). 값은 `src/rig_geometry.py`로 `src/rig_geometry.json`에서 읽는다. 뒤집힘 축이나 픽셀 크기를 코드에 직접 적지 않고 `SI.objectiveResolution`을 쓰지 않는다.
