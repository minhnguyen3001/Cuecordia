"""Static checks on the generated world and the semantic location map."""
import math
import pathlib
import subprocess
import sys
import xml.etree.ElementTree as ET

import yaml

from mira_simulation.pedestrian_driver import shuttle_velocity

PKG = pathlib.Path(__file__).resolve().parents[1]
ROBOT_RADIUS = 0.2


def _boxes():
    """(name, cx, cy, half_x, half_y) of every static box in the world."""
    world = ET.parse(PKG / 'worlds' / 'mira_home.sdf').getroot()
    out = []
    for m in world.iter('model'):
        size = m.find('.//collision/geometry/box/size')
        if size is None or m.findtext('static') != 'true':
            continue
        x, y = map(float, m.findtext('pose').split()[:2])
        sx, sy = map(float, size.text.split()[:2])
        out.append((m.get('name'), x, y, sx / 2, sy / 2))
    return out


def test_generated_world_is_up_to_date():
    fresh = subprocess.run([sys.executable, str(PKG / 'scripts' / 'generate_world.py')],
                           capture_output=True, text=True, check=True).stdout
    assert fresh.strip() == (PKG / 'worlds' / 'mira_home.sdf').read_text().strip()


def test_every_destination_pose_is_collision_free():
    locs = yaml.safe_load((PKG / 'config' / 'locations.yaml').read_text())['locations']
    boxes = _boxes()
    for name, loc in locs.items():
        px, py = loc['pose'][:2]
        for bname, cx, cy, hx, hy in boxes:
            # distance from point to box
            dx, dy = max(abs(px - cx) - hx, 0), max(abs(py - cy) - hy, 0)
            assert math.hypot(dx, dy) > ROBOT_RADIUS, f'{name} collides with {bname}'


def test_world_has_required_rooms_furniture_and_pedestrians():
    names = {m.get('name') for m in ET.parse(PKG / 'worlds' / 'mira_home.sdf').getroot().iter('model')}
    assert {'table_left', 'table_right', 'sofa', 'kitchen_counter', 'meeting_table'} <= names
    assert {'pedestrian_1', 'pedestrian_2'} <= names


def test_shuttle_velocity_alternates():
    assert shuttle_velocity(0.0, 0.5, 10) == 0.5
    assert shuttle_velocity(10.5, 0.5, 10) == -0.5
    assert shuttle_velocity(20.0, 0.5, 10) == 0.5
