"""Navigation integration test: sim + Nav2 (AMCL, known map) drives spawn -> kitchen.

Success is judged on Gazebo ground truth, not on Nav2's own result. Takes ~1.5 min.
"""
import json
import os
import tempfile
import unittest

import launch_testing
import launch_testing.asserts
import pytest
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import ExecuteProcess, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource

OUT = os.path.join(tempfile.gettempdir(), 'cuecordia_nav_test.json')


@pytest.mark.launch_test
def generate_test_description():
    if os.path.exists(OUT):
        os.remove(OUT)
    nav = IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(
        get_package_share_directory('cuecordia_navigation'), 'launch', 'nav.launch.py')))
    tour = ExecuteProcess(cmd=['ros2', 'run', 'cuecordia_navigation', 'nav_tour', '--goals', 'kitchen', '--out', OUT],
                          output='screen')
    return LaunchDescription([nav, tour, launch_testing.actions.ReadyToTest()]), {'tour': tour}


class TestTourFinishes(unittest.TestCase):
    def test_tour_exits(self, proc_info, tour):
        proc_info.assertWaitForShutdown(process=tour, timeout=300)


@launch_testing.post_shutdown_test()
class TestTourResult(unittest.TestCase):
    def test_reached_kitchen_on_ground_truth(self, proc_info, tour):
        launch_testing.asserts.assertExitCodes(proc_info, process=tour)
        with open(OUT) as f:
            trial = json.load(f)['trials'][0]
        self.assertTrue(trial['success'], trial)
        self.assertLess(trial['final_error_m'], 0.3, trial)
        self.assertGreater(trial['min_clearance'], 0.21, trial)
