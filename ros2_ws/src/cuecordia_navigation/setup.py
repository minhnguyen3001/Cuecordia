from glob import glob

from setuptools import setup

package_name = 'cuecordia_navigation'
setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', glob('launch/*.py')),
        ('share/' + package_name + '/config', glob('config/*.yaml') + glob('config/*.xml')),
        ('share/' + package_name + '/maps', glob('maps/*')),
        ('share/' + package_name + '/rviz', glob('rviz/*.rviz')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Cuecordia developers',
    maintainer_email='cuecordia@example.com',
    description='Nav2 configuration and evaluation for Cuecordia.',
    license='MIT',
    tests_require=['pytest'],
    entry_points={'console_scripts': [
        'nav_tour = cuecordia_navigation.nav_tour:main',
        'compare_maps = cuecordia_navigation.map_metrics:main',
    ]},
)
