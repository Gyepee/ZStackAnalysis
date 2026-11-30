#!/usr/bin/env python3
"""Look at one 2026-09-11 Z stack on a true micrometre scale.

Purpose: judge whether nikon_10x_0.3 is a usable objective for these stacks.
Defaults to scan9G25Q5Z6, the only one of today's five with a plane whose
frame-to-frame correlation exceeds 0.2.

Four panels:

1. **Depth profile.** p99 intensity and frame-to-frame correlation against z.
   Where correlation collapses there is no reproducible structure, so nothing
   below that is a measurement of anything.
2. **X-Z side view**, a thin slab through the signal band, drawn at the true
   voxel aspect (1.13 um XY against 2.0 um Z). The nikon_10x_0.3 axial FWHM of
   16.8 um is marked: a feature shorter than that bar in Z is the point-spread
   function, not motion and not structure.
3. **Planes through depth**, equally spaced, on a shared display scale so the
   fall-off with depth is visible rather than normalised away.
4. **Mean projection over the usable band** against the whole stack.

The bench2p vertical mirror is applied. XY spacing comes from
src/rig_geometry.json, not from SI.objectiveResolution.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import tifffile

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "src"))
from rig_geometry import apply_rig_mirror, axial_fwhm_um  # noqa: E402

CORR_USABLE = 0.2


def resolve_volume(run_dir: Path, provenance: dict) -> Path:
    """Find the volume next to its provenance, falling back to the recorded path.

    `volume_path` records where the volume was written, which is provenance and
    stays as it is. A run directory is self-contained, so the file is looked up
    beside its own provenance first; that keeps the tools working after a run is
    moved or copied without rewriting any record.
    """
    recorded = Path(provenance["volume_path"])
    local = run_dir / recorded.name
    if local.exists():
        return local
    if recorded.exists():
        return recorded
    raise SystemExit(
        f"volume not found beside {run_dir} nor at the recorded {recorded}"
    )
plt.rcParams["font.family"] = "Arial"


def stretch(image: np.ndarray, low: float, high: float) -> np.ndarray:
    if high <= low:
        return np.zeros_like(image, dtype=float)
    return np.clip((image - low) / (high - low), 0.0, 1.0)


from output_rules import check_output  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan", default="scan9G25Q5Z6")
    parser.add_argument("--volume-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True,
                        help="outputs/inspect_stack/<animal>_<date>_<scan>/")
    parser.add_argument("--slab-um", type=float, default=40.0,
                        help="thickness in Y of the X-Z side view slab")
    args = parser.parse_args()
    args.output = check_output(args.output, __file__)

    run_dir = next(args.volume_root.glob(f"*_{args.scan}"))
    provenance = json.loads((run_dir / "provenance.json").read_text())
    volume = tifffile.imread(resolve_volume(run_dir, provenance))
    volume, mirror = apply_rig_mirror(volume, provenance["resolved_setup"])

    z_um = np.asarray(provenance["z_positions_um_relative"], dtype=float)
    z_step = provenance["physical_spacing_zyx_um"][0]
    px = provenance["physical_spacing_zyx_um"][1]
    objective = provenance["objective"]
    fwhm = axial_fwhm_um(objective)

    rows = list(csv.DictReader((run_dir / "frame_stability_qc.csv").open()))
    corr = np.array([float(r["kept_frame_corr_mean"]) for r in rows])
    p99 = np.array([float(r["p99_intensity"]) for r in rows])

    usable = corr > CORR_USABLE
    band = (z_um[usable].min(), z_um[usable].max()) if usable.any() else (None, None)
    print(f"{args.scan}  {objective}  {px:.2f} um/px, {z_step} um step, "
          f"{mirror['flipped_axis']} mirror applied")
    print(f"  usable planes (corr > {CORR_USABLE}): {usable.sum()}/{len(z_um)}"
          + (f"  z {band[0]:.0f}..{band[1]:.0f} um" if usable.any() else ""))

    height, width = volume.shape[1:]
    fig = plt.figure(figsize=(15, 11))
    grid = fig.add_gridspec(3, 4, height_ratios=[1.0, 1.15, 1.0], hspace=0.38,
                            wspace=0.22)

    # 1 --- depth profile ------------------------------------------------
    ax = fig.add_subplot(grid[0, :])
    ax.plot(z_um, p99, color="#1f4e79", lw=1.4, label="p99 intensity")
    ax.set_xlabel("z (µm, relative to the session zero)", fontsize=9)
    ax.set_ylabel("p99 intensity", color="#1f4e79", fontsize=9)
    ax.tick_params(labelsize=8)
    twin = ax.twinx()
    twin.plot(z_um, corr, color="#c00000", lw=1.4, label="frame-to-frame correlation")
    twin.axhline(CORR_USABLE, color="#c00000", ls=":", lw=1.0)
    twin.set_ylabel("frame-to-frame correlation", color="#c00000", fontsize=9)
    twin.tick_params(labelsize=8)
    if usable.any():
        ax.axvspan(band[0], band[1], color="#2e8b57", alpha=0.13)
        ax.text(band[1], ax.get_ylim()[1] * 0.92,
                f"  usable band {band[0]:.0f}–{band[1]:.0f} µm "
                f"({usable.sum()} of {len(z_um)} planes)",
                fontsize=8, color="#2e8b57", va="top")
    ax.set_title(
        f"Depth profile — signal exists over {usable.sum() * z_step:.0f} µm of a "
        f"{z_um[-1] - z_um[0]:.0f} µm bracket",
        fontsize=10, loc="left")

    # 2 --- X-Z side view ------------------------------------------------
    ax = fig.add_subplot(grid[1, :2])
    centre = height // 2
    half = max(1, int(round(args.slab_um / px / 2)))
    slab = volume[:, centre - half : centre + half, :].mean(axis=1)
    low, high = np.percentile(slab, [2.0, 99.7])
    ax.imshow(stretch(slab, low, high), cmap="gray", aspect="auto",
              extent=[0, width * px, z_um[-1], z_um[0]])
    ax.set_xlabel("x (µm)", fontsize=9)
    ax.set_ylabel("z (µm)", fontsize=9)
    ax.tick_params(labelsize=8)
    bar_x = width * px * 0.06
    ax.plot([bar_x, bar_x], [z_um[0] + 10, z_um[0] + 10 + fwhm], color="#ffd700", lw=4,
            solid_capstyle="butt")
    ax.text(bar_x + width * px * 0.02, z_um[0] + 10 + fwhm / 2,
            f"axial FWHM {fwhm:.1f} µm\n(NA {objective.rsplit('_', 1)[-1]})",
            color="#ffd700", fontsize=8, va="center")
    ax.set_title(f"X–Z side view, {args.slab_um:.0f} µm slab, true voxel aspect",
                 fontsize=10, loc="left")

    # 3 --- planes through depth ----------------------------------------
    picks = np.linspace(0, len(z_um) - 1, 4).astype(int)
    if usable.any():
        picks[0] = int(np.argmax(corr))
    shared_low, shared_high = np.percentile(volume, [2.0, 99.9])
    for column, index in enumerate(picks):
        ax = fig.add_subplot(grid[1, 2:] if column == 0 else grid[2, column - 1])
        ax.imshow(stretch(volume[index], shared_low, shared_high), cmap="gray",
                  extent=[0, width * px, height * px, 0])
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title(f"z = {z_um[index]:+.0f} µm   corr {corr[index]:.3f}",
                     fontsize=9, loc="left")
        if column == 0:
            ax.plot([width * px * 0.05, width * px * 0.05 + 100],
                    [height * px * 0.94] * 2, color="#ffd700", lw=3)
            ax.text(width * px * 0.05 + 50, height * px * 0.90, "100 µm",
                    color="#ffd700", fontsize=8, ha="center")

    # 4 --- band mean vs whole stack -------------------------------------
    ax = fig.add_subplot(grid[2, 3])
    if usable.any():
        band_mean = volume[usable].mean(axis=0)
        title = f"mean over usable band\n({usable.sum()} planes)"
    else:
        band_mean = volume.mean(axis=0)
        title = "mean over whole stack\n(no usable band)"
    low, high = np.percentile(band_mean, [2.0, 99.7])
    ax.imshow(stretch(band_mean, low, high), cmap="gray",
              extent=[0, width * px, height * px, 0])
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(title, fontsize=9, loc="left")

    fig.suptitle(
        f"ROS-2338  2026-09-11  {args.scan}  bench2p  {objective}  "
        f"zoom {provenance['stage']['zoom']}  —  "
        f"{px:.2f} µm/px (measured), {z_step:.0f} µm z step, "
        f"field {width * px:.0f} µm",
        fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.965))
    args.output.mkdir(parents=True, exist_ok=True)
    out = args.output / f"inspect_{args.scan}.png"
    fig.savefig(out, dpi=140)
    print(f"  -> {out.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
