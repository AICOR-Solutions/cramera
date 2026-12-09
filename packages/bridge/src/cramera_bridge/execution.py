"""
How a plan's motions are executed: kinematically simulated, or against a physics
simulation of the world in MuJoCo.

A generated plan demo runs the same plan whichever way it is executed; only the
execution differs, as the plan builder's run mode and the robot profile choose it by an
:class:`~cramera_protocol.robot_profile.ExecutorKind`. An execution sets the world up
for its kind while the plans run, and gives each plan the executor that runs it.

Executing on the real robot is another kind of execution: it starts Giskard to command
the robot, and the run's world is the one Giskard reports, kept in step with it.
"""

from __future__ import annotations

import os
import signal
from abc import ABC, abstractmethod
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from types import FrameType, MappingProxyType

import mujoco
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from typing_extensions import FrozenSet, Iterator, Optional, Sequence, Type

from coraplex.plans.executors import (
    KinematicallySimulatedPlanExecutor,
    PhysicallySimulatedPlanExecutor,
    PlanExecutor,
    RealRobotPlanExecutor,
)
from coraplex.robot_plans.plan_transformations import (
    DetectWithRoboKudo,
    LetContactCarryTheBodies,
    MoveStraightNearTheObject,
)
from cramera_bridge.exceptions import (
    ExecutionNotRunning,
    PerceptionEngineNotNamed,
    RealRobotNotReady,
    RealRunTerminated,
)
from cramera_bridge.plans.object_bodies import ObjectBodies
from cramera_bridge.holding import (
    AllowCollisionBetweenGrippersAndWhatTheyHoldByFriction,
    HeldObjects,
)
from cramera_bridge.plans.containers import ContainerContents
from cramera_bridge.real_robot import (
    ArmStandstill,
    GiskardChoice,
    GiskardProcess,
    RealRobotPreflight,
    RunningGiskard,
    STOP_SIGNALS,
)
from cramera_bridge.real_robot_interface import RealRobotInterface
from cramera_bridge.plans.robokudo_answers import RoboKudoAnswers
from cramera_bridge.ros_node import SpinningNode
from cramera_protocol.plan_builder import DemoDocument, PlanDocument, RequiredTopic
from cramera_protocol.robot_profile import BaseInPhysics, ExecutorKind
from cramph.context import StatechartContext
from cramph.executor import ExecutorExtension
from giskardpy.motion_statechart.monitors.safety_monitors import SafetyEnvelope
from robokudo.defs import PACKAGE_NAME
from robokudo.query_service import QueryService
from robokudo.utils.module_loader import ModuleLoader
from semantic_digital_twin.adapters.multi_sim import MujocoSim
from semantic_digital_twin.adapters.ros.world_fetcher import fetch_world_from_service
from semantic_digital_twin.adapters.ros.world_synchronizer import WorldSynchronizer
from semantic_digital_twin.datastructures.definitions import StaticJointState
from semantic_digital_twin.robots.robot_parts import AbstractRobot
from semantic_digital_twin.robots.walking import PhysicalBaseMode
from semantic_digital_twin.semantic_annotations.mixins import IsGraspable
from semantic_digital_twin.world import World
from semantic_digital_twin.world_description.connections import Connection6DoF
from semantic_digital_twin.world_description.contact import ContactParameters

PERCEPTION_ENGINE_VARIABLE = "CRAMERA_PERCEPTION_ENGINE"
"""
The environment variable naming the RoboKudo analysis engine a perceiving execution
perceives with.
"""

PERCEIVING_NODE_NAME = "cramera_perception_client"
"""
The name of the node a perceiving execution's plans reach RoboKudo through.
"""

# %% starting posture


@dataclass(frozen=True)
class StartingPosture:
    """
    The posture the arms and the torso of every robot of a world start a run in, where
    they declare one; necks keep their default pose, so a head turns only when the plan
    turns it. A robot its plan gives a posture of its own, as a plan continued from
    where a run left the robot does, keeps it.
    """

    posture: StaticJointState = StaticJointState.PARK
    """
    The posture, applied to every arm and torso that has one.
    """

    posed_namespaces: FrozenSet[str] = frozenset()
    """
    The namespaces of the robots that keep the posture their plan gives them.
    """

    @classmethod
    def of_plan(cls, plan: PlanDocument) -> StartingPosture:
        """
        :param plan: A plan.
        :return: The parked posture for every robot of the plan but those it gives a
            posture of their own.
        """
        return cls(
            posed_namespaces=frozenset(
                robot.identifier for robot in plan.robots if robot.joint_positions
            )
        )

    def apply(self, world: World) -> None:
        """
        :param world: The world before the run starts, the arms and torsos of every
            robot but those of :attr:`posed_namespaces` put in :attr:`posture`.
        """
        for robot in world.get_semantic_annotations_by_type(
            semantic_annotation_type=AbstractRobot
        ):
            if robot.root.name.prefix in self.posed_namespaces:
                continue
            parts = [*robot.all_arms, robot.get_torso_if_specified()]
            for part in parts:
                if part is not None and part.has_joint_state_of_type(
                    state_type=self.posture
                ):
                    part.get_joint_state_by_type(state_type=self.posture).apply_to(
                        world=world
                    )
        world.notify_state_change()


# %% execution


@dataclass
class PlanExecution(ABC):
    """
    One way of executing the motions of a task's plans.
    """

    @classmethod
    def of_kind(
        cls, kind: ExecutorKind, document: Optional[DemoDocument] = None
    ) -> PlanExecution:
        """
        :param kind: How the plans are to be executed.
        :param document: The demo whose plans are executed, whose robot profile's
            settings the execution takes; None for the default settings.
        :return: A new execution of that kind.
        """
        execution_type = EXECUTIONS[kind]
        if document is None:
            return execution_type()
        return execution_type.from_document(document)

    @classmethod
    def from_document(cls, document: DemoDocument) -> PlanExecution:
        """
        :param document: The demo whose plans are executed.
        :return: A new execution with the settings the demo's robot profile gives it;
            the default ones unless a kind of execution reads a setting.
        """
        return cls()

    @contextmanager
    def attached(self) -> Iterator[None]:
        """
        Reach the robot the plans move while the block runs the whole task, its world
        built inside; a simulated execution reaches nothing.
        """
        yield

    @contextmanager
    def attached_when_ready(self) -> Iterator[Optional[str]]:
        """
        Reach the robot as :meth:`attached` does, unless its check finds it not ready.

        :return: None while the robot is reached; else why the robot is not ready, as a
            person reads it, and the block must not perform anything, as nothing
            reaches the robot.
        """
        with self.attached():
            yield None

    def reported_world(self) -> Optional[World]:
        """
        :return: The world as the robot reports it while :meth:`attached`, which the
            task is performed in; None where the task builds its world itself.
        """
        return None

    def perception_answers(self) -> Optional[RoboKudoAnswers]:
        """
        :return: RoboKudo's answers to the plans' detections while plans are performed,
            where RoboKudo answers them; None where the world model does.
        """
        return None

    def performs_validated_grounding(self) -> bool:
        """
        :return: Whether a run may perform the grounding a passed validation made of
            the same plan in the same twin, rather than grounding the plan again; only
            a simulation may, whose world is the twin the validation grounded in.
        """
        return False

    def contact_carries_objects(self) -> bool:
        """
        :return: Whether a running physics carries the objects the plans move, so an
            object let go above a container falls into it and moves with it by
            contact, rather than the world model hanging it from the container.
        """
        return False

    @contextmanager
    def running(self, world: World) -> Iterator[None]:
        """
        Set the world up for this execution while the block performs the task's plans.

        :param world: The world the plans are performed in.
        """
        yield

    @abstractmethod
    def executor(
        self,
        context: StatechartContext,
        collision_avoidance: bool,
        extensions: Sequence[ExecutorExtension],
        safety: SafetyEnvelope,
    ) -> PlanExecutor:
        """
        :param context: The context of the plan the executor runs; it serves one
            executor.
        :param collision_avoidance: Whether every motion avoids collisions with the
            environment.
        :param extensions: Added to the executor.
        :param safety: The safety constraints every motion of the plan is held to.
        :return: A new executor running one plan, inside :meth:`running`.
        """


@dataclass
class KinematicExecution(PlanExecution):
    """
    Moves the world kinematically, as fast as the controller computes the motions.
    """

    def performs_validated_grounding(self) -> bool:
        return True

    def executor(
        self,
        context: StatechartContext,
        collision_avoidance: bool,
        extensions: Sequence[ExecutorExtension],
        safety: SafetyEnvelope,
    ) -> PlanExecutor:
        return KinematicallySimulatedPlanExecutor(
            context=context,
            collision_avoidance=collision_avoidance,
            extensions=list(extensions),
            safety=safety,
        )


@dataclass
class PhysicalExecution(PlanExecution):
    """
    Runs the motions against MuJoCo physics, stepped from the control loop, as the
    MuJoCo runner of coraplex's Tracy demos does: the servos take every command as their
    set point, and an object is held by friction alone.

    The world is published to the viewer rather than shown in a MuJoCo window.
    """

    starting_posture: StaticJointState = StaticJointState.PARK
    """
    The posture every arm starts the run in.

    A robot's description leaves its arms where the servos cannot carry them out of,
    such as stretched through its own table.
    """

    step_size: float = 1e-3
    """
    How long one physics step lasts, in seconds.
    """

    friction_cone: mujoco.mjtCone = mujoco.mjtCone.mjCONE_ELLIPTIC
    """
    The friction cone of the contacts: the exact elliptic one, where the default pyramid
    lets a squeezed object creep between the pads.
    """

    impedance_ratio: float = 10.0
    """
    How much harder sliding is than pressing in, as MuJoCo advises for grasping with an
    elliptic cone.
    """

    no_slip_iterations: int = 10
    """
    Passes spent removing the slip soft contacts leave, so a held object stays where the
    pads hold it.
    """

    settling_duration: timedelta = field(default_factory=lambda: timedelta(seconds=0.5))
    """
    How long the objects are left to come to rest before the first plan runs.
    """

    headless: bool = True
    """
    Whether the physics runs without a MuJoCo window of its own.
    """

    draws_scenery_meshes: bool = False
    """
    Whether the physics builds the meshes only drawing the scenery, such as a scanned
    building: no camera renders a run that does not perceive, so the scenery collides
    by its colliders alone and its meshes are neither loaded nor kept.
    """

    base_in_physics: BaseInPhysics = BaseInPhysics.WALKING
    """
    How the physics moves the base of a robot that walks on legs.
    """

    posed_namespaces: FrozenSet[str] = frozenset()
    """
    The namespaces of the robots that start in the posture their plan gives them rather
    than in :attr:`starting_posture`.
    """

    simulation: Optional[MujocoSim] = field(default=None, init=False)
    """
    The running physics while plans are performed, else None.
    """

    @classmethod
    def from_document(cls, document: DemoDocument) -> PhysicalExecution:
        """
        Differs from :meth:`PlanExecution.from_document` in moving a walking robot's
        base as the robot profile chooses, and in starting each robot the plan gives a
        posture in it.
        """
        posed = StartingPosture.of_plan(document.plan).posed_namespaces
        if document.base_in_physics is None:
            return cls(posed_namespaces=posed)
        return cls(base_in_physics=document.base_in_physics, posed_namespaces=posed)

    def performs_validated_grounding(self) -> bool:
        return True

    def contact_carries_objects(self) -> bool:
        return True

    def held_base_note(self) -> Optional[str]:
        """
        :return: What the run reports about a walking robot whose pelvis the physics
            holds, naming the hold a simulation shortcut; None where nothing holds it.
        """
        match self.base_in_physics:
            case BaseInPhysics.FIXED:
                return (
                    "Physics: the walking robot's pelvis is held where it starts "
                    "(simulation shortcut)."
                )
            case BaseInPhysics.WALK_THEN_FIX:
                return (
                    "Physics: the walking robot walks on its legs; its pelvis is held "
                    "after walking (simulation shortcut)."
                )
            case BaseInPhysics.WALKING:
                return None

    @contextmanager
    def running(self, world: World) -> Iterator[None]:
        """
        Put the arms in their starting posture, let the free objects be held by
        friction, start the physics with every gripper holding an object commanded
        closed on it and let the objects settle; stop it when the block ends.

        :param world: The world the plans are performed in.
        """
        self.prepare(world)
        simulation = MujocoSim(
            world=world,
            headless=self.headless,
            step_size=self.step_size,
            cone=self.friction_cone,
            impratio=self.impedance_ratio,
            noslip_iterations=self.no_slip_iterations,
            draws_scenery_meshes=self.draws_scenery_meshes,
            walking_mode=PhysicalBaseMode(self.base_in_physics),
        )
        simulation.start_stepped_simulation(
            commanded_joint_states=HeldObjects(world).gripping_joint_states()
        )
        note = self.held_base_note()
        if simulation.walking and note is not None:
            print(note, flush=True)
        self.simulation = simulation
        try:
            simulation.step_simulation(duration=self.settling_duration)
            yield
        finally:
            self.simulation = None
            simulation.stop_simulation()

    def prepare(self, world: World) -> None:
        """
        Park the arms (see :class:`StartingPosture`), let friction hold what grippers
        hold and contact carry what containers hold, and give every body of every free
        graspable object the contact a gripper holds by friction, unless its geometry
        declares its own.

        :param world: The world before the physics starts.
        """
        StartingPosture(self.starting_posture, self.posed_namespaces).apply(world)
        HeldObjects(world).let_friction_hold()
        AllowCollisionBetweenGrippersAndWhatTheyHoldByFriction.put_in_force(world)
        ContainerContents(world).let_contact_carry()
        ContactParameters.create_for_grasped_object().apply_to(
            bodies=(
                body
                for graspable in world.get_semantic_annotations_by_type(
                    semantic_annotation_type=IsGraspable
                )
                if isinstance(graspable.root.parent_connection, Connection6DoF)
                for body in ObjectBodies(graspable.root).with_collision()
            )
        )

    def executor(
        self,
        context: StatechartContext,
        collision_avoidance: bool,
        extensions: Sequence[ExecutorExtension],
        safety: SafetyEnvelope,
    ) -> PlanExecutor:
        """
        :raises ExecutionNotRunning: Outside :meth:`running`, where no physics runs.
        """
        if self.simulation is None:
            raise ExecutionNotRunning(ExecutorKind.PHYSICS)
        return PhysicallySimulatedPlanExecutor(
            context=context,
            simulation=self.simulation,
            collision_avoidance=collision_avoidance,
            extensions=list(extensions),
            safety=safety,
        )


@dataclass
class PerceivingPhysicalExecution(PhysicalExecution):
    """
    Runs the motions in physics as :class:`PhysicalExecution` does, and answers the
    plans' detections the way the real robot does: a RoboKudo analysis engine looks
    through the robot's camera, rendered from the simulated world, over RoboKudo's query
    action.
    """

    draws_scenery_meshes: bool = True
    """
    The robot's camera renders the scenery, so its meshes are built.
    """

    analysis_engine: str = field(
        default_factory=lambda: os.environ.get(PERCEPTION_ENGINE_VARIABLE, "")
    )
    """
    The module of RoboKudo's analysis engines that perceives, such as ``tracy_cubes``.
    """

    ros_node: Optional[Node] = field(default=None, init=False)
    """
    The node the plans reach RoboKudo through while plans are performed, else None.
    """

    answers: Optional[RoboKudoAnswers] = field(default=None, init=False)
    """
    RoboKudo's answers to the plans' detections while plans are performed, else None.
    """

    @contextmanager
    def running(self, world: World) -> Iterator[None]:
        """
        Differs from :meth:`PhysicalExecution.running` in also answering RoboKudo's
        query action from the analysis engine while the block runs.

        :raises PerceptionEngineNotNamed: When no analysis engine is named.
        """
        if not self.analysis_engine:
            raise PerceptionEngineNotNamed(PERCEPTION_ENGINE_VARIABLE)
        with super().running(world), ExitStack() as perceiving:
            node = perceiving.enter_context(
                SpinningNode(PERCEIVING_NODE_NAME).running()
            )
            service = QueryService(
                analysis_engine=ModuleLoader().load_ae(
                    ros_pkg_name=PACKAGE_NAME, module_name=self.analysis_engine
                ),
                world=world,
            )
            service.start()
            perceiving.callback(service.stop)
            self.answers = RoboKudoAnswers(node).start()
            perceiving.callback(self.answers.stop)
            perceiving.callback(setattr, self, "answers", None)
            self.ros_node = node
            perceiving.callback(setattr, self, "ros_node", None)
            yield

    def perception_answers(self) -> Optional[RoboKudoAnswers]:
        return self.answers

    def executor(
        self,
        context: StatechartContext,
        collision_avoidance: bool,
        extensions: Sequence[ExecutorExtension],
        safety: SafetyEnvelope,
    ) -> PlanExecutor:
        """
        Differs from :meth:`PhysicalExecution.executor` in answering every detection of
        the plan with RoboKudo.
        """
        if self.simulation is None or self.ros_node is None:
            raise ExecutionNotRunning(ExecutorKind.PERCEIVED_PHYSICS)
        return PhysicallySimulatedPlanExecutor(
            context=context,
            simulation=self.simulation,
            collision_avoidance=collision_avoidance,
            extensions=list(extensions),
            safety=safety,
            ros_node=self.ros_node,
            plan_adaptations=[
                MoveStraightNearTheObject(),
                LetContactCarryTheBodies(),
                DetectWithRoboKudo(),
            ],
        )


@dataclass
class RealExecution(PlanExecution):
    """
    Moves the real robot: Giskard, started for the task, commands its controllers and
    its grippers' drivers, the task's world is the one Giskard reports and follows the
    robot's joint positions, and RoboKudo answers the plans' detections.

    The robot starts where it stands; nothing parks it before the first plan.
    """

    giskard_choice: GiskardChoice = field(
        default_factory=lambda: GiskardChoice.from_environment(os.environ)
    )
    """
    Which of the robot's Giskards the run starts.
    """

    world_fetch_timeout: float = 60.0
    """
    How long, in seconds, Giskard may take to serve its world once started; it served
    it within ten seconds in the rehearsals, and a request left unanswered is sent
    again.
    """

    node_name: str = "cramera_real_robot"
    """
    The name of the node the plans reach Giskard and RoboKudo through.
    """

    required_topics: Sequence[RequiredTopic] = ()
    """
    The topics the steps of the plans need published on the real robot, which its
    preflight checks.
    """

    world: Optional[World] = field(default=None, init=False)
    """
    The world Giskard reports while :meth:`attached`, else None.
    """

    ros_node: Optional[Node] = field(default=None, init=False)
    """
    The node the plans reach Giskard through while :meth:`attached`, else None.
    """

    standstill: ArmStandstill | None = field(default=None, init=False)
    """
    Holds the arms still between the plans while :meth:`attached`, else None.
    """

    answers: Optional[RoboKudoAnswers] = field(default=None, init=False)
    """
    RoboKudo's answers to the plans' detections while :meth:`attached`, else None.
    """

    terminated: bool = field(default=False, init=False)
    """
    Whether SIGTERM asked the run to end; no plan is performed any more once it did,
    even when something the run called caught the :class:`RealRunTerminated`.
    """

    @contextmanager
    def attached(self) -> Iterator[None]:
        """
        Reach the robot as :meth:`attached_when_ready` does.

        :raises RealRobotNotReady: When the preflight misses a driver the run needs.
        :raises RealRunTerminated: When SIGTERM ended the block.
        """
        with self.attached_when_ready() as refusal:
            if refusal is not None:
                raise RealRobotNotReady(refusal)
            yield

    @contextmanager
    def attached_when_ready(self) -> Iterator[Optional[str]]:
        """
        End every Giskard an earlier run of this platform left behind, check the robot's
        drivers, start Giskard and keep the world it serves in step with it while the
        block runs, holding the arms still while no plan runs. When the block ends, or
        SIGTERM ends it, Giskard is interrupted, so it commands zero velocities, and
        ended; then every arm is commanded zero velocities once more, in case Giskard had
        to be killed.

        What reaches the robot is read from the robot profile and the robot's
        description (:class:`RealRobotInterface`) before anything else. A preflight
        that misses a driver the run needs refuses the run before Giskard starts and
        before anything commands the arms, zero velocities included.

        :return: None while the robot is reached; the preflight's refusal otherwise.
        :raises RealRobotNotDescribed: When the deployment does not say how the robot
            is reached; nothing was started then.
        :raises RealRunTerminated: When SIGTERM ended the block.
        """
        interface = RealRobotInterface.configured(os.environ)
        with ExitStack() as attached:
            for pid in RunningGiskard.end_left_behind():
                print(f"Ended a Giskard an earlier run left behind (pid {pid}).")
            node = attached.enter_context(
                SpinningNode(self.node_name, MultiThreadedExecutor).running()
            )
            report = self.preflight(interface).check(node)
            if not report.ready:
                print(report.to_text(), flush=True)
                yield report.refusal(interface.guide)
                return
            attached.enter_context(self.ended_by_termination())
            halt = attached.enter_context(interface.halt().ready(node))
            attached.callback(halt.command)
            standstill = attached.enter_context(ArmStandstill(halt).holding())
            attached.enter_context(
                GiskardProcess(interface.giskard(self.giskard_choice)).running()
            )
            world = fetch_world_from_service(
                node=node, timeout_seconds=self.world_fetch_timeout
            )
            attached.callback(WorldSynchronizer(_world=world, node=node).close)
            self.answers = RoboKudoAnswers(node).start()
            attached.callback(self.answers.stop)
            self.world = world
            self.ros_node = node
            self.standstill = standstill
            attached.callback(self.detach)
            yield None

    @classmethod
    def from_document(cls, document: DemoDocument) -> RealExecution:
        """
        Differs from :meth:`PlanExecution.from_document` in checking the topics the
        demo's steps need on the real robot.
        """
        return cls(required_topics=list(document.required_topics))

    def preflight(self, interface: RealRobotInterface) -> RealRobotPreflight:
        """
        :param interface: How the robot is reached.
        :return: The check of the drivers before the run reaches the robot: those
            every run moving the real arms needs, the arm watchdog among them, and the
            topics of :attr:`required_topics`.
        """
        return interface.preflight(
            self.giskard_choice,
            requires_arm_watchdog=True,
            required_topics=self.required_topics,
        )

    @contextmanager
    def ended_by_termination(self) -> Iterator[None]:
        """
        Turn SIGTERM into :class:`RealRunTerminated` while the block runs, also in a
        process started with the stop signals blocked, which it would never receive
        otherwise; the earlier handler is restored afterwards, the signals stay
        unblocked.
        """
        with ExitStack() as ended:
            ended.callback(
                signal.signal, signal.SIGTERM, signal.getsignal(signal.SIGTERM)
            )
            signal.signal(signal.SIGTERM, self.terminate)
            signal.pthread_sigmask(signal.SIG_UNBLOCK, STOP_SIGNALS)
            yield

    def terminate(self, signal_number: int, frame: Optional[FrameType]) -> None:
        """
        End a run asked to end, ignoring further requests while it halts the robot.

        :param signal_number: The signal received.
        :param frame: The frame the signal interrupted.
        :raises RealRunTerminated: Always, so the run unwinds through :meth:`attached`.
        """
        self.terminated = True
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        raise RealRunTerminated()

    def detach(self) -> None:
        """
        Forget the world, the node, the standstill and RoboKudo's answers once the robot
        is no longer reached.
        """
        self.world = None
        self.ros_node = None
        self.standstill = None
        self.answers = None

    def reported_world(self) -> Optional[World]:
        return self.world

    def perception_answers(self) -> Optional[RoboKudoAnswers]:
        return self.answers

    def executor(
        self,
        context: StatechartContext,
        collision_avoidance: bool,
        extensions: Sequence[ExecutorExtension],
        safety: SafetyEnvelope,
    ) -> PlanExecutor:
        """
        :raises RealRunTerminated: Once SIGTERM asked the run to end, so no further
            plan reaches Giskard, not even a retry after the ending was caught.
        :raises ExecutionNotRunning: Outside :meth:`attached`, where Giskard does not
            run.
        """
        if self.terminated:
            raise RealRunTerminated()
        if self.ros_node is None:
            raise ExecutionNotRunning(ExecutorKind.REAL)
        return RealRobotPlanExecutor(
            context=context,
            ros_node=self.ros_node,
            collision_avoidance=collision_avoidance,
            extensions=[*extensions, self.standstill],
            safety=safety,
        )


EXECUTIONS: MappingProxyType[ExecutorKind, Type[PlanExecution]] = MappingProxyType(
    {
        ExecutorKind.KINEMATIC: KinematicExecution,
        ExecutorKind.PHYSICS: PhysicalExecution,
        ExecutorKind.PERCEIVED_PHYSICS: PerceivingPhysicalExecution,
        ExecutorKind.REAL: RealExecution,
    }
)
"""
The execution of each executor kind.
"""
