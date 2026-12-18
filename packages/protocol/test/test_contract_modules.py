"""
The modules that moved to cramtract stay importable under their old names.
"""

from __future__ import annotations

import ast
import importlib
import pkgutil
from pathlib import Path

import pytest
from typing_extensions import List

import cramtract.bundle

MOVED_MODULES = (
    "arrangement",
    "bundle",
    "detection",
    "document",
    "environment_layout",
    "exceptions",
    "geometry",
    "grounding",
    "laboratory.cabinet",
    "laboratory.layout",
    "live",
    "live_messages",
    "query_steps",
    "reach",
    "registry",
    "resolutions",
    "rights",
    "robot_task",
    "site",
    "timestamps",
    "validation",
    "version",
) + tuple(
    f"bundle.{module.name}"
    for module in pkgutil.iter_modules(cramtract.bundle.__path__)
)
"""
The modules of cramera_protocol that are cramtract's modules of the same name.
"""

MIXED_MODULES = (
    "plan_builder",
    "questions",
    "robot_profile",
    "stored_runs",
    "laboratory.runs",
)
"""
The modules of cramera_protocol that re-export cramtract's names next to their own.
"""


@pytest.mark.parametrize("name", MOVED_MODULES)
def test_a_moved_module_is_the_cramtract_module(name):
    assert importlib.import_module(
        f"cramera_protocol.{name}"
    ) is importlib.import_module(f"cramtract.{name}")


def test_a_bundle_module_is_the_same_by_every_way_of_importing_it():
    import cramera_protocol.bundle.scene
    from cramera_protocol.bundle import scene
    import cramtract.bundle.scene

    assert cramera_protocol.bundle.scene is scene is cramtract.bundle.scene


def defined_names(module) -> List[str]:
    """
    :param module: A module.
    :return: The names its own source defines at its top level.
    """
    names: List[str] = []
    for statement in ast.parse(Path(module.__file__).read_text("utf-8")).body:
        if isinstance(statement, (ast.ClassDef, ast.FunctionDef)):
            names.append(statement.name)
        elif isinstance(statement, ast.Assign):
            names += [t.id for t in statement.targets if isinstance(t, ast.Name)]
        elif isinstance(statement, ast.AnnAssign):
            names.append(statement.target.id)
    return names


@pytest.mark.parametrize("name", MIXED_MODULES)
def test_a_mixed_module_re_exports_every_name_of_cramtract(name):
    contract = importlib.import_module(f"cramtract.{name}")
    protocol = importlib.import_module(f"cramera_protocol.{name}")
    names = defined_names(contract)
    assert names
    assert all(
        getattr(protocol, member) is getattr(contract, member) for member in names
    )
