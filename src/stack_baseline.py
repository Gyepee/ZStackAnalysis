"""Current median baseline, separate from the immutable historical recipe."""
from pathlib import Path
from typing import Any
import numpy as np
import tifffile
from frozen_pipeline.bench2p_zstack import (
    StackMetadata, normalized_correlation, estimate_rigid_shift,
)

PIPELINE = "median_all_frames_v1 + cumulative cross-plane XY registration"


def file_identity(path):
    """Filesystem identity without reading or hashing acquisition payloads."""
    path = Path(path).resolve()
    stat = path.stat()
    return {"path": str(path), "size_bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def code_records():
    root = Path(__file__).resolve().parent
    paths = [root / name for name in (
        "stack_baseline.py", "build_volumes.py", "build_multichannel_volume.py",
        "rig_geometry.py", "rig_geometry.json",
        "frozen_pipeline/bench2p_zstack.py",
        "frozen_pipeline/bench2p_zstack_single.py",
    )]
    # Save exact sources because filesystem timestamps alone are not code versions.
    return [{**file_identity(p), "source_text": p.read_text()} for p in paths]


def median_stack_with_qc(
    metadata: StackMetadata,
    discard_initial_frames: int,
    drift_qc_frames: int,
) -> tuple[np.ndarray, list[dict[str, Any]], int]:
    """Pixelwise median of all usable frames; correlations never reject frames.

    Retains the legacy QC column names for downstream readers. Initial-frame
    exclusion must be explicit; the production baseline passes zero.
    """
    if not 0 <= discard_initial_frames < metadata.frames_per_slice:
        raise ValueError("discard_initial_frames_per_slice is outside the slice")
    if not 1 <= drift_qc_frames * 2 <= metadata.frames_per_slice:
        raise ValueError("drift_qc_frames must fit at both ends of a slice")
    volume = np.empty(
        (metadata.n_slices, metadata.height_px, metadata.width_px), dtype=np.float32
    )
    rows: list[dict[str, Any]] = []
    source = Path(metadata.source_path)
    with tifffile.TiffFile(source) as tif:
        page_count = len(tif.pages)
        if page_count != metadata.expected_pages:
            raise ValueError(
                f"{metadata.scan_id} has {page_count} TIFF pages; expected "
                f"{metadata.expected_pages}"
            )
        frame_buffer = np.empty(
            (metadata.frames_per_slice, metadata.height_px, metadata.width_px),
            dtype=tif.pages[0].dtype,
        )
        for slice_index in range(metadata.n_slices):
            first_page = slice_index * metadata.frames_per_slice
            for local_index in range(metadata.frames_per_slice):
                frame_buffer[local_index] = tif.pages[first_page + local_index].asarray()
            usable = frame_buffer[discard_initial_frames:]

            reference = np.median(usable, axis=0)
            correlations = np.empty(usable.shape[0], dtype=np.float64)
            for frame_index in range(usable.shape[0]):
                correlations[frame_index] = normalized_correlation(
                    reference, usable[frame_index]
                )

            keep_mask = np.ones(usable.shape[0], dtype=bool)

            kept_local_indices = np.flatnonzero(keep_mask)
            dropped_local_indices = np.flatnonzero(~keep_mask)
            mean_image = reference.astype(np.float32)
            volume[slice_index] = mean_image

            early = frame_buffer[:drift_qc_frames].mean(axis=0, dtype=np.float64)
            late = frame_buffer[-drift_qc_frames:].mean(axis=0, dtype=np.float64)
            dy_el, dx_el, error_el = estimate_rigid_shift(early, late, upsample_factor=10)

            kept_corr = correlations[kept_local_indices]
            dropped_corr = (
                correlations[dropped_local_indices]
                if dropped_local_indices.size
                else np.asarray([np.nan])
            )
            rows.append(
                {
                    "animal_id": metadata.animal_id,
                    "date": metadata.date,
                    "scan_id": metadata.scan_id,
                    "session_id": metadata.session_id,
                    "source_tif": source.name,
                    "source_slice_index": slice_index,
                    "z_um": metadata.z_positions_um[slice_index],
                    "frames_total": metadata.frames_per_slice,
                    "frames_usable": int(usable.shape[0]),
                    "discarded_initial_frames": discard_initial_frames,
                    "frames_kept": int(kept_local_indices.size),
                    "frames_dropped": int(dropped_local_indices.size),
                    "kept_frame_corr_mean": float(np.mean(kept_corr)),
                    "kept_frame_corr_min": float(np.min(kept_corr)),
                    "dropped_frame_corr_mean": float(np.mean(dropped_corr)),
                    "dropped_frame_corr_max": float(
                        np.max(dropped_corr) if dropped_local_indices.size else np.nan
                    ),
                    "mean_intensity": float(np.mean(mean_image)),
                    "std_intensity": float(np.std(mean_image)),
                    "p01_intensity": float(np.percentile(mean_image, 1)),
                    "p50_intensity": float(np.percentile(mean_image, 50)),
                    "p99_intensity": float(np.percentile(mean_image, 99)),
                    "early_to_late_shift_y_px": dy_el,
                    "early_to_late_shift_x_px": dx_el,
                    "early_to_late_shift_magnitude_px": float(np.hypot(dy_el, dx_el)),
                    "early_to_late_registration_error": error_el,
                    "early_to_late_corr_before": normalized_correlation(early, late),
                }
            )
            if slice_index == 0 or (slice_index + 1) % 5 == 0 or slice_index + 1 == metadata.n_slices:
                print(
                    f"[{metadata.scan_id}] median baseline slice {slice_index + 1}/"
                    f"{metadata.n_slices} (kept {kept_local_indices.size}/{usable.shape[0]})",
                    flush=True,
                )
    return volume, rows, page_count

