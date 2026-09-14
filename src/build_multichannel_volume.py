#!/usr/bin/env python3
"""Reference Z stack from aeltona's 2026-09-11 ROS-2349 session.

Identity
--------
This is another operator's acquisition. It carries **no collection manifest**,
and the legacy identity parser cannot read it either: it derives animal, date
and scan from the session folder name, and these stacks sit in a `zstacks/`
subfolder. So identity is declared explicitly below, written to this project as
`identity.json`, and carried into every output. Nothing is written into
aeltona's data root.

    /datajoint-data/data/aeltona/AA_ROS-2349_2026-09-11_scan9G25RM8Y_sess9G25RM8Y
        zstacks/AA_ROS-2349_zstack920_00001.tif    920 nm at 40 %
        zstacks/AA_ROS-2349_zstack1050_00001.tif   1050 nm at 20 %

Both are bench2p (ScanImage config `bench2p_1_img`, user `aeltona`), zoom 1.5,
101 slices x 2 um = 200 um, 30 frames per slice, 512 x 512 — the same field at
two excitation wavelengths.

Two channels are saved
----------------------
`SI.hChannels.channelSave` is `[3, 4]` and the file holds 6060 pages for
101 x 30 = 3030 frames, so the two channels are **interleaved page by page**.
The legacy averaging function indexes pages as
`slice_index * frames_per_slice + local_index`, which assumes one channel; run
unmodified it would average the two detectors together as if they were
consecutive frames. So the channels are separated into single-channel TIFFs
first and the legacy functions then run unmodified on one channel at a time.
That keeps the method identical to every other stack in this project rather
than reimplementing the recipe here.

Calibration
-----------
The objective is **nikon_16x_0.8** (stated by jisooj, 2026-09-11; nothing in the
data records it). That matters twice over. It is the objective
`SI.objectiveResolution = 39.8402` was actually calibrated for, so unlike
jisooj's 10x stacks the recorded constant is correct here and the run asserts
the agreement rather than assuming it: 1.21 um/px at zoom 1.5, a 621.5 um field.
And at NA 0.8 the axial FWHM is about 2.2 um against 16.8 um for the
nikon_10x_0.3 on jisooj's stacks the same day — so this reference differs from
them in optics, not only in sample.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import tifffile

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SCRATCH = Path(
    os.environ.get(
        "ZSTACK_SCRATCH",
        "/tmp/claude-1007/-home-jisooj-Workspace/"
        "6e9e28f6-9045-4c86-b0f0-5563741e4edc/scratchpad",
    )
)
sys.path.insert(0, str(REPO / "src"))

from frozen_pipeline.bench2p_zstack import (  # noqa: E402
    StackMetadata,
    sha256_file,
    write_csv,
    write_json,
    write_ome_volume,
)
from frozen_pipeline.bench2p_zstack_single import (  # noqa: E402
    apply_cross_plane_registration,
    mean_stack_frame_filtered,
)
from rig_geometry import pixel_size_um  # noqa: E402

SESSION = Path(
    "/datajoint-data/data/aeltona/"
    "AA_ROS-2349_2026-09-11_scan9G25RM8Y_sess9G25RM8Y"
)

# Declared, not inferred. Everything here is read back from the TIFF and
# cross-checked in `verify_identity` before anything is computed.
IDENTITY = {
    "operator": "aeltona",
    "animal_id": "ROS-2349",
    "date": "2026-09-11",
    "scan_id": "scan9G25RM8Y",
    "session_id": "sess9G25RM8Y",
    "setup_type": "bench2p",
    "acquisition_type": "zstack_imaging",
    "objective": "nikon_16x_0.8",
    "objective_note": "Stated by jisooj on 2026-09-11 (aeltona's lens). Not in "
    "the data: this session has no collection manifest. It is the objective "
    "SI.objectiveResolution = 39.8402 actually belongs to, so for THIS session "
    "the recorded constant is the right one -- unlike jisooj's 10x stacks.",
    "manifest_source": "declared in this project by jisooj, 2026-09-11; nothing "
    "was written into aeltona's data root",
    "stacks": {
        "920": {"file": "zstacks/AA_ROS-2349_zstack920_00001.tif",
                "excitation_nm": 920, "power_percent": 40},
        "1050": {"file": "zstacks/AA_ROS-2349_zstack1050_00001.tif",
                 "excitation_nm": 1050, "power_percent": 20},
    },
}

CONFIG = {
    "aggregation": "mean",
    "discard_initial_frames_per_slice": 0,
    "drift_qc_frames": 5,
    "drift_qc_p95_threshold_px": 3.0,
    "frame_stability_filter": {"enabled": True, "mad_k": 3.0, "min_keep_fraction": 0.3},
    "cross_plane_registration": {
        "enabled": True, "mad_k": 3.0, "max_step_shift_px": 10.0,
        "upsample_factor": 10,
    },
}


def read_scanimage(source: Path) -> dict:
    with tifffile.TiffFile(source) as handle:
        frame_data = (handle.scanimage_metadata or {}).get("FrameData", {})
        pages = len(handle.pages)
        first = handle.pages.first
        shape, dtype = tuple(int(n) for n in first.shape), str(first.dtype)
    channels = frame_data.get("SI.hChannels.channelSave")
    channels = list(channels) if isinstance(channels, (list, tuple)) else [channels]
    zs = frame_data.get("SI.hStackManager.zs")
    return {
        "pages": pages,
        "frame_shape": shape,
        "dtype": dtype,
        "channels_saved": channels,
        "n_slices": int(frame_data["SI.hStackManager.numSlices"]),
        "frames_per_slice": int(frame_data["SI.hStackManager.framesPerSlice"]),
        "z_step_um": float(frame_data["SI.hStackManager.stackZStepSize"]),
        "stack_mode": str(frame_data.get("SI.hStackManager.stackMode")),
        "stack_enabled": bool(frame_data.get("SI.hStackManager.enable")),
        "zoom": float(frame_data["SI.hRoiManager.scanZoomFactor"]),
        "frame_rate_hz": float(frame_data["SI.hRoiManager.scanFrameRate"]),
        "objective_resolution": frame_data.get("SI.objectiveResolution"),
        "beam_powers": frame_data.get("SI.hBeams.powers"),
        "axes_position_absolute": list(frame_data.get("SI.hMotors.axesPosition")),
        "sample_position_relative": list(frame_data.get("SI.hMotors.samplePosition")),
        "config_path": frame_data.get("SI.hConfigurationSaver.cfgFilename"),
        "user_path": frame_data.get("SI.hConfigurationSaver.usrFilename"),
        "version": frame_data.get("SI.VERSION_MAJOR"),
        "z_positions_um": [float(z) for z in zs[:: max(1, len(zs) // 1)]] if zs else [],
        "z_first_last": [float(zs[0]), float(zs[-1])] if zs else None,
    }


def verify_identity(info: dict, source: Path) -> None:
    """Fail loudly if the declared identity disagrees with the file."""
    problems = []
    if not info["stack_enabled"]:
        problems.append("SI.hStackManager.enable is False")
    if info["stack_mode"].lower() != "slow":
        problems.append(f"stack mode is {info['stack_mode']!r}, expected slow")
    expected = info["n_slices"] * info["frames_per_slice"] * len(info["channels_saved"])
    if info["pages"] != expected:
        problems.append(
            f"{info['pages']} pages against {info['n_slices']}x"
            f"{info['frames_per_slice']}x{len(info['channels_saved'])} = {expected}"
        )
    if IDENTITY["animal_id"] not in source.name:
        problems.append(f"declared animal {IDENTITY['animal_id']} not in {source.name}")
    if "bench2p" not in str(info["user_path"] or info["config_path"] or "").lower():
        problems.append(f"config path {info['user_path']!r} is not a bench2p path")
    if problems:
        raise SystemExit(
            "declared identity disagrees with the file:\n  - " + "\n  - ".join(problems)
        )


def split_channel(source: Path, info: dict, channel_index: int, out: Path) -> Path:
    """Write one interleaved channel out as a single-channel TIFF."""
    n_channels = len(info["channels_saved"])
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        print(f"  channel {channel_index} already split -> {out}", flush=True)
        return out
    frames = info["n_slices"] * info["frames_per_slice"]
    print(f"  splitting channel {channel_index} of {n_channels}: "
          f"{frames} frames -> {out.name}", flush=True)
    with tifffile.TiffFile(source) as handle, tifffile.TiffWriter(out, bigtiff=True) as writer:
        for index in range(frames):
            page = handle.pages[index * n_channels + channel_index]
            writer.write(page.asarray(), contiguous=True)
            if (index + 1) % 500 == 0:
                print(f"    {index + 1}/{frames}", flush=True)
    return out


def make_metadata(source: Path, info: dict, pixel_um: float, z_um: list) -> StackMetadata:
    stat = source.stat()
    return StackMetadata(
        source_path=source,
        session_dir=SESSION,
        animal_id=IDENTITY["animal_id"],
        date=IDENTITY["date"],
        scan_id=IDENTITY["scan_id"],
        session_id=IDENTITY["session_id"],
        setup=IDENTITY["setup_type"],
        scanimage_config_path=info["config_path"],
        scanimage_user_path=info["user_path"],
        scanimage_version=info["version"],
        stack_mode=info["stack_mode"],
        stack_enabled=info["stack_enabled"],
        n_slices=info["n_slices"],
        frames_per_slice=info["frames_per_slice"],
        expected_pages=info["n_slices"] * info["frames_per_slice"],
        height_px=info["frame_shape"][0],
        width_px=info["frame_shape"][1],
        dtype=info["dtype"],
        z_step_um=info["z_step_um"],
        z_positions_um=z_um,
        fov_x_um=pixel_um * info["frame_shape"][1],
        fov_y_um=pixel_um * info["frame_shape"][0],
        pixel_size_x_um=pixel_um,
        pixel_size_y_um=pixel_um,
        frame_rate_hz=info["frame_rate_hz"],
        size_bytes=stat.st_size,
        mtime_ns=stat.st_mtime_ns,
    )


from output_rules import check_output  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wavelength", default="920", choices=["920", "1050"])
    parser.add_argument("--channel", type=int, default=0,
                        help="index into SI.hChannels.channelSave")
    parser.add_argument("--output-root", type=Path, required=True,
                        help="run directory to write volumes into")
    args = parser.parse_args()
    args.output_root = check_output(args.output_root, __file__)

    spec = IDENTITY["stacks"][args.wavelength]
    source = SESSION / spec["file"]
    info = read_scanimage(source)
    verify_identity(info, source)

    if not 0 <= args.channel < len(info["channels_saved"]):
        raise SystemExit(
            f"channel index {args.channel} outside channelSave "
            f"{info['channels_saved']}"
        )
    channel_id = info["channels_saved"][args.channel]

    # nikon_16x_0.8 is the objective 39.8402 was calibrated for, so here the
    # recorded value and the lookup agree; the check below asserts that rather
    # than assuming it.
    assumed_px, calibration = pixel_size_um(IDENTITY["objective"], info["zoom"])
    recorded_px = (932.26 / info["zoom"]) / info["frame_shape"][1]
    if abs(assumed_px - recorded_px) / recorded_px > 0.02:
        raise SystemExit(
            f"lookup {assumed_px:.4f} um/px disagrees with the recorded "
            f"{recorded_px:.4f} for {IDENTITY['objective']}; resolve before running"
        )

    print(f"[{IDENTITY['animal_id']} {args.wavelength}nm ch{channel_id}] {source}")
    print(f"  {info['pages']} pages, channels {info['channels_saved']}, "
          f"{info['n_slices']} x {info['frames_per_slice']} frames, zoom {info['zoom']}")
    print(f"  XY {assumed_px:.2f} um/px ({IDENTITY['objective']}); recorded gives "
          f"{recorded_px:.2f} um/px -- they agree, as they should for this objective.")

    single = split_channel(
        source, info, args.channel,
        SCRATCH / "aeltona_ref" / f"{args.wavelength}_ch{channel_id}.tif",
    )

    z_um = list(
        np.asarray(info["z_first_last"][0])
        + np.arange(info["n_slices"]) * info["z_step_um"]
    )
    metadata = make_metadata(single, info, assumed_px, [float(z) for z in z_um])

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
        volume, metadata.z_positions_um,
        mad_k=reg["mad_k"], max_step_shift_px=reg["max_step_shift_px"],
        upsample_factor=reg["upsample_factor"],
    )

    run_dir = (
        args.output_root
        / f"{IDENTITY['animal_id']}_{IDENTITY['date']}_{args.wavelength}nm_ch{channel_id}"
    )
    run_dir.mkdir(parents=True, exist_ok=True)
    volume_path = run_dir / (
        f"{IDENTITY['animal_id']}_{IDENTITY['date']}_{IDENTITY['scan_id']}"
        f"__{args.wavelength}nm_ch{channel_id}__{metadata.n_slices}"
        "_plane_mean_volume.ome.tif"
    )
    write_ome_volume(
        volume_path, registered,
        pixel_size_x_um=assumed_px, pixel_size_y_um=assumed_px,
        z_step_um=metadata.z_step_um,
    )
    write_csv(run_dir / "frame_stability_qc.csv", frame_rows)
    write_csv(run_dir / "cross_plane_registration_qc.csv", reg_rows)

    drift = np.asarray(
        [r["early_to_late_shift_magnitude_px"] for r in frame_rows], dtype=float
    )
    drift_p95 = float(np.nanpercentile(drift, 95))
    cumulative = np.asarray(
        [r["cumulative_shift_magnitude_px"] for r in reg_rows], dtype=float
    )
    kept = np.asarray([r["frames_kept"] for r in frame_rows], dtype=float)

    provenance = {
        "schema_version": "zstack_analysis.dev.zstack_volume.v2",
        "pipeline": "bench2p_zstack_single recipe (frame-stability filter + "
        "cumulative cross-plane XY registration) on one de-interleaved channel",
        "analysis_state": "exploratory",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "identity": IDENTITY,
        "identity_note": "Third-party acquisition with no collection manifest; "
        "identity is declared in this project, not read from the data root.",
        "animal_id": IDENTITY["animal_id"],
        "date": IDENTITY["date"],
        "scan_id": IDENTITY["scan_id"],
        "session_id": IDENTITY["session_id"],
        "resolved_setup": IDENTITY["setup_type"],
        "rig_for_geometry": IDENTITY["setup_type"],
        "objective": IDENTITY["objective"],
        "excitation_nm": spec["excitation_nm"],
        "laser_power_percent": spec["power_percent"],
        "channel_index": args.channel,
        "channel_id": channel_id,
        "channels_saved": info["channels_saved"],
        "channel_deinterleaved": True,
        "source_path": str(source),
        "source_sha256": sha256_file(source),
        "source_size_bytes": source.stat().st_size,
        "deinterleaved_path": str(single),
        "scanimage": info,
        "stage": {
            "axes_position_absolute": info["axes_position_absolute"],
            "sample_position_relative": info["sample_position_relative"],
        },
        "xy_calibration": {
            **calibration,
            "um_per_px": assumed_px,
            "recorded_um_per_px": recorded_px,
            "recorded_agrees": True,
            "basis": "Objective stated by jisooj as nikon_16x_0.8. That is the "
            "objective SI.objectiveResolution = 39.8402 belongs to, so the "
            "recorded constant applies to this session and the two agree.",
        },
        "n_slices": metadata.n_slices,
        "frames_per_slice": metadata.frames_per_slice,
        "tiff_pages": page_count,
        "height_px": metadata.height_px,
        "width_px": metadata.width_px,
        "physical_spacing_zyx_um": [metadata.z_step_um, assumed_px, assumed_px],
        "fov_xy_um": [metadata.fov_x_um, metadata.fov_y_um],
        "z_positions_um_relative": list(metadata.z_positions_um),
        "frame_rate_hz": metadata.frame_rate_hz,
        "config": CONFIG,
        "volume_path": str(volume_path),
        "volume_sha256": sha256_file(volume_path),
        "qc": {
            "mean_frames_kept": float(kept.mean()),
            "total_frames_dropped": int(sum(r["frames_dropped"] for r in frame_rows)),
            "max_cumulative_shift_px": float(np.nanmax(cumulative)),
            "early_to_late_drift_p95_px": drift_p95,
            "drift_qc_p95_threshold_px": CONFIG["drift_qc_p95_threshold_px"],
            "overall": "pass" if drift_p95 <= CONFIG["drift_qc_p95_threshold_px"]
            else "needs_review",
        },
    }
    write_json(run_dir / "provenance.json", provenance)
    write_json(args.output_root.parent / "identity.json", IDENTITY)
    print(f"  done -> {volume_path.name}  drift p95 {drift_p95:.3f} px "
          f"({provenance['qc']['overall']}), kept {kept.mean():.1f}/"
          f"{metadata.frames_per_slice}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
