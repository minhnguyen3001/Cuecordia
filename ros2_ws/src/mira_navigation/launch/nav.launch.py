"""Simulation + Nav2. Known map with AMCL by default, or SLAM Toolbox with slam:=true.

  ros2 launch mira_navigation nav.launch.py                # localization on maps/mira_home.yaml
  ros2 launch mira_navigation nav.launch.py slam:=true     # build a map online
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    nav_share = get_package_share_directory('mira_navigation')
    sim_launch = os.path.join(get_package_share_directory('mira_simulation'), 'launch', 'sim.launch.py')
    bringup = os.path.join(get_package_share_directory('nav2_bringup'), 'launch', 'bringup_launch.py')
    return LaunchDescription([
        DeclareLaunchArgument('slam', default_value='False'),
        DeclareLaunchArgument('map', default_value=os.path.join(nav_share, 'maps', 'mira_home.yaml')),
        DeclareLaunchArgument('params_file', default_value=os.path.join(nav_share, 'config', 'nav2_params.yaml')),
        DeclareLaunchArgument('pedestrians', default_value='true'),
        DeclareLaunchArgument('yield_to_robot', default_value='true'),
        DeclareLaunchArgument('gui', default_value='false'),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(sim_launch), launch_arguments={
            'pedestrians': LaunchConfiguration('pedestrians'),
            'yield_to_robot': LaunchConfiguration('yield_to_robot'), 'gui': LaunchConfiguration('gui')}.items()),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(bringup), launch_arguments={
            'slam': LaunchConfiguration('slam'),
            'map': LaunchConfiguration('map'),
            'params_file': LaunchConfiguration('params_file'),
            'use_sim_time': 'True',
            'autostart': 'True',
        }.items()),
    ])
