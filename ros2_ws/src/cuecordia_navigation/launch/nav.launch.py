"""Simulation + Nav2. Known map with AMCL by default, or SLAM Toolbox with slam:=true.

  ros2 launch cuecordia_navigation nav.launch.py                # localization on maps/cuecordia_home.yaml
  ros2 launch cuecordia_navigation nav.launch.py slam:=true     # build a map online
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PythonExpression
from nav2_common.launch import RewrittenYaml


def generate_launch_description():
    nav_share = get_package_share_directory('cuecordia_navigation')
    sim_launch = os.path.join(get_package_share_directory('cuecordia_simulation'), 'launch', 'sim.launch.py')
    bringup = os.path.join(get_package_share_directory('nav2_bringup'), 'launch', 'bringup_launch.py')
    # nav2_bringup evals this as Python, so normalise true/True/false/False to 'True'/'False'.
    slam = PythonExpression(["'", LaunchConfiguration('slam'), "'.lower() == 'true'"])
    # SLAM only: unknown cells count as free in the global costmap. The half-built map's specks of unknown among
    # free cells trap NavFn's gradient trace ("Failed to create a plan from potential"; experiments.md N1).
    params = RewrittenYaml(source_file=LaunchConfiguration('params_file'), convert_types=True, param_rewrites={
        'global_costmap.global_costmap.ros__parameters.track_unknown_space': PythonExpression(['not ', slam])})
    return LaunchDescription([
        # Fast DDS profile that avoids a send-buffer deadlock in the Nav2 container (config/fastdds.xml).
        SetEnvironmentVariable('FASTRTPS_DEFAULT_PROFILES_FILE', os.environ.get(
            'FASTRTPS_DEFAULT_PROFILES_FILE', os.path.join(nav_share, 'config', 'fastdds.xml'))),
        DeclareLaunchArgument('slam', default_value='False'),
        DeclareLaunchArgument('map', default_value=os.path.join(nav_share, 'maps', 'cuecordia_home.yaml')),
        DeclareLaunchArgument('params_file', default_value=os.path.join(nav_share, 'config', 'nav2_params.yaml')),
        DeclareLaunchArgument('pedestrians', default_value='true'),
        DeclareLaunchArgument('yield_to_robot', default_value='true'),
        DeclareLaunchArgument('gui', default_value='false'),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(sim_launch), launch_arguments={
            'pedestrians': LaunchConfiguration('pedestrians'),
            'yield_to_robot': LaunchConfiguration('yield_to_robot'), 'gui': LaunchConfiguration('gui')}.items()),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(bringup), launch_arguments={
            'slam': slam,
            'map': LaunchConfiguration('map'),
            'params_file': params,
            'use_sim_time': 'True',
            'autostart': 'True',
        }.items()),
    ])
