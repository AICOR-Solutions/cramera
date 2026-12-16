- **A step taking a grasp can prefer the grasps approached from its arm's side.** An
  action taking an object's grasp, such as a pick, now offers a grasp preference beside
  it: `closest`, the default, takes the one grasp closest to the arm as before;
  `from_the_arms_side` hands the action the object's grasps ranked by how nearly each
  is approached along the direction from the arm to the robot's other arm, left to
  right for the left arm, and the step tries them in that order until one succeeds, so
  a grasp the arm cannot reach gives way to the next (AICOR-Solutions/aicor-platform,
  needle insertion).
