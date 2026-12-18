"""
Validating a plan: the report of how each step fared, which passes only when no step
failed or went unchecked, and the run mode that starts only for a validated plan.
"""

from __future__ import annotations


from cramera_protocol.browser import BROWSER_ENUMERATIONS
from cramera_protocol.plan_builder import PlanDocument, RunMode, RunRequest
from cramera_protocol.plan_builder import PlanBuilderRoute, PlanBuilderTopic
from cramera_protocol.validation import (
    MotionFrameKey,
    StepMotionKey,
    StepFailureReason,
    StepValidationKey,
    StepVerdict,
    ValidationPreviewKey,
)

# %% reports


# %% the robot's run


def test_a_run_request_keeps_the_validation_unless_it_overrides_it():
    request = RunRequest(plan=PlanDocument(name="plan"), mode=RunMode.ROBOT)
    overriding = RunRequest(
        plan=PlanDocument(name="plan"), mode=RunMode.ROBOT, override_validation=True
    )
    assert RunRequest.from_json(request.to_json()).override_validation is False
    assert RunRequest.from_json(overriding.to_json()) == overriding


def test_the_browser_reads_the_names_of_a_validation():
    assert {
        StepVerdict,
        StepFailureReason,
        StepValidationKey,
    } <= set(BROWSER_ENUMERATIONS)


# %% the grounding a validation passes on


# %% the motion a validation shows while it runs


def test_the_browser_reads_the_names_of_a_validation_preview():
    assert {StepMotionKey, MotionFrameKey, ValidationPreviewKey} <= set(
        BROWSER_ENUMERATIONS
    )
    assert PlanBuilderRoute.VALIDATE_PREVIEW == "validate/preview"
    assert PlanBuilderTopic.VALIDATION_PREVIEW == "validation-preview"
