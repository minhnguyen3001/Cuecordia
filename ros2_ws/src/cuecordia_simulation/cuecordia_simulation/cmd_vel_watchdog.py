"""Stop the robot when its speed commands go silent.

Gazebo's diff drive keeps the last command for ever, so a frozen or killed Nav2 leaves the robot driving (seen with the
Fast DDS deadlock, experiments.md N1). This node only listens to /cmd_vel and, after `timeout` seconds of silence
following a moving command, publishes one zero command. It is not in the command path: if it dies, driving is unchanged.
It cannot help if the commanding node keeps publishing a stale speed.
"""
import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node


class CmdVelWatchdog(Node):
    def __init__(self) -> None:
        super().__init__('cmd_vel_watchdog')
        self.timeout = self.declare_parameter('timeout', 0.5).value
        self.last = None                    # time of the last moving command; None once stopped
        self.pub = self.create_publisher(Twist, 'cmd_vel', 10)
        self.create_subscription(Twist, 'cmd_vel', self._on_cmd, 10)
        self.create_timer(0.1, self._tick)      # node clock: simulation time in the simulation

    def _on_cmd(self, msg: Twist) -> None:
        self.last = self.get_clock().now() if msg != Twist() else None

    def _tick(self) -> None:
        if self.last is not None and (self.get_clock().now() - self.last).nanoseconds > self.timeout * 1e9:
            self.last = None
            self.pub.publish(Twist())
            self.get_logger().warning(f'No speed command for {self.timeout} s: stopping the robot.')


def main() -> None:
    rclpy.init()
    node = CmdVelWatchdog()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
