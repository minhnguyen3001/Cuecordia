"""Static checks on the generated world and the semantic location map."""
import math
import pathlib
import subprocess
import sys
import xml.etree.ElementTree as ET

import yaml

from cuecordia_simulation.pedestrian_driver import pedestrian_step

PKG = pathlib.Path(__file__).resolve().parents[1]
ROBOT_RADIUS = 0.2


def _boxes():
    """(name, cx, cy, half_x, half_y) of every static box in the world."""
    world = ET.parse(PKG / 'worlds' / 'cuecordia_home.sdf').getroot()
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
    assert fresh.strip() == (PKG / 'worlds' / 'cuecordia_home.sdf').read_text().strip()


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
    names = {m.get('name') for m in ET.parse(PKG / 'worlds' / 'cuecordia_home.sdf').getroot().iter('model')}
    assert {'table_left', 'table_right', 'sofa', 'kitchen_counter', 'meeting_table'} <= names
    assert {'pedestrian_1', 'pedestrian_2'} <= names


def test_pedestrian_turns_around_at_waypoints():
    kw = dict(low=-4, high=4, speed=0.5, robot_xy=None, axis='x', yield_to_robot=True, yield_distance=0.9)
    assert pedestrian_step(4.1, 1, ped_xy=(4.1, 0), **kw) == (-0.5, -1)
    assert pedestrian_step(-4.1, -1, ped_xy=(-4.1, 0), **kw) == (0.5, 1)
    assert pedestrian_step(0.0, 1, ped_xy=(0, 0), **kw) == (0.5, 1)


def test_pedestrian_yields_only_to_robot_ahead():
    kw = dict(low=-4, high=4, speed=0.5, axis='x', yield_distance=0.9)
    assert pedestrian_step(0, 1, ped_xy=(0, 0), robot_xy=(0.6, 0.2), yield_to_robot=True, **kw) == (0.0, 1)
    assert pedestrian_step(0, 1, ped_xy=(0, 0), robot_xy=(-0.6, 0), yield_to_robot=True, **kw) == (0.5, 1)  # behind
    assert pedestrian_step(0, 1, ped_xy=(0, 0), robot_xy=(0.6, 0), yield_to_robot=False, **kw) == (0.5, 1)


def test_ground_truth_map_is_up_to_date(tmp_path):
    subprocess.run([sys.executable, str(PKG / 'scripts' / 'generate_world.py'), '--map', str(tmp_path)], check=True)
    nav_maps = PKG.parent / 'cuecordia_navigation' / 'maps'
    for f in ('cuecordia_home.pgm', 'cuecordia_home.yaml'):
        assert (tmp_path / f).read_bytes() == (nav_maps / f).read_bytes(), f'{f} is stale; regenerate it'
