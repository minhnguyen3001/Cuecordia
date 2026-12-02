"""Drive simulated pedestrians back and forth so the robot faces moving obstacles.

Each pedestrian is a Gazebo model with the VelocityControl system; this node publishes a
Twist on /model/<name>/cmd_vel whose sign flips every half period (sim time).
"""
import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node


def shuttle_velocity(t: float, speed: float, half_period: float) -> float:
    """Square-wave velocity: +speed for the first half period, -speed for the next, repeating."""
    return speed if int(t // half_period) % 2 == 0 else -speed


class PedestrianDriver(Node):
    def __init__(self) -> None:
        super().__init__('pedestrian_driver')
        names = self.declare_parameter('names', ['pedestrian_1']).value
        axes = self.declare_parameter('axes', ['x']).value
        speeds = self.declare_parameter('speeds', [0.5]).value
        periods = self.declare_parameter('half_periods', [10.0]).value
        if not len(names) == len(axes) == len(speeds) == len(periods):
            raise ValueError('names, axes, speeds and half_periods must have equal length')
        if any(a not in ('x', 'y') for a in axes) or any(p <= 0 for p in periods):
            raise ValueError('axes must be x|y and half_periods > 0')
        self._peds = [(self.create_publisher(Twist, f'/model/{n}/cmd_vel', 10), a, s, p)
                      for n, a, s, p in zip(names, axes, speeds, periods)]
        self.create_timer(0.1, self._tick)

    def _tick(self) -> None:
        t = self.get_clock().now().nanoseconds * 1e-9
        for pub, axis, speed, period in self._peds:
            msg = Twist()
            setattr(msg.linear, axis, shuttle_velocity(t, speed, period))
            pub.publish(msg)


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
