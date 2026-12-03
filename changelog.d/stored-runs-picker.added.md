- **The scene picker offers the runs stored in a database.** With
  `cramera-stored-runs` installed and `CRAMERA_STORED_RUNS` naming one or more database
  URIs, the picker offers each run their sources list beside the saved bundles, its task
  label naming the run and marked `(stored run)`. Choosing a run replays it whole into a
  bundle in the local scenes directory, off the viewer's request threads and one replay
  at a time, while the status line says how far it is (building the world, frame after
  frame, writing the bundle); the picker then opens the bundle, which it offers as saved
  from then on. The bundle is named as `cramera-replay-run` names it by default, with
  the database's name in front where several are configured. A second replay of a run
  that has not ended is refused, a database that cannot be read is named below the
  picker, and no URI is shown with its password. A viewer without a saved bundle no
  longer fails when the picker offers runs. `CRAMERA_STORED_RUN_SOURCE` picks the
  source where several are installed (#101).
