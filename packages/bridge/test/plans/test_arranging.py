"""
Checking a move of an environment's body in the twin: what it would run into, and the
objects standing on it moving along.
"""

from __future__ import annotations

import math

import pytest

from cramera_bridge.plans.arranging import ArrangementInspection
from cramera_protocol.arrangement import ArrangementOrder
from cramera_protocol.environment_layout import EnvironmentLayout, PlacedBody
from cramera_protocol.geometry import Pose
from cramera_protocol.plan_builder import (
    DemoDocument,
    PlanDocument,
    PlannedObject,
    PlannedRobot,
)

from ..dataset.bundles import FURNISHED_ROOM_BUNDLE

# %% fixtures


def standing(*, x: float, y: float, z: float = 0.0) -> Pose:
    """
    :return: A pose at the point, facing along x.
    """
    return Pose(x, y, z, 0.0, 0.0, 0.0, 1.0)


def twin(layout: EnvironmentLayout | None = None) -> DemoDocument:
    """
    :return: The furnished room with a PR2 standing 1.5 m behind the table, and the milk
        on the table.
    """
    return DemoDocument(
        plan=PlanDocument(
            name="twin",
            selected_robot="robot_1",
            robots=[
                PlannedRobot(
                    identifier="robot_1",
                    model="pr2",
                    label="PR2",
                    pose=standing(x=-1.5, y=0.0),
                )
            ],
            objects=[
                PlannedObject(
                    identifier="milk",
                    model="milk.stl",
                    pose=standing(x=1.0, y=0.0, z=0.85),
                )
            ],
        ),
        environment_directory=str(FURNISHED_ROOM_BUNDLE),
        environment_layout=layout,
    )


def checked(order: ArrangementOrder):
    """
    :return: The order's check.
    """
    return ArrangementInspection(order=order).check()


# %% checks


def test_a_table_moved_into_free_floor_runs_into_nothing_its_milk_moving_along():
    check = checked(
        ArrangementOrder(demo=twin(), body="Table__table", pose=standing(x=0.5, y=-0.7))
    )
    assert check.obstacles == []
    assert check.original.to_json() == pytest.approx(standing(x=0.5, y=-1.0).to_json())
    assert check.support.top == pytest.approx(0.8)


def test_a_table_moved_onto_the_robot_names_the_robot():
    check = checked(
        ArrangementOrder(
            demo=twin(), body="Table__table", pose=standing(x=-1.9, y=-1.0)
        )
    )
    assert check.obstacles == ["robot_1"]


def test_a_chair_moved_into_the_wall_names_the_wall_and_not_the_floor_it_stood_on():
    check = checked(
        ArrangementOrder(demo=twin(), body="Seat__chair", pose=standing(x=3.9, y=0.0))
    )
    assert check.obstacles == ["Wall__wall"]


def test_a_body_moved_before_keeps_the_bundles_place_as_its_original():
    layout = EnvironmentLayout(
        environment="furnished_room",
        bodies=[
            PlacedBody(
                body="Seat__chair",
                original=standing(x=3.0, y=0.0),
                pose=standing(x=2.5, y=2.0),
            )
        ],
    )
    turned = Pose(2.5, 2.5, 0.0, 0.0, 0.0, math.sin(0.25), math.cos(0.25))
    check = checked(
        ArrangementOrder(demo=twin(layout), body="Seat__chair", pose=turned)
    )
    assert check.obstacles == []
    assert check.original == standing(x=3.0, y=0.0)
