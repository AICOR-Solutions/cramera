- **Agents on the plan builder (MCP).** `cramera-mcp` (`packages/mcp`) serves the plan
  builder's tools to MCP clients such as Claude Code over Streamable HTTP: read the
  site, templates and object models, compose a working plan, check it, validate it,
  simulate it with or without physics and follow it to its end, save it. Simulation
  only: no tool reaches the real robot, and while the plan builder is attached to it,
  validation, simulation and stop are refused. Every tool calls the plan builder's own
  routes, so its checks and Stop apply unchanged. It listens on a loopback address
  only, behind an access token; further tools come from the entry point group
  `cramera.mcp_tools`.
- **An open plan builder page follows the agent live.** The agent's working plan is
  shared with the plan builder (`shared-plan` route, topic `plan-builder/shared-plan`
  of the update stream), and every open page shows each change at once under the note
  "An agent is editing this plan". A person's unsaved edits are never replaced
  silently: the page asks (*Keep my plan* / *Take the agent's plan*). The person's edits
  of the agent's plan go back, so the agent's next tool works on them and its answer
  says `changedInPage`. An agent's validation plays in the page as if the person had
  pressed *Validate* (the motion, then the findings), its simulation shows as any run,
  and the page's Stop stops it. Sharing only displays: nothing is validated, staged or
  run by the page, on the real robot neither. A validation request says with `shared`
  whether the pages follow it.
- **Putting an object into a container.** A place step can put its object into a
  container object of the plan (placement `into`, "into a container" on the plan
  builder page): let go above a free spot of the container's floor, clear of its rim,
  validated like any other place; the object then travels with the container. A
  library collection may name a model's frames (`frames`): a `grasp` frame is where the
  model is held from above, a `container_volume` frame marks a container.
- **Containers of several links, and physics.** A container whose floor is a link of
  its own, its walls another fixed to it, reads as one container (`ObjectBodies`).
  Where a robot's fingertips may touch what an object rests on, an object put into a
  container is set down onto a floor that is a link of its own (let go 4 mm above it)
  as far as the walls let the gripper down; the walls stay obstacles at the robot's
  collision buffer. An object that does not fit as held is tried turned a quarter
  about the container's z-axis. A step putting an object into a container no longer
  detects the container again. In a physics run a gripper may touch what it holds by
  friction (`AllowCollisionBetweenGrippersAndWhatTheyHoldByFriction`), every link of a
  free object gets the grasp contact, a retry's grounding hangs the object held by
  friction from the gripper, and an object held at the very tips of the fingers counts
  as held.
- **Pushed updates instead of polling.** The viewer streams what its pages follow as
  server-sent events, `GET /api/updates?topics=...` (`cramera.updates`, no new
  dependency): the live publisher's observations, and plugin topics
  (`ViewerPlugin.topics()`, plugin API 1.4), such as the plan builder's run, the real
  robot's posture, the kept layouts and its own publisher's observations. Each topic is
  read by one thread while a page follows it, more rarely while it rests, and sent only
  when it changed; streams are bounded in number, send heartbeats and end when their
  page leaves. The scene page and the plan builder ask nothing while their stream is
  open and fall back to polling while it is not, or while the page is hidden. The plan
  builder keeps step cards, object entries and the robots' parts that show the same
  across renders (`KeyedChildren`), so a drag or click outlives a pushed change.
- **Moving the twin's furniture on the scene page.** A robot profile names the bodies
  of its environment a person may move with `movableBodies`, shell-style patterns of
  their link names. *Move furniture* beside *Build a plan* then highlights such a body
  under the pointer; it is dragged across the floor and turned with the bar's Turn
  buttons or Q and E, at once and in the page only. *Done* checks the whole new layout
  once: `cramera_bridge.plans.arranging` stands every moved body at its new pose in the
  twin and names, for each, whatever it runs into that it did not touch before. A layout
  with such a body is not kept; the page marks those bodies and says what each runs
  into, and *Discard changes* goes back to the kept layout. Nothing is kept while a plan
  runs. The plan builder keeps the `EnvironmentLayout` in `environment-layouts/` of its
  data directory, apart from the bundle, hands it to every demo, staging, validation
  and physics run as `DemoDocument.environmentLayout`, moves the profile's scene and
  template objects and its zones standing on a moved body along, draws it in its own
  3D view and takes back a passed validation; the scene page draws its objects on a
  moved table at their new place at once. *Reset layout* puts every body back; moves
  not kept are discarded when the page is left.
  Goal editors follow the moved furniture too: the plan builder hands their
  generators and routes `PlanBuilderServices.arranged()`, whose profile has the zones
  and the scene's objects where the furniture took them, and plugins read a kept
  layout with `PlanBuilderServices.environment_layout` (plugin API 1.3). A bundle cut
  from a moved environment, sharing its world frame and body names, is drawn with
  that environment's layout: `PlanScene.showEnvironment` moves the bodies the cut has
  and passes over the others.
