- **A live bundle another version of cramera wrote no longer stops the live view.** The
  publisher read the `scene.json` of `__live__` before writing it again, and failed on
  one it could not read, such as one written by another version of cramera with a key
  this one does not know (`RobotDescription does not know the keys ['cameras']`):
  `/live_scene` answered 400 and the viewer kept waiting for the bundle of its world
  until `~/.cramera/scenes/__live__` was deleted by hand. A bundle whose `scene.json`
  cannot be read now counts as showing no model and is written again, with a warning
  that names the file and why it could not be read (#161).
