"""
Robot tasks: the identifiers a page address names a robot task with, kept by bundles,
their index entries, save requests and live publishers, and when a run was saved.
"""

from __future__ import annotations


from cramera_protocol.browser import BROWSER_ENUMERATIONS
from cramera_protocol.page import PageParameter
from cramera_protocol.robot_task import RobotTaskKey


def test_the_page_address_names_a_robot_task():
    assert [
        PageParameter.ROBOT.value,
        PageParameter.TASK.value,
        PageParameter.ENVIRONMENT.value,
    ] == ["robot", "task", "environment"]
    assert RobotTaskKey in BROWSER_ENUMERATIONS
