- **cramera-bridge follows CRAM's spatial types named by their dimension.** CRAM
  main since 2 Dec 2026 (krrspatial-interfaces) calls them
  `HomogeneousTransformationMatrix3Dimensional`, `Pose3Dimensional`,
  `Point3Dimensional`, `Vector3Dimensional` and `Pose2Dimensional`, the planar pose
  a navigation drives to. A pose becomes its transform by `to_coordinate_change()`,
  and more of the spatial calls take keywords. Nothing saved names a spatial type, so
  `names.py` is unchanged; where the plan view names a value left open by its type,
  it now reads `any Pose3Dimensional`.
