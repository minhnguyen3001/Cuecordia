"""Drive simulated pedestrians between two waypoints so the robot faces moving obstacles.

Each pedestrian is a Gazebo model with VelocityControl (cmd: /model/<name>/cmd_vel) and a
PosePublisher (pose: /model/<name>/pose). Closed loop on the true pose: walk toward the current
waypoint, turn around on arrival, and (optionally) stop while the robot is close in front.
"""
import math
from typing import Optional, Tuple

import rclpy
from geometry_msgs.msg import PoseStamped, Twist
from rclpy.node import Node

Point = Tuple[float, float]


def pedestrian_step(pos: float, heading: int, low: float, high: float, speed: float,
                    ped_xy: Point, robot_xy: Optional[Point], axis: str,
                    yield_to_robot: bool, yield_distance: float) -> Tuple[float, int]:
    """Return (velocity along axis, new heading in {+1,-1}) for one control step."""
    if pos >= high:
        heading = -1
    elif pos <= low:
        heading = 1
    if yield_to_robot and robot_xy is not None:
        dx, dy = robot_xy[0] - ped_xy[0], robot_xy[1] - ped_xy[1]
        ahead = (dx if axis == 'x' else dy) * heading > 0
        if ahead and math.hypot(dx, dy) < yield_distance:
            return 0.0, heading
    return heading * speed, heading


class PedestrianDriver(Node):
    def __init__(self) -> None:
        super().__init__('pedestrian_driver')
        p = lambda n, d: self.declare_parameter(n, d).value  # noqa: E731
        names, axes = p('names', ['pedestrian_1']), p('axes', ['x'])
        lows, highs, speeds = p('lows', [-1.0]), p('highs', [1.0]), p('speeds', [0.5])
        self.yield_to_robot, self.yield_distance = p('yield_to_robot', True), p('yield_distance', 0.9)
        if not len(names) == len(axes) == len(lows) == len(highs) == len(speeds):
            raise ValueError('names, axes, lows, highs and speeds must have equal length')
        if any(a not in ('x', 'y') for a in axes) or any(lo >= hi for lo, hi in zip(lows, highs)):
            raise ValueError("axes must be 'x'|'y' and lows < highs")
        self.robot: Optional[Point] = None
        self.create_subscription(PoseStamped, '/cuecordia/ground_truth_pose', self._on_robot, 10)
        self._peds = []
        for n, a, lo, hi, s in zip(names, axes, lows, highs, speeds):
            ped = {'axis': a, 'low': lo, 'high': hi, 'speed': s, 'heading': 1, 'xy': None,
                   'pub': self.create_publisher(Twist, f'/model/{n}/cmd_vel', 10)}
            self.create_subscription(PoseStamped, f'/model/{n}/pose',
                                     lambda m, ped=ped: ped.__setitem__('xy', (m.pose.position.x, m.pose.position.y)), 10)
            self._peds.append(ped)
        self.create_timer(0.05, self._tick)

    def _on_robot(self, m: PoseStamped) -> None:
        self.robot = (m.pose.position.x, m.pose.position.y)

    def _tick(self) -> None:
        for ped in self._peds:
            if ped['xy'] is None:
                continue
            pos = ped['xy'][0] if ped['axis'] == 'x' else ped['xy'][1]
            v, ped['heading'] = pedestrian_step(pos, ped['heading'], ped['low'], ped['high'], ped['speed'],
                                                ped['xy'], self.robot, ped['axis'],
                                                self.yield_to_robot, self.yield_distance)
            msg = Twist()
            setattr(msg.linear, ped['axis'], v)
            ped['pub'].publish(msg)


def main() -> None:
    rclpy.init()
    node = PedestrianDriver()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
