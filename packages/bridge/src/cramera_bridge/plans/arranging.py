"""
Checking a proposed layout of an environment in the twin before the plan builder keeps
it: every moved body is stood at its new pose at once, the objects standing on each
moving along, and everything each then touches that it did not touch before is named.

Run as ``python -m cramera_bridge.plans.arranging <order.json> <answer.json>``, it reads
an :class:`~cramera_protocol.arrangement.ArrangementOrder` and writes the
:class:`~cramera_protocol.arrangement.ArrangementCheck` once its standard input closes.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from typing_extensions import Any

from cramera_bridge.geometry import NumericPose
from cramera_bridge.plans.demo import PlannedTaskDemo
from cramera_bridge.plans.order_command import OrderCommand
from cramera_bridge.scenes.layout import EnvironmentBody
from cramera_protocol.arrangement import (
    ArrangementCheck,
    ArrangementOrder,
    CheckedBody,
)
from cramera_protocol.environment_layout import RigidMotion
from cramera_protocol.geometry import Pose
from krrood_spatial_math.spatial_types import HomogeneousTransformationMatrix3Dimensional
from semantic_digital_twin.world import World
from semantic_digital_twin.world_description.world_entity import (
    Body,
    KinematicStructureEntity,
)

# %% names


@dataclass(frozen=True, kw_only=True)
class ObstacleNames:
    """
    Names what a moved body runs into as the plan builder knows it.
    """

    objects: dict[str, Body]
    """
    The plan's objects' bodies by their identities.
    """

    robots: set[str]
    """
    The identities of the plan's robots, which prefix the names of their bodies.
    """

    def name(self, body: Body) -> str:
        """
        :param body: A body of the world.
        :return: The identity of the plan's object or robot it belongs to, else its own
            name.
        """
        roots = {root.id: identifier for identifier, root in self.objects.items()}
        entity: KinematicStructureEntity | None = body
        while entity is not None:
            if entity.id in roots:
                return roots[entity.id]
            entity = entity.parent_kinematic_structure_entity
        if body.name.prefix in self.robots:
            return body.name.prefix
        return body.name.name


# %% checking


@dataclass(frozen=True, kw_only=True)
class ArrangementInspection:
    """
    Checks the layout of an order in the twin its demo builds.
    """

    order: ArrangementOrder
    """
    The twin and every moved body at its new pose.
    """

    def check(self) -> ArrangementCheck:
        """
        :return: For each body of the order, where the bundle places it, its top there
            and what it runs into once every body of the order stands at its new pose.
        :raises UnknownLayoutBody: When the environment has no body of a name.
        :raises UnmovableLayoutBody: When a body is not fixed to its parent.
        """
        demo = PlannedTaskDemo.of_document(self.order.demo, port=0)
        world = demo.build_world()
        layout = self.order.demo.environment_layout
        moved = [
            EnvironmentBody.from_name(
                world=world, bodies=demo.environment.links, name=body_pose.body
            )
            for body_pose in self.order.bodies
        ]
        now = [body.world_pose() for body in moved]
        originals = []
        supports = []
        for body, body_pose, pose in zip(moved, self.order.bodies, now):
            placed = None if layout is None else layout.placed_body(body_pose.body)
            originals.append(pose if placed is None else placed.original)
            body.place(originals[-1])
            supports.append(body.support())
            body.place(pose)
        touched_before = [body.touched_bodies() for body in moved]
        carried = [
            self.carry_standing_objects(
                world=world, moved=body, target=body_pose.pose, objects=demo.bodies
            )
            for body, body_pose in zip(moved, self.order.bodies)
        ]
        for body, body_pose in zip(moved, self.order.bodies):
            body.place(body_pose.pose)
        names = ObstacleNames(
            objects=demo.bodies,
            robots={robot.identifier for robot in self.order.demo.plan.robots},
        )
        return ArrangementCheck(
            bodies=[
                CheckedBody(
                    body=body_pose.body,
                    original=original,
                    support=support,
                    obstacles=sorted(
                        {
                            names.name(touched)
                            for touched in body.touched_bodies() - before
                            if touched not in own_carried
                        }
                    ),
                )
                for body, body_pose, original, support, before, own_carried in zip(
                    moved,
                    self.order.bodies,
                    originals,
                    supports,
                    touched_before,
                    carried,
                )
            ]
        )

    @staticmethod
    def carry_standing_objects(
        *, world: World, moved: EnvironmentBody, target: Pose, objects: dict[str, Body]
    ) -> set[Body]:
        """
        Move every object standing on the body along with the body's move.

        :param world: The twin.
        :param moved: The body about to move, where it stands now.
        :param target: Where the body is to stand.
        :param objects: The plan's objects' bodies by their identities.
        :return: The bodies of the moved objects, with every body below them.
        """
        support = moved.support()
        if support is None:
            return set()
        motion = RigidMotion(start=moved.world_pose(), end=target)
        carried: set[Body] = set()
        for body in objects.values():
            pose = NumericPose.of_entity(world, body).published()
            if not support.holds(pose):
                continue
            along = motion.moved_pose(pose)
            body.parent_connection.origin = (
                HomogeneousTransformationMatrix3Dimensional.from_xyz_quaternion(
                    pos_x=along.x,
                    pos_y=along.y,
                    pos_z=along.z,
                    quat_x=along.qx,
                    quat_y=along.qy,
                    quat_z=along.qz,
                    quat_w=along.qw,
                    reference_frame=world.root,
                )
            )
            carried.update(
                entity
                for entity in world.get_kinematic_structure_entities_of_branch(root=body)
                if isinstance(entity, Body)
            )
        return carried


@dataclass(frozen=True)
class ArrangementCommand(OrderCommand):
    """
    Checks the layout an order file names and writes the check into a file.
    """

    def answer(self, order: Any) -> ArrangementCheck:
        return ArrangementInspection(order=ArrangementOrder.from_json(order)).check()


if __name__ == "__main__":
    ArrangementCommand().main(sys.argv[1:])
