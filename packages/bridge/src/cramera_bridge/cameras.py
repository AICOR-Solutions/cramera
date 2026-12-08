"""
How far a robot's camera sees: the distances between which a surface counts as seen, for
the camera view rendered from the world model and for the robot camera of the 3D view;
and which of a robot's cameras are one device, such as the color, depth and infrared
images of one RealSense, so the 3D view offers each device once.
"""

from __future__ import annotations

import math

import numpy
import trimesh
from typing_extensions import TYPE_CHECKING, Hashable, List, Sequence, Tuple

from cramera_bridge.geometry import NumericPose
from semantic_digital_twin.robots.robot_parts import Camera
from semantic_digital_twin.world_description.connections import FixedConnection

if TYPE_CHECKING:
    from semantic_digital_twin.world import World
    from semantic_digital_twin.world_description.world_entity import (
        KinematicStructureEntity,
    )

NEAREST_SURFACE = 0.2
"""
How close to a camera that names no usable range of its own, in metres, a surface may be
and still count as seen, as CRAM's check whether a camera sees a body has it.

Nearer surfaces belong to the robot's own camera housing, such as the head mount that
wraps a PR2's kinect up to 7 cm ahead of its lens.
"""

NEAREST_DRAWN = 0.02
"""
How close to a camera, in metres, the 3D view draws what the camera sees at the least.

The visual meshes of most cameras' own housings, such as the PR2's head mount, reach at
most 1.1 cm ahead of their lens, while what a hand camera's gripper holds lies 5 cm
ahead of it and farther. Unlike :data:`NEAREST_SURFACE`, which keeps collision shapes
out of the traced view, it does not hide a gripper or what it holds.
"""

HOUSING_MARGIN = 0.005
"""
How far beyond the farthest point of a camera's housing in its view, in metres, the 3D
view starts drawing, for a camera whose housing reaches past :data:`NEAREST_DRAWN`, such
as GARMI's, whose head shell covers its camera up to 11 cm ahead of the lens.
"""

HOUSING_SAMPLES = 20000
"""
How many points of each visual shape of a camera's housing are tested for lying in its
view, picked the same way on every run.
"""

FARTHEST_SURFACE = 10.0
"""
How far from a camera, in metres, a rendered ray reaches at most; a camera that names a
nearer end of its usable range is traced only that far.
"""


class SeenDistances:
    """
    The distances from a camera between which a surface counts as seen.
    """

    @staticmethod
    def nearest_surface(camera: Camera) -> float:
        """
        :param camera: A camera.
        :return: How close to it, in metres, a surface may be and still count as seen:
            the nearest distance the camera names as usable, or :data:`NEAREST_SURFACE`
            for one that names none.
        """
        if camera.camera_range.minimum_distance > 0:
            return camera.camera_range.minimum_distance
        return NEAREST_SURFACE

    @staticmethod
    def nearest_drawn(world: World, camera: Camera) -> float:
        """
        :param world: The world holding the camera.
        :param camera: A camera.
        :return: How close to it, in metres, the 3D view draws what it sees: just past
            its own housing, the visual shapes fixed to the camera with no joint
            between, where that reaches into its view, but no nearer than
            :data:`NEAREST_DRAWN` and no farther than :data:`NEAREST_SURFACE`; a gripper
            or arm moved by a joint is not the housing and stays drawn.
        """
        return min(
            NEAREST_SURFACE,
            max(
                NEAREST_DRAWN,
                SeenDistances.housing_reach(world, camera) + HOUSING_MARGIN,
            ),
        )

    @staticmethod
    def housing_reach(world: World, camera: Camera) -> float:
        """
        :param world: The world holding the camera.
        :param camera: A camera.
        :return: How far ahead of the lens, in metres, the visual shapes fixed to the
            camera reach within its view and nearer than :data:`NEAREST_SURFACE`; 0 for
            none.
        """
        base = CameraDevices.rigid_base(world, camera.root)
        camera_T_world = numpy.linalg.inv(
            world.compute_forward_kinematics_np(root=world.root, tip=camera.root)
        )
        across = math.tan(float(camera.field_of_view.horizontal_angle) / 2)
        up = math.tan(float(camera.field_of_view.vertical_angle) / 2)
        reach = 0.0
        for body in world.bodies:
            if (
                not body.visual.shapes
                or CameraDevices.rigid_base(world, body) is not base
            ):
                continue
            camera_T_body = camera_T_world @ world.compute_forward_kinematics_np(
                root=world.root, tip=body
            )
            for shape in body.visual.shapes:
                try:
                    mesh = shape.mesh.copy()
                except (OSError, ValueError):
                    # a mesh file this machine lacks, which the 3D view cannot draw either
                    continue
                if len(mesh.faces) == 0:
                    continue
                mesh.apply_transform(camera_T_body @ shape.origin.to_np())
                points, _ = trimesh.sample.sample_surface(mesh, HOUSING_SAMPLES, seed=0)
                ahead = points[:, 2]
                seen = (
                    (ahead > 0)
                    & (ahead < NEAREST_SURFACE)
                    & (numpy.abs(points[:, 0]) < across * ahead)
                    & (numpy.abs(points[:, 1]) < up * ahead)
                )
                if seen.any():
                    reach = max(reach, float(ahead[seen].max()))
        return reach

    @staticmethod
    def farthest_surface(camera: Camera) -> float:
        """
        :param camera: A camera.
        :return: How far from it, in metres, a surface may be and still count as seen:
            the farthest distance the camera names as usable, but no farther than
            :data:`FARTHEST_SURFACE`.
        """
        return min(camera.camera_range.maximum_distance, FARTHEST_SURFACE)


DEVICE_REACH = 0.1
"""
How far apart, in metres, the optical frames of two cameras fixed to the same part of a
robot may be and still belong to one device: the images of one RealSense lie within 7 cm
of each other, a stereo pair within 7 cm of the camera between them, while the HSR's
Xtion stands 18 cm above its stereo cameras.
"""


class CameraDevices:
    """
    The devices among a robot's cameras: cameras fixed to the same part of the robot,
    with no joint between them, whose optical frames lie within :data:`DEVICE_REACH` of
    another of them, are one device seen through several images.
    """

    @classmethod
    def one_per_device(cls, world: World, cameras: Sequence[Camera]) -> List[Camera]:
        """
        :param world: The world holding the cameras.
        :param cameras: A robot's cameras.
        :return: One camera of each device, in the cameras' order: the device's default
            camera, else its first.
        """
        mounts = [
            (
                cls.rigid_base(world, camera.root),
                NumericPose.of_entity(world, camera.root).position,
            )
            for camera in cameras
        ]
        kept = []
        for group in cls.groups(mounts):
            members = [cameras[index] for index in group]
            defaults = [camera for camera in members if camera.default_camera]
            kept.append((defaults or members)[0])
        return sorted(kept, key=cameras.index)

    @staticmethod
    def rigid_base(
        world: World, entity: KinematicStructureEntity
    ) -> KinematicStructureEntity:
        """
        :param world: The world holding the entity.
        :param entity: A body or region of the world.
        :return: The farthest entity above it that no joint moves it against: the part
            of the robot it is fixed to.
        """
        while entity is not world.root:
            connection = entity.parent_connection
            if not isinstance(connection, FixedConnection):
                break
            entity = connection.parent
        return entity

    @staticmethod
    def groups(
        mounts: Sequence[Tuple[Hashable, Tuple[float, float, float]]],
        reach: float = DEVICE_REACH,
    ) -> List[List[int]]:
        """
        :param mounts: The part each camera is fixed to and where its optical frame is.
        :param reach: How far apart two cameras of one device may be.
        :return: The indices of the cameras of each device, in the cameras' order: those
            on one part linked by steps no longer than the reach.
        """
        device = list(range(len(mounts)))

        def found(index: int) -> int:
            while device[index] != index:
                index = device[index]
            return index

        for first, (base, position) in enumerate(mounts):
            for second in range(first + 1, len(mounts)):
                other_base, other_position = mounts[second]
                if base is other_base and math.dist(position, other_position) <= reach:
                    device[found(second)] = found(first)
        groups = {}
        for index in range(len(mounts)):
            groups.setdefault(found(index), []).append(index)
        return list(groups.values())
