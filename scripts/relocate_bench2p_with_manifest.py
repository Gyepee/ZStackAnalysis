#!/usr/bin/env python3
"""Move the 16 bench2p sessions that still sit in the main root into QC/, correct
their manifests from the TIFF header, and rename the ROS-3338 folder to ROS-2335.

Why this exists
---------------
`backfill_collection_manifest.py` moved the 38 bench2p folders that had no
manifest. The 16 from 2026-09-08 and 2026-09-11 already had rig-written manifests
and stayed in the main root, where only behaviour sessions belong.

What it does
------------
1. Moves each of the 16 folders unchanged into QC/ (same name).
2. Corrects rig-written manifest values that contradict the TIFF header, as text
   edits so every other byte is preserved:
   - `acquisition_type`: `SI.hStackManager.enable` false -> `fov_qc`. The five
     2026-09-11 XY-calibration recordings are single planes but were written as
     `zstack_imaging`.
   - `z_stack.start_um` / `end_um` left empty although `SI.hMotors.samplePosition`
     Z is non-zero: start = that Z, end = start + (slices - 1) x step. This is the
     relation the same rig wrote on 2026-09-08.
   Edited manifests get a `manifest_origin` block. Before bytes are snapshotted.
3. Renames QC/JJ_ROS-3338_2026-08-21_scan9G1T9SOK_* and its TIFF to ROS-2335
   (operator statement 2026-09-14). The label occurs only in the two names; the
   TIFF header does not contain it, so no binary content changes.

Default is a dry run. `--apply` moves, edits and records.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import tifffile

REPO = Path(__file__).resolve().parents[1]
RECORD_DIR = REPO / "curation_records" / "2026-09-14"
RECORD_PATH = RECORD_DIR / "bench2p_with_manifest_relocation.json"
BEFORE_DIR = RECORD_DIR / "before"
MAIN_ROOT = Path("/datajoint-data/data/jisooj")
QC_ROOT = MAIN_ROOT / "QC"
BENCH2P_OBJECTIVE_RESOLUTION = 39.8402
PREVIOUS_RECORD = "ZStackAnalysis/curation_records/2026-09-14/bench2p_tif_only_relocation.json"

SCANS = {
    "2026-09-08": ["9G23WFYJ", "9G23WITP", "9G23WO79", "9G23WWL9", "9G23WZPO", "9G23X3A9"],
    "2026-09-11": ["9G25Q5Z6", "9G25Q8VL", "9G25QH4A", "9G25QK31", "9G25QO0I",
                   "9G25QROY", "9G25QS6X", "9G25QSLX", "9G25QT4I", "9G25QTMG"],
}
RENAME = {"scan_id": "9G1T9SOK", "from_label": "ROS-3338", "to_label": "ROS-2335"}


def last(value):
    return value[-1] if isinstance(value, list) else value


def replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"expected exactly one {old!r}, found {text.count(old)}")
    return text.replace(old, new)


def plan_manifest(folder: Path) -> tuple[str, str, list[dict]]:
    manifest_path = folder / "collection_manifest.json"
    before = manifest_path.read_bytes()
    if before.startswith(b"\xef\xbb\xbf") or b"\r\n" in before:
        raise SystemExit(f"{manifest_path}: BOM or CRLF, text edit would need care")
    text = before.decode("utf-8")
    manifest = json.loads(text)
    tif = sorted(folder.glob("*.tif"))[0]
    with tifffile.TiffFile(tif) as tf:
        fd = tf.scanimage_metadata["FrameData"]
    if fd["SI.objectiveResolution"] != BENCH2P_OBJECTIVE_RESOLUTION:
        raise SystemExit(f"{folder.name}: not bench2p")

    edits = []
    enabled = bool(fd["SI.hStackManager.enable"])
    if not enabled and manifest["acquisition_type"] == "zstack_imaging":
        text = replace_once(text, '"acquisition_type": "zstack_imaging"', '"acquisition_type": "fov_qc"')
        edits.append({"field": "acquisition_type", "before": "zstack_imaging", "after": "fov_qc",
                      "evidence": "SI.hStackManager.enable = false; single plane"})
    sample_z = last(fd["SI.hMotors.samplePosition"])
    zs = manifest["z_stack"]
    if enabled and sample_z and zs["start_um"] == [] and zs["end_um"] == []:
        slices, step = fd["SI.hStackManager.numSlices"], fd["SI.hStackManager.stackZStepSize"]
        start, end = sample_z, round(sample_z + (slices - 1) * step, 4)
        text = replace_once(text, '"start_um": [],', f'"start_um": {start},')
        text = replace_once(text, '"end_um": [],', f'"end_um": {end},')
        edits.append({"field": "z_stack.start_um", "before": [], "after": start,
                      "evidence": "SI.hMotors.samplePosition Z"})
        edits.append({"field": "z_stack.end_um", "before": [], "after": end,
                      "evidence": f"start + ({slices} - 1) x {step}"})
    if edits:
        origin = {
            "method": "rig_written_corrected_from_tiff_header",
            "record": str(RECORD_PATH.relative_to(REPO.parent)),
            "corrected_fields": [e["field"] for e in edits],
        }
        block = json.dumps({"manifest_origin": origin}, indent=2)[1:-1].rstrip()
        body = text.rstrip()
        if not body.endswith("}"):
            raise SystemExit(f"{manifest_path}: unexpected ending")
        text = body[:-1].rstrip() + "," + block + "\n}\n"
        json.loads(text)
    return before.decode("utf-8"), text, edits


def write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("x", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="move, edit and record")
    args = parser.parse_args()
    if RECORD_PATH.exists():
        raise SystemExit(f"record already exists: {RECORD_PATH}")

    moves = []
    for date, scans in SCANS.items():
        for scan in scans:
            found = list(MAIN_ROOT.glob(f"JJ_ROS-*_{date}_scan{scan}_sess{scan}"))
            if len(found) != 1:
                raise SystemExit(f"{date} {scan}: {len(found)} folders in main root")
            src = found[0]
            dest = QC_ROOT / src.name
            if dest.exists():
                raise SystemExit(f"destination exists: {dest}")
            before, after, edits = plan_manifest(src)
            moves.append((src, dest, before, after, edits))
            note = "; ".join(f"{e['field']} {e['before']} -> {e['after']}" for e in edits) or "moved only"
            print(f"  {src.name}  {note}")

    old_dir = next(QC_ROOT.glob(f"JJ_{RENAME['from_label']}_*_scan{RENAME['scan_id']}_sess*"))
    new_dir = old_dir.with_name(old_dir.name.replace(RENAME["from_label"], RENAME["to_label"]))
    old_tif = next(old_dir.glob(f"*{RENAME['from_label']}*.tif"))
    new_tif_name = old_tif.name.replace(RENAME["from_label"], RENAME["to_label"])
    if new_dir.exists():
        raise SystemExit(f"destination exists: {new_dir}")
    rename_before = (old_dir / "collection_manifest.json").read_text(encoding="utf-8")
    rename_after = replace_once(rename_before, f'"name": "{old_tif.name}"', f'"name": "{new_tif_name}"')
    rename_after = replace_once(rename_after, '"inferred_fields": [', '"renamed_from_label": "ROS-3338",\n    "inferred_fields": [')
    json.loads(rename_after)
    print(f"\n  rename {old_dir.name}\n      -> {new_dir.name}\n  tif    {old_tif.name} -> {new_tif_name}")

    print(f"\n  {len(moves)} folders to move, {sum(bool(m[4]) for m in moves)} manifests to correct")
    if not args.apply:
        print("  dry run -- nothing moved or written. Re-run with --apply.")
        return 0

    BEFORE_DIR.mkdir(parents=True, exist_ok=True)
    sessions = []
    for src, dest, before, after, edits in moves:
        if edits:
            (BEFORE_DIR / f"{src.name.split('_scan')[1].split('_')[0]}.json").write_text(before, encoding="utf-8")
        src.rename(dest)
        if edits:
            write_atomic(dest / "collection_manifest.json", after)
        sessions.append({"from": str(src), "to": str(dest), "manifest_edits": edits})

    (BEFORE_DIR / f"{RENAME['scan_id']}.json").write_text(rename_before, encoding="utf-8")
    old_tif.rename(old_dir / new_tif_name)
    old_dir.rename(new_dir)
    write_atomic(new_dir / "collection_manifest.json", rename_after)

    record = {
        "schema_version": "zstack_analysis.bench2p_with_manifest_relocation.v1",
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_source": "operator_request_and_tiff_header",
        "evidence_note": (
            "Operator, 2026-09-14: move the 16 bench2p sessions in the main root to QC/, backfill their "
            "manifests, and fix the ROS-3338 TIFF. None of the 16 scan ids is ingested or has aligned runs "
            "(datajoint_ops.browse.cli resolve, read-only, before the move)."
        ),
        "before_snapshots": str(BEFORE_DIR.relative_to(REPO.parent)),
        "sessions": sessions,
        "rename": {
            "supersedes_path_in": PREVIOUS_RECORD,
            "from": str(old_dir), "to": str(new_dir),
            "tiff_from": old_tif.name, "tiff_to": new_tif_name,
            "note": "The label occurred only in the folder and TIFF names; the TIFF header does not contain it.",
        },
    }
    RECORD_PATH.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  done, record -> {RECORD_PATH.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
