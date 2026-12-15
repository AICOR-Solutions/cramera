- **The preflight hears a joint state topic that two arms share once.** It waited for
  a message per arm and never finished early when both arms report on one topic, as
  the Walker S2's do: it spent its whole wait there and left the arm watchdog's
  heartbeat one second, which sometimes refused a run on a robot that was ready
  (AICOR-Solutions/aicor-platform#23).
