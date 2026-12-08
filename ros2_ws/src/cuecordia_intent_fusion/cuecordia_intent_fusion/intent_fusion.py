"""Fuse each set of observations into an intent estimate on /cuecordia/intent.

Inputs: /cuecordia/speech, /cuecordia/gesture, /cuecordia/head_pose, /cuecordia/human_pose with equal stamps
(missing sensors send available=false), and the robot's pose from TF (map -> base_footprint). While that pose is unknown or
older than max_pose_age_s an instruction gets a REJECT saying so, never a movement. All decision logic is cuecordia_ai.fusion.fuse.

  ros2 run cuecordia_intent_fusion intent_fusion
"""
import math

import message_filters
import rclpy
from rclpy.node import Node
from tf2_ros import Buffer, TransformException, TransformListener

from cuecordia_ai.fusion import fuse
from cuecordia_ai import types
from cuecordia_ai.types import Pose2D
from cuecordia_ai.world import load_config, load_locations
from cuecordia_interfaces.msg import GestureObservation, HeadPoseObservation, IntentEstimate, SpeechObservation
from cuecordia_perception.conversions import gesture_obs, head_obs, intent_msg, pose2d, speech_obs
from geometry_msgs.msg import PoseStamped


class IntentFusion(Node):
    def __init__(self, **node_kwargs):
        super().__init__('intent_fusion', **node_kwargs)
        self.robot_frame = self.declare_parameter('robot_frame', 'base_footprint').value
        self.max_pose_age = self.declare_parameter('max_pose_age_s', 1.0).value
        self.locs, self.cfg = load_locations(), load_config()
        self.tf = Buffer()
        self.listener = TransformListener(self.tf, self)
        self.pub = self.create_publisher(IntentEstimate, '/cuecordia/intent', 10)
        inputs = [message_filters.Subscriber(self, kind, topic) for kind, topic in (
            (SpeechObservation, '/cuecordia/speech'), (GestureObservation, '/cuecordia/gesture'),
            (HeadPoseObservation, '/cuecordia/head_pose'), (PoseStamped, '/cuecordia/human_pose'))]
        # shortcut: exact stamps, as every current source sends them; live sensors need approximate matching and
        # a path for "stop" that does not wait for the other modalities.
        self.sync = message_filters.TimeSynchronizer(inputs, 10)
        self.sync.registerCallback(self.on_observations)

    def robot_pose(self):
        found = self.tf.lookup_transform('map', self.robot_frame, rclpy.time.Time())
        stamp = rclpy.time.Time.from_msg(found.header.stamp).nanoseconds
        age = (self.get_clock().now().nanoseconds - stamp) / 1e9
        if stamp and age > self.max_pose_age:                      # stamp 0: fixed transforms never go stale
            raise TransformException(f'last pose is {age:.1f} s old')
        t = found.transform
        return Pose2D(t.translation.x, t.translation.y, 2 * math.atan2(t.rotation.z, t.rotation.w))

    def on_observations(self, speech, gesture, head, human):
        try:
            robot = self.robot_pose()
        except TransformException as e:
            self.get_logger().warning(f'robot pose unknown, instruction dropped: {e}', throttle_duration_sec=5.0)
            # tell the person, or a "yes" just given would vanish; a stop is obeyed by the task manager without us
            stop = 'stop' in (speech.action, gesture.gesture)
            if not stop and (speech.available or gesture.gesture not in ('', 'none')):
                self.pub.publish(intent_msg(types.IntentEstimate(
                    'unknown', decision=types.REJECT,
                    explanation="I don't know where I am right now, so I can't act on that."), speech.header))
            return
        if human.header.frame_id not in ('', 'map'):
            self.get_logger().error(f'human_pose must be in the map frame, got {human.header.frame_id!r}')
            return
        est = fuse(speech_obs(speech), gesture_obs(gesture), head_obs(head), self.locs, pose2d(human), robot, self.cfg)
        self.pub.publish(intent_msg(est, speech.header))


def main():
    rclpy.init()
    node = IntentFusion()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
