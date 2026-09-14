#!/usr/bin/env python3
"""Run suite2p on one fov_qc TIFF with the lab's DataJoint paramset.

Parameters are fetched live from `roselab_imaging.ProcessingParamSet` and the
resolved dict is saved next to the output, so the run is reproducible without
the database.

Paramset choice
---------------
`LabGraph/config/ingest_profiles.json` points at `paramset_idx: 0`, but that row
is **TR's** mini2p set: `fs` 15.3845 (this recording is 35.68 Hz), `diameter` 6,
and a custom classifier under `/home/tobiasr/`. The same profile also carries
`suite2p.enabled_by_default: false` / `control_policy: "skip"`, so that pointer
was never exercised for suite2p.

`paramset_idx: 101` ("JJ: MINI2P v2 (GCaMP ch1, built-in classifier)") is JJ's
mini2p set and matches this acquisition exactly: `fs` 35.68 and `nchannels` 1.
JJ's other mini2p sets (100, 102, 1990) declare `nchannels: 2`, which this TIFF
is not -- `SI.hChannels.channelSave` is the scalar 2, so the single saved channel
is the GCaMP channel and suite2p sees exactly one channel. Passing nchannels=2
would split the 3500 frames into 1750 interleaved pairs and be wrong.

So 101 is used verbatim, with no parameter edits. Run it with
`--paramset-idx` to compare against another set.

Environment: the `datajoint` conda env (python 3.8, suite2p 0.14.6). suite2p
0.14.4 in the base python 3.12 fails to import (dataclass mutable-default).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

DJ_CONFIG = Path("/home/jisooj/Workspace/LabGraph/config/dj_local_conf.json")
DEFAULT_SESSION = Path(
    "/datajoint-data/data/jisooj/QC/JJ_ROS-2335_2026-09-10_scan9G2575QR_sess9G2575QR"
)


def fetch_paramset(idx: int) -> dict:
    import datajoint as dj

    dj.config.load(str(DJ_CONFIG))
    dj.config["loglevel"] = "ERROR"
    imaging = dj.create_virtual_module("imaging", "roselab_imaging")
    row = (imaging.ProcessingParamSet & f"paramset_idx={idx}").fetch1()
    params = {
        key: (value.tolist() if hasattr(value, "tolist") else value)
        for key, value in row["params"].items()
    }
    return {
        "paramset_idx": idx,
        "paramset_desc": row["paramset_desc"],
        "processing_method": row["processing_method"],
        "params": params,
    }


from output_rules import check_output  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, default=DEFAULT_SESSION)
    parser.add_argument("--paramset-idx", type=int, default=101)
    parser.add_argument(
        "--output", type=Path, required=True
    )
    parser.add_argument(
        "--fast-disk",
        type=Path,
        default=Path("/tmp/suite2p_fast"),
        help="Local scratch for the registration binary; deliberately not the "
        "shared /datajoint-data-2/tmp from dj_local_conf.",
    )
    args = parser.parse_args()
    args.output = check_output(args.output, __file__)

    manifest = json.loads((args.session / "collection_manifest.json").read_text())
    tif_name = manifest["collected_files"]["name"]
    tif_path = args.session / tif_name
    if not tif_path.is_file():
        raise SystemExit(f"Missing TIFF: {tif_path}")

    import tifffile

    with tifffile.TiffFile(tif_path) as tif:
        pages = len(tif.pages)
        height, width = map(int, tif.pages[0].shape)
        frame_data = tif.scanimage_metadata["FrameData"]
    rate = float(frame_data["SI.hRoiManager.scanFrameRate"])
    channel_save = frame_data["SI.hChannels.channelSave"]

    resolved = fetch_paramset(args.paramset_idx)
    params = dict(resolved["params"])

    # Guard the identity assumptions this script's docstring rests on, rather
    # than silently running a mismatched paramset.
    saved_channels = 1 if np.isscalar(channel_save) else len(channel_save)
    if params["nchannels"] != saved_channels:
        raise SystemExit(
            f"paramset {args.paramset_idx} declares nchannels={params['nchannels']} "
            f"but the TIFF saves {saved_channels} channel(s) "
            f"(SI.hChannels.channelSave={channel_save}). Pick a matching paramset."
        )
    if pages % (params["nchannels"] * params["nplanes"]):
        raise SystemExit(f"{pages} pages not divisible by channels x planes")
    if abs(params["fs"] - rate) > 0.5:
        raise SystemExit(
            f"paramset fs={params['fs']} but the TIFF reports {rate:.3f} Hz"
        )

    if args.output.exists():
        raise SystemExit(f"Output already exists, refusing to overwrite: {args.output}")
    args.output.mkdir(parents=True)
    args.fast_disk.mkdir(parents=True, exist_ok=True)

    ops = dict(params)
    ops["data_path"] = [str(args.session)]
    ops["tiff_list"] = [tif_name]
    ops["save_path0"] = str(args.output)
    ops["fast_disk"] = str(args.fast_disk)
    ops["input_format"] = "tif"

    print(
        f"[{manifest['scan_id']}] {pages} frames {height}x{width} at {rate:.2f} Hz\n"
        f"  paramset {resolved['paramset_idx']}: {resolved['paramset_desc']}",
        flush=True,
    )

    import suite2p
    from suite2p import default_ops, run_s2p

    merged = {**default_ops(), **ops}
    started = datetime.now(timezone.utc)
    run_s2p(ops=merged, db={})
    finished = datetime.now(timezone.utc)

    plane_dir = args.output / "suite2p" / "plane0"
    summary: dict = {
        "schema_version": "zstack_analysis.dev.fov_qc_suite2p.v1",
        "analysis_state": "exploratory",
        "started_utc": started.isoformat(),
        "finished_utc": finished.isoformat(),
        "runtime_s": (finished - started).total_seconds(),
        "suite2p_version": suite2p.version,
        "python": sys.version.split()[0],
        "animal_id": manifest["animal_id"],
        "scan_id": manifest["scan_id"],
        "session_dir": str(args.session),
        "source_path": str(tif_path),
        "source_size_bytes": tif_path.stat().st_size,
        "collection_manifest": manifest,
        "frames": pages,
        "frame_shape": [height, width],
        "frame_rate_hz": rate,
        "channel_saved": channel_save,
        "paramset": resolved,
        "paramset_source": "roselab_imaging.ProcessingParamSet",
        "paramset_note": "ingest_profiles.json points at idx 0 (TR, fs 15.38); "
        "idx 101 is JJ's mini2p set and matches fs and nchannels",
        "resolved_ops_overrides": {
            k: ops[k]
            for k in ("data_path", "tiff_list", "save_path0", "fast_disk", "input_format")
        },
    }

    if (plane_dir / "stat.npy").is_file():
        stat = np.load(plane_dir / "stat.npy", allow_pickle=True)
        iscell = np.load(plane_dir / "iscell.npy")
        final_ops = np.load(plane_dir / "ops.npy", allow_pickle=True).item()
        offsets = {}
        for key in ("xoff", "yoff"):
            if key in final_ops:
                values = np.asarray(final_ops[key], dtype=float)
                offsets[key] = {
                    "min": float(values.min()),
                    "max": float(values.max()),
                    "ptp": float(np.ptp(values)),
                    "std": float(values.std()),
                }
        summary["results"] = {
            "rois_total": int(len(stat)),
            "rois_iscell": int(iscell[:, 0].sum()),
            "iscell_fraction": float(iscell[:, 0].mean()),
            "rigid_offsets": offsets,
            "nonrigid_max_abs_shift_px": (
                float(np.abs(np.asarray(final_ops["xoff1"], dtype=float)).max())
                if "xoff1" in final_ops
                else None
            ),
            "badframes": int(np.asarray(final_ops.get("badframes", [])).sum())
            if "badframes" in final_ops
            else None,
            "plane_dir": str(plane_dir),
        }
        print(
            f"  ROIs {summary['results']['rois_total']}, "
            f"iscell {summary['results']['rois_iscell']}",
            flush=True,
        )
    else:
        summary["results"] = {"error": f"no stat.npy in {plane_dir}"}

    (args.output / "run_provenance.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True, default=str) + "\n"
    )
    if args.fast_disk.exists() and not any(args.fast_disk.iterdir()):
        shutil.rmtree(args.fast_disk)
    print(f"wrote {args.output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
