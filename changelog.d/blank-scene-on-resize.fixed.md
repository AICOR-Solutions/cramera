- **The 3D view no longer flickers when its size changes.** Entering full screen or
  resizing the window emptied the canvas, which the browser showed blank until the next
  animation frame; the view now draws itself anew at once (#193).
