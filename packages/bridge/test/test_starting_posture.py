"""
The posture every robot starts a run in: its arms and its torso parked, where they
declare a parked state.
"""

from __future__ import annotations

import pytest

from cramera_bridge.execution import StartingPosture
from semantic_digital_twin.datastructures.definitions import StaticJointState
from semantic_digital_twin.robots.franka_mobile_fr3_duo import FrankaMobileFR3Duo
from semantic_digital_twin.specifications.robots import RobotSpecification
from semantic_digital_twin.world import World

# %% a robot whose arms and torso park


@pytest.fixture(scope="module")
def robot_with_a_parking_torso() -> FrankaMobileFR3Duo:
    """
    :return: A robot whose torso declares a parked state, a lifting spine, standing in
        its description's zero posture.
    """
    if not FrankaMobileFR3Duo.is_description_installed():
        pytest.skip("franka_description is not installed")
    world = World.create_with_root_body(root_body_name="map")
    return RobotSpecification(semantic_annotation_type=FrankaMobileFR3Duo).spawn(world=world)


def test_a_run_starts_with_the_arms_and_the_torso_parked(robot_with_a_parking_torso):
    robot = robot_with_a_parking_torso
    world = robot._world

    StartingPosture().apply(world)

    parts = [*robot.all_arms, robot.get_torso_if_specified()]
    for part in parts:
        parked = part.get_joint_state_by_type(state_type=StaticJointState.PARK)
        for connection, position in zip(parked.connections, parked.target_values):
            assert float(connection.position) == pytest.approx(position)
