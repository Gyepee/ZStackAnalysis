"""Where a script in src/ may write. Enforces the README output rule.

    results/<script>/<identity>/...    kept analysis output (git-ignored, never overwritten)
    scratch/<script>/<identity>/...    trial runs (git-ignored, delete any time)
    evidence/<script>/<identity>/...   records that change raw manifests or set calibration (tracked)

<script> is the file name of the script that writes, so `ls results/` lists the
analyses that ran. <identity> is <animal>_<acquisition date>_<label>, e.g.
ROS-2338_2026-09-11_scan9G25Q5Z6 or ROS-2338_2026-09-11_bench2p; the label has no
underscore.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
IDENTITY = re.compile(r"^[A-Z]{2,5}-\d{3,5}_\d{4}-\d{2}-\d{2}_[A-Za-z0-9+.\-]+$")


def check_output(path: Path, script_file: str, roots: tuple[str, ...] = ("results", "scratch")) -> Path:
    """Return the resolved path, or exit with the rule it breaks."""
    script = Path(script_file).stem
    resolved = Path(path).resolve()
    rule = f"{'|'.join(roots)}/{script}/<animal>_<YYYY-MM-DD>_<label>/"
    try:
        parts = resolved.relative_to(REPO).parts
    except ValueError:
        raise SystemExit(f"output must be under {REPO}/{rule}, got {resolved}")
    if len(parts) < 3 or parts[0] not in roots or parts[1] != script or not IDENTITY.match(parts[2]):
        raise SystemExit(f"output must be {rule}, got {Path(*parts)}")
    return resolved
