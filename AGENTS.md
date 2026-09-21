# ZStackAnalysis 작업 규칙

Follow ../AGENTS.md. Shared data/config access starts at ../DataGovernance/README.md.
Read the rig reference for Z-stack work; keep FOV size calibrations and analysis outputs here.
DataLibrary holds shared aligned inputs when applicable; raw Z-stack inputs still follow the data address book.

- The highest-priority requirement for every analysis run is explicit identity
  and provenance. Record the animal ID, acquisition date, scan ID, session ID,
  authoritative source path, source channel when applicable, and source file
  identity. For multi-input analyses, record every input and its ordered role.
- Explicitly identify the analysis pipeline for every run: pipeline/workflow
  name, analysis state, method statement, code version or code hashes, complete
  resolved configuration, and analysis timestamp. Never describe results only
  as a generic "Z-stack analysis."
- Carry the data identity and pipeline identity into run directories,
  manifests/config snapshots, QC records, figure titles or metadata, and
  comparison tables so that every result can be traced without relying on
  memory or surrounding folder context.
- Do not run or compare data when the animal, date, scan/session, source role,
  channel, or pipeline identity is missing or ambiguous. Resolve the ambiguity
  first. Discover actual uploaded files and read their metadata rather than
  inferring identity from a schedule or filename alone.
- Before comparing runs, verify both the biological/acquisition grouping and
  the pipeline/configuration. Treat outputs from different developing pipeline
  versions as different methods unless equivalence has been explicitly tested.
  State all such differences in the comparison.
- Layout and the run/output rule are in README.md ("무엇이 어디 있나", "실행·출력
  규칙"): code in `src/`, output under `results|scratch/<script>/<animal>_<date>_<label>/`, other
  operators' data (aeltona, yoshikih) only under `results|scratch/collab/<operator>/<script>/…` (FOV size
  measurements in `fov_size_calibration/<date>_<rig>_<objective>/`),
  enforced by `src/output_rules.py`. Decisions are in `rules_zstack.md`, open items in
  `questions_open.md`.
- Keep development runs, figures, and experimental methods in this project.
- Do not write development artifacts back into LabGraph.
- LabGraph receives only a deliberately selected, tested final integration.
- Judge a stack by frame-to-frame correlation, not brightness; report usable depth
  with any claim (details in `rules_zstack.md`).
- The default baseline is per-plane pixelwise median over all usable frames.
- Frame-to-median correlations are descriptive QC; do not silently reject frames.
- Produce mean projections as the primary view and maximum projections only as a
  clearly labeled comparison.
- Never call this workflow axial-motion or 3-D motion correction.
- Preserve ScanImage Z coordinates and physical voxel spacing in outputs.
- Before rendering, comparing or any spatial statement, read `facts_rig.md`:
  per-rig raw-TIFF flip axis, objective and axial PSF, XY pixel size. Values come
  from `src/rig_geometry.json` via `src/rig_geometry.py` — never hardcode a flip
  axis or pixel size, and never use `SI.objectiveResolution`.
