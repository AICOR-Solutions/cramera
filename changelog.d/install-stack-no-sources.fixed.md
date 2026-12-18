- **`scripts/install_stack.py` installs against CRAM main again.** CRAM main's
  `[tool.uv.sources]` installs `cramera` and `cramera-protocol` from a commit of this
  repository, which uv refused next to the editable checkout the script installs
  (`Requirements contain conflicting URLs for package cramera`); the script's
  `uv pip install` now passes `--no-sources`, so the checkout is the one installed and
  CRAM's workspace members still come from the CRAM checkout (#188).
