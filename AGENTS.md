# ZStackAnalysis working rules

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
  규칙"): code in `src/`, output under `results|scratch/<script>/<animal>_<date>_<label>/` (FOV size
  measurements in `fov_size_calibration/<date>_<rig>_<objective>/`),
  enforced by `src/output_rules.py`. Decisions are in `rules.md`, open items in
  `open_questions.md`.
- Keep development runs, figures, and experimental methods in this project.
- Do not write development artifacts back into LabGraph.
- LabGraph receives only a deliberately selected, tested final integration.
- Judge a stack by frame-to-frame correlation, not by how bright a projection
  looks. Below about 0.2 no registration estimate and no reconstruction means
  anything, and drift figures computed there measure noise. Report the usable
  depth alongside any claim about a stack.
- The default baseline is per-plane pixelwise median over all usable frames.
- Frame-to-median correlations are descriptive QC; do not silently reject frames.
- Produce mean projections as the primary view and maximum projections only as a
  clearly labeled comparison.
- Never call this workflow axial-motion or 3-D motion correction.
- Preserve ScanImage Z coordinates and physical voxel spacing in outputs.
- Raw TIFFs are saved mirrored, on a different axis per rig: bench2p is flipped
  vertically (flip Y, `axis=1` of a Z-Y-X volume) and mini2p is flipped
  horizontally (flip X, `axis=2`). This holds for every TIFF from each rig and is
  recorded nowhere in the ScanImage metadata or the collection manifest. Resolve
  the rig (`setup_type` in `collection_manifest.json`; the ScanImage
  cfg/usr filename path is only a fallback and resolves to `unknown` for the QC
  config) and apply the flip before rendering, comparing, or making any
  left/right or dorsal/ventral statement. Because the two rigs mirror on
  different axes, an uncorrected cross-rig comparison shows artifactual
  structural differences. Renders produced before 2026-09-10 are uncorrected;
  a reproduction that adds the flip differs from the archived PNG by exactly
  that mirror, which is expected rather than a reproduction failure.
- Rig orientation, objective and NA, XY calibration and stage coordinates have a
  single source: `src/rig_geometry.json` (load it via
  `src/rig_geometry.py`; never hardcode a flip axis or a pixel size) and its
  reference sheet `rig_facts.md`. `SI.objectiveResolution` is wrong on
  both rigs and does not track the mounted objective — do not use it.
- The objective determines the axial PSF, which scales as 1/NA². State the
  objective and its axial FWHM before calling anything axial streaking, and
  never compare streaking across acquisitions with different objectives without
  dividing that out.
