"""
Where a person moved the furniture of an environment: the layout's document, which
bodies may move, and how the objects standing on a moved body move along.
"""

from __future__ import annotations

import math


from cramera_protocol.environment_layout import EnvironmentLayout, PlacedBody, Support
from cramera_protocol.geometry import FloorRectangle, Pose
from cramera_protocol.plan_builder import PlanBuilderCatalog

# %% fixtures


def turned_about_z(*, x: float, y: float, z: float, angle: float) -> Pose:
    """
    :return: A pose at the point, turned about the vertical by the angle in radians.
    """
    return Pose(x, y, z, 0.0, 0.0, math.sin(angle / 2), math.cos(angle / 2))


def moved_table() -> PlacedBody:
    """
    :return: A table whose top covers 1 m by 2 m around (1, 0) at 0.8 m, moved 0.5 m
        along x and turned a quarter turn about its own frame at (0.5, -1).
    """
    return PlacedBody(
        body="Table__table_1",
        original=turned_about_z(x=0.5, y=-1.0, z=0.0, angle=0.0),
        pose=turned_about_z(x=1.0, y=-1.0, z=0.0, angle=math.pi / 2),
        support=Support(
            area=FloorRectangle(min_x=0.5, max_x=1.5, min_y=-1.0, max_y=1.0), top=0.8
        ),
    )


# %% documents


def test_the_catalog_lists_the_layouts():
    layout = EnvironmentLayout(environment="lab", bodies=[moved_table()])
    catalog = PlanBuilderCatalog(live_url="http://localhost:1", layouts=[layout])
    assert PlanBuilderCatalog.from_json(catalog.to_json()).layouts == [layout]


# %% movable bodies


# %% objects moving along
