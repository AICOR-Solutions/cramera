# Working on cramera

See `README.md` for what the packages do and `docs/architecture.md` for how they fit
together.

## CRAM is reached through cramera-bridge only

`packages/bridge` (`cramera_bridge`) is the only package that imports the CRAM workspace:
`coraplex`, `cramph`, `semantic_digital_twin`, `giskardpy`, `krrood` (a namespace its
many `krrood-*` distributions share, `probabilistic_models` and `random_events`
included), `krrood_spatial_math`, `krrood_compute_resources`, `krrood_synchronization`,
`random_events_lib`, `segmind`, `robokudo`, `physics_simulators` and `experiments`, and
the `probabilistic_model` and `random_events` of older checkouts. When CRAM changes,
`cramera-bridge` is the only package that has to change with it.

Every other package, the plugins included, reaches CRAM through `cramera-bridge`'s API or
through the protocol (`cramera_protocol`):

- Do not add an `import` or `from ... import` of a CRAM package outside `packages/bridge`,
  in source or in tests, and not behind `TYPE_CHECKING` either.
- What a package outside `packages/bridge` needs from CRAM, such as a catalog of native
  actions, a world built from a plan or a plan run, is offered by `cramera-bridge` as data
  in the protocol's documents, or as a function of `cramera_bridge` that takes and returns
  such documents. Add it there; do not hand native CRAM objects across the boundary.
- A name CRAM defines, such as a status, an arm or an action field, crosses the boundary
  as the protocol's own name, translated inside `cramera-bridge` (as `PlanNodeStatus`
  translates coraplex's life cycle values), so a CRAM rename stays inside the package.
- Names a saved file or a check relies on are pinned in `cramera_bridge/names.py` to
  snake_case identifiers of the protocol's own: actions, robots, plan node kinds,
  semantic annotation (surface) types, enumerations and their members, and the fields
  of every action. When CRAM renames or moves a class, update its path there and keep
  its identifier; when it renames an enumeration member or an action field, add it to
  the entry's `renamed` or to `FIELD_RENAMES`. When CRAM adds an action, a robot or a
  surface type, pin it. `test/live/test_names.py` fails until the table follows CRAM.
  Labels shown to people and EQL queries follow CRAM's names by design.

Check a change with:

```bash
grep -rnE --exclude-dir=build "^\s*(from|import) (coraplex|cramph|semantic_digital_twin|giskardpy|krrood|krrood_spatial_math|krrood_compute_resources|krrood_synchronization|random_events_lib|segmind|robokudo|physics_simulators|experiments|probabilistic_model|random_events)\b" packages --include=*.py | grep -v "^packages/bridge/"
```

which lists nothing. `packages/bridge/test/test_cram_boundary.py` runs the same check in
the test suite and fails on any such import.

## Changelog entries go into `changelog.d/`

A pull request does not edit `CHANGELOG.md`: when every pull request adds its entry at
the top of the same section, every other open one conflicts after each merge. Add the
entry as a file of its own, `changelog.d/<name>.<section>.md` with the section `added`,
`fixed`, `changed` or `removed`, holding the bullets exactly as they go into
`CHANGELOG.md` (see `changelog.d/README.md`). After the merge, the changelog workflow
folds it into the release in progress. Check the entries with
`python scripts/fold_changelog.py --check`.
