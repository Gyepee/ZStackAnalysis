# 사실: rig별 측정값

Consult this before rendering, comparing or making any spatial statement.
Machine-readable twin: [`src/rig_geometry.json`](src/rig_geometry.json) —
load that from code rather than hardcoding a flip axis or a pixel size.
Measurement data (numbers and figures): [`fov_size_calibration/2026-09-11_bench2p_nikon-10x-0.3/`](fov_size_calibration/2026-09-11_bench2p_nikon-10x-0.3/).

## 1. Raw TIFFs are mirrored, on a different axis per rig

| Rig | Mirror | Z-Y-X volume | 2-D Y-X image |
|---|---|---|---|
| **bench2p** | **vertical (up-down)** — flip Y | `np.flip(vol, axis=1)` | `np.flip(img, axis=0)` |
| **mini2p** | **horizontal (left-right)** — flip X | `np.flip(vol, axis=2)` | `np.flip(img, axis=1)` |

Recorded nowhere in the ScanImage metadata or the collection manifest. Resolve
the rig from `setup_type` in `collection_manifest.json` — the ScanImage cfg/usr
path is only a fallback and returns `unknown` for the QC config.

**Because the two rigs mirror on different axes, an uncorrected cross-rig
comparison shows artifactual structural differences.** Apply the flip before
rendering, comparing, or making any left/right or dorsal/ventral statement.

Renders produced before 2026-09-10 are uncorrected. A reproduction that adds the
flip differs from the archived PNG by exactly that mirror — expected, not a
reproduction failure.

## 2. Objective and NA

| Rig | Operator | Dates | Objective | NA | µm/px |
|---|---|---|---|---|---|
| bench2p | jisooj | ≤ 2026-09-08 | thorlabs_10x_0.5 | 0.5 | 1.13 @ zoom 2.5 |
| bench2p | jisooj | from 2026-09-11 | nikon_10x_0.3 | 0.3 | 1.13 @ zoom 2.5 |
| bench2p | yoshikih | 2026-06-21 ref | nikon_16x_0.8 | 0.8 | 0.73 @ zoom 2.5 |
| mini2p | jisooj | all (fixed) | mini2p_3x_0.45 | 0.45 | 1.61 @ zoom 1 |

In the manifests as the `objective` key since 2026-09-11; backfilled into all 34
existing manifests (recorded in git history). **Not** recoverable from the
TIFFs — `SI.objectiveResolution` does not track the mounted objective.

## 3. Axial resolution follows NA², so it differs 7.6× across these objectives

`FWHM_z = 0.626·λ / (n − √(n² − NA²))`, λ 920 nm, n 1.33:

| Objective | NA | axial FWHM | planes at 2 µm step |
|---|---|---|---|
| nikon_16x | 0.8 | ≈ 2.2 µm | ~1 |
| thorlabs_10x | 0.5 | ≈ 5.9 µm | ~3 |
| mini2p_3x | 0.45 | ≈ 7.3 µm | ~3.7 |
| **nikon_10x** | **0.3** | **≈ 16.8 µm** | **~8.4** |

Valid for NA ≤ 0.7; the NA 0.8 row is an extrapolation.

**How to use it.** Axial goes as 1/NA², lateral only as 1/NA, so low NA degrades
Z specifically — which is exactly what "streaking" looks like.

- At NA 0.3 a point source spans ~8–9 planes at half maximum. **Streaking of that
  extent on 2026-09-11 data is optics, not motion.**
- The 2026-08-27 / 09-08 streaking spanned most of 198 µm at NA 0.5, where the
  PSF buys ~3 planes. **That one is real motion.**
- Never compare streaking across those dates by eye: identical motion looks
  2.85× more streaked at NA 0.3. Separator: a cell's lateral centroid versus z
  is independent of PSF width, so **centroid wander measures motion and axial
  FWHM measures optics**.
- The bench2p survey is now axially blurrier than the mini2p it feeds (16.8 vs
  7.3 µm), so a low-NA bench survey must not be used to reject a field.

## 4. XY pixel size — calibration belongs to the objective, not the rig

**`SI.objectiveResolution` does not track the mounted objective.** 39.8402
appears in every bench2p TIFF from every operator, before and after the
2026-09-11 swap. Resolve the objective from the manifest's `objective` key and
look the pixel size up here.

| Objective | µm/px | at zoom | field | implied objRes | status |
|---|---|---|---|---|---|
| **nikon_10x_0.3** | **1.13** | 2.5 | 578.6 µm | **61.81** | **measured** (±3%) |
| thorlabs_10x_0.5 | 1.13 | 2.5 | 578.6 µm | 61.81 | **assumed** from the 10× above |
| nikon_16x_0.8 | 0.73 | 2.5 | 372.9 µm | 39.8402 | recorded value probably applies |
| mini2p_3x_0.45 | 1.61 | 1.0 | 412.3 µm | 24.11 | manufacturer specification |

`um_per_px(zoom) = um_per_px × reference_zoom / zoom`. A pixel size is only
valid at the zoom it was recorded at.

### bench2p 10× — measured 2026-09-11

**1.13 µm/px at zoom 2.5, a field of roughly 580 µm square.** That is
**1.55× the recorded value**, so everything rendered from 39.8402 was too small
by half again.

| zoom | recorded (wrong) | **corrected** |
|---|---|---|
| 1 | 932.3 µm / 1.82 µm/px | **1446 µm / 2.83 µm/px** |
| 1.5 | 621.5 / 1.21 | **964 / 1.88** |
| 2 | 466.1 / 0.91 | **723 / 1.41** |
| 2.5 | 372.9 / 0.73 | **579 / 1.13** |
| 3.5 | 266.4 / 0.52 | **413 / 0.81** |

Measured by stage translation over 1313.5 µm of pure motor X
(`fov_size_calibration/2026-09-11_bench2p_nikon-10x-0.3/`). Two decimal places is the precision the
measurement supports; pair-to-pair scatter was 1.12–1.17.

**Transfer to thorlabs_10x_0.5 is an assumption**, not a measurement: both are
nominally 10× on the same 200 mm tube lens, so they should give the same field.
Every jisooj bench2p acquisition up to 2026-09-08 rests on it. A translation
series on that objective would settle it.

### yoshikih's data needs no correction

39.8402 is the constant every bench2p TIFF carries, and yoshikih ran the
nikon_16x — so it is presumably the calibration that was actually performed, for
that objective. **Only the 10× data is wrong.**

Unverified, though: the 10× measurement gives a field ratio of 1.55 against
39.8402 where two nominally 10×/16× objectives on one tube lens predict 1.60.
Either 39.8402 is itself ~3% off or the magnifications are not exactly nominal;
this measurement cannot tell which.

### mini2p

Recorded 75.082 gives 1283.9 µm and 5.02 µm/px — **3.11× too large**.

Manufacturer specification, fast scanning: **0.17 mm² over 256 × 256 px**, a
square field **412.3 µm** on a side → **1.61 µm/px**, implied objRes **24.11**.
The stated *maximum* field of 420 µm gives 1.64 (24.56); the 1.9% difference
changes nothing. **Specification, not measured on this instrument.**

Independent support: suite2p paramset 101 uses `diameter = 14` px — a 22.5 µm
soma at 1.61 µm/px, an implausible 70 µm at the recorded 5.02.

### Why this matters

Uncorrected, bench2p at zoom 2.5 reads 373 µm against mini2p's 1284 µm, which
**inverts the survey → commit ordering** and makes every cuboid render and
cross-stage FOV comparison wrong. Corrected, the final bench zoom 3.5 field
(413 µm) lands on the mini2p field (412 µm), as a committed field should.

## 5. Stage coordinates are already in every TIFF

| Field | Meaning |
|---|---|
| `SI.hMotors.axesPosition` | **absolute** motor position [X, Y, Z] |
| `SI.hMotors.samplePosition` | position relative to the operator's zero |
| `SI.hMotors.isRelativeZeroSet` | whether a zero was set |

Units are micrometres — the operator verified 1300 motor units = 1.3 mm against
a 1.3 mm prism on 2026-09-11.

Analyses here have historically used the relative Z. **Record `axesPosition` in
run provenance**, otherwise a zeroed session cannot be placed in absolute stage
coordinates afterwards. On 2026-09-11,
`axesPosition_X + samplePosition_X = 24193.98` across the calibration series,
which recovers the absolute location of that session's zero.

## 6. mini2p 깊이는 모터가 아니라 µTlens가 정한다 — 2026-09-17

**µTlens는 mini2p에만 있다**(운영자 확인 2026-09-21). bench2p 헤더는 `SI.hFastZ.hasFastZ` False,
`numFastZActuators` 0이고 `SI.hFastZ.position` 0은 의미 없는 기본값이다. bench2p 명세서에는 `utlens_z`를 적지 않는다.

mini2p는 **µTlens**(작은 렌즈 4개를 전기로 구동하는 렌즈군)로 초점을 맞춘다. 그래서 베이스플레이트를
시멘트로 고정한 뒤에도 촬영 평면을 Z로 옮길 수 있다. XY는 고정되고 Z는 고정되지 않는다.

ScanImage는 µTlens를 하나뿐인 FastZ actuator로 구동하므로, 촬영 깊이는 TIFF 헤더에 있다.

| Field | 의미 |
|---|---|
| `SI.hFastZ.position` | 이 촬영의 µTlens 설정값 (= `SI.hStackManager.zsRelative`) |
| `SI.hStackManager.zs`, `zsAllActuators` | µTlens 값에 motor sample z를 더한 값. motor가 0이면 µTlens 값과 같다 |
| `SI.hStackManager.stackActuator` | `motor`로 나오지만 쓰지 않는 slow-stack 설정이다(`hStackManager.enable = False`) |

**방향: 음수가 클수록 얕고, 0에 가까울수록 깊다.** 예를 들어 -140은 -20보다 얕은 면이다.
운영자 확인(jisooj, 2026-09-18). 2026-09-17에는 반대로 가정한 적이 있으니, 그 전 기록의
"깊다·얕다" 표현은 이 방향으로 다시 읽는다.

mini2p2 모터 상태는 날마다 다르다. 헤더로 확인하고 가정하지 않는다.

| 촬영 | `SI.hMotors.errorTf` | `samplePosition` Z | `hFastZ.position` | `zs` |
|---|---|---|---|---|
| ROS-2335 2026-09-17 | `True` (`MOTOR STAGE: initialization error`) | 0 | -20 | -20 |
| ROS-2338 2026-09-18 ZHZ8 | `False` | -10.0 | -70 | -80.0 |
| ROS-2338 2026-09-18 ZO23 | `False` | -10.0 | -110 | -120.0 |

모터가 오류이면 모터 값은 위치 정보를 담지 않는다(§5 적용 불가). 모터가 동작하면 `zs`에 motor z가 더해진다.
`utlens_z`에는 µTlens 값(`hFastZ.position`)만 적는다. 실제 평면에 motor z가 얼마나 기여하는지는
확인하지 않았다(열린 질문).

운영자 경험칙(jisooj, 2026-09-18): 세포는 대개 **프리즘 표면에서 100–150 µm 사이**에서 잘 보인다.
깊을수록 활성 세포가 많지만 빛이 닿기 어려워 FOV(창)가 깨끗해야 한다. 이 범위가 µTlens 값 몇에
해당하는지는 아직 모른다(아래 보정 없음).

FastZ 값은 ScanImage의 명령값이지 보정된 조직 깊이(µm)가 아니다. µTlens 보정은 측정한 적이 없다.
상대적이고 재현 가능한 설정으로 쓴다. 같은 값이면 같은 평면이다. 촬영마다 기록하며, 2026-09-17부터
collection manifest에 `utlens_z`로 적는다. 사실 출처: 운영자 보고(jisooj, 2026-09-17·18), 필드 값은
ROS-2335 2026-09-17과 ROS-2338 2026-09-18 헤더에서 읽음.

## Operator confirmation — 2026-09-15

jisooj confirmed that both yoshikih and aeltona use Nikon 16× 0.8 NA.
ROS-2350 / 2026-09-11 / scan9G25U4GJ was also explicitly confirmed.
This is an operator-reported objective identity, not a new pixel-size or PSF
measurement. Preserve historical run manifests; record this confirmation in
new runs. Do not infer the date of past objective changes from this statement.
