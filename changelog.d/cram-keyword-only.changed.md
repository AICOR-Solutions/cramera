- **cramera-bridge follows CRAM main's keyword-only semantic_digital_twin.** Since
  cram2/cognitive_robot_abstract_machine#1084, semantic_digital_twin's classes and
  methods take keyword arguments only, so the bridge, the demos and the plan builder
  failed on CRAM main with "takes 1 positional argument". Every call into CRAM now
  passes its arguments by name, `PrefixedName(name=..., prefix=...)`,
  `world.get_body_by_name(name=...)` and `Scale(x=..., y=..., z=...)` among them; the
  ids of `get_kinematic_structure_entity_by_id` and `get_semantic_annotation_by_id` are
  now `entity_id`. Since cram2/cognitive_robot_abstract_machine#1147 the same holds for
  krrood_spatial_math, so `from_xyz_rpy`, `from_xyz_quaternion` and `from_rpy` get
  their coordinates by name as well. Tested against CRAM 71ceb0afbc (#156).
