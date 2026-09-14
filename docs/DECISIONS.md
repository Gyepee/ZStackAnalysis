# Decisions and open questions

What was settled, what it rests on, and what is still open. Findings per session
are in [SESSION_FINDINGS.md](SESSION_FINDINGS.md); the numbers to use are in
[RIG_REFERENCE.md](RIG_REFERENCE.md).

## Settled 2026-09-11

**XY pixel size is measured, not read from the file.** `SI.objectiveResolution`
does not track the mounted objective — 39.8402 appears in every bench2p TIFF
from every operator, before and after objective changes — so it is the
nikon_16x calibration and is wrong for the 10× objectives by 1.55×. Measured:
**1.13 µm/px at zoom 2.5, ±3%, a field of about 580 µm**. Evidence and method in
[evidence/xy_calibration_2026-09-11/](evidence/xy_calibration_2026-09-11/).

**Calibration is a property of the objective, not the rig.** A pixel size is
looked up from `(objective, zoom)` in `config/rig_geometry.json` and nowhere
else. No analysis script carries one of its own.

**`objective` is recorded in the manifest.** Backfilled into all 39 manifests
that existed, with byte-exact before snapshots in `curation_records/`. It is an
operator statement, not a measurement, and is not recoverable from the data.

**Method pair: A and C, with B as the historical reference.** A (oblique MIP)
is photometrically honest but has no depth ordering; C (depth-compensated) shows
what is resolvable at each depth but its brightness is not photometric and it
renders noise as signal where no signal survives. They fail in orthogonal ways,
so they are read together. B is A's global percentile floor plus an occlusion
parameter fixed per plane rather than per micrometre, so C supersedes it.

**Judge a stack by frame-to-frame correlation, not brightness.** Below about 0.2
no registration estimate and no reconstruction means anything. Stacks with the
highest intensity of their day have had no usable plane.

## Settled 2026-09-12

**Legacy results deleted; the recipe kept.** 8 GB of analysis runs, all computed
on the wrong XY calibration, are gone. Recomputing is cheaper than reading
around them. The three modules that were actually executed are vendored into
`scripts/pipeline/` and frozen; everything else in that tree was output.

**Code in `scripts/`, results in `runs/`.** Output paths are required arguments,
so nothing writes next to the code.

**thorlabs_10x_0.5 is `substituted`, not `assumed`.** Its pixel size is the
measured nikon_10x_0.3 value standing in, on the grounds that two nominally 10×
objectives on one 200 mm tube lens should give the same field. Every jisooj
bench2p acquisition up to 2026-09-08 depends on it.

## Settled 2026-09-14

**Every jisooj bench2p acquisition lives in `QC/`; the main root holds behaviour
sessions only.** 54 folders moved: 38 without a manifest
([bench2p_tif_only_relocation.json](../curation_records/2026-09-14/bench2p_tif_only_relocation.json))
and 16 with one
([bench2p_with_manifest_relocation.json](../curation_records/2026-09-14/bench2p_with_manifest_relocation.json)).
None was ingested. Read raw z stacks with `--data-root /datajoint-data/data/jisooj/QC`.

**Where a manifest contradicts the TIFF header, the header wins** for
`acquisition_type` (`SI.hStackManager.enable`) and `z_stack.start_um`/`end_um`
(`SI.hMotors.samplePosition` Z, end = start + (slices − 1) × step). Corrections
are text edits with before bytes kept in `curation_records/<date>/before/` and a
`manifest_origin` block in the manifest. `objective` stays an operator statement.

**`JJ_ROS-3338_2026-08-21_scan9G1T9SOK` is ROS-2335 in its name too.** Folder
and TIFF renamed; the header never held the label. This supersedes the
38-folder record's note that names keep ROS-3338.

## Open

**The rig collection tool writes wrong manifests.** On 2026-09-11 it wrote
`zstack_imaging` for five single-plane recordings and left Z start/end empty on
four stacks whose header has them. Until the tool is fixed, check every new
bench2p manifest against its header.

**Measure thorlabs_10x_0.5 on the next cohort.** Operator decision, 2026-09-12.
Until then, say "substituted" rather than "measured" in any claim that depends
on it. The acquisition takes about four minutes:

```bash
# four or five single-plane recordings, same field, stage moved in X only,
# steps of roughly half a field, nothing else touched. Then:
python3 scripts/measure_xy_calibration.py \
    --data-root <root> --animal <id> --date <date> \
    --scans <five scan ids> --objective thorlabs_10x_0.5 \
    --output docs/evidence/xy_calibration_<date>
```

It reproduces the 2026-09-11 result exactly on the original series, so a
matching answer there validates the run.

**Why the September decline happened.** Usable depth tracks objective NA
(164–202 µm at NA 0.8, 35 µm at NA 0.5, 0–26 µm at NA 0.3), and aeltona's NA 0.8
stack on the same rig on the same day as jisooj's NA 0.3 stacks makes that
nearly controlled. **But the collapse predates the objective change**: 2026-09-08
already lost most of its depth on the same NA 0.5 objective that gave 134 µm a
week earlier. Two factors, and neither explains the other. Separating them needs
the same field imaged twice on one day with two objectives.

**Whether the streaking is optics or motion, per stack.** At NA 0.3 the axial
PSF is 16.8 µm — about eight planes at a 2 µm step — so streaking of that extent
is optics. At NA 0.5 it is 5.9 µm, so the 2026-08-27 streaking across ~198 µm is
real motion. The discriminator is that a cell's lateral centroid versus z does
not depend on PSF width: centroid wander measures motion, axial FWHM measures
optics. Not yet implemented.

## Things worth not rediscovering

- **High-pass before any registration.** It rescued the XY calibration (a
  scattered result became a clean peak) and the two-colour alignment (a rejected
  shift became a validated one, on a different axis). The illumination envelope
  otherwise dominates the correlation.
- **Validate a measured shift by requiring it to be the correlation maximum**,
  with the correlation falling off at zero, double and opposite offsets.
  skimage's own error term saturates when two channels differ in SNR and will
  not catch a bad shift.
- **Check which pairs can geometrically overlap** before fitting. Fitting
  impossible pairs produced 4.20 µm/px against a true 1.13.
- **Phase correlation wraps around.** At 200–450 px shifts on a 512 px frame,
  +372 and −140 are indistinguishable. Use overlap-normalised NCC.
- **Absolute stage coordinates were always recorded** in
  `SI.hMotors.axesPosition`; `samplePosition` is relative to the operator's zero.
  Nothing had to change in the acquisition.
- **`SI.hChannels.channelSave` as a list means interleaved pages.** Code that
  indexes `slice * frames_per_slice + i` will silently average two detectors
  together.
- **Motion is not this data's limiting factor.** suite2p registers a 98 s
  recording to 0.4 px SD with no rejected frames, and every drift value over the
  QC threshold on the 2026-09-11 stacks came from a slice too decorrelated for
  any estimate to mean anything.
