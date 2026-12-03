- **`cramera-replay-run`: replaying a run stored in a database.** A project that stores
  the runs it simulated, such as CRAM's RoboCasa experiments, registers a source under
  the entry-point group `cramera.stored_runs`. The source lists the runs of a database
  URI and hands one over as the world its own code builds, plus the positions of the
  world's degrees of freedom over time. `cramera-replay-run URI` lists the runs, and
  `cramera-replay-run URI RUN [--name] [--from] [--to]` saves one as a bundle the scene
  picker shows, kept in the bundle's plan database. Each frame is stamped with the
  simulated time that passed and the moments are sampled at an even rate
  (`--frames-per-second`, 30 by default), so the bundle plays at the simulation's pace
  and is written without waiting. `--from` and `--to` cut the run to a stretch of its
  simulated time; one that starts between two moments starts with the earlier one.
  Runs naming degrees of freedom the world lacks or holds several of are refused with
  their names. The plans performed in a run are not replayed yet (#101).
