"""
The one ``uv pip install`` call of the stack installation.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "install_stack.py"
"""
The script under test, which is no installed module.
"""

specification = importlib.util.spec_from_file_location("install_stack", SCRIPT)
install_stack = importlib.util.module_from_spec(specification)
sys.modules[specification.name] = install_stack
specification.loader.exec_module(install_stack)


def test_the_install_command_ignores_the_sources_of_the_packages(tmp_path):
    installation = install_stack.StackInstallation(
        environment=tmp_path / "environment", cram=None, uv="uv"
    )
    command = installation.install_command()
    assert command[:3] == ["uv", "pip", "install"]
    assert "--no-sources" in command
    assert command[-len(installation.requirements()) :] == installation.requirements()


def write_package(directory: Path, name: str, extra: str = "") -> Path:
    """
    :param directory: Where the package goes.
    :param name: Its distribution name.
    :param extra: More of its ``pyproject.toml``.
    :return: The directory.
    """
    module = directory / name.replace("-", "_")
    module.mkdir(parents=True)
    (module / "__init__.py").write_text("", encoding="utf-8")
    (directory / "pyproject.toml").write_text(
        '[build-system]\nrequires = ["setuptools>=61"]\n'
        'build-backend = "setuptools.build_meta"\n\n'
        f'[project]\nname = "{name}"\nversion = "1.0.0"\n' + extra,
        encoding="utf-8",
    )
    return directory


def dry_run(uv: str, python: Path, arguments: List[str]) -> subprocess.CompletedProcess:
    """
    :return: uv's dry run of installing the arguments into the interpreter's environment.
    """
    return subprocess.run(
        [uv, "pip", "install", "--dry-run", "--python", str(python)] + arguments,
        capture_output=True,
        text=True,
    )


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv")
def test_a_bridge_naming_another_cramera_source_installs_next_to_this_checkout(
    tmp_path,
):
    # As the CRAM workspace does: cramera-bridge asks for cramera, and its sources name
    # a commit of this repository; a path stands in for the git URL, so no network.
    uv = shutil.which("uv")
    checkout = write_package(tmp_path / "checkout", "cramera")
    pinned = write_package(tmp_path / "pinned", "cramera")
    bridge = write_package(
        tmp_path / "bridge",
        "cramera-bridge",
        'dependencies = ["cramera==1.0.0"]\n\n'
        f'[tool.uv.sources]\ncramera = {{ path = "{pinned}" }}\n',
    )
    subprocess.run([uv, "venv", "-q", str(tmp_path / "environment")], check=True)
    python = tmp_path / "environment" / "bin" / "python"
    editables = ["-e", str(checkout), "-e", str(bridge)]

    refused = dry_run(uv, python, editables)
    assert refused.returncode != 0
    assert "conflicting URLs" in refused.stderr

    # the flag install_command passes
    accepted = dry_run(uv, python, ["--no-sources"] + editables)
    assert accepted.returncode == 0, accepted.stderr
