# Open questions — current state

Status: last checked 2026-09-14 against the rules, the evidence folder and the
QC root. Re-check before relying on an item; move it into
[rules.md](rules.md) when the user settles it.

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
python3 src/measure_xy_calibration.py \
    --data-root <root> --animal <id> --date <date> \
    --scans <five scan ids> --objective thorlabs_10x_0.5 \
    --output evidence/measure_xy_calibration/<animal>_<date>_thorlabs-10x-0.5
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
