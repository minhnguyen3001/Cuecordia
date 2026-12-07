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


def test_the_scenario_is_played_once():
    """A replayed question would stop the drive that its answer started."""
    path = pathlib.Path(__file__).parents[1] / 'launch' / 'cuecordia.launch.py'
    nodes = [e for e in get_launch_description_from_python_launch_file(str(path)).entities if isinstance(e, Node)]
    player = next(n for n in nodes if n.node_package == 'cuecordia_perception')
    params = player._Node__parameters[-1]                    # normalised: {(name substitutions,): value}
    assert {''.join(t.text for t in k): v for k, v in params.items()}['repeat'] is False
