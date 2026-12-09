"""
How the bridge reaches a real robot: what the robot's description says of its drivers,
and what the robot profile adds, such as the Giskard a run starts.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("rclpy")

from cramera_bridge.exceptions import RealRobotNotDescribed
from cramera_bridge.real_robot import (
    ArmCommand,
    GiskardChoice,
    GiskardScript,
    PreflightCheck,
    PreflightReport,
    RealRobotVariable,
    RequirementKind,
)
from cramera_bridge.real_robot_interface import RealRobotInterface
from cramera_protocol.robot_profile import (
    ArmCommandTopicKey,
    RealRobotSettingsKey,
    RobotProfileKey,
    RobotProfileVariable,
)
from semantic_digital_twin.robots.tracy import (
    TracyParallelGripperCommandTopic,
    TracyTopic,
    TracyVelocityCommandTopic,
)

COMMANDING = "giskard_scripts.tracy_like_velocity"
SIMULATING = "giskard_scripts.tracy_like_standalone"

REAL_ROBOT = {
    RealRobotSettingsKey.COMMANDING_GISKARD: COMMANDING,
    RealRobotSettingsKey.SIMULATING_GISKARD: SIMULATING,
    RealRobotSettingsKey.VELOCITY_COMMAND_TOPICS: [
        {
            ArmCommandTopicKey.ARM: "left",
            ArmCommandTopicKey.TOPIC: TracyVelocityCommandTopic.LEFT_ARM.value,
        },
        {
            ArmCommandTopicKey.ARM: "right",
            ArmCommandTopicKey.TOPIC: TracyVelocityCommandTopic.RIGHT_ARM.value,
        },
    ],
    RealRobotSettingsKey.CAMERA_TOPICS: ["/camera/color/image_raw"],
    RealRobotSettingsKey.GUIDE: "the site's guide to the real robot",
}


def profile_file(directory: Path, **settings) -> Path:
    """
    :param directory: Where the profile is written.
    :param settings: Keys of the profile besides the robot and its label.
    :return: A profile of Tracy.
    """
    path = directory / "profile.json"
    path.write_text(
        json.dumps(
            {RobotProfileKey.ROBOT: "tracy", RobotProfileKey.LABEL: "Tracy", **settings}
        )
    )
    return path


def environment_of(path: Path, **variables: str) -> dict[str, str]:
    """
    :param path: A profile file.
    :param variables: Further environment variables.
    :return: The environment of a deployment configured with the profile.
    """
    return {RobotProfileVariable.PROFILE.value: str(path), **variables}


@pytest.fixture(scope="module")
def tracy(tmp_path_factory) -> RealRobotInterface:
    """
    :return: How a deployment reaches Tracy, from her description and a profile.
    """
    path = profile_file(
        tmp_path_factory.mktemp("profile"), **{RobotProfileKey.REAL_ROBOT: REAL_ROBOT}
    )
    return RealRobotInterface.configured(environment_of(path))


# %% what the robot's description says


def test_the_joint_state_topics_are_those_the_robot_s_arms_publish_on(tracy):
    assert tracy.joint_state_topics == (
        TracyTopic.LEFT_ARM_JOINT_STATES.value,
        TracyTopic.RIGHT_ARM_JOINT_STATES.value,
    )


def test_the_gripper_action_servers_are_those_the_robot_s_grippers_name(tracy):
    assert tracy.gripper_action_servers == tuple(
        topic.value for topic in TracyParallelGripperCommandTopic
    )


def test_a_robot_whose_grippers_serve_no_actions_names_no_gripper_server(tmp_path):
    path = tmp_path / "profile.json"
    path.write_text(
        json.dumps(
            {
                RobotProfileKey.ROBOT: "franka_mobile_fr3_duo",
                RobotProfileKey.LABEL: "Franka Mobile FR3 Duo",
                RobotProfileKey.REAL_ROBOT: {
                    RealRobotSettingsKey.COMMANDING_GISKARD: COMMANDING,
                },
            }
        )
    )

    interface = RealRobotInterface.configured(environment_of(path))

    assert interface.gripper_action_servers == ()


def test_each_arm_is_commanded_as_many_velocities_as_it_has_joints(tracy):
    assert tracy.arm_commands == (
        ArmCommand(topic=TracyVelocityCommandTopic.LEFT_ARM.value, joints=6),
        ArmCommand(topic=TracyVelocityCommandTopic.RIGHT_ARM.value, joints=6),
    )


# %% what the profile adds


def test_the_camera_topics_and_the_guide_are_the_profile_s(tracy):
    assert tracy.camera_topics == ("/camera/color/image_raw",)
    assert tracy.guide == "the site's guide to the real robot"


def test_a_run_starts_the_giskard_commanding_the_robot_unless_told_otherwise(tracy):
    assert tracy.giskard(GiskardChoice.from_environment({})) == GiskardScript(
        module=COMMANDING, commands_the_real_robot=True
    )


def test_a_rehearsal_starts_the_giskard_simulating_the_arms(tracy):
    choice = GiskardChoice.from_environment(
        {RealRobotVariable.GISKARD.value: GiskardChoice.SIMULATING.value}
    )
    assert tracy.giskard(choice) == GiskardScript(
        module=SIMULATING, commands_the_real_robot=False
    )


def test_a_rehearsal_without_a_simulating_giskard_is_refused(tmp_path):
    settings = {**REAL_ROBOT}
    del settings[RealRobotSettingsKey.SIMULATING_GISKARD]
    path = profile_file(tmp_path, **{RobotProfileKey.REAL_ROBOT: settings})
    interface = RealRobotInterface.configured(environment_of(path))
    with pytest.raises(RealRobotNotDescribed, match="simulat"):
        interface.giskard(GiskardChoice.SIMULATING)


def test_the_preflight_checks_what_the_interface_names(tracy):
    preflight = tracy.preflight(GiskardChoice.COMMANDING)
    assert preflight.giskard_script.module == COMMANDING
    assert preflight.joint_state_topics == tracy.joint_state_topics
    assert preflight.gripper_action_servers == tracy.gripper_action_servers
    assert preflight.camera_topics == tracy.camera_topics


def test_a_refusal_sends_a_person_to_the_profile_s_guide(tracy):
    report = PreflightReport(
        [PreflightCheck(RequirementKind.JOINT_STATES, "left_arm/joint_states", False)]
    )
    refusal = report.refusal(tracy.guide)
    assert "the site's guide to the real robot" in refusal
    assert "aicor" not in refusal


# %% what is not described


def test_a_deployment_without_a_profile_reaches_no_real_robot():
    with pytest.raises(RealRobotNotDescribed, match="profile"):
        RealRobotInterface.configured({})


def test_a_profile_without_a_real_robot_reaches_none(tmp_path):
    with pytest.raises(RealRobotNotDescribed, match="realRobot"):
        RealRobotInterface.configured(environment_of(profile_file(tmp_path)))


def test_a_command_topic_of_an_arm_the_robot_lacks_is_refused(tmp_path):
    settings = {
        **REAL_ROBOT,
        RealRobotSettingsKey.VELOCITY_COMMAND_TOPICS: [
            {ArmCommandTopicKey.ARM: "both", ArmCommandTopicKey.TOPIC: "both/commands"}
        ],
    }
    path = profile_file(tmp_path, **{RobotProfileKey.REAL_ROBOT: settings})
    with pytest.raises(RealRobotNotDescribed, match="both"):
        RealRobotInterface.configured(environment_of(path))
