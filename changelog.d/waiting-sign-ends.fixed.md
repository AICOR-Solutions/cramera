- **The waiting sign ends wherever a page stops waiting.** The scene builder put a
  catalog it could not read, and the plan builder an error after its catalog arrived,
  into a line of their own below the page, while the status line kept turning on
  "Reading the catalog…" and the page's state stayed `loading`; both now say it in
  their status line and end the sign. Disconnecting in the Live panel while the page
  still waited for the publisher left "Waiting for the live publisher…" turning over
  the 3D view; the line now names the shown scene again. The scene builder shows the
  sign while a point cloud or scan uploads, until the server answers.
  `PageStatus.loadingFiles(name, done, total)` writes the "n of m files" line that the
  scene page, the laboratory page and the plan builder each spelled (#130).
