"""
Detecting objects: the region a detection looks in, the references later steps make to
what it finds, and scans of the scene.
"""

from __future__ import annotations


from cramera_protocol.browser import BROWSER_ENUMERATIONS
from cramera_protocol.detection import (
    DetectionGrounding,
    InlineImageKey,
    RegionKind,
    SceneScanKey,
)

# %% regions


# %% references


# %% scans


def test_the_browser_reads_the_names_of_a_scan():
    assert {RegionKind, DetectionGrounding, SceneScanKey, InlineImageKey} <= set(
        BROWSER_ENUMERATIONS
    )
