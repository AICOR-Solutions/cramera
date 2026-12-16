"""
The grasp a pick takes of a cube taken from above: Tracy's grippers close along the
cube's own x-axis, as they always have; a robot profile may have the hand close along
the cube's y-axis instead, as the Walker S2's hands need. Of a cube offering grasps from
its sides, a pick with one of Tracy's arms takes the grasp on that arm's side, or, where
the step prefers it, the grasp approached from that arm's side, along the direction from
it to the other arm.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import replace

import numpy as np
import pytest
from typing_extensions import Any, Dict, Optional

from coraplex.perception import WorldPerception
from cramera_bridge.holding import HeldObjects
from cramera_bridge.names import ENUM_NAMES
from cramera_bridge.plans.actions import ActionDiscovery
from cramera_bridge.plans.demo import PlannedTaskDemo
from cramera_bridge.plans.grasp_preference import (
    GRASP_PREFERENCE_FIELD,
    GraspPreference,
)
from cramera_bridge.plans.grounding import PlanGrounding
from cramera_bridge.plans.objects import LIBRARY_VARIABLE
from cramera_bridge.plans.site import RobotSite
from cramera_bridge.plans.steps import StepActions
from cramera_protocol.plan_builder import ActionFieldKind, DemoDocument, PlanDocument
from cramera_protocol.robot_profile import GraspClosingAxis
from krrood.entity_query_language.factories import an, entity
from semantic_digital_twin.grasping.grasp_candidates import GraspCandidate
from semantic_digital_twin.robots.tracy import Tracy

from ..dataset.bundles import DATASET

pytestmark = pytest.mark.skipif(
    not Tracy.is_description_installed(),
    reason="iai_tracy_description is not installed",
)

TRACY_TOWER = DATASET / "plans" / "tracy_tower.json"
"""
Tracy puts the red cube into the centre zone and stacks the yellow and the blue cube on
top of it.
"""

PICK_STEP = "step_2"
"""
The tower's pick of the red cube.
"""


@pytest.fixture(autouse=True)
def cube_library(monkeypatch) -> None:
    """
    Offer the cube library the plans' cubes come from.
    """
    monkeypatch.setenv(LIBRARY_VARIABLE, str(DATASET / "cube_library"))


def object_closing_axis(document: DemoDocument) -> np.ndarray:
    """
    :param document: A plan whose step :data:`PICK_STEP` picks a cube.
    :return: The axis the grasp of that pick closes along, in the cube's own frame.
    """
    cube_R_grasp = cube_T_grasp(document)[:3, :3]
    # a grasp pose's x-axis is its approach, its y-axis the direction it closes along
    return cube_R_grasp[:, 1]


def cube_T_grasp(
    document: DemoDocument, held_by_the_left_arm: Optional[str] = None
) -> np.ndarray:
    """
    :param document: A plan whose step :data:`PICK_STEP` picks a cube.
    :param held_by_the_left_arm: The identity of an object the left gripper holds
        before the pick, if any.
    :return: The grasp of that pick, in the cube's own frame, as a 4x4 matrix.
    """
    demo = PlannedTaskDemo.of_document(document, port=0)
    world = demo.build_world()
    context = demo.build_context(world)
    if held_by_the_left_arm is not None:
        tool_frame = context.robot.get_left_arm_if_specified().end_effector.tool_frame
        HeldObjects(world).hold({held_by_the_left_arm: str(tool_frame.name)})
    grounding = PlanGrounding(
        context=context,
        bodies=dict(demo.bodies),
        actions=demo.discovered_actions,
        perception=WorldPerception(),
        site=RobotSite.of_demo(document),
    )
    [pick] = [
        step
        for step in document.plan.performing_robot().steps
        if step.identifier == PICK_STEP
    ]
    arguments = grounding.arguments(pick)
    [grasp_field] = [
        field
        for field in arguments.action.schema.fields
        if field.name == "grasp"
    ]
    grasp = arguments.body(grasp_field, pick.values["grasp"])
    cube = grasp.graspable.root
    world = cube._world
    return world.transform(spatial_object=grasp.grasp_pose, target_frame=cube).to_np()


@pytest.fixture
def tower() -> PlanDocument:
    """
    :return: Tracy's tower plan.
    """
    return PlanDocument.from_json(json.loads(TRACY_TOWER.read_text("utf-8")))


def test_tracys_gripper_closes_along_the_cubes_x_axis(tower):
    closing = object_closing_axis(DemoDocument(plan=tower))

    assert np.abs(closing) == pytest.approx([1.0, 0.0, 0.0], abs=1e-6)


def test_a_profile_closing_its_hand_along_y_grasps_the_cube_along_its_y_axis(tower):
    closing = object_closing_axis(
        DemoDocument(plan=tower, grasp_closing_axis=GraspClosingAxis.Y)
    )

    assert np.abs(closing) == pytest.approx([0.0, 1.0, 0.0], abs=1e-6)


@pytest.fixture
def cubes_with_side_grasps(monkeypatch, tmp_path) -> None:
    """
    Offer the cube library with its cubes taken from any side rather than from above.
    """
    library = tmp_path / "cube_library"
    shutil.copytree(DATASET / "cube_library", library)
    for collection in library.rglob("collection.json"):
        entries = json.loads(collection.read_text("utf-8"))
        for entry in entries["objects"]:
            entry.pop("grasp", None)
        collection.write_text(json.dumps(entries), "utf-8")
    monkeypatch.setenv(LIBRARY_VARIABLE, str(library))


def tower_picking_with(tower: PlanDocument, arm: str) -> DemoDocument:
    """
    :param tower: Tracy's tower plan.
    :param arm: The arm its pick of the red cube names.
    :return: The plan, its pick of the red cube made with that arm.
    """
    [robot] = tower.robots
    steps = [
        replace(step, values={**step.values, "arm": arm})
        if step.identifier == PICK_STEP
        else step
        for step in robot.steps
    ]
    return DemoDocument(
        plan=replace(tower, robots=[replace(robot, steps=steps)])
    )


def test_each_of_tracys_arms_takes_a_cube_by_the_grasp_on_its_own_side(
    tower, cubes_with_side_grasps
):
    left = cube_T_grasp(tower_picking_with(tower, "left"))
    right = cube_T_grasp(tower_picking_with(tower, "right"))

    # a grasp pose's x-axis is its approach: the left arm, on the cube's positive y
    # side, comes in turned further towards negative y than the right arm does
    assert left[1, 0] < right[1, 0]


def test_a_pick_leaving_tracy_one_free_arm_takes_the_grasp_on_its_side(
    tower, cubes_with_side_grasps
):
    automatic = cube_T_grasp(
        tower_picking_with(tower, "automatic"), held_by_the_left_arm="blue_cube"
    )
    right = cube_T_grasp(tower_picking_with(tower, "right"))

    assert automatic == pytest.approx(right)


# %% the grasp a step prefers


def test_a_pick_offers_to_prefer_the_grasp_approached_from_the_arms_side():
    discovered = ActionDiscovery().discover().named("pick_up")

    [preference] = [
        offered
        for offered in discovered.schema.fields
        if offered.name == GRASP_PREFERENCE_FIELD
    ]

    assert preference.kind is ActionFieldKind.ENUM
    assert preference.members == [
        ENUM_NAMES.member_identifier(GraspPreference, member)
        for member in GraspPreference
    ]
    assert preference.default == ENUM_NAMES.member_identifier(
        GraspPreference, GraspPreference.CLOSEST
    )
    assert not preference.required


def picking_from_the_arms_side(tower: PlanDocument, arm: str) -> DemoDocument:
    """
    :param tower: Tracy's tower plan.
    :param arm: The arm its pick of the red cube names.
    :return: The plan, its pick of the red cube made with that arm and preferring the
        grasp approached from that arm's side.
    """
    document = tower_picking_with(tower, arm)
    [robot] = document.plan.robots
    preferred = ENUM_NAMES.member_identifier(
        GraspPreference, GraspPreference.FROM_THE_ARMS_SIDE
    )
    steps = [
        (
            replace(step, values={**step.values, GRASP_PREFERENCE_FIELD: preferred})
            if step.identifier == PICK_STEP
            else step
        )
        for step in robot.steps
    ]
    return replace(
        document, plan=replace(document.plan, robots=[replace(robot, steps=steps)])
    )


def pick_arguments(document: DemoDocument) -> Dict[str, Any]:
    """
    :param document: A plan whose step :data:`PICK_STEP` picks a cube.
    :return: The keyword arguments of that pick's action.
    """
    demo = PlannedTaskDemo.of_document(document, port=0)
    context = demo.build_context(demo.build_world())
    [pick] = [
        step
        for step in document.plan.performing_robot().steps
        if step.identifier == PICK_STEP
    ]
    return (
        StepActions(context, dict(demo.bodies), demo.discovered_actions)
        .arguments_of(pick)
        .arguments()
    )


@pytest.mark.parametrize(
    "arm, from_the_arms_side",
    [("left", [0.0, -1.0, 0.0]), ("right", [0.0, 1.0, 0.0])],
)
def test_a_pick_preferring_the_arms_side_tries_first_the_grasp_approached_from_it(
    tower, cubes_with_side_grasps, arm, from_the_arms_side
):
    """
    Of the cube's grasps from every side, the pick tries first the one approached most
    nearly from the arm towards the other arm: no more than half the spacing of the
    cube's grasps away from that direction.
    """
    arguments = pick_arguments(picking_from_the_arms_side(tower, arm))

    first, *_ = an(entity(arguments["grasp_candidate"])).tolist()

    world = first.graspable.root._world
    # a grasp pose's x-axis is its approach
    approach = world.transform(
        spatial_object=first.grasp_pose, target_frame=world.root
    ).to_np()[:3, 0]
    half_the_spacing = np.pi / first.graspable.grasp_candidate_count
    assert float(approach @ np.array(from_the_arms_side)) >= np.cos(half_the_spacing)


def test_a_pick_preferring_the_closest_grasp_is_given_that_one(tower):
    arguments = pick_arguments(tower_picking_with(tower, "left"))

    assert isinstance(arguments["grasp_candidate"], GraspCandidate)
