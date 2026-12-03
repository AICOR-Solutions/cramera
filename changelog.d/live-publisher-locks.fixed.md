- **A live session no longer hangs when the world's lock meets the publisher's.**
  semantic_digital_twin announces state and model changes while it holds the world's
  own lock, its outermost one, and the publisher's callbacks then took the publisher's
  lock; the teleoperation driver and the request handlers took the two the other way
  round, so a kernel stepping physics, entering collision allowances or restoring a
  snapshot waited for good. The publisher's lock now takes the attached world's lock
  first, also for a thread that waited while the world was attached, so every thread
  takes them in the same order. `/state` takes the snapshot it owes only when the
  world is free, and otherwise answers with the newest one (#119).
- **The live view connects while the publisher bundles a large world.** `/info` waited
  for the world's lock, which the publisher held while it wrote the scene bundle (46 s
  for a RoboCasa kitchen), so the viewer's relay gave up and the page kept waiting for
  the publisher. The publisher now keeps what its information says about the model,
  read whenever the model or the selected robot changes and whenever `/info` finds the
  world free, and answers without waiting. A bundle, the live one as the recording, is
  drafted from the world under the lock: its structure, poses and shapes. Telling
  whether a mesh carries a texture of its own, copying meshes, encoding surfaces and
  writing documents read no world and are done after the lock is released, and a
  mesh's material libraries are read once per version of its file. A draft older than
  the bundle written since is dropped. The relay answers a publisher that took a
  request but did not answer in time with 504 rather than 503; the page keeps its
  connection to a busy publisher, says it is busy rather than waiting for one, gives
  up on a read after 35 s so a request that never settles cannot stop the polling, and
  says it waits for the bundle of the world once connected (#120).
