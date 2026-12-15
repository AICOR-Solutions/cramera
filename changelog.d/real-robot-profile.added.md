- **A real robot is described by its robot profile, not by the bridge.** The profile's
  `realRobot` block names the Giskard a real run starts (`commandingGiskard`), the one
  a rehearsal starts instead (`simulatingGiskard`, chosen with `CRAMERA_GISKARD=simulating`),
  each arm's velocity command topic, the camera's topics and the guide a refusal sends a
  person to. The joint state topics, the gripper action servers and the joints per arm
  are read from the robot's CRAM description. The preflight (`cramera-preflight`), the
  arm halt, the arm watchdog, the posture mirror and the validation read both, so a
  robot other than Tracy needs no change to the bridge; a profile without the block
  reaches no real robot and its runs are refused with the reason.
