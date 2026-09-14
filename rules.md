# Rules — what this department has decided

Intent: settled decisions and the reasoning they rest on. Change only by a
user decision, and add the date. What is still open is in
[open_questions.md](open_questions.md); measured rig values are in
[rig_facts.md](rig_facts.md); per-session findings are in
[session_findings.md](session_findings.md).

## Settled 2026-09-11

**XY pixel size is measured, not read from the file.** `SI.objectiveResolution`
does not track the mounted objective — 39.8402 appears in every bench2p TIFF
from every operator, before and after objective changes — so it is the
nikon_16x calibration and is wrong for the 10× objectives by 1.55×. Measured:
**1.13 µm/px at zoom 2.5, ±3%, a field of about 580 µm**. Evidence and method in
[evidence/measure_xy_calibration/ROS-2338_2026-09-11_nikon-10x-0.3/](evidence/measure_xy_calibration/ROS-2338_2026-09-11_nikon-10x-0.3/).

**Calibration is a property of the objective, not the rig.** A pixel size is
looked up from `(objective, zoom)` in `src/rig_geometry.json` and nowhere
else. No analysis script carries one of its own.

**`objective` is recorded in the manifest.** Backfilled into all 39 manifests
that existed, with byte-exact before snapshots in `evidence/backfill_objective_field/2026-09-11/`. It is an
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
`src/frozen_pipeline/` and frozen; everything else in that tree was output.

**Code in `src/`; output goes to `results/`, `scratch/` or `evidence/` as
`<script>/<animal>_<date>_<label>/`.** Enforced by `src/output_rules.py`; the
rule is in the README. (Revised 2026-09-14 from `scripts/` and `runs/`.)

**thorlabs_10x_0.5 is `substituted`, not `assumed`.** Its pixel size is the
measured nikon_10x_0.3 value standing in, on the grounds that two nominally 10×
objectives on one 200 mm tube lens should give the same field. Every jisooj
bench2p acquisition up to 2026-09-08 depends on it.

## Settled 2026-09-14

**Every jisooj bench2p acquisition lives in `QC/`; the main root holds behaviour
sessions only.** 54 folders moved: 38 without a manifest
([record](evidence/backfill_collection_manifest/2026-09-14/bench2p_tif_only_relocation.json))
and 16 with one
([record](evidence/relocate_bench2p_with_manifest/2026-09-14/bench2p_with_manifest_relocation.json)).
None was ingested. Read raw z stacks with `--data-root /datajoint-data/data/jisooj/QC`.

**Where a manifest contradicts the TIFF header, the header wins** for
`acquisition_type` (`SI.hStackManager.enable`) and `z_stack.start_um`/`end_um`
(`SI.hMotors.samplePosition` Z, end = start + (slices − 1) × step). Corrections
are text edits with before bytes kept in `evidence/<script>/<date>/before/` and a
`manifest_origin` block in the manifest. `objective` stays an operator statement.

**`JJ_ROS-3338_2026-08-21_scan9G1T9SOK` is ROS-2335 in its name too.** Folder
and TIFF renamed; the header never held the label. This supersedes the
38-folder record's note that names keep ROS-3338.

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
