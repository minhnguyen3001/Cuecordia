"""Replay cuecordia_ai research scenarios as ROS observations.

Each tick publishes one scenario: /cuecordia/speech, /cuecordia/gesture, /cuecordia/head_pose and /cuecordia/human_pose
(map frame), all with the same stamp, plus /cuecordia/scenario (the scenario id). With scenario:=all it cycles
through every scenario in cuecordia_ai/scenarios.yaml. With repeat:=false it publishes once and stops.

  ros2 run cuecordia_perception scenario_player --ros-args -p scenario:=speech_gesture_conflict -p rate_hz:=1.0
"""
import rclpy
from rclpy.node import Node
from std_msgs.msg import Header, String

from cuecordia_ai.scenario import load_scenarios, observe
from cuecordia_ai.world import load_config, load_locations
from cuecordia_interfaces.msg import GestureObservation, HeadPoseObservation, SpeechObservation
from geometry_msgs.msg import PoseStamped

from cuecordia_perception.conversions import gesture_msg, head_msg, pose_msg, speech_msg


class ScenarioPlayer(Node):
    def __init__(self, **node_kwargs):
        super().__init__('scenario_player', **node_kwargs)
        which = self.declare_parameter('scenario', 'all').value
        rate = self.declare_parameter('rate_hz', 1.0).value
        self.repeat = self.declare_parameter('repeat', True).value
        scenarios = load_scenarios()
        self.scenarios = scenarios if which == 'all' else [s for s in scenarios if s['id'] == which]
        if not self.scenarios:
            raise ValueError(f"unknown scenario '{which}'; ids: {', '.join(s['id'] for s in scenarios)}")
        self.locs, self.cfg = load_locations(), load_config()
        self.pubs = {
            'speech': self.create_publisher(SpeechObservation, '/cuecordia/speech', 10),
            'gesture': self.create_publisher(GestureObservation, '/cuecordia/gesture', 10),
            'head': self.create_publisher(HeadPoseObservation, '/cuecordia/head_pose', 10),
            'human': self.create_publisher(PoseStamped, '/cuecordia/human_pose', 10),
            'id': self.create_publisher(String, '/cuecordia/scenario', 10),
        }
        self.index = 0
        self.timer = self.create_timer(1.0 / rate, self.tick)
        self.get_logger().info(f'playing {len(self.scenarios)} scenario(s) at {rate} Hz')

    def tick(self):
        sc = self.scenarios[self.index % len(self.scenarios)]
        self.index += 1
        sp, ge, hp, human, _robot = observe(sc, self.locs, self.cfg)
        header = Header(stamp=self.get_clock().now().to_msg(), frame_id='map')
        self.pubs['id'].publish(String(data=sc['id']))
        self.pubs['speech'].publish(speech_msg(sp, header))
        self.pubs['gesture'].publish(gesture_msg(ge, header))
        self.pubs['head'].publish(head_msg(hp, header))
        self.pubs['human'].publish(pose_msg(human, header))
        if not self.repeat and self.index >= len(self.scenarios):
            self.timer.cancel()


def main():
    rclpy.init()
    node = ScenarioPlayer()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
