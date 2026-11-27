# 규칙: Z-stack 분석

확정된 결정과 그 근거다. 사용자 결정으로만 바꾸고 날짜를 붙인다. 아직 열린 항목은 [questions_open.md](questions_open.md), 측정된 장비 값은 [facts_rig.md](facts_rig.md), 촬영별 발견은 [log_session_findings.md](log_session_findings.md)에 있다.

## 2026-09-11 확정

**XY 픽셀 크기는 파일에서 읽지 않고 측정값을 쓴다.** `SI.objectiveResolution`은 장착된 대물렌즈를 따라가지 않는다. 39.8402라는 값이 대물렌즈 교체 전후, 모든 실험자의 bench2p TIFF에 똑같이 들어 있다. 이 값은 nikon_16x 보정값이라 10× 대물렌즈에서는 1.55배 틀린다. 측정값은 **zoom 2.5에서 1.13 µm/px, ±3%, 시야 약 580 µm**다. 근거와 방법은 [fov_size_calibration/2026-09-11_bench2p_nikon-10x-0.3/](fov_size_calibration/2026-09-11_bench2p_nikon-10x-0.3/)에 있다.

**보정값은 장비가 아니라 대물렌즈의 속성이다.** 픽셀 크기는 `src/rig_geometry.json`에서 `(objective, zoom)`으로만 찾는다. 분석 스크립트가 자기 값을 따로 들고 있지 않는다.

**manifest에 `objective`를 기록한다.** 당시 있던 manifest 39개 모두에 소급해 채웠다. 이 값은 측정이 아니라 실험자의 진술이며 데이터에서 되살릴 수 없다.

**렌더 방법은 A와 C를 함께 쓰고, B는 과거 기준으로 둔다.** A(비스듬한 최대 투영)는 밝기가 정직하지만 깊이 순서가 없다. C(깊이 보정)는 깊이마다 무엇이 구분되는지 보여 주지만 밝기가 광도 측정값이 아니고, 신호가 남지 않은 곳에서는 잡음을 신호처럼 그린다. 둘은 서로 다른 방향으로 실패하므로 함께 읽는다. B는 A의 전역 백분위 하한에 가림(occlusion) 변수를 µm가 아니라 평면 단위로 고정한 것이라 C로 대체한다.

**스택은 밝기가 아니라 프레임 간 상관으로 판단한다.** 상관이 약 0.2보다 낮으면 어떤 정합 추정이나 재구성도 의미가 없다. 그날 가장 밝았던 스택들은 쓸 수 있는 평면이 하나도 없었다.

## 2026-09-12 확정

**과거 결과는 지우고 방법만 남겼다.** 잘못된 XY 보정으로 계산한 분석 실행 8 GB를 삭제했다. 피해 가며 읽는 것보다 다시 계산하는 편이 싸다. 실제로 실행된 모듈 세 개는 `src/frozen_pipeline/`에 옮겨 고정했고, 그 폴더의 나머지는 출력물이었다.

**코드는 `src/`, 출력은 `results/` 또는 `scratch/` 아래 `<script>/<animal>_<date>_<label>/`, FOV 크기 측정은 `fov_size_calibration/<date>_<rig>_<objective>/`에 둔다.** `src/output_rules.py`가 강제하고 규칙은 README에 있다. (2026-09-14에 `scripts/`·`runs/`에서 바꿈.)

**thorlabs_10x_0.5는 `assumed`가 아니라 `substituted`다.** 이 렌즈의 픽셀 크기는 측정한 nikon_10x_0.3 값을 대신 쓴 것이다. 같은 200 mm 튜브 렌즈에 붙은 공칭 10× 대물렌즈 둘은 시야가 같아야 한다는 근거다. 2026-09-08까지 jisooj의 모든 bench2p 촬영이 이 값에 의존한다.

## 2026-09-14 확정

**jisooj의 모든 촬영(Z-stack 포함)은 주 원본 폴더 `/datajoint-data/data/jisooj`에 있다.** 행동 없는 촬영을 담던 임시 `QC/` 폴더(2026-09-10 ~ 09-28)는 업로드 목적지를 하나로 하려고 2026-10-02에 합쳤다. Z-stack은 폴더가 아니라 manifest의 `acquisition_type`으로 고른다. 원시 Z-stack은 `--data-root /datajoint-data/data/jisooj`로 읽는다.

**manifest가 없거나 틀리면 저장된 스크립트가 아니라 사용자와 함께 고친다.** [템플릿](../DataGovernance/contract_collection_manifest.md)과 TIFF 헤더로 초안을 만들고, 헤더에서 온 값과 사용자가 정해야 할 값을 구분해 보여 준 뒤, 사용자가 확인한 것만 쓰고 [log_session_findings.md](log_session_findings.md)에 한 줄 남긴다. manifest와 헤더가 다르면 `acquisition_type`(`SI.hStackManager.enable`)과 `z_stack.start_um`/`end_um`은 헤더 값을 초안 기본값으로 한다. 일회성 수정 스크립트와 수정 전 사본은 남기지 않는다(2026-09-08~14 것은 2026-09-14에 지웠고 git commit `b8342e8`에 남아 있다).

**`JJ_ROS-3338_2026-08-21_scan9G1T9SOK`는 이름까지 ROS-2335로 바꿨다.** 폴더와 TIFF 이름을 바꿨고, 헤더에는 원래 라벨이 없었다.

## 2026-09-15 확정

**공동 연구자 데이터는 별도 결과 폴더 `results|scratch/collab/<operator>/<script>/<animal>_<date>_<label>/`에 둔다**(aeltona, yoshikih). jisooj 데이터와 섞이지 않도록 `src/output_rules.py`가 서로의 폴더에 쓰는 것을 막는다. ROS-2349 폴더 세 개는 내용 그대로 옮겼다. 출처 기록에는 옛 절대 경로가 남아 있지만 렌더러가 출처 파일 옆에서 찾아 해결한다. 공동 연구자 데이터의 촬영 신원은 `src/collab_sessions/<animal>_<date>_<operator>.json`에 선언하고, 채널과 표지의 대응은 촬영마다 측정한다(`measure_channel_selection.py`). 다른 촬영에서 가져오지 않는다.

## 다시 찾아낼 필요 없는 것들

- **정합 전에는 반드시 고역 통과(high-pass) 필터를 건다.** 이것으로 XY 보정(흩어지던 결과가 뚜렷한 정점이 됨)과 두 색 정렬(기각되던 이동이 다른 축에서 검증됨)을 살렸다. 걸지 않으면 조명 분포가 상관을 지배한다.
- **측정한 이동량은 그것이 상관 최대값인지로 검증한다.** 0배·2배·반대 방향 이동에서 상관이 떨어져야 한다. 두 채널의 SNR이 다르면 skimage의 오차 항은 포화되어 잘못된 이동을 잡지 못한다.
- **맞추기 전에 어떤 쌍이 기하학적으로 겹칠 수 있는지 확인한다.** 겹칠 수 없는 쌍까지 맞췄더니 실제 1.13 대신 4.20 µm/px가 나왔다.
- **위상 상관은 값이 한 바퀴 돌아 겹친다.** 512 px 프레임에서 200–450 px 이동이면 +372와 −140을 구분할 수 없다. 겹침으로 정규화한 NCC를 쓴다.
- **스테이지 절대 좌표는 항상 `SI.hMotors.axesPosition`에 기록돼 있었다.** `samplePosition`은 실험자가 잡은 영점 기준이다. 촬영 방법을 바꿀 필요는 없었다.
- **`SI.hChannels.channelSave`가 목록이면 페이지가 채널별로 번갈아 들어 있다.** `slice * frames_per_slice + i`로 색인하는 코드는 두 검출기를 조용히 평균해 버린다.
- **이 데이터의 한계는 움직임이 아니다.** suite2p는 98초 촬영을 표준편차 0.4 px로 정합하고 버리는 프레임이 없었다. 2026-09-11 스택에서 QC 기준을 넘은 흔들림 값은 모두 상관이 너무 낮아 어떤 추정도 의미 없는 평면에서 나왔다.
