"""
GARMI carrying a bowl and a spoon across the apartment, run once with its queries
stepped, recorded and measured; skipped where the apartment's ROS package is not built.
"""

from __future__ import annotations

import itertools

import numpy as np
import pytest

from cramera.locations import DataLocations
from cramera_bridge.demos.garmi_apartment import (
    APARTMENT_PACKAGE,
    PLACE_TOLERANCE,
    TASK,
    GarmiApartmentEnvironment,
    SceneBody,
    demo,
)
from cramera_bridge.documents import DocumentFile
from cramera_bridge.exceptions import TaskFailed
from cramera_protocol.bundle.acceptance import AcceptanceMetrics
from cramera_protocol.bundle.files import BundleFile
from cramera_protocol.bundle.scene import SceneDescription
from cramera_protocol.query_steps import QuerySteps, StepPhase
from coraplex.robot_plans.actions.composite.transporting import TransportAction
from semantic_digital_twin.semantic_annotations.semantic_annotations import (
    Bowl,
    Drawer,
    Spoon,
)
from semantic_digital_twin.world import World
from semantic_digital_twin.world_description.world_entity import Body

packages = pytest.importorskip("ament_index_python.packages")

if APARTMENT_PACKAGE not in packages.get_packages_with_prefixes():
    pytest.skip(f"{APARTMENT_PACKAGE} is not built", allow_module_level=True)

RESTING_TOLERANCE = 0.001
"""
How far, in metres, an object resting on a surface may hover above it.
"""


def bounding_box_corners(body: Body, frame_T_body: np.ndarray) -> np.ndarray:
    """
    :param body: The body whose collision shapes are bounded.
    :param frame_T_body: Where the body is, in the frame the corners are wanted in.
    :return: The corners of the body's bounding box there, one per row.
    """
    box = body.collision.bounding_box_collection_in_frame(
        reference_frame=body
    ).bounding_box()
    corners = np.array(
        [
            [x, y, z, 1.0]
            for x, y, z in itertools.product(
                (box.min_x, box.max_x), (box.min_y, box.max_y), (box.min_z, box.max_z)
            )
        ]
    )
    return (frame_T_body @ corners.T).T[:, :3]


def height_above(surface: Body, corners: np.ndarray) -> float:
    """
    :param surface: The body an object rests on, whose z-axis points up.
    :param corners: The corners of the object's bounding box in the surface's frame.
    :return: How far the object's lowest point is above the top of the surface's
        collision shapes beneath it.
    """
    boxes = surface.collision.bounding_box_collection_in_frame(
        reference_frame=surface
    ).bounding_boxes
    tops = []
    for x, y, _ in corners:
        beneath = [
            box.max_z
            for box in boxes
            if box.min_x <= x <= box.max_x and box.min_y <= y <= box.max_y
        ]
        assert beneath, f"({x:.3f}, {y:.3f}) is not over the {surface.name.name}"
        tops.append(max(beneath))
    return float(corners[:, 2].min() - max(tops))


# %% fixtures


@pytest.fixture(scope="module")
def garmi_run(tmp_path_factory):
    """
    :return: The demo after one run stepping through its queries without holding, and
        the bundle it saved.
    """
    data = tmp_path_factory.mktemp("garmi")
    task = demo()
    task.locations = DataLocations(data=data, shared_scenes=None)
    task.port = 0
    task.step_queries = True
    task.holds_at_queries = False
    saved = task.run()
    return task, task.locations.local_scenes / saved.scene


@pytest.fixture(scope="module")
def apartment() -> World:
    """
    :return: The apartment with the bowl and the spoon, and no robot.
    """
    return GarmiApartmentEnvironment().create_world()


# %% the scene


def test_the_bowl_stands_on_the_counter_and_the_spoon_lies_in_its_drawer(apartment):
    bowl = apartment.get_body_by_name(SceneBody.BOWL)
    spoon = apartment.get_body_by_name(SceneBody.SPOON)
    counter = apartment.get_body_by_name(SceneBody.COUNTER)
    corners = bounding_box_corners(
        bowl, apartment.compute_forward_kinematics_np(counter, bowl)
    )
    assert 0.0 <= height_above(counter, corners) <= RESTING_TOLERANCE
    assert spoon.parent_connection.parent.name.name == SceneBody.SPOON_DRAWER
    assert apartment.get_semantic_annotations_by_type(Bowl)
    assert apartment.get_semantic_annotations_by_type(Spoon)


def test_both_targets_lie_on_the_table(apartment):
    table = apartment.get_body_by_name(SceneBody.TABLE)
    for name, target in demo().targets.items():
        corners = bounding_box_corners(
            apartment.get_body_by_name(name), target.transform.to_np()
        )
        assert 0.0 <= height_above(table, corners) <= RESTING_TOLERANCE, name


def test_the_furniture_is_annotated(apartment):
    assert apartment.get_semantic_annotations_by_type(Drawer)


def test_the_apartment_can_be_added_to_another_world():
    world = World.create_with_root_body()
    GarmiApartmentEnvironment().populate(world)
    assert world.get_body_by_name(SceneBody.SPOON_DRAWER) is not None
    assert world.get_semantic_annotations_by_type(Bowl)


def test_objects_far_from_the_table_fail_the_task():
    task = demo()
    world = task.build_world()
    with pytest.raises(TaskFailed):
        task.measure(task.build_context(world))


# %% the run


def test_both_objects_end_on_the_table(garmi_run):
    _, bundle = garmi_run
    metrics = DocumentFile(bundle / BundleFile.ACCEPTANCE_METRICS).read(
        AcceptanceMetrics
    )
    scene = DocumentFile(bundle / BundleFile.SCENE).read(SceneDescription)
    assert scene.task == TASK
    assert set(metrics.measurements) == {"bowlPlaceError", "spoonPlaceError"}
    assert all(error <= PLACE_TOLERANCE for error in metrics.measurements.values())


def test_the_run_steps_through_its_lookups_and_its_groundings(garmi_run):
    _, bundle = garmi_run
    scene = DocumentFile(bundle / BundleFile.SCENE).read(SceneDescription)
    steps = DocumentFile(bundle / scene.query_steps).read(QuerySteps).steps
    lookups = [step for step in steps if step.phase is not StepPhase.RESOLUTION]
    groundings = [step for step in steps if step.phase is StepPhase.RESOLUTION]
    assert [step.caller.function for step in lookups] == [
        "GarmiApartmentDemo.the_robot",
        "GarmiApartmentDemo.the_bowl",
        "GarmiApartmentDemo.the_spoon",
    ]
    assert len(groundings) >= 4
    assert all(step.generates and step.answers for step in groundings)
    assert {step.during for step in groundings} == {TransportAction.__name__}
