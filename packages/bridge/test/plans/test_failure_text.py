"""
How a step's failure reads for a person on the plan builder's page.
"""

from __future__ import annotations

from coraplex.exceptions import NothingPerceived
from cramera_bridge.plans.grounding import NOT_SEEN, failure_text
from cramera_bridge.plans.run_log import AttemptOutcome, StepAttempt
from cramera_bridge.plans.world import PlannedGraspableFromAbove


def test_a_detection_that_saw_nothing_is_said_without_class_names():
    said = failure_text(NothingPerceived(semantic_annotation=PlannedGraspableFromAbove))
    assert said == NOT_SEEN
    assert "PlannedGraspableFromAbove" not in said
    assert "query" not in said


def test_a_failure_is_said_without_a_closing_period_as_the_page_ends_the_sentence():
    assert not failure_text(RuntimeError("The gripper did not close.")).endswith(".")
    assert not failure_text(NothingPerceived(semantic_annotation=PlannedGraspableFromAbove)).endswith(".")


def test_a_retried_step_s_line_closes_its_reason_before_saying_what_the_next_attempt_does():
    line = StepAttempt(
        step="step_2",
        number=1,
        attempts=3,
        outcome=AttemptOutcome.RETRYING,
        reason=NOT_SEEN,
        next_attempt="detects its objects again",
    ).line()
    assert line == (
        f"step_2: attempt 1/3 failed, retrying: {NOT_SEEN}. "
        "Next attempt detects its objects again."
    )
