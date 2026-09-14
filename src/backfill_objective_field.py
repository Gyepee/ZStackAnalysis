#!/usr/bin/env python3
"""Backfill the `objective` field into existing collection manifests.

Why this exists
---------------
`objective` first appears in the manifests written on 2026-09-11. Every earlier
manifest omits the key entirely, and two of the 2026-09-11 bench2p manifests
carry the placeholder value `"unspecified"` (operator-confirmed writer bug).
The objective determines the XY calibration and the axial PSF, so an analysis
that compares stacks across dates cannot be stated as like-for-like without it.

Values are an operator statement made on 2026-09-11, not a measurement and not
derivable from the TIFFs: `SI.objectiveResolution` is 39.8402 in every bench2p
file regardless of which objective was mounted, which is precisely the defect
that makes this record necessary.

  bench2p, up to and including 2026-09-08   thorlabs_10x_0.5
  bench2p, 2026-09-11                       nikon_10x_0.3
  mini2p, always (fixed objective)          mini2p_3x_0.45

yoshikih's acquisitions (nikon_16x_0.8) are deliberately NOT touched: no
collection manifest exists anywhere under that data root, and it is another
operator's directory. That value is recorded in rig_facts.md instead.

How it writes
-------------
The manifests come from two different writers with incompatible formatting --
one plain UTF-8 / LF / 2-space / `": "`, one UTF-8-BOM / CRLF / 4-space /
`":  "`. A `json.load` + `json.dump` round trip would silently reformat the
whole file, including float repr such as `2.0000000000000036`. So this inserts
a single line directly after the `setup_type` line, copying that line's own
indentation and colon spacing, and rewrites nothing else. Files whose only
change is a placeholder value get that value replaced in place.

Originals are snapshotted byte-for-byte before any write.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RECORD_DIR = REPO / "evidence" / "backfill_objective_field" / datetime.now().strftime("%Y-%m-%d")

MAIN_ROOT = Path("/datajoint-data/data/jisooj")
QC_ROOT = MAIN_ROOT / "QC"

# Identity is declared explicitly per rig and date, never inferred from folder
# position. `date_max` is inclusive; None means no upper bound.
RULES = [
    {"setup": "bench2p", "date_max": "2026-09-08", "objective": "thorlabs_10x_0.5"},
    {"setup": "bench2p", "date_min": "2026-09-11", "objective": "nikon_10x_0.3"},
    {"setup": "mini2p", "objective": "mini2p_3x_0.45"},
]

SETUP_LINE = re.compile(rb'^(?P<indent>[ \t]*)"setup_type"(?P<sep>:\s*)"(?P<value>[^"]*)"')
OBJECTIVE_LINE = re.compile(rb'^(?P<indent>[ \t]*)"objective"(?P<sep>:\s*)"(?P<value>[^"]*)"')


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def resolve_objective(setup: str, date: str) -> str | None:
    for rule in RULES:
        if rule["setup"] != setup:
            continue
        if "date_max" in rule and date > rule["date_max"]:
            continue
        if "date_min" in rule and date < rule["date_min"]:
            continue
        return rule["objective"]
    return None


def plan_edit(raw: bytes, objective: str) -> tuple[bytes, str]:
    """Return (new_bytes, action). Raises if the file's shape is unexpected."""
    lines = raw.splitlines(keepends=True)

    existing = [i for i, ln in enumerate(lines) if OBJECTIVE_LINE.match(ln)]
    if len(existing) > 1:
        raise ValueError("multiple objective lines")
    if existing:
        idx = existing[0]
        match = OBJECTIVE_LINE.match(lines[idx])
        current = match.group("value").decode()
        if current == objective:
            return raw, "already correct"
        if current != "unspecified":
            raise ValueError(
                f"refusing to overwrite an objective already set to {current!r}"
            )
        lines[idx] = lines[idx].replace(
            b'"' + current.encode() + b'"', b'"' + objective.encode() + b'"', 1
        )
        return b"".join(lines), f"replaced placeholder {current!r}"

    setups = [i for i, ln in enumerate(lines) if SETUP_LINE.match(ln)]
    if len(setups) != 1:
        raise ValueError(f"expected exactly one setup_type line, found {len(setups)}")
    idx = setups[0]
    match = SETUP_LINE.match(lines[idx])
    indent = match.group("indent")
    sep = match.group("sep")

    # Copy this file's own line ending rather than assuming one.
    body = lines[idx].rstrip(b"\r\n")
    ending = lines[idx][len(body):]
    if not body.endswith(b","):
        raise ValueError("setup_type line does not end with a comma")

    new_line = indent + b'"objective"' + sep + b'"' + objective.encode() + b'",' + ending
    lines.insert(idx + 1, new_line)
    return b"".join(lines), "inserted"


def discover() -> list[dict]:
    targets = []
    for root in (MAIN_ROOT, QC_ROOT):
        for path in sorted(root.glob("JJ_*/collection_manifest.json")):
            session = path.parent.name
            date = session.split("_")[2]
            # utf-8-sig transparently handles both the BOM and plain files.
            manifest = json.loads(path.read_text(encoding="utf-8-sig"))
            setup = manifest.get("setup_type")
            objective = resolve_objective(setup, date)
            if objective is None:
                raise ValueError(f"no rule for setup={setup!r} date={date} ({session})")
            targets.append(
                {
                    "path": path,
                    "session": session,
                    "root": "QC" if root == QC_ROOT else "main",
                    "animal_id": manifest.get("animal_id"),
                    "date": date,
                    "scan_id": manifest.get("scan_id"),
                    "setup_type": setup,
                    "acquisition_type": manifest.get("acquisition_type"),
                    "objective": objective,
                }
            )
    return targets


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="write the manifests; without it, only the plan is printed",
    )
    args = parser.parse_args()

    targets = discover()
    before_dir = RECORD_DIR / "before"
    sessions = []
    counts: dict[str, int] = {}

    for target in targets:
        raw = target["path"].read_bytes()
        try:
            new_raw, action = plan_edit(raw, target["objective"])
        except ValueError as exc:
            print(f"  SKIP {target['session']}: {exc}", file=sys.stderr)
            counts["skipped"] = counts.get("skipped", 0) + 1
            continue

        counts[action] = counts.get(action, 0) + 1
        print(
            f"  [{action:24s}] {target['setup_type']:8s} {target['date']} "
            f"{target['scan_id']:9s} -> {target['objective']}"
        )
        if action == "already correct":
            continue

        entry = {
            "session_dir": target["session"],
            "data_root": target["root"],
            "animal_id": target["animal_id"],
            "date": target["date"],
            "scan_id": target["scan_id"],
            "setup_type": target["setup_type"],
            "acquisition_type": target["acquisition_type"],
            "manifest_path": str(target["path"]),
            "action": action,
            "objective_after": target["objective"],
            "manifest_sha256_before": sha256_bytes(raw),
            "manifest_sha256_after": sha256_bytes(new_raw),
        }

        if args.apply:
            before_dir.mkdir(parents=True, exist_ok=True)
            snapshot = before_dir / f"{target['scan_id']}.json"
            if snapshot.exists():
                raise SystemExit(f"snapshot already exists: {snapshot}")
            shutil.copy2(target["path"], snapshot)
            entry["snapshot"] = str(snapshot.relative_to(REPO))

            target["path"].write_bytes(new_raw)
            check = target["path"].read_bytes()
            if sha256_bytes(check) != entry["manifest_sha256_after"]:
                raise SystemExit(f"verification failed for {target['path']}")
            reparsed = json.loads(check.decode("utf-8-sig"))
            if reparsed.get("objective") != target["objective"]:
                raise SystemExit(f"reparse mismatch for {target['path']}")

        sessions.append(entry)

    print(f"\n  {dict(sorted(counts.items()))}  ({len(targets)} manifests examined)")

    if not args.apply:
        print("\n  dry run -- nothing written. Re-run with --apply.")
        return 0

    record = {
        "schema_version": "zstack_analysis.collection_manifest_objective_backfill.v1",
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_source": "operator_statement",
        "evidence_note": (
            "Objective per rig and date stated by the operator on 2026-09-11. Not a "
            "measurement and not recoverable from the TIFFs: SI.objectiveResolution "
            "is 39.8402 in every bench2p file regardless of the mounted objective."
        ),
        "field_added": "objective",
        "rules": RULES,
        "not_touched": {
            "yoshikih": {
                "objective": "nikon_16x_0.8",
                "reason": (
                    "No collection_manifest.json exists anywhere under "
                    "/datajoint-data/data/yoshikih, and it is another operator's "
                    "data root. Recorded in ZStackAnalysis/rig_facts.md "
                    "instead."
                ),
            },
            "sessions_without_manifests": (
                "897 session directories under the jisooj data root have no "
                "collection_manifest.json at all, including the 2026-08-27 stacks "
                "scan9G1WRV2H and scan9G1WRZL6. Creating manifests is a separate "
                "task and is out of scope here."
            ),
        },
        "write_method": (
            "Single-line insertion after the setup_type line, copying that line's "
            "indentation, colon spacing and line ending. No JSON round trip, so "
            "float repr, key order, BOM and CRLF are preserved byte-for-byte."
        ),
        "sessions": sessions,
    }
    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    # Manifests keep arriving, so a rerun must not overwrite the record of what
    # an earlier run did. Each run gets its own numbered record.
    out = RECORD_DIR / "objective_field_backfill.json"
    serial = 2
    while out.exists():
        out = RECORD_DIR / f"objective_field_backfill.{serial}.json"
        serial += 1
    out.write_text(json.dumps(record, indent=2) + "\n")
    print(f"  record -> {out.relative_to(REPO)}")
    print(f"  snapshots -> {before_dir.relative_to(REPO)}/ ({len(sessions)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
