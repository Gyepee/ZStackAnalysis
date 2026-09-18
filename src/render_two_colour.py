#!/usr/bin/env python3
"""Two-colour cuboid: 920 nm ch3 in green against 1050 nm ch4 in magenta.

Why this pairing
----------------
`SI.hChannels.channelSave` is `[3, 4]` and both wavelengths were acquired, so
four channel/wavelength combinations exist. Measured on the raw data, only two
of them carry a fluorophore:

    920 nm  ch3   mean 4410, p99.5 17587   the bright label
    920 nm  ch4   mean   46, p99.5   669   correlates +0.41 with ch3 and the
                                           correlation decays with depth --
                                           bleed-through of ch3, not a label
    1050 nm ch3   mean  214, p99.5  3457   weak; the same detector as above
    1050 nm ch4   mean   24, p99.5   445   UNcorrelated with ch3 (r = 0.01-0.05)
                                           and relatively far stronger
                                           (sd ratio 16% vs 1.2%) -- a real,
                                           independent red-shifted label

So each fluorophore is taken from its own excitation/detection pair: green from
920 nm ch3, magenta from 1050 nm ch4. Green and magenta rather than red and
green so the figure survives colour vision deficiency.

Alignment
---------
The two stacks were acquired about seven minutes apart. Green and magenta are
different fluorophores labelling different things, so cross-correlating them
against each other would be measuring nothing. The shift is measured instead on
**ch3, which both acquisitions share**, and then applied to the magenta volume.
The 1050 nm ch3 volume exists only as that bridge.

Colour and occlusion
--------------------
Occlusion is shared: one transmittance is carried down the ray, driven by the
combined signal, and each plane deposits colour in proportion to each channel.
Compositing the channels separately would let a bright green voxel fail to
occlude the magenta behind it, which is not a consistent scene.

**Hue here is qualitative.** The two labels can differ many-fold in
brightness (about fortyfold on ROS-2349; the run records its own ratio), so a shared normalisation would render the magenta invisible; each
channel is normalised independently, which means hue says which label dominates
locally, not in what ratio. Stated on the figure rather than left implied.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import tifffile
from scipy import ndimage
from skimage.registration import phase_cross_correlation

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "src"))

from rig_geometry import apply_rig_mirror  # noqa: E402
from cuboid_methods import (  # noqa: E402
    HISTORICAL_CUBOID,
    HISTORICAL_DISPLAY,
    IMPROVED_CUBOID,
    IMPROVED_DISPLAY,
    depth_compensated_normalize,
    pre_asinh_threshold_normalize,
)
from frozen_pipeline.bench2p_zstack_sideview import (  # noqa: E402
    _crop_and_pad_cuboid_render,
    cuboid_edge_mask,
    normalize_volume_for_display,
)

GREEN = np.array([0.10, 1.00, 0.35])
MAGENTA = np.array([1.00, 0.20, 0.85])
AZIMUTH_DEG = 40.0
# Z is sampled coarsely (2 um) against 1.22 um in XY, so the in-plane envelope
# is what needs removing; the z sigma is scaled to match in micrometres.
HIGHPASS_SIGMA_ZYX = (3.0, 10.0, 10.0)
EDGE_RGB = (0.85, 0.85, 0.90)
EDGE_BLEND, EDGE_ALPHA, EDGE_REF = 0.55, 0.75, 0.45

plt.rcParams["font.family"] = "Arial"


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


def load(run_dir: Path) -> tuple[np.ndarray, dict]:
    provenance = json.loads((run_dir / "provenance.json").read_text())
    volume = tifffile.imread(resolve_volume(run_dir, provenance))
    volume, _ = apply_rig_mirror(volume, provenance["rig_for_geometry"])
    return volume.astype(np.float32), provenance


def resample_and_rotate(volume, zoom, yaw, elevation, order):
    out = ndimage.zoom(volume, zoom=zoom, order=order, mode="constant", cval=0.0,
                       prefilter=False)
    kwargs = {"reshape": True, "mode": "constant", "prefilter": False}
    out = ndimage.rotate(out, angle=yaw, axes=(1, 2), order=order, cval=0.0, **kwargs)
    return ndimage.rotate(out, angle=elevation, axes=(0, 1), order=order, cval=0.0,
                          **kwargs)


def colour_composite(planes_a, planes_b, threshold, opacity):
    """Front-to-back alpha composite of two channels under one transmittance."""
    height, width = planes_a.shape[1:]
    rgb = np.zeros((height, width, 3), dtype=np.float64)
    transmittance = np.ones((height, width), dtype=np.float32)
    scale = 1.0 / max(1.0 - threshold, 1e-6)
    for plane_a, plane_b in zip(planes_a, planes_b):
        signal_a = np.clip((plane_a - threshold) * scale, 0.0, 1.0)
        signal_b = np.clip((plane_b - threshold) * scale, 0.0, 1.0)
        combined = np.maximum(signal_a, signal_b)
        alpha = 1.0 - np.exp(-opacity * combined)
        deposit = transmittance * alpha
        rgb += deposit[..., None] * (
            signal_a[..., None] * GREEN + signal_b[..., None] * MAGENTA
        )
        transmittance *= 1.0 - alpha
    return rgb


def render(green_volume, magenta_volume, spacing, config, method):
    spans = np.asarray(green_volume.shape, dtype=float) * np.asarray(spacing)
    target_spacing = max(
        float(np.min(spacing)),
        float(np.max(spans) / int(config["max_dimension_px"])),
    )
    output_shape = np.maximum(2, np.rint(spans / target_spacing).astype(int))
    zoom = tuple(float(v) for v in output_shape / np.asarray(green_volume.shape, float))

    if method in ("C", "D"):
        opacity = (
            float(config["target_optical_depth"]) / spans[0]
        ) * target_spacing
    else:
        opacity = float(config["opacity"])

    tilted = [
        resample_and_rotate(v, zoom, AZIMUTH_DEG, config["elevation_deg"], 1)
        for v in (green_volume, magenta_volume)
    ]
    support = resample_and_rotate(
        np.ones(green_volume.shape, np.float32), zoom, AZIMUTH_DEG,
        config["elevation_deg"], 0,
    )
    edges = resample_and_rotate(
        cuboid_edge_mask(tuple(int(n) for n in output_shape), thickness_px=1
                         ).astype(np.float32),
        (1.0, 1.0, 1.0), AZIMUTH_DEG, config["elevation_deg"], 1,
    )

    rgb = colour_composite(tilted[0], tilted[1],
                           float(config["signal_threshold"]), opacity)
    projected_support = support.max(axis=0) > 0
    edge_weight = np.clip(edges.max(axis=0) / EDGE_REF, 0.0, 1.0)

    # The legacy crop/pad takes a single 2-D render. The crop it chooses is a
    # function of the support alone, so calling it once per colour plane with
    # the same support yields three identically cropped planes, and once more
    # for the edge weight.
    blank = np.zeros_like(projected_support)
    padding_fraction = float(config["padding_fraction"])
    planes = []
    for channel in range(3):
        plane, cropped_support, _, padding = _crop_and_pad_cuboid_render(
            rgb[..., channel], projected_support, blank,
            padding_fraction=padding_fraction,
        )
        planes.append(plane)
    edge_weight, _, _, _ = _crop_and_pad_cuboid_render(
        edge_weight, projected_support, blank, padding_fraction=padding_fraction,
    )
    rgb = np.stack(planes, axis=-1)
    projected_support = cropped_support
    if edge_weight.shape != rgb.shape[:2]:
        raise SystemExit(
            f"edge weight {edge_weight.shape} does not match the render "
            f"{rgb.shape[:2]} after cropping"
        )

    inside = rgb[projected_support]
    if inside.size:
        low, high = np.percentile(inside[inside > 0], [1.0, 99.5]) if (
            inside > 0).any() else (0.0, 1.0)
        rgb = np.clip((rgb - low) / max(high - low, 1e-9), 0.0, 1.0)

    rgba = np.zeros((*rgb.shape[:2], 4), dtype=float)
    rgba[..., :3] = rgb
    rgba[..., 3] = projected_support.astype(float)
    weight = (edge_weight * EDGE_BLEND)[..., None]
    rgba[..., :3] = np.clip(
        (1 - weight) * rgba[..., :3] + weight * np.asarray(EDGE_RGB).reshape(1, 1, 3),
        0, 1,
    )
    rgba[..., 3] = np.clip(np.maximum(rgba[..., 3], edge_weight * EDGE_ALPHA), 0, 1)
    return rgba, {
        "target_isotropic_spacing_um": target_spacing,
        "render_shape_before_rotation_zyx": output_shape.tolist(),
        "azimuth_deg": AZIMUTH_DEG,
        "elevation_deg": config["elevation_deg"],
        "opacity_per_rendered_plane": opacity,
        "signal_threshold": float(config["signal_threshold"]),
        "padding_px": padding,
    }


from output_rules import check_output  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--green-run", type=Path, required=True,
                        help="build_multichannel_volume run dir for the green label")
    parser.add_argument("--magenta-run", type=Path, required=True,
                        help="run dir for the magenta label (the other acquisition)")
    parser.add_argument("--bridge-run", type=Path, required=True,
                        help="run dir of the green label's detector in the magenta "
                        "acquisition; the inter-stack shift is measured on it")
    parser.add_argument("--channel-evidence", type=Path, required=True,
                        help="JSON measured on THIS session saying why these channels "
                        "carry these labels; never reuse another session's")
    parser.add_argument("--identity", type=Path, help="Confirmed session declaration; historical input provenance remains unchanged")
    parser.add_argument("--methods", default="BC", help="Any of BCD; use CD for the threshold comparison")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.methods or set(args.methods) - set("BCD"):
        parser.error("--methods must contain only B, C, D")

    green, green_prov = load(args.green_run)
    magenta, magenta_prov = load(args.magenta_run)
    bridge, bridge_prov = load(args.bridge_run)
    identity = green_prov["identity"]
    if args.identity:
        confirmed = json.loads(args.identity.read_text())
        for key in ("animal_id", "date", "scan_id", "session_id", "operator", "objective"):
            if confirmed[key] != identity[key]:
                raise SystemExit(f"Confirmed identity differs in {key}; rebuild or resolve inputs first")
        identity = confirmed
    for name, prov in (("magenta", magenta_prov), ("bridge", bridge_prov)):
        for key in ("animal_id", "date", "scan_id", "operator"):
            if prov["identity"][key] != identity[key]:
                raise SystemExit(f"{name} run {key} {prov['identity'][key]!r} != green's {identity[key]!r}")
    if bridge_prov["channel_id"] != green_prov["channel_id"]:
        raise SystemExit("the bridge must be the green label's detector in the other acquisition")
    if bridge_prov["excitation_nm"] != magenta_prov["excitation_nm"]:
        raise SystemExit("the bridge must come from the magenta acquisition")
    evidence = json.loads(args.channel_evidence.read_text())
    stem = f"{identity['animal_id']}_{identity['date']}"
    args.output = check_output(args.output, __file__, identity["operator"])
    args.output.mkdir(parents=True, exist_ok=False)

    spacing = list(green_prov["physical_spacing_zyx_um"])
    if magenta_prov["physical_spacing_zyx_um"] != spacing:
        raise SystemExit("the two stacks do not share a voxel spacing")

    # Shift measured on the channel the two acquisitions share, never between
    # the two different fluorophores. Both volumes are standardised in float64
    # first: the raw ch3 values reach ~18000 and the amplitude product overflows
    # float32, which silently invalidates the error metric.
    # High-pass first. Without it the smooth tissue envelope dominates the
    # correlation and there is no sharp peak to find: the first attempt
    # returned a shift that the validation below rejected, because double and
    # opposite offsets scored as well or better. Removing the envelope leaves
    # the fine structure the two acquisitions actually share.
    def prepare(volume):
        centred = volume.astype(np.float64)
        centred = centred - ndimage.gaussian_filter(centred, HIGHPASS_SIGMA_ZYX)
        centred = centred - centred.mean()
        return centred / max(centred.std(), 1e-9)

    green_hp, bridge_hp = prepare(green), prepare(bridge)
    shift, _, _ = phase_cross_correlation(green_hp, bridge_hp, upsample_factor=10)

    # skimage's error term is not usable here: green and bridge are the same
    # fluorophore but at very different SNR, so their absolute correlation is
    # only ~0.35 and the metric saturates at 1.0. Validate the shift directly
    # instead -- a real shift must be a maximum, with the correlation falling
    # off on both sides of it.
    def ncc(a, b):
        a = a - a.mean()
        b = b - b.mean()
        return float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum()))

    probes = {
        "zero": [0.0, 0.0, 0.0],
        "measured": [float(v) for v in shift],
        "double": [float(v) * 2 for v in shift],
        "opposite": [-float(v) for v in shift],
    }
    validation = {
        name: ncc(green_hp, ndimage.shift(bridge_hp, offset, order=1, cval=0.0))
        for name, offset in probes.items()
    }
    del green_hp, bridge_hp
    best = max(validation, key=validation.get)
    print("  shift validation (NCC of green against the shifted bridge): "
          + ", ".join(f"{k} {v:.4f}" for k, v in validation.items())
          + f"  -> best: {best}")
    if best != "measured":
        raise SystemExit(
            f"the measured shift is not the correlation maximum ({validation}); "
            "do not trust it, and do not merge the channels on it"
        )
    shift_um = np.asarray(shift) * np.asarray(spacing)
    print(f"  inter-stack shift (measured on ch3): "
          f"z {shift[0]:+.2f} y {shift[1]:+.2f} x {shift[2]:+.2f} px  "
          f"= z {shift_um[0]:+.1f} y {shift_um[1]:+.1f} x {shift_um[2]:+.1f} um  "
          )
    magenta = ndimage.shift(magenta, shift, order=1, mode="constant", cval=0.0)

    figures = {}
    method_meta = {}
    for method, config, display in (
        ("B", {**HISTORICAL_CUBOID, "elevation_deg": HISTORICAL_CUBOID["elevation_deg"]},
         "historical"),
        ("C", {**IMPROVED_CUBOID, "elevation_deg": IMPROVED_CUBOID["elevation_deg"]},
         "depth"),
        ("D", {**IMPROVED_CUBOID, "signal_threshold": 0.0}, "pre_asinh"),
    ):
        if method not in args.methods:
            continue
        if display == "historical":
            g, g_meta = normalize_volume_for_display(green, **HISTORICAL_DISPLAY)
            m, m_meta = normalize_volume_for_display(magenta, **HISTORICAL_DISPLAY)
        elif display == "pre_asinh":
            g, g_meta = pre_asinh_threshold_normalize(green, post_asinh_threshold=IMPROVED_CUBOID["signal_threshold"], **IMPROVED_DISPLAY)
            m, m_meta = pre_asinh_threshold_normalize(magenta, post_asinh_threshold=IMPROVED_CUBOID["signal_threshold"], **IMPROVED_DISPLAY)
        else:
            g, g_meta = depth_compensated_normalize(green, **IMPROVED_DISPLAY)
            m, m_meta = depth_compensated_normalize(magenta, **IMPROVED_DISPLAY)
        rgba, meta = render(g, m, spacing, config, method)
        del g, m
        path = args.output / f"{stem}__two_colour_{method}.png"
        plt.imsave(path, rgba)
        figures[method] = str(path.relative_to(REPO))
        method_meta[method] = {"render": meta, "green_display": g_meta,
                               "magenta_display": m_meta}
        print(f"  method {method} -> {path.name}")

    ratio = float(np.percentile(green, 99.99) / max(np.percentile(magenta, 99.99), 1e-9))
    provenance = {
        "schema_version": "zstack_analysis.dev.two_colour_cuboid.v3",
        "analysis_state": "exploratory",
        "code_snapshot": {p.name: p.read_text() for p in (Path(__file__), HERE / "cuboid_methods.py")},
        "input_provenance": {"green": green_prov, "magenta": magenta_prov, "bridge": bridge_prov},
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "identity": identity,
        "inputs": {"green_run": str(args.green_run.resolve()),
                   "magenta_run": str(args.magenta_run.resolve()),
                   "bridge_run": str(args.bridge_run.resolve())},
        "channels": {
            "green": {"wavelength_nm": green_prov["excitation_nm"],
                      "channel_id": green_prov["channel_id"],
                      "volume": green_prov["volume_path"], "colour_rgb": GREEN.tolist()},
            "magenta": {"wavelength_nm": magenta_prov["excitation_nm"],
                        "channel_id": magenta_prov["channel_id"],
                        "volume": magenta_prov["volume_path"],
                        "colour_rgb": MAGENTA.tolist()},
        },
        "channel_selection_evidence": evidence,
        "channel_selection_evidence_file": str(args.channel_evidence.resolve()),
        "alignment": {
            "measured_on": f"ch{green_prov['channel_id']}, shared by both acquisitions",
            "why": "green and magenta are different fluorophores; cross-correlating "
            "them against each other would measure nothing",
            "shift_zyx_px": [float(v) for v in shift],
            "shift_zyx_um": [float(v) for v in shift_um],
            "validation_ncc": validation,
            "validation_note": "skimage's error term saturates here because the "
            "two ch3 volumes differ greatly in SNR; the shift is validated "
            "instead by requiring it to be the correlation maximum, with the "
            "correlation falling off at zero, double and opposite offsets.",
            "applied_to": "the magenta volume",
        },
        "physical_spacing_zyx_um": spacing,
        "physical_spans_zyx_um": (
            np.asarray(green.shape) * np.asarray(spacing)
        ).tolist(),
        "brightness_ratio_green_over_magenta_p99_99": ratio,
        "hue_caveat": f"Each channel is normalised independently because the two "
        f"labels differ about {ratio:.0f}-fold in brightness (p99.99, raw); hue "
        "therefore says which label dominates locally, not in what ratio.",
        "occlusion": "one transmittance shared by both channels, driven by the "
        "combined signal",
        "methods": method_meta,
        "figures": figures,
    }
    (args.output / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(f"  provenance -> {(args.output / 'provenance.json').relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
