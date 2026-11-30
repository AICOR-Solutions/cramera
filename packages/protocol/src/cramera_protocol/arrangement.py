"""
Checking a move of an environment's body before it is kept: the bridge stands the body
at its new pose in the twin and names everything it would then run into that it did not
touch before.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from cramera_protocol.document import JsonDocument, document_field
from cramera_protocol.environment_layout import Support
from cramera_protocol.geometry import Pose
from cramera_protocol.plan_builder import DemoDocument

# %% orders


class ArrangementOrderKey(StrEnum):
    """
    The keys of a move the bridge checks.
    """

    DEMO = "demo"
    """
    The twin the body is moved in.
    """

    BODY = "body"
    """
    The moved body.
    """

    POSE = "pose"
    """
    Where it is to stand.
    """


@dataclass(kw_only=True)
class ArrangementOrder(JsonDocument):
    """
    A move of an environment's body the bridge checks: the demo's world as its layout
    has it now, and the body's new pose.
    """

    demo: DemoDocument = document_field(ArrangementOrderKey.DEMO)
    """
    The twin, its environment laid out as it is now, with its robots and objects.
    """

    body: str = document_field(ArrangementOrderKey.BODY)
    """
    The body's link name in the environment bundle.
    """

    pose: Pose = document_field(ArrangementOrderKey.POSE)
    """
    Where the body's frame is to stand, in world coordinates.
    """


# %% answers


class ArrangementCheckKey(StrEnum):
    """
    The keys of a checked move.
    """

    BODY = "body"
    """
    The moved body.
    """

    ORIGINAL = "original"
    """
    Where the bundle places it.
    """

    SUPPORT = "support"
    """
    Its top where the bundle places it.
    """

    OBSTACLES = "obstacles"
    """
    What it would run into.
    """


@dataclass(kw_only=True)
class ArrangementCheck(JsonDocument):
    """
    How a move of an environment's body was checked.
    """

    body: str = document_field(ArrangementCheckKey.BODY)
    """
    The body's link name.
    """

    original: Pose = document_field(ArrangementCheckKey.ORIGINAL)
    """
    Where the environment bundle places the body's frame, in world coordinates.
    """

    support: Support | None = document_field(ArrangementCheckKey.SUPPORT, default=None)
    """
    The body's top where the bundle places it, or None for a body without collision
    geometry.
    """

    obstacles: list[str] = document_field(
        ArrangementCheckKey.OBSTACLES, default_factory=list
    )
    """
    What the body would run into at its new pose and did not touch before, each once,
    a robot by its plan identity, an object by its identity, another body by its name.
    The move is kept only when there is none.
    """
