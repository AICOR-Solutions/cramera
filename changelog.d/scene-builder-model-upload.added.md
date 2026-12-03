- **The scene builder uploads URDF and USD models.** Its drafts section has an Upload a
  model button for `.urdf`, `.usd`, `.usda`, `.usdc` and `.usdz` files. cramera-bridge
  reads the file with the world's parser for its format (CRAM's `URDFParser` or
  `USDParser`), writes the parsed world as a URDF with its meshes into the builder's
  `models` library root and the builder places it; uploading the same file again reuses
  it. A file the parser cannot read, or a model without a shape, is refused with what
  the parser reported, and without cramera-bridge the upload answers that it is
  unavailable.
