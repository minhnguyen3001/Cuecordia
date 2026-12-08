"""Launch Gazebo Harmonic with the Cuecordia home world, spawn the robot and bridge topics to ROS 2.

Args:
  gui:          start the Gazebo GUI (needs a display; default false for headless Docker).
  camera_rate:  RGB-D camera Hz (lower it on slow machines).
  pedestrians:  drive the moving pedestrians.
  yield_to_robot: pedestrians stop for the robot (false = stress test).
"""
import os

import xacro
import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _setup(context):
    sim_share = get_package_share_directory('cuecordia_simulation')
    desc_share = get_package_share_directory('cuecordia_description')
    gui = LaunchConfiguration('gui').perform(context).lower() == 'true'
    robot_xml = xacro.process_file(
        os.path.join(desc_share, 'urdf', 'cuecordia.urdf.xacro'),
        mappings={'camera_rate': LaunchConfiguration('camera_rate').perform(context)}).toxml()
    with open(os.path.join(sim_share, 'config', 'locations.yaml')) as f:
        spawn = yaml.safe_load(f)['spawn']

    world = os.path.join(sim_share, 'worlds', 'cuecordia_home.sdf')
    gz_cmd = ['gz', 'sim', '-r', world] + ([] if gui else ['-s', '--headless-rendering'])
    return [
        ExecuteProcess(cmd=gz_cmd, output='screen'),
        Node(package='robot_state_publisher', executable='robot_state_publisher', output='screen',
             parameters=[{'robot_description': robot_xml, 'use_sim_time': True}]),
        Node(package='ros_gz_sim', executable='create', output='screen',
             arguments=['-name', 'cuecordia', '-topic', 'robot_description',
                        '-x', str(spawn['x']), '-y', str(spawn['y']), '-z', '0.01', '-Y', str(spawn['yaw'])]),
        Node(package='ros_gz_bridge', executable='parameter_bridge', output='screen',
             parameters=[{'config_file': os.path.join(sim_share, 'config', 'bridge.yaml'), 'use_sim_time': True}]),
        # stops the robot if whatever is driving it goes silent
        Node(package='cuecordia_simulation', executable='cmd_vel_watchdog', output='screen',
             parameters=[{'use_sim_time': True}]),
        Node(package='cuecordia_simulation', executable='pedestrian_driver', output='screen',
             condition=IfCondition(LaunchConfiguration('pedestrians')),
             parameters=[os.path.join(sim_share, 'config', 'pedestrians.yaml'),
                         {'yield_to_robot': LaunchConfiguration('yield_to_robot').perform(context).lower() == 'true'}]),
    ]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('gui', default_value='false'),
        DeclareLaunchArgument('camera_rate', default_value='10'),
        DeclareLaunchArgument('pedestrians', default_value='true'),
        DeclareLaunchArgument('yield_to_robot', default_value='true'),
        OpaqueFunction(function=_setup),
    ])
