- **A gripper may touch an object it holds between its closed fingers in every run.**
  The allowance physics runs gave a gripper for an object it holds by friction now also
  holds in validation, in runs without physics and on the real robot, so an object
  grasped without lifting it, such as a bottle held still while the other arm inserts a
  needle into it, no longer stops the next motion as a collision with its own gripper.
  The object stays checked against the rest of the robot and the world
  (AICOR-Solutions/aicor-platform, needle insertion).
