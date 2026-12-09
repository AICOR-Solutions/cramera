"""
A plan's objects taken from an object library: their URDFs merged into the plan's world
as free, graspable objects, and offered in the workspace's catalog.
"""

from __future__ import annotations

import json
import shutil

import pytest

from cramera_bridge.exceptions import ObjectMeshesNotInstalled
from cramera_bridge.geometry import NumericPose
from cramera_bridge.plans.object_annotations import ContributedAnnotations
from cramera_bridge.plans.objects import ObjectLibraries, ObjectLibrary
from cramera_bridge.plans.step_run import StepRun
from cramera_bridge.plans.workspace import PlanWorkspace
from cramera_bridge.plans.world import (
    PlannedGraspable,
    PlannedGraspableAtFrame,
    PlannedGraspableFromAbove,
    PlannedObjects,
)
from cramera_protocol.geometry import Pose
from cramera_protocol.object_library import CollectionKey
from cramera_protocol.plan_builder import PlannedObject
from krrood_spatial_math.spatial_types import HomogeneousTransformationMatrix3Dimensional
from semantic_digital_twin.datastructures.prefixed_name import PrefixedName
from semantic_digital_twin.exceptions import NoGraspGeometry
from semantic_digital_twin.specifications.connections import (
    Connection6DoFSpecification,
)
from semantic_digital_twin.specifications.kinematic_structure_entities import (
    BodySpecification,
)
from semantic_digital_twin.world import World
from semantic_digital_twin.world_description.geometry import Scale
from semantic_digital_twin.world_description.connections import Connection6DoF
from semantic_digital_twin.world_description.world_entity import Body

from ..dataset.bundles import DATASET
from ..dataset.registered_parts import Tray
from .test_actions import registry_contributing_a_tray
from .test_objects import BOX, CUP, LIBRARY

LIBRARIES = ObjectLibraries([ObjectLibrary(LIBRARY)])
"""
The stand-in library alone.
"""


@pytest.fixture
def world() -> World:
    """
    :return: A world of nothing but its root.
    """
    world = World()
    with world.modify_world():
        world.add_kinematic_structure_entity(
            kinematic_structure_entity=Body(name=PrefixedName(name="root"))
        )
    return world


def test_a_library_model_joins_the_world_free_and_graspable_where_the_plan_puts_it(
    world, monkeypatch, tmp_path
):
    monkeypatch.chdir(tmp_path)
    planned = PlannedObject(
        identifier="cup", model=CUP, pose=Pose.from_json([1.0, 0.5, 0.8, 0, 0, 0, 1])
    )
    (body,) = PlannedObjects([planned], libraries=LIBRARIES).spawn(world=world).values()
    assert isinstance(body.parent_connection, Connection6DoF)
    assert NumericPose.of_entity(world, body).position == pytest.approx((1.0, 0.5, 0.8))
    assert PlannedGraspable.of(body).root is body
    lid = world.get_kinematic_structure_entity_by_name(
        name=PrefixedName(name="cup_lid", prefix="cup_")
    )
    assert lid.parent_connection.parent is body


def test_a_library_model_is_named_by_the_object_its_links_below_it(world):
    planned = PlannedObject(
        identifier="cup", model=CUP, pose=Pose.from_json([0] * 6 + [1])
    )
    (body,) = PlannedObjects([planned], libraries=LIBRARIES).spawn(world=world).values()
    assert body.name == PrefixedName(name=planned.identifier)
    lid = world.get_kinematic_structure_entity_by_name(name=PrefixedName(name="cup_lid", prefix="cup_"))
    assert lid.parent_connection.parent is body


def test_a_model_its_collection_takes_from_above_is_annotated_so(world):
    planned = [
        PlannedObject(identifier=name, model=model, pose=Pose.from_json([0] * 6 + [1]))
        for name, model in (("cup", CUP), ("box", BOX))
    ]
    bodies = PlannedObjects(planned, libraries=LIBRARIES).spawn(world=world)
    assert isinstance(PlannedGraspable.of(bodies["cup"]), PlannedGraspableFromAbove)
    assert type(PlannedGraspable.of(bodies["box"])) is PlannedGraspable


def test_a_block_taken_from_above_is_held_at_its_top(world):
    block = BodySpecification.box(
        name="block",
        scale=Scale(x=0.05, y=0.05, z=0.05),
        origin=HomogeneousTransformationMatrix3Dimensional.from_xyz_rpy(z=0.025),
        connection_specification=Connection6DoFSpecification(),
    ).spawn(world=world, parent_T_self=HomogeneousTransformationMatrix3Dimensional.from_xyz_rpy(x=1, y=0, z=0))
    with world.modify_world():
        graspable = PlannedGraspableFromAbove(root=block)
        world.add_semantic_annotation(semantic_annotation=graspable)
    [grasp] = graspable.grasp_candidates()
    object_T_grasp = grasp.grasp_pose.to_np()
    top = block.collision.max_point.to_np()[2]
    assert object_T_grasp[:3, 3] == pytest.approx([0, 0, top])
    assert object_T_grasp[:3, 0] == pytest.approx([0, 0, -1])


def test_an_object_without_collision_cannot_be_taken_from_above(world):
    with world.modify_world():
        graspable = PlannedGraspableFromAbove(root=world.root)
        world.add_semantic_annotation(semantic_annotation=graspable)
    with pytest.raises(NoGraspGeometry):
        graspable.grasp_candidates()


def test_without_the_object_meshes_a_mesh_fails_and_a_library_model_joins(world):
    pose = Pose.from_json([1.0, 0.5, 0.8, 0, 0, 0, 1])
    milk = PlannedObject(identifier="milk", model="milk.stl", pose=pose)
    with pytest.raises(ObjectMeshesNotInstalled):
        PlannedObjects([milk], directory=None, libraries=LIBRARIES).spawn(world=world)
    cup = PlannedObject(identifier="cup", model=CUP, pose=pose)
    objects = PlannedObjects([cup], directory=None, libraries=LIBRARIES)
    assert list(objects.spawn(world=world)) == ["cup"]


def test_the_catalog_offers_the_library_models_after_the_meshes(tmp_path):
    (tmp_path / "milk.stl").write_text("solid milk\nendsolid milk\n", encoding="utf-8")
    workspace = PlanWorkspace(directory=tmp_path, libraries=LIBRARIES)
    assert [model.identifier for model in workspace.objects()][:2] == ["milk.stl", CUP]
    assert workspace.object_roots() == {LIBRARY.name: LIBRARY}


def test_a_model_whose_collection_names_a_contributed_annotation_carries_it(
    world, tmp_path
):
    library = tmp_path / "acme_lab"
    model = library / "objects" / "lab" / "tray" / "model.urdf"
    model.parent.mkdir(parents=True)
    shutil.copy(LIBRARY / BOX.partition("/")[2], model)
    (model.parent.parent / "collection.json").write_text(
        json.dumps(
            {
                "objects": [
                    {
                        "slug": "tray",
                        "name": "Tray",
                        CollectionKey.ANNOTATION: "acme.tray",
                    }
                ]
            }
        ),
        "utf-8",
    )
    planned = PlannedObject(
        identifier="tray",
        model="acme_lab/objects/lab/tray/model.urdf",
        pose=Pose.from_json([0] * 6 + [1]),
    )
    bodies = PlannedObjects(
        [planned],
        libraries=ObjectLibraries([ObjectLibrary(library)]),
        annotations=ContributedAnnotations(registry_contributing_a_tray()),
    ).spawn(world=world)
    annotation = PlannedObjects.object_annotation(body=bodies["tray"])
    assert type(annotation) is Tray
    assert annotation.root is bodies["tray"]


def test_a_detection_keeps_the_orientation_of_an_object_of_a_contributed_annotation(
    world, tmp_path
):
    """
    A contributed annotation's orientation carries meaning, such as where a tray's holes
    lie, which a perception reporting where an object is does not know; a cube's does
    not, and the cube perception's orientation is taken.
    """
    tray = BodySpecification.box(
        name="tray",
        scale=Scale(x=0.2, y=0.3, z=0.05),
        connection_specification=Connection6DoFSpecification(),
    ).spawn(world=world, parent_T_self=HomogeneousTransformationMatrix3Dimensional.from_xyz_rpy(x=1, y=0, z=0))
    cube = BodySpecification.box(
        name="cube",
        scale=Scale(x=0.05, y=0.05, z=0.05),
        connection_specification=Connection6DoFSpecification(),
    ).spawn(world=world, parent_T_self=HomogeneousTransformationMatrix3Dimensional.from_xyz_rpy(x=0, y=1, z=0))
    with world.modify_world():
        world.add_semantic_annotation(semantic_annotation=Tray(root=tray))
        world.add_semantic_annotation(semantic_annotation=PlannedGraspableFromAbove(root=cube))
    region = tray.collision.bounding_box_collection_in_frame(
        reference_frame=world.root
    ).bounding_box()
    assert not StepRun.detection(tray, region).trust_detected_orientation
    assert StepRun.detection(cube, region).trust_detected_orientation


TOTE_LIBRARY = ObjectLibraries(
    [
        ObjectLibrary(DATASET / "cube_library"),
        ObjectLibrary(DATASET / "container_library"),
    ]
)
"""
The cube library, and the container library holding a tote its collection names a grip
frame and a container volume of.
"""

TOTE = "container_library/objects/rail_tote/model.urdf"
"""
The tote.
"""


def test_a_model_its_collection_names_a_grip_frame_of_is_held_there_from_above(world):
    bodies = PlannedObjects(
        [
            PlannedObject(
                identifier="tote", model=TOTE, pose=Pose(1, 2, 0.8, 0, 0, 0, 1)
            )
        ],
        libraries=TOTE_LIBRARY,
    ).spawn(world=world)

    annotation = PlannedObjects.object_annotation(body=bodies["tote"])
    assert isinstance(annotation, PlannedGraspableAtFrame)
    [grasp] = annotation.default_grasp_candidates()
    tote_T_grasp = grasp.grasp_pose.to_np()
    assert grasp.grasp_pose.reference_frame is bodies["tote"]
    assert tote_T_grasp[:3, 3] == pytest.approx([0.0, 0.0, 0.18])
    # approaching down the tote's z-axis, closing along its x-axis, across the rail
    assert tote_T_grasp[:3, 0] == pytest.approx([0.0, 0.0, -1.0])
    assert tote_T_grasp[:3, 1] == pytest.approx([1.0, 0.0, 0.0])
    # the fingers close on the rail, not across the whole tote
    assert grasp.width_along_closing_axis == pytest.approx(0.02)


def test_the_catalog_marks_a_model_with_a_container_volume_as_a_container():
    models = {model.identifier: model for model in TOTE_LIBRARY.models()}

    assert models[TOTE].container is True
    assert models["cube_library/objects/cubes/red_cube/model.urdf"].container is None
    assert TOTE_LIBRARY.is_container(TOTE)
    assert TOTE_LIBRARY.grasp_frame_of(TOTE) == "rail_tote_rail_grip"
