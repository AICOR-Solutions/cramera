- **A PR2's camera view shows the world again, not its own head.** The world model
  camera counted every surface from 5 cm ahead of the lens as seen, and the collision
  mesh of a PR2's head mount wraps its kinect up to 7 cm ahead, so every ray hit it and
  the view was uniformly grey. It now ignores surfaces nearer than 20 cm, as CRAM's
  `VisibleTo` does; a camera that names its own usable range (`camera_range`) is traced
  over that range instead, as CRAM renders the camera's own images, and never farther
  than 10 m (#135).
