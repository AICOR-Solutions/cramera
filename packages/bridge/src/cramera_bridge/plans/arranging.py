"""
Checking a move of an environment's body in the twin before the plan builder keeps it:
the body is stood at its new pose, the objects standing on it moving along, and
everything it then touches that it did not touch before is named.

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
from cramera_protocol.arrangement import ArrangementCheck, ArrangementOrder
from cramera_protocol.environment_layout import RigidMotion
from krrood_spatial_math.spatial_types import HomogeneousTransformationMatrix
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
    Checks the move of an order in the twin its demo builds.
    """

    order: ArrangementOrder
    """
    The twin, the body and its new pose.
    """

    def check(self) -> ArrangementCheck:
        """
        :return: Where the bundle places the body, its top there and what it would run
            into at its new pose.
        :raises UnknownLayoutBody: When the environment has no body of that name.
        :raises UnmovableLayoutBody: When the body is not fixed to its parent.
        """
        demo = PlannedTaskDemo.of_document(self.order.demo, port=0)
        world = demo.build_world()
        moved = EnvironmentBody.from_name(
            world=world, bodies=demo.environment.links, name=self.order.body
        )
        now = moved.world_pose()
        layout = self.order.demo.environment_layout
        placed = None if layout is None else layout.placed_body(self.order.body)
        original = now if placed is None else placed.original
        moved.place(original)
        support = moved.support()
        moved.place(now)
        touched_before = moved.touched_bodies()
        carried = self.carry_standing_objects(
            world=world, moved=moved, objects=demo.bodies
        )
        moved.place(self.order.pose)
        names = ObstacleNames(
            objects=demo.bodies,
            robots={robot.identifier for robot in self.order.demo.plan.robots},
        )
        obstacles = {
            names.name(body)
            for body in moved.touched_bodies() - touched_before
            if body not in carried
        }
        return ArrangementCheck(
            body=self.order.body,
            original=original,
            support=support,
            obstacles=sorted(obstacles),
        )

    def carry_standing_objects(
        self, *, world: World, moved: EnvironmentBody, objects: dict[str, Body]
    ) -> set[Body]:
        """
        Move every object standing on the body along with the order's move.

        :param world: The twin.
        :param moved: The body about to move, where it stands now.
        :param objects: The plan's objects' bodies by their identities.
        :return: The bodies of the moved objects, with every body below them.
        """
        support = moved.support()
        if support is None:
            return set()
        motion = RigidMotion(start=moved.world_pose(), end=self.order.pose)
        carried: set[Body] = set()
        for body in objects.values():
            pose = NumericPose.of_entity(world, body).published()
            if not support.holds(pose):
                continue
            target = motion.moved_pose(pose)
            body.parent_connection.origin = (
                HomogeneousTransformationMatrix.from_xyz_quaternion(
                    target.x,
                    target.y,
                    target.z,
                    target.qx,
                    target.qy,
                    target.qz,
                    target.qw,
                    reference_frame=world.root,
                )
            )
            carried.update(
                entity
                for entity in world.get_kinematic_structure_entities_of_branch(body)
                if isinstance(entity, Body)
            )
        return carried


@dataclass(frozen=True)
class ArrangementCommand(OrderCommand):
    """
    Checks the move an order file names and writes the check into a file.
    """

    def answer(self, order: Any) -> ArrangementCheck:
        return ArrangementInspection(order=ArrangementOrder.from_json(order)).check()


if __name__ == "__main__":
    ArrangementCommand().main(sys.argv[1:])
