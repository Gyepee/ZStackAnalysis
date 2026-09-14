# Session findings

One line per session: the single thing worth remembering about it.

**"Usable depth"** is the span over which frame-to-frame correlation exceeds
0.2 — the depth over which individual raw frames still carry reproducible
structure. Below that threshold no registration and no reconstruction means
anything, so it is the honest measure of how much of a stack is real. The full
table was produced by `audit_pre_calibration_runs.py` (deleted with the legacy runs on 2026-09-12); these numbers
are from 2026-09-11.

Objective per date is in [rig_facts.md](rig_facts.md). Because axial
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

**1. Usable depth tracks objective NA, and the 2026-09-11 comparison is close to
controlled.** Median usable depth by objective: NA 0.8 → 164 µm (yoshikih) and
202 µm (aeltona); NA 0.5 → 35 µm; NA 0.45 → 6 µm; NA 0.3 → 0 µm, best case
26 µm. aeltona's stack is the same rig on the same day as jisooj's worst ones.

**2. But the collapse predates the objective change.** 2026-09-08 already lost
most of the depth while still on the thorlabs NA 0.5, the same objective that
gave 134 µm a week earlier. So NA is a dominant factor and the September decline
is a second one; neither explains the other.

**3. Motion is not the limiting factor.** suite2p on 9G25W24S registers to
sub-pixel precision with zero rejected frames. And every drift value above the
3 px QC threshold in the 2026-09-11 stacks came from a slice whose frame
correlation was below 0.2 — where no registration estimate means anything. The
reported drift numbers on those stacks measure noise, not movement.

**4. Brightness and reproducibility are different things.** 9G23X3A9 has the
highest intensity of its day and no usable plane; 9G25QK31 the same. Judge a
stack on frame correlation, not on how bright the projection looks.
