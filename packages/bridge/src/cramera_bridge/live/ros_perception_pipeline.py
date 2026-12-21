"""
Following RoboKudo's behaviour tree over ROS.

Imported only where ROS and the messages of behaviour trees are installed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from py_trees_ros_interfaces.msg import Behaviour, BehaviourTree
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from typing_extensions import List, Optional
from unique_identifier_msgs.msg import UUID

from cramera_bridge.live.plan import PlanNodeStatus
from cramera_protocol.live_messages import (
    PerceptionPipeline,
    PipelineNode,
    PipelineNodeKind,
)

STATUSES = {
    Behaviour.INVALID: PlanNodeStatus.CREATED,
    Behaviour.RUNNING: PlanNodeStatus.RUNNING,
    Behaviour.SUCCESS: PlanNodeStatus.SUCCEEDED,
    Behaviour.FAILURE: PlanNodeStatus.FAILED,
}
"""
The status each status of a behaviour stands for.
"""

SNAPSHOT_QUEUE = 10
"""
How many snapshots wait while the node is busy with an image; RoboKudo resets its tree
within a millisecond of a failure.
"""

FINISHED = (PlanNodeStatus.SUCCEEDED, PlanNodeStatus.FAILED)
"""
The statuses a behaviour ends a run with.
"""

KINDS = {
    Behaviour.SEQUENCE: PipelineNodeKind.SEQUENCE,
    Behaviour.SELECTOR: PipelineNodeKind.SELECTOR,
    Behaviour.PARALLEL: PipelineNodeKind.PARALLEL,
    Behaviour.DECORATOR: PipelineNodeKind.DECORATOR,
}
"""
The kind each type of behaviour that runs children is; every other type is a
:attr:`~PipelineNodeKind.BEHAVIOUR`.
"""


@dataclass
class RoboKudoPipeline:
    """
    Keeps RoboKudo's behaviour tree as its snapshots leave it.
    """

    node: Node
    """
    The node the snapshots are received on, served by its owner.
    """

    snapshot_topic: str = "/robokudo/snapshots"
    """
    The topic RoboKudo publishes its tree on whenever a tick changed it.
    """

    nodes: List[PipelineNode] = field(default_factory=list, init=False)
    """
    The tree's nodes after the newest snapshot, empty before one arrived.
    """

    def __post_init__(self) -> None:
        self.node.create_subscription(
            BehaviourTree,
            self.snapshot_topic,
            self.observe,
            QoSProfile(
                depth=SNAPSHOT_QUEUE, durability=DurabilityPolicy.TRANSIENT_LOCAL
            ),
        )

    def observe(self, snapshot: BehaviourTree) -> None:
        """
        Take over a snapshot.

        :param snapshot: The tree as a tick left it.
        """
        before = {node.identifier: node for node in self.nodes}
        self.nodes = [
            self.node_of(behaviour, before.get(self.identifier(behaviour.own_id)))
            for behaviour in snapshot.behaviours
        ]

    def node_of(
        self, behaviour: Behaviour, before: Optional[PipelineNode]
    ) -> PipelineNode:
        """
        RoboKudo resets its tree right after a query, so a node that finished keeps its
        status and message until it runs again.

        :param behaviour: A behaviour of the newest snapshot.
        :param before: Its node after the snapshot before, or None for a new one.
        :return: Its node.
        """
        node = PipelineNode(
            identifier=self.identifier(behaviour.own_id),
            parent=self.identifier(behaviour.parent_id),
            name=behaviour.name,
            kind=KINDS.get(behaviour.type, PipelineNodeKind.BEHAVIOUR),
            policy=behaviour.additional_detail,
            status=STATUSES[behaviour.status],
            ticked=behaviour.is_active,
            ticks=int(behaviour.is_active),
            message=behaviour.message,
        )
        if before is None:
            return node
        if node.status == before.status == PlanNodeStatus.RUNNING:
            node.ticks = 0
        node.ticks += before.ticks
        if node.status == PlanNodeStatus.CREATED and before.status in FINISHED:
            node.status, node.message = before.status, before.message
        return node

    def current(self) -> PerceptionPipeline:
        """
        :return: The pipeline after its last tick, empty while none runs.
        """
        if not self.node.count_publishers(self.snapshot_topic):
            return PerceptionPipeline()
        return PerceptionPipeline(nodes=self.nodes)

    @staticmethod
    def identifier(identity: UUID) -> Optional[str]:
        """
        :param identity: The identity of a behaviour.
        :return: It as text, or None for the zeros that stand for no behaviour.
        """
        return bytes(identity.uuid).hex() if any(identity.uuid) else None
