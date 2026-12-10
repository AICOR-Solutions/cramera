- **The 3D view shows what the robot's camera sees.** The Layers switch Robot camera
  draws, in the bottom right corner of the view and so in a recorded video too, the live
  run or the replayed recording seen through the default camera of the selected robot,
  with the scene's textures. A robot with several cameras offers each below the switch,
  the default one checked; each camera checked gets an inset of its own, side by side
  from the corner leftwards. Cameras fixed to one part of the robot within 10 cm of each
  other count as one device and are offered once, by its default image: the HSR offers
  its stereo cameras, its Xtion and its hand camera, the Stretch its head camera, not
  each image of its RealSense. A scene with several robots offers each robot below the
  switch, the selected one ticked, and below each robot its cameras; ticking a robot
  looks through its default camera. Each robot model in `scene.json` names its label and
  cameras (`ModelDescription.label`, `ModelDescription.cameras`), and the live state and
  the recording place the cameras of every robot. The bridge describes each camera's
  lens in the robot of `scene.json` (`RobotDescription.cameras`, `RobotCamera`), places
  it with every live state (`LiveState.camera_poses`, `cameraPoses`) at the pose CRAM
  gives its optical frame, and records that pose per frame (`Trajectory.camera_poses`);
  older recordings have no camera track and show no robot camera. The robot camera sees
  only the scene and its lights, not the markers, collision checks, axis triads and
  highlight boxes drawn for people, and draws from just past its own housing on, at
  least 2 cm ahead of its lens, so a hand camera sees the gripper and what it holds
  while GARMI's camera does not see the inside of its head. A camera mounted on its
  side, such as the Stretch's head camera, is shown upright, turned by quarter turns
  from its first pose on, and as high as its images are wide. Dragging the inset moves
  it, dragging a corner scales it, a double click puts it back in its corner; the
  browser remembers where each camera's inset was put (under
  `PageStorageKey.ROBOT_CAMERA` and the camera's name), keeping it to its nearest corner
  when the view changes size (#164).
