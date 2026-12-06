- **A laboratory run's plan is stored with CRAM's mapping and read back.** In a
  workspace with CRAM's generated database mapping, saving a laboratory run failed with
  "Class 'PyDAG' cannot be serialized": the node closing the fingers held the search for
  the pads' contact, and with it the world. It now holds the gripper and the glass, and
  the grasp is on a container annotation the world holds, so the stored plan names
  every entity by an id the stored world has. The test of stored plans looked for
  `PlanMappingDAO`, which CRAM replaced by cramph's `StatechartMappingDAO` (#101).
