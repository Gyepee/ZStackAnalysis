#!/usr/bin/env python3
"""Render cuboid views of the volumes in an explicitly supplied run.

Two methods, kept as a complementary pair (see rules_zstack.md, "Method pair"):

* **A — oblique MIP.** Brightness is real signal; no occlusion, so no depth
  ordering, and the maximum along each ray is almost always a superficial voxel.
* **C — depth-compensated alpha.** Per-plane depth gain replaces the global
  percentile floor and opacity is set from a target optical depth over the
  stack's own Z span, so deep planes stay visible and stacks stay comparable.
  Brightness no longer encodes depth and is not photometric.

The historical alpha composite (B) is not rendered: it is method A's weakness
(a global percentile floor, which is a depth-dependent cut) plus an uncontrolled
occlusion parameter, and C supersedes it.

**Read these renders with the depth profile beside them.** Method C equalises
contrast per depth and can render noise as though it were signal. The usable
band is calculated separately for each stack and written to provenance.

XY spacing is the measured calibration carried in each volume's provenance, not
SI.objectiveResolution. The mirror is resolved from the acquisition rig.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import tifffile

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "src"))

from rig_geometry import apply_rig_mirror, axial_fwhm_um  # noqa: E402
from stack_baseline import file_identity  # noqa: E402
from scipy import ndimage  # noqa: E402

from cuboid_methods import (  # noqa: E402
    HISTORICAL_CUBOID,
    HISTORICAL_DISPLAY,
    HISTORICAL_MIP,
    IMPROVED_CUBOID,
    IMPROVED_DISPLAY,
    make_cuboid_oblique_render,
    normalize_volume_for_display,
    depth_compensated_normalize,
    make_improved_cuboid_render,
    mip_rgba,
    to_rgba,
)
from frozen_pipeline.bench2p_zstack import make_projections  # noqa: E402
from frozen_pipeline.bench2p_zstack_sideview import (  # noqa: E402
    _crop_and_pad_cuboid_render,
    cuboid_edge_mask,
)

CORR_USABLE = 0.2


def resolve_volume(run_dir: Path, provenance: dict) -> Path:
    """Find the volume next to its provenance, falling back to the recorded path.

    `volume_path` records where the volume was written, which is provenance and
    stays as it is. A run directory is self-contained, so the file is looked up
    beside its own provenance first; that keeps the tools working after a run is
    moved or copied without rewriting any record.
    """
    recorded = Path(provenance["volume_path"])
    local = run_dir / recorded.name
    if local.exists():
        return local
    if recorded.exists():
        return recorded
    raise SystemExit(
        f"volume not found beside {run_dir} nor at the recorded {recorded}"
    )


def provenance_zoom(provenance: dict):
    """Zoom lives under `stage` for this project's runs and under `scanimage`
    for the third-party reference, which has no LabGraph-shaped manifest."""
    for block in ("stage", "scanimage"):
        value = provenance.get(block, {}).get("zoom")
        if value is not None:
            return value
    return provenance.get("zoom")


def record_path(path: Path) -> str:
    """Repo-relative where possible, absolute otherwise."""
    try:
        return str(Path(path).relative_to(REPO))
    except ValueError:
        return str(path)

# Both renderers yaw the volume with ndimage.rotate(angle=azimuth_deg,
# axes=(1, 2)), so the sign of the azimuth is the direction of rotation. The
# historical configs use negative azimuths (MIP -20 deg, cuboid -35 deg);
# flipping the sign turns the cuboid the other way, which is what the operator
# asked for on 2026-09-11. Magnitude and elevation are unchanged, so this is a
# viewpoint change only -- no volume, normalisation or compositing parameter
# differs from the previous render.
AZIMUTH_DEG = +40.0

MIP_CONFIG = {**HISTORICAL_MIP, "azimuth_deg": AZIMUTH_DEG}
# Edge thickness halved from the historical 2 px on both methods (operator,
# 2026-09-11). The dilation stays at 1: scipy's binary_dilation treats
# iterations < 1 as "repeat until nothing changes", which would flood the frame,
# and a 1 px mask projected through two interpolating rotations comes out broken
# without it.
CUBOID_CONFIG = {**IMPROVED_CUBOID, "azimuth_deg": AZIMUTH_DEG,
                 "edge_thickness_px": 1}
# Method B, the historical alpha composite, on the same viewpoint. It is not
# rendered by default -- it is method A's global percentile floor plus an
# occlusion parameter fixed per plane rather than per micrometre, so it hides
# deep structure -- but it is what every archived figure used, so it stays
# available as the historical reference.
HISTORICAL_CUBOID_CONFIG = {**HISTORICAL_CUBOID, "azimuth_deg": AZIMUTH_DEG,
                            "edge_thickness_px": 1}
HISTORICAL_EDGE_RGB = (0.95, 0.55, 0.20)
METHOD_LABELS = {
    "A": "A — oblique MIP",
    "B": "B — alpha composite (historical)",
    "C": "C — depth-compensated",
}

# Method C already draws the 12 cuboid edges, in neon blue. Method A had no
# frame, so the two were hard to read as the same object seen the same way.
# The MIP's edges are produced by pushing a cuboid edge mask through the very
# same make_projections call as the data -- same resampling, same two rotations,
# same support crop -- so the wireframe cannot drift out of register with what
# it frames. Drawn semi-transparent so it never hides a voxel.
MIP_EDGE_RGB = (0.24, 1.0, 0.40)
CUBOID_EDGE_RGB = (0.20, 0.78, 0.88)
MIP_EDGE_BLEND = 0.62
MIP_EDGE_ALPHA = 0.78
MIP_EDGE_THICKNESS_PX = 1
# The projected edge is kept as a continuous weight rather than thresholded to a
# binary mask. A one-voxel line pushed through two order-1 rotations arrives
# partly interpolated away, so any threshold that stays thin also breaks the
# line into dashes. Using the projected value as the blend weight gives an
# anti-aliased line that is thin and unbroken, with no threshold to tune.
# MIP_EDGE_REF is the projected value treated as fully opaque.
MIP_EDGE_REF = 0.45


def project_cuboid_edges(shape, spacing, config):
    """Project the 12 cuboid edges through method A's exact geometry.

    Returns a float weight in [0, 1], not a mask.
    """
    mask = cuboid_edge_mask(shape, thickness_px=MIP_EDGE_THICKNESS_PX)
    # Percentiles 0-100 with gamma 1 make display_volume an identity map on a
    # 0/1 mask, so only the geometry survives into the projection.
    projected, _ = make_projections(
        mask.astype(np.float32),
        pixel_size_xy_um=spacing[2],
        z_step_um=spacing[0],
        low_percentile=0.0,
        high_percentile=100.0,
        gamma=1.0,
        azimuth_deg=config["azimuth_deg"],
        elevation_deg=config["elevation_deg"],
    )
    strength = np.nan_to_num(projected["oblique"], nan=0.0)
    return np.clip(strength / MIP_EDGE_REF, 0.0, 1.0)


def cuboid_edge_weight(metadata, config):
    """Anti-aliased wireframe for method C, through its own reported geometry.

    `make_improved_cuboid_render` rotates its edge mask with order=0, so a
    one-voxel line loses pixels on each of the two rotations and the frame comes
    out dashed. Every parameter needed to redo it is in the metadata the
    renderer returns -- the isotropic shape before rotation, both angles and the
    padding fraction -- so the line is rebuilt here with order=1 and kept as a
    continuous weight. The caller asserts the result matches the render it
    frames, which is what guarantees this stayed in register.
    """
    shape = tuple(int(n) for n in metadata["render_shape_before_rotation_zyx"])
    yaw = float(metadata["azimuth_deg"])
    elevation = float(metadata["elevation_deg"])
    kwargs = {"reshape": True, "mode": "constant", "prefilter": False}

    edges = cuboid_edge_mask(shape, thickness_px=MIP_EDGE_THICKNESS_PX).astype(
        np.float32
    )
    support = np.ones(shape, dtype=np.uint8)
    for angle, axes in ((yaw, (1, 2)), (elevation, (0, 1))):
        edges = ndimage.rotate(edges, angle=angle, axes=axes, order=1, cval=0.0,
                               **kwargs)
        support = ndimage.rotate(support, angle=angle, axes=axes, order=0, cval=0,
                                 **kwargs)

    weight = edges.max(axis=0)
    projected_support = support.max(axis=0) > 0
    weight, _, _, _ = _crop_and_pad_cuboid_render(
        weight,
        projected_support,
        np.zeros_like(projected_support),
        padding_fraction=float(config["padding_fraction"]),
    )
    return np.clip(np.nan_to_num(weight, nan=0.0) / MIP_EDGE_REF, 0.0, 1.0)



def cuboid_rgba(layers):
    """Method C's render without its own binary wireframe painted on."""
    render = layers["render"]
    rgba = matplotlib.colormaps["gray"](np.nan_to_num(render, nan=0.0))
    rgba[..., 3] = np.isfinite(render).astype(float)
    return rgba


def overlay_edges(rgba, weight, colour, blend, alpha):
    """Blend a translucent wireframe over a finished RGBA render."""
    if weight.shape != rgba.shape[:2]:
        raise ValueError(
            f"edge weight {weight.shape} does not match render {rgba.shape[:2]}; "
            "the two projections must share a geometry"
        )
    # The MIP carries a transparent background whose RGB can be non-finite;
    # blending touches every pixel, so those have to be cleaned first or the
    # NaN spreads into the visible image.
    out = np.nan_to_num(np.asarray(rgba, dtype=float), nan=0.0)
    colour = np.asarray(colour, dtype=float).reshape(1, 1, 3)
    w = (weight * blend)[..., None]
    out[..., :3] = np.clip((1.0 - w) * out[..., :3] + w * colour, 0.0, 1.0)
    out[..., 3] = np.clip(np.maximum(out[..., 3], weight * alpha), 0.0, 1.0)
    return out

plt.rcParams["font.family"] = "Arial"


def render_one(run_dir: Path, out_dir: Path, methods: tuple[str, ...]) -> dict:
    provenance = json.loads((run_dir / "provenance.json").read_text())
    source_channel = provenance.get("source_channel")
    if source_channel is None:
        with tifffile.TiffFile(provenance["source_path"]) as source:
            source_channel = source.scanimage_metadata["FrameData"]["SI.hChannels.channelSave"]
    scan_id = provenance["scan_id"]
    spacing = list(provenance["physical_spacing_zyx_um"])

    volume = tifffile.imread(resolve_volume(run_dir, provenance))
    # The mirror is a property of the physical rig, so it comes from the
    # manifest's setup_type. `resolved_setup` is what the legacy ScanImage
    # detector made of the config path, and it is 'unknown' for the mini2p QC
    # config -- not a rig name, and not usable here.
    rig = provenance.get("rig_for_geometry") or provenance["resolved_setup"]
    volume, mirror = apply_rig_mirror(volume, rig)

    rows = list(csv.DictReader((run_dir / "frame_stability_qc.csv").open()))
    corr = np.array([float(r["kept_frame_corr_mean"]) for r in rows])
    z_um = np.asarray(provenance["z_positions_um_relative"], dtype=float)
    usable = corr > CORR_USABLE
    band = (
        [float(z_um[usable].min()), float(z_um[usable].max())] if usable.any() else None
    )

    spans = (np.asarray(volume.shape) * np.asarray(spacing)).tolist()
    print(
        f"[{scan_id}] {volume.shape} spacing {spacing} -> "
        f"{spans[2]:.0f} x {spans[1]:.0f} x {spans[0]:.0f} um  "
        f"usable {usable.sum()}/{len(corr)} planes"
        + (f" (z {band[0]:.0f}..{band[1]:.0f})" if band else ""),
        flush=True,
    )

    images = {}
    method_meta = {}

    if "A" in methods:
        projections, mip_meta = make_projections(
            volume, pixel_size_xy_um=spacing[2], z_step_um=spacing[0], **MIP_CONFIG
        )
        images["A_oblique_mip"] = overlay_edges(
            mip_rgba(projections["oblique"]),
            project_cuboid_edges(volume.shape, spacing, MIP_CONFIG),
            MIP_EDGE_RGB, MIP_EDGE_BLEND, MIP_EDGE_ALPHA,
        )
        method_meta["A_oblique_mip"] = mip_meta

    if "B" in methods:
        display, b_display_meta = normalize_volume_for_display(
            volume, **HISTORICAL_DISPLAY
        )
        layers_b, b_meta = make_cuboid_oblique_render(
            display, spacing, HISTORICAL_CUBOID_CONFIG
        )
        del display
        images["B_alpha_composite"] = overlay_edges(
            cuboid_rgba(layers_b),
            cuboid_edge_weight(b_meta, HISTORICAL_CUBOID_CONFIG),
            HISTORICAL_EDGE_RGB, MIP_EDGE_BLEND, MIP_EDGE_ALPHA,
        )
        method_meta["B_alpha_display"] = b_display_meta
        method_meta["B_alpha_cuboid"] = b_meta

    if "C" in methods:
        display, display_meta = depth_compensated_normalize(volume, **IMPROVED_DISPLAY)
        layers, cuboid_meta = make_improved_cuboid_render(
            display, spacing, CUBOID_CONFIG
        )
        del display
        images["C_depth_compensated"] = overlay_edges(
            cuboid_rgba(layers),
            cuboid_edge_weight(cuboid_meta, CUBOID_CONFIG),
            CUBOID_EDGE_RGB, MIP_EDGE_BLEND, MIP_EDGE_ALPHA,
        )
        method_meta["C_depth_display"] = display_meta
        method_meta["C_depth_cuboid"] = cuboid_meta
    out_dir.mkdir(parents=True, exist_ok=True)
    written = {}
    for name, rgba in images.items():
        path = out_dir / f"{provenance['date']}_{scan_id}__{name}.png"
        plt.imsave(path, rgba)
        written[name] = record_path(path)

    return {
        "scan_id": scan_id,
        "session_id": provenance["session_id"],
        "source_path": provenance["source_path"],
        "source_file_identity": provenance["source_file_identity"],
        "volume_provenance_identity": file_identity(run_dir / "provenance.json"),
        "volume_file_identity": file_identity(resolve_volume(run_dir, provenance)),
        "volume_pipeline": provenance["pipeline"],
        "source_channel": source_channel,
        "acquisition_parameters": {
            "frames_per_slice": provenance["frames_per_slice"],
            "n_slices": provenance["n_slices"],
            "z_step_um": spacing[0],
            "frame_rate_hz": provenance["frame_rate_hz"],
        },
        "objective": provenance["objective"],
        "zoom": provenance_zoom(provenance),
        # A third-party session can have no recorded objective, so no NA and no
        # axial FWHM. That is stated rather than filled in with a guess.
        "axial_fwhm_um": (
            axial_fwhm_um(provenance["objective"]) if provenance.get("objective")
            else None
        ),
        "animal_id": provenance["animal_id"],
        "date": provenance["date"],
        "setup_type": provenance["resolved_setup"],
        "rig": rig,
        "volume_path": provenance["volume_path"],
        "volume_shape_zyx": list(volume.shape),
        "physical_spacing_zyx_um": spacing,
        "physical_spans_zyx_um": spans,
        "xy_calibration": provenance["xy_calibration"],
        "rig_mirror": mirror,
        "z_range_um_relative": [float(z_um[0]), float(z_um[-1])],
        "n_planes": int(corr.size),
        "usable_planes": int(usable.sum()),
        "usable_band_um": band,
        "frame_corr_threshold": CORR_USABLE,
        "figures": written,
        "methods": method_meta,
        "_images": images,
        "_plane_mean": volume.reshape(volume.shape[0], -1).mean(axis=1),
        "_z": z_um,
        "_corr": corr,
    }


def draw_grid(results: list[dict], output: Path) -> None:
    """One row per method, one column per stack, all on a shared micrometre scale."""
    widest = max(r["physical_spans_zyx_um"][2] for r in results)
    tallest = max(r["physical_spans_zyx_um"][0] for r in results)

    n_methods = len(results[0]["_images"])
    fig, axes = plt.subplots(
        # A one-column figure would be too narrow for the suptitle to fit.
        n_methods + 1, len(results),
        figsize=(max(11.0, 3.4 * len(results)), 4.4 * n_methods + 2.2),
        gridspec_kw={"height_ratios": [1.0] * n_methods + [0.62]},
        squeeze=False,  # a single stack must still index as axes[row, column]
    )
    for column, result in enumerate(results):
        span_x = result["physical_spans_zyx_um"][2]
        span_z = result["physical_spans_zyx_um"][0]
        panels = list(results[0]["_images"])
        for row, method in enumerate(panels):
            ax = axes[row, column]
            image = result["_images"][method]
            height, width = image.shape[:2]
            # Draw at a shared micrometre scale so the zoom-1 stack reads wider.
            ax.imshow(image, extent=[0, span_x, span_z, 0], aspect="auto")
            ax.set_xlim(-0.02 * widest, widest * 1.02)
            ax.set_ylim(tallest * 1.02, -0.02 * tallest)
            ax.set_xticks([])
            ax.set_yticks([])
            for spine in ax.spines.values():
                spine.set_visible(False)
            if column == 0:
                ax.set_ylabel(METHOD_LABELS[method[0]], fontsize=10)
            if row == 0:
                band = result["usable_band_um"]
                ax.set_title(
                    f"{result['scan_id'][-6:]}  zoom {result['zoom']}\n"
                    f"{span_x:.0f} × {result['physical_spans_zyx_um'][1]:.0f} × "
                    f"{span_z:.0f} µm\n"
                    f"{result['acquisition_parameters']['frames_per_slice']} frames/plane; "
                    f"{result['acquisition_parameters']['z_step_um']:g} µm step\n"
                    + (f"usable {result['usable_planes']}/{result['n_planes']} "
                       f"(z {band[0]:.0f}–{band[1]:.0f})" if band
                       else f"usable {result['usable_planes']}/{result['n_planes']}"),
                    fontsize=8.5,
                )
        ax = axes[n_methods, column]
        ax.plot(result["_z"], result["_corr"], color="#c00000", lw=1.2)
        ax.axhline(CORR_USABLE, color="#c00000", ls=":", lw=0.9)
        ax.set_ylim(0, 0.75)
        ax.set_xlabel("z (µm)", fontsize=8)
        ax.tick_params(labelsize=7)
        if column == 0:
            ax.set_ylabel("frame–median corr", fontsize=9)
        ax.grid(alpha=0.25, lw=0.4)

    bar = axes[0, 0]
    bar.plot([widest * 0.62, widest * 0.62 + 200], [tallest * 0.94] * 2,
             color="#ffd700", lw=3.5, solid_capstyle="butt")
    bar.text(widest * 0.62 + 100, tallest * 0.88, "200 µm", color="#ffd700",
             fontsize=8, ha="center")

    first = results[0]
    objectives = sorted({r["objective"] or "objective unrecorded" for r in results})
    pixels = sorted({round(r["physical_spacing_zyx_um"][1], 2) for r in results})
    fig.suptitle(
        f"{first['animal_id']}  {first['date']}  {first['rig']}  "
        f"{', '.join(objectives)}"
        + (f" (axial FWHM {', '.join(f'{r:.1f}' for r in sorted(fwhms))} µm)"
           if (fwhms := {x['axial_fwhm_um'] for x in results} - {None}) else "")
        + "  —  "
        f"{', '.join(f'{p:.2f}' for p in pixels)} µm/px, panels on one micrometre "
        "scale.\n"
        "Bottom row: mean frame–median correlation; 0.2 is the descriptive QC threshold.\n"
        "Method C can render noise as signal where frame reproducibility is low.",
        fontsize=10.5,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.945))
    fig.savefig(output, dpi=140)


from output_rules import check_output  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--volume-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--methods", default="AC",
        help="which renders to produce, any of A (oblique MIP), B (historical "
             "alpha composite) and C (depth-compensated); default AC",
    )
    args = parser.parse_args()
    args.output = check_output(args.output, __file__)
    methods = tuple(c for c in args.methods.upper() if c in METHOD_LABELS)
    if not methods:
        raise SystemExit(f"no known method in {args.methods!r}; pick from A, B, C")
    args.volume_root = args.volume_root.resolve()
    args.output = args.output.resolve()
    if args.output.exists() and any(args.output.iterdir()):
        raise SystemExit(f"output is not empty; preserve it and choose a new label: {args.output}")

    run_dirs = sorted(d for d in args.volume_root.iterdir()
                      if d.is_dir() and (d / "provenance.json").is_file())
    if not run_dirs:
        raise SystemExit(f"no volume runs found in {args.volume_root}")
    results = [render_one(d, args.output, methods) for d in run_dirs]

    grid = args.output / "cuboid_grid_common_scale.png"
    draw_grid(results, grid)
    print(f"\n  grid -> {record_path(grid)}")

    for result in results:
        for key in ("_images", "_plane_mean", "_z", "_corr"):
            result.pop(key)
    provenance = {
        "schema_version": "zstack_analysis.dev.zstack_cuboids.v1",
        "pipeline": "render_cuboids_" + "".join(methods) + "_v1",
        "analysis_state": "exploratory",
        "code_records": [
            {**file_identity(HERE / name), "source_text": (HERE / name).read_text()}
            for name in ("render_cuboids.py", "cuboid_methods.py", "rig_geometry.py",
                         "rig_geometry.json", "stack_baseline.py",
                         "frozen_pipeline/bench2p_zstack.py",
                         "frozen_pipeline/bench2p_zstack_sideview.py")
        ],
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "animal_id": sorted({r["animal_id"] for r in results}),
        "date": sorted({r["date"] for r in results}),
        "setup_type": sorted({r["setup_type"] for r in results}),
        "methods_rendered": [METHOD_LABELS[c] for c in methods],
        "frame_corr_threshold": CORR_USABLE,
        "config": {
            k: v for k, v in {
                "A_oblique_mip": MIP_CONFIG if "A" in methods else None,
                "B_display": HISTORICAL_DISPLAY if "B" in methods else None,
                "B_cuboid": HISTORICAL_CUBOID_CONFIG if "B" in methods else None,
                "C_display": IMPROVED_DISPLAY if "C" in methods else None,
                "C_cuboid": CUBOID_CONFIG if "C" in methods else None,
            }.items() if v is not None
        },
        "azimuth_note": (
            f"Both methods are yawed to {AZIMUTH_DEG:+.0f} deg at the operator's "
            f"request (2026-09-11), against the historical "
            f"{HISTORICAL_MIP['azimuth_deg']:+.0f} deg for the MIP and "
            f"{IMPROVED_CUBOID['azimuth_deg']:+.0f} deg for the cuboid. The sign is "
            "the direction of rotation, so this both reverses the turn and puts the "
            "two methods on one viewpoint. Elevation, normalisation and compositing "
            "are unchanged: the renders differ from the earlier ones by viewpoint "
            "alone."
        ),
        "wireframes": {
            "A_colour_rgb": list(MIP_EDGE_RGB),
            "C_colour_rgb": list(CUBOID_EDGE_RGB),
            "blend": MIP_EDGE_BLEND,
            "alpha": MIP_EDGE_ALPHA,
            "thickness_px": MIP_EDGE_THICKNESS_PX,
            "opaque_reference_value": MIP_EDGE_REF,
            "antialiasing": "the projected edge value is used directly as the blend "
            "weight, so the line is anti-aliased and unbroken rather than "
            "thresholded to a mask",
            "method": "cuboid_edge_mask pushed through the same make_projections "
            "call as the data, so the frame shares the render's geometry exactly",
        },
        "reading_caveat": "Method C equalises contrast per depth and can render "
        "noise as though it were signal. Read each render with its measured "
        "correlation profile and stack-specific usable band; the band endpoints "
        "do not imply that every intervening plane is usable.",
        "grid": record_path(grid),
        "stacks": results,
    }
    out = args.output / "provenance.json"
    out.write_text(json.dumps(provenance, indent=2) + "\n")
    print(f"  provenance -> {record_path(out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
