- **The 3D view shows what the robot cameras see.** The Layers switch Robot camera,
  offered when a robot of the scene has a camera, draws the live run or the replay as
  the selected robot's default camera sees it, in an inset in the bottom right corner,
  so a recorded video of the view shows it too. Below the switch, a scene with several
  robots offers each robot, and each robot offers its cameras; every camera ticked gets
  an inset of its own, tagged with the robot and the camera in its top left corner. The
  images of one device count as one camera (cameras on one rigid part within 10 cm of
  each other): the HSR offers its stereo cameras, its Xtion and its hand camera, the
  Stretch one head camera. The inset shows the scene and its lights without markers,
  collision checks, axis triads and highlight boxes, starts just past the camera's own
  housing (at least 2 cm ahead of the lens) and keeps a camera mounted on its side
  upright. Drag the inset to move it, drag a corner to resize it, double-click to put it
  back; the browser keeps each placement under `PageStorageKey.ROBOT_CAMERA` and the
  camera's name, which names the robot first (such as `pr2_a/PR2KinectV1`), so two
  robots of one model keep their cameras apart; robots that share a label, such as two
  PR2s, are labelled with it too, such as PR2 (pr2_a). Each robot model in `scene.json`
  names its label and cameras (`ModelDescription.label`, `ModelDescription.cameras`,
  `RobotCamera`), every live state places them (`LiveState.camera_poses`) and a
  recording keeps their poses per frame (`Trajectory.camera_poses`); a model or
  recording without cameras leaves the key out, so readers from before still read it,
  and older recordings show no inset. cramera-bridge publishes the cameras from the CRAM
  workspace with cram2/cognitive_robot_abstract_machine#1209 (#164).
