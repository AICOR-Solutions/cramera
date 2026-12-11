- **The name of a recording to save is no longer wiped while it is typed.** The Live
  panel built its recording controls anew with every status it read, once a second, so
  the name field of an ended recording was replaced by an empty one about a second after
  a person started typing, and the run could hardly be saved. The controls are now built
  anew only when the recording's state changes, and the sentence about its frames is
  updated in place (#163).
