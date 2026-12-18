"""
Robot task demos the laboratory runs on request, such as the PR2 vessel transfer: the
laboratory plugin's routes, and whether a demo runs and how it ended.

Which demos there are, how the transfer command is called and the recording each saves
are part of the contract with CRAM and live in :mod:`cramtract.laboratory.runs`; they
are re-exported here so existing imports keep working.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from typing_extensions import Optional

from cramtract.document import JsonDocument, document_field
from cramtract.laboratory.runs import (
    TransferOption,
    TaskRecording,
    LaboratoryDemo,
)

# %% runs


class LaboratoryTask(StrEnum):
    """
    The bridge commands implementing the laboratory's native tasks.
    """

    COMMAND = "cramera_bridge.laboratory.command"
    """
    Runs one of the laboratory's robot demos, given the laboratory bundle's path.
    """


class DemoRoute(StrEnum):
    """
    The routes every robot demo answers, below the demo's name.
    """

    STATE = "state"
    """
    Whether the demo runs, and the recording it saved.
    """

    START = "start"
    """
    Runs the demo.
    """

    STOP = "stop"
    """
    Ends the running demo.
    """

    LIVE = "live/"
    """
    The viewer's local proxy for the running demo's live read routes.
    """


class TaskRunState(StrEnum):
    """
    How far a requested task demo is.
    """

    UNAVAILABLE = "unavailable"
    """
    The CRAM workspace is missing, so the demo cannot run here.
    """

    IDLE = "idle"
    """
    The demo has not run since the viewer started, and no recording exists.
    """

    RUNNING = "running"
    """
    The demo runs.
    """

    RECORDED = "recorded"
    """
    The demo's recording exists.
    """

    FAILED = "failed"
    """
    The demo ended without saving a recording, other than on request.
    """

    ENDED = "ended"
    """
    The demo was ended on request before it saved a recording.
    """


class TaskRunKey(StrEnum):
    """
    The keys of a task demo's state.
    """

    STATE = "state"
    """
    How far the demo is.
    """

    SCENE = "scene"
    """
    The recording's bundle.
    """

    ERROR = "error"
    """
    How the failed demo ended and the end of its output.
    """

    LIVE_URL = "liveUrl"
    """
    The live publisher's base URL while the local demo is running.
    """

    CAN_RUN = "canRun"
    """
    Whether the local environment can start another native run.
    """


@dataclass(kw_only=True)
class TaskRun(JsonDocument):
    """
    The state of a task demo the laboratory runs on request.
    """

    state: TaskRunState = document_field(TaskRunKey.STATE)
    """
    How far the demo is.
    """

    scene: str = document_field(TaskRunKey.SCENE)
    """
    The bundle the demo saves its recording as.
    """

    error: Optional[str] = document_field(TaskRunKey.ERROR, default=None)
    """
    How the demo's process ended, followed by the end of its output, when it failed;
    None otherwise.
    """

    live_url: Optional[str] = document_field(TaskRunKey.LIVE_URL, default=None)
    """
    The live publisher's base URL, only while this demo runs and publishes.
    """

    can_run: Optional[bool] = document_field(TaskRunKey.CAN_RUN, default=None)
    """
    Whether the current local environment can execute the native demo.
    """
