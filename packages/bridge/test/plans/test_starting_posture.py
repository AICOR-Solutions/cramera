"""
The posture a plan's robot starts in: its arms parked, its neck in its default pose,
whatever park the neck declares, so the head turns only when the plan turns it (a
LookAt step, or a step that looks where it operates).
"""

from __future__ import annotations

import json

import pytest

from cramera_bridge.plans.demo import PlannedTaskDemo
from cramera_protocol.plan_builder import DemoDocument, PlanDocument
from semantic_digital_twin.datastructures.definitions import StaticJointState
from semantic_digital_twin.datastructures.joint_state import JointState
from semantic_digital_twin.datastructures.prefixed_name import PrefixedName
from semantic_digital_twin.robots.pr2 import PR2Neck
from semantic_digital_twin.robots.robot_parts import AbstractRobot

from ..dataset.bundles import DATASET

# %% the neck

PR2_PLAN = DATASET / "plans" / "pick_and_place.json"
"""
A PR2, whose neck turns its head, picking and placing an object.
"""

PARKED_HEAD_PAN = 0.4
"""
Where the neck parks the PR2's head pan joint in this test, away from its zero.
"""


def test_a_robot_starts_with_its_neck_in_its_default_pose(monkeypatch):
    original = PR2Neck.setup_joint_states

    def declaring_a_parked_state(neck: PR2Neck) -> list[JointState]:
        return [
            *original(neck),
            JointState.from_mapping(
                name=PrefixedName(name="parked", prefix=neck.name.name),
                mapping={neck.active_connections[0]: PARKED_HEAD_PAN},
                state_type=StaticJointState.PARK,
            ),
        ]

    monkeypatch.setattr(PR2Neck, "setup_joint_states", declaring_a_parked_state)
    plan = PlanDocument.from_json(json.loads(PR2_PLAN.read_text("utf-8")))

    world = PlannedTaskDemo.of_document(DemoDocument(plan=plan), port=0).build_world()

    heads = [
        neck.active_connections[0].position
        for robot in world.get_semantic_annotations_by_type(semantic_annotation_type=AbstractRobot)
        for neck in robot.all_necks
    ]
    assert heads == pytest.approx([0.0, 0.0])
