"""Expand the xacro and check the kinematic tree and Gazebo sensors are well-formed."""
import os
import xml.etree.ElementTree as ET

import xacro
from ament_index_python.packages import get_package_share_directory


def _robot() -> ET.Element:
    path = os.path.join(get_package_share_directory('cuecordia_description'), 'urdf', 'cuecordia.urdf.xacro')
    return ET.fromstring(xacro.process_file(path).toxml())


def test_tree_is_connected_with_single_root():
    robot = _robot()
    links = {l.get('name') for l in robot.findall('link')}
    children = {j.find('child').get('link') for j in robot.findall('joint')}
    parents = {j.find('parent').get('link') for j in robot.findall('joint')}
    assert parents | children <= links
    assert links - children == {'base_footprint'}  # exactly one root


def test_required_frames_and_sensors():
    robot = _robot()
    links = {l.get('name') for l in robot.findall('link')}
    for frame in ('base_link', 'left_wheel', 'right_wheel', 'lidar_link',
                  'camera_link', 'camera_optical_frame', 'imu_link'):
        assert frame in links
    sensors = {s.get('type') for s in robot.iter('sensor')}
    assert sensors == {'gpu_lidar', 'rgbd_camera', 'imu'}
    plugins = {p.get('filename') for p in robot.iter('plugin')}
    assert 'gz-sim-diff-drive-system' in plugins


def test_wheels_are_continuous_and_touch_floor():
    robot = _robot()
    joints = {j.get('name'): j for j in robot.findall('joint')}
    for side in ('left', 'right'):
        assert joints[f'{side}_wheel_joint'].get('type') == 'continuous'
    # base_link centre is at 0.12 m; wheel axis offset -0.07 -> axis at 0.05 m == wheel radius.
    base_z = float(joints['base_joint'].find('origin').get('xyz').split()[2])
    wheel_z = float(joints['left_wheel_joint'].find('origin').get('xyz').split()[2])
    assert abs(base_z + wheel_z - 0.05) < 1e-6
