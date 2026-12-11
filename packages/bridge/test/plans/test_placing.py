"""
Putting an object down where the plan only finds out once it is grounded: into a named
zone of the robot profile, on top of another object, plain or found by a detection, at
a marker dragged across the scene, or into a container; and what Tracy's arms reach at
most, the quick check a marker gets while it is dragged.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import replace

import numpy as np
import pytest

from coraplex.perception import WorldPerception
from coraplex.plans.expected_positions import BodiesWhereExpected
from coraplex.robot_plans.actions.core.misc import DetectAction
from cramera_bridge.exceptions import NotAContainer, UnknownZone
from cramera_bridge.plans.containers import ContainerInterior, turn_about_z
from cramera_bridge.plans.object_bodies import ObjectBodies
from cramera.locations import DataLocations

from cramera_bridge.documents import DocumentFile
from cramera_bridge.plans.command import PlanDemoCommand
from cramera_bridge.plans.demo import (
    MEASUREMENT_SEPARATOR,
    PLACED_POSITION,
    PLACEMENT_ERROR,
    PlannedTaskDemo,
)
from cramera_bridge.plans.grounding import GroundedStep, PlanGrounding
from cramera_bridge.plans.objects import LIBRARY_VARIABLE
from cramera_bridge.plans.placing import (
    ObjectExtent,
    PlacingTargets,
    lowest_lift_outside,
    turn_between,
)
from cramera_bridge.plans.reaching import RobotReachMeasure
from cramera_bridge.plans.regions import RegionBoxes
from cramera_bridge.plans.site import RobotSite
from cramera_bridge.plans.step_run import AttemptProgress, ScheduledStep, StepRun
from cramera_bridge.plans.validating import PlanValidator
from cramera_bridge.plans.world import PlannedObjects
from cramera_protocol.detection import DetectionRegion, RegionKind
from cramera_protocol.geometry import FloorRectangle, Pose, Vector3
from cramera_protocol.bundle.acceptance import AcceptanceMetrics
from cramera_protocol.bundle.files import BundleFile
from cramera_protocol.plan_builder import (
    DemoDocument,
    DemoOption,
    Destination,
    PlacementMode,
    PlanDocument,
    PlannedObject,
    PlanStep,
)
from cramera_protocol.reach import ReachRequest
from cramera_protocol.viewer import EnvironmentVariable
from cramera_protocol.robot_profile import Zone
from cramera_protocol.validation import (
    StepFailureReason,
    StepVerdict,
    ValidationOrder,
)
from krrood_spatial_math.spatial_types import (
    HomogeneousTransformationMatrix3Dimensional,
)
from semantic_digital_twin.robots.robotiq_85_gripper import Robotiq85Gripper
from semantic_digital_twin.robots.tracy import Tracy
from semantic_digital_twin.semantic_annotations.semantic_annotations import Table
from semantic_digital_twin.specifications.kinematic_structure_entities import (
    BodySpecification,
)
from semantic_digital_twin.world_description.geometry import Scale

from ..dataset.bundles import DATASET

pytestmark = pytest.mark.skipif(
    not Tracy.is_description_installed(),
    reason="iai_tracy_description is not installed",
)

CUBE_LIBRARY = DATASET / "cube_library"
"""
A red, a yellow and a blue cube, each named by its color.
"""

CONTAINER_LIBRARY = DATASET / "container_library"
"""
A tote with a rail across its top.
"""

TRACY_TOWER = DATASET / "plans" / "tracy_tower.json"
"""
Tracy puts the red cube into the centre zone and stacks the yellow and the blue cube on
top of it.
"""

CENTRE = Zone(
    identifier="center",
    label="Center",
    area=FloorRectangle(min_x=0.6, max_x=0.8, min_y=-0.1, max_y=0.1),
)
"""
The zone in the middle of Tracy's table.
"""

CUBE_SIZE = 0.05
"""
The side of each cube, in metres.
"""

TABLE_TOP = 0.88
"""
The height of the top of Tracy's table, in metres.
"""

RELEASE = PlacingTargets.release_height
"""
How far above the surface below an object is let go.
"""

TOTE_MODEL = "container_library/objects/rail_tote/model.urdf"
"""
An open box of 22 x 30 x 20 cm with a rail across its top, held at the rail.
"""

TOTE_FLOOR = 0.017
"""
The height of the top of the tote's floor above its bottom, in metres.
"""

TOTE_RIM = 0.15
"""
The height of the tote's walls, in metres.
"""

OUT_OF_REACH = Pose(1.5, 0.1, 0.0, 0, 0, 0, 1)
"""
A marker on the floor beyond Tracy's table, which no arm reaches.
"""

# %% fixtures


@pytest.fixture(autouse=True)
def cube_library(monkeypatch) -> None:
    """
    Offer the cube library the plans' cubes come from, and the container library.
    """
    monkeypatch.setenv(
        LIBRARY_VARIABLE, os.pathsep.join((str(CUBE_LIBRARY), str(CONTAINER_LIBRARY)))
    )


@pytest.fixture
def tower() -> PlanDocument:
    """
    :return: The plan of the red, yellow and blue tower in the centre zone.
    """
    return PlanDocument.from_json(json.loads(TRACY_TOWER.read_text("utf-8")))


def with_steps(plan: PlanDocument, steps: list[PlanStep]) -> PlanDocument:
    """
    :return: The plan with its robot taking the steps.
    """
    [robot] = plan.robots
    return replace(plan, robots=[replace(robot, steps=steps)])


def grounding(plan: PlanDocument, zones: list[Zone]) -> PlanGrounding:
    """
    :return: A new grounding of the plan on the twin, before any step is grounded.
    """
    document = DemoDocument(plan=plan, zones=zones)
    demo = PlannedTaskDemo.of_document(document, port=0)
    context = demo.build_context(demo.build_world())
    return PlanGrounding(
        context=context,
        bodies=dict(demo.bodies),
        actions=demo.discovered_actions,
        perception=WorldPerception(),
        site=RobotSite.of_demo(document),
    )


def grounded(plan: PlanDocument, zones: list[Zone]) -> list[GroundedStep]:
    """
    :return: How each step of the plan was grounded on the twin.
    """
    return grounding(plan, zones).ground(plan.performing_robot().steps)


def resolved_position(step: GroundedStep) -> list[float]:
    """
    :return: The position the step's destination resolved to.
    """
    destination = Destination.from_json(step.resolved_step().values["target_location"])
    assert destination.placement is PlacementMode.POSE
    return destination.pose.to_json()[:3]


# %% zones and towers


def test_a_tower_is_stacked_on_the_cube_placed_into_the_zone_before(tower):
    steps = grounded(tower, [CENTRE])

    assert all(step.succeeded for step in steps), [
        step.to_step_validation() for step in steps
    ]
    red, yellow, blue = (resolved_position(steps[index]) for index in (2, 4, 6))
    assert red == pytest.approx(
        [0.7, 0.0, TABLE_TOP + CUBE_SIZE / 2 + RELEASE], abs=1e-3
    )
    assert yellow == pytest.approx([*red[:2], red[2] + CUBE_SIZE + RELEASE], abs=1e-3)
    assert blue == pytest.approx(
        [*red[:2], red[2] + 2 * (CUBE_SIZE + RELEASE)], abs=1e-3
    )


def test_a_step_expects_the_cube_it_picks_or_stacks_onto_where_it_was_grounded(
    tower,
):
    steps = {step.step.identifier: step for step in grounded(tower, [CENTRE])}

    [red] = [item for item in tower.objects if item.identifier == "red_cube"]
    assert steps["step_2"].expected_positions["red_cube"] == pytest.approx(
        red.pose.to_json()[:3], abs=1e-3
    )
    assert steps["step_3"].expected_positions == {}
    assert list(steps["step_5"].expected_positions) == ["red_cube"]
    assert steps["step_5"].expected_positions["red_cube"][:2] == pytest.approx(
        resolved_position(steps["step_3"])[:2], abs=1e-3
    )


def test_a_step_acting_on_a_held_cube_does_not_expect_it_where_it_was_picked(tower):
    """
    The cube hangs in the gripper, so the run does not look for it on the table before
    the step.
    """
    [park, pick_red, *_] = tower.performing_robot().steps
    holding = replace(pick_red, identifier="step_3", action="grasping")
    steps = grounded(with_steps(tower, [park, pick_red, holding]), [CENTRE])

    assert list(steps[1].expected_positions) == ["red_cube"]
    assert steps[2].expected_positions == {}


def test_a_zone_holding_a_cube_at_its_centre_takes_the_next_one_beside_it(tower):
    [park, pick_red, place_red, pick_yellow, *_] = tower.performing_robot().steps
    place_yellow = replace(
        place_red,
        identifier="step_5",
        values={
            "object_designator": "yellow_cube",
            "target_location": place_red.values["target_location"],
        },
    )
    steps = grounded(
        with_steps(tower, [park, pick_red, place_red, pick_yellow, place_yellow]),
        [CENTRE],
    )

    assert all(step.succeeded for step in steps), [
        step.to_step_validation() for step in steps
    ]
    red, yellow = resolved_position(steps[2]), resolved_position(steps[4])
    assert abs(yellow[0] - red[0]) + abs(yellow[1] - red[1]) >= CUBE_SIZE
    assert CENTRE.area.min_x <= yellow[0] <= CENTRE.area.max_x
    assert CENTRE.area.min_y <= yellow[1] <= CENTRE.area.max_y
    assert yellow[2] == pytest.approx(red[2], abs=1e-3)


def test_a_zone_leaves_its_cube_room_for_the_gripper_to_let_go_beside_another(tower):
    """
    Tracy holds a cube from above, its fingers closing along the table's x axis: opened
    to let go, they reach about 5 cm past the cube, so the spot beside the cube at the
    zone's centre along x would open them into it, and the spot beside it along y not.
    """
    [park, pick_red, place_red, pick_yellow, *_] = tower.performing_robot().steps
    plan = with_steps(tower, [park, pick_red, place_red, pick_yellow])
    planned = grounding(plan, [CENTRE])
    assert all(step.succeeded for step in planned.ground(plan.performing_robot().steps))
    context = planned.copied_context
    placing = PlacingTargets(
        world=context.world,
        robot=context.robot,
        site=RobotSite.of_demo(DemoDocument(plan=plan, zones=[CENTRE])),
        bodies=planned.copied_bodies,
        object_identifier="yellow_cube",
    )
    red = planned.copied_bodies["red_cube"].global_pose.to_np()[:3, 3]
    beside = CUBE_SIZE + 2 * placing.clearance

    assert not placing.is_free(placing.resting(red[0] - beside, red[1], TABLE_TOP))
    assert placing.is_free(placing.resting(red[0], red[1] - beside, TABLE_TOP))


def test_a_zone_the_profile_does_not_name_fails_its_step(tower):
    steps = grounded(tower, [])

    assert steps[2].check.verdict.name == "FAILED"
    assert steps[2].to_step_validation().verdict is StepVerdict.FAILED
    assert isinstance(steps[2].check.failure, UnknownZone)
    assert "center" in steps[2].to_step_validation().detail


def test_a_cube_is_put_on_top_of_the_one_a_detection_found(tower):
    [park, _, _, pick_yellow, place_yellow, *_] = tower.performing_robot().steps
    detect = PlanStep(
        identifier="step_2",
        action="detect",
        values={
            "technique": "types",
            "object_sem_annotation": "block",
            "region": {"kind": "table"},
            "color": "red",
        },
    )
    on_detected = replace(
        place_yellow,
        values={
            **place_yellow.values,
            "target_location": Destination(
                placement=PlacementMode.ON_TOP_OF, object="detected:step_2"
            ).to_json(),
        },
    )
    steps = grounded(
        with_steps(tower, [park, detect, pick_yellow, on_detected]), [CENTRE]
    )

    assert all(step.succeeded for step in steps)
    assert resolved_position(steps[3]) == pytest.approx(
        [0.55, 0.10, TABLE_TOP + 1.5 * CUBE_SIZE + RELEASE], abs=1e-3
    )


# %% markers


def test_a_marker_no_arm_taking_the_cube_reaches_fails_its_pick_as_unreachable(tower):
    [park, pick_red, place_red, *_] = tower.performing_robot().steps
    at_marker = replace(
        place_red,
        values={
            **place_red.values,
            "target_location": Destination(
                placement=PlacementMode.MARKER, pose=OUT_OF_REACH
            ).to_json(),
        },
    )

    report = PlanValidator(
        ValidationOrder(
            demo=DemoDocument(plan=with_steps(tower, [park, pick_red, at_marker]))
        )
    ).validate()

    pick = report.steps[1]
    assert pick.verdict is StepVerdict.FAILED
    assert pick.reason is StepFailureReason.UNREACHABLE
    assert f"at ({OUT_OF_REACH.x:.2f}, {OUT_OF_REACH.y:.2f})" in pick.detail
    assert report.steps[2].verdict is StepVerdict.UNCHECKED


def test_tracys_reach_holds_its_table_and_leaves_out_the_floor_beyond_it():
    reach = RobotReachMeasure(ReachRequest(robot="tracy")).measure()

    assert [arm.arm for arm in reach.arms] == ["left", "right"]
    assert reach.table.height == pytest.approx(TABLE_TOP, abs=1e-3)
    assert reach.reaches(Vector3(0.7, 0.0, TABLE_TOP + CUBE_SIZE / 2))
    assert reach.surface_height(OUT_OF_REACH.x, OUT_OF_REACH.y) == 0.0
    assert not reach.reaches(Vector3(OUT_OF_REACH.x, OUT_OF_REACH.y, CUBE_SIZE / 2))


# %% regions


def test_a_zone_and_a_markers_square_are_regions_above_the_table(tower):
    demo = PlannedTaskDemo.of_document(DemoDocument(plan=tower, zones=[CENTRE]), port=0)
    context = demo.build_context(demo.build_world())
    boxes = RegionBoxes(context.robot, site=demo.site)

    zone = boxes.box(DetectionRegion(kind=RegionKind.ZONE, zone="center"))
    marker = boxes.box(
        DetectionRegion(
            kind=RegionKind.MARKER, pose=Pose(0.5, 0.2, TABLE_TOP, 0, 0, 0, 1)
        )
    )

    assert [zone.min_x, zone.max_x, zone.min_y, zone.max_y] == pytest.approx(
        [0.6, 0.8, -0.1, 0.1]
    )
    assert zone.min_z == pytest.approx(TABLE_TOP, abs=1e-3)
    assert [marker.min_x, marker.max_x, marker.min_z] == pytest.approx(
        [0.4, 0.6, TABLE_TOP]
    )


# %% into a container


@pytest.fixture
def kitting(tower) -> PlanDocument:
    """
    :return: The tower's plan with a tote on the table, the red and the yellow cube
        put into it and the tote then carried to the middle of the table.
    """
    tote = PlannedObject(
        identifier="tote",
        model=TOTE_MODEL,
        pose=Pose(0.7, -0.15, TABLE_TOP, 0, 0, 0, 1),
    )
    [park, pick_red, place_red, pick_yellow, place_yellow, *_] = (
        tower.performing_robot().steps
    )
    into_tote = Destination(placement=PlacementMode.INTO, object="tote").to_json()
    steps = [
        park,
        pick_red,
        replace(place_red, values={**place_red.values, "target_location": into_tote}),
        pick_yellow,
        replace(
            place_yellow, values={**place_yellow.values, "target_location": into_tote}
        ),
        PlanStep(
            identifier="step_6",
            action="pick_up",
            values={"grasp": "tote", "arm": "automatic"},
        ),
        PlanStep(
            identifier="step_7",
            action="place",
            values={
                "object_designator": "tote",
                "target_location": Destination(
                    placement=PlacementMode.MARKER,
                    pose=Pose(0.7, 0.15, TABLE_TOP, 0, 0, 0, 1),
                ).to_json(),
            },
        ),
        park,
    ]
    return replace(with_steps(tower, steps), objects=[*tower.objects, tote])


def test_a_cube_put_into_a_tote_is_let_go_over_a_free_spot_above_its_rim(kitting):
    planning = grounding(kitting, [CENTRE])
    steps = planning.ground(kitting.performing_robot().steps)

    assert all(step.succeeded for step in steps), [
        step.to_step_validation() for step in steps
    ]
    red, yellow = (resolved_position(steps[index]) for index in (2, 4))
    for released in (red, yellow):
        assert 0.7 - 0.09 < released[0] < 0.7 + 0.09
        assert -0.15 - 0.13 < released[1] < -0.15 + 0.13
        assert released[2] - CUBE_SIZE / 2 > TABLE_TOP + TOTE_RIM
    assert math.dist(red[:2], yellow[:2]) >= CUBE_SIZE
    resolved = Destination.from_json(steps[2].resolved_step().values["target_location"])
    assert resolved.container == "tote"


def test_cubes_put_into_a_tote_rest_on_its_floor_and_travel_with_it(kitting):
    planning = grounding(kitting, [CENTRE])
    steps = planning.ground(kitting.performing_robot().steps)

    assert all(step.succeeded for step in steps), [
        step.to_step_validation() for step in steps
    ]
    tote = planning.copied_bodies["tote"]
    world = planning.copied_context.world
    tote_position = tote.global_pose.to_np()[:3, 3]
    assert tote_position[:2] == pytest.approx([0.7, 0.15], abs=0.01)
    interior = ContainerInterior(tote)
    for cube in ("red_cube", "yellow_cube"):
        body = planning.copied_bodies[cube]
        assert body.parent_connection.parent is tote
        tote_T_cube = world.compute_forward_kinematics_np(root=tote, tip=body)
        assert interior.contains(tote_T_cube[:3, 3])
        assert tote_T_cube[2, 3] == pytest.approx(TOTE_FLOOR + CUBE_SIZE / 2, abs=1e-3)


def test_a_tote_whose_walls_are_a_link_fixed_to_its_floor_is_one_container(kitting):
    planning = grounding(kitting, [CENTRE])
    planning.ground(kitting.performing_robot().steps[:5])
    tote = planning.copied_bodies["tote"]

    interior = ContainerInterior(tote)
    assert [box.high[2] for box in interior.floor()] == pytest.approx([TOTE_FLOOR])
    assert max(box.high[2] for box in interior.walls()) == pytest.approx(0.2)
    own = ObjectBodies(tote).with_collision()
    assert [body.name.name for body in own] == ["tote", "rail_tote_walls"]
    for cube in ("red_cube", "yellow_cube"):
        assert planning.copied_bodies[cube] not in ObjectBodies(tote).own()
    assert ObjectExtent(tote).own_box().max_z == pytest.approx(0.2)


def test_a_gripper_closes_on_the_rail_of_a_tote_whose_rail_is_on_its_walls_link(
    kitting,
):
    planning = grounding(kitting, [CENTRE])
    tote = planning.copied_bodies["tote"]

    [grasp] = PlannedObjects.object_annotation(body=tote).grasp_candidates()

    assert grasp.width_along_closing_axis == pytest.approx(0.02)


STICK_MODEL = "container_library/objects/stick/model.urdf"
"""
A stick of 24 x 3 x 3 cm lying along its x-axis: longer than the tote is wide.
"""


def test_a_stick_longer_than_the_tote_is_wide_goes_in_turned_along_its_length(
    kitting,
):
    stick = PlannedObject(
        identifier="stick",
        model=STICK_MODEL,
        pose=Pose(0.7, 0.2, TABLE_TOP, 0, 0, 0, 1),
    )
    plan = replace(kitting, objects=[*kitting.objects, stick])
    planned = grounding(plan, [CENTRE])
    context = planned.copied_context
    placing = PlacingTargets(
        world=context.world,
        robot=context.robot,
        site=RobotSite.of_demo(DemoDocument(plan=plan, zones=[CENTRE])),
        bodies=planned.copied_bodies,
        object_identifier="stick",
    )

    released = placing.into("tote").to_np()

    # turned a quarter about z: the stick's x-axis runs along the tote's y-axis
    assert abs(released[1, 0]) == pytest.approx(1.0, abs=1e-6)
    assert 0.7 - 0.09 < released[0, 3] < 0.7 + 0.09
    assert abs(released[1, 3] + 0.15) + 0.12 < 0.15


def test_an_object_that_fits_as_it_is_held_keeps_its_heading_in_the_tote(kitting):
    planned = grounding(kitting, [CENTRE])
    context = planned.copied_context
    placing = PlacingTargets(
        world=context.world,
        robot=context.robot,
        site=RobotSite.of_demo(DemoDocument(plan=kitting, zones=[CENTRE])),
        bodies=planned.copied_bodies,
        object_identifier="red_cube",
    )

    released = placing.into("tote").to_np()

    np.testing.assert_allclose(
        released[:3, :3],
        planned.copied_bodies["red_cube"].global_pose.to_np()[:3, :3],
        atol=1e-6,
    )


TRAY_MODEL = "container_library/objects/open_tray/model.urdf"
"""
An open tray of 24 x 24 x 5 cm whose floor, 1 cm thick, is a link of its own.
"""

TRAY_FLOOR = 0.01
"""
The height of the top of the tray's floor above its bottom, in metres.
"""


def released_into_the_tray(kitting: PlanDocument) -> float:
    """
    :return: How high above the tray's floor the red cube's underside is let go, held
        by the arm that picked it up.
    """
    tray = PlannedObject(
        identifier="tray",
        model=TRAY_MODEL,
        pose=Pose(0.75, 0.15, TABLE_TOP, 0, 0, 0, 1),
    )
    plan = replace(kitting, objects=[*kitting.objects, tray])
    planned = grounding(plan, [CENTRE])
    planned.ground(plan.performing_robot().steps[:2])
    context = planned.copied_context
    released = PlacingTargets(
        world=context.world,
        robot=context.robot,
        site=RobotSite.of_demo(DemoDocument(plan=plan, zones=[CENTRE])),
        bodies=planned.copied_bodies,
        object_identifier="red_cube",
    ).into("tray")
    return float(released.to_np()[2, 3]) - CUBE_SIZE / 2 - TABLE_TOP - TRAY_FLOOR


def test_a_cube_is_let_go_clear_above_a_floor_its_fingertips_may_not_touch(kitting):
    assert released_into_the_tray(kitting) >= PlacingTargets.clearance + RELEASE


def test_fingertips_that_may_touch_the_floor_set_a_cube_down_onto_it(
    kitting, monkeypatch
):
    monkeypatch.setattr(Robotiq85Gripper, "fingertips_may_touch_the_support", True)

    assert released_into_the_tray(kitting) == pytest.approx(
        PlacingTargets.support_release_height, abs=5e-4
    )


def test_the_lowest_lift_clear_of_every_range_lies_on_the_grid():
    assert lowest_lift_outside([], 0.005) == 0.0
    assert lowest_lift_outside([(-0.1, 0.012), (0.014, 0.03)], 0.005) == (
        pytest.approx(0.03)
    )
    assert lowest_lift_outside([(-0.1, 0.012), (0.02, 0.03)], 0.005) == (
        pytest.approx(0.015)
    )


def test_a_quarter_turn_is_read_back_as_a_quarter_turn():
    assert turn_between(np.eye(3), turn_about_z(math.pi / 2)) == pytest.approx(
        math.pi / 2
    )
    assert turn_between(turn_about_z(0.3), turn_about_z(-0.2)) == pytest.approx(-0.5)


def test_a_step_expects_the_tote_it_puts_a_cube_into_where_it_was_grounded(kitting):
    steps = grounded(kitting, [CENTRE])

    assert list(steps[2].expected_positions) == ["tote"]


def test_a_step_putting_a_cube_into_the_tote_checks_the_tote_without_detecting_it(
    kitting,
):
    """
    The twin's belief places the tote: a perception that finds cubes need not know
    totes, so neither the step nor a retry of it detects the tote again, while the
    check that it lies where the plan was grounded with it stays.
    """
    planning = grounding(kitting, [CENTRE])
    steps = planning.ground(kitting.performing_robot().steps[:3])
    run = StepRun(
        context=planning.copied_context,
        bodies=planning.copied_bodies,
        actions=planning.actions,
        steps=[ScheduledStep.from_grounded_step(step) for step in steps],
    )
    into = run.steps[2]

    progress = AttemptProgress(run_log=run.run_log, attempts=run.attempts)
    node = run.checked_step_node(into, run.action_node(into, progress))

    assert not run.is_detected_again("tote")
    assert run.is_detected_again("blue_cube")
    assert [type(child) for child in node.nodes][:1] == [BodiesWhereExpected]
    assert not any(isinstance(child, DetectAction) for child in node.nodes)


def test_a_step_checks_an_object_the_robot_cannot_take_without_detecting_it(
    kitting,
):
    """
    The twin's belief places an object the robot cannot take, such as a stand on the
    table: a perception that finds parts need not know it, so it is not detected again,
    while a cube is.
    """
    planning = grounding(kitting, [CENTRE])
    world = planning.copied_context.world
    stand = BodySpecification.box(
        name="stand",
        scale=Scale(x=0.1, y=0.1, z=0.2),
        origin=HomogeneousTransformationMatrix3Dimensional.from_xyz_rpy(z=0.1),
    ).spawn(
        world=world,
        parent_T_self=HomogeneousTransformationMatrix3Dimensional.from_xyz_rpy(
            x=1.0, y=-0.5, z=RegionBoxes(planning.copied_context.robot).table().min_z
        ),
    )
    with world.modify_world():
        world.add_semantic_annotation(semantic_annotation=Table(root=stand))
    run = StepRun(
        context=planning.copied_context,
        bodies={**planning.copied_bodies, "stand": stand},
        actions=planning.actions,
        steps=[],
    )

    assert not run.is_detected_again("stand")
    assert run.is_detected_again("blue_cube")


def test_a_cube_put_into_an_object_that_holds_nothing_fails_its_step(kitting):
    [park, pick_red, place_red, *_] = kitting.performing_robot().steps
    into_cube = replace(
        place_red,
        values={
            **place_red.values,
            "target_location": Destination(
                placement=PlacementMode.INTO, object="blue_cube"
            ).to_json(),
        },
    )
    steps = grounded(with_steps(kitting, [park, pick_red, into_cube]), [CENTRE])

    assert isinstance(steps[2].check.failure, NotAContainer)
    assert "blue_cube" in steps[2].to_step_validation().detail


def test_a_run_without_physics_carries_the_cubes_in_the_tote_to_its_place(
    kitting, tmp_path, monkeypatch
):
    monkeypatch.setenv(EnvironmentVariable.DATA, str(tmp_path / "data"))
    locations = DataLocations(data=tmp_path / "data", shared_scenes=None)

    saved = PlanDemoCommand(DemoDocument(plan=kitting, zones=[CENTRE])).main(
        [DemoOption.PORT, "0"]
    )

    metrics = (
        DocumentFile(
            locations.local_scenes / saved.scene / BundleFile.ACCEPTANCE_METRICS
        )
        .read(AcceptanceMetrics)
        .measurements
    )
    tote = metrics[MEASUREMENT_SEPARATOR.join((PLACED_POSITION, "step_7"))]
    assert tote[:2] == pytest.approx([0.7, 0.15], abs=0.01)
    for step in ("step_3", "step_5"):
        assert metrics[MEASUREMENT_SEPARATOR.join((PLACEMENT_ERROR, step))] == 0.0
        cube = metrics[MEASUREMENT_SEPARATOR.join((PLACED_POSITION, step))]
        assert abs(cube[0] - tote[0]) < 0.11 and abs(cube[1] - tote[1]) < 0.15
        assert cube[2] == pytest.approx(tote[2] + TOTE_FLOOR + CUBE_SIZE / 2, abs=0.003)
