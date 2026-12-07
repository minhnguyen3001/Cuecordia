"""The whole system: Gazebo, Nav2, intent fusion and the task manager.

  ros2 launch cuecordia_bringup cuecordia.launch.py
  ros2 launch cuecordia_bringup cuecordia.launch.py scenario:=speech_gesture_conflict
  ros2 topic pub --once /cuecordia/answer std_msgs/msg/String "{data: 'east table'}"

With scenario:=<id> the scripted scenario is played once, `period` seconds after start (time for Nav2 to come up);
it is not replayed, because a replayed question would stop the drive its answer started. `nav:=false` starts only the two
decision nodes (for tests, or next to an already running simulation).
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    nav_launch = os.path.join(get_package_share_directory('cuecordia_navigation'), 'launch', 'nav.launch.py')
    sim_time = {'use_sim_time': ParameterValue(LaunchConfiguration('use_sim_time'), value_type=bool)}
    return LaunchDescription([
        DeclareLaunchArgument('nav', default_value='true'),
        DeclareLaunchArgument('use_sim_time', default_value='true'),
        DeclareLaunchArgument('scenario', default_value=''),
        DeclareLaunchArgument('period', default_value='60.0'),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(nav_launch),
                                 condition=IfCondition(LaunchConfiguration('nav'))),
        Node(package='cuecordia_intent_fusion', executable='intent_fusion', parameters=[sim_time], output='screen'),
        Node(package='cuecordia_task_manager', executable='task_manager', parameters=[sim_time], output='screen'),
        Node(package='cuecordia_perception', executable='scenario_player', output='screen',
             condition=IfCondition(PythonExpression(["'", LaunchConfiguration('scenario'), "' != ''"])),
             parameters=[sim_time, {'scenario': LaunchConfiguration('scenario'), 'repeat': False,
                                    'rate_hz': ParameterValue(PythonExpression(['1.0 / ', LaunchConfiguration('period')]),
                                                              value_type=float)}]),
    ])
