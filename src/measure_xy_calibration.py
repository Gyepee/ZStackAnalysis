#!/usr/bin/env python3
"""Measure an objective's XY pixel size from a stage translation series.

This is how `src/rig_geometry.json` gets a `status: measured` entry. It was
run for nikon_10x_0.3 on 2026-09-11 and gave 1.13 um/px at zoom 2.5; run it
again per objective, which is what thorlabs_10x_0.5 is still waiting for.

The acquisition it needs
------------------------
Four or five single-plane recordings of the same field at different stage X
positions, nothing else moved. On 2026-09-11 that was five acquisitions over
1313.5 um and took about four minutes. Steps should be roughly half a field so
consecutive positions still overlap; a step near or past a full field cannot be
registered at all and is skipped automatically.

Motor units must be known to be micrometres. Verify once against something of
known size -- the 1.3 mm prism was used for this rig -- because the whole
measurement is `um_per_px = d_motor / d_pixel` and the motor is the ruler.

Method, and why each part is there
----------------------------------
1. Per-pixel median over the frames of each acquisition, then the rig mirror.
2. **High-pass** (subtract a Gaussian). Without this the fixed illumination and
   vignetting pattern, which does not move with the stage, dominates the
   correlation and the answer scatters. This was the difference between a failed
   first attempt and a clean result.
3. **Exhaustive overlap-normalised NCC scan over dx**, with a dy search. Plain
   or phase cross-correlation is unusable at these shifts: 200-450 px on a
   512 px frame wraps around, making +372 and -140 indistinguishable.
4. **Only pairs that can geometrically overlap enter the fit.** Fitting all
   pairs including impossible ones is what produced 4.20 um/px on the first
   attempt against an eventual 1.13.
5. Through-origin fit of pixel shift against motor displacement. The slope is
   px/um; the dy component gives the stage-to-image rotation.

Outputs a per-pair NCC curve figure, a motor-coordinate mosaic that tests the
answer without reusing the correlation peaks, and a provenance JSON.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import tifffile
from scipy.ndimage import gaussian_filter

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from rig_geometry import apply_rig_mirror, objective as objective_spec  # noqa: E402

HIGHPASS_SIGMA_PX = 20.0
DY_SEARCH = range(-25, 26)
MIN_OVERLAP_FRACTION = 0.15
MIN_NCC = 0.30
MIN_PEAK_PROMINENCE = 0.10

plt.rcParams["font.family"] = "Arial"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_position(data_root: Path, animal: str, date: str, scan: str, rig: str) -> dict:
    matches = sorted(data_root.glob(f"*_{animal}_{date}_{scan}_sess*"))
    if len(matches) != 1:
        raise SystemExit(f"{scan}: expected one session dir, found {len(matches)}")
    tifs = sorted(matches[0].glob("*.tif"))
    if len(tifs) != 1:
        raise SystemExit(f"{scan}: expected one TIFF, found {len(tifs)}")
    source = tifs[0]

    with tifffile.TiffFile(source) as handle:
        frame_data = (handle.scanimage_metadata or {}).get("FrameData", {})
        stack = handle.asarray()
    if stack.ndim != 3:
        raise SystemExit(f"{scan}: expected a frame stack, got {stack.shape}")

    print(f"  [{scan}] {stack.shape} {stack.dtype}", flush=True)
    # Per-pixel median over frames: the project's default baseline.
    image, _ = apply_rig_mirror(np.median(stack.astype(np.float32), axis=0), rig)
    return {
        "scan_id": scan,
        "source_path": str(source),
        "source_sha256": sha256_file(source),
        "n_frames": int(stack.shape[0]),
        "zoom": float(frame_data["SI.hRoiManager.scanZoomFactor"]),
        "axes_position": [float(v) for v in frame_data["SI.hMotors.axesPosition"]],
        "sample_position": [float(v) for v in frame_data["SI.hMotors.samplePosition"]],
        "recorded_objective_resolution": frame_data.get("SI.objectiveResolution"),
        "image": image,
    }


def overlap_ncc(a: np.ndarray, b: np.ndarray, dy: int, dx: int) -> tuple[float, float]:
    height, width = a.shape
    ay0, by0 = (dy, 0) if dy >= 0 else (0, -dy)
    ax0, bx0 = (dx, 0) if dx >= 0 else (0, -dx)
    rows, cols = height - abs(dy), width - abs(dx)
    if rows <= 1 or cols <= 1:
        return float("nan"), 0.0
    pa = a[ay0 : ay0 + rows, ax0 : ax0 + cols].ravel()
    pb = b[by0 : by0 + rows, bx0 : bx0 + cols].ravel()
    pa = pa - pa.mean()
    pb = pb - pb.mean()
    denominator = np.sqrt((pa @ pa) * (pb @ pb))
    if denominator == 0:
        return float("nan"), 0.0
    return float((pa @ pb) / denominator), float(rows * cols / (height * width))


def scan_pair(a: np.ndarray, b: np.ndarray) -> dict:
    width = a.shape[1]
    limit = int(width * (1 - MIN_OVERLAP_FRACTION))
    dxs = np.arange(-limit, limit + 1)
    curve = np.full(dxs.size, np.nan)
    best = {"ncc": -np.inf, "dx": 0, "dy": 0, "overlap": 0.0}

    for dy in DY_SEARCH:
        for index, dx in enumerate(dxs):
            value, fraction = overlap_ncc(a, b, dy, int(dx))
            if fraction < MIN_OVERLAP_FRACTION or not np.isfinite(value):
                continue
            if not np.isfinite(curve[index]) or value > curve[index]:
                curve[index] = value
            if value > best["ncc"]:
                best = {"ncc": value, "dx": int(dx), "dy": int(dy), "overlap": fraction}

    order = np.argsort(np.where(np.isfinite(curve), curve, -np.inf))[::-1]
    runner_up = float("nan")
    for index in order:
        if abs(int(dxs[index]) - best["dx"]) > 20:
            runner_up = float(curve[index])
            break
    return {"dxs": dxs, "curve": curve, "best": best,
            "runner_up": runner_up, "prominence": best["ncc"] - runner_up}


def mosaic(images: np.ndarray, motor_x: np.ndarray, um_per_px: float) -> np.ndarray:
    height, width = images.shape[1:]
    offsets = np.round(-(motor_x - motor_x.min()) / um_per_px).astype(int)
    offsets -= offsets.min()
    total = np.zeros((height, int(offsets.max() + width)))
    count = np.zeros_like(total)
    for image, offset in zip(images, offsets):
        low, high = np.percentile(image, [2.0, 99.5])
        total[:, offset : offset + width] += np.clip(
            (image - low) / max(high - low, 1e-9), 0, 1)
        count[:, offset : offset + width] += 1
    return np.divide(total, count, out=np.zeros_like(total), where=count > 0)


from output_rules import check_output  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--animal", required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--scans", nargs="+", required=True,
                        help="the translation series, any order")
    parser.add_argument("--objective", required=True,
                        help="the objective being calibrated, as named in "
                             "src/rig_geometry.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output = check_output(args.output, __file__, roots=("evidence", "scratch"))
    args.output.mkdir(parents=True, exist_ok=True)

    rig = objective_spec(args.objective)["rig"]
    print(f"Calibrating {args.objective} on {rig}. Loading:", flush=True)
    positions = [load_position(args.data_root, args.animal, args.date, scan, rig)
                 for scan in args.scans]

    zooms = {p["zoom"] for p in positions}
    if len(zooms) != 1:
        raise SystemExit(f"the series mixes zooms {zooms}; one zoom per measurement")
    zoom = zooms.pop()

    axes = np.array([p["axes_position"] for p in positions])
    y_spread, z_spread = float(np.ptp(axes[:, 1])), float(np.ptp(axes[:, 2]))
    if y_spread > 1e-6 or z_spread > 1e-6:
        raise SystemExit(
            f"the stage moved off the X axis (dY={y_spread}, dZ={z_spread}); "
            "this measurement needs a pure X translation"
        )
    print(f"\n  pure X translation confirmed, span {np.ptp(axes[:, 0]):.1f} um, "
          f"zoom {zoom}\n", flush=True)

    width = positions[0]["image"].shape[1]
    filtered = [p["image"] - gaussian_filter(p["image"], HIGHPASS_SIGMA_PX)
                for p in positions]
    reach = width * (1 - MIN_OVERLAP_FRACTION)

    results = []
    for i, j in itertools.combinations(range(len(positions)), 2):
        d_motor = positions[j]["axes_position"][0] - positions[i]["axes_position"][0]
        scan = scan_pair(filtered[i], filtered[j])
        best = scan["best"]
        um_per_px = abs(d_motor) / abs(best["dx"]) if best["dx"] else float("nan")
        used = best["ncc"] >= MIN_NCC and scan["prominence"] > MIN_PEAK_PROMINENCE
        print(f"  {positions[i]['scan_id'][-5:]}->{positions[j]['scan_id'][-5:]}  "
              f"dmotor {d_motor:+8.1f}  dx {best['dx']:+5d}  dy {best['dy']:+4d}  "
              f"ncc {best['ncc']:.3f} (2nd {scan['runner_up']:.3f})  "
              f"-> {um_per_px:.4f} um/px  {'USED' if used else 'rejected'}")
        results.append({"from": positions[i]["scan_id"], "to": positions[j]["scan_id"],
                        "d_motor_um": d_motor, "dx_px": best["dx"],
                        "dy_px": best["dy"], "ncc": best["ncc"],
                        "runner_up_ncc": scan["runner_up"],
                        "peak_prominence": scan["prominence"],
                        "overlap_fraction": best["overlap"],
                        "um_per_px": um_per_px, "used_in_fit": used,
                        "geometrically_possible": abs(d_motor) / um_per_px < reach
                        if np.isfinite(um_per_px) else False,
                        "_scan": scan})

    used = [r for r in results if r["used_in_fit"]]
    if not used:
        raise SystemExit(
            "no pair produced a prominent correlation peak. Either the steps are "
            "too large to overlap, or the field has too little structure to "
            "register. Do not guess a pixel size from this."
        )

    motor = np.array([r["d_motor_um"] for r in used])
    dx = np.array([float(r["dx_px"]) for r in used])
    dy = np.array([float(r["dy_px"]) for r in used])
    slope = float((motor @ dx) / (motor @ motor))
    um_per_px = abs(1.0 / slope)
    residual = dx - slope * motor
    rotation = float(np.degrees(np.arctan2((motor @ dy) / (motor @ motor), slope)))
    spread = [r["um_per_px"] for r in used]

    print(f"\nFit over {len(used)} pair(s):"
          f"\n  pixel size     {um_per_px:.4f} um/px at zoom {zoom}"
          f"\n  field          {um_per_px * width:.1f} um over {width} px"
          f"\n  pair spread    {min(spread):.4f} - {max(spread):.4f}"
          f"\n  residual       {np.abs(residual).max():.2f} px max"
          f"\n  stage rotation {rotation:+.2f} deg from the image X axis")

    # Figures: the per-pair curves, and a mosaic that reuses no correlation peak.
    fig, axes_fig = plt.subplots(len(results), 1, figsize=(9, 2.1 * len(results)),
                                 sharex=True, squeeze=False)
    for ax, result in zip(axes_fig[:, 0], results):
        ax.plot(result["_scan"]["dxs"], result["_scan"]["curve"], lw=1.0,
                color="#1f4e79")
        ax.axvline(result["dx_px"], color="#c00000", lw=1.0,
                   label=f"peak {result['dx_px']:+d} px  NCC {result['ncc']:.3f}")
        ax.set_ylabel("NCC", fontsize=9)
        ax.set_title(f"{result['from'][-5:]} -> {result['to'][-5:]}   "
                     f"motor {result['d_motor_um']:+.1f} um   "
                     f"[{'used' if result['used_in_fit'] else 'rejected'}]",
                     fontsize=9, loc="left")
        ax.legend(fontsize=7, loc="upper left")
        ax.grid(alpha=0.25, lw=0.5)
    axes_fig[-1, 0].set_xlabel("dx (pixels)", fontsize=9)
    fig.suptitle(f"{args.animal} {args.date} {rig} {args.objective} zoom {zoom} — "
                 f"NCC vs dx (high-pass {HIGHPASS_SIGMA_PX:.0f} px)", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.985))
    curves_path = args.output / "ncc_curves.png"
    fig.savefig(curves_path, dpi=150)
    plt.close(fig)

    images = np.stack([p["image"] for p in positions])
    motor_x = axes[:, 0]
    recorded_px = None
    recorded = positions[0]["recorded_objective_resolution"]
    candidates = [("measured", um_per_px)]
    if recorded:
        recorded_px = float(objective_spec(args.objective)["xy_calibration"]
                            ["frame_px"])
        recorded_px = (932.26 / zoom) / width if rig == "bench2p" else None
        if recorded_px:
            candidates.insert(0, (f"recorded ({recorded})", recorded_px))
    fig, axes_fig = plt.subplots(len(candidates), 1, figsize=(14, 4 * len(candidates)),
                                 squeeze=False)
    for ax, (label, pixel) in zip(axes_fig[:, 0], candidates):
        panorama = mosaic(images, motor_x, pixel)
        ax.imshow(panorama, cmap="gray", aspect="equal", vmin=0, vmax=1)
        ax.set_title(f"{label}   {pixel:.4f} um/px   field {pixel * width:.0f} um",
                     fontsize=10, loc="left")
        ax.set_xticks([]); ax.set_yticks([])
    fig.suptitle("Fields placed at their motor coordinates. A correct pixel size "
                 "makes the anatomy continue across every seam; a wrong one tears "
                 "it or leaves a gap.", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    mosaic_path = args.output / "mosaic_proof.png"
    fig.savefig(mosaic_path, dpi=150)

    for result in results:
        del result["_scan"]
    provenance = {
        "schema_version": "zstack_analysis.xy_calibration.v2",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "animal_id": args.animal, "date": args.date, "rig": rig,
        "objective": args.objective, "zoom": zoom, "frame_width_px": width,
        "method": "per-pixel median over frames, rig mirror, high-pass "
        f"(Gaussian sigma {HIGHPASS_SIGMA_PX} px), exhaustive overlap-normalised "
        "NCC scan over dx with a dy search, through-origin fit on pairs with a "
        "prominent peak",
        "highpass_sigma_px": HIGHPASS_SIGMA_PX,
        "min_overlap_fraction": MIN_OVERLAP_FRACTION,
        "min_ncc": MIN_NCC, "min_peak_prominence": MIN_PEAK_PROMINENCE,
        "motor_units_note": "motor units are micrometres; verify once against an "
        "object of known size before trusting a measurement",
        "inputs": [{k: v for k, v in p.items() if k != "image"} for p in positions],
        "pairs": results,
        "result": {
            "um_per_px": um_per_px, "fov_um": um_per_px * width,
            "reference_zoom": zoom, "n_pairs_used": len(used),
            "pair_spread_um_per_px": [min(spread), max(spread)],
            "residual_px_max": float(np.abs(residual).max()),
            "stage_rotation_deg": rotation,
        },
        "figures": {"ncc_curves": str(curves_path), "mosaic": str(mosaic_path)},
        "next_step": "copy um_per_px and reference_zoom into the objective's "
        "xy_calibration block in src/rig_geometry.json with status 'measured'",
    }
    (args.output / "xy_calibration.json").write_text(
        json.dumps(provenance, indent=2) + "\n")
    print(f"\n  -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
