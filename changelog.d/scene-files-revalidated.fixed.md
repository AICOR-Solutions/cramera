- **The scene page shown again reuses the files it loaded and continues where it
  was.** The pages of the top bar are pages of their own, and the viewer sent every
  answer with `Cache-Control: no-store`, so going from the scene to the plan builder
  and back downloaded every file of the bundle again. A file the viewer serves now
  carries its version, an `ETag` of its modification time and size, with
  `Cache-Control: no-cache`: the browser keeps it, asks again with that version, and a
  file that did not change is answered `304 Not Modified` without content. This holds
  for a bundle's files, the browser modules, the plugins' browser files, the logo and
  the plan builder's robot and object files. Pages, documents a route builds, the live
  relay's answers and the files of the live world and of a recording before it is
  saved stay `no-store`. A tab also remembers the scene it showed with its camera and
  selection in its session storage (`PageStorageKey.VIEW`), so the scene page opened
  from another page shows that scene again from the same view; following a live run
  forgets it. With a warehouse bundle of 816 files, the second visit sent 11 MB
  instead of 316 MB (#124).
