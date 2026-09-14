# ZStackAnalysis

Z-stack 전용 분석. 코드는 `scripts/`, 결과는 `runs/`, 참조는 `docs/`.

공통 데이터·설정·온톨로지는 [DataGovernance](../DataGovernance/README.md)에서 시작합니다.

## 먼저 읽을 것

- **[docs/RIG_REFERENCE.md](docs/RIG_REFERENCE.md)** — rig별 raw TIFF 반전축,
  오브젝티브·NA·축방향 PSF, XY 캘리브레이션, 모터 좌표. 분석 전에 봅니다.
- **[docs/SESSION_FINDINGS.md](docs/SESSION_FINDINGS.md)** — 세션별로 알아낸 것
  한 줄씩.
- **[docs/DECISIONS.md](docs/DECISIONS.md)** — 확정된 것, 열려 있는 것, 다시
  발견하지 않아도 되는 것.
- **[DataGovernance/DATA_ADDRESS_BOOK.md](../DataGovernance/DATA_ADDRESS_BOOK.md)**
  — 데이터가 어디 있고 명세서를 어떻게 읽는지.

코드에서는 [`config/rig_geometry.json`](config/rig_geometry.json)을
`scripts/rig_geometry.py`로 읽습니다. **반전축이나 픽셀 크기를 스크립트에 직접
적어 넣지 않습니다.** `SI.objectiveResolution`은 두 rig 모두에서 틀렸고 장착된
오브젝티브를 따라가지 않으므로 사용하지 않습니다.

## 루틴 런

새 세션이 올라왔을 때 순서대로 실행합니다. 모든 출력 경로는 필수 인자입니다 —
스크립트 옆에 결과가 쌓이지 않도록.

### 0. 명세서에 objective 채우기 (모든 새 세션)

```bash
python3 scripts/backfill_objective_field.py            # 계획만 출력
python3 scripts/backfill_objective_field.py --apply    # 원본 스냅샷 후 기록
```

`rig`와 `date`로 값을 정하고, 파일당 한 줄만 삽입합니다. BOM·CRLF·부동소수 표기는
보존됩니다. 이미 맞는 값은 건드리지 않습니다.

### 1. Z-stack → mean 볼륨

```bash
python3 scripts/build_volumes.py \
    --data-root /datajoint-data/data/jisooj/QC \
    --animal ROS-2338 --date 2026-09-11 \
    --scans scan9G25Q5Z6 scan9G25Q8VL \
    --output-root runs/2026-09-11_bench2p_zstack/volumes
```

mini2p QC는 ScanImage 설정 때문에 setup이 `unknown`으로 해석되므로 게이트를
명시적으로 넓힙니다. 실제 해석된 값은 provenance에 그대로 남습니다.

```bash
python3 scripts/build_volumes.py \
    --data-root /datajoint-data/data/jisooj/QC \
    --animal ROS-2338 --date 2026-09-11 --scans scan9G25VDIC \
    --allow-setup bench2p unknown \
    --output-root runs/2026-09-11_mini2p_qc/volumes
```

### 2. 큐보이드 렌더

```bash
python3 scripts/render_cuboids.py \
    --volume-root runs/2026-09-11_bench2p_zstack/volumes \
    --output     runs/2026-09-11_bench2p_zstack/cuboids \
    --methods AC          # A=oblique MIP, B=alpha composite(historical), C=depth
```

A와 C가 상보 쌍입니다 — A는 밝기가 실제 신호(깊이 순서 없음), C는 깊이별 대비를
평탄화(측광 의미 없음). **신호가 없는 깊이에서 C는 노이즈를 신호처럼 그립니다.**
아래쪽 프레임 상관 곡선과 같이 읽으세요.

### 3. 스택 하나 자세히 보기

```bash
python3 scripts/inspect_stack.py \
    --volume-root runs/2026-09-11_bench2p_zstack/volumes \
    --scan scan9G25Q5Z6
```

깊이 프로파일, 실제 복셀 비율의 X–Z 측면도(축방향 FWHM 막대 포함), 깊이별 평면.

### 4. 일반 촬영 (fov_qc) → mean/max

```bash
python3 scripts/make_fov_projections.py \
    --session /datajoint-data/data/jisooj/QC/JJ_ROS-2338_2026-09-11_scan9G25VJCZ_sess9G25VJCZ \
    --output  runs/2026-09-11_mini2p_qc/fov_qc
```

### 5. suite2p

```bash
/home/jisooj/miniconda3/envs/datajoint/bin/python scripts/run_suite2p.py \
    --session <session dir> --output runs/<run>/suite2p_<scan>
python3 scripts/plot_suite2p_result.py --run runs/<run>/suite2p_<scan> \
    --output runs/<run>/suite2p_<scan>_summary.png
```

`datajoint` 환경이 필요합니다 (python 3.8, suite2p 0.14.6). paramset은 DB에서
가져오고 `fs`·`nchannels`가 안 맞으면 실행하지 않고 중단합니다.

### 6. 명세서 없는 / 다채널 스택

```bash
python3 scripts/build_multichannel_volume.py --wavelength 920 --channel 0 \
    --output-root runs/2026-09-11_aeltona_reference/volumes
python3 scripts/render_two_colour.py \
    --volume-root  runs/2026-09-11_aeltona_reference/volumes \
    --bridge-root  runs/2026-09-11_aeltona_reference/bridge_volumes \
    --output       runs/2026-09-11_aeltona_reference/two_colour
```

identity를 스크립트 안에 명시적으로 선언하고 파일과 대조해 검증합니다. 채널이
인터리브된 경우 분리한 뒤 동일한 recipe를 적용합니다.

### 7. 오브젝티브 XY 캘리브레이션 측정

새 오브젝티브를 달았을 때. 같은 시야를 stage X만 움직여 4~5장 단일 평면으로
찍으면(한 스텝이 시야의 절반쯤) 약 4분이면 끝납니다.

```bash
python3 scripts/measure_xy_calibration.py \
    --data-root /datajoint-data/data/jisooj/QC \
    --animal ROS-2338 --date 2026-09-11 \
    --scans scan9G25QSLX scan9G25QT4I scan9G25QS6X scan9G25QTMG scan9G25QROY \
    --objective nikon_10x_0.3 \
    --output docs/evidence/xy_calibration_2026-09-11
```

결과의 `um_per_px`와 `reference_zoom`을 `config/rig_geometry.json`의 해당
오브젝티브 블록에 `status: measured`로 옮겨 적습니다.
**thorlabs_10x_0.5는 아직 미측정이라 nikon_10x_0.3 값으로 대체 중입니다** —
다음 코호트에서 이 명령으로 확정합니다.

## 구조

```text
scripts/    재사용 도구. 위 루틴이 전부.
runs/       결과. <날짜>_<rig>_<무엇> 으로 이름 짓습니다.
docs/       참조 시트, 캘리브레이션 근거, 세션 요약, 검토 대기열.
config/     rig_geometry.json — 캘리브레이션과 반전축의 단일 출처.
curation_records/  명세서 수정 기록 + 원본 바이트 스냅샷.
scripts/pipeline/   동결한 Z-stack 레시피. 모든 볼륨이 이걸로 만들어졌습니다.
```

2026-09-12에 캘리브레이션 이전 결과 8 GB(run 93개)를 삭제했습니다. 잘못된 XY
스케일로 계산된 것들이라, 다시 계산하는 편이 옆에 두고 읽는 것보다 쌉니다.
실제로 실행되던 3개 모듈만 `scripts/pipeline/`으로 들여와 동결했습니다.
