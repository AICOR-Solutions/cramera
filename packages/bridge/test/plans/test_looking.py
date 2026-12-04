"""
A step that looks where it operates: judged by whether its object lies inside the
camera's field of view, not by the camera pointing at it, a head turning towards the
object while the step runs, and a look the head cannot complete never failing the step.
"""

from __future__ import annotations

import json
import math

import pytest

from cramera_bridge.plans.demo import PlannedTaskDemo
from cramera_bridge.plans.grounding import PlanGrounding
from cramera_bridge.plans.looking import OperationSiteLook
from cramera_bridge.plans.rendered_posture import RenderedRobotPosture
from cramera_bridge.plans.run_log import AttemptOutcome, LookAt, StepAttempt, View
from coraplex.perception import WorldPerception
from cramera_protocol.plan_builder import DemoDocument, PlanDocument
from cramera_protocol.robot_profile import (
    CameraMount,
    PerceptionSettings,
    RuntimeCheck,
)
from cramera_protocol.viewer import EnvironmentVariable
from krrood_spatial_math.spatial_types import HomogeneousTransformationMatrix3Dimensional

from ..dataset.bundles import DATASET

# %% the plan

PR2_PLAN = DATASET / "plans" / "pick_and_place.json"
"""
A PR2, whose head turns on its neck, picking the milk up and putting it down.
"""

PICK = "step_3"
"""
The plan's pick of the milk.
"""

LOOKED_AT_DEPTH = 1.0
"""
How far ahead of the camera, in metres, the tests put the object judged in view.
"""

FAR_ABOVE_THE_HEAD = 4.0
"""
How high, in metres, the object stands that the PR2's head cannot tilt up to.
"""


def plan_looking_at(target: str) -> PlanDocument:
    """
    :param target: The object the pick is to keep in view.
    :return: The PR2's plan, its pick carrying "Look where it operates" on the target,
        with a lamp standing far above the PR2's head.
    """
    data = json.loads(PR2_PLAN.read_text("utf-8"))
    data["objects"].append(
        {
            "id": "lamp",
            "model": "milk.stl",
            "pose": [0.7, 0.2, FAR_ABOVE_THE_HEAD, 0.0, 0.0, 0.0, 1.0],
        }
    )
    [pick] = [step for step in data["robots"][0]["steps"] if step["id"] == PICK]
    pick["constraints"] = [
        {
            "text": "Look where it operates",
            "monitorType": "InFieldOfView",
            "monitor": {
                "type": "InFieldOfView",
                "params": {"target": target, "margin": 0.02},
            },
        }
    ]
    return PlanDocument.from_json(data)


@pytest.fixture
def demo(tmp_path, monkeypatch) -> PlannedTaskDemo:
    """
    :return: The demo of the PR2's plan keeping the milk in view while it picks it.
    """
    monkeypatch.setenv(EnvironmentVariable.DATA, str(tmp_path / "data"))
    return PlannedTaskDemo.of_document(
        DemoDocument(plan=plan_looking_at("milk")), port=0
    )


@pytest.fixture
def look(demo) -> OperationSiteLook:
    """
    :return: The look of the pick at the milk, in the demo's world.
    """
    world = demo.build_world()
    context = demo.build_context(world)
    [pick] = [step for step in demo.steps() if step.identifier == PICK]
    return OperationSiteLook.from_step(
        step=pick, robot=context.robot, bodies=dict(demo.bodies)
    )


def put_ahead_of_the_camera(look: OperationSiteLook, *, sideways_angle: float) -> None:
    """
    Stand the looked-at object :data:`LOOKED_AT_DEPTH` ahead of the camera, turned
    sideways from where the camera points by an angle in radians.
    """
    world = look.target._world
    camera_P_target = HomogeneousTransformationMatrix3Dimensional.from_xyz_rpy(
        x=LOOKED_AT_DEPTH * math.tan(sideways_angle),
        y=0.0,
        z=LOOKED_AT_DEPTH,
        reference_frame=look.camera.root,
    )
    look.target.parent_connection.origin = world.transform(spatial_object=camera_P_target, target_frame=world.root)
    world.notify_state_change()


# %% judged by the field of view


def test_an_object_in_view_but_off_centre_counts_as_in_view(look):
    half_width = look.camera.field_of_view.horizontal_angle / 2
    put_ahead_of_the_camera(look, sideways_angle=0.8 * half_width)

    assert look.view() is View.IN_VIEW


def test_an_object_outside_the_field_of_view_is_out_of_view(look):
    half_width = look.camera.field_of_view.horizontal_angle / 2
    put_ahead_of_the_camera(look, sideways_angle=1.2 * half_width)

    assert look.view() is View.OUT_OF_VIEW


# %% the head turns while the step runs


def test_a_validation_turns_the_head_towards_the_object_it_operates_on(demo):
    world = demo.build_world()
    context = demo.build_context(world)
    grounding = PlanGrounding(
        context=context,
        bodies=dict(demo.bodies),
        actions=demo.discovered_actions,
        perception=WorldPerception(),
    )
    [neck] = grounding.copied_context.robot.all_necks
    before = [connection.position for connection in neck.active_connections]

    grounded = grounding.ground(demo.steps())

    assert all(step.succeeded for step in grounded)
    after = [connection.position for connection in neck.active_connections]
    assert after != pytest.approx(before, abs=0.05)
    [pick] = [step for step in demo.steps() if step.identifier == PICK]
    copied_look = OperationSiteLook.from_step(
        step=pick,
        robot=grounding.copied_context.robot,
        bodies=grounding.copied_bodies,
    )
    assert copied_look.view() is View.IN_VIEW


def test_a_run_reports_the_object_it_operated_on_in_view(demo):
    demo.run()

    looks = [entry for entry in demo.run_log.entries if isinstance(entry, LookAt)]
    assert looks == [LookAt(step=PICK, target="milk", view=View.IN_VIEW)]


def test_a_look_the_head_cannot_complete_does_not_fail_the_step(tmp_path, monkeypatch):
    monkeypatch.setenv(EnvironmentVariable.DATA, str(tmp_path / "data"))
    # as the Walker S2 is configured: no look of the pick's own detection turns its head
    document = DemoDocument(
        plan=plan_looking_at("lamp"),
        camera_mount=CameraMount.FIXED,
        perception=PerceptionSettings(runtime_check=RuntimeCheck.LENIENT),
    )
    demo = PlannedTaskDemo.of_document(document, port=0)

    demo.run()

    looks = [entry for entry in demo.run_log.entries if isinstance(entry, LookAt)]
    assert looks == [LookAt(step=PICK, target="lamp", view=View.OUT_OF_VIEW)]


# %% a LookAt step the head cannot complete


AT_ITS_FEET = [0.15, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0]
"""
A point on the floor just ahead of the PR2's feet, below what its head can tilt to.
"""


def plan_looking_at_its_feet() -> PlanDocument:
    """
    :return: The PR2 parking its arms, then looking at the floor at its feet.
    """
    data = json.loads(PR2_PLAN.read_text("utf-8"))
    data["robots"][0]["steps"] = [
        {"id": "step_1", "action": "park_arms", "values": {"arms": "both"}},
        {"id": "step_2", "action": "look_at", "values": {"target": AT_ITS_FEET}},
    ]
    return PlanDocument.from_json(data)


def test_a_look_the_head_cannot_complete_validates_with_the_head_turned_its_furthest(
    tmp_path, monkeypatch
):
    monkeypatch.setenv(EnvironmentVariable.DATA, str(tmp_path / "data"))
    demo = PlannedTaskDemo.of_document(
        DemoDocument(plan=plan_looking_at_its_feet()), port=0
    )
    world = demo.build_world()
    grounding = PlanGrounding(
        context=demo.build_context(world),
        bodies=dict(demo.bodies),
        actions=demo.discovered_actions,
        perception=WorldPerception(),
    )

    grounded = grounding.ground(demo.steps())

    assert all(step.succeeded for step in grounded), [
        step.failure_text() for step in grounded
    ]
    [neck] = grounding.copied_context.robot.all_necks
    assert any(
        connection.position
        == pytest.approx(connection.dof.limits.upper.position, abs=0.02)
        or connection.position
        == pytest.approx(connection.dof.limits.lower.position, abs=0.02)
        for connection in neck.active_connections
    )


def test_a_look_the_head_cannot_complete_ends_its_step_in_a_run(tmp_path, monkeypatch):
    monkeypatch.setenv(EnvironmentVariable.DATA, str(tmp_path / "data"))
    demo = PlannedTaskDemo.of_document(
        DemoDocument(plan=plan_looking_at_its_feet()), port=0
    )

    demo.run()

    attempts = [
        entry
        for entry in demo.run_log.entries
        if isinstance(entry, StepAttempt) and entry.step == "step_2"
    ]
    assert [attempt.outcome for attempt in attempts] == [AttemptOutcome.SUCCEEDED]


# %% the camera a validation renders follows the head


def test_the_world_a_camera_is_rendered_from_follows_the_heads_turns(demo):
    plan_world = demo.build_world()
    rendered_world = demo.build_world()
    [neck] = demo.build_context(plan_world).robot.all_necks
    turned = {connection.name: 0.3 for connection in neck.active_connections}
    for connection in neck.active_connections:
        connection.position = turned[connection.name]
    plan_world.notify_state_change()

    RenderedRobotPosture(rendered_world=rendered_world).follow(world=plan_world)

    assert {
        name: rendered_world.get_connection_by_name(name=name).position for name in turned
    } == pytest.approx(turned)
