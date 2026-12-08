- **The 3D view shows what the robot's camera sees.** The Layers switch Robot camera
  draws, in the bottom right corner of the view and so in a recorded video too, the live
  run or the replayed recording seen through the default camera of the selected robot,
  with the scene's textures. A robot with several cameras offers each below the switch,
  the default one checked; each camera checked gets an inset of its own, side by side
  from the corner leftwards. The bridge describes each camera's lens in the robot of
  `scene.json` (`RobotDescription.cameras`, `RobotCamera`), places it with every live
  state (`LiveState.camera_poses`, `cameraPoses`) at the pose CRAM gives its optical
  frame, and records that pose per frame (`Trajectory.camera_poses`); older recordings
  have no camera track and show no robot camera. The robot camera sees only the scene
  and its lights, not the markers, collision checks, axis triads and highlight boxes
  drawn for people. A camera mounted on its side, such as the Stretch's head camera, is
  shown upright, turned by quarter turns from its first pose on, and as high as its
  images are wide. Dragging the inset moves it, dragging a corner scales it, a double
  click puts it back in its corner; the browser remembers where each camera's inset was
  put (under `PageStorageKey.ROBOT_CAMERA` and the camera's name), keeping it to its
  nearest corner when the view changes size (#164).
