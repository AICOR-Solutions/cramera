"""
The motion a validation shows while it runs: each step Tracy's validation grounds is
written to the order's motion file as soon as it is grounded, sampled at a few moments,
the robot's joints, where it stands and the objects the step carries; a failed step ends
where the robot stood when it failed.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from typing_extensions import List, Tuple

from cramera_bridge.plans.motion_preview import MOTION_FRAMES
from cramera_bridge.plans.objects import LIBRARY_VARIABLE
from cramera_bridge.plans.validating import PlanValidator
from cramera_protocol.plan_builder import DemoDocument, PlanDocument
from cramera_protocol.validation import (
    StepMotion,
    StepVerdict,
    ValidationOrder,
    ValidationReport,
)
from semantic_digital_twin.robots.tracy import Tracy

from .test_grounding import (
    CUBE_LIBRARY,
    LEFT_TRAY,
    OUT_OF_REACH,
    TRACY_PICK_AND_PLACE,
    with_red_cube_at,
)

pytestmark = pytest.mark.skipif(
    not Tracy.is_description_installed(),
    reason="iai_tracy_description is not installed",
)

RED_CUBE = "red_cube"
"""
The identity of the cube the plan picks and places.
"""

JOINT_TOLERANCE = 1e-3
"""
How far, in radians or metres, a joint may stand from where it stood before.
"""


@pytest.fixture(autouse=True)
def cube_library(monkeypatch) -> None:
    """
    Offer the cube library the plans' cubes come from.
    """
    monkeypatch.setenv(LIBRARY_VARIABLE, str(CUBE_LIBRARY))


@pytest.fixture
def pick_and_place() -> PlanDocument:
    """
    :return: The plan of Tracy picking the red cube with the arm that reaches it.
    """
    return PlanDocument.from_json(json.loads(TRACY_PICK_AND_PLACE.read_text("utf-8")))


def recorded(
    plan: PlanDocument, directory: Path
) -> Tuple[ValidationReport, List[StepMotion]]:
    """
    :param plan: A plan of Tracy's.
    :param directory: Where the motion file is written.
    :return: The plan's report, and the motions its validation wrote, in order.
    """
    motion_file = directory / "motion.jsonl"
    order = ValidationOrder(
        demo=DemoDocument(plan=plan, zones=[LEFT_TRAY]), motion_file=str(motion_file)
    )
    report = PlanValidator(order).validate()
    motions = [
        StepMotion.from_json(json.loads(line))
        for line in motion_file.read_text("utf-8").splitlines()
    ]
    return report, motions


def test_each_grounded_step_writes_its_sampled_motion(tmp_path, pick_and_place):
    report, motions = recorded(pick_and_place, tmp_path)

    assert [step.verdict for step in report.steps] == [StepVerdict.VALID] * 4
    assert [motion.step for motion in motions] == [step.step for step in report.steps]
    assert [motion.number for motion in motions] == [1, 2, 3, 4]
    [robot] = pick_and_place.robots
    assert {motion.robot for motion in motions} == {robot.identifier}
    assert not any(motion.failed for motion in motions)
    for motion in motions:
        assert 1 <= len(motion.frames) <= MOTION_FRAMES
        assert all(len(frame.positions) == len(motion.joints) for frame in motion.frames)
    _, pick, place, _ = motions
    assert not np.allclose(
        pick.frames[0].positions, pick.frames[-1].positions, atol=JOINT_TOLERANCE
    )
    assert RED_CUBE in place.frames[0].objects
    assert RED_CUBE in place.frames[-1].objects
    # each step starts where the step before it ended
    for before, after in zip(motions, motions[1:]):
        assert after.joints == before.joints
        np.testing.assert_allclose(
            after.frames[0].positions,
            before.frames[-1].positions,
            atol=JOINT_TOLERANCE,
        )


def test_a_failed_step_writes_where_the_robot_stood_and_nothing_after_it(
    tmp_path, pick_and_place
):
    report, motions = recorded(
        with_red_cube_at(pick_and_place, *OUT_OF_REACH), tmp_path
    )

    assert not report.passed
    assert [motion.step for motion in motions] == [
        step.step for step in report.steps[:2]
    ]
    assert [motion.failed for motion in motions] == [False, True]
    assert motions[1].frames
