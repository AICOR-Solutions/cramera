"""
Continuing from where a simulated run left the robot: the live world names what each
gripper holds, and a plan given the robot's pose, posture and held objects as the run
left them starts there, in its validation and in its run, with or without physics, so a
place puts down the object the run picked up.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace

import numpy as np
import pytest

from coraplex.perception import WorldPerception
from coraplex.querying.predicates import GripperHolds
from cramera_bridge.execution import PlanExecution
from cramera_bridge.geometry import NumericPose
from cramera_bridge.holding import GRASP_MARGIN, HeldObjects
from cramera_bridge.plans.demo import PlannedTaskDemo
from cramera_bridge.plans.grounding import PlanGrounding
from cramera_bridge.plans.objects import LIBRARY_VARIABLE
from cramera_bridge.plans.validating import PlanValidator
from cramera_bridge.robots import RobotRoster
from cramera_protocol.geometry import Pose
from krrood_spatial_math.spatial_types import HomogeneousTransformationMatrix3Dimensional
from cramera_protocol.live_messages import RobotInstance
from cramera_protocol.plan_builder import DemoDocument, PlanDocument, PlanStep
from cramera_protocol.robot_profile import ExecutorKind
from cramera_protocol.validation import ValidationOrder
from semantic_digital_twin.datastructures.definitions import (
    GripperState,
    StaticJointState,
)
from semantic_digital_twin.robots.robot_parts import AbstractRobot
from semantic_digital_twin.robots.tracy import Tracy
from semantic_digital_twin.world import World
from semantic_digital_twin.world_description.connections import Connection6DoF
from semantic_digital_twin.world_description.world_entity import Body
from semantic_digital_twin.world_description.contact import ContactParameters

from ..dataset.bundles import DATASET

pytestmark = pytest.mark.skipif(
    not Tracy.is_description_installed(),
    reason="iai_tracy_description is not installed",
)

CUBE_LIBRARY = DATASET / "cube_library"
"""
A red, a yellow and a blue cube, each named by its color.
"""

TRACY_PICK = DATASET / "plans" / "tracy_pick.json"
"""
Tracy parks its arms, then picks up the red cube with the left arm, and holds it.
"""

TRACY_PICK_AND_PLACE = DATASET / "plans" / "tracy_pick_and_place.json"
"""
Tracy picks the red cube up and puts it down beside the others.
"""

PUT_DOWN_AT = Pose(0.68, 0.0, 0.906, 0, 0, 0, 1)
"""
Where on Tracy's table the continued plan puts the held red cube down, inside the left
arm's reach.
"""

HELD_BY = "robot_1/l_gripper_tool_frame"
"""
The tool frame of Tracy's left gripper, which picks up the red cube.
"""

POSTURE_TOLERANCE = 1e-4
"""
How far, in radians or metres, a joint of the continued plan may start from where the
run left it: the live world rounds its joint values to this.
"""

PLACED_TOLERANCE = 0.02
"""
How far, in metres, a cube put down in physics may end from its target.
"""


@pytest.fixture(autouse=True)
def cube_library(monkeypatch) -> None:
    """
    Offer the cube library the plans' cubes come from.
    """
    monkeypatch.setenv(LIBRARY_VARIABLE, str(CUBE_LIBRARY))


def read_plan(path) -> PlanDocument:
    """
    :param path: A plan file of the dataset.
    :return: The plan.
    """
    return PlanDocument.from_json(json.loads(path.read_text("utf-8")))


@dataclass
class EndedRun:
    """
    A plan run to its end, and what its world shows then.
    """

    demo: PlannedTaskDemo
    """
    The demo that ran the plan.
    """

    world: World
    """
    The world as the run left it.
    """

    @classmethod
    def of(cls, plan: PlanDocument, kind: ExecutorKind) -> EndedRun:
        """
        :param plan: A plan of Tracy's.
        :param kind: How the plan is executed.
        :return: The plan run to its end, as the plan builder runs it.
        """
        document = DemoDocument(plan=plan)
        demo = PlannedTaskDemo.of_document(document, port=0)
        demo.execution = PlanExecution.of_kind(kind, document)
        world = demo.build_world()
        context = demo.build_context(world)
        node = demo.build_plan(context)
        performance = demo.performance(context)
        with demo.execution.running(world):
            demo.perform_plan(node, context, performance, lambda: [])
        return cls(demo=demo, world=world)

    def robot(self) -> AbstractRobot:
        """
        :return: The plan's robot.
        """
        return self.demo.robot_scene.selected_placement().resolve(self.world)

    def live_robot(self) -> RobotInstance:
        """
        :return: The robot as the live world lists it.
        """
        return RobotRoster(self.world).instance(self.robot())

    def object_pose(self, identifier: str) -> Pose:
        """
        :param identifier: An object of the plan.
        :return: Its pose as the live world publishes it.
        """
        return NumericPose.of_entity(
            self.world, self.demo.bodies[identifier]
        ).published()

    def continued(self, steps) -> PlanDocument:
        """
        :param steps: The steps of the plan continued from here.
        :return: The plan continued from where the run left the robot and the objects,
            as the plan builder's "Continue from here" writes it.
        """
        plan = self.demo.plan
        live = self.live_robot()
        [robot] = plan.robots
        continued = replace(
            robot,
            pose=live.pose,
            joint_positions=dict(live.joint_positions),
            held_objects=dict(live.held_objects),
            steps=steps,
        )
        objects = [
            replace(planned, pose=self.object_pose(planned.identifier))
            for planned in plan.objects
        ]
        return replace(plan, robots=[continued], objects=objects)


def place_of_the_red_cube() -> list:
    """
    :return: A plan's only step: put the red cube down at :data:`PUT_DOWN_AT`.
    """
    return [
        PlanStep.from_json(
            {
                "id": "step_1",
                "action": "place",
                "values": {
                    "object_designator": "red_cube",
                    "target_location": {
                        "placement": "pose",
                        "pose": PUT_DOWN_AT.to_json(),
                    },
                },
            }
        )
    ]


@pytest.fixture(scope="module")
def kinematic_pick() -> EndedRun:
    """
    :return: Tracy's pick of the red cube, run without physics, holding it at its end.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(LIBRARY_VARIABLE, str(CUBE_LIBRARY))
        return EndedRun.of(read_plan(TRACY_PICK), ExecutorKind.KINEMATIC)


@pytest.fixture(scope="module")
def physics_pick() -> EndedRun:
    """
    :return: Tracy's pick of the red cube, run in physics, holding it at its end.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(LIBRARY_VARIABLE, str(CUBE_LIBRARY))
        return EndedRun.of(read_plan(TRACY_PICK), ExecutorKind.PHYSICS)


def demo_of(plan: PlanDocument) -> PlannedTaskDemo:
    """
    :return: The plan's demo, executed without physics.
    """
    return PlannedTaskDemo.of_document(DemoDocument(plan=plan), port=0)


def the_robot(demo: PlannedTaskDemo, world: World) -> AbstractRobot:
    """
    :return: The plan's robot in a world built of it.
    """
    return demo.robot_scene.selected_placement().resolve(world)


# %% what the live world says a gripper holds


@pytest.mark.parametrize("ended", ["kinematic_pick", "physics_pick"])
def test_the_live_world_names_the_object_a_run_left_in_a_gripper(ended, request):
    run = request.getfixturevalue(ended)

    assert run.live_robot().held_objects == {"red_cube": HELD_BY}


def test_the_live_world_names_no_object_once_the_run_put_it_down():
    run = EndedRun.of(read_plan(TRACY_PICK_AND_PLACE), ExecutorKind.KINEMATIC)

    assert run.live_robot().held_objects == {}


# %% the continued plan's world


@pytest.mark.parametrize("ended", ["kinematic_pick", "physics_pick"])
def test_a_continued_plan_starts_with_the_robot_as_the_run_left_it(ended, request):
    run = request.getfixturevalue(ended)
    left = run.live_robot()
    demo = demo_of(run.continued(place_of_the_red_cube()))

    world = demo.build_world()

    started = RobotRoster(world).instance(the_robot(demo, world))
    assert started.pose == left.pose
    assert started.joint_positions.keys() == left.joint_positions.keys()
    for joint, position in left.joint_positions.items():
        assert started.joint_positions[joint] == pytest.approx(
            position, abs=POSTURE_TOLERANCE
        )


@pytest.mark.parametrize("ended", ["kinematic_pick", "physics_pick"])
def test_an_object_a_run_left_in_a_gripper_hangs_from_it_when_the_plan_continues(
    ended, request
):
    run = request.getfixturevalue(ended)
    demo = demo_of(run.continued(place_of_the_red_cube()))

    world = demo.build_world()

    cube = demo.bodies["red_cube"]
    left_arm = the_robot(demo, world).get_left_arm_if_specified()
    assert GripperHolds(end_effector=left_arm.end_effector, body=cube)()
    assert NumericPose.of_entity(world, cube).published() == run.object_pose("red_cube")


def test_a_plan_giving_its_robot_no_posture_still_starts_with_the_arms_parked():
    demo = demo_of(read_plan(TRACY_PICK))

    world = demo.build_world()

    for arm in the_robot(demo, world).all_arms:
        parked = arm.get_joint_state_by_type(state_type=StaticJointState.PARK)
        for connection, position in zip(parked.connections, parked.target_values):
            assert float(connection.position) == pytest.approx(position)


def test_physics_lets_friction_hold_the_object_a_continued_plan_starts_holding(
    physics_pick,
):
    plan = physics_pick.continued(place_of_the_red_cube())
    document = DemoDocument(plan=plan)
    demo = PlannedTaskDemo.of_document(document, port=0)
    world = demo.build_world()

    PlanExecution.of_kind(ExecutorKind.PHYSICS, document).prepare(world)

    cube = demo.bodies["red_cube"]
    assert cube.parent_connection.parent is world.root
    assert isinstance(cube.parent_connection, Connection6DoF)
    assert NumericPose.of_entity(world, cube).published() == physics_pick.object_pose(
        "red_cube"
    )
    [geometry] = cube.collision
    contact = geometry.get_simulator_property_of_type(property_type=ContactParameters)
    assert contact == ContactParameters.create_for_grasped_object()
    kept = RobotRoster(world).instance(the_robot(demo, world)).joint_positions
    for joint, position in physics_pick.live_robot().joint_positions.items():
        assert kept[joint] == pytest.approx(position, abs=POSTURE_TOLERANCE)


def test_a_gripper_holding_an_object_by_friction_is_commanded_closed_on_it(
    physics_pick,
):
    plan = physics_pick.continued(place_of_the_red_cube())
    document = DemoDocument(plan=plan)
    demo = PlannedTaskDemo.of_document(document, port=0)
    world = demo.build_world()
    PlanExecution.of_kind(ExecutorKind.PHYSICS, document).prepare(world)
    left = the_robot(demo, world).get_left_arm_if_specified().end_effector

    gripping = HeldObjects(world).gripping_joint_states()

    assert gripping == [left.get_joint_state_by_type(state_type=GripperState.CLOSE)]


def test_a_gripper_may_touch_what_it_holds_by_friction_and_nothing_else(
    physics_pick,
):
    """
    A physics run leaves the held object free, so the rule that lets a gripper touch
    what hangs from it does not cover it; the gripper may touch it all the same, while
    the object stays checked against the rest of the robot, and the other gripper
    against it.
    """
    plan = physics_pick.continued(place_of_the_red_cube())
    document = DemoDocument(plan=plan)
    demo = PlannedTaskDemo.of_document(document, port=0)
    world = demo.build_world()
    PlanExecution.of_kind(ExecutorKind.PHYSICS, document).prepare(world)
    robot = the_robot(demo, world)
    left = robot.get_left_arm_if_specified().end_effector
    right = robot.get_right_arm_if_specified().end_effector
    cube = demo.bodies["red_cube"]

    checked = {
        check.bodies() for check in world.collision_manager.collision_matrix.collision_checks
    }

    def is_checked(body: Body) -> bool:
        return (body, cube) in checked or (cube, body) in checked

    assert left.bodies_with_collision
    assert not any(is_checked(body) for body in left.bodies_with_collision)
    assert any(is_checked(body) for body in right.bodies_with_collision)


def is_checked_against(world: World, *, body: Body, bodies: list) -> bool:
    """
    :return: Whether the world's collision matrix checks any of the bodies against the
        body.
    """
    checked = {
        check.bodies() for check in world.collision_manager.collision_matrix.collision_checks
    }
    return any(
        (other, body) in checked or (body, other) in checked for other in bodies
    )


def test_a_gripper_may_touch_what_it_grasped_without_lifting_it_in_every_run(
    kinematic_pick,
):
    """
    A grasp that does not lift its object leaves it free between the closed fingers,
    in a run without physics too; the gripper may touch it all the same, in the run's
    world and in the copy each step is checked in first, while the other gripper is
    still checked against it.
    """
    demo = demo_of(kinematic_pick.continued(place_of_the_red_cube()))
    world = demo.build_world()
    HeldObjects(world).let_friction_hold()
    context = demo.build_context(world)
    grounding = PlanGrounding(
        context=context,
        bodies=dict(demo.bodies),
        actions=demo.discovered_actions,
        perception=WorldPerception(),
    )
    copy = grounding.validation.copied_world
    HeldObjects(copy).let_friction_hold()

    for checked_world, robot, cube in [
        (world, context.robot, demo.bodies["red_cube"]),
        (copy, grounding.copied_context.robot, grounding.copied_bodies["red_cube"]),
    ]:
        checked_world.collision_manager.update_collision_matrix()
        left = robot.get_left_arm_if_specified().end_effector
        right = robot.get_right_arm_if_specified().end_effector
        assert cube.parent_connection.parent is checked_world.root
        assert left.bodies_with_collision
        assert not is_checked_against(
            checked_world, body=cube, bodies=left.bodies_with_collision
        )
        assert is_checked_against(
            checked_world, body=cube, bodies=right.bodies_with_collision
        )


def test_a_grounding_amid_a_physics_run_hangs_the_object_held_by_friction(
    physics_pick,
):
    """
    A retry grounds its step anew from the world a physics run left, where the held
    object is free between the fingers; the grounding's copy hangs it from the gripper,
    so a place of it finds the arm holding it.
    """
    plan = physics_pick.continued(place_of_the_red_cube())
    document = DemoDocument(plan=plan)
    demo = PlannedTaskDemo.of_document(document, port=0)
    world = demo.build_world()
    PlanExecution.of_kind(ExecutorKind.PHYSICS, document).prepare(world)
    context = demo.build_context(world)

    grounding = PlanGrounding(
        context=context,
        bodies=dict(demo.bodies),
        actions=demo.discovered_actions,
        perception=WorldPerception(),
    )

    robot = grounding.copied_context.robot
    cube = grounding.copied_bodies["red_cube"]
    assert GripperHolds(
        end_effector=robot.get_left_arm_if_specified().end_effector, body=cube
    )()
    assert demo.bodies["red_cube"].parent_connection.parent is world.root


def test_an_object_held_at_the_very_tips_of_the_fingers_counts_as_held(physics_pick):
    """
    A low object, such as a nut, is held at the tips of the fingers, below the grasp
    point between their middles; one below the fingertips is not held.
    """
    plan = physics_pick.continued(place_of_the_red_cube())
    document = DemoDocument(plan=plan)
    demo = PlannedTaskDemo.of_document(document, port=0)
    world = demo.build_world()
    PlanExecution.of_kind(ExecutorKind.PHYSICS, document).prepare(world)
    left = the_robot(demo, world).get_left_arm_if_specified().end_effector
    cube = demo.bodies["red_cube"]
    held = HeldObjects(world)
    line = held.grasp_line(left)
    grasp, lowest = line[0], line[-1]
    origin = cube.parent_connection.origin.to_np()

    def cube_top_at(height: float) -> None:
        moved = origin.copy()
        moved[2, 3] = height - CUBE_HALF
        cube.parent_connection.origin = HomogeneousTransformationMatrix3Dimensional(
            moved, reference_frame=world.root
        )

    # the grasp point lies beyond the cube's margin, the fingertips reach into it
    top = grasp[2] - GRASP_MARGIN - 0.002
    assert lowest[2] < top
    cube_top_at(top)
    assert held.between_the_fingers(left) == [cube]
    cube_top_at(lowest[2] - 0.03)
    assert held.between_the_fingers(left) == []


def test_the_grasp_line_runs_ahead_along_the_grippers_approach(physics_pick):
    """
    A gripper coming in from the side holds an object ahead of its grasp point along its
    approach, as one it holds out to the other arm, not below that point.
    """
    plan = physics_pick.continued(place_of_the_red_cube())
    document = DemoDocument(plan=plan)
    demo = PlannedTaskDemo.of_document(document, port=0)
    world = demo.build_world()
    PlanExecution.of_kind(ExecutorKind.PHYSICS, document).prepare(world)
    left = the_robot(demo, world).get_left_arm_if_specified().end_effector
    [wrist] = [
        connection
        for connection in world.connections
        if connection.name.name == "left_wrist_2_joint"
    ]
    wrist.position = wrist.position + np.pi / 2
    root_R_tool = world.compute_forward_kinematics_np(
        root=world.root, tip=left.tool_frame
    )[:3, :3]
    approach = root_R_tool @ left.approach_axis.to_np()[:3]

    line = HeldObjects(world).grasp_line(left)

    # turned off the vertical, the approach parts from the line straight down
    assert abs(approach[2]) < 0.9
    direction = (line[-1] - line[0]) / np.linalg.norm(line[-1] - line[0])
    assert direction == pytest.approx(approach, abs=1e-6)


CUBE_HALF = 0.025
"""
Half the side of the red cube, in metres.
"""


# %% validating and running the continued plan


@pytest.mark.parametrize("ended", ["kinematic_pick", "physics_pick"])
def test_a_continued_plan_putting_the_held_object_down_validates(ended, request):
    run = request.getfixturevalue(ended)
    plan = run.continued(place_of_the_red_cube())

    report = PlanValidator(ValidationOrder(demo=DemoDocument(plan=plan))).validate()

    assert report.passed, report.to_json()


@pytest.mark.parametrize(
    "ended, kind",
    [
        ("kinematic_pick", ExecutorKind.KINEMATIC),
        ("physics_pick", ExecutorKind.PHYSICS),
    ],
)
def test_a_continued_plan_puts_the_held_object_down(ended, kind, request):
    run = request.getfixturevalue(ended)

    placed = EndedRun.of(run.continued(place_of_the_red_cube()), kind)

    pose = placed.object_pose("red_cube")
    assert pose.x == pytest.approx(PUT_DOWN_AT.x, abs=PLACED_TOLERANCE)
    assert pose.y == pytest.approx(PUT_DOWN_AT.y, abs=PLACED_TOLERANCE)
    assert pose.z == pytest.approx(PUT_DOWN_AT.z, abs=PLACED_TOLERANCE)
    assert placed.live_robot().held_objects == {}
