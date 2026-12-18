"""
How a deployment configures its robot profile: the environment variables naming the
profile and whether the real robot is attached.

The profile itself (which robot plans start with, the environment it stands in, the
skills people compose plans from and the plans they start from) is part of the contract
with CRAM and lives in :mod:`cramtract.robot_profile`; it is re-exported here so
existing imports keep working.

A deployment names its profile with :attr:`RobotProfileVariable.PROFILE`; without one
the plan builder offers every robot and action of the CRAM workspace.
"""

from __future__ import annotations

from enum import StrEnum

from cramtract.robot_profile import (
    PROFILE_FORMAT_VERSION,
    ExecutorKind,
    BaseInPhysics,
    CameraMount,
    RobotSync,
    GraspClosingAxis,
    SkillKey,
    Skill,
    ZoneKey,
    Zone,
    ArmWorkspaceKey,
    ArmWorkspace,
    SafetyLimitsKey,
    SafetyLimits,
    PerceptionSettingsKey,
    RuntimeCheck,
    PerceptionSettings,
    ArmCommandTopicKey,
    ArmCommandTopic,
    RealRobotSettingsKey,
    RealRobotSettings,
    RobotProfileKey,
    RobotProfile,
)


class RobotProfileVariable(StrEnum):
    """
    The environment variables a deployment configures the profile with.
    """

    PROFILE = "CRAMERA_ROBOT_PROFILE"
    """
    The path of the robot profile's JSON file.
    """

    CONNECTION = "CRAMERA_ROBOT_CONNECTION"
    """
    Whether the deployment is attached to the real robot, a :class:`RobotConnection`
    value; simulated when it is not set.
    """

    UNVALIDATED_REAL_RUNS = "CRAMERA_UNVALIDATED_REAL_RUNS"
    """
    Set to ``1``, developer mode may run unvalidated plans on the real robot.

    Dangerous:
    only workspace boxes, velocity limits and collision avoidance still hold.
    """


class RobotConnection(StrEnum):
    """
    What a deployment's robot is: the real one, or only its simulation.
    """

    SIMULATED = "simulated"
    """
    No real robot is attached: scans and validations look at the profile's simulated
    scene, and no run executes on the real robot.
    """

    REAL = "real"
    """
    The real robot is attached: scans and validations ask its own perception, a
    validation starts from the joint positions it reports, and the robot run mode
    executes on it.
    """
