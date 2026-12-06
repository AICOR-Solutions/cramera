- The laboratory's tool goals at a vessel are bound relative to the world rather than to
  the PR2's base. CRAM binds a goal relative to the robot's root when it starts, and the
  held base still gives by up to a millimetre while the arm reaches, so the tool stopped
  0.65 mm beside the glass although its goal counted as reached within 0.5 mm, and the
  second grasp of the workflow failed with "The glass is not centred between both pads."
  The tool now stops within 0.03 mm of the glass's axis.
- The base is held while a vessel is attached to the gripper or let go. No tool goal
  runs in that tick, so collision avoidance pushed the base a centimetre away each time,
  6 cm over the workflow's rack stage, until a placing goal lay out of the arm's reach.
