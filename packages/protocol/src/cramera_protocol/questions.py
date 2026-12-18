"""
Questions about a scene: the routes and parameters the questions plugin answers them on.

The documents themselves (queries, plain-language questions, ready-made questions, the
names a query may use and the knowledge graph) are part of the contract with CRAM and
live in :mod:`cramtract.questions`; they are re-exported here so existing imports keep
working.
"""

from __future__ import annotations

from enum import StrEnum

from cramtract.questions import (
    QueryScope,
    QueryRequestKey,
    QueryRequest,
    QuestionRequestKey,
    QuestionRequest,
    VerbalizationKey,
    Verbalization,
    ReplayWindowKey,
    ReplayWindow,
    AnswerKind,
    AnswerColumn,
    QueryAnswerKey,
    QueryTranslationKey,
    QueryTranslation,
    QueryAnswer,
    PresetKey,
    PresetDescription,
    ScopeDescriptionKey,
    ScopeDescription,
    PresetCatalogKey,
    PresetCatalog,
    QuestionMatchKey,
    QuestionMatch,
    VocabularyKind,
    VocabularyEntryKey,
    VocabularyEntry,
    VocabularyKey,
    Vocabulary,
    Members,
    GraphViewName,
    GraphLayout,
    GraphEdgeKind,
    GraphNodeKey,
    GraphNode,
    GraphEdgeKey,
    GraphEdge,
    GraphDetailKey,
    GraphDetail,
    LegendEntryKey,
    LegendEntry,
    GraphViewKey,
    GraphView,
    RecordedAnswerKey,
    RecordedAnswer,
    RecordedAnswersKey,
    RecordedAnswers,
)

# %% routes


class QuestionsRoute(StrEnum):
    """
    The routes of the questions plugin, below its plugin prefix.
    """

    PRESETS = "presets"
    """
    The ready-made questions about a scene.
    """

    VOCABULARY = "vocabulary"
    """
    The names a query about a scene may use.
    """

    MEMBERS = "members"
    """
    The attributes of one name.
    """

    QUERY = "query"
    """
    Answers a query in the entity query language.
    """

    QUESTION = "question"
    """
    Answers a question in plain language.
    """

    GRAPH = "graph"
    """
    One view of the scene's knowledge graph.
    """


class QuestionsParameter(StrEnum):
    """
    The query parameters of the question routes.
    """

    SCENE = "scene"
    """
    The bundle the question is about.
    """

    SCOPE = "scope"
    """
    The body of knowledge, a :class:`QueryScope` value.
    """

    NAME = "name"
    """
    The name whose members are asked for.
    """

    VIEW = "view"
    """
    The graph view, a :class:`GraphViewName` value.
    """
