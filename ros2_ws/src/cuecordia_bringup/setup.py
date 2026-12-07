from glob import glob

from setuptools import setup

package_name = 'cuecordia_bringup'
setup(
    name=package_name,
    version='0.1.0',
    packages=[],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Cuecordia developers',
    maintainer_email='cuecordia@example.com',
    description='One launch file for the whole system: simulation, Nav2, intent fusion and task manager.',
    license='MIT',
    tests_require=['pytest'],
)
