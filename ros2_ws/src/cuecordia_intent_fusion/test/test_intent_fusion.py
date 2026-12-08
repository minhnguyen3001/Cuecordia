"""The node turns the replayed observations into the same intent cuecordia_ai computes."""
import math

import pytest
import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.duration import Duration
from rclpy.parameter import Parameter
from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster

from cuecordia_ai.fusion import fuse
from cuecordia_ai.scenario import load_scenarios, observe
from cuecordia_ai.world import load_config, load_locations
from cuecordia_intent_fusion.intent_fusion import IntentFusion
from cuecordia_interfaces.msg import IntentEstimate
from cuecordia_perception.scenario_player import ScenarioPlayer
from geometry_msgs.msg import TransformStamped


@pytest.fixture(scope='module')
def ros():
    rclpy.init()
    yield
    rclpy.shutdown()


def _transform(node, pose, age=None):
    """A fixed transform, or with `age` a live one whose stamp always lags that many seconds."""
    t = TransformStamped()
    t.header.frame_id, t.child_frame_id = 'map', 'base_footprint'
    t.transform.translation.x, t.transform.translation.y = pose.x, pose.y
    t.transform.rotation.z, t.transform.rotation.w = math.sin(pose.heading / 2), math.cos(pose.heading / 2)
    if age is None:
        broadcaster = StaticTransformBroadcaster(node)
        broadcaster.sendTransform(t)
        return broadcaster
    broadcaster = TransformBroadcaster(node)

    def send():
        t.header.stamp = (node.get_clock().now() - Duration(seconds=age)).to_msg()
        broadcaster.sendTransform(t)
    node.create_timer(0.02, send)
    return broadcaster


def _intent(scenario_id, with_transform=True, spins=300, age=None):
    sc = next(s for s in load_scenarios() if s['id'] == scenario_id)
    sp, ge, hp, human, robot = observe(sc, load_locations(), load_config())
    fusion_node, player = IntentFusion(), ScenarioPlayer(parameter_overrides=[
        Parameter('scenario', value=scenario_id), Parameter('rate_hz', value=10.0)])
    listener, got = Node('intent_listener'), []
    listener.create_subscription(IntentEstimate, '/cuecordia/intent', got.append, 10)
    keep = _transform(listener, robot, age) if with_transform else None
    ex = SingleThreadedExecutor()
    for n in (fusion_node, player, listener):
        ex.add_node(n)
    for _ in range(spins):
        ex.spin_once(timeout_sec=0.02)
        if got:
            break
    ex.shutdown()
    for n in (fusion_node, player, listener):
        n.destroy_node()
    del keep
    return (got[0] if got else None), fuse(sp, ge, hp, load_locations(), human, robot, load_config())


@pytest.mark.parametrize('sc', load_scenarios(), ids=lambda s: s['id'])
def test_same_decision_as_the_library(ros, sc):
    msg, expected = _intent(sc['id'])
    assert msg is not None
    assert (msg.decision, msg.action, msg.target) == (expected.decision, expected.action, expected.target)
    assert (list(msg.options), msg.question) == (expected.options, expected.question)
    assert msg.confidence == pytest.approx(expected.confidence, abs=1e-4)
    assert msg.has_goal == (expected.goal is not None)
    if expected.goal:
        assert [msg.goal.x, msg.goal.y] == pytest.approx(expected.goal, abs=1e-3)


def test_without_knowing_where_the_robot_is_it_says_so_and_does_not_act(ros):
    msg, _ = _intent('clear_command', with_transform=False, spins=60)
    assert (msg.decision, msg.has_goal) == ('REJECT', False) and 'where I am' in msg.explanation


def test_a_stop_is_left_to_the_task_manager_when_the_pose_is_unknown(ros):
    msg, _ = _intent('stop_overrides', with_transform=False, spins=60)
    assert msg is None


def test_a_live_robot_pose_is_used(ros):
    msg, expected = _intent('clear_command', age=0.1)
    assert msg is not None and msg.target == expected.target


def test_an_old_robot_pose_is_not_acted_on(ros):
    msg, _ = _intent('clear_command', spins=150, age=5.0)
    assert (msg.decision, msg.has_goal) == ('REJECT', False)
