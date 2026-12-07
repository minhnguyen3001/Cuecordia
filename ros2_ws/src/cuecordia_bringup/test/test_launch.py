"""The launch file loads and names every part of the system."""
import pathlib

from launch import LaunchDescription
from launch.launch_description_sources import get_launch_description_from_python_launch_file
from launch_ros.actions import Node


def test_launch_file_loads():
    path = pathlib.Path(__file__).parents[1] / 'launch' / 'cuecordia.launch.py'
    description = get_launch_description_from_python_launch_file(str(path))
    assert isinstance(description, LaunchDescription)
    nodes = [e for e in description.entities if isinstance(e, Node)]
    assert sorted(n.node_package for n in nodes) == ['cuecordia_intent_fusion', 'cuecordia_perception',
                                                     'cuecordia_task_manager']
