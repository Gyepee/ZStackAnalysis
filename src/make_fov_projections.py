#!/usr/bin/env python3
"""Mean / max projections and a stability trace for one plain fov_qc recording.

fov_qc acquisitions are single-plane, no behaviour. This is a display and QC
summary of one recording, not a reconstruction: no registration is applied, so
anything here includes whatever motion was in the session.

A raw max projection over thousands of two-photon frames is close to a shot-noise
map -- the maximum of N samples of a noisy pixel grows with N whether or not a
cell is there. The block-mean max (max over means of consecutive frame blocks)
and the per-pixel standard deviation are included because they are what actually
show active cells, and suite2p's own detection works off comparable images.

Rig TIFF mirror correction is applied (mini2p: flip X). See AGENTS.md.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import tifffile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

matplotlib.rcParams["font.family"] = "Arial"

RIG_FLIP_AXIS = {"bench2p": 0, "mini2p": 1}  # 2-D (Y, X) images

# The pixel size comes from src/rig_geometry.json, keyed by the manifest's
# `objective`. It is NOT derived from SI.hRoiManager.imagingFovUm, which is a
# function of SI.objectiveResolution and therefore wrong on both rigs -- 5.02
# um/px on mini2p against a true 1.61. Figures written before 2026-09-11 used
# the recorded value, so both their headers and their scale bars are off by that
# factor; those runs were deleted on 2026-09-12 (see rules.md).
import sys  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rig_geometry import pixel_size_um  # noqa: E402


def accumulate(path: Path, block: int) -> dict[str, np.ndarray]:
    """One pass over the file, holding only a block at a time."""
    with tifffile.TiffFile(path) as tif:
        pages = len(tif.pages)
        height, width = map(int, tif.pages[0].shape)
        total = np.zeros((height, width), dtype=np.float64)
        total_sq = np.zeros((height, width), dtype=np.float64)
        raw_max = np.full((height, width), -np.inf, dtype=np.float32)
        block_max = np.full((height, width), -np.inf, dtype=np.float32)
        frame_mean = np.empty(pages, dtype=np.float64)

        buffer = np.empty((block, height, width), dtype=np.float32)
        for start in range(0, pages, block):
            stop = min(start + block, pages)
            for offset in range(stop - start):
                buffer[offset] = tif.pages[start + offset].asarray()
            chunk = buffer[: stop - start]
            total += chunk.sum(axis=0, dtype=np.float64)
            total_sq += np.square(chunk, dtype=np.float64).sum(axis=0)
            np.maximum(raw_max, chunk.max(axis=0), out=raw_max)
            np.maximum(block_max, chunk.mean(axis=0), out=block_max)
            frame_mean[start:stop] = chunk.mean(axis=(1, 2))
            print(f"  {stop}/{pages} frames", flush=True)

    mean = (total / pages).astype(np.float32)
    variance = np.maximum(total_sq / pages - np.square(total / pages), 0.0)
    return {
        "mean": mean,
        "max": raw_max,
        "block_max": block_max,
        "std": np.sqrt(variance).astype(np.float32),
        "frame_mean": frame_mean,
        "pages": pages,
    }


def show(ax, image: np.ndarray, title: str, low: float = 1.0, high: float = 99.7):
    vmin, vmax = np.percentile(image, [low, high])
    ax.imshow(image, cmap="gray", vmin=vmin, vmax=vmax, interpolation="nearest")
    ax.set_title(title, fontsize=10)
    ax.set_xticks([])
    ax.set_yticks([])


from output_rules import check_output  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--session",
        type=Path,
        default=Path(
            "/datajoint-data/data/jisooj/QC/"
            "JJ_ROS-2335_2026-09-10_scan9G2575QR_sess9G2575QR"
        ),
    )
    parser.add_argument("--block", type=int, default=250)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output = check_output(args.output, __file__)
    args.output.mkdir(parents=True, exist_ok=True)

    manifest = json.loads((args.session / "collection_manifest.json").read_text())
    if manifest["acquisition_type"] != "fov_qc":
        raise SystemExit(
            f"{manifest['scan_id']} is {manifest['acquisition_type']}, not fov_qc"
        )
    if manifest["z_stack"]["enabled"]:
        raise SystemExit("Z stack enabled; this script is for single-plane recordings")

    tif_path = args.session / manifest["collected_files"]["name"]
    with tifffile.TiffFile(tif_path) as tif:
        frame_data = tif.scanimage_metadata["FrameData"]
    fov = frame_data["SI.hRoiManager.imagingFovUm"]
    recorded_fov_um = max(p[0] for p in fov) - min(p[0] for p in fov)
    rate = float(frame_data["SI.hRoiManager.scanFrameRate"])
    rig = manifest["setup_type"]
    objective = manifest.get("objective")
    if not objective:
        raise SystemExit(
            f"{manifest['scan_id']}: manifest has no `objective`; fill it with the user "
            "(DataGovernance/contract_collection_manifest.md)"
        )
    zoom = float(frame_data["SI.hRoiManager.scanZoomFactor"])

    print(f"[{manifest['scan_id']}] {tif_path}", flush=True)
    result = accumulate(tif_path, args.block)
    pages = result["pages"]
    pixel_um, calibration = pixel_size_um(objective, zoom)
    recorded_pixel_um = recorded_fov_um / result["mean"].shape[1]
    fov_um = pixel_um * result["mean"].shape[1]

    axis = RIG_FLIP_AXIS[rig]
    images = {
        key: np.flip(result[key], axis=axis)
        for key in ("mean", "max", "block_max", "std")
    }

    figure = plt.figure(figsize=(17.0, 5.4))
    grid = figure.add_gridspec(1, 5, width_ratios=[1, 1, 1, 1, 1.25], wspace=0.18)
    show(figure.add_subplot(grid[0]), images["mean"], "Mean image\nall frames")
    show(
        figure.add_subplot(grid[1]),
        images["max"],
        f"Max image\nper-pixel max over {pages} frames",
    )
    show(
        figure.add_subplot(grid[2]),
        images["block_max"],
        f"Max of {args.block}-frame block means\n(shot noise averaged down)",
    )
    show(figure.add_subplot(grid[3]), images["std"], "Std image\nper-pixel SD over time")

    trace = figure.add_subplot(grid[4])
    time_s = np.arange(pages) / rate
    trace.plot(time_s, result["frame_mean"], lw=0.6, color="#333333")
    window = max(1, int(rate * 2))
    smooth = np.convolve(
        result["frame_mean"], np.ones(window) / window, mode="valid"
    )
    trace.plot(
        time_s[window - 1 :], smooth, lw=1.6, color="#d62728", label="2 s rolling mean"
    )
    trace.set_xlabel("time (s)")
    trace.set_ylabel("frame mean (a.u.)")
    trace.set_title("Stability over the recording", fontsize=10)
    trace.legend(fontsize=8, frameon=False)

    first = float(np.mean(result["frame_mean"][: int(rate * 5)]))
    last = float(np.mean(result["frame_mean"][-int(rate * 5) :]))
    drift_pct = 100.0 * (last - first) / first

    scale_um = 200.0
    bar_px = scale_um / pixel_um
    ax0 = figure.axes[0]
    ax0.plot(
        [images["mean"].shape[1] - bar_px - 8, images["mean"].shape[1] - 8],
        [images["mean"].shape[0] - 12, images["mean"].shape[0] - 12],
        color="white",
        lw=3,
    )
    ax0.text(
        images["mean"].shape[1] - bar_px / 2 - 8,
        images["mean"].shape[0] - 18,
        f"{scale_um:.0f} um",
        color="white",
        ha="center",
        va="bottom",
        fontsize=9,
    )

    figure.suptitle(
        f"{manifest['animal_id']}  {manifest['session_timestamp'][:10]}  "
        f"scan{manifest['scan_id']}  sess{manifest['scan_id']}  "
        f"({rig}, fov_qc, no behaviour)   "
        f"{pages} frames, {pages / rate:.1f} s at {rate:.2f} Hz, "
        f"{fov_um:.0f} um FOV, {pixel_um:.2f} um/px ({calibration['status']}), "
        f"laser {manifest['laser_power']['beams']['power_percent']}%\n"
        f"No registration applied. Rig TIFF mirror corrected (mini2p: flip X). "
        f"Each panel scaled independently (1-99.7 percentile). "
        f"Recorded SI.objectiveResolution would give {recorded_pixel_um:.2f} um/px "
        f"and is not used. "
        f"First-to-last 5 s frame-mean change {drift_pct:+.1f}%.",
        fontsize=10,
    )
    figure.tight_layout(rect=(0.0, 0.0, 1.0, 0.86))
    output = args.output / f"fov_qc_{manifest['scan_id']}_projections.png"
    figure.savefig(output, dpi=150, facecolor="white")
    plt.close(figure)

    for key, image in images.items():
        tifffile.imwrite(
            args.output / f"fov_qc_{manifest['scan_id']}_{key}.tif",
            image.astype(np.float32),
        )

    provenance = {
        "schema_version": "zstack_analysis.dev.fov_qc_projections.v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "analysis_state": "exploratory",
        "method": "single-pass mean/max/block-mean-max/std, no registration",
        "animal_id": manifest["animal_id"],
        "scan_id": manifest["scan_id"],
        "session_dir": str(args.session),
        "source_path": str(tif_path),
        "source_size_bytes": tif_path.stat().st_size,
        "collection_manifest": manifest,
        "rig": rig,
        "rig_flip_axis_yx": axis,
        "frames": pages,
        "duration_s": pages / rate,
        "frame_rate_hz": rate,
        "fov_um": fov_um,
        "pixel_size_um": pixel_um,
        "objective": objective,
        "zoom": zoom,
        "xy_calibration": calibration,
        "recorded_fov_um": recorded_fov_um,
        "recorded_pixel_size_um": recorded_pixel_um,
        "recorded_is_used": False,
        "objective_resolution": frame_data["SI.objectiveResolution"],
        "zoom": frame_data["SI.hRoiManager.scanZoomFactor"],
        "channel_saved": frame_data["SI.hChannels.channelSave"],
        "block_frames": args.block,
        "frame_mean_first5s": first,
        "frame_mean_last5s": last,
        "frame_mean_drift_percent": drift_pct,
        "figure": str(output),
    }
    (args.output / f"fov_qc_{manifest['scan_id']}_provenance.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n"
    )
    print(f"wrote {output}  (drift {drift_pct:+.1f}%)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
