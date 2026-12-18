"""
The authored laboratory as scene bundles describe it.
"""

from __future__ import annotations


from cramera_protocol.browser import BROWSER_ENUMERATIONS
from cramera_protocol.laboratory.layout import (
    BenchKey,
    InstrumentKey,
    LaboratorySceneKey,
)

# %% bench


# %% instruments


# %% rights


# %% values


def test_the_browser_reads_the_laboratory_keys():
    assert {LaboratorySceneKey, BenchKey, InstrumentKey} <= set(BROWSER_ENUMERATIONS)


def test_every_enumeration_the_browser_reads_has_its_own_name():
    names = [enumeration.__name__ for enumeration in BROWSER_ENUMERATIONS]
    assert len(names) == len(set(names))


# %% semantics
