"""Simulation integration test: boots Gazebo headless and checks sensors, odometry and motion.

Run: colcon test --packages-select cuecordia_simulation --event-handlers console_direct+
Takes ~1 min with software rendering.
"""
import math
import os
import time
import unittest

import launch_testing
import pytest
import rclpy
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import Twist
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, Imu, LaserScan


@pytest.mark.launch_test
def generate_test_description():
    sim = IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(
        get_package_share_directory('cuecordia_simulation'), 'launch', 'sim.launch.py')))
    return LaunchDescription([sim, launch_testing.actions.ReadyToTest()])


class TestSimulation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rclpy.init()
        cls.node = rclpy.create_node('sim_test', parameter_overrides=[
            rclpy.parameter.Parameter('use_sim_time', value=True)])
        cls.msgs = {}
        for topic, typ in (('/scan', LaserScan), ('/odom', Odometry), ('/imu', Imu),
                           ('/camera/image_raw', Image), ('/camera/depth/image_raw', Image)):
            cls.node.create_subscription(typ, topic, lambda m, t=topic: cls.msgs.__setitem__(t, m),
                                         qos_profile_sensor_data)

    @classmethod
    def tearDownClass(cls):
        cls.node.destroy_node()
        rclpy.shutdown()

    def _spin_until(self, cond, timeout):
        end = time.time() + timeout
        while time.time() < end and not cond():
            rclpy.spin_once(self.node, timeout_sec=0.1)
        return cond()

    def test_1_sensors_publish(self):
        topics = ['/scan', '/odom', '/imu', '/camera/image_raw', '/camera/depth/image_raw']
        ok = self._spin_until(lambda: all(t in self.msgs for t in topics), timeout=120)
        self.assertTrue(ok, f'missing topics: {[t for t in topics if t not in self.msgs]}')
        scan = self.msgs['/scan']
        self.assertEqual(len(scan.ranges), 360)
        # Spawned inside a closed room: some walls must be within the LiDAR range.
        self.assertTrue(any(scan.range_min < r < scan.range_max for r in scan.ranges))
        img = self.msgs['/camera/image_raw']
        self.assertEqual((img.width, img.height), (320, 240))

    def test_2_robot_drives_forward(self):
        self.assertTrue(self._spin_until(lambda: '/odom' in self.msgs, timeout=60))
        start = self.msgs['/odom'].pose.pose.position
        x0, y0 = start.x, start.y
        pub = self.node.create_publisher(Twist, '/cmd_vel', 10)
        cmd = Twist()
        cmd.linear.x = 0.3
        end = time.time() + 8
        while time.time() < end:
            pub.publish(cmd)
            rclpy.spin_once(self.node, timeout_sec=0.1)
        pub.publish(Twist())
        p = self.msgs['/odom'].pose.pose.position
        moved = math.hypot(p.x - x0, p.y - y0)
        self.assertGreater(moved, 0.3, f'robot moved only {moved:.2f} m')
        self.assertLess(abs(p.y - y0), 0.2, 'robot drifted sideways while driving straight')
