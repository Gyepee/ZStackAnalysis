"""The frozen Z-stack recipe, vendored from the legacy pipeline on 2026-09-12.

Every mean volume in this project was built with these three modules. They were
previously imported from
`legacy/zstack_median_projection_v0.2.0/archive/labgraph_zstack_legacy/src/labgraph_ops/workflows/`,
a path deep enough that agents kept re-reading the surrounding tree to work out
what mattered. The rest of that tree held 8 GB of results computed on the wrong
XY calibration and has been deleted; only these modules were ever executed.

They are frozen: the recipe stays as it was so that volumes remain comparable
across dates. New behaviour goes in the scripts that call them, not here.

  bench2p_zstack           metadata parsing, mean stack, projections, IO
  bench2p_zstack_single    frame-stability filter, cross-plane XY registration
  bench2p_zstack_sideview  alpha composite, cuboid geometry, wireframe
"""
