- **The laboratory's PR2 holds its base while its gripper opens before a grasp.**
  coraplex's reach opens the gripper at the pre-pose with a bare gripper goal, and
  since giskardpy no longer honours `has_hardware_interface`, collision avoidance could
  push the base away meanwhile. The vessel reach and the grasp on the refrigerator
  door's and the centrifuge lid's handles now hold the base while the gripper opens.
- **A saved manipulator step keeps its arm.** `move_manipulator` and `move_to_reach`
  saved their end effector as `end_effector`, which the port to CRAM 26.11 renamed to
  `arm`, so a step saved before lost its arm. The field keeps its identifier and stands
  for the arm CRAM takes now.
- **Hand control holds the world for a fraction of the time.** A step of the hand
  measured how the tool follows each joint by moving the joints one by one, and solved
  each least squares step with scipy's default method for bounds: from where the PR2's
  arms start, stretched out, the first step held the world's lock for 0.18 s. The
  Jacobian is now compiled once from the arm's kinematics and each step solved with
  bounded-variable least squares: the first step takes 38 ms, every later one 2 ms.
- **A missing `iai_objects` package fails clearly.** Without it, the object meshes
  were looked for in `iai_objects/objects` below the working directory. The plan
  builder's catalog now offers no meshes, and a plan's mesh object, a mesh the plan
  builder serves or the GARMI demo fails with `ObjectMeshesNotInstalled`, naming the
  package.
