"""Where a script in src/ may write. Enforces the README output rule.

    results/<script>/<animal>_<date>_<label>/    kept analysis output (git-ignored, never overwritten)
    scratch/<script>/<animal>_<date>_<label>/    trial runs (git-ignored, delete any time)
    fov_size_calibration/<date>_<rig>_<objective>/   a measured FOV size (tracked); only
                                                     measure_xy_calibration.py writes here

<script> is the file name of the script that writes, so `ls results/` lists the
analyses that ran. The label has no underscore.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
IDENTITY = re.compile(r"^[A-Z]{2,5}-\d{3,5}_\d{4}-\d{2}-\d{2}_[A-Za-z0-9+.\-]+$")
CALIBRATION = re.compile(r"^\d{4}-\d{2}-\d{2}_(bench2p|mini2p)_[a-z0-9.\-]+$")


def _parts(path: Path) -> tuple[Path, tuple[str, ...]]:
    resolved = Path(path).resolve()
    try:
        return resolved, resolved.relative_to(REPO).parts
    except ValueError:
        raise SystemExit(f"output must be inside {REPO}, got {resolved}")


def check_output(path: Path, script_file: str) -> Path:
    """results|scratch/<script>/<animal>_<date>_<label>/ — or exit with the rule."""
    script = Path(script_file).stem
    resolved, parts = _parts(path)
    if len(parts) < 3 or parts[0] not in ("results", "scratch") or parts[1] != script or not IDENTITY.match(parts[2]):
        raise SystemExit(f"output must be results|scratch/{script}/<animal>_<YYYY-MM-DD>_<label>/, got {Path(*parts)}")
    return resolved


def check_calibration_output(path: Path) -> Path:
    """fov_size_calibration/<date>_<rig>_<objective>/ or scratch/measure_xy_calibration/<same>/."""
    resolved, parts = _parts(path)
    ok = (len(parts) >= 2 and parts[0] == "fov_size_calibration" and CALIBRATION.match(parts[1])) or (
        len(parts) >= 3 and parts[:2] == ("scratch", "measure_xy_calibration") and CALIBRATION.match(parts[2]))
    if not ok:
        raise SystemExit("output must be fov_size_calibration/<YYYY-MM-DD>_<bench2p|mini2p>_<objective>/ "
                         f"(or the same under scratch/measure_xy_calibration/), got {Path(*parts)}")
    return resolved
