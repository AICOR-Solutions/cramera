- **A mesh named by its ROS package is shown live and recorded.** A demo that gives an
  object's mesh as a `package://` reference, as the HSR's MuJoCo demo gives its milk
  (`package://iai_objects/objects/milk.stl`), stopped `cramera-live` with `The mesh file
  'package:/iai_objects/objects/milk.stl' does not exist.`: the live objects, and the
  objects and models written into a bundle, read a mesh's filename as a path. They now
  find a mesh's file as CRAM does, through the mesh's `local_file`, and a missing mesh
  is named as the shape names it. The laboratory preview also keeps the license notices
  of a robot mesh's package when the mesh is named by its package (#162).
