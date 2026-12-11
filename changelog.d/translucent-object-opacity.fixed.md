- **A recorded bundle keeps the opacity of a shape's colour.** A free object with several
  shapes drawn in their colours was written as one OBJ mesh, which cannot hold an
  opacity, so every window and glass pane of a recorded lab showed as opaque. A body with
  a shape whose colour is translucent is now written as one binary glTF mesh, whose
  materials carry each shape's colour and blend where it is translucent (#172).
