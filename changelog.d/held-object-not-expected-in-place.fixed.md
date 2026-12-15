- **A step acting on a held object no longer looks for it on the table.** Inserting or
  letting go of an object a gripper holds made the run expect the object where the steps
  before left it, re-detect it there and fail when it was not found. An object a gripper
  holds is not expected in place.
