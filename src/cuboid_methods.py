#!/usr/bin/env python3
"""Cuboid rendering methods A, B and C, and their parameter blocks.

A -- oblique MIP: global percentile, gamma, maximum along the view ray.
     Brightness is real signal; there is no occlusion, so no depth ordering,
     and the maximum along a ray is almost always a superficial voxel.
B -- alpha composite (historical): global 25-99.99 percentile, asinh, a hard
     signal threshold and a fixed per-plane opacity. Kept as the reference for
     archived figures; superseded by C.
C -- depth-compensated alpha: per-plane depth gain instead of a global
     percentile floor, opacity set from a target total optical depth over the
     stack's own Z span, a soft floor instead of the hard threshold, and one
     robust stretch of the finished composite inside the cuboid support.
     Brightness no longer encodes depth and is not photometric; read it as
     "what is resolvable at each depth", and expect it to render noise as
     signal where no signal survives.

This is a library: the renderers import from it and it has no entry point of
its own. The per-rig mirror and the XY calibration are NOT here -- they live in
src/rig_geometry.json, read through src/rig_geometry.py. An earlier
version carried its own RIG_PIXEL_SIZE_FACTOR holding the 16/10 prediction
(1.165 um/px at zoom 2.5); the measured value is 1.13 and that helper was
removed on 2026-09-12 so there is only one calibration path.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import tifffile
from scipy import ndimage

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

matplotlib.rcParams["font.family"] = "Arial"

REPO = Path(__file__).resolve().parents[1]
# These primitives were imported from a standalone reproduction copy until
# 2026-09-11. That copy is byte-identical to the legacy originals for every
# function used here, so the import now points at the originals and the extra
# copy is out of the execution path entirely.

from frozen_pipeline.bench2p_zstack import (  # noqa: E402
    make_projections,
)
from frozen_pipeline.bench2p_zstack_sideview import (  # noqa: E402
    _crop_and_pad_cuboid_render,
    alpha_composite_volume,
    cuboid_edge_mask,
    make_cuboid_oblique_render,
    normalize_volume_for_display,
)

HISTORICAL_MIP = {
    "low_percentile": 1.0,
    "high_percentile": 99.8,
    "gamma": 0.75,
    "azimuth_deg": -20.0,
    "elevation_deg": 28.0,
}
HISTORICAL_DISPLAY = {
    "low_percentile": 25.0,
    "high_percentile": 99.99,
    "asinh_strength": 2.5,
}
HISTORICAL_CUBOID = {
    "azimuth_deg": -35.0,
    "elevation_deg": 32.0,
    "max_dimension_px": 360,
    "signal_threshold": 0.15,
    "opacity": 0.22,
    "edge_thickness_px": 2,
    "edge_dilation_px": 1,
    "padding_fraction": 0.12,
}

# Method C. opacity_per_um reproduces the historical per-plane 0.22 at the
# 2026-09-08 render's resolved isotropic spacing (0.22 / 1.0358 um).
IMPROVED_DISPLAY = {
    "background_percentile": 50.0,
    "signal_percentile": 99.5,
    "max_gain_ratio": 8.0,
    "smooth_planes": 9,
    "asinh_strength": 2.5,
}
IMPROVED_CUBOID = {
    "azimuth_deg": -35.0,
    "elevation_deg": 32.0,
    "max_dimension_px": 360,
    "signal_threshold": 0.02,
    # Opacity is set from a target total optical depth over the stack's own Z
    # span, not per rendered plane. tau_total is what actually decides whether
    # the far half of the cuboid is visible: transmittance falls as exp(-tau),
    # so the historical per-plane 0.22 (tau_total ~42 for the 2026-09-08 stack)
    # leaves nothing past the first few tens of micrometres. A sweep over
    # tau_total = 1, 2, 4, 8, 20, 42 put the usable range at 4-8; below that the
    # composite degenerates towards a mean projection and out-of-focus haze
    # washes the depth cue out. Deriving it from the Z span keeps stacks of
    # different depth comparable.
    "target_optical_depth": 6.0,
    "edge_thickness_px": 2,
    "edge_dilation_px": 1,
    "padding_fraction": 0.12,
    "composite_stretch_percentiles": [1.0, 99.5],
}

EDGE_RGB = (0.20, 0.78, 0.88)

# Raw TIFFs are saved mirrored, on a different axis per rig (see AGENTS.md).
# Applied to the Z-Y-X volume before any rendering. Because the two rigs mirror
# on different axes, skipping this makes a cross-rig comparison show structural
# differences that are pure artifact.
def depth_compensated_normalize(
    volume: np.ndarray,
    *,
    background_percentile: float,
    signal_percentile: float,
    max_gain_ratio: float,
    smooth_planes: int,
    asinh_strength: float,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Normalize each Z plane against its own background and contrast.

    A single global percentile floor is what makes deep planes disappear: the
    floor is set by the bright superficial planes, and every deep voxel that
    falls below it is clipped to zero before compositing ever runs. Excitation
    and emission both attenuate with depth, so a deep cell can be a strong
    local feature and still sit under a globally chosen floor.

    Here each plane z gets its own background b(z) (a robust percentile of that
    plane, i.e. the tissue between cells) and contrast c(z) = s(z) - b(z). Both
    are smoothed along z with a running median so the gain varies as the
    physical attenuation does, not plane to plane with whatever happened to be
    in focus. The gain 1/c(z) is capped at `max_gain_ratio` times the gain of
    the highest-contrast plane, which is what stops the method from stretching
    pure shot noise to full scale at depths where no signal survives.

    This is deliberately *less* conservative than a global floor: it will show
    dim deep structure that a global floor removes, and it will also show deep
    noise. It equalizes contrast, so absolute brightness no longer encodes
    depth. Read it as "what is resolvable at each depth", not as a photometric
    measurement. The per-plane b(z), c(z) and applied gain are returned so the
    correction can be plotted alongside the render.
    """
    if not 0 <= background_percentile < signal_percentile <= 100:
        raise ValueError("Require 0 <= background < signal <= 100")
    if max_gain_ratio < 1:
        raise ValueError("max_gain_ratio must be at least 1")
    if smooth_planes < 1:
        raise ValueError("smooth_planes must be at least 1")

    volume = np.asarray(volume, dtype=np.float32)
    n_planes = volume.shape[0]
    flat = volume.reshape(n_planes, -1)
    background = np.percentile(flat, background_percentile, axis=1)
    signal = np.percentile(flat, signal_percentile, axis=1)

    size = min(int(smooth_planes), n_planes)
    if size > 1:
        background = ndimage.median_filter(background, size=size, mode="nearest")
        signal = ndimage.median_filter(signal, size=size, mode="nearest")
    contrast = signal - background

    positive = contrast[contrast > 0]
    if not positive.size:
        raise ValueError("No plane has positive contrast")
    reference = float(np.max(positive))
    floor = reference / float(max_gain_ratio)
    capped = np.maximum(contrast, floor)

    normalized = (volume - background[:, None, None]) / capped[:, None, None]
    normalized = np.clip(np.nan_to_num(normalized, nan=0.0), 0.0, 1.0)
    if asinh_strength > 0:
        normalized = np.arcsinh(asinh_strength * normalized) / np.arcsinh(
            asinh_strength
        )

    return normalized.astype(np.float32), {
        "method": "per_plane_depth_gain_with_capped_amplification",
        "background_percentile": background_percentile,
        "signal_percentile": signal_percentile,
        "max_gain_ratio": max_gain_ratio,
        "smooth_planes": size,
        "asinh_strength": asinh_strength,
        "reference_contrast": reference,
        "gain_floor_contrast": float(floor),
        "planes_at_gain_cap": int(np.sum(contrast < floor)),
        "plane_background": background.tolist(),
        "plane_contrast_raw": (signal - background).tolist(),
        "plane_contrast_capped": capped.tolist(),
        "plane_gain": (reference / capped).tolist(),
    }


def make_improved_cuboid_render(
    display_volume: np.ndarray,
    spacing_um: Sequence[float],
    config: dict[str, Any],
) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Historical cuboid geometry with physical opacity and a final stretch.

    Identical resampling, yaw/elevation, support and wireframe handling as
    `make_cuboid_oblique_render`. Two changes:

    * opacity is derived from a target total optical depth over the stack's own
      physical Z span and converted to a per-plane alpha using the render's
      resolved isotropic spacing. A fixed per-plane opacity makes the accumulated
      occlusion depend on how many planes happen to be in the stack and how
      finely it is resampled, so a 1.5 um 100-plane stack and a 2 um 50-plane
      stack occlude differently for no physical reason. Transmittance falls as
      exp(-tau), so tau_total is the parameter that decides whether the far half
      of the cuboid survives at all.
    * the finished composite is stretched once between robust percentiles
      computed inside the cuboid support only, so background padding cannot
      set the display range.
    """
    if display_volume.ndim != 3 or len(spacing_um) != 3:
        raise ValueError("Expected a Z-Y-X volume and three physical spacings")
    physical_spans_um = np.asarray(display_volume.shape, dtype=float) * np.asarray(
        spacing_um, dtype=float
    )
    max_dimension_px = int(config["max_dimension_px"])
    target_spacing_um = max(
        float(np.min(spacing_um)), float(np.max(physical_spans_um) / max_dimension_px)
    )
    output_shape = np.maximum(
        2, np.rint(physical_spans_um / target_spacing_um).astype(int)
    )
    zoom = output_shape / np.asarray(display_volume.shape, dtype=float)
    isotropic = ndimage.zoom(
        display_volume,
        zoom=tuple(float(value) for value in zoom),
        order=1,
        mode="constant",
        cval=0.0,
        prefilter=False,
    ).astype(np.float32, copy=False)
    support = np.ones(isotropic.shape, dtype=np.uint8)
    edges = cuboid_edge_mask(
        isotropic.shape, thickness_px=int(config["edge_thickness_px"])
    ).astype(np.uint8)

    kwargs = {"reshape": True, "mode": "constant", "prefilter": False}
    yaw = float(config["azimuth_deg"])
    elevation = float(config["elevation_deg"])
    yawed = ndimage.rotate(isotropic, yaw, axes=(1, 2), order=1, cval=0.0, **kwargs)
    del isotropic
    yawed_support = ndimage.rotate(support, yaw, axes=(1, 2), order=0, cval=0, **kwargs)
    yawed_edges = ndimage.rotate(edges, yaw, axes=(1, 2), order=0, cval=0, **kwargs)
    tilted = ndimage.rotate(
        yawed, elevation, axes=(0, 1), order=1, cval=0.0, **kwargs
    )
    del yawed
    tilted_support = ndimage.rotate(
        yawed_support, elevation, axes=(0, 1), order=0, cval=0, **kwargs
    )
    tilted_edges = ndimage.rotate(
        yawed_edges, elevation, axes=(0, 1), order=0, cval=0, **kwargs
    )

    z_span_um = float(physical_spans_um[0])
    opacity_per_um = float(config["target_optical_depth"]) / z_span_um
    opacity_per_plane = opacity_per_um * target_spacing_um
    rendered = alpha_composite_volume(
        tilted,
        axis=0,
        threshold=float(config["signal_threshold"]),
        opacity=opacity_per_plane,
    )
    projected_support = tilted_support.max(axis=0) > 0
    projected_edges = ndimage.binary_dilation(
        tilted_edges.max(axis=0) > 0, iterations=int(config["edge_dilation_px"])
    )

    inside = rendered[projected_support]
    low_pct, high_pct = config["composite_stretch_percentiles"]
    low, high = np.percentile(inside, [low_pct, high_pct])
    if high > low:
        rendered = np.clip((rendered - low) / (high - low), 0.0, 1.0)
    stretch = {"applied": bool(high > low), "low": float(low), "high": float(high)}

    rendered, projected_support, projected_edges, padding_px = (
        _crop_and_pad_cuboid_render(
            rendered,
            projected_support,
            projected_edges,
            padding_fraction=float(config["padding_fraction"]),
        )
    )
    metadata = {
        "render_method": "front_to_back_alpha_composite_physical_opacity",
        "physical_spans_zyx_um": physical_spans_um.tolist(),
        "source_shape_zyx": list(display_volume.shape),
        "render_shape_before_rotation_zyx": output_shape.tolist(),
        "target_isotropic_spacing_um": target_spacing_um,
        "azimuth_deg": yaw,
        "elevation_deg": elevation,
        "target_optical_depth": float(config["target_optical_depth"]),
        "z_span_um": z_span_um,
        "opacity_per_um": opacity_per_um,
        "opacity_per_rendered_plane": opacity_per_plane,
        "signal_threshold": float(config["signal_threshold"]),
        "composite_stretch": stretch,
        "padding_px": padding_px,
    }
    return {
        "render": rendered,
        "support": projected_support,
        "edges": projected_edges,
    }, metadata


def to_rgba(layers: dict[str, np.ndarray]) -> np.ndarray:
    render = layers["render"]
    rgba = matplotlib.colormaps["gray"](np.nan_to_num(render, nan=0.0))
    rgba[..., 3] = np.isfinite(render).astype(float)
    rgba[layers["edges"], :3] = EDGE_RGB
    rgba[layers["edges"], 3] = 1.0
    return rgba


def mip_rgba(oblique: np.ndarray) -> np.ndarray:
    cmap = matplotlib.colormaps["gray"].copy()
    cmap.set_bad((1, 1, 1, 0))
    return cmap(np.ma.masked_invalid(oblique))


def pre_asinh_threshold_normalize(volume, *, post_asinh_threshold=0.02, **display):
    """Method D: match C's input cutoff, remap before asinh and interpolation.

    This changes the transfer curve and its position relative to interpolation;
    it is not a segmentation or a selective neuropil-removal method.
    """
    if not 0 <= post_asinh_threshold < 1:
        raise ValueError("threshold must be in [0, 1)")
    strength = float(display["asinh_strength"])
    cutoff = (np.sinh(post_asinh_threshold * np.arcsinh(strength)) / strength
              if strength > 0 else post_asinh_threshold)
    linear, meta = depth_compensated_normalize(volume, **{**display, "asinh_strength": 0.0})
    shifted = np.clip((linear - cutoff) / (1.0 - cutoff), 0, 1)
    result = (np.arcsinh(strength * shifted) / np.arcsinh(strength)
              if strength > 0 else shifted)
    return result.astype(np.float32), {
        **meta, "method": "D_pre_asinh_threshold", "asinh_strength": strength,
        "matched_C_post_asinh_threshold": post_asinh_threshold,
        "pre_asinh_threshold": float(cutoff),
        "stage": "after linear normalization, before asinh and spatial resampling",
        "interpretation": "display only; no biological structure classification",
    }
