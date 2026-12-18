"""
The runs of the configured databases and their replays, as documents.
"""

from __future__ import annotations

from cramera_protocol.browser import BrowserModule
from cramera_protocol.stored_runs import (
    StoredRunReplayRequest,
    StoredRunReplays,
    StoredRunReplayState,
    StoredRunReplayStatus,
)

DATABASE = "postgresql://cram:***@db.example/runs"
"""
A database's URI as the listing shows it.
"""


def test_a_replay_names_its_run_and_how_far_it_is():
    status = StoredRunReplayStatus(
        database=DATABASE,
        run="12",
        scene="open_the_oven-12",
        state=StoredRunReplayState.RECORDING,
        done=40,
        total=900,
    )
    replays = StoredRunReplays(replays=[status])
    assert StoredRunReplays.from_json(replays.to_json()) == replays
    assert "problem" not in status.to_json()
    assert status.request() == StoredRunReplayRequest(database=DATABASE, run="12")


def test_the_browser_reads_the_names_of_stored_runs():
    source = BrowserModule().source()
    for name in (
        "StoredRunsName",
        "StoredRunsRoute",
        "StoredRunReplayState",
        "StoredRunChoiceKey",
        "StoredRunReplayStatusKey",
    ):
        assert f"export const {name} = " in source
