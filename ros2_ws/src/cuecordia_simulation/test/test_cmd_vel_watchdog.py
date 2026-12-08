"""The watchdog stops a robot whose commands go silent, and otherwise says nothing."""
import time

import pytest
import rclpy
from geometry_msgs.msg import Twist
from rclpy.executors import SingleThreadedExecutor

from cuecordia_simulation.cmd_vel_watchdog import CmdVelWatchdog


@pytest.fixture
def rig():
    rclpy.init()
    dog, node = CmdVelWatchdog(), rclpy.create_node('watchdog_test')
    heard = []
    node.create_subscription(Twist, '/cmd_vel', heard.append, 50)
    pub = node.create_publisher(Twist, '/cmd_vel', 10)
    executor = SingleThreadedExecutor()
    executor.add_node(dog)
    executor.add_node(node)

    def spin(seconds, every=None, msg=None):
        end, due = time.monotonic() + seconds, 0.0
        while time.monotonic() < end:
            if every and time.monotonic() >= due:
                pub.publish(msg)
                due = time.monotonic() + every
            executor.spin_once(timeout_sec=0.02)

    spin(0.5)                      # discovery
    yield pub, heard, spin
    dog.destroy_node()
    node.destroy_node()
    rclpy.shutdown()


def moving(**kw):
    m = Twist()
    m.linear.x = kw.get('x', 0.0)
    m.angular.z = kw.get('turn', 0.0)
    return m


@pytest.mark.parametrize('cmd', [moving(x=0.3), moving(x=-0.1), moving(turn=0.5)])
def test_silence_after_a_moving_command_stops_the_robot_once(rig, cmd):
    pub, heard, spin = rig
    pub.publish(cmd)
    spin(1.6)
    assert heard[1:] == [Twist()], heard


def test_it_stays_quiet_while_commands_keep_coming(rig):
    _, heard, spin = rig
    spin(1.5, every=0.1, msg=moving(x=0.3))
    assert heard and Twist() not in heard


def test_it_stays_quiet_after_a_stop(rig):
    pub, heard, spin = rig
    pub.publish(Twist())
    spin(1.2)
    assert heard == [Twist()]
