from setuptools import setup

package_name = 'cuecordia_perception'
setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Cuecordia developers',
    maintainer_email='cuecordia@example.com',
    description='ROS 2 wrappers around cuecordia_ai perception: scenario player publishing observations.',
    license='MIT',
    tests_require=['pytest'],
    entry_points={'console_scripts': [
        'scenario_player = cuecordia_perception.scenario_player:main',
    ]},
)
