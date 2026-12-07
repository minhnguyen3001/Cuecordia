#!/usr/bin/env python3
"""End-to-end check in the running simulation: instruct, get asked, answer, and arrive (or stop).

Needs `ros2 launch cuecordia_bringup cuecordia.launch.py` running (scripts/cuecordia.sh e2e does both).
Positions are Gazebo ground truth. Writes experiments/results/e2e/dialogue.json; exits 1 if a case fails.
"""
import json
import math
import pathlib
import sys
import time

import rclpy
from lifecycle_msgs.srv import GetState
from rclpy.node import Node
from rclpy.parameter import Parameter
from std_msgs.msg import Header, String
from tf2_ros import Buffer, TransformListener

from cuecordia_ai.scenario import load_scenarios, observe
from cuecordia_ai.world import load_config, load_locations
from cuecordia_interfaces.msg import GestureObservation, HeadPoseObservation, IntentEstimate, SpeechObservation
from cuecordia_perception.conversions import gesture_msg, head_msg, pose_msg, speech_msg
from geometry_msgs.msg import PoseStamped

OUT = pathlib.Path(__file__).resolve().parents[1] / 'experiments' / 'results' / 'e2e' / 'dialogue.json'
ARRIVED_WITHIN = 0.35     # m; Nav2's goal tolerance is 0.25 and localisation adds a little


class Driver(Node):
    def __init__(self):
        super().__init__('e2e_dialogue', parameter_overrides=[Parameter('use_sim_time', value=True)])
        self.locs, self.cfg = load_locations(), load_config()
        self.said, self.status, self.intents, self.truth = [], [], [], None
        self.create_subscription(String, '/cuecordia/robot_say', lambda m: self.said.append(m.data), 10)
        self.create_subscription(String, '/cuecordia/task_status', lambda m: self.status.append(m.data), 10)
        self.create_subscription(IntentEstimate, '/cuecordia/intent', self.intents.append, 10)
        self.create_subscription(PoseStamped, '/cuecordia/ground_truth_pose',
                                 lambda m: setattr(self, 'truth', (m.pose.position.x, m.pose.position.y)), 10)
        self.pubs = [self.create_publisher(k, t, 10) for k, t in (
            (SpeechObservation, '/cuecordia/speech'), (GestureObservation, '/cuecordia/gesture'),
            (HeadPoseObservation, '/cuecordia/head_pose'), (PoseStamped, '/cuecordia/human_pose'))]
        self.answer_pub = self.create_publisher(String, '/cuecordia/answer', 10)
        self.tf = Buffer()
        self.listener = TransformListener(self.tf, self)
        self.nav_state = self.create_client(GetState, '/bt_navigator/get_state')

    def until(self, condition, seconds: float, what: str):
        end = time.time() + seconds
        while not condition():
            if time.time() > end:
                raise TimeoutError(f'{what}; said={self.said[-3:]} status={self.status[-3:]}')
            rclpy.spin_once(self, timeout_sec=0.1)

    def spin(self, seconds: float):
        end = time.time() + seconds
        while time.time() < end:
            rclpy.spin_once(self, timeout_sec=0.1)

    def nav_active(self) -> bool:
        if not self.nav_state.service_is_ready():
            return False
        future = self.nav_state.call_async(GetState.Request())
        rclpy.spin_until_future_complete(self, future, timeout_sec=2.0)
        return future.done() and future.result().current_state.label == 'active'

    def instruct(self, scenario_id: str):
        sc = next(s for s in load_scenarios() if s['id'] == scenario_id)
        speech, gesture, head, human, _ = observe(sc, self.locs, self.cfg)
        header = Header(stamp=self.get_clock().now().to_msg(), frame_id='map')
        for pub, msg in zip(self.pubs, (speech_msg(speech, header), gesture_msg(gesture, header),
                                        head_msg(head, header), pose_msg(human, header))):
            pub.publish(msg)

    def error_to(self, key: str) -> float:
        return math.dist(self.truth, self.locs[key].pose[:2])


def arrive_case(d: Driver, scenario_id: str, answer, target: str) -> dict:
    d.said.clear(), d.status.clear()
    t0 = time.time()
    d.instruct(scenario_id)
    question = ''
    if answer:
        d.until(lambda: 'asking' in d.status and d.said, 20, 'no question')
        question = d.said[-1]
        assert not any(s.startswith('navigating') for s in d.status), 'drove before being answered'
        d.answer_pub.publish(String(data=answer))
    d.until(lambda: 'arrived' in d.status or 'failed' in d.status, 240, 'never arrived')
    d.spin(1.0)
    error = d.error_to(target)
    return {'case': scenario_id, 'asked': question, 'answered': answer or '', 'target': target,
            'final_error_m': round(error, 3), 'seconds': round(time.time() - t0, 1),
            'passed': 'arrived' in d.status and error <= ARRIVED_WITHIN}


def stop_case(d: Driver) -> dict:
    d.said.clear(), d.status.clear()
    start = d.truth
    d.instruct('clear_command')
    d.until(lambda: math.dist(d.truth, start) > 0.5, 60, 'did not start driving')
    d.answer_pub.publish(String(data='stop'))
    d.until(lambda: 'stopped' in d.status, 10, 'no stop')
    d.spin(3.0)                          # time to brake
    halted = d.truth
    d.spin(6.0)
    drift = math.dist(d.truth, halted)
    return {'case': 'stop while driving', 'drift_after_stop_m': round(drift, 3), 'passed': drift < 0.05}


def main() -> None:
    rclpy.init()
    d = Driver()
    d.until(lambda: d.nav_active() and d.truth is not None
            and d.tf.can_transform('map', 'base_footprint', rclpy.time.Time()), 180, 'system did not become ready')
    d.spin(3.0)
    results = []
    for case in (lambda: arrive_case(d, 'speech_gesture_conflict', 'east table', 'table_right'),
                 lambda: stop_case(d),
                 lambda: arrive_case(d, 'pointing_only', 'yes', 'table_left'),
                 lambda: arrive_case(d, 'clear_command', None, 'kitchen')):
        try:
            results.append(case())
        except (TimeoutError, AssertionError) as e:
            results.append({'case': f'case {len(results) + 1}', 'error': str(e), 'passed': False})
        print(json.dumps(results[-1]), flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({'cases': results}, indent=1) + '\n')
    d.destroy_node()
    rclpy.shutdown()
    sys.exit(0 if all(r['passed'] for r in results) else 1)


if __name__ == '__main__':
    main()
