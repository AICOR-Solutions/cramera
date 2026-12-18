"""
Reading recorded, converted and plugin-written scene descriptions.
"""

from __future__ import annotations

import pytest

from cramera_protocol.browser import BROWSER_ENUMERATIONS
from cramera_protocol.bundle.files import BundleFile
from cramera_protocol.bundle.scene import (
    AnnotationKey,
    ClassesKey,
    DetectedEvent,
    DetectedEventKey,
    DetectedEventKind,
    LegacyPlanNodeKind,
    ModelDescription,
    ModelKey,
    PartRole,
    PartSide,
    PlanNode,
    PlanNodeKey,
    PlanNodeKind,
    RobotCamera,
    RobotCameraKey,
    SceneDescription,
    SceneKey,
)
from cramera_protocol.exceptions import (
    InvalidDocumentValue,
    MalformedProtocolVersion,
    MissingDocumentField,
    UnexpectedDocumentField,
    UnsupportedProtocolVersion,
)
from cramera_protocol.geometry import Bounds, Pose, Vector3
from cramera_protocol.version import CURRENT_VERSION, UNVERSIONED, ProtocolVersion

# %% recordings


def plan_node(kind: str) -> dict:
    """
    :return: A recorded plan node of a kind.
    """
    return {
        PlanNodeKey.KIND: kind,
        PlanNodeKey.LABEL: "ParkArmsAction",
        PlanNodeKey.STATUS: "SUCCEEDED",
    }


@pytest.mark.parametrize("legacy", list(LegacyPlanNodeKind))
def test_an_earlier_recordings_class_name_is_read_as_its_kind(legacy):
    node = PlanNode.from_json(plan_node(legacy.value))
    assert node.kind is PlanNodeKind[legacy.name]
    assert node.to_json()[PlanNodeKey.KIND] == PlanNodeKind[legacy.name].value


def test_a_class_name_no_kind_stands_for_is_read_as_other():
    assert PlanNode.from_json(plan_node("TryAllNode")).kind is PlanNodeKind.OTHER


def test_a_kind_is_read_as_itself():
    assert PlanNode.from_json(plan_node("motion")).kind is PlanNodeKind.MOTION


def test_an_early_recording_reads_its_legacy_frame_rate(read_json):
    data = read_json("recorded_cell/scene.json")
    scene = SceneDescription.from_json(data)
    assert scene.format_version == UNVERSIONED
    assert scene.frames_per_second == data[SceneKey.LEGACY_FRAMES_PER_SECOND]
    assert scene.trajectory == BundleFile.TRAJECTORY
    assert [model.robot for model in scene.models] == [True, False]


def test_a_recording_saved_before_recording_times_reads_without_one(read_json):
    data = read_json("recorded_cell/scene.json")
    scene = SceneDescription.from_json(data)

    assert scene.recorded_at is None
    stamped = SceneDescription.from_json(
        {**data, SceneKey.RECORDED_AT: "2026-11-20T14:03:00Z"}
    )
    assert stamped.recorded_at == "2026-11-20T14:03:00Z"


def test_a_robot_recording_carries_parts_objects_steps_and_plans(read_json):
    data = read_json("recorded_warehouse_scene.json")
    scene = SceneDescription.from_json(data)
    assert scene.robot.name == data[SceneKey.ROBOT]["name"]
    assert {part.role for part in scene.robot.part_annotations} <= set(PartRole)
    assert {part.side for part in scene.robot.part_annotations} <= set(PartSide) | {
        None
    }
    assert scene.objects[0].spawn == Pose.from_json(data[SceneKey.OBJECTS][0]["spawn"])
    assert len(scene.segments) == len(data[SceneKey.SEGMENTS])
    assert scene.statecharts == BundleFile.STATECHARTS
    assert len(scene.plan_trees) == len(data.get(SceneKey.PLAN_TREES, []))


def test_a_recording_names_the_class_of_each_entity(read_json):
    data = read_json("recorded_warehouse_scene.json")
    classes = SceneDescription.from_json(data).classes
    written = data[SceneKey.CLASSES]
    assert classes.world == written[ClassesKey.WORLD]
    assert classes.models == written[ClassesKey.MODELS]
    assert classes.bodies["milk"] == written[ClassesKey.BODIES]["milk"]
    assert classes.connections == written[ClassesKey.CONNECTIONS]
    assert classes.annotations == written[ClassesKey.ANNOTATIONS]


def test_a_scene_recorded_without_classes_names_none(read_json):
    assert (
        SceneDescription.from_json(read_json("recorded_cell/scene.json")).classes
        is None
    )


def test_a_recording_names_its_semantic_annotations_with_their_bodies(read_json):
    data = read_json("recorded_warehouse_scene.json")
    annotations = SceneDescription.from_json(data).annotations
    written = data[SceneKey.ANNOTATIONS]
    assert [annotation.name for annotation in annotations] == [
        entry[AnnotationKey.NAME] for entry in written
    ]
    assert [annotation.class_path for annotation in annotations] == [
        entry[AnnotationKey.CLASS] for entry in written
    ]
    drawer = annotations[0]
    assert drawer.bodies == ["shelf_drawer", "shelf_drawer_handle"]
    assert annotations[-1].bodies == ["milk"]


def test_a_scene_recorded_without_annotations_names_none(read_json):
    scene = SceneDescription.from_json(read_json("recorded_cell/scene.json"))
    assert scene.annotations is None
    assert SceneKey.ANNOTATIONS not in scene.to_json()


def test_a_scene_naming_no_annotations_keeps_saying_so(read_json):
    data = read_json("recorded_cell/scene.json")
    data[SceneKey.ANNOTATIONS] = []
    scene = SceneDescription.from_json(data)
    assert scene.annotations == []
    assert SceneDescription.from_json(scene.to_json()).annotations == []


def test_a_recording_round_trips(read_json):
    scene = SceneDescription.from_json(read_json("recorded_warehouse_scene.json"))
    assert SceneDescription.from_json(scene.to_json()) == scene


def test_a_plan_node_names_the_frames_it_ran_in(read_json):
    data = read_json("recorded_plan_steps_scene.json")
    root = SceneDescription.from_json(data).plan_trees[0]
    written_steps = data[SceneKey.PLAN_TREES][0][PlanNodeKey.CHILDREN]
    navigate = root.children[1]
    assert (navigate.start, navigate.end) == (
        written_steps[1][PlanNodeKey.START],
        written_steps[1][PlanNodeKey.END],
    )
    assert navigate.extensions == {}


def test_a_plan_node_that_never_ran_has_no_frames(read_json):
    place = (
        SceneDescription.from_json(read_json("recorded_plan_steps_scene.json"))
        .plan_trees[0]
        .children[2]
    )
    assert (place.start, place.end) == (None, None)
    assert PlanNodeKey.START not in place.to_json()


def test_a_robot_model_names_its_label_and_cameras(read_json):
    kinect = RobotCamera(
        name="PR2KinectV1",
        horizontal_field_of_view=0.99483,
        vertical_field_of_view=0.75049,
        near=0.2,
        far=10.0,
        default=True,
    )
    model = ModelDescription(
        name="pr2",
        urdf="pr2.urdf",
        prefix="",
        robot=True,
        label="PR2",
        cameras=[kinect],
    )
    data = model.to_json()
    assert data[ModelKey.CAMERAS][0][RobotCameraKey.HORIZONTAL_FIELD_OF_VIEW] == 0.99483
    assert ModelDescription.from_json(data) == model
    older = SceneDescription.from_json(read_json("recorded_warehouse_scene.json"))
    assert all(not model.cameras and model.label is None for model in older.models)


def test_a_model_without_cameras_is_written_as_readers_before_them_read_it():
    environment = ModelDescription(
        name="environment", urdf="environment.urdf", prefix="", robot=False
    )
    assert ModelKey.CAMERAS not in environment.to_json()


KINECT_JSON = {
    RobotCameraKey.NAME: "pr2/PR2KinectV1",
    RobotCameraKey.HORIZONTAL_FIELD_OF_VIEW: 0.99483,
    RobotCameraKey.VERTICAL_FIELD_OF_VIEW: 0.75049,
    RobotCameraKey.NEAR: 0.02,
    RobotCameraKey.FAR: 10.0,
}
"""
A robot camera as a scene names it, without the default flag.
"""


def test_a_camera_not_marked_default_is_not():
    assert not RobotCamera.from_json(KINECT_JSON).default


def test_a_camera_without_its_near_distance_is_refused():
    data = {
        key: value for key, value in KINECT_JSON.items() if key != RobotCameraKey.NEAR
    }
    with pytest.raises(MissingDocumentField):
        RobotCamera.from_json(data)


def test_a_camera_keeps_what_a_later_recorder_adds_to_it():
    data = {**KINECT_JSON, "resolution": [640, 480]}
    camera = RobotCamera.from_json(data)
    assert camera.to_json()["resolution"] == [640, 480]


def test_the_browser_knows_the_keys_of_a_robot_camera():
    assert RobotCameraKey in BROWSER_ENUMERATIONS


def test_each_plan_root_names_the_robot_that_performed_it(read_json):
    data = read_json("recorded_robot_plans_scene.json")
    roots = SceneDescription.from_json(data).plan_trees
    assert [root.robot for root in roots] == [
        written[PlanNodeKey.ROBOT] for written in data[SceneKey.PLAN_TREES]
    ]
    assert roots[0].extensions == {}


def test_a_plan_node_without_a_robot_writes_none(read_json):
    step = (
        SceneDescription.from_json(read_json("recorded_robot_plans_scene.json"))
        .plan_trees[0]
        .children[0]
    )
    assert step.robot is None
    assert PlanNodeKey.ROBOT not in step.to_json()


def test_writing_an_early_recording_uses_current_keys(read_json):
    written = SceneDescription.from_json(
        read_json("recorded_cell/scene.json")
    ).to_json()
    assert SceneKey.FRAMES_PER_SECOND in written
    assert SceneKey.LEGACY_FRAMES_PER_SECOND not in written


# %% conversions


def test_a_converted_stage_reads_its_camera_rendering_and_source(read_json):
    data = read_json("converted_bundle/scene.json")
    scene = SceneDescription.from_json(data)
    assert scene.camera.position == Vector3.from_json(data[SceneKey.CAMERA]["position"])
    assert scene.camera.field_of_view == data[SceneKey.CAMERA]["fov"]
    assert scene.rendering.shadow_bounds == Bounds.from_json(
        data[SceneKey.RENDERING]["shadowBounds"]
    )
    assert scene.rendering.environment == BundleFile.LIGHTING
    assert scene.source.usd == data[SceneKey.SOURCE]["usd"]


# %% plugins and versions


def test_plugin_content_is_passed_on_unchanged(read_json):
    data = read_json("scene_with_plugin_content.json")
    scene = SceneDescription.from_json(data)
    assert scene.extensions == {"laboratory": {"rack": "A"}}
    assert scene.camera.extensions == {"follow": True}
    written = scene.to_json()
    assert written["laboratory"] == data["laboratory"]
    assert written[SceneKey.CAMERA]["follow"] is True
    assert SceneDescription.from_json(written) == scene


def test_a_later_minor_version_is_read(read_json):
    scene = SceneDescription.from_json(
        read_json("invalid/scene_from_later_minor_version.json")
    )
    assert scene.format_version == ProtocolVersion(major=1, minor=7)


def test_a_new_scene_declares_the_current_version():
    scene = SceneDescription(name="new", format_version=CURRENT_VERSION)
    assert scene.to_json()[SceneKey.FORMAT_VERSION] == CURRENT_VERSION.to_json()


# %% detected events

EARLY_DETECTED_EVENT = {
    DetectedEventKey.NAME: "box SupportEvent",
    DetectedEventKey.EVENT_TYPE: "SupportEvent",
    DetectedEventKey.TIMESTAMP: "2026-09-02T10:15:00.500000",
    DetectedEventKey.TRACKED_OBJECT: "box",
    DetectedEventKey.WITH_OBJECT: "table",
}
"""
An event as recordings listed them before they placed it on a frame.
"""


def test_an_event_recorded_before_kinds_and_frames_is_other_and_unplaced():
    event = DetectedEvent.from_json(EARLY_DETECTED_EVENT)
    assert event.kind is DetectedEventKind.OTHER
    assert event.frame is None
    assert event.keys == []


def test_an_event_reads_its_kind_frame_and_keys():
    event = DetectedEvent.from_json(
        {
            **EARLY_DETECTED_EVENT,
            DetectedEventKey.KIND: DetectedEventKind.SUPPORT.value,
            DetectedEventKey.FRAME: 12,
            DetectedEventKey.KEYS: ["box", "table"],
        }
    )
    assert event.kind is DetectedEventKind.SUPPORT
    assert event.frame == 12
    assert event.keys == ["box", "table"]
    assert DetectedEvent.from_json(event.to_json()) == event


def test_an_event_of_an_unknown_kind_is_refused():
    with pytest.raises(InvalidDocumentValue):
        DetectedEvent.from_json(
            {**EARLY_DETECTED_EVENT, DetectedEventKey.KIND: "teleportation"}
        )


# %% refusals


@pytest.mark.parametrize(
    "file_name, error",
    [
        ("scene_without_name.json", MissingDocumentField),
        ("scene_from_next_major_version.json", UnsupportedProtocolVersion),
        ("scene_with_malformed_version.json", MalformedProtocolVersion),
        ("scene_with_text_frame_rate.json", InvalidDocumentValue),
        ("scene_with_unknown_model_key.json", UnexpectedDocumentField),
        ("scene_with_short_pose.json", InvalidDocumentValue),
        ("scene_with_unknown_part_role.json", InvalidDocumentValue),
        ("scene_with_one_shadow_corner.json", InvalidDocumentValue),
        ("scene_with_models_text.json", InvalidDocumentValue),
        ("scene_with_number_as_flag.json", InvalidDocumentValue),
    ],
)
def test_an_invalid_scene_is_refused(read_json, file_name, error):
    with pytest.raises(error):
        SceneDescription.from_json(read_json(f"invalid/{file_name}"))
