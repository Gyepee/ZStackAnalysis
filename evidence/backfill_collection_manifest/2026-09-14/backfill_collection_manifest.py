#!/usr/bin/env python3
"""Move bench2p TIF-only sessions to QC/ and write their missing collection manifests.

Why this exists
---------------
Between 2026-08-21 and 2026-09-06, 38 bench2p acquisitions (z stacks and plain
recordings, no behaviour) were uploaded to the jisooj main root with no
`collection_manifest.json`. The QC/ root for behaviour-free acquisitions only
started on 2026-09-10. In the main root these folders look like mini2p2
behaviour sessions to folder-name discovery and crashed the weekly pre-ingest
pose QC from 2026-08-23 on.

What it does, per folder
------------------------
1. Moves the folder unchanged from the main root into QC/ (same name).
2. Writes a new `collection_manifest.json` from the TIFF's ScanImage header.
   Existing manifests are never overwritten.

What is read and what is inferred
---------------------------------
Read from the header: z-stack geometry, beam powers and z-adjust, acquisition
start (`epoch`), file names and sizes. Rig: `SI.objectiveResolution` 39.8402 is
bench2p in every file checked; the folders are refused otherwise.

Not in the TIFF, so inferred and listed in the manifest's `manifest_origin`:
- `objective`: operator rule of 2026-09-11 (bench2p up to 2026-09-08 ->
  thorlabs_10x_0.5).
- `acquisition_type`: stack enabled -> zstack_imaging, else fov_qc.
- beam names: the bench2p rig manifests of 2026-09-08 and 2026-09-11 list two
  beams in the order 920nm Toptica, 1050nm Toptica.
- `animal_id`: the folder label, except ANIMAL_CORRECTIONS (operator statement).
  Folder, TIFF names and embedded metadata keep the acquisition-time label.

Default is a dry run. `--apply` moves, writes and records.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import tifffile

REPO = Path(__file__).resolve().parents[1]
RECORD_DIR = REPO / "curation_records" / "2026-09-14"
MAIN_ROOT = Path("/datajoint-data/data/jisooj")
QC_ROOT = MAIN_ROOT / "QC"
DATE_MIN, DATE_MAX = "2026-08-01", "2026-09-09"
BENCH2P_OBJECTIVE_RESOLUTION = 39.8402
BENCH2P_BEAM_NAMES = ["920nm Toptica", "1050nm Toptica"]
ANIMAL_CORRECTIONS = {"9G1T9SOK": "ROS-2335"}  # operator statement 2026-09-14
FOLDER_RE = re.compile(r"^JJ_(ROS-\d+)_(\d{4}-\d{2}-\d{2})_scan(\w+)_sess\w+$")


def objective_for(setup: str, date: str) -> str:
    if setup == "bench2p" and date <= "2026-09-08":
        return "thorlabs_10x_0.5"
    raise SystemExit(f"no objective rule for {setup} {date}")


def discover(root: Path) -> list[Path]:
    out = []
    for d in sorted(root.glob("JJ_ROS-*_scan*_sess*")):
        m = FOLDER_RE.match(d.name)
        if not m or not (DATE_MIN <= m.group(2) <= DATE_MAX):
            continue
        if any(d.glob("*.h5")) or any(d.glob("*tracking*.csv")) or (d / "collection_manifest.json").exists():
            continue
        if any(d.glob("*.tif")):
            out.append(d)
    return out


def epoch_timestamp(description: str) -> str:
    m = re.search(r"epoch = \[([^\]]*)\]", description)
    y, mo, dd, hh, mi, sec = m.group(1).split()
    s = float(sec)
    return f"{int(y):04d}-{int(mo):02d}-{int(dd):02d} {int(hh):02d}:{int(mi):02d}:{int(s):02d}.{round((s % 1) * 1000):03d}"


def adjust_name(value: str) -> str:
    return str(value).rsplit(".", 1)[-1]


def listify(value) -> list:
    return value if isinstance(value, list) else [value]


def build_manifest(folder: Path, tifs: list[Path], created_at: str) -> tuple[dict, dict]:
    animal_label, date, scan_id = FOLDER_RE.match(folder.name).groups()
    with tifffile.TiffFile(tifs[0]) as tf:
        fd = tf.scanimage_metadata["FrameData"]
        description = tf.pages[0].description
    if fd["SI.objectiveResolution"] != BENCH2P_OBJECTIVE_RESOLUTION:
        raise SystemExit(f"{folder.name}: objectiveResolution {fd['SI.objectiveResolution']} is not bench2p")
    powers = listify(fd["SI.hBeams.powers"])
    if len(powers) != len(BENCH2P_BEAM_NAMES):
        raise SystemExit(f"{folder.name}: {len(powers)} beams, expected {len(BENCH2P_BEAM_NAMES)}")

    enabled = bool(fd["SI.hStackManager.enable"])
    z_stack: dict = {"enabled": enabled}
    # Rig writer rule, reproduced on three rig manifests: start is the sample-relative
    # motor Z when a relative zero is in use, else empty.
    sample_z = listify(fd["SI.hMotors.samplePosition"])[-1]
    start_um = sample_z if sample_z else []
    end_um = round(sample_z + (fd["SI.hStackManager.numSlices"] - 1) * fd["SI.hStackManager.stackZStepSize"], 3) if sample_z else []
    if enabled:
        z_stack.update({
            "definition": fd["SI.hStackManager.stackDefinition"],
            "mode": fd["SI.hStackManager.stackMode"],
            "actuator": fd["SI.hStackManager.stackActuator"],
            "fast_waveform": fd["SI.hStackManager.stackFastWaveformType"],
            "start_um": start_um,
            "end_um": end_um,
            "step_um": fd["SI.hStackManager.stackZStepSize"],
            "num_slices": fd["SI.hStackManager.numSlices"],
            "frames_per_slice": fd["SI.hStackManager.framesPerSlice"],
            "num_volumes": fd["SI.hStackManager.numVolumes"],
            "return_home": bool(fd["SI.hStackManager.stackReturnHome"]),
            "centered": bool(fd["SI.hStackManager.centeredStack"]),
            "close_shutter_between_slices": bool(fd["SI.hStackManager.closeShutterBetweenSlices"]),
            "use_start_end_powers": bool(fd["SI.hStackManager.useStartEndPowers"]),
        })
    fractions = listify(fd["SI.hBeams.powerFractions"])
    adjusts = listify(fd["SI.hBeams.pzAdjust"])
    lut = listify(fd["SI.hBeams.pzLUTSource"])
    beams = [
        {
            "name": BENCH2P_BEAM_NAMES[i],
            "power_fraction": fractions[i],
            "power_percent": powers[i],
            "power_z_adjust": adjust_name(adjusts[i]),
            "length_constant_um": None,
            "stack_start_power_fraction": [],
            "stack_end_power_fraction": [],
            "power_z_lut_source": lut[i],
        }
        for i in range(len(powers))
    ]
    files = [{"name": t.name, "bytes": float(t.stat().st_size)} for t in tifs]
    animal_id = ANIMAL_CORRECTIONS.get(scan_id, animal_label)
    inferred = ["objective", "acquisition_type", "session_timestamp", "laser_power.beams[].name"]
    if enabled:
        inferred += ["z_stack.start_um", "z_stack.end_um"]
    if animal_id != animal_label:
        inferred.append("animal_id")
    manifest = {
        "schema_version": "1.0",
        "created_at": created_at,
        "setup_type": "bench2p",
        "objective": objective_for("bench2p", date),
        "animal_id": animal_id,
        "scan_id": scan_id,
        "acquisition_type": "zstack_imaging" if enabled else "fov_qc",
        "session_timestamp": epoch_timestamp(description),
        "z_stack": z_stack,
        "laser_power": {"beams": beams},
        "collected_files": files[0] if len(files) == 1 else files,
        "manifest_origin": {
            "method": "backfilled_from_tiff_header",
            "record": "ZStackAnalysis/curation_records/2026-09-14/bench2p_tif_only_relocation.json",
            "inferred_fields": inferred,
        },
    }
    facts = {"animal_label": animal_label, "date": date, "scan_id": scan_id}
    if enabled:
        saved_per_slice = -(-fd["SI.hStackManager.framesPerSlice"] // fd["SI.hScan2D.logAverageFactor"])
        expected = fd["SI.hStackManager.numSlices"] * saved_per_slice * fd["SI.hStackManager.numVolumes"] * len(listify(fd["SI.hChannels.channelSave"]))
        facts["expected_pages"] = expected
    return manifest, facts


def estimated_pages(tif: Path) -> int:
    with tifffile.TiffFile(tif) as tf:
        first = tf.pages[0].offset
        try:
            step = tf.pages[1].offset - first
        except IndexError:
            return 1
    return round((tif.stat().st_size - first) / step)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="move folders, write manifests and the record")
    args = parser.parse_args()

    targets = discover(MAIN_ROOT)
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    entries = []
    for folder in targets:
        tifs = sorted(folder.glob("*.tif"))
        manifest, facts = build_manifest(folder, tifs, created_at)
        dest = QC_ROOT / folder.name
        if dest.exists():
            raise SystemExit(f"destination exists: {dest}")
        entry = {
            **facts,
            "animal_id": manifest["animal_id"],
            "from": str(folder),
            "to": str(dest),
            "files": [{"name": t.name, "bytes": t.stat().st_size} for t in tifs]
            + [{"name": p.name, "kind": "dir" if p.is_dir() else "file"} for p in sorted(folder.iterdir()) if p.suffix != ".tif"],
            "acquisition_type": manifest["acquisition_type"],
        }
        if "expected_pages" in facts:
            got = sum(estimated_pages(t) for t in tifs)
            entry["estimated_pages"] = got
            entry["complete"] = got >= facts["expected_pages"]
        entries.append((folder, dest, manifest, entry))
        flag = "" if entry.get("complete", True) else f"  INCOMPLETE {entry['estimated_pages']}/{facts['expected_pages']} pages"
        print(f"  {folder.name}  {manifest['acquisition_type']:15s} {manifest['animal_id']}{flag}")

    print(f"\n  {len(entries)} folders")
    if not args.apply:
        print("  dry run -- nothing moved or written. Re-run with --apply.")
        return 0

    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    record_path = RECORD_DIR / "bench2p_tif_only_relocation.json"
    if record_path.exists():
        raise SystemExit(f"record already exists: {record_path}")
    done = []
    for folder, dest, manifest, entry in entries:
        folder.rename(dest)
        target = dest / "collection_manifest.json"
        with target.open("x", encoding="utf-8", newline="\n") as fh:
            json.dump(manifest, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        done.append(entry)
    record = {
        "schema_version": "zstack_analysis.bench2p_tif_only_relocation.v1",
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_source": "operator_statement_and_tiff_header",
        "evidence_note": (
            "Operator, 2026-09-14: TIF-only folders in the main root were not acquired on mini2p and "
            "belong in QC/; ROS-3338 is ROS-2335. Every TIFF header has objectiveResolution 39.8402 "
            "(bench2p). None of the scan ids exists in DataJoint scan.Scan (checked read-only before the move)."
        ),
        "animal_id_corrections": [
            {"scan_id": k, "folder_label": "ROS-3338", "animal_id": v,
             "note": "Manifest carries the corrected id. Folder name, TIFF name and embedded metadata keep ROS-3338."}
            for k, v in ANIMAL_CORRECTIONS.items()
        ],
        "inference_rules": {
            "objective": "bench2p up to and including 2026-09-08 -> thorlabs_10x_0.5 (operator rule, 2026-09-11)",
            "acquisition_type": "SI.hStackManager.enable true -> zstack_imaging, false -> fov_qc",
            "beam_names": "order from bench2p rig manifests of 2026-09-08 and 2026-09-11",
            "session_timestamp": "TIFF epoch (acquisition start). Rig manifests record a time about 4 min later, at collection",
            "z_start_end": "start = SI.hMotors.samplePosition Z when non-zero, end = start + (slices - 1) x step; empty when zero. Header precision is 2 decimals",
            "complete": "estimated pages from file size and IFD spacing, compared with slices x ceil(frames / logAverageFactor) x volumes x channels",
        },
        "sessions": done,
    }
    record_path.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  moved {len(done)} folders to {QC_ROOT}, wrote manifests, record -> {record_path.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
