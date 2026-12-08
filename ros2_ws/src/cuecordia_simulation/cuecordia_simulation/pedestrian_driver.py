"""Drive simulated pedestrians between two waypoints so the robot faces moving obstacles.

Each pedestrian is a Gazebo model with VelocityControl (cmd: /model/<name>/cmd_vel) and a
PosePublisher (pose: /model/<name>/pose). Closed loop on the true pose: walk toward the current
waypoint, turn around on arrival, hold the line and heading it was spawned on, and either stop
while the robot is close in front (yield_to_robot) or turn back on touching it (a box under
VelocityControl ignores contact and would otherwise shove the robot) and stand a while at each
end of the line.
"""
import math
from typing import Optional, Tuple

import rclpy
from geometry_msgs.msg import PoseStamped, Twist
from rclpy.node import Node

Point = Tuple[float, float]
Pose = Tuple[float, float, float]  # x, y, yaw

BOX_HALF = (0.2, 0.15)   # pedestrian box 0.4 x 0.3 m in its own frame (worlds/cuecordia_home.sdf)
ROBOT_RADIUS = 0.2
CONTACT_GAP = 0.05       # m: closer counts as touching (pose and control latency at walking speed)
K_LINE, K_YAW = 2.0, 2.0  # 1/s: feedback on lateral offset and yaw
TICK = 0.05              # s: control period
END_PAUSE_TICKS = 100    # 5 s a non-yielding pedestrian stands at a line end


def gap_to_robot(pose: Pose, robot_xy: Point) -> float:
    """Clearance between the robot's disc and the pedestrian's box (negative = overlap)."""
    dx, dy = robot_xy[0] - pose[0], robot_xy[1] - pose[1]
    c, s = math.cos(pose[2]), math.sin(pose[2])
    lx, ly = abs(c * dx + s * dy), abs(-s * dx + c * dy)
    if lx <= BOX_HALF[0] and ly <= BOX_HALF[1]:
        return -ROBOT_RADIUS
    return math.hypot(max(lx - BOX_HALF[0], 0), max(ly - BOX_HALF[1], 0)) - ROBOT_RADIUS


def pedestrian_step(pose: Pose, heading: int, low: float, high: float, line: float, speed: float,
                    robot_xy: Optional[Point], axis: str, yield_to_robot: bool, yield_distance: float,
                    yaw0: float = 0.0) -> Tuple[Tuple[float, float, float], int]:
    """Return (body-frame (vx, vy, wz), new heading in {+1,-1}) for one control step.

    The pedestrian walks along `axis` at lateral coordinate `line` with yaw `yaw0`.
    """
    i = 0 if axis == 'x' else 1
    pos, lat = pose[i], pose[1 - i]
    if pos >= high:
        heading = -1
    elif pos <= low:
        heading = 1
    along = heading * speed
    if robot_xy is not None and (robot_xy[i] - pos) * heading > 0:  # robot ahead
        if yield_to_robot:
            if math.hypot(robot_xy[0] - pose[0], robot_xy[1] - pose[1]) < yield_distance:
                along = 0.0
        elif gap_to_robot(pose, robot_xy) < CONTACT_GAP:
            # Once turned, the robot is behind, so this cannot flip back next step.
            # shortcut: a robot standing just past a waypoint makes it hover there, never touching; fine unless robots park at line ends.
            heading = -heading
            along = heading * speed
    v = [0.0, 0.0]
    v[i] = along
    v[1 - i] = max(-speed, min(speed, -K_LINE * (lat - line)))
    yaw_err = math.atan2(math.sin(pose[2] - yaw0), math.cos(pose[2] - yaw0))
    c, s = math.cos(pose[2]), math.sin(pose[2])
    # VelocityControl applies linear velocity in the model's body frame (verified in Gazebo Harmonic).
    return (c * v[0] + s * v[1], -s * v[0] + c * v[1], -K_YAW * yaw_err), heading


def pausing_step(wait: int, pose: Pose, heading: int, **kw) -> Tuple[Tuple[float, float, float], int, int]:
    """pedestrian_step plus the end-of-line pause; `wait` is the ticks left to stand, returned for the next call.

    Without it, a robot parked beside a doorway traps a non-yielding pedestrian between itself and the
    line end, and the pedestrian sweeps the doorway for as long as the robot stays.
    """
    if wait > 0:
        return (0.0, 0.0, 0.0), heading, wait - 1
    cmd, new = pedestrian_step(pose, heading, **kw)
    pos = pose[0 if kw['axis'] == 'x' else 1]
    arrived = new != heading and not kw['low'] < pos < kw['high']
    return cmd, new, END_PAUSE_TICKS if arrived and not kw['yield_to_robot'] else 0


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
            # line/yaw0: the spawn pose from the world SDF, taken from the first pose received
            ped = {'axis': a, 'low': lo, 'high': hi, 'speed': s, 'heading': 1, 'wait': 0, 'pose': None, 'home': None,
                   'pub': self.create_publisher(Twist, f'/model/{n}/cmd_vel', 10)}
            self.create_subscription(PoseStamped, f'/model/{n}/pose', lambda m, ped=ped: self._on_ped(ped, m), 10)
            self._peds.append(ped)
        self.create_timer(TICK, self._tick)

    def _on_robot(self, m: PoseStamped) -> None:
        self.robot = (m.pose.position.x, m.pose.position.y)

    @staticmethod
    def _on_ped(ped: dict, m: PoseStamped) -> None:
        q = m.pose.orientation
        ped['pose'] = (m.pose.position.x, m.pose.position.y,
                       math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z)))
        ped['home'] = ped['home'] or ped['pose']

    def _tick(self) -> None:
        for ped in self._peds:
            if ped['pose'] is None:
                continue
            line = ped['home'][1] if ped['axis'] == 'x' else ped['home'][0]
            (vx, vy, wz), ped['heading'], ped['wait'] = pausing_step(
                ped['wait'], ped['pose'], ped['heading'], low=ped['low'], high=ped['high'], line=line,
                speed=ped['speed'], robot_xy=self.robot, axis=ped['axis'], yield_to_robot=self.yield_to_robot,
                yield_distance=self.yield_distance, yaw0=ped['home'][2])
            msg = Twist()
            msg.linear.x, msg.linear.y, msg.angular.z = vx, vy, wz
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
