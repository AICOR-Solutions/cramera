- **The viewer's `/info` poll no longer slows the plan it watches tenfold.** The live
  publisher built the version it reports from the metadata of every installed
  distribution, 0.38 s of parsing under the GIL in a CRAM environment with 650 of them,
  on each of the viewer's polls every second, so a plan in the publishing process ran
  about ten times slower while the viewer was connected. The publisher asks for its own
  distribution only, and once: the version cannot change while the process runs (#121).
