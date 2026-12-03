"""
What the laboratory's robot demos share in observing a run.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from typing_extensions import List

from cramera_bridge.laboratory.handling import smallest_collision_distance


@dataclass
class Contact:
    """
    A checked collision pair's distance, as CRAM's collision manager reports it.
    """

    distance: float


@dataclass
class Collisions:
    """
    The checked collision pairs, as CRAM's collision manager reports them.
    """

    contacts: List[Contact]


@dataclass
class CollisionManager:
    """
    A stand-in for a world's collision manager that has built its collision matrix.
    """

    distances: List[float]
    collision_matrix: object = field(default_factory=object)

    def compute_collisions(self) -> Collisions:
        return Collisions([Contact(distance) for distance in self.distances])


@dataclass
class CollisionManagerWithoutMatrix:
    """
    A stand-in for a world's collision manager before it built its collision matrix.
    """

    def compute_collisions(self) -> Collisions:
        raise AssertionError("no collision matrix to check")


@dataclass
class World:
    """
    A stand-in for a world, holding its collision manager.
    """

    collision_manager: object


def test_the_smallest_collision_distance_keeps_the_smallest_of_every_check():
    assert (
        smallest_collision_distance(World(CollisionManager([0.2, 0.05])), None) == 0.05
    )
    assert smallest_collision_distance(World(CollisionManager([0.2])), 0.1) == 0.1
    assert smallest_collision_distance(World(CollisionManager([-0.01])), 0.1) == -0.01


def test_no_checked_pair_leaves_the_smallest_collision_distance_as_it_was():
    assert smallest_collision_distance(World(CollisionManager([])), None) is None
    assert smallest_collision_distance(World(CollisionManager([])), 0.1) == 0.1
    assert (
        smallest_collision_distance(World(CollisionManagerWithoutMatrix()), 0.1) == 0.1
    )
