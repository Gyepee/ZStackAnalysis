#!/usr/bin/env python3
"""Summarize a suite2p run: registration quality, reference images, ROIs.

Motion correction is the point of the run, so the registration panels come
first: rigid XY offsets over time, non-rigid block shift spread, and the frames
suite2p flagged as bad. The ROI panels are secondary here -- this is a 98 s
fov_qc recording with no behaviour, so the cell count is a floor, not a census.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

matplotlib.rcParams["font.family"] = "Arial"

HERE = Path(__file__).resolve().parent


def show(ax, image, title, low=1.0, high=99.7, cmap="gray"):
    finite = image[np.isfinite(image)]
    vmin, vmax = np.percentile(finite, [low, high])
    ax.imshow(image, cmap=cmap, vmin=vmin, vmax=vmax, interpolation="nearest")
    ax.set_title(title, fontsize=9)
    ax.set_xticks([])
    ax.set_yticks([])


from output_rules import check_output  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True,
                        help="results/plot_suite2p_result/<animal>_<date>_<scan>/summary.png")
    args = parser.parse_args()
    args.output = check_output(args.output, __file__)

    plane = args.run / "suite2p" / "plane0"
    ops = np.load(plane / "ops.npy", allow_pickle=True).item()
    stat = np.load(plane / "stat.npy", allow_pickle=True)
    iscell = np.load(plane / "iscell.npy")
    provenance = json.loads((args.run / "run_provenance.json").read_text())

    rate = float(ops["fs"])
    xoff = np.asarray(ops["xoff"], dtype=float)
    yoff = np.asarray(ops["yoff"], dtype=float)
    time_s = np.arange(len(xoff)) / rate
    cells = iscell[:, 0].astype(bool)

    figure = plt.figure(figsize=(18.5, 8.6))
    grid = figure.add_gridspec(2, 4, hspace=0.28, wspace=0.2)

    # --- registration ---
    ax = figure.add_subplot(grid[0, :2])
    ax.plot(time_s, xoff, lw=0.8, label="x shift", color="#1f77b4")
    ax.plot(time_s, yoff, lw=0.8, label="y shift", color="#d62728")
    if "badframes" in ops:
        bad = np.asarray(ops["badframes"], dtype=bool)
        if bad.any():
            ax.plot(
                time_s[bad],
                np.full(bad.sum(), np.nanmin([xoff.min(), yoff.min()]) - 0.5),
                "|",
                color="black",
                ms=6,
                label=f"badframes ({int(bad.sum())})",
            )
    ax.set_xlabel("time (s)")
    ax.set_ylabel("rigid shift (px)")
    pixel_um = provenance.get("pixel_size_um") or 5.015
    diameter_px = float(ops.get("diameter") or 14)
    ax.set_title(
        f"Rigid registration offsets   x range {np.ptp(xoff):.0f} px, "
        f"y range {np.ptp(yoff):.0f} px   "
        f"(SD {xoff.std():.1f}/{yoff.std():.1f} px = "
        f"{yoff.std() * pixel_um:.0f} um = "
        f"{100 * yoff.std() / diameter_px:.0f}% of a {diameter_px:.0f} px cell)",
        fontsize=10,
    )
    ax.legend(fontsize=8, frameon=False, ncol=3)

    ax = figure.add_subplot(grid[0, 2])
    if "xoff1" in ops:
        # The max over blocks is set by the single worst block and pegs at the
        # maxregshiftNR ceiling almost every frame, which reads as far worse
        # motion than there is. Median across blocks is the honest summary;
        # p90 shows the spread.
        magnitude = np.hypot(
            np.asarray(ops["xoff1"], dtype=float), np.asarray(ops["yoff1"], dtype=float)
        )
        median = np.median(magnitude, axis=1)
        p90 = np.percentile(magnitude, 90, axis=1)
        ax.plot(time_s, p90, lw=0.6, color="#c6a0dc", label="p90 across blocks")
        ax.plot(time_s, median, lw=0.8, color="#6a3d9a", label="median across blocks")
        ax.set_title(
            f"Non-rigid block shift magnitude\n{magnitude.shape[1]} blocks, "
            f"median {np.median(magnitude):.2f} px, p99 "
            f"{np.percentile(magnitude, 99):.2f} px",
            fontsize=9,
        )
        ax.legend(fontsize=8, frameon=False)
    else:
        ax.text(0.5, 0.5, "no non-rigid output", ha="center")
    ax.set_xlabel("time (s)")
    ax.set_ylabel("px")

    ax = figure.add_subplot(grid[0, 3])
    ax.plot(xoff, yoff, lw=0.4, color="#7f7f7f", alpha=0.7)
    ax.scatter(xoff, yoff, s=3, c=time_s, cmap="viridis")
    ax.set_xlabel("x shift (px)")
    ax.set_ylabel("y shift (px)")
    ax.set_title("Drift trajectory (colour = time)", fontsize=9)
    ax.set_aspect("equal", adjustable="datalim")

    # --- images ---
    show(figure.add_subplot(grid[1, 0]), ops["meanImg"], "meanImg (registered)")
    key = "max_proj" if "max_proj" in ops else "meanImgE"
    show(figure.add_subplot(grid[1, 1]), ops[key], f"{key}")

    ax = figure.add_subplot(grid[1, 2])
    show(ax, ops["meanImg"], f"ROIs: {int(cells.sum())} cell / {len(stat)} total")
    for index, roi in enumerate(stat):
        colour = "#00e5ff" if cells[index] else "#ff5555"
        ax.plot(
            roi["med"][1],
            roi["med"][0],
            "o",
            ms=3,
            mfc="none",
            mec=colour,
            mew=0.8,
        )

    ax = figure.add_subplot(grid[1, 3])
    masks = np.full(ops["meanImg"].shape, np.nan)
    for index, roi in enumerate(stat):
        if cells[index]:
            masks[roi["ypix"], roi["xpix"]] = roi["lam"] / roi["lam"].max()
    ax.imshow(ops["meanImg"], cmap="gray", vmin=np.percentile(ops["meanImg"], 1),
              vmax=np.percentile(ops["meanImg"], 99.7))
    ax.imshow(masks, cmap="autumn", alpha=0.75, interpolation="nearest")
    ax.set_title("Accepted ROI masks", fontsize=9)
    ax.set_xticks([])
    ax.set_yticks([])

    manifest = provenance["collection_manifest"]
    figure.suptitle(
        f"suite2p {provenance['suite2p_version']}  |  paramset "
        f"{provenance['paramset']['paramset_idx']}: "
        f"{provenance['paramset']['paramset_desc']}\n"
        f"{manifest['animal_id']}  {manifest['session_timestamp'][:10]}  "
        f"scan{manifest['scan_id']}  ({manifest['setup_type']}, fov_qc, no behaviour)  "
        f"{provenance['frames']} frames, {provenance['frames'] / rate:.1f} s at "
        f"{rate:.2f} Hz, laser "
        f"{manifest['laser_power']['beams']['power_percent']}%\n"
        f"Images are in raw TIFF orientation (mini2p X mirror NOT undone here, "
        f"unlike the projection figure). ROI count is a floor: 98 s finds only "
        f"reliably active cells.",
        fontsize=10,
    )
    figure.tight_layout(rect=(0.0, 0.0, 1.0, 0.88))
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=150, facecolor="white")
    plt.close(figure)

    summary = {
        "rois_total": int(len(stat)),
        "rois_iscell": int(cells.sum()),
        "rigid_x_range_px": float(np.ptp(xoff)),
        "rigid_y_range_px": float(np.ptp(yoff)),
        "rigid_x_std_px": float(xoff.std()),
        "rigid_y_std_px": float(yoff.std()),
        "net_drift_px": float(
            np.hypot(xoff[-100:].mean() - xoff[:100].mean(),
                     yoff[-100:].mean() - yoff[:100].mean())
        ),
        "nonrigid_max_abs_px": (
            float(np.abs(np.concatenate([np.asarray(ops["xoff1"]),
                                         np.asarray(ops["yoff1"])])).max())
            if "xoff1" in ops else None
        ),
        "badframes": int(np.asarray(ops["badframes"]).sum()) if "badframes" in ops else None,
        "figure": str(output),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
