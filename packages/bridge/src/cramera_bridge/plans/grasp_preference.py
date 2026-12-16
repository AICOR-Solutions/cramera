"""
Which of an object's grasps a step taking a grasp of it prefers, offered beside the
action's grasp field as :data:`GRASP_PREFERENCE_FIELD`.
"""

from __future__ import annotations

from enum import Enum, auto


class GraspPreference(Enum):
    """
    The grasps a step taking a grasp of an object prefers; the names are those plans are
    saved with.
    """

    CLOSEST = auto()
    """
    The one grasp closest to the shoulder of the arm taking it, or to the robot while
    its arm is left open, approached most directly from there.
    """

    FROM_THE_ARMS_SIDE = auto()
    """
    The grasps approached most nearly along the direction from the arm taking it to the
    robot's other arm, tried in that order until one succeeds, see
    :class:`~coraplex.querying.grasp_side.GraspsFromTheArmsSide`.
    """


GRASP_PREFERENCE_FIELD = "grasp_preference"
"""
The identifier of the field an action taking a grasp offers its
:class:`GraspPreference` by; no field of the action itself.
"""
