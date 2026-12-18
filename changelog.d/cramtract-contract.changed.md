- **The contract with CRAM moved to cramtract.** Every document, enumeration and file
  format that crosses between CRAM-side code and cramera (scene bundles, the scenes
  index, live messages, plans, questions, robot profiles, stored runs, the laboratory's
  layout and more) is now defined in the package `cramtract`
  ([AICOR-Solutions/cramtract](https://github.com/AICOR-Solutions/cramtract)), which
  CRAM and cramera both depend on, like ROS message packages. `cramera-protocol`
  depends on `cramtract>=1.0,<2` and keeps only the viewer's own routes, pages, events
  and plugin documents; a module that moved whole stays importable under its old name
  as the same module (`cramera_protocol.bundle.scene is cramtract.bundle.scene`), and
  `plan_builder`, `questions`, `robot_profile`, `stored_runs` and `laboratory.runs`
  re-export cramtract's names next to their viewer-only ones. The tests of the moved
  documents live in cramtract now. cramtract reads a document tolerantly by default,
  dropping keys of a later minor version; cramera reads strictly wherever it writes a
  document back (`cramera-upgrade-bundle`, naming a bundle's classes, completing a
  robot task) and wherever it carries out a request body (live commands, plugin
  requests), so no key is lost or ignored there. CI, the Pages build and `scripts/install_stack.py`
  install cramtract from its tag `v1.0.0`; `install_stack.py --cramtract <checkout>`
  installs a checkout editable instead (cram2/cognitive_robot_abstract_machine#1269).
