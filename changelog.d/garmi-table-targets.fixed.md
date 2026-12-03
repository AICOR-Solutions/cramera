- **The GARMI demo sets the bowl and the spoon down on the table.** Its targets were
  relative to the apartment and 0.8 high, so GARMI let go of the bowl 1.4 cm and of the
  spoon 4 cm above the table top. They had been moved 4 cm from CRAM's to follow the
  table, which stands 4.4 cm short of and 6 mm below where the apartment places it.
  That is iai_maps' doing, not MuJoCo's: its 7236dd8 moved the `apartment` body but not
  the frame that places the apartment's free bodies. The targets are now relative to
  `dining_table_0` as the world poses it, with the apartment's heading, and rest on its
  top, so they follow the table also once iai_maps poses both alike again. The scene
  tests check with CRAM's `SupportedBy` that the bowl rests on `counter_top` and that
  both objects rest on the table at their targets (#132).
