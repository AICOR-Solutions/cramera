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
from cramera_bridge.questions.workspace_classes import WorkspaceClassIndex
from cramera_bridge.visualization import LiveVisualization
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


def tree(status: int, message: str = "", is_active: bool = True) -> BehaviourTree:
    """
    :return: A tree of one annotator, as a tick left it.
    """
    return BehaviourTree(
        behaviours=[
            Behaviour(
                name="PlaneAnnotator",
                own_id=identity(1),
                status=status,
                message=message,
                is_active=is_active,
            )
        ]
    )


def test_a_message_that_changes_alone_is_shown(pipeline):
    pipeline.observe(tree(Behaviour.RUNNING, "Waiting for incoming sensor data ..."))
    pipeline.observe(tree(Behaviour.RUNNING, "Waiting for a valid acquisition ..."))
    (node,) = pipeline.nodes
    assert node.message == "Waiting for a valid acquisition ..."


@pytest.mark.parametrize(
    "finished, shown",
    [
        (Behaviour.FAILURE, PlanNodeStatus.FAILED),
        (Behaviour.SUCCESS, PlanNodeStatus.SUCCEEDED),
    ],
)
def test_a_node_keeps_how_it_finished_until_it_runs_again(pipeline, finished, shown):
    pipeline.observe(tree(finished, "No plane found"))
    pipeline.observe(tree(Behaviour.INVALID, is_active=False))
    (node,) = pipeline.nodes
    assert (node.status, node.message, node.ticked) == (shown, "No plane found", False)
    pipeline.observe(tree(Behaviour.RUNNING))
    (node,) = pipeline.nodes
    assert (node.status, node.message) == (PlanNodeStatus.RUNNING, "")
    pipeline.observe(tree(Behaviour.INVALID, is_active=False))
    (node,) = pipeline.nodes
    assert node.status == PlanNodeStatus.CREATED


def test_a_failure_reset_while_the_node_is_busy_is_not_missed(snapshots, pipeline):
    busy, released = threading.Event(), threading.Event()

    def keep_busy() -> None:
        timer.cancel()
        busy.set()
        released.wait(DELIVERY_TIMEOUT_SECONDS)

    snapshots.publish(tree(Behaviour.RUNNING))
    wait_until(lambda: pipeline.nodes)
    timer = pipeline.node.create_timer(POLL_SECONDS, keep_busy)
    assert busy.wait(DELIVERY_TIMEOUT_SECONDS)
    snapshots.publish(tree(Behaviour.FAILURE, "No plane found"))
    snapshots.publish(tree(Behaviour.INVALID, is_active=False))
    threading.Event().wait(POLL_SECONDS)
    released.set()
    wait_until(lambda: not pipeline.nodes[0].ticked)
    assert pipeline.nodes[0].status == PlanNodeStatus.FAILED


def test_a_node_counts_the_ticks_that_reached_it(pipeline):
    pipeline.observe(tree(Behaviour.SUCCESS))
    pipeline.observe(tree(Behaviour.INVALID, is_active=False))
    pipeline.observe(tree(Behaviour.SUCCESS))
    (node,) = pipeline.nodes
    assert node.ticks == 2


def test_a_node_that_goes_on_running_leaves_the_pipeline_as_it_was(pipeline):
    # An idle RoboKudo publishes its waiting tree again every two seconds.
    pipeline.observe(tree(Behaviour.RUNNING))
    before = pipeline.nodes
    pipeline.observe(tree(Behaviour.RUNNING))
    assert pipeline.nodes == before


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


def test_a_started_visualization_follows_robokudo(kitchen, locations, monkeypatch):
    monkeypatch.setenv("ROS_DOMAIN_ID", str(100 + os.getpid() % 100))
    started = LiveVisualization(
        world=kitchen.world,
        port=0,
        locations=locations,
        read_ros_markers=False,
        class_index=WorkspaceClassIndex(),
    ).start()
    context = Context()
    rclpy.init(context=context)
    robokudo = rclpy.create_node("cramera_test_robokudo", context=context)
    robokudo.create_publisher(
        BehaviourTree,
        "/robokudo/snapshots",
        QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL),
    ).publish(tree(Behaviour.RUNNING))
    assert Capability.PERCEPTION_PIPELINE in started.publisher.capabilities()
    wait_until(lambda: started.publisher.current_perception_pipeline().nodes)
    robokudo.destroy_node()
    context.try_shutdown()
    started.stop()
