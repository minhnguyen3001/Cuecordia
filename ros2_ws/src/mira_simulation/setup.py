from glob import glob

from setuptools import setup

package_name = 'mira_simulation'
setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', glob('launch/*.py')),
        ('share/' + package_name + '/worlds', glob('worlds/*.sdf')),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='MIRA developers',
    maintainer_email='mira@example.com',
    description='Gazebo world, bridge and pedestrians for MIRA.',
    license='MIT',
    tests_require=['pytest'],
    entry_points={'console_scripts': ['pedestrian_driver = mira_simulation.pedestrian_driver:main']},
)
