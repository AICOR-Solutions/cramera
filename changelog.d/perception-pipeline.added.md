- **The Perception panel follows RoboKudo.** Two views stand behind a switch like the
  Knowledge panel's (`PanelViews`, which both share): *Steps*, the perception steps as
  before, and *Pipeline*, the behaviour tree of the RoboKudo pipeline running beside the
  live run. The tree slants its names so that none overlaps another at any zoom, colours
  each node by its status, draws sequences (→), fallbacks (?), parallels (⇉) and
  decorators (◇) in RoboKudo's shapes and lights up what each tick reaches; a node keeps
  how it finished until it runs again, and choosing it shows its policy and message.
  cramera-bridge follows it on `/robokudo/snapshots` and offers it as
  `Capability.PERCEPTION_PIPELINE`. The questions plugin's graph drawing (`GraphView`)
  moves into the viewer, where both use it (#192).
