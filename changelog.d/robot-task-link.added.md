- **A link to a robot and a task.** `?robot=<robot>&task=<task>`, narrowed by
  `&environment=<environment>`, opens the most recently saved bundle of that robot
  task, and when several match, the scene picker offers only them until **All scenes**
  is pressed; the address names no `scene` then, so a copied link keeps opening the
  newest. With `?live=` the page waits for a run of that robot task and does not
  follow a run of another. Choosing another bundle in the picker writes the robot and
  task back into the address beside its `scene`, which opens that bundle with the
  whole picker. Robot task demos now record the identifiers their
  recording is named after, `<environment>_<robot>_<task>`, as `robotTask` in
  `scene.json`, the scenes index, the save request and the live publisher's
  information, and every saved run its `recordedAt`; bundles saved before are matched
  by their labels or their name. Values are compared ignoring case and anything but
  letters and digits, so `panda_omron` finds `PandaOmron` (#118).
