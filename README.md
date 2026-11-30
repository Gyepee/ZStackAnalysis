# ZStackAnalysis

Z-stack·단일 평면 촬영 분석과 장비(rig) 보정. 공통 데이터·설정·온톨로지는
[DataGovernance](../DataGovernance/README.md)에서 시작합니다.

## 무엇이 어디 있나

| 항목 | 종류 | 내용 |
|---|---|---|
| `rules_zstack.md` | 의도 | 확정된 결정과 근거. 사용자 결정으로만 바뀝니다 |
| `questions_open.md` | 상태 | 아직 열린 질문. 확인 시각이 적혀 있습니다 |
| `facts_rig.md` | 사실 | rig별 반전축·오브젝티브·NA·XY 캘리브레이션 설명 |
| `log_session_findings.md` | 기록 | 세션별로 알아낸 것 한 줄씩 |
| `src/` | 코드 | 재사용 스크립트, `rig_geometry.json`(보정값 단일 출처), `frozen_pipeline/`(고치지 않는 레시피) |
| `fov_size_calibration/` | 측정 | 오브젝티브별 FOV 크기(µm/px) 측정 결과. git 추적 |
| `outputs/` | 결과 | 분석 결과. git 제외, 덮어쓰지 않음 |
| `scratch/` | 시험 | 시험 실행. git 제외, 언제든 삭제 |

**반전축이나 픽셀 크기를 스크립트에 직접 적지 않습니다.** 값은
`src/rig_geometry.json`에만 있고 `src/rig_geometry.py`로 읽습니다.
`SI.objectiveResolution`은 두 rig 모두에서 틀렸으므로 쓰지 않습니다.

## 동물별 큐보이드 결과 찾기

`outputs/render_cuboids/`에 결과가 없다고 원본 촬영이 없는 것은 아닙니다.
잘못된 XY 보정으로 만든 과거 결과는 2026-09-12에 삭제했습니다(`rules_zstack.md`).
새 동물은 DataGovernance의 `raw ls --animal …`에서 실제 업로드를 찾고,
명세서·TIFF 헤더를 확인한 뒤 `build_volumes` → `render_cuboids` 순서로 재생성합니다.
브라우저 목록과 실제 폴더 이름이 다르면 조회 시각과 현재 파일을 다시 확인하고,
이름이 비슷한 scan을 추정으로 대체하지 않습니다.

| 동물 | 촬영일 / rig | 렌더 결과 |
|---|---|---|
| ROS-2335 | 2026-08-27 / bench2p | [A/C 및 QC](outputs/render_cuboids/ROS-2335_2026-08-27_bench2p/) |
| ROS-2335 | 2026-09-10 / mini2p | [A/C 및 QC](outputs/render_cuboids/ROS-2335_2026-09-10_mini2p/) |
| ROS-2338 | 2026-09-11 / bench2p | [A/C 및 QC](outputs/render_cuboids/ROS-2338_2026-09-11_bench2p/) |
| ROS-2338 | 2026-09-11 / mini2p | [A/C 및 QC](outputs/render_cuboids/ROS-2338_2026-09-11_mini2p/) |

각 결과의 `cuboid_grid_common_scale.png`에서 시작하고 `provenance.json`으로
입력·설정·QC를 확인합니다. 결과는 로컬 산출물이므로 다른 머신에는 없을 수 있습니다.
새 렌더는 프레임/평면·Z step도 표시합니다. 프레임 수는 median 추정과 촬영 시간에,
평면 수·step은 깊이 범위와 샘플링에 영향을 줍니다. C의 opacity는 전체 깊이로
정규화하므로 다른 깊이 범위의 표시 밝기를 신호 크기로 직접 비교하지 않습니다.

## 실행·출력 규칙

1. **저장소 루트에서 실행합니다:** `python3 src/<스크립트>.py …`. 단일 평면 촬영의 suite2p 활성 확인은
   [ImagingQC](../ImagingQC/README.md)에서 합니다.
2. **출력 경로는 항상 인자로 줍니다.** 코드 옆(`src/`)에는 아무것도 쓰지 않습니다.
3. **출력 위치 이름은 `<뿌리>/<스크립트 이름>/<동물>_<촬영일>_<라벨>/`입니다.**
   - 뿌리: 확정 결과는 `outputs/`, 시험은 `scratch/`. FOV 크기 측정만 예외로
     `fov_size_calibration/<측정일>_<rig>_<오브젝티브>/`에 씁니다.
   - 스크립트 이름: 결과를 만든 파일 이름 그대로입니다. 그래서 `ls outputs/`가
     실제로 돌린 분석 목록이 됩니다.
   - 라벨: 밑줄 없이 대상을 적습니다(`scan9G25Q5Z6`, `bench2p`, `nikon-10x-0.3`).
   - **다른 연구자(aeltona, yoshikih) 데이터는 `<뿌리>/collab/<연구자>/<스크립트 이름>/<동물>_<촬영일>_<라벨>/`**
     에만 씁니다. jisooj 데이터와 섞이지 않게 `output_rules.py`가 양방향으로 막습니다.
   - `src/output_rules.py`가 검사하고, 어긋나면 실행하지 않습니다.
4. **`outputs/`의 완료된 폴더는 고치거나 덮어쓰지 않습니다.** 조건이 바뀌면 라벨을
   바꿔 새 폴더로 실행합니다.
5. **확정할 결과는 처음부터 `outputs/`로 실행합니다.** `scratch/`에서 옮기면 안의
   provenance 경로가 거짓이 됩니다.
6. **원시 명세서가 없거나 틀리면 고치기 전에 사용자와 확인합니다.**
   [명세서 템플릿](../DataGovernance/contract_collection_manifest.md)과 TIFF 헤더로
   초안을 만들어 보여주고, 확인받은 값만 씁니다. 교정 스크립트나 원본 사본은 남기지
   않고 `log_session_findings.md`에 한 줄만 적습니다.
7. **스크립트 없이 만든 결과**는 `outputs/manual_<무엇>/`에 두고 만든 방법을 적습니다.

## 루틴

새 세션이 올라오면 먼저 명세서가 있고 헤더와 맞는지 봅니다(규칙 6). 그다음 순서대로 실행합니다. 아래 예시는 이미 실행된 것이라 같은
경로로 다시 돌리지 않습니다. 새 데이터에서는 동물·날짜·라벨을 바꿉니다.

### 1. Z-stack → median 볼륨

기본 볼륨은 평면별 전체 프레임의 pixelwise median입니다. 프레임–median 상관은
QC로만 기록하며 자동 제외하지 않습니다. 이후 공간 투영은 mean을 기본으로,
maximum은 비교용으로 표시합니다. 과거 filtered-mean 결과와는 다른 방법이며
기존 결과를 덮어쓰지 않고 새 라벨로 실행합니다.

bench2p·mini2p 촬영은 메인 원시 루트 `/datajoint-data/data/jisooj`에 있습니다(`QC/`는 2026-10-02 합침). z-stack은 명세서 `acquisition_type`으로 고릅니다.

```bash
python3 src/build_volumes.py \
    --data-root /datajoint-data/data/jisooj \
    --animal ROS-2338 --date 2026-09-11 \
    --scans scan9G25Q5Z6 scan9G25Q8VL \
    --output-root outputs/build_volumes/ROS-2338_2026-09-11_bench2p
```

mini2p QC는 ScanImage 설정 때문에 setup이 `unknown`으로 해석되므로 게이트를
명시적으로 넓힙니다. 실제 해석된 값은 provenance에 그대로 남습니다.

```bash
python3 src/build_volumes.py \
    --data-root /datajoint-data/data/jisooj \
    --animal ROS-2338 --date 2026-09-11 --scans scan9G25VDIC \
    --allow-setup bench2p unknown \
    --output-root outputs/build_volumes/ROS-2338_2026-09-11_mini2p
```

### 2. 큐보이드 렌더

```bash
python3 src/render_cuboids.py \
    --volume-root outputs/build_volumes/ROS-2338_2026-09-11_bench2p \
    --output      outputs/render_cuboids/ROS-2338_2026-09-11_bench2p \
    --methods AC          # A=oblique MIP, B=alpha composite(historical), C=depth
```

A와 C가 상보 쌍입니다 — A는 밝기가 실제 신호(깊이 순서 없음), C는 깊이별 대비를
평탄화(측광 의미 없음). **신호가 없는 깊이에서 C는 노이즈를 신호처럼 그립니다.**
아래쪽 프레임 상관 곡선과 같이 읽으세요.

### 3. 스택 하나 자세히 보기

```bash
python3 src/inspect_stack.py \
    --volume-root outputs/build_volumes/ROS-2338_2026-09-11_bench2p \
    --scan scan9G25Q5Z6 \
    --output outputs/inspect_stack/ROS-2338_2026-09-11_scan9G25Q5Z6
```

깊이 프로파일, 실제 복셀 비율의 X–Z 측면도(축방향 FWHM 막대 포함), 깊이별 평면.

### 4. 단일 평면 촬영 (fov_qc) → mean/max

```bash
python3 src/make_fov_projections.py \
    --session /datajoint-data/data/jisooj/JJ_ROS-2338_2026-09-11_scan9G25VJCZ_sess9G25VJCZ \
    --output  outputs/make_fov_projections/ROS-2338_2026-09-11_mini2p
```

### 5. 명세서 없는 / 다채널 스택 (콜라보)

세션 identity는 `src/collab_sessions/<동물>_<촬영일>_<연구자>.json`에 선언하고
파일 헤더와 대조해 검증합니다. 채널이 인터리브된 경우 분리한 뒤 동일한 레시피를
적용합니다. 어느 검출기가 어느 라벨인지는 **세션마다 측정**하고 다른 세션 결과를
재사용하지 않습니다.

```bash
ID=src/collab_sessions/ROS-2350_2026-09-11_aeltona.json
V=outputs/collab/aeltona/build_multichannel_volume/ROS-2350_2026-09-11_scan9G25U4GJ/volumes
for wl in 920 1050; do for ch in 0 1; do
  python3 src/build_multichannel_volume.py --identity $ID --wavelength $wl --channel $ch --output-root $V
done; done
python3 src/measure_channel_selection.py --runs $V \
    --output outputs/collab/aeltona/measure_channel_selection/ROS-2350_2026-09-11_scan9G25U4GJ
python3 src/render_two_colour.py \
    --green-run   $V/ROS-2350_2026-09-11_920nm_ch3 \
    --magenta-run $V/ROS-2350_2026-09-11_1050nm_ch4 \
    --bridge-run  $V/ROS-2350_2026-09-11_1050nm_ch3 \
    --channel-evidence outputs/collab/aeltona/measure_channel_selection/ROS-2350_2026-09-11_scan9G25U4GJ/channel_selection.json \
    --output      outputs/collab/aeltona/render_two_colour/ROS-2350_2026-09-11_scan9G25U4GJ
```

### 6. 오브젝티브 XY 캘리브레이션 측정

새 오브젝티브를 달았을 때. 같은 시야를 stage X만 움직여 4~5장 단일 평면으로
찍으면(한 스텝이 시야의 절반쯤) 약 4분이면 끝납니다.

```bash
python3 src/measure_fov_size.py \
    --data-root /datajoint-data/data/jisooj \
    --animal ROS-2338 --date 2026-09-11 \
    --scans scan9G25QSLX scan9G25QT4I scan9G25QS6X scan9G25QTMG scan9G25QROY \
    --objective nikon_10x_0.3 \
    --output fov_size_calibration/2026-09-11_bench2p_nikon-10x-0.3
```

결과의 `um_per_px`와 `reference_zoom`을 `src/rig_geometry.json`의 해당 오브젝티브
블록에 `status: measured`로 옮겨 적습니다. 2026-09-14에 옮긴 원시 경로로 다시 실행해
1.131032226809358 µm/px가 그대로 재현됐습니다.
**thorlabs_10x_0.5는 아직 미측정이라 nikon_10x_0.3 값으로 대체 중입니다** —
[questions_open.md](questions_open.md) 참조.

## 렌더 메소드 개발 상태 (2026-09-15)

볼륨 생성 방법(median / 과거 filtered mean)과 아래 표시 방법은 별도입니다.

| 메소드 | 내용 | 상태 |
|---|---|---|
| A | 전체 밝기 정규화 + oblique maximum projection | 유지; 최대 투영 비교용 |
| B | 전체 percentile + asinh + 고정 평면 opacity | 역사적 비교용으로 보존; 기본 단색 AC에서 제외 |
| C | 깊이별 정규화 + asinh + threshold + 물리 간격을 반영한 opacity | 유지 |
| D | C와 같은 입력 cutoff를 asinh 전에 적용; 이후 threshold는 0 | 실험적; 두 색 renderer의 `--methods CD` |

B는 삭제하지 않았습니다. 과거 잘못된 XY 보정으로 생성된 결과 폴더의 삭제는
메소드 B 코드의 폐기와 다릅니다. D는 cloud의 정체를 판별하거나 soma/axon을
선택적으로 보존하는 방법이 아닙니다. C와 D는 같은 볼륨으로 비교하며, 기존
filtered-mean 볼륨을 쓰면 새 median 결과라고 부르지 않습니다.
D는 정규화 직후 threshold를 적용하므로 asinh뿐 아니라 공간 재표본화와의
순서도 달라집니다. 두 효과가 포함된 transfer-function 비교입니다.

자동화 시험 출력은 `outputs/automation_v1/zstack_median/<동물>_<촬영일>_<촬영·판·실행식별자>/`로 분리한다. 기존 생성기와 보정값을 사용하며 과거 결과를 덮어쓰지 않는다.
