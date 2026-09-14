#!/usr/bin/env python3
"""Build mean Z volumes for ScanImage Z stacks, on either rig.

Defaults to the five ROS-2338 2026-09-11 bench2p stacks; `--data-root`,
`--animal`, `--date` and `--scans` point it at any other session set, and
`--allow-setup` widens the rig gate for the mini2p QC acquisitions, whose
ScanImage config makes the legacy detector resolve `unknown` rather than a rig
name. The setup that actually resolved is recorded verbatim in provenance
either way, so a bypass is never silent.

Data identity
-------------
ROS-2338, 2026-09-11, bench2p, objective **nikon_10x_0.3** (NA 0.3), 100 slices
x 2 um, 512x512. The objective differs from every earlier jisooj stack
(thorlabs_10x_0.5) and its axial FWHM is 16.8 um against 5.9 um, so these
volumes are NOT directly comparable to 2026-09-08 by eye. See
rig_facts.md section 3.

| scan       | zoom | z range (relative)      | frames/slice |
|------------|------|-------------------------|--------------|
| 9G25Q5Z6   | 2.5  |    0.0 ->  198.0 um     | 60           |
| 9G25Q8VL   | 1.0  |   22.8 ->  220.8 um     | 60           |
| 9G25QH4A   | 2.5  | -103.2 ->   94.8 um     | 60           |
| 9G25QK31   | 2.5  |  -68.5 ->  129.5 um     | 60           |
| 9G25QO0I   | 2.5  |  -28.8 ->  169.2 um     | 90           |

Pipeline identity
-----------------
The frozen bench2p single-stack recipe, imported unmodified from
`src/frozen_pipeline/`:

  1. per-slice frame-stability filter   (mean_stack_frame_filtered)
  2. cumulative cross-plane XY registration (apply_cross_plane_registration)

Unlike the 2026-09-10 QC run, no gate is bypassed: `setup` resolves to
`bench2p` for these acquisitions.

What differs from every previous run in this project
----------------------------------------------------
**XY voxel spacing comes from `src/rig_geometry.json`, not from
`SI.objectiveResolution`.** The recorded constant 39.8402 is the nikon_16x
calibration and is wrong for this objective by a factor of 1.55, so every
earlier volume in this project carries an XY spacing too small by that much.
Both the recorded and the corrected spacing are written to provenance, and the
OME-TIFF carries the corrected one. Z is untouched: the z step is stage-driven
and was never affected.

Absolute stage coordinates (`SI.hMotors.axesPosition`) are recorded alongside
the relative z positions so these stacks can be placed against each other and
against later sessions even though the operator's zero differs between them.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import tifffile

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "src"))

from frozen_pipeline.bench2p_zstack import (  # noqa: E402
    discover_stack_tif,
    parse_stack_metadata,
    sha256_file,
    write_csv,
    write_json,
    write_ome_volume,
)
from frozen_pipeline.bench2p_zstack_single import (  # noqa: E402
    apply_cross_plane_registration,
    mean_stack_frame_filtered,
)
from rig_geometry import axial_fwhm_um, pixel_size_um  # noqa: E402

DATA_ROOT = Path("/datajoint-data/data/jisooj")
ANIMAL = "ROS-2338"
DATE = "2026-09-11"
SCANS = [
    "scan9G25Q5Z6",
    "scan9G25Q8VL",
    "scan9G25QH4A",
    "scan9G25QK31",
    "scan9G25QO0I",
]
DEFAULT_ALLOWED_SETUPS = ("bench2p",)

CONFIG = {
    "aggregation": "mean",
    "discard_initial_frames_per_slice": 0,
    "drift_qc_frames": 5,
    "drift_qc_p95_threshold_px": 3.0,
    "frame_stability_filter": {"enabled": True, "mad_k": 3.0, "min_keep_fraction": 0.3},
    "cross_plane_registration": {
        "enabled": True,
        "mad_k": 3.0,
        "max_step_shift_px": 10.0,
        "upsample_factor": 10,
    },
}


def stage_metadata(source: Path) -> dict:
    with tifffile.TiffFile(source) as handle:
        frame_data = (handle.scanimage_metadata or {}).get("FrameData", {})
    return {
        "axes_position_absolute": list(frame_data.get("SI.hMotors.axesPosition")),
        "sample_position_relative": list(frame_data.get("SI.hMotors.samplePosition")),
        "relative_zero_set": frame_data.get("SI.hMotors.isRelativeZeroSet"),
        "zoom": frame_data.get("SI.hRoiManager.scanZoomFactor"),
        "recorded_objective_resolution": frame_data.get("SI.objectiveResolution"),
    }


def build(
    scan_id: str,
    output_root: Path,
    *,
    data_root: Path = DATA_ROOT,
    animal: str = ANIMAL,
    date: str = DATE,
    allowed_setups: tuple[str, ...] = DEFAULT_ALLOWED_SETUPS,
) -> Path:
    source = discover_stack_tif(data_root, animal, date, scan_id)
    metadata = parse_stack_metadata(source)

    if not metadata.stack_enabled:
        raise ValueError(f"{metadata.scan_id} is not a ScanImage Z stack")
    if metadata.stack_mode.lower() != "slow":
        raise ValueError(f"{metadata.scan_id} stack mode is {metadata.stack_mode!r}")
    if metadata.setup not in allowed_setups:
        raise ValueError(
            f"{metadata.scan_id} resolved setup {metadata.setup!r}, which is not in "
            f"{allowed_setups}. Widen --allow-setup deliberately rather than "
            "relabelling the data."
        )
    if metadata.animal_id != animal:
        raise ValueError(f"{metadata.scan_id} animal {metadata.animal_id!r}")

    manifest = json.loads(
        (source.parent / "collection_manifest.json").read_text(encoding="utf-8-sig")
    )
    objective = manifest.get("objective")
    if not objective:
        raise ValueError(f"{scan_id}: manifest has no objective; backfill it first")
    if manifest.get("animal_id") != animal:
        raise ValueError(f"{scan_id}: manifest animal {manifest.get('animal_id')!r}")

    stage = stage_metadata(source)
    corrected_px, calibration = pixel_size_um(objective, stage["zoom"])

    run_dir = output_root / f"{animal}_{date}_{scan_id}"
    run_dir.mkdir(parents=True, exist_ok=True)
    print(
        f"[{metadata.scan_id}] zoom {stage['zoom']} {objective}  "
        f"XY {metadata.pixel_size_x_um:.4f} -> {corrected_px:.4f} um/px "
        f"({calibration['status']})",
        flush=True,
    )

    filt = CONFIG["frame_stability_filter"]
    volume, frame_rows, page_count = mean_stack_frame_filtered(
        metadata,
        discard_initial_frames=CONFIG["discard_initial_frames_per_slice"],
        drift_qc_frames=CONFIG["drift_qc_frames"],
        mad_k=filt["mad_k"],
        min_keep_fraction=filt["min_keep_fraction"],
    )

    reg = CONFIG["cross_plane_registration"]
    registered, reg_rows = apply_cross_plane_registration(
        volume,
        metadata.z_positions_um,
        mad_k=reg["mad_k"],
        max_step_shift_px=reg["max_step_shift_px"],
        upsample_factor=reg["upsample_factor"],
    )

    volume_path = (
        run_dir / f"{animal}_{date}_{metadata.scan_id}"
        f"__{metadata.n_slices}_plane_mean_volume.ome.tif"
    )
    write_ome_volume(
        volume_path,
        registered,
        pixel_size_x_um=corrected_px,
        pixel_size_y_um=corrected_px,
        z_step_um=metadata.z_step_um,
    )
    write_csv(run_dir / "frame_stability_qc.csv", frame_rows)
    write_csv(run_dir / "cross_plane_registration_qc.csv", reg_rows)

    drift = np.asarray(
        [row["early_to_late_shift_magnitude_px"] for row in frame_rows], dtype=float
    )
    drift_p95 = float(np.nanpercentile(drift, 95))
    cumulative = np.asarray(
        [row["cumulative_shift_magnitude_px"] for row in reg_rows], dtype=float
    )
    kept = np.asarray([row["frames_kept"] for row in frame_rows], dtype=float)
    z_positions = list(metadata.z_positions_um)

    provenance = {
        "schema_version": "zstack_analysis.dev.zstack_volume.v2",
        "pipeline": "bench2p_zstack_single recipe (frame-stability filter + "
        "cumulative cross-plane XY registration), XY spacing from "
        "src/rig_geometry.json rather than SI.objectiveResolution",
        "pipeline_source": "src/frozen_pipeline (frozen legacy recipe)",
        "analysis_state": "exploratory",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "animal_id": animal,
        "date": date,
        "scan_id": metadata.scan_id,
        "session_id": metadata.session_id,
        "source_path": str(source),
        "source_sha256": sha256_file(source),
        "source_size_bytes": metadata.size_bytes,
        "collection_manifest": manifest,
        "objective": objective,
        "axial_fwhm_um": axial_fwhm_um(objective),
        "resolved_setup": metadata.setup,
        "allowed_setups": list(allowed_setups),
        "rig_gate_bypassed": metadata.setup != "bench2p",
        "rig_for_geometry": manifest.get("setup_type"),
        "scanimage_config_path": metadata.scanimage_config_path,
        "scanimage_user_path": metadata.scanimage_user_path,
        "scanimage_version": metadata.scanimage_version,
        "stage": stage,
        "xy_calibration": calibration,
        "xy_calibration_applied": True,
        "recorded_pixel_size_um": metadata.pixel_size_x_um,
        "recorded_pixel_size_is_wrong": True,
        "n_slices": metadata.n_slices,
        "frames_per_slice": metadata.frames_per_slice,
        "tiff_pages": page_count,
        "height_px": metadata.height_px,
        "width_px": metadata.width_px,
        "physical_spacing_zyx_um": [metadata.z_step_um, corrected_px, corrected_px],
        "fov_xy_um": [corrected_px * metadata.width_px, corrected_px * metadata.height_px],
        "fov_xy_um_recorded": [metadata.fov_x_um, metadata.fov_y_um],
        "z_positions_um_relative": z_positions,
        "z_positions_um_absolute": [
            z + stage["axes_position_absolute"][2] - stage["sample_position_relative"][2]
            for z in z_positions
        ],
        "frame_rate_hz": metadata.frame_rate_hz,
        "config": CONFIG,
        "volume_path": str(volume_path),
        "volume_sha256": sha256_file(volume_path),
        "qc": {
            "mean_frames_kept": float(kept.mean()),
            "total_frames_dropped": int(sum(r["frames_dropped"] for r in frame_rows)),
            "registration_steps_applied": int(
                sum(1 for r in reg_rows if r["step_applied"])
            ),
            "registration_steps_total": len(reg_rows) - 1,
            "max_cumulative_shift_px": float(np.nanmax(cumulative)),
            "max_cumulative_shift_um": float(np.nanmax(cumulative)) * corrected_px,
            "early_to_late_drift_p95_px": drift_p95,
            "drift_qc_p95_threshold_px": CONFIG["drift_qc_p95_threshold_px"],
            "overall": "pass"
            if drift_p95 <= CONFIG["drift_qc_p95_threshold_px"]
            else "needs_review",
        },
    }
    write_json(run_dir / "provenance.json", provenance)
    print(
        f"[{metadata.scan_id}] done -> {volume_path.name}  "
        f"drift p95 {drift_p95:.3f} px ({provenance['qc']['overall']}), "
        f"kept {kept.mean():.1f}/{metadata.frames_per_slice}, "
        f"max cumulative shift {np.nanmax(cumulative):.2f} px",
        flush=True,
    )
    return run_dir


from output_rules import check_output  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, required=True,
                        help="run directory to write volumes into, "
                             "results/build_volumes/<animal>_<date>_<label>")
    parser.add_argument("--scans", nargs="*", default=SCANS)
    parser.add_argument("--data-root", type=Path, default=DATA_ROOT)
    parser.add_argument("--animal", default=ANIMAL)
    parser.add_argument("--date", default=DATE)
    parser.add_argument(
        "--allow-setup", nargs="*", default=list(DEFAULT_ALLOWED_SETUPS),
        help="resolved ScanImage setup strings to accept; the mini2p QC config "
             "resolves to 'unknown', so pass it explicitly for those",
    )
    args = parser.parse_args()
    args.output_root = check_output(args.output_root, __file__)
    for scan_id in args.scans:
        build(
            scan_id, args.output_root,
            data_root=args.data_root, animal=args.animal, date=args.date,
            allowed_setups=tuple(args.allow_setup),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
