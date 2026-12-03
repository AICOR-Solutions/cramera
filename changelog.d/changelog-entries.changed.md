- **Changelog entries are files of their own.** A pull request adds its entry as
  `changelog.d/<name>.<section>.md` instead of editing `CHANGELOG.md`, where every
  pull request added at the top of the same section, so after each merge every other
  open one conflicted. After a merge to main, the changelog workflow folds the entries
  into their sections of the release in progress with `scripts/fold_changelog.py` and
  commits the result. The format job checks a pull request's entries with `--check`
  and fails a pull request that edits `CHANGELOG.md`.
