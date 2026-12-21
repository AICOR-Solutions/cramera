- **A detect step shows what RoboKudo saw and found.** Under each step the Perception
  panel shows two of RoboKudo's images: its input, the image of the `ImagePreprocessor`,
  and its result, the image published last after it. RoboKudo publishes them after it
  has answered, so `RoboKudoImageListener` gives each to the step that ran at its stamp,
  and a live plan takes it in late; a recording holds what arrived until it was saved.
  Images labelled `8UC1`, `8UC3` or `8UC4` are read as well (#191).
