- **Collision checks in the viewer, live and in replays.** The live publisher registers
  a collision consumer with the world's collision manager and classifies every
  reported pair the way CRAM's `CollisionVisualizationMarkerPublisher` does for RViz:
  violated, inside the buffer zone or clear, by the distances of the pair's collision
  rule. The newest result is published at the state's pace on
  `LiveRoute.COLLISION_CHECKS` (`Capability.COLLISION_CHECKS`, a `CollisionChecks`
  document naming both bodies by their keys and names, their rule's distances, the
  distance and the closest points; `LiveState.collisionChecksVersion` says when to read
  it again), without ROS. Recordings keep the result of every frame in
  `collision_checks.json` (`RecordedCollisionChecks`, each pair and each result once),
  which a saved stretch trims and the plan database keeps per run. The viewer draws a
  red, yellow or green line between the closest points of each pair and labels the
  pairs that are not clear with both bodies and their distance; Layers switches the
  checks, their labels and the clear pairs. While a publisher offers the checks, the
  ROS markers CRAM's publisher draws the same checks with are hidden by default; the
  Live panel shows them again (#126).
