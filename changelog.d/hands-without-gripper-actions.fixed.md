- **A real robot whose hands serve no gripper actions can be reached.** Reading a
  profile's real robot asked every arm's hand for its gripper action server and failed
  on a hand without one, such as the Walker S2's dexterous hands or the Franka Mobile
  FR3 Duo's grippers; only hands that serve gripper actions now name one
  (AICOR-Solutions/aicor-platform#23).
