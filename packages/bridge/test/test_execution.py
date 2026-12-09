"""
How a plan's motions are executed: the execution each executor kind names, the world a
physical execution sets up, and the execution a generated demo's command chooses.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib.util import find_spec

import pytest

from coraplex.datastructures.enums import PerceptionSource
from coraplex.perception import PerceptionTask
from cramera_bridge import execution
from cramera_bridge.exceptions import ExecutionNotRunning, PerceptionEngineNotNamed
from cramera_bridge.execution import (
    EXECUTIONS,
    PERCEPTION_ENGINE_VARIABLE,
    KinematicExecution,
    PerceivingPhysicalExecution,
    PhysicalExecution,
    PlanExecution,
)
from cramera_bridge.plans.command import PlanDemoCommand
from cramera_bridge.plans.demo import PlannedTaskDemo
from cramera_bridge.plans.objects import LIBRARY_VARIABLE
from cramera_bridge.plans.steps import StepActions
from cramera_bridge.plans.world import PlannedGraspableFromAbove
from cramera_protocol.bundle.files import BundleFile
from cramera_protocol.plan_builder import DemoDocument, DemoOption, PlanDocument
from cramera_protocol.robot_profile import BaseInPhysics, ExecutorKind
from giskardpy.motion_statechart.monitors.safety_monitors import SafetyEnvelope
from cramph.context import StatechartContext
from cramph.statechart import Statechart
from krrood_spatial_math.spatial_types import HomogeneousTransformationMatrix3Dimensional
from semantic_digital_twin.datastructures.definitions import StaticJointState
from semantic_digital_twin.robots.tracy import Tracy
from semantic_digital_twin.specifications.connections import (
    Connection6DoFSpecification,
)
from semantic_digital_twin.specifications.kinematic_structure_entities import (
    BodySpecification,
)
from semantic_digital_twin.specifications.robots import RobotSpecification
from semantic_digital_twin.datastructures.prefixed_name import PrefixedName
from semantic_digital_twin.world import World
from semantic_digital_twin.world_description.contact import ContactParameters
from semantic_digital_twin.world_description.geometry import Scale
from semantic_digital_twin.world_description.world_entity import Body

from .dataset.bundles import DATASET

needs_tracy = pytest.mark.skipif(
    not Tracy.is_description_installed(),
    reason="iai_tracy_description is not installed",
)

TRACY_PICK = DATASET / "plans" / "tracy_pick.json"
"""
Tracy parks its arms, then picks up the red cube with the left arm.
"""

CUBE_LIBRARY = DATASET / "cube_library"
"""
A red, a yellow and a blue cube, each named by its color.
"""

needs_robokudo_messages = pytest.mark.skipif(
    find_spec("robokudo_msgs") is None,
    reason="RoboKudo's messages are not installed",
)

PARKED_TRACY_PLAN = {
    "formatVersion": "1.3",
    "name": "tracy_parks",
    "task": "Park the arms",
    "selectedRobot": "robot_1",
    "robots": [
        {
            "id": "robot_1",
            "model": "tracy",
            "label": "Tracy",
            "pose": [0, 0, 0, 0, 0, 0, 1],
            "steps": [
                {"id": "step_1", "action": "park_arms", "values": {"arms": "both"}}
            ],
        }
    ],
}
"""
A plan in which Tracy parks its arms.
"""


@pytest.fixture
def tracy_with_a_block() -> World:
    """
    :return: A world of Tracy and a free block taken from above on its table.
    """
    world = World()
    with world.modify_world():
        world.add_kinematic_structure_entity(kinematic_structure_entity=Body(name=PrefixedName(name="floor")))
    RobotSpecification(semantic_annotation_type=Tracy).spawn(world=world)
    block = BodySpecification.box(
        name="block",
        scale=Scale(x=0.05, y=0.05, z=0.05),
        connection_specification=Connection6DoFSpecification(),
    ).spawn(
        world=world,
        parent_T_self=HomogeneousTransformationMatrix3Dimensional.from_xyz_rpy(x=0.55, y=0.15, z=0.906),
    )
    with world.modify_world():
        world.add_semantic_annotation(semantic_annotation=PlannedGraspableFromAbove(root=block))
    return world


# %% executions


@pytest.mark.parametrize("kind", list(ExecutorKind))
def test_each_executor_kind_names_its_execution(kind):
    assert type(PlanExecution.of_kind(kind)) is EXECUTIONS[kind]


def test_a_task_is_executed_kinematically_unless_asked_otherwise():
    assert PlanExecution.of_kind(ExecutorKind.KINEMATIC) == KinematicExecution()


def test_a_physical_execution_moves_a_walking_base_as_the_demo_says():
    document = DemoDocument(
        plan=PlanDocument(name="x"), base_in_physics=BaseInPhysics.WALK_THEN_FIX
    )

    execution = PlanExecution.of_kind(ExecutorKind.PHYSICS, document)

    assert execution.base_in_physics is BaseInPhysics.WALK_THEN_FIX


def test_a_physical_execution_walks_a_walking_base_unless_the_demo_says_otherwise():
    execution = PlanExecution.of_kind(
        ExecutorKind.PHYSICS, DemoDocument(plan=PlanDocument(name="x"))
    )

    assert execution.base_in_physics is BaseInPhysics.WALKING
    assert execution.held_base_note() is None


@pytest.mark.parametrize(
    "base_in_physics", [BaseInPhysics.FIXED, BaseInPhysics.WALK_THEN_FIX]
)
def test_a_physical_execution_names_a_held_pelvis_a_simulation_shortcut(
    base_in_physics,
):
    execution = PhysicalExecution(base_in_physics=base_in_physics)

    assert "(simulation shortcut)" in execution.held_base_note()


def test_a_physical_execution_gives_no_executor_before_its_physics_runs():
    with pytest.raises(ExecutionNotRunning):
        PhysicalExecution().executor(
            StatechartContext.with_extensions(world=World(), extensions=[]),
            False,
            [],
            SafetyEnvelope(),
        )


@needs_tracy
def test_physics_starts_with_the_arms_parked_and_free_objects_held_by_friction(
    tracy_with_a_block,
):
    world = tracy_with_a_block
    PhysicalExecution().prepare(world)
    [tracy] = world.get_semantic_annotations_by_type(semantic_annotation_type=Tracy)
    for arm in tracy.all_arms:
        parked = arm.get_joint_state_by_type(state_type=StaticJointState.PARK)
        for connection, position in zip(parked.connections, parked.target_values):
            assert connection.position == pytest.approx(position)
    [block] = world.get_semantic_annotations_by_type(semantic_annotation_type=PlannedGraspableFromAbove)
    [geometry] = block.root.collision
    contact = geometry.get_simulator_property_of_type(property_type=ContactParameters)
    assert contact == ContactParameters.create_for_grasped_object()


def test_a_physics_run_builds_the_scenery_by_its_colliders_only(monkeypatch):
    """
    The meshes drawing the scenery, such as a scanned building, stay out of the physics
    of a run no camera renders, so it neither loads nor keeps them; a perceiving run
    renders the robot's camera and keeps them.
    """
    built = []

    @dataclass
    class StandInSimulation:
        world: World
        draws_scenery_meshes: bool
        headless: bool = True
        step_size: float = 1e-3
        cone: object = None
        impratio: float = 0.0
        noslip_iterations: int = 0
        walking_mode: object = None
        walking: tuple = ()

        def __post_init__(self):
            built.append(self)

        def start_stepped_simulation(self, *, commanded_joint_states=()):
            pass

        def step_simulation(self, duration):
            pass

        def stop_simulation(self):
            pass

    monkeypatch.setattr(execution, "MujocoSim", StandInSimulation)
    with PhysicalExecution().running(World()):
        pass

    [simulation] = built
    assert not simulation.draws_scenery_meshes
    assert PerceivingPhysicalExecution(analysis_engine="").draws_scenery_meshes


# %% perceiving in physics

TRACY_CUBES = "tracy_cubes"
"""
RoboKudo's analysis engine localizing the cubes on Tracy's table.
"""


@needs_tracy
def test_a_perceiving_execution_needs_the_analysis_engine_it_perceives_with(
    tracy_with_a_block,
):
    with pytest.raises(PerceptionEngineNotNamed):
        with PerceivingPhysicalExecution(analysis_engine="").running(
            tracy_with_a_block
        ):
            pass


@pytest.mark.parametrize(
    "execution, answered_by",
    [
        pytest.param(
            KinematicExecution(), PerceptionSource.WORLD_MODEL, id="kinematic"
        ),
        pytest.param(PhysicalExecution(), PerceptionSource.WORLD_MODEL, id="physics"),
        pytest.param(
            PerceivingPhysicalExecution(analysis_engine=TRACY_CUBES),
            PerceptionSource.ROBOKUDO,
            id="perceived_physics",
            marks=needs_robokudo_messages,
        ),
    ],
)
@needs_tracy
def test_every_pick_of_a_plan_detects_its_object_first_in_every_execution(
    locations, monkeypatch, execution, answered_by
):
    """
    The grasp of a plan's pick first detects its object, answered by the simulated
    world where no camera is simulated and by RoboKudo, looking through the camera of
    the simulated world, where one is.
    """
    monkeypatch.setenv(LIBRARY_VARIABLE, str(CUBE_LIBRARY))
    plan = PlanDocument.from_json(json.loads(TRACY_PICK.read_text("utf-8")))
    demo = PlannedTaskDemo.of_document(DemoDocument(plan=plan), port=0)
    demo.execution = execution
    world = demo.build_world()
    context = demo.build_context(world)
    [_, pick_step] = demo.steps()
    with execution.running(world):
        executor = demo.performance(context).executor(context)
        pick = StepActions(context, demo.bodies, demo.discovered_actions).action(
            pick_step
        )
        statechart = Statechart(context=executor.context)
        statechart.add_node(node=pick)
        executor.prepare(statechart=statechart)
        executor.close()
    tasks = [node for node in pick.descendants if isinstance(node, PerceptionTask)]
    assert [task.answered_by for task in tasks] == [answered_by]


# %% the generated demo's command


@pytest.mark.parametrize(
    "arguments, execution_type",
    [
        ([], KinematicExecution),
        ([DemoOption.EXECUTOR, ExecutorKind.PHYSICS], PhysicalExecution),
    ],
)
def test_the_demo_command_executes_as_it_is_told(
    monkeypatch, arguments, execution_type
):
    chosen = []
    monkeypatch.setattr(PlannedTaskDemo, "run", lambda demo: chosen.append(demo))
    PlanDemoCommand(DemoDocument(plan=PlanDocument.from_json(PARKED_TRACY_PLAN))).main(
        [DemoOption.PORT, "0", *arguments]
    )
    assert type(chosen[0].execution) is execution_type


@needs_tracy
def test_a_plan_is_performed_in_physics_and_its_recording_saved(locations):
    command = PlanDemoCommand.of_text(json.dumps({"plan": PARKED_TRACY_PLAN}))
    saved = command.main([DemoOption.PORT, "0", DemoOption.EXECUTOR, "physics"])
    assert (locations.local_scenes / saved.scene / BundleFile.SCENE).is_file()
