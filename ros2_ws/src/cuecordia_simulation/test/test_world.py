"""Static checks on the generated world and the semantic location map."""
import math
import pathlib
import subprocess
import sys
import xml.etree.ElementTree as ET

import yaml

from cuecordia_simulation.pedestrian_driver import gap_to_robot, pedestrian_step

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


def test_no_destination_lies_in_a_pedestrian_sweep():
    """A robot parked at a destination must not stand where a pedestrian box walks."""
    p = yaml.safe_load((PKG / 'config' / 'pedestrians.yaml').read_text())['pedestrian_driver']['ros__parameters']
    world = {m.get('name'): m for m in ET.parse(PKG / 'worlds' / 'cuecordia_home.sdf').getroot().iter('model')}
    locs = yaml.safe_load((PKG / 'config' / 'locations.yaml').read_text())['locations']
    for name, axis, lo, hi in zip(p['names'], p['axes'], p['lows'], p['highs']):
        x, y = map(float, world[name].findtext('pose').split()[:2])
        hx, hy = map(lambda v: float(v) / 2, world[name].find('.//collision/geometry/box/size').text.split()[:2])
        xs, ys = ((lo - hx, hi + hx), (y - hy, y + hy)) if axis == 'x' else ((x - hx, x + hx), (lo - hy, hi + hy))
        for loc, v in locs.items():
            px, py = v['pose'][:2]
            dx, dy = max(xs[0] - px, px - xs[1], 0), max(ys[0] - py, py - ys[1], 0)
            assert math.hypot(dx, dy) > ROBOT_RADIUS + 0.1, f'{loc} is in the path of {name}'


def test_world_has_required_rooms_furniture_and_pedestrians():
    names = {m.get('name') for m in ET.parse(PKG / 'worlds' / 'cuecordia_home.sdf').getroot().iter('model')}
    assert {'table_left', 'table_right', 'sofa', 'kitchen_counter', 'meeting_table'} <= names
    assert {'pedestrian_1', 'pedestrian_2'} <= names


KW = dict(low=-4, high=4, line=0.0, speed=0.5, robot_xy=None, axis='x', yield_to_robot=True, yield_distance=0.9)


def _step(pose, heading, **kw):
    """pedestrian_step with KW defaults, velocities rounded for comparison."""
    v, h = pedestrian_step(pose, heading, **{**KW, **kw})
    return tuple(round(c, 6) + 0.0 for c in v), h


def test_pedestrian_turns_around_at_waypoints():
    assert _step((4.1, 0, 0), 1) == ((-0.5, 0, 0), -1)
    assert _step((-4.1, 0, 0), -1) == ((0.5, 0, 0), 1)
    assert _step((0, 0, 0), 1) == ((0.5, 0, 0), 1)


def test_pedestrian_yields_only_to_robot_ahead():
    assert _step((0, 0, 0), 1, robot_xy=(0.6, 0.2)) == ((0, 0, 0), 1)
    assert _step((0, 0, 0), 1, robot_xy=(-0.6, 0)) == ((0.5, 0, 0), 1)  # behind
    assert _step((0, 0, 0), 1, robot_xy=(0.6, 0), yield_to_robot=False) == ((0.5, 0, 0), 1)


def test_pedestrian_steers_back_onto_its_line_and_heading():
    (vx, vy, wz), _ = _step((0, 0.1, 0), 1)
    assert vx == 0.5 and vy < 0 and wz == 0
    (vx, vy, wz), _ = _step((0, 0, 0.1), 1)
    assert wz < 0
    # y-axis walker off its line in x
    (vx, vy, wz), _ = _step((4.6, 2.0, 0), 1, axis='y', line=4.5, low=1.6, high=3.0)
    assert vx < 0 and vy == 0.5


def test_pedestrian_velocity_is_in_its_body_frame():
    # Gazebo's VelocityControl takes body-frame velocities (checked: yaw +90 deg, linear.x moves +y).
    (vx, vy, _), _ = _step((0, 0, math.pi / 2), 1)
    assert abs(vx) < 1e-9 and vy == -0.5


def test_non_yielding_pedestrian_turns_back_on_contact_only_when_robot_is_ahead():
    kw = dict(yield_to_robot=False)
    # box half-length 0.2 + robot radius 0.2: centres 0.43 apart is a 3 cm gap
    assert _step((0, 0, 0), 1, robot_xy=(0.43, 0), **kw) == ((-0.5, 0, 0), -1)
    assert _step((0, 0, 0), 1, robot_xy=(0.6, 0), **kw) == ((0.5, 0, 0), 1)     # not touching yet
    assert _step((0, 0, 0), 1, robot_xy=(-0.43, 0), **kw) == ((0.5, 0, 0), 1)   # robot at its back: walk on
    assert _step((0, 0, 0), 1, robot_xy=(0.1, 0.37), **kw)[1] == -1            # side contact, robot's centre ahead
    assert _step((0, 0, 0), -1, robot_xy=(0.1, 0.37), **kw)[1] == -1           # after turning it is behind: no flip back


def test_non_yielding_pedestrian_never_pushes_a_stopped_robot():
    """Kinematic run: walk into a robot standing on the line, many times, without overlapping it."""
    pose, heading, robot, flips, min_gap = [-3.0, 0.0, 0.0], 1, (1.0, 0.0), 0, 9.0
    for _ in range(4000):  # 200 s at 20 Hz
        (vx, vy, wz), new = pedestrian_step(tuple(pose), heading, **{**KW, 'yield_to_robot': False, 'robot_xy': robot})
        flips += new != heading
        heading = new
        pose[0] += vx * 0.05
        pose[1] += vy * 0.05
        min_gap = min(min_gap, gap_to_robot(tuple(pose), robot))
    assert min_gap > 0, 'pedestrian overlapped the robot'
    assert flips > 10, 'pedestrian stopped walking back and forth'


def test_ground_truth_map_is_up_to_date(tmp_path):
    subprocess.run([sys.executable, str(PKG / 'scripts' / 'generate_world.py'), '--map', str(tmp_path)], check=True)
    nav_maps = PKG.parent / 'cuecordia_navigation' / 'maps'
    for f in ('cuecordia_home.pgm', 'cuecordia_home.yaml'):
        assert (tmp_path / f).read_bytes() == (nav_maps / f).read_bytes(), f'{f} is stale; regenerate it'
