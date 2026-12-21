- **A detect step shows what RoboKudo saw and found.** Under each step the Perception
  panel shows two of RoboKudo's images: its input, the image of the `ImagePreprocessor`,
  and its result, the image published last after it. RoboKudo publishes them after it
  has answered, so `RoboKudoImageListener` gives each to the step that ran at its stamp,
  which needs a RoboKudo that stamps its images. A live plan takes them in late; a
  recording holds what arrived until it was saved (#191).
