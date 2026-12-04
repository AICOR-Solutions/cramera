- **A run of a robot described outside CRAM is saved again after a motion stalled.**
  A plan that ended in a stall stores its error with the nodes it watched; their
  actions refer to the robot's arm, whose class CRAM's database mapping has no table
  for. Reached first through the world, the arm was stored as a bare semantic
  annotation, and the plan database refused it as an action's arm (the run ended
  "save failed"). Each annotation whose class the mapping lacks is now stored as the
  nearest of its base classes the mapping has, an arm as an arm.
