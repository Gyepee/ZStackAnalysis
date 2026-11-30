"""Where a script in src/ may write. Enforces the README output rule.

    outputs/<script>/<animal>_<date>_<label>/    kept analysis output (git-ignored, never overwritten)
    scratch/<script>/<animal>_<date>_<label>/    trial runs (git-ignored, delete any time)
    outputs|scratch/collab/<operator>/<script>/<animal>_<date>_<label>/
                                                 another operator's data (aeltona, yoshikih)
    fov_size_calibration/<date>_<rig>_<objective>/   a measured FOV size (tracked); only
                                                     measure_fov_size.py writes here

<script> is the file name of the script that writes, so `ls outputs/` lists the
analyses that ran. The label has no underscore.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
COLLAB_OPERATORS = ("aeltona", "yoshikih")
IDENTITY = re.compile(r"^[A-Z]{2,5}-\d{3,5}_\d{4}-\d{2}-\d{2}_[A-Za-z0-9+.\-]+$")
CALIBRATION = re.compile(r"^\d{4}-\d{2}-\d{2}_(bench2p|mini2p)_[a-z0-9.\-]+$")


def _parts(path: Path) -> tuple[Path, tuple[str, ...]]:
    resolved = Path(path).resolve()
    try:
        return resolved, resolved.relative_to(REPO).parts
    except ValueError:
        raise SystemExit(f"output must be inside {REPO}, got {resolved}")


def check_output(path: Path, script_file: str, operator: str = "jisooj") -> Path:
    """outputs|scratch/[collab/<operator>/]<script>/<animal>_<date>_<label>/ — or exit with the rule.

    Another operator's data goes under collab/<operator>/ and nowhere else, so
    collaboration results never mix with jisooj's own.
    """
    script = Path(script_file).stem
    resolved, parts = _parts(path)
    if (parts[:2] == ("outputs", "automation_v1") and len(parts) >= 4
            and parts[2] == "zstack_median" and script in {"build_volumes", "render_cuboids", "inspect_stack"}
            and IDENTITY.fullmatch(parts[3]) and operator == "jisooj"):
        return resolved
    collab = operator != "jisooj"
    if collab and operator not in COLLAB_OPERATORS:
        raise SystemExit(f"unknown collaborator {operator!r}; add it to COLLAB_OPERATORS")
    head = ("collab", operator) if collab else ()
    body = parts[1 + len(head):]
    ok = (len(parts) >= 3 + len(head) and parts[0] in ("outputs", "scratch")
          and tuple(parts[1:1 + len(head)]) == head
          and body[0] == script and IDENTITY.match(body[1]))
    if not ok:
        prefix = f"collab/{operator}/" if collab else ""
        raise SystemExit(f"output must be outputs|scratch/{prefix}{script}/<animal>_<YYYY-MM-DD>_<label>/, "
                         f"got {Path(*parts)}")
    return resolved


def check_calibration_output(path: Path) -> Path:
    """fov_size_calibration/<date>_<rig>_<objective>/ or scratch/measure_fov_size/<same>/."""
    resolved, parts = _parts(path)
    ok = (len(parts) >= 2 and parts[0] == "fov_size_calibration" and CALIBRATION.match(parts[1])) or (
        len(parts) >= 3 and parts[:2] == ("scratch", "measure_fov_size") and CALIBRATION.match(parts[2]))
    if not ok:
        raise SystemExit("output must be fov_size_calibration/<YYYY-MM-DD>_<bench2p|mini2p>_<objective>/ "
                         f"(or the same under scratch/measure_fov_size/), got {Path(*parts)}")
    return resolved
