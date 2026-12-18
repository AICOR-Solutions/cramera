"""
Runs a project stored in a database of its own, as the scene picker offers them: the
plugin's names, routes and the replays it reports.

Which runs the configured databases hold, the bundle each is replayed into and how far a
replay is are part of the contract with CRAM and live in :mod:`cramtract.stored_runs`;
they are re-exported here so existing imports keep working.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from typing_extensions import List

from cramtract.document import JsonDocument, document_field
from cramtract.stored_runs import (
    StoredRunReplayState,
    StoredRunChoiceKey,
    StoredRunChoice,
    StoredRunDatabaseKey,
    StoredRunDatabaseListing,
    StoredRunListingKey,
    StoredRunListing,
    StoredRunReplayRequestKey,
    StoredRunReplayRequest,
    StoredRunReplayStatusKey,
    StoredRunReplayStatus,
)

# %% names


class StoredRunsName(StrEnum):
    """
    The names of the stored runs plugin.
    """

    PLUGIN = "stored-runs"
    """
    The plugin's name and route segment.
    """


class StoredRunsVariable(StrEnum):
    """
    The environment variables the stored runs plugin reads.
    """

    DATABASES = "CRAMERA_STORED_RUNS"
    """
    The URIs of the databases whose runs the scene picker offers, separated by
    whitespace, which a URI never holds; without it the picker offers none.
    """

    SOURCE = "CRAMERA_STORED_RUN_SOURCE"
    """
    The name of the source that reads the databases, needed where several are installed.
    """


class StoredRunsRoute(StrEnum):
    """
    The plugin's routes, below its prefix.
    """

    RUNS = "runs"
    """
    The runs of every configured database, a :class:`StoredRunListing`.
    """

    REPLAYS = "replays"
    """
    The replays asked for since the viewer started, a :class:`StoredRunReplays`.
    """

    REPLAY = "replay"
    """
    Replays a run into a bundle, given a :class:`StoredRunReplayRequest`; answers the
    run's :class:`StoredRunReplayStatus` at once and replays in the background.
    """


# %% replays


class StoredRunReplaysKey(StrEnum):
    """
    The keys of the replays asked for.
    """

    REPLAYS = "replays"
    """
    The replays, in the order they were asked for.
    """


@dataclass(kw_only=True)
class StoredRunReplays(JsonDocument):
    """
    The replays asked for since the viewer started, the latest of each run.
    """

    replays: List[StoredRunReplayStatus] = document_field(
        StoredRunReplaysKey.REPLAYS, default_factory=list
    )
    """
    The replays, in the order they were first asked for.
    """
