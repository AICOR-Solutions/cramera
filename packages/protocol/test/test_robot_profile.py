"""
The robot profile a deployment configures the plan builder with.
"""

from __future__ import annotations


from cramera_protocol.browser import BROWSER_ENUMERATIONS
from cramera_protocol.geometry import FloorRectangle
from cramera_protocol.robot_profile import (
    ExecutorKind,
    PerceptionSettingsKey,
    RobotProfile,
    RobotProfileKey,
    RobotSync,
    RuntimeCheck,
    Zone,
    ZoneKey,
)

# %% reading


def test_the_browser_reads_the_profile_keys():
    assert RobotProfileKey in BROWSER_ENUMERATIONS


# %% executors


def test_the_browser_reads_the_executor_kinds():
    assert ExecutorKind in BROWSER_ENUMERATIONS


# %% zones


def test_a_profile_names_its_zones_on_the_robots_table():
    profile = RobotProfile.from_json(
        {
            RobotProfileKey.ROBOT: "tracy",
            RobotProfileKey.LABEL: "Tracy",
            RobotProfileKey.ZONES: [
                {
                    ZoneKey.IDENTIFIER: "left_tray",
                    ZoneKey.LABEL: "Left tray",
                    ZoneKey.AREA: {"minX": 0.6, "maxX": 0.8, "minY": 0.3, "maxY": 0.5},
                }
            ],
        }
    )
    assert profile.zone_named("left_tray") == Zone(
        identifier="left_tray",
        label="Left tray",
        area=FloorRectangle(min_x=0.6, max_x=0.8, min_y=0.3, max_y=0.5),
    )
    assert profile.zone_named("right_tray") is None
    assert RobotProfile.from_json(profile.to_json()) == profile
    assert ZoneKey in BROWSER_ENUMERATIONS


# %% safety limits


# %% the real robot


# %% perception


def test_the_browser_reads_how_strictly_a_run_checks_what_it_perceives():
    assert {PerceptionSettingsKey, RuntimeCheck} <= set(BROWSER_ENUMERATIONS)


# %% grasping


# %% syncing with the real world


def test_the_browser_reads_how_a_robot_syncs():
    assert RobotSync in BROWSER_ENUMERATIONS
