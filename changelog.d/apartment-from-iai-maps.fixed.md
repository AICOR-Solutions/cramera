- A recording holds a frame for every tick in which a plan node started or ended, however
  recent the last frame is. An action that ends within a tick or two, as CRAM's
  `NavigateAction` does since it sets the odometry, ran between two frames and was
  recorded without the frames it ran in, so the timeline could not jump to it.
- The plan builder's end-to-end scenario reads the apartment from iai_maps'
  `iai_apartment` package, where CRAM reads it since it dropped its own copy from
  `coraplex/resources/worlds`, and is skipped where the package is not built; the plan
  builder's README names that path.
