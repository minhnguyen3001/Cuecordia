from glob import glob

from setuptools import setup

package_name = 'cairn_navigation'
setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', glob('launch/*.py')),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
        ('share/' + package_name + '/maps', glob('maps/*')),
        ('share/' + package_name + '/rviz', glob('rviz/*.rviz')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='CAIRN developers',
    maintainer_email='cairn@example.com',
    description='Nav2 configuration and evaluation for CAIRN.',
    license='MIT',
    tests_require=['pytest'],
    entry_points={'console_scripts': [
        'nav_tour = cairn_navigation.nav_tour:main',
        'compare_maps = cairn_navigation.map_metrics:main',
    ]},
)
