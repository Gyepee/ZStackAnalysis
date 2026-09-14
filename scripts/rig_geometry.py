#!/usr/bin/env python3
"""Load `config/rig_geometry.json` so no script hardcodes a flip axis or pixel size.

Orientation is a property of the rig; XY calibration is a property of the
objective. Resolve the objective from the manifest's `objective` key and look it
up here -- never read `SI.objectiveResolution`, which does not track the mounted
objective and is wrong for both 10x objectives.

    from rig_geometry import apply_rig_mirror, pixel_size_um, axial_fwhm_um

Run as a script to print the sheet:  python3 scripts/rig_geometry.py
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

CONFIG = Path(__file__).resolve().parents[1] / "config" / "rig_geometry.json"


@lru_cache(maxsize=1)
def load() -> dict:
    return json.loads(CONFIG.read_text())


def rig(setup_type: str) -> dict:
    rigs = load()["rigs"]
    if setup_type not in rigs:
        raise KeyError(
            f"unknown setup_type {setup_type!r}; known rigs: {sorted(rigs)}. "
            "Resolve the rig from collection_manifest.json rather than guessing."
        )
    return rigs[setup_type]


def objective(name: str) -> dict:
    objectives = load()["objectives"]
    if name not in objectives:
        raise KeyError(
            f"unknown objective {name!r}; known: {sorted(objectives)}. "
            "Resolve it from the manifest's `objective` key."
        )
    return objectives[name]


def mirror_axis(setup_type: str, ndim: int) -> int:
    """numpy axis to flip for a raw TIFF array: ndim 3 is Z-Y-X, ndim 2 is Y-X."""
    mirror = rig(setup_type)["raw_tiff_mirror"]
    if ndim == 3:
        return mirror["numpy_axis_zyx"]
    if ndim == 2:
        return mirror["numpy_axis_yx"]
    raise ValueError(f"expected a 2-D image or 3-D volume, got ndim={ndim}")


def apply_rig_mirror(array: np.ndarray, setup_type: str) -> tuple[np.ndarray, dict]:
    """Undo the per-rig raw-TIFF mirror. Returns the array and what was applied."""
    axis = mirror_axis(setup_type, array.ndim)
    mirror = rig(setup_type)["raw_tiff_mirror"]
    return np.flip(array, axis=axis), {
        "setup_type": setup_type,
        "flipped_axis": mirror["flipped_axis"],
        "numpy_axis": axis,
        "source": CONFIG.name,
    }


def pixel_size_um(objective_name: str, zoom: float) -> tuple[float, dict]:
    """XY pixel size for an objective at a given zoom, with its provenance.

    The returned status always carries how the number was obtained -- measured,
    assumed from another objective, or a manufacturer specification -- so a
    caller can record it rather than presenting an assumption as a measurement.
    """
    spec = objective(objective_name)
    calibration = spec["xy_calibration"]
    reference_zoom = calibration["reference_zoom"]
    value = calibration["um_per_px"] * reference_zoom / zoom

    status = {
        "objective": objective_name,
        "rig": spec["rig"],
        "zoom": zoom,
        "um_per_px": value,
        "fov_um": value * calibration["frame_px"],
        "status": calibration["status"],
        "basis": calibration["basis"],
        "reference_zoom": reference_zoom,
        "um_per_px_at_reference_zoom": calibration["um_per_px"],
        "implied_objective_resolution": calibration["implied_objective_resolution"],
        "source": CONFIG.name,
    }
    for optional in ("uncertainty_fraction", "not_verified"):
        if optional in calibration:
            status[optional] = calibration[optional]
    return value, status


def axial_fwhm_um(objective_name: str) -> float:
    """Two-photon axial FWHM for an objective, from its recorded NA."""
    return objective(objective_name)["axial_fwhm_um"]


def main() -> int:
    data = load()
    for name, spec in data["rigs"].items():
        mirror = spec["raw_tiff_mirror"]
        print(f"{name}  —  raw TIFF mirrored on {mirror['flipped_axis']} "
              f"(numpy axis {mirror['numpy_axis_zyx']} of Z-Y-X), "
              f"{spec['frame_width_px']} px")
        for objective_name in spec["objectives"]:
            obj = data["objectives"][objective_name]
            zoom = spec["reference_zoom"]
            value, status = pixel_size_um(objective_name, zoom)
            print(
                f"    {objective_name:18s} NA {obj['numerical_aperture']:<5}"
                f" axial {obj['axial_fwhm_um']:5.1f} um"
                f"   {value:5.2f} um/px @ zoom {zoom:<4}"
                f" field {status['fov_um']:6.1f} um"
                f"   [{status['status']}]"
            )
        print()
    recorded = data["recorded_objective_resolution"]
    print(f"SI.objectiveResolution is correct only for "
          f"{', '.join(recorded['correct_for'])} — never read it otherwise.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
