"""
The plan builder's plans, catalog, constraints and demo runs.
"""

from __future__ import annotations

import pytest

from cramera_protocol.browser import BROWSER_ENUMERATIONS
from cramera_protocol.exceptions import InvalidDocumentValue
from cramera_protocol.geometry import Bounds, Vector3
from cramera_protocol.live_messages import ConstraintMonitorType, MonitorParameterKey
from cramera_protocol.plan_builder import (
    ArmReport,
    ArmReportKey,
    RobotPosture,
    RobotPostureKey,
    ActionCatalog,
    ActionCatalogKey,
    ActionFieldKind,
    ActionFieldKey,
    ActionGroup,
    ActionSchema,
    ActionSchemaKey,
    DestinationKey,
    MigratedAction,
    PLAN_FORMAT_VERSION,
    PlanBuilderCatalog,
    PlanBuilderCatalogKey,
    PlanBuilderLimits,
    PlanBuilderLimitsKey,
    PlanBuilderPageParameter,
    PlanBuilderRoute,
    PlanDocument,
    PlanKey,
    PlanRecord,
    PlanRecordKey,
    RobotModel,
    SavedNames,
    RobotModelKey,
    RuleValue,
    RunMode,
    RunRequest,
    RunState,
    RunOutputMarker,
    MonitorObservation,
    PerceptionReport,
    PerceptionReportKey,
    ReportedObject,
    ReportedObjectVerdict,
    RunEvent,
    RunEventKey,
    RunEventKind,
    RunMonitor,
    RunStatus,
    StepState,
    SafetyStop,
    SafetyStopKey,
    RunStatusKey,
)

# %% plans


# %% plans of earlier versions


CLASS_NAMES = SavedNames(
    actions={
        MigratedAction.PARK_ARMS: "park_arms",
        MigratedAction.MOVE_TORSO: "move_torso",
        MigratedAction.NAVIGATE: "navigate",
        MigratedAction.TRANSPORT: "transport",
        MigratedAction.PICK_UP: "pick_up",
        MigratedAction.PLACE: "place",
    },
    robots={"PR2": "pr2", "Stretch": "stretch"},
    members={
        "park_arms": {"arm": {"LEFT": "left", "RIGHT": "right", "BOTH": "both"}},
        "move_torso": {"torso_state": {"HIGH": "high", "MID": "mid", "LOW": "low"}},
        "transport": {"arm": {"LEFT": "left", "RIGHT": "right", "BOTH": "both"}},
        "pick_up": {"arm": {"LEFT": "left", "RIGHT": "right", "BOTH": "both"}},
        "place": {"arm": {"LEFT": "left", "RIGHT": "right", "BOTH": "both"}},
    },
    surface_types={"Table": "table", "CounterTop": "counter_top"},
)
"""
The identifiers a catalog would list the migrated actions and the test robot under.
"""


def test_a_plan_of_step_kinds_is_read_as_the_actions_they_stood_for(read_json):
    legacy = PlanDocument.from_json(read_json("plan_builder/legacy/plan.json"))
    current = PlanDocument.from_json(read_json("plan_builder/plan.json"))
    assert CLASS_NAMES.translated(legacy) == current


def test_a_plan_of_identifiers_is_left_as_it_is(read_json):
    current = PlanDocument.from_json(read_json("plan_builder/plan.json"))
    assert CLASS_NAMES.translated(current) is current


def test_a_plan_of_format_1_3_is_read_as_the_same_plan_of_format_1_4(read_json):
    data = read_json("plan_builder/plan.json")
    current = PlanDocument.from_json(data)
    earlier = PlanDocument.from_json({**data, PlanKey.FORMAT_VERSION: "1.3"})
    assert PLAN_FORMAT_VERSION.to_json() == "1.4"
    assert CLASS_NAMES.translated(earlier) == current


def test_names_a_catalog_does_not_list_stay_for_its_check_to_report(read_json):
    legacy = PlanDocument.from_json(read_json("plan_builder/legacy/plan.json"))
    translated = SavedNames(actions={}, robots={}).translated(legacy)
    assert translated.format_version == PLAN_FORMAT_VERSION
    assert [step.action for step in translated.robots[0].steps] == [
        step.action for step in legacy.robots[0].steps
    ]


def test_saved_names_are_read_from_a_catalog():
    catalog = PlanBuilderCatalog(
        live_url="",
        robots=[RobotModel(name="pr2", label="PR2", module="robots", saved_as=["PR2"])],
        actions=[
            ActionSchema(
                name="pick_up",
                module="actions",
                label="Pick Up",
                group=ActionGroup.CORE,
                saved_as=["PickUpAction"],
            )
        ],
    )
    names = SavedNames.of_catalog(catalog)
    assert (names.actions, names.robots) == (
        {"PickUpAction": "pick_up"},
        {"PR2": "pr2"},
    )


def test_a_record_without_identity_asks_for_a_new_plan():
    record = PlanRecord(document=PlanDocument(name="new"))
    written = record.to_json()
    assert PlanRecordKey.IDENTIFIER not in written
    assert PlanRecord.from_json(written) == record


# %% catalog


def test_the_catalog_reads_robots_environments_objects_and_rules(read_json):
    data = read_json("plan_builder/catalog.json")
    catalog = PlanBuilderCatalog.from_json(data)
    robot, arm_only = catalog.robots
    rule = catalog.constraint_rules[0]
    written = data[PlanBuilderCatalogKey.ROBOTS]
    assert robot.choices == written[0][RobotModelKey.CHOICES]
    assert arm_only.choices == written[1][RobotModelKey.CHOICES]
    assert [entry.name for entry in catalog.environments] == [
        entry["name"] for entry in data[PlanBuilderCatalogKey.ENVIRONMENTS]
    ]
    assert rule.monitor_type is ConstraintMonitorType.HEIGHT
    assert rule.parameters[MonitorParameterKey.LOWER_LIMIT] == RuleValue.LENGTH
    assert rule.observed is True
    assert (
        catalog.limits.maximum_steps
        == data[PlanBuilderCatalogKey.LIMITS][PlanBuilderLimitsKey.MAXIMUM_STEPS]
    )
    assert catalog.limits.maximum_robots == PlanBuilderLimits().maximum_robots
    assert PlanBuilderCatalog.from_json(catalog.to_json()) == catalog


def test_a_catalog_without_cram_names_what_is_missing():
    catalog = PlanBuilderCatalog(live_url="http://127.0.0.1:1", missing=["coraplex"])
    written = catalog.to_json()
    assert written[PlanBuilderCatalogKey.MISSING] == catalog.missing
    assert written[PlanBuilderCatalogKey.ROBOTS] == []
    assert written[PlanBuilderCatalogKey.LIMITS] == PlanBuilderLimits().to_json()


# %% actions


def test_the_plan_builder_catalog_carries_the_actions(read_json):
    actions = ActionCatalog.from_json(read_json("plan_builder/actions.json"))
    catalog = PlanBuilderCatalog(
        live_url="http://127.0.0.1:1",
        actions=actions.actions,
        failed_action_modules=actions.failed_modules,
    )
    assert PlanBuilderCatalog.from_json(catalog.to_json()) == catalog
    assert catalog.to_json()[PlanBuilderCatalogKey.ACTIONS][0] == (
        actions.actions[0].to_json()
    )


# %% runs


def test_a_run_request_stages_by_default():
    request = RunRequest(plan=PlanDocument(name="x"))
    assert RunRequest.from_json(request.to_json()).mode is RunMode.STAGE


def test_a_run_request_with_an_unknown_mode_is_refused(read_json):
    with pytest.raises(InvalidDocumentValue):
        RunRequest.from_json(
            read_json("plan_builder/invalid/run_request_with_unknown_mode.json")
        )


def test_the_run_status_reads_the_exit_and_the_log(read_json):
    data = read_json("plan_builder/run_status.json")
    status = RunStatus.from_json(data)
    assert status.state is RunState.FAILED
    assert status.mode is RunMode.PERFORM
    assert status.return_code == data[RunStatusKey.RETURN_CODE]
    assert status.log == data[RunStatusKey.LOG]


def test_a_safety_stop_is_read_back_from_the_line_reporting_it():
    stop = SafetyStop(constraint="Left arm workspace (tool 0.004 m outside)")
    output = f"building the world\n{stop.to_output_line()}\nTraceback ...\n"

    assert SafetyStop.from_output(output) == stop
    assert stop.to_output_line().startswith(RunOutputMarker.SAFETY_STOP)


def test_output_reporting_no_safety_stop_reads_as_none():
    assert SafetyStop.from_output("the plan finished\n") is None


def test_a_run_status_carries_its_safety_stop():
    status = RunStatus(
        state=RunState.SAFETY_STOPPED,
        safety_stop=SafetyStop(constraint="Left arm workspace", acknowledged=True),
    )
    assert RunStatus.from_json(status.to_json()) == status
    assert SafetyStopKey in BROWSER_ENUMERATIONS


# %% run events


def test_a_run_event_is_read_back_from_the_line_reporting_it():
    event = RunEvent(
        kind=RunEventKind.STEP,
        step="step_3",
        state=StepState.RETRYING,
        attempt=1,
        attempts=3,
        arm="left",
        reason="red_cube moved 0.05 m since the plan was grounded.",
        next_attempt="detects its objects again and grounds the plan anew",
    )

    line = event.to_output_line()

    assert line.startswith(RunOutputMarker.RUN_EVENT)
    assert "\n" not in line
    assert RunEvent.from_output_line(line) == event


def test_a_perception_event_is_read_back_with_every_object_reported():
    event = RunEvent(
        kind=RunEventKind.PERCEPTION,
        step="step_2",
        perception=PerceptionReport(
            target="red_cube",
            type="plannedgraspable",
            color="red",
            box=Bounds(Vector3(0.475, 0.025, 0.83), Vector3(0.625, 0.175, 0.98)),
            grounded=Vector3(0.55, 0.1, 0.905),
            tolerance=0.02,
            objects=[
                ReportedObject(
                    position=Vector3(0.79, 0.145, 0.905),
                    size=Vector3(0.066, 0.061, 0.022),
                    colors=["red"],
                    verdict=ReportedObjectVerdict.OUTSIDE_BOX,
                    distance=0.19,
                )
            ],
            summary="red_cube was seen 19 cm from where the plan was validated.",
        ),
    )

    read = RunEvent.from_output_line(event.to_output_line())

    assert read == event
    assert PerceptionReportKey in BROWSER_ENUMERATIONS


def test_a_line_reporting_no_event_reads_as_none():
    assert RunEvent.from_output_line("[run log] step_1: attempt 1/3 succeeded") is None


def test_an_event_leaves_out_what_does_not_concern_it():
    event = RunEvent(
        kind=RunEventKind.MONITOR,
        step="step_3",
        monitor=RunMonitor.LOOK_AT,
        observation=MonitorObservation.HOLDS,
        target="red_cube",
    )
    assert set(event.to_json()) == {
        RunEventKey.KIND,
        RunEventKey.STEP,
        RunEventKey.MONITOR,
        RunEventKey.OBSERVATION,
        RunEventKey.TARGET,
    }


def test_a_run_status_carries_its_events():
    status = RunStatus(
        state=RunState.RUNNING,
        events=[
            RunEvent(kind=RunEventKind.STEP, step="step_1", state=StepState.PENDING),
            RunEvent(kind=RunEventKind.SAFETY_STOP, constraint="Left arm workspace"),
        ],
    )
    assert RunStatus.from_json(status.to_json()) == status
    for enumeration in (StepState, RunEventKind, RunMonitor, MonitorObservation):
        assert enumeration in BROWSER_ENUMERATIONS


def test_a_posture_carries_when_each_arm_last_reported():
    posture = RobotPosture(
        joint_positions={"left_shoulder_pan_joint": 0.3},
        arms=[
            ArmReport(arm="left_arm", age_seconds=0.2, live=True),
            ArmReport(arm="right_arm"),
        ],
        mirrored=True,
    )
    assert RobotPosture.from_json(posture.to_json()) == posture
    assert {ArmReportKey, RobotPostureKey} <= set(BROWSER_ENUMERATIONS)


def test_an_arm_that_never_reported_reads_as_not_live():
    arm = ArmReport.from_json({ArmReportKey.ARM: "left_arm"})
    assert arm.age_seconds is None
    assert not arm.live


def test_a_posture_reads_as_not_mirrored_and_without_arms_by_default():
    posture = RobotPosture.from_json({})
    assert not posture.mirrored
    assert posture.arms == []


def test_an_idle_status_names_no_mode_and_no_exit():
    written = RunStatus().to_json()
    assert written[RunStatusKey.STATE] == RunState.IDLE
    assert RunStatusKey.MODE not in written
    assert RunStatusKey.RETURN_CODE not in written


# %% browser


@pytest.mark.parametrize(
    "enumeration",
    [
        PlanBuilderRoute,
        PlanBuilderPageParameter,
        ActionFieldKind,
        ActionFieldKey,
        ActionSchemaKey,
        ActionCatalogKey,
        DestinationKey,
        RuleValue,
        RunMode,
        RunState,
        MonitorParameterKey,
    ],
)
def test_the_plan_builder_names_reach_the_browser(enumeration):
    assert enumeration in BROWSER_ENUMERATIONS


# %% demos


# %% topics a run on the real robot needs


# %% object models
