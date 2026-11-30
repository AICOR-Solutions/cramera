"""
Checking a move of an environment's body in the twin: what it would run into, and the
objects standing on it moving along.
"""

from __future__ import annotations

import math

import pytest

from cramera_bridge.plans.arranging import ArrangementInspection
from cramera_protocol.arrangement import ArrangementOrder, CheckedBody
from cramera_protocol.environment_layout import (
    BodyPose,
    EnvironmentLayout,
    PlacedBody,
)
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


def checked(demo: DemoDocument, **poses: Pose) -> dict[str, CheckedBody]:
    """
    :param demo: The twin.
    :param poses: The new pose of each moved body, by its name.
    :return: The check of each body, by its name.
    """
    order = ArrangementOrder(
        demo=demo,
        bodies=[BodyPose(body=body, pose=pose) for body, pose in poses.items()],
    )
    check = ArrangementInspection(order=order).check()
    assert [checked.body for checked in check.bodies] == list(poses)
    return {checked.body: checked for checked in check.bodies}


# %% checks


def test_a_table_moved_into_free_floor_runs_into_nothing_its_milk_moving_along():
    table = checked(twin(), Table__table=standing(x=0.5, y=-0.7))["Table__table"]
    assert table.obstacles == []
    assert table.original.to_json() == pytest.approx(standing(x=0.5, y=-1.0).to_json())
    assert table.support.top == pytest.approx(0.8)


def test_a_table_moved_onto_the_robot_names_the_robot():
    table = checked(twin(), Table__table=standing(x=-1.9, y=-1.0))["Table__table"]
    assert table.obstacles == ["robot_1"]


def test_a_chair_moved_into_the_wall_names_the_wall_and_not_the_floor_it_stood_on():
    chair = checked(twin(), Seat__chair=standing(x=3.9, y=0.0))["Seat__chair"]
    assert chair.obstacles == ["Wall__wall"]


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
    chair = checked(twin(layout), Seat__chair=turned)["Seat__chair"]
    assert chair.obstacles == []
    assert chair.original == standing(x=3.0, y=0.0)


# %% layouts of several bodies


def test_a_chair_moved_where_the_table_stands_runs_into_it():
    chair = checked(twin(), Seat__chair=standing(x=1.0, y=0.0))["Seat__chair"]
    assert chair.obstacles == ["Table__table"]


def test_a_chair_moved_where_the_table_stood_fits_once_the_table_moved_away():
    bodies = checked(
        twin(),
        Seat__chair=standing(x=1.0, y=0.0),
        Table__table=standing(x=0.5, y=-3.5),
    )
    assert [body.obstacles for body in bodies.values()] == [[], []]


def test_a_chair_and_a_table_moved_into_each_other_each_name_the_other():
    bodies = checked(
        twin(),
        Seat__chair=standing(x=3.2, y=0.5),
        Table__table=standing(x=2.5, y=-1.0),
    )
    assert bodies["Seat__chair"].obstacles == ["Table__table"]
    assert bodies["Table__table"].obstacles == ["Seat__chair"]
