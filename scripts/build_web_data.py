#!/usr/bin/env python3
"""Export everything the web demo shares with the Python reference implementation.

  .venv/bin/python scripts/build_web_data.py

Writes web/data/{world,config,scenarios}.json (shipped with the site) and
web/tests/fixtures.json (Python outputs the JavaScript port must reproduce; see web/tests/).
Deterministic: fixed seed, sorted keys.
"""
import importlib.util
import json
import math
import pathlib
import random

import yaml

from cuecordia_ai import fusion, gesture, head_pose, speech
from cuecordia_ai.scenario import load_scenarios, run
from cuecordia_ai.types import GestureObservation, HeadPoseObservation, Pose2D, SpeechObservation
from cuecordia_ai.world import DEFAULT_LOCATIONS, facing, load_config, load_locations

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / 'web'


def _world_layout():
    path = ROOT / 'ros2_ws' / 'src' / 'cuecordia_simulation' / 'scripts' / 'generate_world.py'
    spec = importlib.util.spec_from_file_location('generate_world', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def world_json() -> dict:
    gw = _world_layout()
    raw = yaml.safe_load(DEFAULT_LOCATIONS.read_text())
    locs = load_locations()
    walls = [{'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2} for x1, y1, x2, y2 in gw.WALLS]
    furniture = [{'name': n, 'x': x, 'y': y, 'w': sx, 'h': sy} for n, (x, y, sx, sy, _, _) in gw.FURNITURE.items()]
    peds_cfg = yaml.safe_load((ROOT / 'ros2_ws/src/cuecordia_simulation/config/pedestrians.yaml').read_text())
    p = peds_cfg['pedestrian_driver']['ros__parameters']
    pedestrians = [{'name': n, 'x': gw.PEDESTRIANS[n][0], 'y': gw.PEDESTRIANS[n][1], 'axis': a, 'low': lo, 'high': hi,
                    'speed': s} for n, a, lo, hi, s in zip(p['names'], p['axes'], p['lows'], p['highs'], p['speeds'])]
    return {
        'bounds': {'xmin': -6.0, 'xmax': 6.0, 'ymin': -4.0, 'ymax': 4.0},
        'wall_thickness': gw.WALL_T,
        'walls': walls,
        'furniture': furniture,
        'pedestrians': pedestrians,
        'yield_distance': p['yield_distance'],
        'robot_radius': 0.2,
        'spawn': raw['spawn'],
        'rooms': [{'name': 'Living room', 'x': -2.3, 'y': 3.65}, {'name': 'Kitchen', 'x': 1.4, 'y': 1.5},
                  {'name': 'Corridor', 'x': 2.6, 'y': -0.55}, {'name': 'Meeting room', 'x': 3.5, 'y': -1.45},
                  {'name': 'Lobby', 'x': -2.6, 'y': -3.55}],
        'locations': [{'key': l.key, 'label': l.label, 'category': l.category, 'room': l.room,
                       'pose': list(l.pose), 'point': list(l.point), 'aliases': list(l.aliases)}
                      for l in locs.values()],
    }


def results_json() -> dict:
    """Measured navigation results (experiments/results/navigation), so the site never hand-copies numbers."""
    nav = ROOT / 'experiments' / 'results' / 'navigation'
    runs = []
    for name, pattern, label in (
            ('yielding', 'trials_ped/yielding_seed*.json', 'Known map, pedestrians give way (5 tours)'),
            ('non_yielding', 'trials_pause/non_yielding_seed*.json', "Known map, pedestrians don't give way (5 tours)"),
            ('slam_tour', 'trials_ped/slam_tour*.json', 'Mapping as it goes (SLAM), pedestrians give way (5 tours)')):
        trials = [t for p in sorted(nav.glob(pattern)) for t in json.loads(p.read_text())['trials']]
        # reached means Nav2 said so AND the true position agrees: after a shove its own estimate can be metres off
        reached = [t for t in trials if t['success'] and t['final_error_m'] <= 0.5]
        runs.append({'id': name, 'label': label, 'goals': len(trials), 'reached': len(reached),
                     'collisions': sum(t['min_clearance'] < 0.21 for t in trials),
                     'recoveries': sum(t['recoveries'] for t in trials),
                     'mean_path_ratio': sum(t['path_m'] / t['straight_m'] for t in reached) / len(reached)})
    spec = importlib.util.spec_from_file_location(
        'map_metrics', ROOT / 'ros2_ws/src/cuecordia_navigation/cuecordia_navigation/map_metrics.py')
    mm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mm)
    truth, res, origin = mm.load_map(str(ROOT / 'ros2_ws/src/cuecordia_navigation/maps/cuecordia_home.yaml'))
    test, tres, torigin = mm.load_map(str(nav / 'slam_map.yaml'))
    spawn = yaml.safe_load(DEFAULT_LOCATIONS.read_text())['spawn']
    torigin = (torigin[0] + spawn['x'], torigin[1] + spawn['y'])
    slam = mm.compare(mm.resample(test, tres, torigin, truth.shape, res, origin), truth, res)
    return {'navigation': runs, 'slam_map': {k: round(v, 3) for k, v in slam.items()}, 'fusion': fusion_json()}


def fusion_json() -> dict:
    """The rule-based rows of experiments/results/fusion, as fractions of all test scenes."""
    data = json.loads((ROOT / 'experiments' / 'results' / 'fusion' / 'results.json').read_text())
    s = {name: subsets['all'] for name, subsets in data['summary'].items()}
    keys = ('accuracy', 'wrong_if_always_acting', 'wrong_action', 'asks')
    rows = [{'label': label} | {k: s[name][k][0] for k in keys}
            for name, label in (('A speech only', 'Speech only'), ('B pointing only', 'Pointing only'),
                                ('C speech + pointing', 'Speech and pointing'),
                                ('D all three, rules', 'Speech, pointing and gaze'))]
    robot = s["robot's full policy (D + checks)"]
    return {'test_scenes': data['setup']['seeds'] * data['setup']['test_scenes'], 'rows': rows,
            'robot': {k: robot[k][0] for k in ('wrong_action', 'asks')}}


def obs_from(d: dict, cls):
    d = {k: (math.nan if v is None else v) for k, v in d.items()}
    return cls(**d)


def fixtures(locs, cfg) -> dict:
    rng = random.Random(7)
    phrases = ['go to the kitchen', 'Take me to the conference room!', 'go to the nearest table', 'closest table please',
               'go to the table on the left', 'the right table', 'go to that table', 'go over there', 'stop',
               'no, stop going there', 'come here', 'come back', 'go home', 'move forward', 'back up', 'go to the kitchn',
               'go to the kitchen table', 'head to the dining table', 'visit the lounge', 'make me a sandwich',
               'go to the meeting tabel', 'find a room', 'go to the hallway', 'freeze', 'go forward',
               "don't move", 'drive to the coffee table', 'go to the west table', 'East table.', '', 'tabel',
               'we ate in the kitchen yesterday', 'I might go home early', 'my laptop is on the east table']
    out = {'speech': [], 'gesture': [], 'head': [], 'fusion': []}
    negated = ["don't go to the kitchen", 'do not go to the west table', 'never come here', 'dont go back',
               "you can't move forward", "won't you go home", "don't go, stop", 'not the kitchen table',
               'avoid the kitchen', 'except the kitchen', 'anywhere but the kitchen', 'cant go home', 'we wont go home']
    for text in phrases + negated:
        for asr in (1.0, 0.62):
            out['speech'].append({'text': text, 'asr': asr, 'expected': speech.parse(text, locs, cfg, asr).to_dict()})
    # every listed phrase of every other language, alone and inside a negated or place-naming sentence
    for lang, words in speech.LANGUAGES.items():
        if lang == 'en':
            continue
        listed = [p for v in words.values() if isinstance(v, list) for p in v]
        listed += [p for group in ('qualifiers', 'categories', 'places') for ps in words[group].values() for p in ps]
        kitchen, no = words['places']['kitchen'][0], words['negation'][0]
        for text in listed + [f'{no} {kitchen}', f'{words["go_verbs"][0]} {words["categories"]["table"][0]} '
                              f'{words["qualifiers"]["nearest"][0]}', 'stop', 'purple monkey', '']:
            out['speech'].append({'text': text, 'lang': lang, 'asr': 0.8,
                                  'expected': speech.parse(text, locs, cfg, 0.8, lang).to_dict()})
    # sentences a review found misread, in the language the page would detect for them
    spec = importlib.util.spec_from_file_location('talk', ROOT / 'cuecordia_ai/tests/test_everyday_talk.py')
    talk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(talk)
    for picked, text in talk.BACK_TO_A_PLACE + talk.NOT_A_REQUEST + talk.STOPS:
        lang = speech.detect_language(text, locs, picked)
        out['speech'].append({'text': text, 'lang': lang, 'asr': 0.8,
                              'expected': speech.parse(text, locs, cfg, 0.8, lang).to_dict()})

    # plain commands against places merely mentioned
    spec = importlib.util.spec_from_file_location('mention', ROOT / 'cuecordia_ai/tests/test_mention.py')
    mention = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mention)
    mentioned = [(c['text'], 'en') for c in json.loads((ROOT / 'experiments/mention/cases.json').read_text())['new']]
    for text, lang in mentioned + [(t, l) for l, t in mention.PLAIN + mention.MENTIONS + mention.TWO_PLACES] \
            + [(t, 'en') for t, _ in mention.ONE_PLACE]:
        out['speech'].append({'text': text, 'lang': lang, 'asr': 1.0,
                              'expected': speech.parse(text, locs, cfg, 1.0, lang).to_dict()})

    # a table asked for by its room, with the fusion that settles which one
    spec = importlib.util.spec_from_file_location('tables', ROOT / 'cuecordia_ai/tests/test_table_in_a_room.py')
    tables = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tables)
    sided = [('en', f'go to the {side} table in the living room') for side in ('left', 'right', 'nearest')]
    sequences = [('en', t) for t in tables.SEQUENCES]
    for lang, text, *_ in tables.ONE_TABLE + tables.TWO_TABLES + tables.NO_TABLE + sided + sequences:
        sp = speech.parse(text, locs, cfg, 1.0, lang)
        out['speech'].append({'text': text, 'lang': lang, 'asr': 1.0, 'expected': sp.to_dict()})
        human, robot = tables.HUMAN, tables.ROBOT
        ge, hp = GestureObservation(), HeadPoseObservation()
        out['fusion'].append({'speech': sp.to_dict(), 'gesture': ge.to_dict(), 'head': hp.to_dict(),
                              'human': [human.x, human.y, human.heading], 'robot': [robot.x, robot.y, robot.heading],
                              'expected': fusion.fuse(sp, ge, hp, locs, human, robot, cfg).to_dict()})

    samples = [c['text'] for c in out['speech'] if c['text']] + ['Đi tới bếp', 'no, go to the kitchen', 'va à la cuisine',
                                                                've a la cocina', 'avance', 'purple monkey']
    out['detect'] = [{'text': t, 'preferred': p, 'expected': speech.detect_language(t, locs, p)}
                     for t in dict.fromkeys(samples) for p in ('en', 'fr')]

    kinds = ['stop', 'come_here', 'move_forward', 'move_backward', 'none', 'point_left', 'point_right']
    for i in range(140):
        g = kinds[i % len(kinds)]
        ang = math.radians(rng.uniform(5, 175)) * (1 if g == 'point_left' else -1)
        lm = gesture.synthetic_hand(g, ang, scale=rng.uniform(0.05, 0.2))
        noise = rng.choice([0.0, 0.002, 0.01])
        lm = [[round(c + rng.gauss(0, noise), 6) for c in p] for p in lm]
        score = round(rng.uniform(0.5, 1.0), 3)
        out['gesture'].append({'landmarks': lm, 'score': score, 'expected': gesture.classify(lm, cfg, score).to_dict()})

    for _ in range(80):
        pts = head_pose.synthetic_face(math.radians(rng.uniform(-80, 80)), math.radians(rng.uniform(-30, 30)),
                                       scale=rng.uniform(0.05, 0.3))
        pts = {k: [round(v[0] + rng.gauss(0, 0.001), 6), round(v[1] + rng.gauss(0, 0.001), 6)] for k, v in pts.items()}
        score = round(rng.uniform(0.5, 1.0), 3)
        out['head'].append({'points': pts, 'score': score, 'expected': head_pose.estimate(pts, cfg, score).to_dict()})

    spots = [(-4.0, -1.4), (-3.0, 3.2), (-1.2, 2.9), (2.5, 0.0), (0.5, -0.3), (3.0, 3.0), (2.0, -2.0), (-5.0, 0.0)]
    robots = [(-4.5, -2.5, 0.0), (-3.0, 0.3, 90.0), (0.0, 0.0, 0.0), (-1.5, 0.0, 180.0), (4.0, 0.0, -90.0)]
    for _ in range(400):
        hx, hy = rng.choice(spots)
        rx, ry, ryaw = rng.choice(robots)
        human, robot = Pose2D(hx, hy, facing((hx, hy), (rx, ry))), Pose2D(rx, ry, math.radians(ryaw))
        sp = speech.parse(rng.choice(phrases), locs, cfg, round(rng.uniform(0.2, 1.0), 3)) if rng.random() < 0.8 else SpeechObservation()
        r = rng.random()
        if r < 0.3:
            ge = GestureObservation()
        elif r < 0.75:
            a = rng.uniform(-math.pi, math.pi)
            ge = GestureObservation(True, 'point_left' if a > 0 else 'point_right', a, round(rng.uniform(0.2, 1.0), 3))
        else:
            ge = GestureObservation(True, rng.choice(['stop', 'come_here', 'move_forward', 'move_backward', 'none']),
                                    math.nan, round(rng.uniform(0.2, 1.0), 3))
        hp = (HeadPoseObservation(True, rng.uniform(-1.4, 1.4), 0.0, round(rng.uniform(0.0, 1.0), 3))
              if rng.random() < 0.5 else HeadPoseObservation())
        est = fusion.fuse(sp, ge, hp, locs, human, robot, cfg)
        out['fusion'].append({'speech': sp.to_dict(), 'gesture': ge.to_dict(), 'head': hp.to_dict(),
                              'human': [human.x, human.y, human.heading], 'robot': [robot.x, robot.y, robot.heading],
                              'expected': est.to_dict()})
    return out


def main() -> None:
    locs, cfg = load_locations(), load_config()
    scenarios = []
    for sc in load_scenarios():
        result = run(sc, locs, cfg)
        scenarios.append({k: sc[k] for k in ('id', 'title', 'story', 'human', 'robot')}
                         | {k: sc[k] for k in ('speech', 'gesture', 'head') if k in sc}
                         | {'observed': {k: result[k] for k in ('speech', 'gesture', 'head')},
                            'expected': result['estimate']})
    dump = lambda obj, path: path.write_text(json.dumps(obj, indent=1, sort_keys=True) + '\n')  # noqa: E731
    (WEB / 'data').mkdir(parents=True, exist_ok=True)
    (WEB / 'tests').mkdir(parents=True, exist_ok=True)
    dump(world_json(), WEB / 'data' / 'world.json')
    # not sorted: the order of qualifiers and categories decides which wins
    (WEB / 'data' / 'config.json').write_text(
        json.dumps(cfg | {'languages': speech.LANGUAGES}, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    dump(scenarios, WEB / 'data' / 'scenarios.json')
    dump(results_json(), WEB / 'data' / 'results.json')
    fx = fixtures(locs, cfg)
    dump(fx, WEB / 'tests' / 'fixtures.json')
    counts = {k: len(v) for k, v in fx.items()}
    decisions = {}
    for f in fx['fusion']:
        decisions[f['expected']['decision']] = decisions.get(f['expected']['decision'], 0) + 1
    print(f'wrote web/data (world, config, {len(scenarios)} scenarios) and fixtures {counts}; fusion decisions {decisions}')


if __name__ == '__main__':
    main()
