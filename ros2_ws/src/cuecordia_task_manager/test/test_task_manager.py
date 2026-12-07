"""Dialogue and driving, against a stand-in for Nav2's navigate_to_pose server."""
import math
import threading
import time

import pytest
import rclpy
from rclpy.action import ActionServer, CancelResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.parameter import Parameter

from cuecordia_ai.world import load_locations
from cuecordia_interfaces.msg import GestureObservation, IntentEstimate, SpeechObservation
from cuecordia_task_manager.task_manager import TaskManager
from geometry_msgs.msg import Point, PoseStamped
from nav2_msgs.action import NavigateToPose
from std_msgs.msg import String
from std_srvs.srv import Trigger

LOCS = load_locations()


class FakeNav2(Node):
    """Accepts every goal and "drives" until cancelled or told it has arrived."""

    def __init__(self):
        super().__init__('fake_nav2')
        self.goals, self.cancelled, self.arrive = [], 0, False
        ActionServer(self, NavigateToPose, 'navigate_to_pose', execute_callback=self._drive,
                     cancel_callback=lambda _: CancelResponse.ACCEPT, callback_group=ReentrantCallbackGroup())

    def _drive(self, handle):
        self.goals.append(handle.request.pose.pose)
        while rclpy.ok():
            if handle.is_cancel_requested:
                self.cancelled += 1
                handle.canceled()
                break
            if self.arrive:
                self.arrive = False
                handle.succeed()
                break
            time.sleep(0.01)
        return NavigateToPose.Result()


class Harness:
    def __init__(self, **params):
        self.nav = FakeNav2()
        self.manager = TaskManager(parameter_overrides=[Parameter(k, value=v) for k, v in params.items()])
        self.node = Node('tester')
        self.said, self.status, self.heard = [], [], []
        self.node.create_subscription(String, '/cuecordia/robot_say', lambda m: self.said.append(m.data), 10)
        self.node.create_subscription(String, '/cuecordia/task_status', lambda m: self.status.append(m.data), 10)
        self.node.create_subscription(SpeechObservation, '/cuecordia/speech', self.heard.append, 10)
        self.intent = self.node.create_publisher(IntentEstimate, '/cuecordia/intent', 10)
        self.answer = self.node.create_publisher(String, '/cuecordia/answer', 10)
        self.human = self.node.create_publisher(PoseStamped, '/cuecordia/human_pose', 10)
        self.cancel = self.node.create_client(Trigger, '/cuecordia/cancel')
        self.speech = self.node.create_publisher(SpeechObservation, '/cuecordia/speech', 10)
        self.gesture = self.node.create_publisher(GestureObservation, '/cuecordia/gesture', 10)
        self.ex = MultiThreadedExecutor(num_threads=4)
        for n in (self.nav, self.manager, self.node):
            self.ex.add_node(n)
        self.thread = threading.Thread(target=self.ex.spin, daemon=True)
        self.thread.start()
        self.until(lambda: self.intent.get_subscription_count() and self.answer.get_subscription_count()
                   and self.manager.nav.server_is_ready() and self.human.get_subscription_count()
                   and self.speech.get_subscription_count() > 1 and self.gesture.get_subscription_count())

    def until(self, condition, seconds=5.0):
        end = time.time() + seconds
        while not condition():
            assert time.time() < end, f'timed out; said={self.said} status={self.status}'
            time.sleep(0.01)

    def close(self):
        self.nav.arrive = True
        time.sleep(0.05)
        self.ex.shutdown()
        self.thread.join(timeout=2)
        for n in (self.nav, self.manager, self.node):
            n.destroy_node()


@pytest.fixture(scope='module', autouse=True)
def ros():
    rclpy.init()
    yield
    rclpy.shutdown()


@pytest.fixture
def h():
    harness = Harness()
    yield harness
    harness.close()


def go_to(key):
    return IntentEstimate(decision='EXECUTE', action='go_to', target=key, has_goal=True,
                          goal=Point(x=LOCS[key].pose[0], y=LOCS[key].pose[1]))


def ask(question='Do you want me to go to the west table?', options=('west table', 'no')):
    return IntentEstimate(decision='CLARIFY', action='go_to', target='table_left', question=question,
                          options=list(options))


def test_a_clear_command_is_driven_once(h):
    h.intent.publish(go_to('kitchen'))
    h.until(lambda: h.nav.goals)
    h.intent.publish(go_to('kitchen'))                      # a replayed duplicate must not restart the drive
    time.sleep(0.3)
    assert len(h.nav.goals) == 1 and h.nav.cancelled == 0
    pose = h.nav.goals[0]
    assert (pose.position.x, pose.position.y) == pytest.approx(LOCS['kitchen'].pose[:2])
    assert 2 * math.atan2(pose.orientation.z, pose.orientation.w) == pytest.approx(LOCS['kitchen'].pose[2])
    h.nav.arrive = True
    h.until(lambda: 'arrived' in h.status)


@pytest.mark.parametrize('how', ['intent', 'answer', 'service'])
def test_stop_cancels_the_drive(h, how):
    h.intent.publish(go_to('kitchen'))
    h.until(lambda: h.nav.goals)
    if how == 'intent':
        h.intent.publish(IntentEstimate(decision='EXECUTE', action='stop'))
    elif how == 'answer':
        h.answer.publish(String(data='stop!'))
    else:
        h.cancel.call_async(Trigger.Request())
    h.until(lambda: h.nav.cancelled == 1)


def test_stop_right_behind_a_goal_still_cancels_it(h):
    """The stop arrives before Nav2 has accepted the goal."""
    h.intent.publish(go_to('kitchen'))
    h.intent.publish(IntentEstimate(decision='EXECUTE', action='stop'))
    h.until(lambda: h.nav.cancelled == 1 or (h.status and h.status[-1] == 'stopped' and not h.nav.goals))
    time.sleep(0.3)
    assert h.nav.cancelled == len(h.nav.goals)


def test_asking_stops_the_drive_but_not_understanding_does_not(h):
    h.intent.publish(go_to('kitchen'))
    h.until(lambda: h.nav.goals)
    h.intent.publish(IntentEstimate(decision='REJECT', action='unknown', explanation='Could not understand.'))
    h.until(lambda: any('understand' in s for s in h.said))
    time.sleep(0.2)
    assert h.nav.cancelled == 0
    h.intent.publish(ask())
    h.until(lambda: h.nav.cancelled == 1 and 'Do you want me to go to the west table?' in h.said)   # separate messages


def test_the_answer_goes_back_through_fusion(h):
    h.human.publish(PoseStamped())
    h.intent.publish(ask())
    h.until(lambda: h.said)
    h.answer.publish(String(data='yes'))
    h.until(lambda: h.heard)
    assert (h.heard[0].action, h.heard[0].target, h.heard[0].confidence) == ('go_to', 'table_left', 1.0)
    assert not h.nav.goals                                   # only an intent may start a drive
    h.answer.publish(String(data='yes'))                     # the question is used up
    h.until(lambda: any("haven't asked" in s for s in h.said))
    assert len(h.heard) == 1


def test_declining_and_gibberish(h):
    h.human.publish(PoseStamped())
    h.intent.publish(ask())
    h.until(lambda: h.said)
    h.answer.publish(String(data='purple monkey'))
    h.until(lambda: len(h.said) == 2)
    assert 'west table' in h.said[1]                          # asks again
    h.answer.publish(String(data='no'))
    h.until(lambda: len(h.said) == 3)
    h.answer.publish(String(data='yes'))
    h.until(lambda: len(h.said) == 4)
    assert not h.heard


def test_an_old_question_expires():
    h = Harness(question_timeout_s=0.2)
    try:
        h.human.publish(PoseStamped())
        h.intent.publish(ask())
        h.until(lambda: h.said)
        time.sleep(0.4)
        h.answer.publish(String(data='yes'))
        h.until(lambda: any('expired' in s for s in h.said))
        assert not h.heard
    finally:
        h.close()


@pytest.mark.parametrize('how', ['speech', 'gesture'])
def test_a_seen_or_heard_stop_needs_neither_fusion_nor_the_robot_pose(h, how):
    """Stop goes straight from the sensor topics to the task manager, without TF or the synchroniser."""
    h.intent.publish(go_to('kitchen'))
    h.until(lambda: h.nav.goals)
    if how == 'speech':
        h.speech.publish(SpeechObservation(available=True, transcript='stop', action='stop', confidence=0.9))
    else:
        h.gesture.publish(GestureObservation(available=True, gesture='stop', confidence=0.9))
    h.until(lambda: h.nav.cancelled == 1 and 'Stopping.' in h.said)                                 # separate messages


def test_an_unsure_stop_is_left_to_fusion(h):
    h.intent.publish(go_to('kitchen'))
    h.until(lambda: h.nav.goals)
    h.speech.publish(SpeechObservation(available=True, transcript='stop', action='stop', confidence=0.1))
    time.sleep(0.3)
    assert h.nav.cancelled == 0


def test_an_instruction_from_before_the_stop_is_ignored(h):
    before = h.manager.get_clock().now().to_msg()
    h.cancel.call_async(Trigger.Request())
    h.until(lambda: 'stopped' in h.status)
    late = go_to('kitchen')
    late.header.stamp = before
    h.intent.publish(late)
    time.sleep(0.3)
    assert not h.nav.goals
    h.intent.publish(go_to('kitchen'))                        # an unstamped instruction is not older
    h.until(lambda: h.nav.goals)


def test_a_failed_goal_request_is_reported_and_forgotten(h):
    from rclpy.task import Future
    h.manager.goal_key = ('go_to', 'kitchen', 1.5, 2.5)
    failed = Future()
    failed.set_exception(RuntimeError('navigate_to_pose went away'))
    h.manager.on_goal_response(failed, h.manager.generation)
    assert h.manager.goal_key is None
    h.until(lambda: 'I cannot drive there.' in h.said and 'failed' in h.status)
