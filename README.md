# ZStackAnalysis

Z-stack·단일 평면 촬영 분석과 장비(rig) 보정. 공통 데이터·설정·온톨로지는
[DataGovernance](../DataGovernance/README.md)에서 시작합니다.

## 무엇이 어디 있나

| 항목 | 종류 | 내용 |
|---|---|---|
| `rules.md` | 의도 | 확정된 결정과 근거. 사용자 결정으로만 바뀝니다 |
| `open_questions.md` | 상태 | 아직 열린 질문. 확인 시각이 적혀 있습니다 |
| `rig_facts.md` | 사실 | rig별 반전축·오브젝티브·NA·XY 캘리브레이션 설명 |
| `session_findings.md` | 기록 | 세션별로 알아낸 것 한 줄씩 |
| `src/` | 코드 | 재사용 스크립트, `rig_geometry.json`(보정값 단일 출처), `frozen_pipeline/`(고치지 않는 레시피) |
| `results/` | 결과 | 분석 결과. git 제외, 덮어쓰지 않음 |
| `scratch/` | 시험 | 시험 실행. git 제외, 언제든 삭제 |
| `evidence/` | 근거 | 원시 명세서를 고치거나 보정값을 정한 기록. git 추적, 추가만 |

**반전축이나 픽셀 크기를 스크립트에 직접 적지 않습니다.** 값은
`src/rig_geometry.json`에만 있고 `src/rig_geometry.py`로 읽습니다.
`SI.objectiveResolution`은 두 rig 모두에서 틀렸으므로 쓰지 않습니다.

## 실행·출력 규칙

1. **저장소 루트에서 실행합니다:** `python3 src/<스크립트>.py …`. suite2p만
   `datajoint` 환경 파이썬을 씁니다.
2. **출력 경로는 항상 인자로 줍니다.** 코드 옆(`src/`)에는 아무것도 쓰지 않습니다.
3. **출력 위치 이름은 `<뿌리>/<스크립트 이름>/<동물>_<촬영일>_<라벨>/`입니다.**
   - 뿌리: 확정 결과는 `results/`, 시험은 `scratch/`, 원시 명세서 수정이나
     보정값 측정은 `evidence/`.
   - 스크립트 이름: 결과를 만든 파일 이름 그대로입니다. 그래서 `ls results/`가
     실제로 돌린 분석 목록이 됩니다.
   - 라벨: 밑줄 없이 대상을 적습니다(`scan9G25Q5Z6`, `bench2p`, `nikon-10x-0.3`).
   - `src/output_rules.py`가 검사하고, 어긋나면 실행하지 않습니다.
4. **`results/`의 완료된 폴더는 고치거나 덮어쓰지 않습니다.** 조건이 바뀌면 라벨을
   바꿔 새 폴더로 실행합니다.
5. **확정할 결과는 처음부터 `results/`로 실행합니다.** `scratch/`에서 옮기면 안의
   provenance 경로가 거짓이 됩니다.
6. **원시 데이터(`/datajoint-data`)를 고치는 스크립트는 기본이 dry-run입니다.**
   `--apply`일 때만 쓰고, 원본 바이트와 기록을 `evidence/`에 남깁니다. 한 번만 쓰는
   교정 스크립트는 실행 뒤 그 기록 폴더로 옮깁니다.
7. **스크립트 없이 만든 결과**는 `results/manual_<무엇>/`에 두고 만든 방법을 적습니다.

## 루틴

새 세션이 올라왔을 때 순서대로 실행합니다. 아래 예시는 이미 실행된 것이라 같은
경로로 다시 돌리지 않습니다. 새 데이터에서는 동물·날짜·라벨을 바꿉니다.

### 0. 명세서에 objective 채우기 (모든 새 세션)

```bash
python3 src/backfill_objective_field.py            # 계획만 출력
python3 src/backfill_objective_field.py --apply    # 원본 스냅샷 후 기록 → evidence/backfill_objective_field/<오늘>/
```

`rig`와 `date`로 값을 정하고 파일당 한 줄만 삽입합니다. BOM·CRLF·부동소수 표기는
보존합니다. 이미 맞는 값은 건드리지 않습니다.

### 1. Z-stack → mean 볼륨

bench2p·mini2p 촬영은 모두 `QC/` 아래 있습니다.

```bash
python3 src/build_volumes.py \
    --data-root /datajoint-data/data/jisooj/QC \
    --animal ROS-2338 --date 2026-09-11 \
    --scans scan9G25Q5Z6 scan9G25Q8VL \
    --output-root results/build_volumes/ROS-2338_2026-09-11_bench2p
```

mini2p QC는 ScanImage 설정 때문에 setup이 `unknown`으로 해석되므로 게이트를
명시적으로 넓힙니다. 실제 해석된 값은 provenance에 그대로 남습니다.

```bash
python3 src/build_volumes.py \
    --data-root /datajoint-data/data/jisooj/QC \
    --animal ROS-2338 --date 2026-09-11 --scans scan9G25VDIC \
    --allow-setup bench2p unknown \
    --output-root results/build_volumes/ROS-2338_2026-09-11_mini2p
```

### 2. 큐보이드 렌더

```bash
python3 src/render_cuboids.py \
    --volume-root results/build_volumes/ROS-2338_2026-09-11_bench2p \
    --output      results/render_cuboids/ROS-2338_2026-09-11_bench2p \
    --methods AC          # A=oblique MIP, B=alpha composite(historical), C=depth
```

A와 C가 상보 쌍입니다 — A는 밝기가 실제 신호(깊이 순서 없음), C는 깊이별 대비를
평탄화(측광 의미 없음). **신호가 없는 깊이에서 C는 노이즈를 신호처럼 그립니다.**
아래쪽 프레임 상관 곡선과 같이 읽으세요.

### 3. 스택 하나 자세히 보기

```bash
python3 src/inspect_stack.py \
    --volume-root results/build_volumes/ROS-2338_2026-09-11_bench2p \
    --scan scan9G25Q5Z6 \
    --output results/inspect_stack/ROS-2338_2026-09-11_scan9G25Q5Z6
```

깊이 프로파일, 실제 복셀 비율의 X–Z 측면도(축방향 FWHM 막대 포함), 깊이별 평면.

### 4. 단일 평면 촬영 (fov_qc) → mean/max

```bash
python3 src/make_fov_projections.py \
    --session /datajoint-data/data/jisooj/QC/JJ_ROS-2338_2026-09-11_scan9G25VJCZ_sess9G25VJCZ \
    --output  results/make_fov_projections/ROS-2338_2026-09-11_mini2p
```

### 5. suite2p

```bash
/home/jisooj/miniconda3/envs/datajoint/bin/python src/run_suite2p.py \
    --session <session dir> --output results/run_suite2p/<동물>_<날짜>_<scan>
python3 src/plot_suite2p_result.py --run results/run_suite2p/<동물>_<날짜>_<scan> \
    --output results/plot_suite2p_result/<동물>_<날짜>_<scan>/summary.png
```

`datajoint` 환경(python 3.8, suite2p 0.14.6)이 필요합니다. paramset은 DB에서
가져오고 `fs`·`nchannels`가 안 맞으면 실행하지 않고 중단합니다.

### 6. 명세서 없는 / 다채널 스택

```bash
python3 src/build_multichannel_volume.py --wavelength 920 --channel 0 \
    --output-root results/build_multichannel_volume/ROS-2349_2026-09-11_aeltona/volumes
python3 src/render_two_colour.py \
    --volume-root  results/build_multichannel_volume/ROS-2349_2026-09-11_aeltona/volumes \
    --bridge-root  results/build_multichannel_volume/ROS-2349_2026-09-11_aeltona/bridge_volumes \
    --output       results/render_two_colour/ROS-2349_2026-09-11_aeltona
```

identity를 스크립트 안에 명시적으로 선언하고 파일과 대조해 검증합니다. 채널이
인터리브된 경우 분리한 뒤 동일한 레시피를 적용합니다.

### 7. 오브젝티브 XY 캘리브레이션 측정

새 오브젝티브를 달았을 때. 같은 시야를 stage X만 움직여 4~5장 단일 평면으로
찍으면(한 스텝이 시야의 절반쯤) 약 4분이면 끝납니다.

```bash
python3 src/measure_xy_calibration.py \
    --data-root /datajoint-data/data/jisooj/QC \
    --animal ROS-2338 --date 2026-09-11 \
    --scans scan9G25QSLX scan9G25QT4I scan9G25QS6X scan9G25QTMG scan9G25QROY \
    --objective nikon_10x_0.3 \
    --output evidence/measure_xy_calibration/ROS-2338_2026-09-11_nikon-10x-0.3
```

결과의 `um_per_px`와 `reference_zoom`을 `src/rig_geometry.json`의 해당 오브젝티브
블록에 `status: measured`로 옮겨 적습니다. 2026-09-14에 옮긴 원시 경로로 다시 실행해
1.131032226809358 µm/px가 그대로 재현됐습니다.
**thorlabs_10x_0.5는 아직 미측정이라 nikon_10x_0.3 값으로 대체 중입니다** —
[open_questions.md](open_questions.md) 참조.
