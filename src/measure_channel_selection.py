#!/usr/bin/env python3
"""Which detector carries which label, measured on one two-wavelength session.

A two-colour render needs one channel per fluorophore. With channelSave [3, 4]
and stacks at two excitation wavelengths there are four candidate volumes, and
a channel can look bright without being a label: a strong green signal bleeds
into the red detector. So for each acquisition the two detectors are compared:

    correlation(ch_a, ch_b) per plane    high and falling with depth = bleed-through
    (after in-plane high-pass)           of the stronger channel; near zero = an
                                         independent signal
    sd ratio std(weak) / std(strong)     how much structure the weaker detector has
                                         relative to the stronger one

The correlation is taken after subtracting an in-plane Gaussian (sigma 10 px).
Raw, it is dominated by the illumination envelope both detectors share: on
ROS-2349 the 1050 nm ch3/ch4 pair reads r = 0.29-0.52 raw but 0.03 -> 0.00
high-passed, and only the latter matches that session's recorded evidence.
Raw values are kept in the report for reference.

With --green and --magenta naming the candidate channels, the two acquisitions
are also compared after alignment (shift measured on the green detector, which
both acquisitions share -- the same bridge the renderer uses):

    aligned r(green, magenta)            structure the magenta candidate shares
                                         with the green label
    observed / predicted bleed           the green-coherent amplitude in the
                                         magenta candidate, divided by what
                                         emission bleed-through would put there
                                         (the ch3->ch4 slope measured within the
                                         green acquisition, times the green-
                                         coherent amplitude in the bridge). About
                                         1 = ordinary bleed-through; far above 1 =
                                         the red detector sees green-shaped
                                         structure for another reason.

This reports the numbers; it does not decide. The
render takes the resulting JSON with --channel-evidence, so the choice is
recorded against the session it was measured on.

    python3 src/measure_channel_selection.py \
        --runs outputs/collab/aeltona/build_multichannel_volume/<id>/volumes \
        --output outputs/collab/aeltona/measure_channel_selection/<id>
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import tifffile
from scipy import ndimage
from skimage.registration import phase_cross_correlation

HIGHPASS_SIGMA_ZYX = (0.0, 10.0, 10.0)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from output_rules import check_output  # noqa: E402


def load(run: Path):
    provenance = json.loads((run / "provenance.json").read_text())
    volume = tifffile.imread(run / Path(provenance["volume_path"]).name).astype(np.float64)
    return volume, provenance


def plane_correlation(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a = a.reshape(a.shape[0], -1)
    b = b.reshape(b.shape[0], -1)
    a = a - a.mean(axis=1, keepdims=True)
    b = b - b.mean(axis=1, keepdims=True)
    return (a * b).sum(axis=1) / np.sqrt((a * a).sum(axis=1) * (b * b).sum(axis=1))


def thirds(values: np.ndarray) -> list[float]:
    return [float(np.nanmean(part)) for part in np.array_split(values, 3)]


def candidate_tests(volumes: dict, green: str, magenta: str) -> dict:
    g_nm, g_ch = (int(v) for v in green.split(":"))
    m_nm, m_ch = (int(v) for v in magenta.split(":"))
    others = [ch for n, ch in volumes if n == g_nm and ch != g_ch]
    missing = [k for k in ((g_nm, g_ch), (m_nm, m_ch), (m_nm, g_ch)) if k not in volumes]
    if not others or missing:
        raise SystemExit("the candidate tests need all four volumes (both detectors of both "
                         f"acquisitions); missing {missing or [(g_nm, 'other detector')]}")
    other_green = others[0]
    hp = lambda v: v - ndimage.gaussian_filter(v, (3.0, 10.0, 10.0))  # noqa: E731
    g = hp(volumes[(g_nm, g_ch)][0])
    g_other = hp(volumes[(g_nm, other_green)][0])
    bridge = hp(volumes[(m_nm, g_ch)][0])
    mag = hp(volumes[(m_nm, m_ch)][0])
    shift, _, _ = phase_cross_correlation(g / g.std(), bridge / bridge.std(), upsample_factor=10)
    g_in_m = ndimage.shift(g, -shift, order=1, mode="nearest")
    edge = int(np.ceil(abs(shift[0]))) + 2
    inner = slice(edge, g.shape[0] - edge)

    def slope(y, x):
        x, y = x[inner].ravel(), y[inner].ravel()
        return float((x * y).mean() / (x * x).mean())

    k_bleed = slope(g_other, g)
    amp_bridge, amp_mag = slope(bridge, g_in_m), slope(mag, g_in_m)
    predicted = k_bleed * amp_bridge
    return {
        "green": f"{g_nm}nm_ch{g_ch}", "magenta": f"{m_nm}nm_ch{m_ch}",
        "bridge": f"{m_nm}nm_ch{g_ch}",
        "shift_green_to_magenta_acquisition_zyx_px_unmirrored": [float(v) for v in shift],
        "aligned_highpass_r_green_bridge": thirds(plane_correlation(g_in_m, bridge)[inner]),
        "aligned_highpass_r_green_magenta": thirds(plane_correlation(g_in_m, mag)[inner]),
        "emission_bleed_slope_within_green_acquisition": k_bleed,
        "green_coherent_amplitude_bridge": amp_bridge,
        "green_coherent_amplitude_magenta": amp_mag,
        "magenta_green_component_observed_over_bleed_predicted": amp_mag / predicted,
        "magenta_green_component_sd_fraction": abs(amp_mag) * float(g_in_m[inner].std())
        / float(mag[inner].std()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, required=True,
                        help="directory holding the four <animal>_<date>_<nm>nm_ch<id> runs")
    parser.add_argument("--green", help="candidate green label as <nm>:<channel_id>, e.g. 920:3")
    parser.add_argument("--magenta", help="candidate magenta label as <nm>:<channel_id>, e.g. 1050:4")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    runs = sorted(p for p in args.runs.iterdir() if (p / "provenance.json").is_file())
    volumes = {}
    identity = None
    for run in runs:
        volume, provenance = load(run)
        key = (provenance["excitation_nm"], provenance["channel_id"])
        volumes[key] = (volume, provenance, run)
        identity = identity or provenance["identity"]
        if provenance["identity"]["scan_id"] != identity["scan_id"]:
            raise SystemExit(f"{run} is from a different session")
    args.output = check_output(args.output, __file__, identity["operator"])
    args.output.mkdir(parents=True, exist_ok=True)

    report = {
        "schema_version": "zstack_analysis.channel_selection.v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "identity": identity,
        "method": "per-plane Pearson correlation between the two detectors of one "
        "acquisition after subtracting an in-plane Gaussian (sigma zyx "
        f"{HIGHPASS_SIGMA_ZYX} px), reported as shallow/middle/deep thirds; raw "
        "correlation kept for reference; sd ratio std(ch_b)/std(ch_a) on raw volumes",
        "inputs": {f"{nm}nm_ch{ch}": str(run) for (nm, ch), (_, _, run) in volumes.items()},
        "volumes": {},
        "acquisitions": {},
    }
    for (nm, ch), (volume, _, _) in sorted(volumes.items()):
        report["volumes"][f"{nm}nm_ch{ch}"] = {
            "mean": float(volume.mean()),
            "p99_5": float(np.percentile(volume, 99.5)),
            "sd": float(volume.std()),
        }
    for nm in sorted({nm for nm, _ in volumes}):
        channels = sorted(ch for n, ch in volumes if n == nm)
        if len(channels) != 2:
            continue
        a, b = (volumes[(nm, ch)][0] for ch in channels)
        r = plane_correlation(a - ndimage.gaussian_filter(a, HIGHPASS_SIGMA_ZYX),
                              b - ndimage.gaussian_filter(b, HIGHPASS_SIGMA_ZYX))
        report["acquisitions"][f"{nm}nm"] = {
            "channels": channels,
            "correlation_highpass_shallow_middle_deep": thirds(r),
            "correlation_highpass_min_max": [float(np.nanmin(r)), float(np.nanmax(r))],
            "correlation_raw_shallow_middle_deep": thirds(plane_correlation(a, b)),
            f"sd_ratio_ch{channels[1]}_over_ch{channels[0]}": float(b.std() / a.std()),
        }
    if args.green and args.magenta:
        report["candidates"] = candidate_tests(volumes, args.green, args.magenta)
    (args.output / "channel_selection.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("volumes", "acquisitions")}, indent=2))
    print(f"-> {(args.output / 'channel_selection.json').relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
