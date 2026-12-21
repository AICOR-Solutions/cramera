"""
Following a RoboKudo pipeline's behaviour tree over ROS.
"""

from __future__ import annotations

import json
import os
import threading
import time

import pytest
from typing_extensions import Callable, Iterator

rclpy = pytest.importorskip("rclpy")
pytest.importorskip("py_trees_ros_interfaces")

from py_trees_ros_interfaces.msg import Behaviour, BehaviourTree
from rclpy.context import Context
from rclpy.publisher import Publisher
from rclpy.qos import DurabilityPolicy, QoSProfile
from unique_identifier_msgs.msg import UUID

from cramera.http.messages import HttpMethod
from cramera_bridge.live.plan import PlanNodeStatus
from cramera_bridge.live.ros_perception_images import RoboKudoImageListener
from cramera_bridge.live.ros_perception_pipeline import RoboKudoPipeline
from cramera_protocol.live import Capability, LiveRoute
from cramera_protocol.live_messages import PerceptionPipeline, PipelineNodeKind

from .conftest import live_request

SNAPSHOT_TOPIC = f"/cramera_test_robokudo_{os.getpid()}/snapshots"
"""
The topic the tests publish trees on, its own in each process so tests run side by side.
"""

DELIVERY_TIMEOUT_SECONDS = 10.0
"""
How long a test waits for ROS to deliver.
"""

POLL_SECONDS = 0.05
"""
How often a test looks whether something arrived.
"""


@pytest.fixture
def snapshots() -> Iterator[Publisher]:
    """
    :return: What publishes trees as RoboKudo does.
    """
    context = Context()
    rclpy.init(context=context)
    node = rclpy.create_node("cramera_test_robokudo", context=context)
    yield node.create_publisher(
        BehaviourTree,
        SNAPSHOT_TOPIC,
        QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL),
    )
    node.destroy_node()
    context.try_shutdown()


@pytest.fixture
def pipeline() -> Iterator[RoboKudoPipeline]:
    """
    :return: The followed pipeline, on the node of a started image listener.
    """
    listener = RoboKudoImageListener().start()
    yield RoboKudoPipeline(listener.node, snapshot_topic=SNAPSHOT_TOPIC)
    listener.stop()


def wait_until(happened: Callable[[], bool]) -> None:
    """
    :param happened: Whether what a test waits for happened.
    """
    deadline = time.monotonic() + DELIVERY_TIMEOUT_SECONDS
    waiting = threading.Event()
    while not happened() and time.monotonic() < deadline:
        waiting.wait(POLL_SECONDS)
    assert happened()


def identity(number: int) -> UUID:
    """
    :param number: A number.
    :return: The identity of the test tree's behaviour of that number.
    """
    return UUID(uuid=[number] * 16)


# %% the tree


def test_the_pipeline_shows_the_tree_as_the_last_tick_left_it(snapshots, pipeline):
    assert pipeline.current() == PerceptionPipeline()
    tree = BehaviourTree(
        behaviours=[
            Behaviour(
                name="Pipeline",
                own_id=identity(1),
                type=Behaviour.PARALLEL,
                additional_detail="OnAll",
                status=Behaviour.RUNNING,
                is_active=True,
            ),
            Behaviour(
                name="PlaneAnnotator",
                type=Behaviour.BEHAVIOUR,
                own_id=identity(2),
                parent_id=identity(1),
                status=Behaviour.SUCCESS,
                message="Processing took 0.02s",
            ),
        ]
    )
    snapshots.publish(tree)
    wait_until(lambda: pipeline.current().nodes)
    root, plane = pipeline.current().nodes
    assert (root.name, root.parent, root.status, root.ticked) == (
        "Pipeline",
        None,
        PlanNodeStatus.RUNNING,
        True,
    )
    assert (plane.parent, plane.status, plane.ticked, plane.message) == (
        root.identifier,
        PlanNodeStatus.SUCCEEDED,
        False,
        "Processing took 0.02s",
    )
    assert (root.kind, root.policy) == (PipelineNodeKind.PARALLEL, "OnAll")
    assert (plane.kind, plane.policy) == (PipelineNodeKind.BEHAVIOUR, "")
    snapshots.destroy()
    wait_until(lambda: not pipeline.current().nodes)


def test_a_tick_that_changes_only_messages_leaves_the_pipeline_unchanged(pipeline):
    def tree(message: str, status: int) -> BehaviourTree:
        return BehaviourTree(
            behaviours=[
                Behaviour(
                    name="VisManager",
                    own_id=identity(1),
                    status=status,
                    message=message,
                )
            ]
        )

    pipeline.observe(tree("took 0.0000s", Behaviour.RUNNING))
    pipeline.observe(tree("took 0.0001s", Behaviour.RUNNING))
    assert pipeline.latest.behaviours[0].message == "took 0.0000s"
    pipeline.observe(tree("took 0.0002s", Behaviour.SUCCESS))
    assert pipeline.latest.behaviours[0].message == "took 0.0002s"


# %% published


def test_a_publisher_offers_the_pipeline_it_follows_on_its_route(
    answerer, publisher, snapshots, pipeline
):
    assert Capability.PERCEPTION_PIPELINE not in publisher.capabilities()
    assert publisher.current_perception_pipeline() == PerceptionPipeline()
    publisher.perception_pipeline = pipeline.current
    assert Capability.PERCEPTION_PIPELINE in publisher.capabilities()
    behaviour = Behaviour(name="VisManager", status=Behaviour.RUNNING)
    snapshots.publish(BehaviourTree(behaviours=[behaviour]))
    wait_until(lambda: pipeline.current().nodes)
    answer = answerer.answer(
        live_request(HttpMethod.GET, LiveRoute.PERCEPTION_PIPELINE)
    )
    (node,) = json.loads(answer.body)["nodes"]
    assert node["name"] == "VisManager"
