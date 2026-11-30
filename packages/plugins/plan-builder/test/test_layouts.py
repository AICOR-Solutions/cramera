"""
Moving the furniture of the profile's environment: the move checked in the twin and kept
apart from the bundle, the profile's objects and zones on a moved table moving along,
the twin, runs and validations using the moved furniture, and a reset.
"""

from __future__ import annotations

import json
import math
from http import HTTPStatus
from importlib.machinery import ModuleSpec
from pathlib import Path

import pytest

from cramera.http.messages import HttpMethod
from cramera.http.server import RequestAnswerer
from cramera.http.messages import Response
from cramera_plan_builder.demos import DemoTemplate
from cramera_plan_builder.exceptions import (
    BodyNotMovable,
    LayoutChangeWhileRunning,
    MoveRunsIntoObstacles,
)
from cramera_plan_builder.layouts import EnvironmentArrangements, LayoutStore
from cramera_plan_builder.plugin import PlanBuilderPlugin
from cramera_plan_builder.profiles import ConfiguredProfile
from cramera_plan_builder.storage import StorageDirectory
from cramera_plan_builder.validations import PlanValidations
from cramera_plan_builder.workspace import CramModules
from cramera_protocol.environment_layout import (
    EnvironmentLayout,
    LayoutMove,
    LayoutReset,
    PlacedBody,
    Support,
)
from cramera_protocol.geometry import FloorRectangle, Pose
from cramera_protocol.plan_builder import (
    PlanBuilderCatalog,
    PlanBuilderRoute,
    PlanBuilderVariable,
    RunMode,
    RunRequest,
    RunStatus,
    SceneStaging,
)
from cramera_protocol.robot_profile import RobotProfileVariable
from cramera_protocol.validation import ValidationRequest
from cramera_protocol.viewer import ErrorKey

from .conftest import send
from .dataset.demo_source import demo_document
from .dataset.given_workspace import DATASET

PROFILE_FILE = DATASET / "profile" / "furnished.json"
"""
A profile whose environment's table may be moved, with a cup on it and one on the floor.
"""

# %% fixtures


def standing(*, x: float, y: float, angle: float = 0.0) -> Pose:
    """
    :return: A pose on the floor at the point, turned about the vertical.
    """
    return Pose(x, y, 0.0, 0.0, 0.0, math.sin(angle / 2), math.cos(angle / 2))


def stand_in_modules() -> CramModules:
    """
    :return: Modules that say the CRAM workspace is installed.
    """
    return CramModules(
        finder=lambda name: ModuleSpec(name, loader=None, origin=f"{name}.py")
    )


def furnished_plugin(
    output: Path, workspace_loader, template: str = "waiting_demo.py"
) -> PlanBuilderPlugin:
    """
    :return: A plan builder of the furnished profile, whose arrangement check and
        validator are the stand-ins, and whose demos are the template's.
    """
    return PlanBuilderPlugin(
        environment={
            PlanBuilderVariable.OUTPUT: str(output),
            RobotProfileVariable.PROFILE: str(PROFILE_FILE),
        },
        workspace=workspace_loader,
        template=DemoTemplate(DATASET / "templates" / template),
        demo_preparations=(),
        arrangements=EnvironmentArrangements(
            interpreter=str(DATASET / "arranging_interpreter.py"),
            modules=stand_in_modules(),
        ),
        validations=PlanValidations(
            interpreter=str(DATASET / "validating_interpreter.py"),
            modules=stand_in_modules(),
        ),
    )


@pytest.fixture
def plugin(output, workspace_loader) -> PlanBuilderPlugin:
    """
    :return: A plan builder of the furnished profile whose staged demos wait until
        they are stopped.
    """
    return furnished_plugin(output, workspace_loader)


def move(answerer: RequestAnswerer, body: str, pose: Pose) -> Response:
    """
    :return: The answer to moving a body of the lab.
    """
    return send(
        answerer,
        HttpMethod.POST,
        PlanBuilderRoute.LAYOUT_MOVE,
        json.dumps(
            LayoutMove(environment="lab", body=body, pose=pose).to_json()
        ).encode(),
    )


def catalog(answerer: RequestAnswerer) -> PlanBuilderCatalog:
    """
    :return: The plan builder's catalog.
    """
    return PlanBuilderCatalog.from_json(
        json.loads(send(answerer, HttpMethod.GET, PlanBuilderRoute.CATALOG).body)
    )


def staged(answerer: RequestAnswerer) -> SceneStaging:
    """
    :return: The scene page's staging of the twin.
    """
    return SceneStaging.from_json(
        json.loads(send(answerer, HttpMethod.POST, PlanBuilderRoute.SCENE, b"{}").body)
    )


def error_of(answer: Response) -> str:
    """
    :return: The error an answer says.
    """
    return json.loads(answer.body)[ErrorKey.ERROR]


def moved_table() -> PlacedBody:
    """
    :return: The table moved 0.3 m along y, as the stand-in check describes it.
    """
    return PlacedBody(
        body="Table__table",
        pose=standing(x=1.0, y=0.3),
        original=standing(x=1.0, y=0.0),
        support=Support(
            area=FloorRectangle(min_x=0.5, max_x=1.5, min_y=-1.0, max_y=1.0), top=0.8
        ),
    )


# %% moving


def test_a_move_the_twin_admits_is_kept_with_the_bundles_place_and_top(answerer):
    answer = move(answerer, "Table__table", standing(x=1.0, y=0.3))

    assert answer.status == HTTPStatus.OK, answer.body
    expected = EnvironmentLayout(environment="lab", bodies=[moved_table()])
    assert EnvironmentLayout.from_json(json.loads(answer.body)) == expected
    assert catalog(answerer).layouts == [expected]


def test_a_kept_move_is_written_below_the_plan_builders_directory(answerer, locations):
    move(answerer, "Table__table", standing(x=1.0, y=0.3))

    store = LayoutStore(
        directory=locations.data / StorageDirectory.BUILDER / StorageDirectory.LAYOUTS
    )
    assert store.layout("lab").bodies == [moved_table()]


def test_the_twins_objects_and_zones_on_the_moved_table_move_along(answerer):
    before = catalog(answerer)

    move(answerer, "Table__table", standing(x=1.0, y=0.3))

    after = catalog(answerer)
    poses = {planned.identifier: planned.pose for planned in after.twin.objects}
    original = {planned.identifier: planned.pose for planned in before.twin.objects}
    assert poses["cup"].to_json() == pytest.approx([1.0, 0.3, 0.85, 0, 0, 0, 1])
    assert poses["floor_cup"] == original["floor_cup"]
    assert after.profile.zones[0].area.to_json() == pytest.approx(
        FloorRectangle(min_x=0.9, max_x=1.1, min_y=0.2, max_y=0.4).to_json()
    )
    [template] = [template for template in after.templates if template.plan.objects]
    assert template.plan.objects[0].pose.to_json() == pytest.approx(
        [1.0, 0.5, 0.85, 0, 0, 0, 1]
    )


def test_a_move_into_the_robot_is_refused_naming_it_and_nothing_is_kept(answerer):
    answer = move(answerer, "Table__table", standing(x=-0.5, y=0.0))

    assert answer.status == MoveRunsIntoObstacles("", []).status()
    assert "Tracy" in error_of(answer)
    assert catalog(answerer).layouts == []


def test_a_body_the_profile_names_no_pattern_for_stays(answerer):
    answer = move(answerer, "Wall__wall", standing(x=1.0, y=0.3))

    assert answer.status == BodyNotMovable("").status()
    assert catalog(answerer).layouts == []


def test_nothing_moves_while_a_plan_runs(serve, output, workspace_loader, plan):
    answerer = serve(furnished_plugin(output, workspace_loader, "running_demo.py"))
    started = send(
        answerer,
        HttpMethod.POST,
        PlanBuilderRoute.RUN,
        json.dumps(RunRequest(plan=plan, mode=RunMode.PERFORM).to_json()).encode(),
    )
    assert started.status == HTTPStatus.OK, started.body

    answer = move(answerer, "Table__table", standing(x=1.0, y=0.3))
    send(answerer, HttpMethod.POST, PlanBuilderRoute.RUN_STOP, b"{}")

    assert answer.status == LayoutChangeWhileRunning().status()
    assert catalog(answerer).layouts == []


# %% using the layout


def test_the_staged_twin_stands_the_table_where_it_was_moved(answerer):
    move(answerer, "Table__table", standing(x=1.0, y=0.3))

    staging = staged(answerer)
    send(answerer, HttpMethod.POST, PlanBuilderRoute.RUN_STOP, b"{}")

    demo = demo_document(Path(staging.run.path).read_text("utf-8"))
    assert demo.environment_layout.bodies == [moved_table()]


def test_a_staged_twin_is_staged_again_once_the_furniture_moved(answerer):
    staged(answerer)
    move(answerer, "Table__table", standing(x=1.0, y=0.3))

    staging = staged(answerer)
    send(answerer, HttpMethod.POST, PlanBuilderRoute.RUN_STOP, b"{}")

    demo = demo_document(Path(staging.run.path).read_text("utf-8"))
    assert demo.environment_layout.bodies == [moved_table()]


def test_a_run_of_a_plan_in_the_environment_uses_the_layout(answerer, plan):
    move(answerer, "Table__table", standing(x=1.0, y=0.3))
    in_lab = catalog(answerer).twin

    started = RunStatus.from_json(
        json.loads(
            send(
                answerer,
                HttpMethod.POST,
                PlanBuilderRoute.RUN,
                json.dumps(
                    RunRequest(plan=in_lab, mode=RunMode.STAGE).to_json()
                ).encode(),
            ).body
        )
    )
    send(answerer, HttpMethod.POST, PlanBuilderRoute.RUN_STOP, b"{}")

    demo = demo_document(Path(started.path).read_text("utf-8"))
    assert demo.environment_layout.bodies == [moved_table()]


def test_a_move_takes_back_the_passed_validation(answerer, plan):
    validated = send(
        answerer,
        HttpMethod.POST,
        PlanBuilderRoute.VALIDATE,
        json.dumps(ValidationRequest(plan=plan).to_json()).encode(),
    )
    assert validated.status == HTTPStatus.OK, validated.body

    move(answerer, "Table__table", standing(x=1.0, y=0.3))

    status = RunStatus.from_json(
        json.loads(send(answerer, HttpMethod.GET, PlanBuilderRoute.RUN).body)
    )
    assert status.validation_held is False


# %% reset


def test_a_reset_puts_the_furniture_and_what_stands_on_it_back(answerer):
    before = catalog(answerer)
    move(answerer, "Table__table", standing(x=1.0, y=0.3))

    answer = send(
        answerer,
        HttpMethod.POST,
        PlanBuilderRoute.LAYOUT_RESET,
        json.dumps(LayoutReset(environment="lab").to_json()).encode(),
    )

    assert answer.status == HTTPStatus.OK, answer.body
    after = catalog(answerer)
    assert after.layouts == []
    assert after.twin == before.twin


# %% profile


def test_a_profile_arranged_without_moved_bodies_is_unchanged():
    configured = ConfiguredProfile.of_file(PROFILE_FILE)
    assert configured.arranged(EnvironmentLayout(environment="lab")) == configured
