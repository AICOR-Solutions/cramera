- **A body of textured mesh parts keeps each part's texture.** Mesh files that carry
  their own texture were combined into one OBJ, which holds a single image, so every
  part's texture was packed into it and its texture coordinates rescaled: a texture
  repeating across a face came out squeezed, as on the photo-textured CICICA floor.
  Such a body is now written as a binary glTF with one part per shape, each keeping
  its texture and coordinates. (#136)
