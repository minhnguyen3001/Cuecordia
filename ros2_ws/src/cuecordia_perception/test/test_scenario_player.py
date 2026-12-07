"""The ROS wrapper publishes exactly what cuecordia_ai computes."""
import math
import time

import pytest
import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.parameter import Parameter

from cuecordia_ai import speech
from cuecordia_ai.scenario import load_scenarios, observe
from cuecordia_ai.world import load_config, load_locations
from cuecordia_interfaces.msg import GestureObservation, HeadPoseObservation, SpeechObservation
from geometry_msgs.msg import PoseStamped
from std_msgs.msg import Header

from cuecordia_perception.conversions import gesture_msg, head_msg, pose_msg, speech_msg, speech_obs
from cuecordia_perception.scenario_player import ScenarioPlayer


@pytest.fixture(scope='module')
def ros():
    rclpy.init()
    yield
    rclpy.shutdown()


@pytest.mark.parametrize('sc', load_scenarios(), ids=lambda s: s['id'])
def test_conversions_preserve_fields(sc):
    sp, ge, hp, human, _ = observe(sc, load_locations(), load_config())
    h = Header(frame_id='map')
    for obs, msg in ((sp, speech_msg(sp, h)), (ge, gesture_msg(ge, h)), (hp, head_msg(hp, h))):
        for key, value in obs.to_dict().items():
            got = getattr(msg, key)
            if isinstance(value, float) or value is None:   # float32 on the wire; None = NaN
                assert (value is None and math.isnan(got)) or got == pytest.approx(value, abs=1e-6), key
            else:
                assert got == value, key
    p = pose_msg(human, h).pose
    assert (p.position.x, p.position.y) == (human.x, human.y)
    assert 2 * math.atan2(p.orientation.z, p.orientation.w) == pytest.approx(human.heading)


def test_player_publishes_conflict_scenario(ros):
    player = ScenarioPlayer(parameter_overrides=[
        Parameter('scenario', value='speech_gesture_conflict'), Parameter('rate_hz', value=20.0)])
    listener = Node('listener')
    got = {}
    for topic, kind in (('/cuecordia/speech', SpeechObservation), ('/cuecordia/gesture', GestureObservation),
                        ('/cuecordia/head_pose', HeadPoseObservation), ('/cuecordia/human_pose', PoseStamped)):
        listener.create_subscription(kind, topic, lambda m, t=topic: got.setdefault(t, m), 10)
    ex = SingleThreadedExecutor()
    ex.add_node(player)
    ex.add_node(listener)
    for _ in range(200):
        ex.spin_once(timeout_sec=0.05)
        if len(got) == 4:
            break
    ex.shutdown()
    player.destroy_node()
    listener.destroy_node()
    assert len(got) == 4, sorted(got)
    assert got['/cuecordia/speech'].target == 'table_right'
    assert got['/cuecordia/gesture'].gesture == 'point_right'   # human faces the robot, so west is to their right
    assert got['/cuecordia/speech'].header.stamp == got['/cuecordia/gesture'].header.stamp


def test_unknown_scenario_is_rejected(ros):
    with pytest.raises(ValueError, match='unknown scenario'):
        ScenarioPlayer(parameter_overrides=[Parameter('scenario', value='nope')])


def test_player_can_publish_once(ros):
    player = ScenarioPlayer(parameter_overrides=[
        Parameter('scenario', value='speech_gesture_conflict'), Parameter('rate_hz', value=20.0),
        Parameter('repeat', value=False)])
    listener = Node('listener_once')
    got = []
    listener.create_subscription(SpeechObservation, '/cuecordia/speech', got.append, 10)
    ex = SingleThreadedExecutor()
    ex.add_node(player)
    ex.add_node(listener)
    end = time.time() + 1.5                    # 30 ticks at 20 Hz
    while time.time() < end:
        ex.spin_once(timeout_sec=0.05)
    ex.shutdown()
    player.destroy_node()
    listener.destroy_node()
    assert len(got) == 1


def test_a_mention_survives_the_trip_through_a_message():
    for text, mention in (('we ate in the kitchen yesterday', True), ('go to the kitchen', False)):
        said = speech.parse(text, load_locations(), load_config())
        assert speech_obs(speech_msg(said, Header())).mention is mention
