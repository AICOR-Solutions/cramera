"""
A plan run as a robot task demo: the plan's robots and objects in its environment, the
performing robot's steps as native actions, each step leaving its arm open given the arm
its grounding chose, and the placements measured afterwards.
"""

from __future__ import annotations

import json
import math
import os
import time
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import timedelta
from functools import cached_property
from pathlib import Path

import numpy as np
from typing_extensions import Callable, Dict, Iterator, List, Optional

from coraplex.perception import WorldPerception
from coraplex.plans.plan_transformation import PlanRewriting
from coraplex.robot_plans.plan_transformations import (
    DetectBeforeGrasp,
    LimitHowLongDetectionsWait,
    LetOnlyTheObjectTouchTheGripper,
)
from cramera_bridge.exceptions import StepNotGrounded, TaskFailed
from cramera_bridge.execution import StartingPosture
from cramera_bridge.holding import (
    AllowCollisionBetweenGrippersAndWhatTheyHoldByFriction,
    HeldObjects,
)
from cramera_bridge.geometry import NumericPose
from cramera_bridge.performing import PlanPerformance, TaskContext
from cramera_bridge.real_robot_interface import RealRobotInterface
from cramera_bridge.robot_task import NAME_PART_SEPARATOR, RobotTaskDemo
from cramera_bridge.scenes.multi_robot import RobotPlacement, RobotScene
from cramera_bridge.plans.actions import ActionDiscovery, DiscoveredActions
from cramera_bridge.plans.containers import ContainerInterior
from cramera_bridge.plans.detected_objects import DetectedObjects
from cramera_bridge.plans.grounding import PlanGrounding
from cramera_bridge.plans.run_log import (
    RecordSaving,
    RunLog,
    RunRefused,
    SafetyWatched,
)
from cramera_bridge.plans.safety import RobotSafety
from cramera_bridge.plans.site import RobotSite
from cramera_bridge.plans.perception_reporting import PerceptionReporting
from cramera_bridge.plans.step_run import AttemptPlan, ScheduledStep, StepRun
from cramera_bridge.plans.steps import StepActions
from cramera_bridge.plans.workspace import RobotAnnotations
from cramera_bridge.plans.world import EmptyFloor, PlannedObjects
from cramera_bridge.scenes.bundle_world import PoseText
from cramera_protocol.bundle.acceptance import AcceptanceMetrics
from cramera_protocol.bundle.index import MAXIMUM_SCENE_NAME_LENGTH, SceneName
from cramera_protocol.geometry import Pose as PlannedPose
from cramph.executor import ExecutorExtension
from cramph.node import StatechartNode
from cramera_protocol.plan_builder import (
    ActionFieldKind,
    DemoDocument,
    Destination,
    PlacementMode,
    PlanDocument,
    PlannedRobot,
    PlanStep,
)
from cramera_protocol.robot_profile import CameraMount, RuntimeCheck
from cramera_protocol.validation import ValidatedGrounding
from semantic_digital_twin.robots.robot_parts import AbstractRobot, RobotCamera
from cramera_protocol.robot_task import RobotTask
from semantic_digital_twin.world import World
from semantic_digital_twin.world_description.world_entity import Body

PLACEMENT_TOLERANCE = 0.1
"""
How far, in metres, an object put down at a pose may end up from it.
"""

FIRST_REPEAT = 2
"""
The number the first repeated recording of a name carries.
"""

PLACEMENT_ERROR = "placementError"
"""
The measurement of how far an object ended from where a step put it, followed by the
step's identity.
"""

PLACED_POSITION = "placedPosition"
"""
The measurement of where an object a step put down ended once the plan ran, followed by
the step's identity.
"""

MEASUREMENT_SEPARATOR = "."
"""
Joins a measurement's name and the step it measures.
"""

# %% placements


@dataclass(frozen=True)
class Placement:
    """
    An object a step puts down at a pose, which the run's end is measured against.
    """

    step: PlanStep
    """
    The step.
    """

    object_identifier: str
    """
    The identity of the object put down.
    """

    pose: PlannedPose
    """
    Where the step puts it.
    """

    container: Optional[str] = None
    """
    The identity of the container the step lets the object go into at the pose, which
    it ends inside of, wherever the container is carried after; None for none.
    """


# %% robots


@dataclass(frozen=True)
class PlannedRobots:
    """
    The robots of a plan as the native scene of several robots, each under its own
    namespace.
    """

    plan: PlanDocument
    """
    The plan.
    """

    annotations: RobotAnnotations = field(default_factory=RobotAnnotations)
    """
    The workspace's robot annotations, which the plan names by class name.
    """

    def performing(self) -> PlannedRobot:
        """
        :return: The robot whose steps run: the selected one, else the first.
        """
        return self.plan.performing_robot()

    def placement(self, robot: PlannedRobot) -> RobotPlacement:
        """
        :param robot: A robot of the plan.
        :return: Its native placement under the namespace of its identity.
        """
        return RobotPlacement(
            namespace=robot.identifier,
            label=robot.label,
            robot_type=self.annotations.named(robot.model),
            pose=PoseText(robot.pose).native(None),
            joint_positions=dict(robot.joint_positions),
        )

    def scene(self) -> RobotScene:
        """
        :return: Every robot of the plan, the performing one selected.
        """
        return RobotScene(
            placements=[self.placement(robot) for robot in self.plan.robots],
            selected_namespace=self.performing().identifier,
        )


# %% worlds built once


@dataclass
class SceneWorlds:
    """
    The worlds of the plans' robots, each built once in a process and handed out as a
    deep copy, as a validation copies its twin; the world built is never handed out
    itself, so every copy starts as it was built.
    """

    built: Dict[str, World] = field(default_factory=dict)
    """
    The world built of each robot scene, by the scene's key, see
    :meth:`PlannedTaskDemo.scene_key`.
    """

    def world(self, key: Optional[str], build: Callable[[], World]) -> World:
        """
        :param key: The key of the robot scene, None for a scene not to be kept.
        :param build: Builds the world of the scene.
        :return: A copy of the world built of the scene, which is built first unless it
            was before; a new world for a scene without a key.
        """
        if key is None:
            return build()
        if key not in self.built:
            self.built[key] = build()
        return deepcopy(self.built[key])


# %% demo


@dataclass
class PlannedTaskDemo(RobotTaskDemo):
    """
    Runs a plan composed in the plan builder: its robots and objects in its environment,
    the performing robot's steps one after another.
    """

    collision_avoidance: bool = True
    """
    Whether every motion avoids collisions with the environment and the robot itself; a
    plan's run, its validation and its dry-run agree on it.
    """

    document: DemoDocument = field(kw_only=True)
    """
    The plan and where its environment was found.
    """

    robot_scene: RobotScene = field(kw_only=True)
    """
    The plan's robots.
    """

    bodies: Dict[str, Body] = field(default_factory=dict, init=False)
    """
    The plan's objects by identity once the world is built, and once the plan is built
    the objects its detection steps find by the references later steps name them with.
    """

    discovery: ActionDiscovery = field(default_factory=ActionDiscovery, kw_only=True)
    """
    Finds the native actions the steps name.
    """

    performed_steps: List[PlanStep] = field(default_factory=list, init=False)
    """
    The performing robot's steps as the plan was built: each arm left open given and
    each destination only known once grounded resolved to its pose.
    """

    retries: int = field(default=2, kw_only=True)
    """
    How often a failed step is attempted again before the plan is aborted.
    """

    regrounding_distance: float = field(default=0.02, kw_only=True)
    """
    How far, in metres, an object a step expects in place may lie from where the plan
    was grounded with it before the step is grounded anew.
    """

    run_log: RunLog = field(default_factory=RunLog, kw_only=True)
    """
    Where every attempt at a step is written.
    """

    step_run: Optional[StepRun] = field(default=None, init=False)
    """
    Runs the steps with retries, once the plan was built.
    """

    first_attempt: Optional[AttemptPlan] = field(default=None, init=False)
    """
    The plan of the first attempt at every step, once the plan was built.
    """

    validated_grounding: Optional[ValidatedGrounding] = field(
        default=None, kw_only=True
    )
    """
    The grounding a passed validation made of the plan, which a simulated run performs
    instead of grounding the plan again while it describes the run's plan and twin;
    None grounds the plan as it runs.
    """

    scene_worlds: Optional[SceneWorlds] = field(default=None, kw_only=True)
    """
    The robots' worlds built before, which :meth:`build_world` copies instead of
    building the robots anew; None builds them for every world.
    """

    @cached_property
    def discovered_actions(self) -> DiscoveredActions:
        """
        The workspace's actions, discovered once per run.
        """
        return self.discovery.discover()

    @classmethod
    def of_document(
        cls,
        document: DemoDocument,
        port: int,
        scene_worlds: Optional[SceneWorlds] = None,
    ) -> PlannedTaskDemo:
        """
        :param document: A plan the plan builder checked, and its environment.
        :param port: The port the run is published on.
        :param scene_worlds: The robots' worlds built before, see
            :attr:`scene_worlds`.
        :return: The demo; a plan in an environment bundle is recorded as
            ``<bundle>_<robot model>_<plan name>``, otherwise under the plan's name, each
            space of the name as ``_``.
        :raises EnvironmentBundleHoldsRobot: When the environment bundle holds a robot.
        """
        plan = document.plan
        robots = PlannedRobots(plan)
        performing = robots.performing()
        scene = robots.scene()
        fields = dict(
            robot=robots.placement(performing).specification(),
            task=plan.task or plan.name,
            port=port,
            document=document,
            robot_scene=scene,
            scene_worlds=scene_worlds,
        )
        if document.environment_directory is None:
            return cls(
                environment=EmptyFloor(),
                name=plan.file_name(),
                robot_task=RobotTask(robot=performing.model, task=plan.file_name()),
                **fields,
            )
        return cls.in_environment_bundle(
            Path(document.environment_directory),
            robot_name=performing.model,
            task_identifier=plan.file_name(),
            layout=document.environment_layout,
            **fields,
        )

    @property
    def plan(self) -> PlanDocument:
        """
        The plan the demo runs.
        """
        return self.document.plan

    def steps(self) -> List[PlanStep]:
        """
        :return: The performing robot's steps.
        """
        return PlannedRobots(self.plan).performing().steps

    @property
    def site(self) -> RobotSite:
        """
        Where the plan stands the performing robot, and the robot profile's zones.
        """
        return RobotSite.of_demo(self.document)

    def build_world(self) -> World:
        """
        :return: The world the execution reports from the real robot, which stands as
            it is and is named as the plan names it, holding the plan's objects; where
            no real robot is reached, a new world holding the environment, every robot
            at its start pose with its arms parked, as a physics run starts them and
            the real robot stands inside its workspaces, and the plan's objects: a robot
            whose arms stood out in its description's zero posture could start a run
            inside an object, which collision avoidance refuses to move from. A robot
            the plan gives a posture, as a plan continued from where a run left it
            does, stands in it instead, its grippers holding the objects the plan says
            they hold.
        """
        world = self.execution.reported_world()
        built = world is None
        if built:
            world = self.build_robots_world()
            StartingPosture.of_plan(self.plan).apply(world)
        else:
            self.robot_scene.selected_placement().name_reported_robot(world)
        self.bodies = PlannedObjects(
            self.plan.objects, grasp_closing_axis=self.document.grasp_closing_axis
        ).spawn(world=world)
        if built:
            for robot in self.plan.robots:
                HeldObjects(world).hold(robot.held_objects)
        return world

    def build_robots_world(self) -> World:
        """
        :return: A new world holding the environment and every robot at its start pose
            and posture: a copy of the one :attr:`scene_worlds` built of the same robots
            in the same environment, if it has them.
        """
        if self.scene_worlds is None:
            return self.robot_scene.build_world(self.environment)
        return self.scene_worlds.world(
            self.scene_key(), lambda: self.robot_scene.build_world(self.environment)
        )

    def scene_key(self) -> Optional[str]:
        """
        :return: What the robots' world is built from: every robot of the plan, its
            steps left out, and the robot performing; None for a plan in an environment
            bundle, whose files may change between two plans.
        """
        if self.document.environment_directory is not None:
            return None
        return json.dumps(
            {
                "robots": [
                    replace(robot, steps=[]).to_json() for robot in self.plan.robots
                ],
                "performing": self.robot_scene.selected_namespace,
            },
            sort_keys=True,
        )

    def performance(self, context: TaskContext) -> PlanPerformance:
        """
        Differs from :meth:`RobotTaskDemo.performance` in having every grasp detect its
        object first, whichever execution runs it, every detection wait for its answer
        as long as the robot profile's perception settings allow, and in holding every
        motion to the safety limits of the robot profile.

        Under a lenient runtime check, a robot whose camera sees the table without
        turning detects no object before the final approach of a grasp: each step
        detected its objects with the same camera just before it moved, see
        :meth:`StepRun.step_node`, and acts where they were found, or where the plan
        was grounded with them when they were not. The robot profile's camera mount
        says whether the camera turns; without one, a robot with a torso turns it. A
        robot without a camera never detects before a grasp, see
        :meth:`detects_before_grasp`.
        """
        performance = super().performance(context)
        performance.plan_transformations = [
            *(
                [DetectBeforeGrasp()]
                if self.detects_before_grasp(robot=context.robot)
                else []
            ),
            LimitHowLongDetectionsWait(
                answer_timeout=timedelta(
                    seconds=self.document.perception.answer_timeout
                )
            ),
        ]
        if self.document.safety is None:
            return performance
        performance.safety = self.robot_safety().envelope(context)
        return performance

    def detects_before_grasp(self, *, robot: AbstractRobot) -> bool:
        """
        :param robot: The robot performing the plan.
        :return: Whether each grasp of `robot` turns its camera to the object and
            detects it before the final approach: under a strict runtime check, or where
            its camera turns, as the robot profile's camera mount says or, without one,
            as a robot with a torso does; never for a robot without a camera.
        """
        if not any(isinstance(sensor, RobotCamera) for sensor in robot.all_sensors):
            return False
        camera_turns = (
            robot.get_torso_if_specified() is not None
            if self.document.camera_mount is None
            else self.document.camera_mount is CameraMount.HEAD
        )
        return (
            self.document.perception.runtime_check is RuntimeCheck.STRICT
            or camera_turns
        )

    def robot_safety(self) -> RobotSafety:
        """
        :return: The document's safety limits held to the performing robot where the
            plan stands it, at the real robot's tool speed when the run moves it.
        """
        return RobotSafety(
            limits=self.document.safety,
            site=self.site,
            on_the_real_robot=self.execution.reported_world() is not None,
        )

    def build_context(self, world: World) -> TaskContext:
        """
        Differs from :meth:`RobotTaskDemo.build_context` in performing with the plan's
        selected robot, which in the world a real robot reports is the one robot of its
        model, and in letting a gripper touch only the object its step acts on, while
        every motion and every step tried before the run avoids collisions where the
        demo has :attr:`collision_avoidance`, and in letting a gripper touch what it
        holds by friction, such as an object it grasped without lifting it, see
        :class:`AllowCollisionBetweenGrippersAndWhatTheyHoldByFriction`.
        """
        AllowCollisionBetweenGrippersAndWhatTheyHoldByFriction.put_in_force(world)
        placement = self.robot_scene.selected_placement()
        robot = (
            placement.resolve(world)
            if self.execution.reported_world() is None
            else placement.resolve_by_model(world)
        )
        return TaskContext(
            world=world,
            robot=robot,
            collision_avoidance=self.collision_avoidance,
            extensions=[
                PlanRewriting(transformations=[LetOnlyTheObjectTouchTheGripper()])
            ],
        )

    def build_plan(self, context: TaskContext) -> StatechartNode:
        """
        :param context: The world and the performing robot.
        :return: The performing robot's steps one after another, each its native action
            after the check of the objects it expects in place, and beside the monitor
            of its look-at.
        :raises StepNotGrounded: When a step leaves its arm open and the plan cannot be
            grounded.
        """
        steps = self.grounded_steps(context)
        self.performed_steps = [scheduled.resolved for scheduled in steps]
        self.bodies.update(
            DetectedObjects(
                context, self.bodies, self.discovered_actions, site=self.site
            ).resolve(self.performed_steps)
        )
        self.step_run = StepRun(
            context=context,
            bodies=self.bodies,
            actions=self.discovered_actions,
            site=self.site,
            run_log=self.run_log,
            retries=self.retries,
            regrounding_distance=self.regrounding_distance,
            steps=steps,
            safety=self.document.safety,
            runtime_check=self.document.perception.runtime_check,
            contact_carries_objects=self.execution.contact_carries_objects(),
        )
        self.first_attempt = self.step_run.attempt_plan(0)
        if self.document.safety is not None:
            envelope = self.robot_safety().envelope(context)
            self.run_log.write(
                SafetyWatched(
                    limits=[
                        constraint.constraint for constraint in envelope.constraints
                    ]
                )
            )
        self.step_run.announce()
        return self.first_attempt.plan

    def perform_plan(
        self,
        plan: StatechartNode,
        context: TaskContext,
        performance: PlanPerformance,
        extensions: Callable[[], List[ExecutorExtension]],
    ) -> None:
        """
        Differs from :meth:`RobotTaskDemo.perform_plan` in attempting a failed step
        again, in measuring where the steps as they were grounded last put their
        objects, and in reporting what RoboKudo answered every detection.

        :raises StepAbandoned: When a step failed every attempt it had.
        :raises SafetyConstraintViolated: When a motion broke a safety limit, which ends
            the run without another attempt.
        """
        reporting = self.perception_reporting()

        def reported_extensions() -> List[ExecutorExtension]:
            return [*extensions(), *reporting]

        self.step_run.perform(performance, reported_extensions, self.first_attempt)
        self.performed_steps = [scheduled.resolved for scheduled in self.step_run.steps]

    def perception_reporting(self) -> List[PerceptionReporting]:
        """
        :return: The reporting of every detection's answer to the run log, where
            RoboKudo answers the detections; none where the world model does.
        """
        answers = self.execution.perception_answers()
        if answers is None:
            return []
        return [
            PerceptionReporting(
                answers=answers, step_run=self.step_run, run_log=self.run_log
            )
        ]

    def grounded_steps(self, context: TaskContext) -> List[ScheduledStep]:
        """
        :param context: The world and the performing robot.
        :return: The performing robot's steps, each leaving its arm open naming the arm
            that reaches and each destination only known once grounded naming the pose
            it resolves to, as a grounding of the plan in a copy of the world on the
            twin's objects finds them, with the positions it expects its objects at. On
            the real robot the copy stands as its drivers report, since the world
            Giskard serves holds no joint positions before its first motion.
        :raises StepNotGrounded: When a step fails that grounding.
        """
        steps = self.steps()
        if not any(self.is_left_open(context, step) for step in steps):
            return [ScheduledStep(step=step, resolved=step) for step in steps]
        validated = self.validated_steps(steps)
        if validated is not None:
            self.run_log.note("Performing the grounding the plan's validation made.")
            return validated
        self.run_log.note(
            f"Grounding the plan afresh: {self.grounding_not_reused(steps)}."
        )
        started = time.monotonic()
        grounding = PlanGrounding(
            context=context,
            bodies=dict(self.bodies),
            actions=self.discovered_actions,
            perception=WorldPerception(reports_unseen_bodies=True),
            site=self.site,
            safety=self.document.safety,
        )
        if self.execution.reported_world() is not None:
            RealRobotInterface.configured(os.environ).reported_posture().apply(
                grounding.copied_context.world
            )
        grounded = grounding.ground(steps)
        self.run_log.note(f"Grounded the plan in {time.monotonic() - started:.1f} s.")
        for grounded_step in grounded:
            if not grounded_step.succeeded:
                validation = grounded_step.to_step_validation()
                raise StepNotGrounded(validation.step, validation.detail)
        return [
            ScheduledStep.from_grounded_step(grounded_step)
            for grounded_step in grounded
        ]

    def validated_steps(self, steps: List[PlanStep]) -> Optional[List[ScheduledStep]]:
        """
        :param steps: The performing robot's steps.
        :return: The steps as :attr:`validated_grounding` grounded them, where the
            execution performs a validation's grounding and it was made of exactly this
            plan in this twin and environment; None where the plan is to be grounded
            afresh, always on the real robot.
        """
        grounding = self.validated_grounding
        if self.grounding_not_reused(steps) is not None:
            return None
        return [
            ScheduledStep(
                step=step,
                resolved=grounded.resolved,
                expected_positions=dict(grounded.expected_positions),
            )
            for step, grounded in zip(steps, grounding.steps)
        ]

    def grounding_not_reused(self, steps: List[PlanStep]) -> Optional[str]:
        """
        :param steps: The performing robot's steps.
        :return: Why the run grounds its plan afresh rather than performing
            :attr:`validated_grounding`, or None when it performs it: only a simulation
            of exactly the validated plan in the same twin and environment does.
        """
        grounding = self.validated_grounding
        if grounding is None:
            return "no validation's grounding was handed over"
        if not self.execution.performs_validated_grounding():
            return "the real robot grounds its plan where it stands"
        if not grounding.describes(self.document):
            return "the plan or its environment changed since its validation"
        if [grounded.resolved.identifier for grounded in grounding.steps] != [
            step.identifier for step in steps
        ]:
            return "its steps are not the validated ones"
        return None

    def is_left_open(self, context: TaskContext, step: PlanStep) -> bool:
        """
        :param context: The world and the performing robot.
        :param step: A step of the performing robot.
        :return: Whether it leaves its arm open, or a destination only known once the
            plan is grounded.
        """
        arguments = StepActions(
            context, self.bodies, self.discovered_actions, site=self.site
        ).arguments_of(step)
        return arguments.find_open_arm_field() is not None or bool(
            arguments.late_destinations()
        )

    def on_record_saving(self) -> None:
        """
        Report in the run log that the run is over and its robot released, so the plan
        builder shows the run's record being saved rather than the run running.
        """
        self.run_log.write(RecordSaving())

    def on_refused(self, refusal: str) -> None:
        """
        Report in the run log that the robot was not ready and nothing moved, so the
        plan builder shows the refusal rather than a failed run.

        :param refusal: What is missing and what to do, as a person reads it.
        """
        self.run_log.write(RunRefused(refusal))

    def measure(self, context: TaskContext) -> AcceptanceMetrics:
        """
        Measure how far each object put down at a pose ended from it, or, put into a
        container, how far outside the container, and where it ended.

        :param context: The world after the plan ran.
        :return: The distances and the positions by step.
        :raises TaskFailed: When an object ended farther than
            :data:`PLACEMENT_TOLERANCE` from its pose, or outside the container it was
            put into.
        """
        measurements = {}
        for placement in self.placements():
            position = NumericPose.of_entity(
                context.world, self.bodies[placement.object_identifier]
            ).position
            if placement.container is not None:
                error = self.distance_outside(
                    context, placement.object_identifier, placement.container
                )
                if error > 0.0:
                    raise TaskFailed(
                        f"{placement.object_identifier} ended {error:.3f} m outside "
                        f"{placement.container}, which {placement.step.identifier} "
                        f"put it into"
                    )
            else:
                error = math.dist(position, placement.pose.to_json()[:3])
                if error > PLACEMENT_TOLERANCE:
                    raise TaskFailed(
                        f"{placement.object_identifier} ended {error:.3f} m from the "
                        f"pose of {placement.step.identifier}"
                    )
            measurements[
                MEASUREMENT_SEPARATOR.join((PLACEMENT_ERROR, placement.step.identifier))
            ] = error
            measurements[
                MEASUREMENT_SEPARATOR.join((PLACED_POSITION, placement.step.identifier))
            ] = list(position)
        return AcceptanceMetrics(measurements=measurements)

    def distance_outside(
        self, context: TaskContext, object_identifier: str, container: str
    ) -> float:
        """
        :param context: The world after the plan ran.
        :param object_identifier: The identity of an object put into a container.
        :param container: The container's identity.
        :return: How far, in metres, the object's origin ended outside the box around
            the container's shapes; 0 inside it.
        """
        container_body = self.bodies[container]
        container_T_object = context.world.compute_forward_kinematics_np(
            root=container_body, tip=self.bodies[object_identifier]
        )
        low, high = ContainerInterior(container_body).extent()
        position = container_T_object[:3, 3]
        return float(
            np.linalg.norm(np.maximum(0.0, np.maximum(low - position, position - high)))
        )

    def placements(self) -> Iterator[Placement]:
        """
        :return: The objects the performing robot's steps put down at a pose, as the
            plan was built: the first body of a step whose field accepting a surface
            names a pose.
        """
        for step in self.performed_steps or self.steps():
            schema = self.discovered_actions.named(step.action).schema
            objects = [
                step.values[offered.name]
                for offered in schema.fields
                if offered.kind is ActionFieldKind.BODY and offered.name in step.values
            ]
            if not objects:
                continue
            for offered in schema.fields:
                if not offered.accepts_surface or offered.name not in step.values:
                    continue
                destination = Destination.from_json(step.values[offered.name])
                if destination.placement is PlacementMode.POSE:
                    yield Placement(
                        step=step,
                        object_identifier=objects[0],
                        pose=destination.pose,
                        container=destination.container,
                    )

    def scene_name(self) -> str:
        """
        :return: The recording's name: the demo's name when it is a valid name, else
            the plan's, followed by ``_2``, ``_3`` and so on when the local scenes
            directory already holds it.
        """
        base = self.name if SceneName.is_valid(self.name) else self.plan.file_name()
        name = base
        repeat = FIRST_REPEAT
        while (self.locations.local_scenes / name).exists():
            suffix = f"{NAME_PART_SEPARATOR}{repeat}"
            name = f"{base[: MAXIMUM_SCENE_NAME_LENGTH - len(suffix)]}{suffix}"
            repeat += 1
        return SceneName(name).text
