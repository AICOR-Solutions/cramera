"""
How far a robot's camera sees: the distances between which a surface counts as seen, for
the camera view rendered from the world model and for the robot camera of the 3D view.
"""

from __future__ import annotations

from semantic_digital_twin.robots.robot_parts import Camera

NEAREST_SURFACE = 0.2
"""
How close to a camera that names no usable range of its own, in metres, a surface may be
and still count as seen, as CRAM's check whether a camera sees a body has it.

Nearer surfaces belong to the robot's own camera housing, such as the head mount that
wraps a PR2's kinect up to 7 cm ahead of its lens.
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
    def farthest_surface(camera: Camera) -> float:
        """
        :param camera: A camera.
        :return: How far from it, in metres, a surface may be and still count as seen:
            the farthest distance the camera names as usable, but no farther than
            :data:`FARTHEST_SURFACE`.
        """
        return min(camera.camera_range.maximum_distance, FARTHEST_SURFACE)
