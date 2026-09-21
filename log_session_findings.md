# 기록: 세션별 확인 결과

One line per session: the single thing worth remembering about it.

**"Usable depth"** is the span over which frame-to-frame correlation exceeds
0.2 — the depth over which individual raw frames still carry reproducible
structure. Below that threshold no registration and no reconstruction means
anything, so it is the honest measure of how much of a stack is real. The full
table was produced by `audit_pre_calibration_runs.py` (deleted with the legacy runs on 2026-09-12); these numbers
are from 2026-09-11.

Objective per date is in [facts_rig.md](facts_rig.md). Because axial
resolution goes as 1/NA², **sessions with different objectives cannot be
compared by eye** — see the NA column.

## Z stacks

| Date | Animal | Scan | Objective (NA) | Span | Usable | Peak corr | The one thing |
|---|---|---|---|---|---|---|---|
| 2026-06-21 | yoshikih ref | 9G0SX857 | nikon_16x (0.8) | 162 µm | **164 µm (82/82)** | 0.672 | **The benchmark.** Every plane usable, brightest data in the project (median intensity 844). |
| 2026-08-27 | ROS-2338 | 9G1WRZL6 | thorlabs_10x (0.5) | 99 µm | 57 µm | 0.705 | Good stack; the axial streaking seen here is **real motion**, far beyond what a 5.9 µm PSF explains. |
| 2026-08-27 | ROS-2338 | 9G1WRV2H | thorlabs_10x (0.5) | 99 µm | 36 µm | 0.644 | Median correlation collapses to 0.073 and intensity to 42 — the paired stack is much worse; z-planes 0–52 carry a settling transient. |
| 2026-08-27 | ROS-2335 | 9G1WRJ8Y | thorlabs_10x (0.5) | 50 µm | 49 µm | 0.356 | Short stack, almost fully usable. |
| 2026-08-27 | ROS-2335 | 9G1WRM40 | thorlabs_10x (0.5) | 50 µm | 2 µm | 0.217 | The complementary half of the pair, and essentially unusable. |
| 2026-09-01 | ROS-2338 | 9G1ZQQ9J | thorlabs_10x (0.5) | 198 µm | **134 µm** | 0.609 | **Best of jisooj's own stacks.** Two-thirds of a 198 µm bracket usable. |
| 2026-09-01 | ROS-2338 | 9G1ZQXUT | thorlabs_10x (0.5) | 198 µm | 88 µm | 0.339 | Solid mid-depth coverage. |
| 2026-09-01 | ROS-2338 | 9G1ZR53G | thorlabs_10x (0.5) | 198 µm | 74 µm | 0.478 | Usable band sits deep (61–135 µm), not at the surface. |
| 2026-09-01 | ROS-2338 | 9G1ZQTYA | thorlabs_10x (0.5) | 198 µm | 66 µm | 0.278 | Bright (intensity 501) but correlation already middling. |
| 2026-09-08 | ROS-2335 | 9G23WZPO | thorlabs_10x (0.5) | 198 µm | 34 µm | 0.277 | **The collapse date.** Same objective as 09-01, a quarter of the usable depth. |
| 2026-09-08 | ROS-2335 | 9G23WWL9 | thorlabs_10x (0.5) | 198 µm | 28 µm | 0.316 | Same field one zoom step wider; same collapse. |
| 2026-09-08 | ROS-2338 | 9G23WFYJ | thorlabs_10x (0.5) | 198 µm | 6 µm | 0.357 | Three usable planes out of a hundred. |
| 2026-09-08 | ROS-2338 | 9G23WITP | thorlabs_10x (0.5) | 198 µm | **none** | 0.086 | No plane above threshold anywhere. |
| 2026-09-08 | ROS-2338 | 9G23WO79 | thorlabs_10x (0.5) | 98 µm | **none** | 0.090 | Same. |
| 2026-09-08 | ROS-2335 | 9G23X3A9 | thorlabs_10x (0.5) | 98 µm | **none** | 0.131 | Same, despite the highest intensity of the day (413) — brightness without reproducibility. |
| 2026-09-10 | ROS-2335 | 9G256D3C | mini2p_3x (0.45) | 148 µm | 12 µm | 0.209 | First mini2p QC stack; barely above threshold, and its per-plane mean is visibly jagged. |
| 2026-09-10 | ROS-2335 | 9G255IFY | mini2p_3x (0.45) | 98 µm | **none** | 0.186 | Nothing above threshold. |
| **2026-09-11** | ROS-2338 | 9G25Q5Z6 | nikon_10x (**0.3**) | 198 µm | 26 µm | 0.525 | **The only usable stack of the day.** Signal confined to z 0–24 µm; the other 174 µm is noise. |
| 2026-09-11 | ROS-2338 | 9G25QH4A | nikon_10x (0.3) | 198 µm | 2 µm | 0.254 | One plane. Median intensity is **negative** — below the PMT offset. |
| 2026-09-11 | ROS-2338 | 9G25QK31 | nikon_10x (0.3) | 198 µm | **none** | 0.120 | Brightest of the day (272) but nothing reproducible. Method C makes it *look* full of structure; method A correctly shows it near-empty. |
| 2026-09-11 | ROS-2338 | 9G25QO0I | nikon_10x (0.3) | 198 µm | **none** | 0.091 | 90 frames per slice instead of 60 bought nothing. |
| 2026-09-11 | ROS-2338 | 9G25Q8VL | nikon_10x (0.3) | 198 µm | **none** | 0.063 | Zoom 1 (1446 µm field); worst correlation in the project. |
| 2026-09-11 | ROS-2338 | 9G25VDIC | mini2p_3x (0.45) | 49 µm | **none** | 0.142 | mini2p QC stack, same day: nothing above threshold either. |
| **2026-09-11** | aeltona ROS-2349 | 9G25RM8Y 920 ch3 | nikon_16x (0.8) | 200 µm | **202 µm (101/101)** | 0.827 | **Same rig, same day, every plane usable.** Correlation falls only 0.75 → 0.49 across 200 µm — normal scattering, not a cliff. |
| 2026-09-11 | aeltona ROS-2349 | 9G25RM8Y 1050 ch4 | nikon_16x (0.8) | 200 µm | 102 µm | 0.238 | The independent red-shifted label; dimmer but genuinely present over half the depth. |
| 2026-09-11 | aeltona ROS-2349 | 9G25RM8Y 1050 ch3 | nikon_16x (0.8) | 200 µm | none | 0.076 | Bleed only. Exists as the alignment bridge between the two acquisitions. |
| **2026-09-11** | aeltona ROS-2350 | 9G25U4GJ 920 ch3 | nikon_16x (0.8)\* | 200 µm | **202 µm (101/101)** | 0.878 | Green label; 0.87 → 0.60 over 200 µm. \*Objective assumed from ROS-2349 (same operator, rig, user file, day) — unconfirmed. |
| 2026-09-11 | aeltona ROS-2350 | 9G25U4GJ 1050 ch4 | nikon_16x (0.8)\* | 200 µm | **202 µm (101/101)** | 0.566 | **Red label far stronger than ROS-2349's** (0.238, 51 planes), rising with depth 0.25 → 0.39. Appears as cell-sized puncta. **26 % of its high-passed amplitude is green-shaped structure, 54× what emission bleed predicts** (ROS-2349: aligned r ≈ 0); co-localisation or another cause, not bleed-through. |
| 2026-09-11 | aeltona ROS-2350 | 9G25U4GJ 1050 ch3 | nikon_16x (0.8)\* | 200 µm | none | 0.167 | Alignment bridge. Stack shifted **z −2.7, y +1.2 px (−5.4, +1.5 µm)** against the 920 nm stack 6.6 min earlier at an identical motor position — axial tissue drift. |
| 2026-09-11 | aeltona ROS-2350 | 9G25U4GJ 920 ch4 | nikon_16x (0.8)\* | 200 µm | 128 µm | 0.350 | Bleed of ch3 (slope 0.010, high-passed r 0.47 → 0.29). |

## Plain recordings (fov_qc)

| Date | Scan | The one thing |
|---|---|---|
| 2026-09-10 | 9G2575QR | mini2p, 3500 frames. First fov_qc projection set; its figure was drawn at the wrong 5.02 µm/px scale. |
| 2026-09-11 | 9G25VJCZ | Stable: brightness drift only −8.9% over 98 s. Cleanest of the day. |
| 2026-09-11 | 9G25VAX6 | Short (350 frames, 9.8 s), +64.6% brightness drift. |
| 2026-09-11 | 9G25VME0 | +57.8% brightness drift over 98 s. |
| 2026-09-11 | **9G25W24S** | **+158.7% brightness drift** — frame mean 2.5× over 98 s. suite2p nonetheless registers it almost perfectly (rigid SD 0.4/0.3 px, no bad frames) and finds **165 ROIs, 10 accepted**. Motion is not this dataset's problem. |
| 2025-11-13 | 9FX60TU5 | bench2p, ROS-2172. **The before picture**: frame correlation 0.423 and mean intensity 386 against today's mini2p 0.158 and 54. No manifest; the ScanImage user file is another operator's, so the objective is unknown. |

## What the sessions say together

Conclusions drawn from these tables live in [rules_zstack.md](rules_zstack.md) (judge by
correlation, motion is not limiting) and [questions_open.md](questions_open.md)
(why the September decline happened).

- 2026-09-15: ROS-2350 / 2026-09-11 / scan9G25U4GJ: jisooj confirmed Nikon 16× (nikon_16x_0.8); updated local session declaration, historical manifests preserved.
- 2026-09-17: ROS-2335: jisooj reports that 2026-08-27 and 2026-09-10 were probably normal during acquisition, while the other Z-stack dates had imaging issues. This is a provisional operator report, separate from measured frame-correlation QC; selected both dates for median-baseline A/C rerendering.

## ROS-2335 median-baseline rerender — 2026-09-17

Inputs: `/datajoint-data/data/jisooj/QC/JJ_ROS-2335_<date>_<scan>_<sess>/`;
session suffix equals scan suffix for all four inputs. Saved channel is 3 on
bench2p and 2 on mini2p. Manifests and TIFF headers were checked; raw inputs
were not changed. Pipeline: `median_all_frames_v1 + cumulative cross-plane XY
registration`, followed by `render_cuboids_AC_v1`; exploratory, all frames
retained. Exact code snapshots, resolved settings and source identities are
in the corresponding volume/render provenance. Output roots are
`results/build_volumes/ROS-2335_<date>_<rig>/` and
`results/render_cuboids/ROS-2335_<date>_<rig>/`.

| Date / scan | Frames/plane | Planes | Z step | Plane-center Z span | Acquisition time lower bound¹ | Planes with mean frame–median corr > 0.2 | Drift p95 / flag² |
|---|---:|---:|---:|---:|---:|---:|---|
| 2026-08-27 / scan9G1WRJ8Y | 100 | 51 | 1 µm | 50 µm | 2.84 min | 49/51 | 1.772 px / pass |
| 2026-08-27 / scan9G1WRM40 | 100 | 51 | 1 µm | 50 µm | 2.84 min | 2/51 | 2.543 px / pass |
| 2026-09-10 / scan9G255IFY | 350 | 50 | 2 µm | 98 µm | 8.17 min | 0/50 | 2.799 px / pass |
| 2026-09-10 / scan9G256D3C | 350 | 100 | 1.5 µm | 148.5 µm | 16.35 min | 7/100 | 3.282 px / needs_review |

¹ `frames_per_slice × n_slices / header_frame_rate`; excludes stage/return
overhead, not measured elapsed acquisition time. Plane time is approximately
3.34 s on bench2p and 9.81 s on mini2p. Rendering uses voxel extent `N × step`,
while first-to-last plane centers span `(N−1) × step`; the one-step difference
is intentional. Usable-band endpoints may enclose failing planes.

² The volume `overall` flag tests early-to-late shift p95 against 3 px only.
It does not certify reproducible structure or analysis eligibility; shift
estimates themselves can be unreliable in decorrelated planes.

Acquisition improvements to evaluate, not adopted settings:

- Compare 100-frame and 350-frame medians within the same mini2p stack,
  controlling temporal coverage, with frame–median correlation and drift.
  More frames can reduce random noise but lengthen exposure to motion or
  intensity changes. These cross-date runs cannot isolate a frame-count effect.
- Match physical depth coverage when comparing step sizes: changing either
  plane count or step changes coverage, runtime and the structures included.
  Interpolation for rendering does not recover unsampled detail. Current
  steps sample the rig's approximate axial FWHM several times (bench2p 5.9 µm;
  mini2p 7.3 µm), so a finer step is not by itself better optical resolution.
- Keep A/C together: C uses target optical depth divided by the stack's
  voxel Z extent and a final contrast stretch. Its physical opacity avoids
  a fixed per-plane opacity, but different total depths still change the
  display of a shared structure. A is a maximum projection and also depends
  on the sampled volume; neither render alone isolates acquisition quality.
- Current QC is frame-to-median with the same frames contributing to the
  median. Changing frame count can alter this reference dependence. A future
  controlled frame-count comparison should include an independent reference.

Access improvements: README now links results by animal/date and explains the
historical deletion. Renderer records acquisition parameters, exact code and
input identities, uses a stack-specific caveat, and refuses nonempty outputs.
The initial browser listing differed from subsequent actual directory names;
a repeated date-specific query agreed with the selected inputs. Cause was not
established; do not treat the initial listing as a stable catalog. Network TIFF
page enumeration produced read waits; a provenance-preserving local read cache
is a future performance option, not implemented by this run.
