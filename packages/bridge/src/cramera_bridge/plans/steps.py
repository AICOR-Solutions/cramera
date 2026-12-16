"""
A plan's steps as the native coraplex actions they name: each value converted by the
kind and type of its field, an arm into the robot's part, an object into its body, its
annotation or the grasp of it closest to the robot, a gripper and its state into the
gripper's configuration, a region into its box, a kind of object into the annotation its
objects carry, the constraints' switches turned on, and the action constructed with
keyword arguments.

A step leaving its arm to be chosen becomes a statement grounded to the arm that
reaches.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from typing_extensions import Any, Callable, Dict, Iterable, List, Optional, Tuple

from coraplex.querying.grasp_closeness import GraspsByCloseness
from coraplex.querying.grasp_side import GraspsFromTheArmsSide
from coraplex.querying.predicates import GripperHolds
from coraplex.robot_plans.actions.base import Action
from coraplex.robot_plans.mixins import HasGraspCandidateParameter
from cramph.composites import StatementNode
from cramera_bridge.names import ENUM_NAMES
from cramera_bridge.performing import TaskContext
from cramera_bridge.plans.actions import (
    DiscoveredAction,
    DiscoveredActions,
    GripperConfigurationPart,
)
from cramera_bridge.plans.arms import ArmField, Arms, RobotArms
from cramera_bridge.plans.grasp_preference import (
    GRASP_PREFERENCE_FIELD,
    GraspPreference,
)
from cramera_bridge.plans.object_types import ObjectType
from cramera_bridge.plans.placing import PlacingTargets
from cramera_bridge.plans.regions import RegionBoxes
from cramera_bridge.plans.site import RobotSite
from cramera_bridge.plans.surfaces import SurfaceTargets
from cramera_bridge.plans.world import OBJECT_TYPE_ANNOTATIONS, PlannedObjects
from cramera_bridge.exceptions import (
    AnnotationNotInWorld,
    ObjectNotGraspable,
    ObjectOfAnotherKind,
    PlaceTaken,
    PlacementNotFound,
)
from cramera_bridge.geometry import NumericPose, xyz_quaternion
from cramera_protocol.detection import DetectionRegion
from cramera_protocol.geometry import Pose as PlannedPose
from cramera_protocol.plan_builder import (
    ActionField,
    ActionFieldKind,
    Destination,
    PlacementMode,
    PlanStep,
)
from krrood.entity_query_language.factories import a, variable, variable_from
from semantic_digital_twin.grasping.grasp_candidates import GraspCandidate
from semantic_digital_twin.semantic_annotations.mixins import HasRootBody, IsGraspable
from semantic_digital_twin.robots.robot_parts import Arm
from semantic_digital_twin.world_description.geometry import VolumetricBoundingBox
from krrood_spatial_math.spatial_types import Pose3Dimensional
from krrood_spatial_math.spatial_types_2_dimensional import Pose2Dimensional
from semantic_digital_twin.world_description.world_entity import (
    Body,
    KinematicStructureEntity,
    SemanticAnnotation,
)

# %% one step


@dataclass(frozen=True)
class StepArguments:
    """
    The keyword arguments of one step's action, converted from the step's values.
    """

    context: TaskContext
    """
    The world and the robot that performs the step.
    """

    bodies: Dict[str, Body]
    """
    The plan's objects by their identity.
    """

    action: DiscoveredAction
    """
    The step's action with its schema and field types.
    """

    step: PlanStep
    """
    The step.
    """

    site: RobotSite = field(default_factory=RobotSite)
    """
    Where the plan stands the robot, and the robot profile's zones.
    """

    carrying_arm: Optional[Arms] = None
    """
    The arm an earlier step of the plan took the object the step acts on with, which
    a field taking one arm the step leaves open is given when no arm holds the object
    yet; None when no earlier step names one.
    """

    def arguments(self) -> Dict[str, Any]:
        """
        :return: A value for every field the step gives, a gripper configuration for
            the gripper and state it names, True for every switch its constraints turn
            on, and, for a step preferring them, the grasps of its object from the side
            of its arm in place of the closest one, see :meth:`ranks_grasps`; fields the
            step leaves out keep the action's defaults.
        """
        converters: Dict[ActionFieldKind, Callable[[ActionField, Any], Any]] = {
            ActionFieldKind.BODY: self.body,
            ActionFieldKind.ANNOTATION: self.annotation,
            ActionFieldKind.ENUM: self.member,
            ActionFieldKind.POSE: self.pose,
            ActionFieldKind.POSE_OR_SURFACE: self.poses,
            ActionFieldKind.NUMBER: self.plain,
            ActionFieldKind.INTEGER: self.plain,
            ActionFieldKind.BOOLEAN: self.plain,
            ActionFieldKind.TEXT: self.plain,
            ActionFieldKind.REGION: self.region,
        }
        schema = self.action.schema
        beside = self.action.offered_beside_the_action()
        values = self.values()
        converted = {
            offered.name: converters[offered.kind](offered, values[offered.name])
            for offered in schema.fields
            if offered.name in values
        }
        arguments = {
            self.action.field_name(identifier): value
            for identifier, value in converted.items()
            if identifier not in beside
        }
        for name, configured in self.action.configurations.items():
            if all(identifier in converted for identifier in configured.values()):
                arguments[name] = converted[
                    configured[GripperConfigurationPart.GRIPPER]
                ].default_configuration(
                    state_type=converted[configured[GripperConfigurationPart.MOTION]]
                )
        for constraint in self.step.constraints:
            if constraint.switch is not None and self.is_switch(constraint.switch):
                arguments[self.action.field_name(constraint.switch)] = True
        if self.ranks_grasps():
            self.rank_grasps_from_the_arms_side(arguments)
        return arguments

    def grasp_preference(self) -> GraspPreference:
        """
        :return: The grasps the step prefers, as its :data:`GRASP_PREFERENCE_FIELD`
            names them; the closest one where it names none.
        """
        given = self.step.values.get(GRASP_PREFERENCE_FIELD)
        if not self.action.offers_grasp_preference or given is None:
            return GraspPreference.CLOSEST
        return ENUM_NAMES.member(GraspPreference, given)

    def ranks_grasps(self) -> bool:
        """
        :return: Whether the step's action is given the grasps of its object ranked
            from the side of its arm, to be tried in that order: where the step prefers
            them and names the arm, or leaves it to be chosen.
        """
        return (
            self.grasp_preference() is GraspPreference.FROM_THE_ARMS_SIDE
            and self.ranking_arm_field() is not None
        )

    def ranking_arm_field(self) -> Optional[ActionField]:
        """
        :return: The first field taking one arm, not its end effector, that the step
            gives a value; None when it gives none.
        """
        values = self.values()
        return next(
            (
                offered
                for offered in self.single_arm_fields()
                if offered.name in values
                and ArmField(self.action.field_types[offered.name]).part() is Arm
            ),
            None,
        )

    def rank_grasps_from_the_arms_side(self, arguments: Dict[str, Any]) -> None:
        """
        Give every grasp in `arguments` as the grasps of its object from the side of
        the arm in `arguments`, see
        :class:`~coraplex.querying.grasp_side.GraspsFromTheArmsSide`; an arm left to be
        chosen ranks them for each arm it may be.

        :param arguments: The step's arguments, each grasp the closest one.
        """
        arm = arguments[self.action.field_name(self.ranking_arm_field().name)]
        for offered in self.action.schema.fields:
            name = self.action.field_name(offered.name)
            if (
                self.action.field_types.get(offered.name) is not GraspCandidate
                or name not in arguments
            ):
                continue
            graspable = arguments[name].graspable
            if isinstance(arm, Arm):
                arguments[name] = variable(
                    GraspCandidate,
                    domain=GraspsFromTheArmsSide(graspable=graspable, arm=arm)(),
                )
            else:
                arguments[name] = variable_from(
                    GraspsFromTheArmsSide(graspable=graspable, arm=arm)
                )

    def find_open_arm_field(self) -> Optional[str]:
        """
        :return: The identifier of the field taking one arm, or one arm's end effector,
            whose arm the step leaves to be chosen; None when it chooses every arm
            itself.
        """
        values = self.values()
        for offered in self.single_arm_fields():
            if (
                offered.name in values
                and ENUM_NAMES.member(Arms, values[offered.name]) is Arms.AUTOMATIC
            ):
                return offered.name
        return None

    def single_arm_fields(self) -> List[ActionField]:
        """
        :return: The fields of the step's action taking one arm, or one arm's end
            effector.
        """
        return [
            offered
            for offered in self.action.schema.fields
            if ArmField(self.action.field_types.get(offered.name)).part() is not None
            and not ArmField(self.action.field_types.get(offered.name)).takes_several()
        ]

    def values(self) -> Dict[str, Any]:
        """
        :return: The step's values, where a field taking one arm that the step leaves
            to be chosen, or leaves out though the action needs it, is given the arm
            that holds the object the step acts on, else the :attr:`carrying_arm`,
            unless the step :meth:`takes_hold`; when neither is known, a field left out
            that the action needs is left to be chosen.
        """
        values = dict(self.step.values)
        holding = (
            None if self.takes_hold() else self.holding_arms() or self.carrying_arm
        )
        for offered in self.single_arm_fields():
            given = values.get(offered.name)
            if (
                given is not None
                and ENUM_NAMES.member(Arms, given) is not Arms.AUTOMATIC
            ):
                continue
            if holding is not None:
                values[offered.name] = ENUM_NAMES.member_identifier(Arms, holding)
            elif given is None and offered.required:
                values[offered.name] = ENUM_NAMES.member_identifier(
                    Arms, Arms.AUTOMATIC
                )
        return values

    def held_arm_values(self) -> Dict[str, Any]:
        """
        :return: The value of each field taking one arm that :meth:`values` gives the
            arm holding the object the step acts on, in place of the step's own.
        """
        values = self.values()
        return {
            offered.name: values[offered.name]
            for offered in self.single_arm_fields()
            if offered.name in values
            and values[offered.name] != self.step.values.get(offered.name)
            and ENUM_NAMES.member(Arms, values[offered.name]) is not Arms.AUTOMATIC
        }

    def takes_hold(self) -> bool:
        """
        :return: Whether the step's action closes a gripper on something, which a
            gripper already holding an object cannot do, so the step chooses its arm
            among the free ones rather than taking the arm holding its object.
        """
        return issubclass(self.action.action_class, HasGraspCandidateParameter)

    def holding_arms(self) -> Optional[Arms]:
        """
        :return: The side of the arm whose gripper holds the object the step acts on,
            or None when no arm holds it or the step acts on no object.
        """
        body = self.acted_on()
        if body is None:
            return None
        arm = self.arm_holding(body)
        if arm is None:
            return None
        return RobotArms(self.context.robot).find_side(arm)

    def arm_holding(self, body: Body) -> Optional[Arm]:
        """
        :param body: An object of the plan.
        :return: The arm whose gripper holds it, or None when no gripper does.
        """
        return next(
            (
                arm
                for arm in self.context.robot.all_arms
                if GripperHolds(end_effector=arm.end_effector, body=body)()
            ),
            None,
        )

    def is_held(self, identifier: str) -> bool:
        """
        :param identifier: An object's identity, or a reference to one.
        :return: Whether a gripper holds the object of the plan of that identity.
        """
        body = self.bodies.get(identifier)
        return body is not None and self.arm_holding(body) is not None

    def acted_on(self) -> Optional[Body]:
        """
        :return: The first object of the plan the step names, or None.
        """
        return next(
            (
                self.bodies[self.step.values[offered.name]]
                for offered in self.action.schema.fields
                if offered.kind is ActionFieldKind.BODY
                and self.step.values.get(offered.name) in self.bodies
            ),
            None,
        )

    def is_switch(self, name: str) -> bool:
        """
        :param name: A field name a constraint turns on.
        :return: Whether the action has a boolean field of that name.
        """
        offered = self.action.schema.field_named(name)
        return offered is not None and offered.kind is ActionFieldKind.BOOLEAN

    def body(
        self, offered: ActionField, value: str
    ) -> Body | HasRootBody | GraspCandidate:
        """
        :param offered: A field taking an object of the plan.
        :param value: An object's identity.
        :return: The object as the field's type takes it: its body, its annotation, or
            the grasp of it closest to the robot.
        :raises ObjectNotGraspable: When the field takes a graspable object or its
            grasp, and the object is not graspable.
        :raises ObjectOfAnotherKind: When the field takes an annotation the object does
            not carry.
        """
        body = self.bodies[value]
        field_type = self.action.field_types[offered.name]
        if issubclass(field_type, Body):
            return body
        annotation = PlannedObjects.object_annotation(body=body)
        if field_type is GraspCandidate:
            if not isinstance(annotation, IsGraspable):
                raise ObjectNotGraspable(value)
            return self.grasp(value, annotation)
        if field_type is IsGraspable and not isinstance(annotation, IsGraspable):
            raise ObjectNotGraspable(value)
        if not isinstance(annotation, field_type):
            raise ObjectOfAnotherKind(identifier=value, expected=field_type.__name__)
        return annotation

    def annotation(self, offered: ActionField, value: str) -> SemanticAnnotation:
        """
        :param offered: An annotation field.
        :param value: The name of an annotation of the field's class.
        :return: The world's annotation of that class and name.
        :raises AnnotationNotInWorld: When the world has none.
        """
        annotation_class = self.action.field_types[offered.name]
        for candidate in self.context.world.get_semantic_annotations_by_type(
            semantic_annotation_type=annotation_class
        ):
            if str(candidate.name) == value:
                return candidate
        raise AnnotationNotInWorld(offered.annotation, value)

    def member(self, offered: ActionField, value: str) -> Any:
        """
        :param offered: An enumeration field, or one taking the robot's arms.
        :param value: A member's identifier, or the name a plan saved it under before.
        :return: The member, the robot's parts the arms it names stand for, or the
            annotation the objects of the kind it names carry.
        """
        field_type = self.action.field_types[offered.name]
        if ArmField(field_type).part() is not None:
            arms = ENUM_NAMES.member(Arms, value)
            return RobotArms(
                self.context.robot, near=self.acted_on(), takes_hold=self.takes_hold()
            ).value(arms, field_type)
        if field_type is ObjectType:
            return OBJECT_TYPE_ANNOTATIONS[ENUM_NAMES.member(ObjectType, value)]
        return ENUM_NAMES.member(field_type, value)

    def region(self, offered: ActionField, value: Any) -> VolumetricBoundingBox:
        """
        :param offered: A region field.
        :param value: A :class:`DetectionRegion`.
        :return: The box the region spans around the robot that performs the step.
        """
        return RegionBoxes(self.context.robot, site=self.site).box(
            DetectionRegion.from_json(value)
        )

    def pose(
        self, offered: ActionField, value: Any
    ) -> Pose3Dimensional | Pose2Dimensional:
        """
        :param offered: A pose field.
        :param value: A pose, or a destination when the field accepts a surface.
        :return: The pose, or the best rated spot of the surface now; for a field
            taking a pose on the floor, the pose's position and yaw.
        """
        if self.action.field_types[offered.name] is Pose2Dimensional:
            return Pose2Dimensional.from_pose(
                pose=self.native(PlannedPose.from_json(value))
            )
        if not offered.accepts_surface:
            return self.native(PlannedPose.from_json(value))
        destination = Destination.from_json(value)
        if destination.placement is PlacementMode.POSE:
            return self.native(destination.pose)
        if destination.is_grounded_late:
            return self.placing().pose(destination)
        return self.surface(destination).first()

    def poses(
        self, offered: ActionField, value: Any
    ) -> Pose3Dimensional | Iterable[Pose3Dimensional]:
        """
        :param offered: A field taking a pose or poses to try.
        :param value: A destination.
        :return: The pose, or the spots of the surface, sampled when the step runs.
        """
        destination = Destination.from_json(value)
        if destination.placement is PlacementMode.POSE:
            return self.native(destination.pose)
        if destination.is_grounded_late:
            return self.placing().pose(destination)
        return self.surface(destination)

    @staticmethod
    def plain(offered: ActionField, value: Any) -> Any:
        """
        :param offered: A number, integer, boolean or text field.
        :param value: Its value.
        :return: The value, which JSON already holds as the native type.
        """
        return value

    def surface(self, destination: Destination) -> SurfaceTargets:
        """
        :param destination: A destination on a surface.
        :return: The spots of the surface for the step's object.
        """
        return SurfaceTargets(
            world=self.context.world,
            body=self.bodies[self.object_identifier()],
            surface_type=destination.surface_type,
            surface_name=destination.surface_name,
        )

    def placing(self) -> PlacingTargets:
        """
        :return: Where the step's object goes in the world as it is now.
        """
        return PlacingTargets(
            world=self.context.world,
            robot=self.context.robot,
            site=self.site,
            bodies=self.bodies,
            object_identifier=self.object_identifier(),
        )

    def destinations(self) -> Dict[str, Destination]:
        """
        :return: The destination of each of the step's fields accepting a surface, by
            the field's name, in the order of the action's fields.
        """
        return {
            offered.name: Destination.from_json(self.step.values[offered.name])
            for offered in self.action.schema.fields
            if offered.accepts_surface and offered.name in self.step.values
        }

    def late_destinations(self) -> Dict[str, Destination]:
        """
        :return: The step's destinations only known once the plan is grounded, by the
            field's name: in a zone, on top of an object, at a marker or into a
            container.
        """
        return {
            name: destination
            for name, destination in self.destinations().items()
            if destination.is_grounded_late
        }

    def objects_expected_in_place(self) -> List[str]:
        """
        :return: The identities of the objects the step expects where the steps before
            it left them: those it acts on that no gripper holds, unless it puts its
            object down, which it holds then, and the object it puts it on top of or
            into.
        """
        destinations = self.destinations().values()
        if not destinations:
            return [
                self.step.values[offered.name]
                for offered in self.action.schema.fields
                if offered.kind is ActionFieldKind.BODY
                and offered.name in self.step.values
                and not self.is_held(self.step.values[offered.name])
            ]
        return [
            destination.object
            for destination in destinations
            if destination.placement in (PlacementMode.ON_TOP_OF, PlacementMode.INTO)
        ]

    def resolved_destinations(self) -> Dict[str, Any]:
        """
        :return: The value of each field whose destination is only known once the plan
            is grounded, as the pose it resolves to in the world as it is now; one into
            a container keeps naming the container.
        :raises PlacementNotFound: When a destination resolves to no pose, which
            :meth:`placement_failure` tells beforehand.
        """
        resolved = {}
        for name, destination in self.late_destinations().items():
            pose = self.placing().pose(destination)
            resolved[name] = Destination(
                placement=PlacementMode.POSE,
                pose=NumericPose.of_matrix(pose.to_np()).published(),
                container=(
                    destination.object
                    if destination.placement is PlacementMode.INTO
                    else None
                ),
            ).to_json()
        return resolved

    def placement_failure(self) -> Optional[PlacementNotFound]:
        """
        :return: Why the first field whose destination is only known once the plan is
            grounded resolves to no pose in the world as it is now, or why the pose a
            field names is taken by another object, unless it lets its object go into a
            container; None when each destination resolves to a free pose.
        """
        placing = self.placing()
        for destination in self.late_destinations().values():
            if placing.find_pose(destination) is None:
                return placing.not_found(destination)
        for destination in self.destinations().values():
            if (
                destination.placement is not PlacementMode.POSE
                or destination.container is not None
            ):
                continue
            pose = destination.pose
            taker = placing.find_taker(
                Pose3Dimensional.from_xyz_quaternion(
                    **xyz_quaternion(*pose.to_json()),
                    reference_frame=self.context.world.root,
                )
            )
            if taker is not None:
                return PlaceTaken(pose.x, pose.y, placing.object_identifier, taker)
        return None

    def container_destination(self) -> Optional[str]:
        """
        :return: The identity of the container the step lets its object go into, as
            the plan names it or as its grounding resolved it; None for a step putting
            none into a container.
        """
        for destination in self.destinations().values():
            if destination.placement is PlacementMode.INTO:
                return destination.object
            if destination.container is not None:
                return destination.container
        return None

    def object_identifier(self) -> Optional[str]:
        """
        :return: The identity of the object the step acts on: the value of its action's
            first body field.
        """
        for offered in self.action.schema.fields:
            if offered.kind is ActionFieldKind.BODY:
                return self.step.values.get(offered.name)
        return None

    def grasp(self, identifier: str, graspable: IsGraspable) -> GraspCandidate:
        """
        :param identifier: The object's identity.
        :param graspable: Its annotation.
        :return: The grasp of the object closest to where it is grasped from, see
            :meth:`grasped_from`, approached most directly from there.
        :raises ObjectNotGraspable: When the object offers no grasp.
        """
        closest = GraspsByCloseness(
            graspable=graspable,
            standing_position=Pose2Dimensional(reference_frame=self.grasped_from()),
            number_of_grasps=1,
        )()
        if not closest:
            raise ObjectNotGraspable(identifier)
        return closest[0]

    def grasped_from(self) -> KinematicStructureEntity:
        """
        :return: The shoulder of the one arm the step names, or of the only arm an
            automatic choice leaves it, so each arm of a robot with several takes an
            object by the grasp on its own side; else the robot's root, where it
            stands.
        """
        robot = self.context.robot
        robot_arms = RobotArms(
            robot, near=self.acted_on(), takes_hold=self.takes_hold()
        )
        values = self.values()
        for offered in self.single_arm_fields():
            given = values.get(offered.name)
            arm = None if given is None else self.only_arm(robot_arms, given)
            if arm is not None:
                return robot_arms.shoulder(arm)
        return robot.root

    def only_arm(self, robot_arms: RobotArms, given: str) -> Optional[Arm]:
        """
        :param robot_arms: The robot's arms, as the step chooses among them.
        :param given: The arm a field of the step names.
        :return: The arm on the side it names, or the only one an automatic choice
            leaves; None when it names several or the robot has no arm on its side.
        """
        robot = robot_arms.robot
        choice = ENUM_NAMES.member(Arms, given)
        if choice is Arms.LEFT:
            return robot.get_left_arm_if_specified()
        if choice is Arms.RIGHT:
            return robot.get_right_arm_if_specified()
        if choice is Arms.AUTOMATIC:
            arms = robot_arms.arms(Arms.AUTOMATIC)
            return arms[0] if len(arms) == 1 else None
        return None

    def native(self, planned: PlannedPose) -> Pose3Dimensional:
        """
        :param planned: A pose of the plan, in world coordinates.
        :return: The native pose in the world's root frame.
        """
        return Pose3Dimensional.from_xyz_quaternion(
            pos_x=planned.x,
            pos_y=planned.y,
            pos_z=planned.z,
            quat_x=planned.qx,
            quat_y=planned.qy,
            quat_z=planned.qz,
            quat_w=planned.qw,
            reference_frame=self.context.world.root,
        )


# %% actions


@dataclass(frozen=True)
class StepActions:
    """
    Builds the native action of each step against the world and robot of a context.
    """

    context: TaskContext
    """
    The world and the robot that performs the steps.
    """

    bodies: Dict[str, Body]
    """
    The plan's objects by their identity.
    """

    actions: DiscoveredActions
    """
    The workspace's actions, which steps name by class name.
    """

    site: RobotSite = field(default_factory=RobotSite)
    """
    Where the plan stands the robot, and the robot profile's zones.
    """

    steps: Tuple[PlanStep, ...] = ()
    """
    The steps of the plan the robot performs, in order, whose earlier steps tell the
    arm a step carries its object with; empty when the steps are built on their own.
    """

    def arguments_of(self, step: PlanStep) -> StepArguments:
        """
        :param step: A step.
        :return: Its arguments.
        """
        return StepArguments(
            context=self.context,
            bodies=self.bodies,
            action=self.actions.named(step.action),
            step=step,
            site=self.site,
        )

    def carrying_arm(self, step: PlanStep) -> Optional[Arms]:
        """
        :param step: One of :attr:`steps`.
        :return: The arm the latest earlier step taking an arm and acting on the step's
            object names, such as the pick-up of an object a place puts down; None
            when that step leaves its arm to be chosen or no earlier step names one.
        """
        identifiers = [earlier.identifier for earlier in self.steps]
        if step.identifier not in identifiers:
            return None
        carried = self.arguments_of(step).object_identifier()
        if carried is None:
            return None
        for earlier in reversed(self.steps[: identifiers.index(step.identifier)]):
            arguments = self.arguments_of(earlier)
            fields = arguments.single_arm_fields()
            if arguments.object_identifier() != carried or not fields:
                continue
            given = earlier.values.get(fields[0].name)
            if given is None or ENUM_NAMES.member(Arms, given) is Arms.AUTOMATIC:
                return None
            return ENUM_NAMES.member(Arms, given)
        return None

    def action(self, step: PlanStep) -> Action | StatementNode:
        """
        :param step: A step the plan builder checked against its action's schema.
        :return: The native action the step stands for; for a step leaving its arm to
            be chosen, the statement of its action with an arm of the robot open, and
            for one ranking its grasps, see :meth:`StepArguments.ranks_grasps`, with its
            grasp open.
        :raises UnknownAction: When the workspace has no action of the step's name.
        """
        discovered = self.actions.named(step.action)
        step_arguments = StepArguments(
            context=self.context,
            bodies=self.bodies,
            action=discovered,
            step=step,
            site=self.site,
            carrying_arm=self.carrying_arm(step),
        )
        arguments = step_arguments.arguments()
        if (
            step_arguments.find_open_arm_field() is not None
            or step_arguments.ranks_grasps()
        ):
            return StatementNode(statement=a(discovered.action_class)(**arguments))
        return discovered.action_class(**arguments)
