# Objective, NA and XY calibration per rig — 2026-09-11

Which objective was on which rig on which date, what that implies for axial
resolution, and the current status of the XY calibration. Recorded because
`SI.objectiveResolution` in the raw TIFFs does **not** track the mounted
objective and therefore cannot answer any of it.

## Objective per rig and date

| Operator | Rig | Dates | Objective | NA |
|---|---|---|---|---|
| jisooj | bench2p | up to 2026-09-08 | thorlabs_10x | 0.5 |
| jisooj | bench2p | 2026-09-11 | nikon_10x | 0.3 |
| jisooj | mini2p | all (fixed) | mini2p_3x | 0.45 |
| yoshikih | bench2p | 2026-06-21 reference stack | nikon_16x | 0.8 |

Operator statement, 2026-09-11. Backfilled into the 34 existing collection
manifests by `scripts/backfill_objective_field.py`; see
`curation_records/2026-09-11/objective_field_backfill.json`.

**yoshikih's value lives only here.** No `collection_manifest.json` exists
anywhere under that data root, and it is another operator's directory, so
nothing was written there. It is recorded because the bench2p XY calibration
below depends on it.

**897 session directories under the jisooj data root have no manifest at all**,
including the 2026-08-27 stacks `scan9G1WRV2H` and `scan9G1WRZL6`. For those the
objective is asserted by this table alone and is not in the data.

## Axial resolution follows NA², and the objectives differ by 2.7× in NA

Two-photon axial FWHM, `0.626·λ / (n − √(n² − NA²))`, at λ = 920 nm, n = 1.33:

| Objective | NA | axial FWHM | planes at 2 µm step |
|---|---|---|---|
| nikon_16x (yoshikih) | 0.8 | ≈ 2.2 µm | ~1 |
| thorlabs_10x | 0.5 | ≈ 5.9 µm | ~3 |
| mini2p_3x | 0.45 | ≈ 7.3 µm | ~3.7 |
| **nikon_10x (2026-09-11)** | **0.3** | **≈ 16.8 µm** | **~8.4** |

The formula holds for NA ≤ 0.7, so the NA 0.8 row is an extrapolation and is
indicative only. Lateral resolution scales as 1/NA, axial as 1/NA² — which is
why a low-NA objective degrades the axial direction specifically.

**Consequences.**

- A point source at NA 0.3 legitimately spans ~8–9 planes at half maximum, and
  visibly more including the PSF tails. **Axial streaking of that extent on the
  2026-09-11 stacks is optics, not motion.**
- The 2026-08-27 / 2026-09-08 streaking was recorded as one cell spanning most
  of a 198 µm range. At NA 0.5 the PSF accounts for ~3 planes (~6 µm), two
  orders of magnitude short. **That streaking is a real motion artifact and the
  PSF does not explain it.**
- Therefore 2026-09-11 cannot be compared to 2026-09-08 by eye: the same motion
  looks 2.85× more streaked purely from the objective change. Separate the
  components before comparing — the lateral centroid of a cell as a function of
  z is independent of PSF width, so centroid wander measures motion and axial
  FWHM measures optics.
- The bench2p survey is now **axially blurrier than the mini2p it feeds**
  (16.8 µm vs 7.3 µm). Structure that looks merged on the bench survey may be
  resolved on the mini2p, so a low-NA bench survey should not be used to reject
  a field.

## XY calibration

### bench2p — `objectiveResolution` is the Nikon 16x value, never re-run

`SI.objectiveResolution = 39.8402` appears in **every** bench2p TIFF: yoshikih's
and jisooj's, before and after the 2026-09-11 objective change. Since yoshikih
ran the nikon_16x, that constant is the **16x** calibration, carried unchanged
through two different 10x objectives.

Both makers reference a 200 mm tube lens, so a 10x objective gives a field
`16/10 = 1.6×` larger than the recorded value. thorlabs_10x and nikon_10x are
both 10x, so **the same correction applies to both** and a measurement made on
one transfers to the other.

| zoom | recorded FOV | corrected FOV (×1.6) | corrected µm/px (512 px) |
|---|---|---|---|
| 1 | 932.3 µm | 1491.6 µm | 2.913 |
| 1.5 | 621.5 | 994.4 | 1.942 |
| 2 | 466.1 | 745.8 | 1.457 |
| 2.5 | 372.9 | 596.6 | 1.165 |
| 3.5 | 266.4 | 426.2 | 0.832 |

Status: **measured on 2026-09-11 — see below.** The measurement gives
1.131 µm/px at zoom 2.5 (579 µm field), a factor of **1.553** rather than the
predicted 1.600, so the 16/10 reasoning is right to within 3%. Corrected zoom
3.5 is then 414 µm against the mini2p field of 412 µm, which restores the
survey → commit ordering.

### mini2p — recorded value is 3.1× too large

Manufacturer specification, fast scanning: 0.17 mm² over 256 × 256 px.
A square field of 0.17 mm² is 412.3 µm on a side → **1.611 µm/px**. The stated
maximum field of 420 µm gives 1.641 µm/px, a 1.9% difference that changes
nothing here.

The TIFFs record `objectiveResolution = 75.082` → 1283.9 µm and 5.015 µm/px,
**3.11× too large**. The correct constant is ≈ **24.11** (or 24.56 for the
420 µm maximum).

Independent check: suite2p paramset 101 uses `diameter = 14` px, which is a
70 µm soma at 5.015 µm/px and 22.5 µm at 1.611 — the lab's own detection
parameters are calibrated for ~1.61.

Status: **manufacturer specification, not measured on this instrument.** Also
note 0.17 mm² is the *fast scanning* mode and 420 µm the *maximum* field; which
applies depends on the acquisition mode.

## The measurement that settles bench2p

The five 300-frame single-plane acquisitions of 2026-09-11 13:46–13:49
(`scan9G25QROY`, `9G25QS6X`, `9G25QSLX`, `9G25QT4I`, `9G25QTMG`) are a pure X
translation series: `SI.hMotors.axesPosition` Y and Z are identical across all
five to the recorded precision, X spans 1313.5 units ≈ the 1.3 mm prism width
the operator used as a ruler. Cross-correlating the per-position mean images
gives `µm/px = Δmotor / Δpixel` with no assumption about magnification.

Predicted pixel shifts over 512 px, at zoom 2.5:

| step | Δ µm | recorded (0.728 µm/px) | corrected (1.165 µm/px) |
|---|---|---|---|
| QSLX→QT4I | 323.4 | 444 px | 278 px |
| QT4I→QS6X | 326.2 | 448 px | 280 px |
| QS6X→QTMG | 230.0 | 316 px | 197 px |
| QTMG→QROY | 433.9 | **596 px — no overlap** | 372 px |

The last row is decisive: under the recorded calibration those two fields do not
overlap at all, so registering them at all falsifies 39.8402.

### Result (`dev/xy_calibration_20260911/`)

**1.131 µm/px at zoom 2.5, ±3%. Field 579 µm over 512 px. Factor 1.553 against
the recorded value; implied `objectiveResolution` = 61.87.**

| pair | Δmotor µm | measured dx | NCC | 2nd peak | µm/px |
|---|---|---|---|---|---|
| QTMG→QROY | 433.9 | **387 px** | **0.969** | 0.458 | 1.121 |
| QS6X→QTMG | 230.0 | **197 px** | 0.461 | 0.219 | 1.168 |
| QSLX→QT4I | 323.4 | 287 px | 0.042 | 0.041 | 1.127 |
| QT4I→QS6X | 326.2 | 175 px | 0.149 | 0.081 | 1.864 |

The other six pairs are excluded because their expected shift exceeds the frame
width under either hypothesis, so they cannot overlap and cannot be measured.
The first two pairs carry the fit; the third agrees but its peak is not
distinguishable from noise; the fourth fails, its correlation being a thicket of
comparable peaks. Fitting all three consistent pairs instead of two moves the
answer from 1.1310 to 1.1298, so the result does not depend on that choice.

Three things make this hard to argue with:

- **The QS6X→QTMG peak is at 197 px and the 16/10 prediction is 197 px**, while
  the recorded prediction at 316 px sits on flat noise.
- **QTMG→QROY is a single peak of NCC 0.969** against a flat background, at a
  shift the recorded calibration says is impossible.
- **The mosaic opens a physical gap.** Placing the five fields at their motor
  coordinates under the recorded pixel size leaves an unfilled black column —
  the fields are too small to span the distance the stage moved. Under either
  corrected value the panorama is continuous (`mosaic_proof.png`). That test
  reuses none of the correlation peaks.

The measurement cannot separate 1.131 from the predicted 1.165 visually; the
3% gap is within the pair-to-pair scatter (1.121, 1.127, 1.168).

Two caveats. It was measured on **nikon_10x_0.3**; transfer to thorlabs_10x_0.5
assumes two nominally 10× objectives on the same tube lens give the same field,
which has not been checked and which everything before 2026-09-11 rests on. And
the stage was found to be rotated 0.35° from the image X axis, small enough to
ignore here.

## Absolute stage coordinates are already in every TIFF

`SI.hMotors.axesPosition` is the absolute motor position [X, Y, Z];
`SI.hMotors.samplePosition` is the position relative to the operator's zero, and
`SI.hMotors.isRelativeZeroSet` records whether a zero was set. On 2026-09-11
`axesPosition_X + samplePosition_X = 24193.98` for all five calibration
acquisitions, recovering the absolute location of that session's zero.

Analyses in this project have been using the relative (`samplePosition`) Z.
Record `axesPosition` in run provenance so a zeroed session can be placed in
absolute stage coordinates afterwards.
