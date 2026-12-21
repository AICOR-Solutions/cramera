"""
Following RoboKudo's behaviour tree over ROS.

Imported only where ROS and the messages of behaviour trees are installed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from py_trees_ros_interfaces.msg import Behaviour, BehaviourTree
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from typing_extensions import List, Optional, Tuple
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
    Keeps the newest snapshot of RoboKudo's behaviour tree.
    """

    node: Node
    """
    The node the snapshots are received on, served by its owner.
    """

    snapshot_topic: str = "/robokudo/snapshots"
    """
    The topic RoboKudo publishes its tree on whenever a tick changed it.
    """

    latest: BehaviourTree = field(default_factory=BehaviourTree, init=False)
    """
    The newest snapshot, empty before one arrived.
    """

    def __post_init__(self) -> None:
        self.node.create_subscription(
            BehaviourTree,
            self.snapshot_topic,
            self.observe,
            QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL),
        )

    def observe(self, snapshot: BehaviourTree) -> None:
        """
        Keep a snapshot unless only messages differ, such as the time a node took, so an
        idle pipeline stays unchanged and is read rarely.

        :param snapshot: The tree as a tick left it.
        """
        if self.progress(snapshot) != self.progress(self.latest):
            self.latest = snapshot

    @staticmethod
    def progress(snapshot: BehaviourTree) -> List[Tuple[str, int, bool]]:
        """
        :param snapshot: A tree.
        :return: The name and status of every behaviour, and whether it was ticked.
        """
        return [
            (behaviour.name, behaviour.status, behaviour.is_active)
            for behaviour in snapshot.behaviours
        ]

    def current(self) -> PerceptionPipeline:
        """
        :return: The pipeline as its last tick left it, empty while none runs.
        """
        if not self.node.count_publishers(self.snapshot_topic):
            return PerceptionPipeline()
        return PerceptionPipeline(
            nodes=[
                PipelineNode(
                    identifier=self.identifier(behaviour.own_id),
                    parent=self.identifier(behaviour.parent_id),
                    name=behaviour.name,
                    kind=KINDS.get(behaviour.type, PipelineNodeKind.BEHAVIOUR),
                    policy=behaviour.additional_detail,
                    status=STATUSES[behaviour.status],
                    ticked=behaviour.is_active,
                    message=behaviour.message,
                )
                for behaviour in self.latest.behaviours
            ]
        )

    @staticmethod
    def identifier(identity: UUID) -> Optional[str]:
        """
        :param identity: The identity of a behaviour.
        :return: It as text, or None for the zeros that stand for no behaviour.
        """
        return bytes(identity.uuid).hex() if any(identity.uuid) else None
