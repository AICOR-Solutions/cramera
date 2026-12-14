- **cramera-bridge is no longer a package of this repository.** It moved into the CRAM
  workspace, `cramera_bridge/` of cram2/cognitive_robot_abstract_machine, where it is
  developed and tested from now on; `scripts/install_stack.py` installs it from there,
  and the `[bridge]` extras of cramera-questions and the plugins ask for
  `cramera-bridge>=26.11.0`. No package here imports CRAM any more, which
  `packages/protocol/test/test_cram_boundary.py` checks. Two things went with it:
  `cramera_bridge.laboratory`, so the Physical lab's PR2 preview, transfer and workflow
  are unavailable until they are built anew, and the offering of `resources/` without
  naming it, so the plan builder's object libraries are named in
  `CRAMERA_OBJECT_LIBRARIES`.
