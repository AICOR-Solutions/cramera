"""
The plan builder plugin's documents: its names and routes, the constraints written in
plain language, the saved plans it lists, its limits and catalog, and how a demo run
reports its progress.

The plans themselves, the robots, actions and objects a plan uses and the demos
generated from a plan are part of the contract with CRAM and live in
:mod:`cramtract.plan_builder`; they are re-exported here so existing imports keep
working.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from enum import StrEnum

from typing_extensions import Any, Dict, List, Optional, Self

from cramtract.bundle.index import SceneIndexEntry
from cramtract.document import JsonDocument, document_field
from cramtract.environment_layout import EnvironmentLayout
from cramtract.geometry import Bounds, Vector3
from cramtract.live_messages import ConstraintMonitorType
from cramtract.robot_profile import CameraMount, RobotProfile
from cramtract.plan_builder import (
    PLAN_FORMAT_VERSION,
    IDENTIFIER_FORMAT_VERSION,
    ACTION_IDENTIFIER_FORMAT_VERSION,
    CLASS_NAME_FORMAT_VERSION,
    PlacementMode,
    DestinationKey,
    Destination,
    StepConstraintKey,
    StepConstraint,
    EnvironmentAnnotationsKey,
    EnvironmentAnnotations,
    LoadedEnvironmentKey,
    LoadedEnvironment,
    PlanStepKey,
    PlanStep,
    LegacyStepKind,
    MigratedAction,
    MigratedActionField,
    MIGRATED_ACTIONS,
    DESTINATION_KINDS,
    LegacyStepKey,
    LegacyPlanStep,
    PlannedRobotKey,
    PlannedRobot,
    PlannedObjectKey,
    PlannedObject,
    PlanKey,
    PLAN_NAME_CHARACTERS,
    FILE_NAME_SPACE,
    PlanName,
    PlanDocument,
    ActionFieldKind,
    ActionGroup,
    ActionFieldKey,
    ActionField,
    HiddenActionFieldKey,
    HiddenActionField,
    ActionSchemaKey,
    ActionSchema,
    FailedActionModuleKey,
    FailedActionModule,
    ActionCatalogKey,
    ActionCatalog,
    RobotModelKey,
    RobotModel,
    ObjectModelKey,
    ObjectModel,
    RequiredTopicKey,
    RequiredTopic,
    DemoDocumentKey,
    DemoDocument,
    DemoOption,
    RunMode,
    DEFAULT_EXECUTORS,
)

# %% plugin


class PlanBuilderName(StrEnum):
    """
    The names under which the plan builder is installed.
    """

    PLUGIN = "plan-builder"
    """
    The plugin's name, which is also its route segment and its side panel's identity.
    """


class PlanBuilderFile(StrEnum):
    """
    The browser files of the plan builder, relative to its web directory.
    """

    MODULE = "index.js"
    """
    The module the viewer registers, which links to the builder page.
    """

    PAGE = "builder.html"
    """
    The builder page, which needs the whole window.
    """

    STEPS_STYLESHEET = "steps.css"
    """
    The look of plan step cards, shared by the builder page and the viewer's panel.
    """


class PlanBuilderRoute(StrEnum):
    """
    The plan builder's routes, below ``/api/plugins/plan-builder/``.
    """

    CATALOG = "catalog"
    """
    The robots, environments, objects, saved plans and limits the builder offers.
    """

    PLANS = "plans"
    """
    The saved plans; a plan record posted here is saved.
    """

    PLAN = "plans/"
    """
    The prefix of one saved plan: ``plans/<identifier>``.
    """

    CONSTRAINT = "constraint"
    """
    Compiles a constraint written in plain language into the monitor it means.
    """

    DEMO = "demo"
    """
    The demo generated from a posted plan, without writing it.
    """

    DEMOS = "demos"
    """
    Writes the demo generated from a posted plan into the output directory.
    """

    RUN = "run"
    """
    The state of the demo process; a run request posted here starts a demo.
    """

    RUN_STOP = "run/stop"
    """
    Stops the demo process.
    """

    RUN_ACKNOWLEDGE = "run/acknowledge"
    """
    Acknowledges the safety stop of the demo started last, after which a demo may start
    again.
    """

    SCAN = "scan"
    """
    Looks for the objects in a region of the scene; a posted scan request answers with
    the plan's objects after the scan.
    """

    VALIDATE = "validate"
    """
    Tries every step of a posted plan in a copy of the twin without moving anything; a
    posted validation request answers with the validation's report.
    """

    VALIDATE_CANCEL = "validate/cancel"
    """
    Ends the validations running now, each of which then answers that it was cancelled;
    a post answers with the validation cancellation.
    """

    VALIDATE_PREVIEW = "validate/preview"
    """
    The motion of each step the validation started last grounded so far, which the page
    plays back while it waits; a get answers with the validation preview.
    """

    SHARED_PLAN = "shared-plan"
    """
    The plan an agent works on, shared with the open pages: a get answers with the
    shared plan, a posted shared plan replaces it.
    """

    CHECK = "check"
    """
    The grounding and check service's entry: validates a posted plan as :attr:`VALIDATE`
    does, without admitting it to a run, and answers with the plan's diagnostics.
    """

    SCENE = "scene"
    """
    The deployment's scene for the viewer's scene page: a post stages the robot
    profile's twin as a live scene unless a demo runs, whose world the page follows
    instead, and answers with the scene staging.
    """

    REACH = "reach"
    """
    What a robot model reaches and the table it works at; a posted reach request answers
    with the robot's reach.
    """

    OBJECT_FILES = "objects/"
    """
    The prefix of the object models' files: ``objects/<file>``.
    """

    OBJECT_THUMBNAILS = "object-thumbnails/"
    """
    The prefix of the object models' pictures: ``object-thumbnails/<model>`` answers a
    model's picture; a post of a PNG picture keeps it as the model's rendered picture.
    """

    ROBOT_FILES = "robots/"
    """
    The prefix of the robot models' files: ``robots/<robot>/<robot>.urdf`` describes a
    robot's model at rest, and names its meshes relative to itself.
    """

    ENVIRONMENTS = "environments"
    """
    Writes a URDF or xacro file of this machine as an environment bundle.
    """

    ENVIRONMENT_ANNOTATIONS = "environment-annotations"
    """
    The semantic annotations of an environment, which annotation fields offer; the
    :class:`EnvironmentAnnotationsParameter` values name the environment.
    """

    URDF_FOLDER = "urdf-folder"
    """
    Lists a folder of this machine: its folders and its URDF and xacro files; the
    :class:`UrdfFolderParameter` values name the folder.
    """

    POSTURE = "posture"
    """
    The joint positions the real robot's drivers report last, mirrored while the builder
    is attached to the real robot.
    """

    LAYOUT_SAVE = "environment-layout/save"
    """
    Keeps a proposed layout of an environment once the twin shows none of its moved
    bodies runs into anything new; a posted layout proposal answers with the layout
    saving.
    """

    LAYOUT_RESET = "environment-layout/reset"
    """
    Puts every body of an environment back where its bundle places it; a posted layout
    reset answers with the empty layout.
    """


class PlanBuilderTopic(StrEnum):
    """
    The plan builder's topics of the viewer's update stream, each named ``plan-
    builder/<topic>`` there; each follows the route of the same answer.
    """

    RUN = "run"
    """
    The state of the demo started last, as :attr:`PlanBuilderRoute.RUN` answers it.
    """

    POSTURE = "posture"
    """
    The real robot's posture, as :attr:`PlanBuilderRoute.POSTURE` answers it.
    """

    LAYOUTS = "layouts"
    """
    Where a person moved each environment's furniture, as the catalog's layouts.
    """

    SHARED_PLAN = "shared-plan"
    """
    The plan an agent works on, as :attr:`PlanBuilderRoute.SHARED_PLAN` answers it.
    """

    VALIDATION_PREVIEW = "validation-preview"
    """
    The motion of the validation started last, as
    :attr:`PlanBuilderRoute.VALIDATE_PREVIEW` answers it.
    """

    LIVE = "live"
    """
    The prefix of the reads of the live publisher the plan builder's runs and staged
    twin publish on: ``plan-builder/live/<route>`` follows that publisher's route as
    the viewer's ``live/<route>`` follows the default one.
    """


class PlanBuilderPageParameter(StrEnum):
    """
    The query parameters of the builder page, :attr:`PlanBuilderFile.PAGE`.
    """

    PLAN = "plan"
    """
    The identity of a saved plan the page opens.
    """

    ENVIRONMENT = "environment"
    """
    The name of an environment bundle a new plan starts in.
    """


class PlanBuilderVariable(StrEnum):
    """
    The environment variables the plan builder reads.
    """

    OUTPUT = "CRAMERA_PLAN_BUILDER_OUTPUT"
    """
    The directory generated demos are written to, below cramera's data directory by
    default.
    """

    PORT = "CRAMERA_PLAN_BUILDER_PORT"
    """
    The port started demos publish their world on, the live publisher's port by default.
    """

    RUN_PREFIX = "CRAMERA_PLAN_BUILDER_RUN_PREFIX"
    """
    The words, in shell syntax, put before the command a written demo is reported to run
    with, so that it runs where the plan builder runs; e.g. the ``docker compose exec``
    of its service when the plan builder runs in a container.

    Empty by default.
    """


# %% constraints


class ConstraintTextKey(StrEnum):
    """
    The keys of a request compiling a constraint.
    """

    TEXT = "text"
    """
    The constraint as it was written.
    """

    STEP_ACTION = "stepAction"
    """
    The action of the step the constraint is attached to.
    """

    STEP_OBJECT = "stepObject"
    """
    The object the step acts on.
    """

    OBJECTS = "objects"
    """
    The names of the plan's objects.
    """


@dataclass(kw_only=True)
class ConstraintText(JsonDocument):
    """
    A constraint to compile, with what the plan tells about its subject.
    """

    text: str = document_field(ConstraintTextKey.TEXT)
    """
    The constraint as it was written.
    """

    step_action: Optional[str] = document_field(
        ConstraintTextKey.STEP_ACTION, default=None
    )
    """
    The class name of the action of the step it is attached to, or None for a constraint
    not attached yet.
    """

    step_object: Optional[str] = document_field(
        ConstraintTextKey.STEP_OBJECT, default=None
    )
    """
    The identifier of the object the step acts on, which the constraint is about when
    the sentence names no object.
    """

    objects: List[str] = document_field(ConstraintTextKey.OBJECTS, default_factory=list)
    """
    The identifiers of the plan's objects, which a sentence can name.
    """


class UrdfEnvironmentKey(StrEnum):
    """
    The keys of a request loading a URDF as an environment.
    """

    PATH = "path"
    """
    The URDF or xacro file, as a path on the viewer's machine.
    """


@dataclass(kw_only=True)
class UrdfEnvironment(JsonDocument):
    """
    A URDF or xacro file of the viewer's machine to load as an environment.
    """

    path: str = document_field(UrdfEnvironmentKey.PATH)
    """
    The file, absolute or starting with ``~``.
    """


class EnvironmentAnnotationsParameter(StrEnum):
    """
    The query parameters of :attr:`PlanBuilderRoute.ENVIRONMENT_ANNOTATIONS`.
    """

    ENVIRONMENT = "environment"
    """
    The environment bundle's name.
    """


class UrdfFolderParameter(StrEnum):
    """
    The query parameters of :attr:`PlanBuilderRoute.URDF_FOLDER`.
    """

    PATH = "path"
    """
    The folder to list; the home folder without it.
    """


class UrdfFolderKey(StrEnum):
    """
    The keys of a folder listed to pick a URDF from.
    """

    PATH = "path"
    """
    The folder, as an absolute path.
    """

    PARENT = "parent"
    """
    The folder above it, or null at the root.
    """

    FOLDERS = "folders"
    """
    The names of the folders in it.
    """

    FILES = "files"
    """
    The names of the URDF and xacro files in it.
    """


@dataclass(kw_only=True)
class UrdfFolder(JsonDocument):
    """
    A folder of the viewer's machine as the URDF picker shows it; hidden entries are
    left out.
    """

    path: str = document_field(UrdfFolderKey.PATH)
    """
    The folder, as an absolute path.
    """

    parent: Optional[str] = document_field(UrdfFolderKey.PARENT, default=None)
    """
    The folder above it, or None at the root.
    """

    folders: List[str] = document_field(UrdfFolderKey.FOLDERS, default_factory=list)
    """
    The names of the folders in it, sorted.
    """

    files: List[str] = document_field(UrdfFolderKey.FILES, default_factory=list)
    """
    The names of the URDF and xacro files in it, sorted.
    """


class RuleValue(StrEnum):
    """
    Values of a rule's monitor parameters that stand for something the sentence or the
    plan supplies.
    """

    OBJECT = "@object"
    """
    The body name of the object the constraint is about.
    """

    LENGTH = "@length"
    """
    The length the sentence gives, in metres, or the rule's default length.
    """

    REFERENCE = "@reference"
    """
    The body name of a second object the sentence names, which the first is measured
    against.
    """


class ConstraintRuleKey(StrEnum):
    """
    The keys of one rule of the constraint rule book.
    """

    MONITOR_TYPE = "monitorType"
    """
    The monitor a matching sentence means.
    """

    PHRASING = "phrasing"
    """
    The regular expression a sentence matches.
    """

    EXAMPLES = "examples"
    """
    Wordings the rule understands, for people.
    """

    SENTENCE = "sentence"
    """
    A whole constraint the rule understands, offered to start from.
    """

    EFFECT = "effect"
    """
    What the monitor checks, for people.
    """

    PARAMETERS = "parameters"
    """
    The monitor's parameters.
    """

    DEFAULT_LENGTH = "defaultLength"
    """
    The length the monitor uses when the sentence gives none.
    """

    OBSERVED = "observed"
    """
    Whether the live publisher can observe the monitor.
    """

    SWITCH = "switch"
    """
    The boolean field of the step's action the constraint turns on.
    """

    CAMERA_MOUNT = "cameraMount"
    """
    The camera mount of the robots the rule is offered to.
    """


@dataclass(kw_only=True)
class ConstraintRule(JsonDocument):
    """
    One wording of a constraint and the monitor it means.
    """

    monitor_type: ConstraintMonitorType = document_field(ConstraintRuleKey.MONITOR_TYPE)
    """
    The monitor a matching sentence means.
    """

    phrasing: str = document_field(ConstraintRuleKey.PHRASING)
    """
    The regular expression a lowercase sentence is searched for.
    """

    examples: str = document_field(ConstraintRuleKey.EXAMPLES)
    """
    Wordings the rule understands, for the builder's explanation.
    """

    sentence: str = document_field(ConstraintRuleKey.SENTENCE)
    """
    A whole constraint the rule understands, which the builder offers to start from.
    """

    effect: str = document_field(ConstraintRuleKey.EFFECT)
    """
    What the monitor checks, for the builder's explanation.
    """

    parameters: Dict[str, Any] = document_field(
        ConstraintRuleKey.PARAMETERS, default_factory=dict
    )
    """
    The monitor's parameters by
    :class:`~cramera_protocol.live_messages.MonitorParameterKey`; a :class:`RuleValue`
    stands for what the sentence or the plan supplies.
    """

    default_length: Optional[float] = document_field(
        ConstraintRuleKey.DEFAULT_LENGTH, default=None
    )
    """
    The length in metres :attr:`RuleValue.LENGTH` stands for when the sentence gives
    none.
    """

    observed: bool = document_field(ConstraintRuleKey.OBSERVED, default=True)
    """
    Whether the live publisher can observe the monitor from the parameters alone.
    """

    switch: Optional[str] = document_field(ConstraintRuleKey.SWITCH, default=None)
    """
    The name of the boolean field the constraint turns on; it applies to a step whose
    action has a boolean field of that name.
    """

    camera_mount: Optional[CameraMount] = document_field(
        ConstraintRuleKey.CAMERA_MOUNT, default=None
    )
    """
    The camera mount of the robots the rule is offered to; None offers it to every
    robot.
    """

    def is_offered_to(self, camera_mount: Optional[CameraMount]) -> bool:
        """
        :param camera_mount: How a robot's camera is mounted, None when it is unknown.
        :return: Whether the rule is offered to that robot: a rule naming no mount to
            every robot, one naming a mount to a robot of that mount or of an unknown
            one.
        """
        return (
            self.camera_mount is None
            or camera_mount is None
            or self.camera_mount is camera_mount
        )


class ConstraintRuleBookKey(StrEnum):
    """
    The keys of the constraint rule book.
    """

    RULES = "rules"
    """
    The rules, in the order they are tried.
    """

    UNITS = "units"
    """
    The length units a sentence may use.
    """

    LENGTH = "length"
    """
    The regular expression finding a number and its unit.
    """


@dataclass(kw_only=True)
class ConstraintRuleBook(JsonDocument):
    """
    How sentences become monitors: rules tried in order, and how lengths are read.
    """

    rules: List[ConstraintRule] = document_field(
        ConstraintRuleBookKey.RULES, default_factory=list
    )
    """
    The rules, in the order they are tried; the first match wins.
    """

    units: Dict[str, float] = document_field(
        ConstraintRuleBookKey.UNITS, default_factory=dict
    )
    """
    How many metres one of each unit is, by the unit's spelling.
    """

    length: str = document_field(ConstraintRuleBookKey.LENGTH)
    """
    The regular expression whose first group is a number and second group a unit of
    :attr:`units`.
    """


# %% saved plans


class PlanSummaryKey(StrEnum):
    """
    The keys of a saved plan in the plan list.
    """

    IDENTIFIER = "id"
    """
    The plan's identity.
    """

    NAME = "name"
    """
    The plan's name.
    """

    UPDATED_AT = "updatedAt"
    """
    When the plan was last saved.
    """


@dataclass(kw_only=True)
class PlanSummary(JsonDocument):
    """
    A saved plan as the plan list offers it.
    """

    identifier: str = document_field(PlanSummaryKey.IDENTIFIER)
    """
    The plan's identity.
    """

    name: str = document_field(PlanSummaryKey.NAME)
    """
    The plan's name.
    """

    updated_at: str = document_field(PlanSummaryKey.UPDATED_AT)
    """
    When the plan was last saved, as an ISO 8601 date and time in UTC.
    """


class PlanRecordKey(StrEnum):
    """
    The keys of a plan with its identity.
    """

    IDENTIFIER = "id"
    """
    The plan's identity.
    """

    DOCUMENT = "document"
    """
    The plan.
    """


@dataclass(kw_only=True)
class PlanRecord(JsonDocument):
    """
    A plan with its identity: what is posted to be saved and what a saved plan is
    answered with.
    """

    document: PlanDocument = document_field(PlanRecordKey.DOCUMENT)
    """
    The plan.
    """

    identifier: Optional[str] = document_field(PlanRecordKey.IDENTIFIER, default=None)
    """
    The plan's identity; None in a request to save a new plan.
    """


class PlanListKey(StrEnum):
    """
    The keys of the plan list.
    """

    PLANS = "plans"
    """
    The saved plans.
    """


@dataclass(kw_only=True)
class PlanList(JsonDocument):
    """
    The saved plans.
    """

    plans: List[PlanSummary] = document_field(PlanListKey.PLANS, default_factory=list)
    """
    The saved plans, sorted by identity.
    """


# %% limits


class PlanBuilderLimitsKey(StrEnum):
    """
    The keys of the plan builder's limits.
    """

    MAXIMUM_ROBOTS = "maximumRobots"
    """
    How many robots a plan holds at most.
    """

    MAXIMUM_OBJECTS = "maximumObjects"
    """
    How many objects a plan holds at most.
    """

    MAXIMUM_STEPS = "maximumSteps"
    """
    How many steps a robot's plan holds at most.
    """

    MAXIMUM_CONSTRAINTS = "maximumConstraints"
    """
    How many constraints a step holds at most.
    """

    MAXIMUM_TEXT_LENGTH = "maximumTextLength"
    """
    How long a name, a task or a constraint is at most.
    """

    MAXIMUM_DOCUMENT_BYTES = "maximumDocumentBytes"
    """
    How large a posted plan is at most.
    """

    MAXIMUM_COORDINATE = "maximumCoordinate"
    """
    The largest magnitude of a coordinate or joint value.
    """

    MAXIMUM_LOG_BYTES = "maximumLogBytes"
    """
    How much of a demo's output is kept.
    """


KIBIBYTE = 1024
"""
The number of bytes in a kibibyte.
"""


@dataclass(kw_only=True)
class PlanBuilderLimits(JsonDocument):
    """
    The bounds every plan and demo stays within; the browser checks against the same
    values the server enforces.
    """

    maximum_robots: int = document_field(PlanBuilderLimitsKey.MAXIMUM_ROBOTS, default=8)
    """
    How many robots a plan holds at most.
    """

    maximum_objects: int = document_field(
        PlanBuilderLimitsKey.MAXIMUM_OBJECTS, default=64
    )
    """
    How many objects a plan holds at most.
    """

    maximum_steps: int = document_field(PlanBuilderLimitsKey.MAXIMUM_STEPS, default=64)
    """
    How many steps a robot's plan holds at most.
    """

    maximum_constraints: int = document_field(
        PlanBuilderLimitsKey.MAXIMUM_CONSTRAINTS, default=16
    )
    """
    How many constraints a step holds at most.
    """

    maximum_text_length: int = document_field(
        PlanBuilderLimitsKey.MAXIMUM_TEXT_LENGTH, default=200
    )
    """
    How many characters a name, a label, a task or a constraint has at most.
    """

    maximum_document_bytes: int = document_field(
        PlanBuilderLimitsKey.MAXIMUM_DOCUMENT_BYTES, default=512 * KIBIBYTE
    )
    """
    How large a posted plan's JSON is at most, in bytes.
    """

    maximum_coordinate: float = document_field(
        PlanBuilderLimitsKey.MAXIMUM_COORDINATE, default=1000.0
    )
    """
    The largest magnitude of a coordinate in metres or a joint value.
    """

    maximum_log_bytes: int = document_field(
        PlanBuilderLimitsKey.MAXIMUM_LOG_BYTES, default=64 * KIBIBYTE
    )
    """
    How many of the newest bytes of a demo's output are kept.
    """


# %% catalog


class PlanTemplateKey(StrEnum):
    """
    The keys of a plan template.
    """

    IDENTIFIER = "id"
    """
    The template's identity within its robot profile.
    """

    PLAN = "plan"
    """
    The plan a new plan copies.
    """


@dataclass(kw_only=True)
class PlanTemplate(JsonDocument):
    """
    A plan a robot profile offers to start from, whose values a person then adjusts.
    """

    identifier: str = document_field(PlanTemplateKey.IDENTIFIER)
    """
    The template's identity within its robot profile.
    """

    plan: PlanDocument = document_field(PlanTemplateKey.PLAN)
    """
    The plan a new plan copies; its name is the template's name.
    """


class PlanBuilderCatalogKey(StrEnum):
    """
    The keys of the plan builder's catalog.
    """

    SAVED_SURFACE_TYPES = "savedSurfaceTypes"
    """
    The surface type identifiers by the names plans saved them under before.
    """

    ROBOTS = "robots"
    """
    The robot models.
    """

    ENVIRONMENTS = "environments"
    """
    The environment bundles.
    """

    OBJECTS = "objects"
    """
    The object models.
    """

    SURFACE_TYPES = "surfaceTypes"
    """
    The classes of surfaces objects can be put on or in.
    """

    ACTIONS = "actions"
    """
    The native actions a step can be.
    """

    FAILED_ACTION_MODULES = "failedActionModules"
    """
    The action modules that cannot be imported.
    """

    CONSTRAINT_RULES = "constraintRules"
    """
    The wordings constraints understand.
    """

    PLANS = "plans"
    """
    The saved plans.
    """

    LIMITS = "limits"
    """
    The bounds plans and demos stay within.
    """

    LIVE_URL = "liveUrl"
    """
    Where started demos publish their world.
    """

    MISSING = "missing"
    """
    The CRAM modules that cannot be found.
    """

    PROFILE = "profile"
    """
    The robot profile the deployment configured.
    """

    TEMPLATES = "templates"
    """
    The plans the robot profile offers to start from.
    """

    UNVALIDATED_REAL_RUNS = "unvalidatedRealRuns"
    """
    Whether developer mode may run a plan on the real robot without a passed validation.
    """

    TWIN = "twin"
    """
    The deployment's world as its plans start from it, which a new plan copies.
    """

    LAYOUTS = "layouts"
    """
    Where a person moved the bodies of each environment.
    """


@dataclass(kw_only=True)
class PlanBuilderCatalog(JsonDocument):
    """
    What the plan builder offers.
    """

    live_url: str = document_field(PlanBuilderCatalogKey.LIVE_URL)
    """
    The base URL of the live publisher started demos publish on.
    """

    robots: List[RobotModel] = document_field(
        PlanBuilderCatalogKey.ROBOTS, default_factory=list
    )
    """
    The robot annotations of the CRAM workspace, sorted by name; empty without CRAM.
    """

    environments: List[SceneIndexEntry] = document_field(
        PlanBuilderCatalogKey.ENVIRONMENTS, default_factory=list
    )
    """
    The bundles without a robot, as the viewer's scene index lists them.
    """

    objects: List[ObjectModel] = document_field(
        PlanBuilderCatalogKey.OBJECTS, default_factory=list
    )
    """
    The object meshes of the CRAM workspace, sorted by identifier.
    """

    surface_types: List[str] = document_field(
        PlanBuilderCatalogKey.SURFACE_TYPES, default_factory=list
    )
    """
    The identifiers of the annotation classes with a supporting surface, such as
    ``table``, sorted.
    """

    saved_surface_types: Dict[str, str] = document_field(
        PlanBuilderCatalogKey.SAVED_SURFACE_TYPES, default_factory=dict
    )
    """
    The identifier of each surface type by the name plans of
    :data:`ACTION_IDENTIFIER_FORMAT_VERSION` and earlier saved it under, the
    annotation's class name then, such as ``Table``.
    """

    actions: List[ActionSchema] = document_field(
        PlanBuilderCatalogKey.ACTIONS, default_factory=list
    )
    """
    The native actions of the CRAM workspace, available or not; empty without CRAM.
    """

    failed_action_modules: List[FailedActionModule] = document_field(
        PlanBuilderCatalogKey.FAILED_ACTION_MODULES, default_factory=list
    )
    """
    The modules of the actions package that cannot be imported.
    """

    constraint_rules: List[ConstraintRule] = document_field(
        PlanBuilderCatalogKey.CONSTRAINT_RULES, default_factory=list
    )
    """
    The rules constraints are compiled with, in the order they are tried.
    """

    plans: List[PlanSummary] = document_field(
        PlanBuilderCatalogKey.PLANS, default_factory=list
    )
    """
    The saved plans.
    """

    limits: PlanBuilderLimits = document_field(
        PlanBuilderCatalogKey.LIMITS, default_factory=PlanBuilderLimits
    )
    """
    The bounds plans and demos stay within.
    """

    missing: List[str] = document_field(
        PlanBuilderCatalogKey.MISSING, default_factory=list
    )
    """
    The CRAM modules that cannot be found; robots, objects, surfaces and actions stay
    empty while one is missing.
    """

    profile: Optional[RobotProfile] = document_field(
        PlanBuilderCatalogKey.PROFILE, default=None
    )
    """
    The robot profile new plans start from, or None when the deployment configured none.
    """

    templates: List[PlanTemplate] = document_field(
        PlanBuilderCatalogKey.TEMPLATES, default_factory=list
    )
    """
    The plans the robot profile offers to start from, in the profile's order.
    """

    unvalidated_real_runs: bool = document_field(
        PlanBuilderCatalogKey.UNVALIDATED_REAL_RUNS, default=False
    )
    """
    Whether developer mode may run unvalidated plans on the real robot.
    """

    twin: Optional[PlanDocument] = document_field(
        PlanBuilderCatalogKey.TWIN, default=None
    )
    """
    The deployment's world as its plans start from it, which the viewer's scene page
    shows and a new plan copies: the profile's environment, its robot and, in
    simulation, the simulated scene's objects; None without a robot profile.
    """

    layouts: List[EnvironmentLayout] = document_field(
        PlanBuilderCatalogKey.LAYOUTS, default_factory=list
    )
    """
    Where a person moved bodies of an environment, one layout per environment that has
    moved bodies.
    """


# %% demos


class DemoSourceKey(StrEnum):
    """
    The keys of a generated demo.
    """

    FILE_NAME = "fileName"
    """
    The demo's file name.
    """

    SOURCE = "source"
    """
    The demo's Python source.
    """


@dataclass(kw_only=True)
class DemoSource(JsonDocument):
    """
    The demo generated from a plan.
    """

    file_name: str = document_field(DemoSourceKey.FILE_NAME)
    """
    The file name the demo is written under.
    """

    source: str = document_field(DemoSourceKey.SOURCE)
    """
    The demo's Python source.
    """


class SavedDemoKey(StrEnum):
    """
    The keys of a written demo.
    """

    PATH = "path"
    """
    Where the demo was written.
    """

    COMMAND = "command"
    """
    How to run it.
    """


@dataclass(kw_only=True)
class SavedDemo(JsonDocument):
    """
    A demo written into the output directory.
    """

    path: str = document_field(SavedDemoKey.PATH)
    """
    The demo file's absolute path.
    """

    command: str = document_field(SavedDemoKey.COMMAND)
    """
    The command that runs the demo.
    """


# %% runs


class ArmHaltLine(StrEnum):
    """
    The lines the plan builder's halt of the real robot's arms prints: that it is ready,
    and, once the plan builder closed its input after the stopped run and its Giskard
    ended, whether it commanded every arm zero velocities and every arm then reported
    standing still.
    """

    READY = "arm halt ready"
    """
    Printed once the halt reaches the controllers' command topics.
    """

    HALTED = (
        "arms halted: zero velocities commanded, every joint reports standing still"
    )
    """
    Printed once every arm was commanded zero velocities and reported standing still.
    """

    NOT_HALTED = "arms NOT confirmed halted"
    """
    Printed when an arm's controller was not found, or an arm did not report standing
    still in time.
    """


class RunState(StrEnum):
    """
    The state of the demo process.
    """

    IDLE = "idle"
    """
    No demo was started.
    """

    RUNNING = "running"
    """
    The demo runs.
    """

    SAVING = "saving"
    """
    The demo's run is over and its robot released; the demo still saves the run's
    record.
    """

    FINISHED = "finished"
    """
    The demo ended on its own with success.
    """

    FAILED = "failed"
    """
    The demo ended on its own with an error.
    """

    SAVE_FAILED = "save_failed"
    """
    The demo's run was over and its robot released, but saving the run's record failed.
    """

    STOPPED = "stopped"
    """
    The demo was stopped; a run on the real robot only once its Giskard ended, both arms
    were commanded zero velocities and reported standing still.
    """

    HALT_UNCONFIRMED = "halt_unconfirmed"
    """
    A run on the real robot was stopped, but the plan builder could not confirm in time
    that its Giskard ended, both arms were commanded zero velocities and reported
    standing still; the robot may still move.
    """

    SAFETY_STOPPED = "safety_stopped"
    """
    The demo was cancelled because a motion broke a safety limit; nothing resumes it.
    """

    REFUSED = "refused"
    """
    A run on the real robot ended before anything moved, as its check of the robot found
    something missing; the plan keeps its validation.
    """


class RunRequestKey(StrEnum):
    """
    The keys of a request starting a demo.
    """

    PLAN = "plan"
    """
    The plan whose demo starts.
    """

    MODE = "mode"
    """
    What the demo does.
    """

    OVERRIDE_VALIDATION = "overrideValidation"
    """
    Whether the run starts without the plan's passed validation.
    """


@dataclass(kw_only=True)
class RunRequest(JsonDocument):
    """
    Starts the demo of a plan, replacing a demo that still runs.
    """

    plan: PlanDocument = document_field(RunRequestKey.PLAN)
    """
    The plan whose demo is generated and started.
    """

    mode: RunMode = document_field(RunRequestKey.MODE, default=RunMode.STAGE)
    """
    What the demo does.
    """

    override_validation: bool = document_field(
        RunRequestKey.OVERRIDE_VALIDATION, default=False
    )
    """
    Whether a run of a mode needing a passed validation starts without one, as developer
    mode allows.
    """


class RunOutputMarker(StrEnum):
    """
    What a line of a demo's output starts with when it tells the plan builder something.
    """

    SAFETY_STOP = "[safety stop]"
    """
    A motion broke a safety limit, which the rest of the line names.
    """

    RUN_EVENT = "[run event]"
    """
    Something happened while the plan ran, which the rest of the line holds as the JSON
    of a :class:`RunEvent`.
    """


# %% run events


class StepState(StrEnum):
    """
    Where a step of a running plan stands.
    """

    PENDING = "pending"
    """
    The step has not started yet.
    """

    RUNNING = "running"
    """
    An attempt at the step runs.
    """

    RETRYING = "retrying"
    """
    An attempt at the step failed and the step is attempted again.
    """

    DONE = "done"
    """
    The step succeeded.
    """

    FAILED = "failed"
    """
    The step failed for good: it used up its attempts or a safety limit stopped it.
    """


class RunEventKind(StrEnum):
    """
    What a run event tells.
    """

    STEP = "step"
    """
    A step changed its state.
    """

    MONITOR = "monitor"
    """
    What a monitor observes changed.
    """

    PERCEIVED = "perceived"
    """
    A step perceived an object, and the color it shows.
    """

    SAFETY_STOP = "safetyStop"
    """
    A motion broke a safety limit, and the run ends.
    """

    RECORD_SAVING = "recordSaving"
    """
    The run is over and its robot released; the run's record is being saved.
    """

    REGROUNDED = "regrounded"
    """
    An object a step expects in place was found elsewhere before the step moved
    anything, and the step and the ones after it were grounded anew where it lies.
    """

    CONTINUED_UNSEEN = "continuedUnseen"
    """
    An object a step expects in place was not seen, or the robot's perception did not
    answer, before the step moved anything, and the step acts where the plan was
    grounded with the object, as a lenient runtime check allows; :attr:`RunEvent.reason`
    says what was not seen or did not answer.
    """

    REFUSED = "refused"
    """
    The check of the real robot before the run found something missing, so the run ends
    before it started Giskard or commanded anything; :attr:`RunEvent.reason` says what
    is missing and what to do.
    """

    PERCEPTION = "perception"
    """
    A perception query of a step was answered, or went unanswered;
    :attr:`RunEvent.perception` says what was asked, what came back and which object the
    step took.
    """


class RunMonitor(StrEnum):
    """
    A monitor of a run whose observations the run reports.
    """

    LOOK_AT = "lookAt"
    """
    Whether the robot's camera keeps a step's object in view.
    """

    SAFETY = "safety"
    """
    Whether every motion keeps to the robot profile's safety limits.
    """


class MonitorObservation(StrEnum):
    """
    What a run's monitor observes.
    """

    HOLDS = "holds"
    """
    What the monitor watches holds: the object is in view, the limits are kept.
    """

    VIOLATED = "violated"
    """
    What the monitor watches is violated.
    """


class RunEventKey(StrEnum):
    """
    The keys of a run event.
    """

    KIND = "kind"
    """
    What the event tells.
    """

    STEP = "step"
    """
    The identity of the step it concerns.
    """

    STATE = "state"
    """
    The state the step changed to.
    """

    ATTEMPT = "attempt"
    """
    Which attempt at the step, counting from 1.
    """

    ATTEMPTS = "attempts"
    """
    How many attempts the step has at most.
    """

    ARM = "arm"
    """
    The arm the attempt uses.
    """

    REASON = "reason"
    """
    Why the attempt failed.
    """

    NEXT_ATTEMPT = "nextAttempt"
    """
    How the next attempt differs.
    """

    MONITOR = "monitor"
    """
    The monitor whose observation changed.
    """

    OBSERVATION = "observation"
    """
    What the monitor observes now.
    """

    TARGET = "target"
    """
    The object the event concerns.
    """

    COLOR = "color"
    """
    The color a perceived object shows.
    """

    CONSTRAINT = "constraint"
    """
    The broken safety limit.
    """

    PERCEPTION = "perception"
    """
    What a perception query asked and what came back.
    """


# %% perception reports


class ReportedObjectVerdict(StrEnum):
    """
    Whether a step took an object its perception reported, and why not.
    """

    ACCEPTED = "accepted"
    """
    The step took it, close enough to where the plan expects it.
    """

    TOO_FAR = "tooFar"
    """
    The step took it, but it lies farther from where the step expected it than the step
    allows, so the step stops before moving.
    """

    NOT_CHOSEN = "notChosen"
    """
    It would do, but the step took another object reported before it.
    """

    WRONG_COLOR = "wrongColor"
    """
    It shows none of the colors asked for.
    """

    WRONG_TYPE = "wrongType"
    """
    It is of another type than the one asked for.
    """

    OUTSIDE_BOX = "outsideBox"
    """
    It lies outside the box the step looked in.
    """


class DetectionPurpose(StrEnum):
    """
    Why a step's perception looked for an object.
    """

    STEP = "step"
    """
    The step is a detection, finding the object for later steps.
    """

    IN_PLACE_CHECK = "inPlaceCheck"
    """
    Before the step moved, it checked that the object still lies where the plan expects
    it.
    """

    BEFORE_GRASP = "beforeGrasp"
    """
    The step looked at the object again just before grasping it, to grasp it where it
    lies now.
    """

    TABLE_SEARCH = "tableSearch"
    """
    The object was not where the step expected it, and the step searched the table for
    it again.
    """


class SurfaceDepthKey(StrEnum):
    """
    The keys of how far a reported object lay inside the surface it stands on.
    """

    SURFACE = "surface"
    """
    The surface it stands on.
    """

    DEPTH = "depth"
    """
    How far it lay inside it.
    """


@dataclass(kw_only=True)
class SurfaceDepth(JsonDocument):
    """
    How far a perception put the object looked for inside the supporting surface it
    stands on, such as a cube a few millimetres inside the table, which the object is
    raised by to rest on the surface.
    """

    surface: str = document_field(SurfaceDepthKey.SURFACE)
    """
    The name of the surface, such as the table.
    """

    depth: float = document_field(SurfaceDepthKey.DEPTH)
    """
    How far, in metres, the object's lowest point lay below the surface's top.
    """


class ReportedObjectKey(StrEnum):
    """
    The keys of an object a perception query reported.
    """

    POSITION = "position"
    """
    Where it was seen.
    """

    SIZE = "size"
    """
    The extent of the box around it.
    """

    COLORS = "colors"
    """
    The colors it was seen in.
    """

    TYPE = "type"
    """
    The type it was reported as.
    """

    VERDICT = "verdict"
    """
    Whether the step took it, and why not.
    """

    DISTANCE = "distance"
    """
    How far it lies from where the step expected the object.
    """

    INSIDE_SURFACE = "insideSurface"
    """
    How far it lay inside the surface it stands on.
    """

    SIZE_DIFFERS = "sizeDiffers"
    """
    Whether its size differs clearly from the object's looked for.
    """


@dataclass(kw_only=True)
class ReportedObject(JsonDocument):
    """
    One object a perception query reported, and whether the step took it.
    """

    position: Vector3 = document_field(ReportedObjectKey.POSITION)
    """
    Where it was seen, in metres in the world's root.
    """

    size: Optional[Vector3] = document_field(ReportedObjectKey.SIZE, default=None)
    """
    The extent of the box around it in metres, None when none was measured.
    """

    colors: List[str] = document_field(ReportedObjectKey.COLORS, default_factory=list)
    """
    The colors it was seen in, most dominant first, as the perception names them.
    """

    type: str = document_field(ReportedObjectKey.TYPE, default="")
    """
    The type it was reported as, empty for an object the perception did not classify.
    """

    verdict: ReportedObjectVerdict = document_field(ReportedObjectKey.VERDICT)
    """
    Whether the step took it, and why not.
    """

    distance: Optional[float] = document_field(ReportedObjectKey.DISTANCE, default=None)
    """
    How far it lies, horizontally, from where the step expected the object, see
    :attr:`PerceptionReport.grounded`, in metres; None for a query without such a
    position.
    """

    inside_surface: Optional[SurfaceDepth] = document_field(
        ReportedObjectKey.INSIDE_SURFACE, default=None
    )
    """
    How far it lay inside the surface it stands on, had it been the plan's object looked
    for; None when it lay inside none, or the query looks for none of the plan's
    objects.
    """

    size_differs: bool = document_field(ReportedObjectKey.SIZE_DIFFERS, default=False)
    """
    Whether the size measured differs clearly from the size of the plan's object looked
    for, which hints at a perception error; False for an object of another kind, one
    without a measured size, or when the query looks for none of the plan's objects.
    """


class PerceptionReportKey(StrEnum):
    """
    The keys of a perception report.
    """

    TARGET = "target"
    """
    The plan's object looked for.
    """

    LOOKED_FOR = "lookedFor"
    """
    The object looked for as a person names it.
    """

    TYPE = "type"
    """
    The type asked for.
    """

    COLOR = "color"
    """
    The color asked for.
    """

    BOX = "box"
    """
    The box looked in.
    """

    TABLE_WIDE = "tableWide"
    """
    Whether the box is the whole table.
    """

    GROUNDED = "grounded"
    """
    Where the step expected the object before the query, which distances are measured
    from.
    """

    VALIDATED = "validated"
    """
    Where the plan was validated with the object, when the step expected it elsewhere.
    """

    TOLERANCE = "tolerance"
    """
    How far from there the object may lie.
    """

    ANSWERED = "answered"
    """
    Whether the perception answered.
    """

    OBJECTS = "objects"
    """
    The objects reported.
    """

    SUMMARY = "summary"
    """
    The report as a person reads it.
    """

    PURPOSE = "purpose"
    """
    Why the step looked.
    """

    WARNINGS = "warnings"
    """
    What a person should know of the report.
    """

    EXPECTED_SIZE = "expectedSize"
    """
    The size of the plan's object looked for.
    """


@dataclass(kw_only=True)
class PerceptionReport(JsonDocument):
    """
    One perception query of a step: what was asked, every object that came back, which
    one the step took and why the others not, and the outcome in one sentence.
    """

    target: Optional[str] = document_field(PerceptionReportKey.TARGET, default=None)
    """
    The identity of the plan's object looked for, None when the query names none.
    """

    looked_for: str = document_field(PerceptionReportKey.LOOKED_FOR, default="")
    """
    The object looked for as a person names it, such as "the red cube" or "a red
    object"; :attr:`type` is what the perception checks.
    """

    type: str = document_field(PerceptionReportKey.TYPE)
    """
    The type asked for, as the perception names it.
    """

    color: Optional[str] = document_field(PerceptionReportKey.COLOR, default=None)
    """
    The color asked for, None for any.
    """

    box: Bounds = document_field(PerceptionReportKey.BOX)
    """
    The box looked in, in metres in the world's root.
    """

    table_wide: bool = document_field(PerceptionReportKey.TABLE_WIDE, default=False)
    """
    Whether the box is the whole table rather than one around where the plan was
    validated.
    """

    grounded: Optional[Vector3] = document_field(
        PerceptionReportKey.GROUNDED, default=None
    )
    """
    Where the step expected the object just before the query, which the distances are
    measured from: where the plan was validated, or, when the step was planned again
    since, where the object was last seen; None when the step expects it nowhere in
    particular.
    """

    validated: Optional[Vector3] = document_field(
        PerceptionReportKey.VALIDATED, default=None
    )
    """
    Where the plan was validated with the object, when the step was planned again since
    with the object expected elsewhere, at :attr:`grounded`; None otherwise.
    """

    tolerance: Optional[float] = document_field(
        PerceptionReportKey.TOLERANCE, default=None
    )
    """
    How far, in metres, from :attr:`grounded` the object may lie for the step to go on.
    """

    answered: bool = document_field(PerceptionReportKey.ANSWERED, default=True)
    """
    Whether the perception answered; an unanswered query reports no objects.
    """

    objects: List[ReportedObject] = document_field(
        PerceptionReportKey.OBJECTS, default_factory=list
    )
    """
    Every object the perception reported, in the order it reported them.
    """

    summary: str = document_field(PerceptionReportKey.SUMMARY, default="")
    """
    The outcome as a person reads it, such as "In-place check: red cube 19 cm off,
    outside the 7.5 cm search.".
    """

    purpose: Optional[DetectionPurpose] = document_field(
        PerceptionReportKey.PURPOSE, default=None
    )
    """
    Why the step looked, None for a report recorded before reports said so.
    """

    warnings: List[str] = document_field(
        PerceptionReportKey.WARNINGS, default_factory=list
    )
    """
    What a person should know of the report, each as a sentence: an object of the kind
    looked for that the step did not use, one it ignored, or the one it used measured
    clearly unlike the plan's object.
    """

    expected_size: Optional[Vector3] = document_field(
        PerceptionReportKey.EXPECTED_SIZE, default=None
    )
    """
    The extent of the box around the plan's object looked for, in metres; None when the
    query looks for none of the plan's objects.
    """


@dataclass(kw_only=True)
class RunEvent(JsonDocument):
    """
    One thing that happened while a plan ran, as the run view follows it: a step changed
    its state, a monitor its observation, a step perceived an object, a safety limit
    stopped the run, or the run ended and its record is being saved.

    The fields beside :attr:`kind` that do not concern it are None.
    """

    kind: RunEventKind = document_field(RunEventKey.KIND)
    """
    What the event tells.
    """

    step: Optional[str] = document_field(RunEventKey.STEP, default=None)
    """
    The identity of the step it concerns, None for the whole run.
    """

    state: Optional[StepState] = document_field(RunEventKey.STATE, default=None)
    """
    For a step event: the state the step changed to.
    """

    attempt: Optional[int] = document_field(RunEventKey.ATTEMPT, default=None)
    """
    For a step event: which attempt at the step, counting from 1.
    """

    attempts: Optional[int] = document_field(RunEventKey.ATTEMPTS, default=None)
    """
    For a step event: how many attempts the step has at most.
    """

    arm: Optional[str] = document_field(RunEventKey.ARM, default=None)
    """
    For a step event: the arm the step uses, by the protocol's identifier, None when its
    grounding chose none.
    """

    reason: Optional[str] = document_field(RunEventKey.REASON, default=None)
    """
    For a step that is retried or failed, or a refused run: why, as a person reads it.
    """

    next_attempt: Optional[str] = document_field(RunEventKey.NEXT_ATTEMPT, default=None)
    """
    For a step that is retried: how the next attempt differs, as a person reads it.
    """

    monitor: Optional[RunMonitor] = document_field(RunEventKey.MONITOR, default=None)
    """
    For a monitor event: the monitor.
    """

    observation: Optional[MonitorObservation] = document_field(
        RunEventKey.OBSERVATION, default=None
    )
    """
    For a monitor event: what the monitor observes now.
    """

    target: Optional[str] = document_field(RunEventKey.TARGET, default=None)
    """
    The identity of the object a look-at keeps in view or a step perceived.
    """

    color: Optional[str] = document_field(RunEventKey.COLOR, default=None)
    """
    For a perceived object: the color it shows, by the protocol's identifier.
    """

    constraint: Optional[str] = document_field(RunEventKey.CONSTRAINT, default=None)
    """
    For a safety stop: the broken safety limit and how it was broken; for the safety
    monitor: the limits it watches, comma-separated, as a person reads them.
    """

    perception: Optional[PerceptionReport] = document_field(
        RunEventKey.PERCEPTION, default=None
    )
    """
    For a perception event: what the query asked and what came back.
    """

    def to_output_line(self) -> str:
        """
        :return: The line of a demo's output reporting the event.
        """
        return f"{RunOutputMarker.RUN_EVENT} {json.dumps(self.to_json())}"

    @classmethod
    def from_output_line(cls, line: str) -> Optional[Self]:
        """
        :param line: A line of a demo's output, without its line break.
        :return: The event it reports, or None for a line reporting none.
        """
        if not line.startswith(RunOutputMarker.RUN_EVENT):
            return None
        return cls.from_json(
            json.loads(line.removeprefix(RunOutputMarker.RUN_EVENT).strip())
        )


class SafetyStopKey(StrEnum):
    """
    The keys of a safety stop.
    """

    CONSTRAINT = "constraint"
    """
    The broken safety limit.
    """

    ACKNOWLEDGED = "acknowledged"
    """
    Whether a person acknowledged the stop.
    """


@dataclass(kw_only=True)
class SafetyStop(JsonDocument):
    """
    A demo cancelled because a motion broke a safety limit.

    No demo starts until a person acknowledged it, and then only from the plan's
    beginning.
    """

    constraint: str = document_field(SafetyStopKey.CONSTRAINT)
    """
    The broken safety limit and how it was broken, as a person reads it.
    """

    acknowledged: bool = document_field(SafetyStopKey.ACKNOWLEDGED, default=False)
    """
    Whether a person acknowledged the stop.
    """

    def to_output_line(self) -> str:
        """
        :return: The line of a demo's output reporting the stop.
        """
        return f"{RunOutputMarker.SAFETY_STOP} {self.constraint}"

    @classmethod
    def from_output(cls, output: str) -> Optional[Self]:
        """
        :param output: A demo's output.
        :return: The last stop the output reports, unacknowledged, or None.
        """
        reported = [
            line.removeprefix(RunOutputMarker.SAFETY_STOP).strip()
            for line in output.splitlines()
            if line.startswith(RunOutputMarker.SAFETY_STOP)
        ]
        if not reported:
            return None
        return cls(constraint=reported[-1])


class StopAfterMotions(StrEnum):
    """
    What a Stop that came once a run's motions were over did: it halted the arms and
    left the run to save its record and end as it would have.
    """

    HALTED = "halted"
    """
    Every arm was commanded zero velocities and reported standing still.
    """

    HALT_UNCONFIRMED = "halt_unconfirmed"
    """
    The plan builder could not confirm in time that every arm was commanded zero
    velocities and reported standing still; the robot may still move.
    """


class RunStatusKey(StrEnum):
    """
    The keys of the demo process's state.
    """

    STATE = "state"
    """
    The process's state.
    """

    MODE = "mode"
    """
    What the demo does.
    """

    RETURN_CODE = "returnCode"
    """
    The process's exit status.
    """

    LOG = "log"
    """
    The newest output.
    """

    PATH = "path"
    """
    The demo file.
    """

    SAFETY_STOP = "safetyStop"
    """
    The safety stop that cancelled the demo.
    """

    EVENTS = "events"
    """
    What happened while the demo ran.
    """

    STOP_AFTER_MOTIONS = "stopAfterMotions"
    """
    What a Stop that came once the run's motions were over did.
    """

    VALIDATION_HELD = "validationHeld"
    """
    Whether the plan builder holds a passed validation a run may start with.
    """

    SIMULATED_TWIN = "simulatedTwin"
    """
    Whether the demo only stages the deployment's twin in a simulation.
    """

    PUBLISHED = "published"
    """
    Whether the running demo's live world is published yet.
    """


@dataclass(kw_only=True)
class RunStatus(JsonDocument):
    """
    The state of the demo process and its newest output.
    """

    state: RunState = document_field(RunStatusKey.STATE, default=RunState.IDLE)
    """
    The process's state.
    """

    mode: Optional[RunMode] = document_field(RunStatusKey.MODE, default=None)
    """
    What the demo does, or None before one was started.
    """

    return_code: Optional[int] = document_field(RunStatusKey.RETURN_CODE, default=None)
    """
    The process's exit status, or None while it runs.
    """

    log: str = document_field(RunStatusKey.LOG, default="")
    """
    The newest output of the process, at most
    :attr:`PlanBuilderLimits.maximum_log_bytes` of it.
    """

    path: Optional[str] = document_field(RunStatusKey.PATH, default=None)
    """
    The started demo file.
    """

    safety_stop: Optional[SafetyStop] = document_field(
        RunStatusKey.SAFETY_STOP, default=None
    )
    """
    The safety stop that cancelled the demo, or None.
    """

    events: List[RunEvent] = document_field(RunStatusKey.EVENTS, default_factory=list)
    """
    Every event the demo reported, in order; its lines are not part of :attr:`log`.
    """

    stop_after_motions: Optional[StopAfterMotions] = document_field(
        RunStatusKey.STOP_AFTER_MOTIONS, default=None
    )
    """
    What a Stop did that came once the run's motions were over, which leaves the run's
    record saving and its state as it would have been; None when no such Stop came.
    """

    validation_held: Optional[bool] = document_field(
        RunStatusKey.VALIDATION_HELD, default=None
    )
    """
    Whether the plan builder holds a passed validation a run needing one may start with,
    which it keeps in memory only, so a restart loses it; None where the status does not
    say, as the demo process's own does not.
    """

    simulated_twin: Optional[bool] = document_field(
        RunStatusKey.SIMULATED_TWIN, default=None
    )
    """
    Whether the demo only stages a world, in a deployment that is not attached to the
    real robot: it moves nothing, simulated or real, and was not started as a run of a
    plan, so leaving the site or closing the application may end it. False for every
    run of a plan, and for a staged world while attached to the real robot, where a
    staged world may be what drives it; None where the status does not say, as the demo
    process's own does not.
    """

    published: Optional[bool] = document_field(RunStatusKey.PUBLISHED, default=None)
    """
    Whether the running demo's live publisher answers, as it does once its world is
    built: pages read the live world only from then on. None while no demo runs, and
    where the status does not say.
    """


class SceneStagingKey(StrEnum):
    """
    The keys of the answer to :attr:`PlanBuilderRoute.SCENE`.
    """

    LIVE_URL = "liveUrl"
    """
    The base URL of the live publisher whose world the scene page follows.
    """

    RUN = "run"
    """
    The state of the demo publishing that world: the staged twin, or the run that goes
    on.
    """


@dataclass(kw_only=True)
class SceneStaging(JsonDocument):
    """
    Where the viewer's scene page finds the deployment's world.
    """

    live_url: str = document_field(SceneStagingKey.LIVE_URL)
    """
    The base URL of the live publisher whose world the scene page follows.
    """

    run: RunStatus = document_field(SceneStagingKey.RUN)
    """
    The state of the demo publishing that world.
    """


class ArmReportKey(StrEnum):
    """
    The keys of when one arm's driver last reported its joint positions.
    """

    ARM = "arm"
    """
    The arm's name.
    """

    AGE_SECONDS = "ageSeconds"
    """
    Seconds since its driver last reported.
    """

    LIVE = "live"
    """
    Whether its driver reported recently enough for the posture to show the arm.
    """


@dataclass(kw_only=True)
class ArmReport(JsonDocument):
    """
    When one arm's driver last reported its joint positions; one arm's driver can stop
    while the other's goes on.
    """

    arm: str = document_field(ArmReportKey.ARM)
    """
    The arm's name, the namespace its driver publishes its joint states in, such as
    ``left_arm``.
    """

    age_seconds: Optional[float] = document_field(
        ArmReportKey.AGE_SECONDS, default=None
    )
    """
    Seconds since its driver last reported, or None while it never did.
    """

    live: bool = document_field(ArmReportKey.LIVE, default=False)
    """
    Whether its driver reported recently enough that the posture shows where the arm
    stands; false unless the plan builder found it so.
    """


class RobotPostureKey(StrEnum):
    """
    The keys of the posture the real robot's drivers report.
    """

    JOINT_POSITIONS = "jointPositions"
    """
    The position of each joint by its name.
    """

    ARMS = "arms"
    """
    When each arm's driver last reported.
    """

    MIRRORED = "mirrored"
    """
    Whether the plan builder mirrors a real robot's posture.
    """


@dataclass(kw_only=True)
class RobotPosture(JsonDocument):
    """
    The joint positions the real robot's drivers reported last, and how long ago each
    arm's driver did.
    """

    joint_positions: Dict[str, float] = document_field(
        RobotPostureKey.JOINT_POSITIONS, default_factory=dict
    )
    """
    The position of each joint by its name; empty while nothing was reported.
    """

    arms: List[ArmReport] = document_field(RobotPostureKey.ARMS, default_factory=list)
    """
    When each arm's driver last reported; empty while the mirror reported nothing.
    """

    mirrored: bool = document_field(RobotPostureKey.MIRRORED, default=False)
    """
    Whether the plan builder mirrors a real robot's posture; false in simulation, where
    no driver reports.
    """


# %% plans naming the planner's classes


@dataclass(frozen=True)
class SavedNames:
    """
    The identifiers of what plans of earlier format versions named by the planner's
    names, as a catalog lists them: actions and robot models, saved by class name up to
    :data:`CLASS_NAME_FORMAT_VERSION`, and enumeration members and surface types, saved
    by member and class name up to :data:`ACTION_IDENTIFIER_FORMAT_VERSION`.
    """

    actions: Dict[str, str]
    """
    The action identifiers by saved name.
    """

    robots: Dict[str, str]
    """
    The robot identifiers by saved name.
    """

    members: Dict[str, Dict[str, Dict[str, str]]] = field(default_factory=dict)
    """
    The member identifiers by saved name, by action identifier and field identifier.
    """

    surface_types: Dict[str, str] = field(default_factory=dict)
    """
    The surface type identifiers by saved name.
    """

    @classmethod
    def of_catalog(cls, catalog: PlanBuilderCatalog) -> Self:
        """
        :param catalog: A plan builder catalog.
        :return: The names its actions, robots, members and surface types were saved
            under.
        """
        return cls(
            actions={
                saved: schema.name
                for schema in catalog.actions
                for saved in schema.saved_as
            },
            robots={
                saved: robot.name
                for robot in catalog.robots
                for saved in robot.saved_as
            },
            members={
                schema.name: {
                    offered.name: dict(offered.saved_members)
                    for offered in schema.fields
                    if offered.saved_members
                }
                for schema in catalog.actions
            },
            surface_types=dict(catalog.saved_surface_types),
        )

    def translated(self, plan: PlanDocument) -> PlanDocument:
        """
        :param plan: A plan.
        :return: The plan with every saved name replaced by its identifier and carrying
            :data:`PLAN_FORMAT_VERSION`; a plan of that version unchanged. A name the
            catalog does not list stays, for the catalog check to report.
        """
        if plan.format_version >= PLAN_FORMAT_VERSION:
            return plan
        if plan.format_version >= IDENTIFIER_FORMAT_VERSION:
            return replace(plan, format_version=PLAN_FORMAT_VERSION)
        if plan.format_version < ACTION_IDENTIFIER_FORMAT_VERSION:
            plan = replace(
                plan,
                robots=[
                    replace(
                        robot,
                        model=self.robots.get(robot.model, robot.model),
                        steps=[
                            replace(
                                step, action=self.actions.get(step.action, step.action)
                            )
                            for step in robot.steps
                        ],
                    )
                    for robot in plan.robots
                ],
            )
        return replace(
            plan,
            format_version=PLAN_FORMAT_VERSION,
            robots=[
                replace(
                    robot, steps=[self.translated_step(step) for step in robot.steps]
                )
                for robot in plan.robots
            ],
        )

    def translated_step(self, step: PlanStep) -> PlanStep:
        """
        :param step: A step naming its action by identifier.
        :return: The step with the saved names of its members and surface types
            replaced by their identifiers.
        """
        members = self.members.get(step.action, {})
        return replace(
            step,
            values={
                name: self.translated_value(value, members.get(name, {}))
                for name, value in step.values.items()
            },
        )

    def translated_value(self, value: Any, members: Dict[str, str]) -> Any:
        """
        :param value: A step's value.
        :param members: The member identifiers of the value's field by saved name.
        :return: A saved member name as its identifier, a destination with its surface
            type's identifier, anything else as it is.
        """
        if isinstance(value, str):
            return members.get(value, value)
        if isinstance(value, dict) and isinstance(
            value.get(DestinationKey.SURFACE_TYPE), str
        ):
            surface_type = value[DestinationKey.SURFACE_TYPE]
            return {
                **value,
                DestinationKey.SURFACE_TYPE: self.surface_types.get(
                    surface_type, surface_type
                ),
            }
        return value
