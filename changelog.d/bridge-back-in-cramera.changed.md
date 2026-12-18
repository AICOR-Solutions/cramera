- **cramera-bridge is a package of this repository again.** It was moved into the CRAM
  workspace, and two copies would drift apart, so it now lives only here: `packages/bridge`
  holds the workspace's latest state, including the question engine's contract, the Franka
  Mobile FR3 Duo among the pinned robots and `cramera_bridge.laboratory`, which the move
  had left behind. `scripts/install_stack.py` installs it from this repository again, and
  `packages/bridge/test/test_cram_boundary.py` allows the CRAM imports only there.
