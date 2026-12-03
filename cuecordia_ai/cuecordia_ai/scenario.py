"""Run a replayable scenario end to end: synthetic landmarks -> perception -> fusion."""
import math
import pathlib
from typing import Dict, List, Optional

import yaml

from cuecordia_ai import fusion, gesture as gesture_mod, head_pose, speech as speech_mod
from cuecordia_ai.types import GestureObservation, HeadPoseObservation, Pose2D, SpeechObservation
from cuecordia_ai.world import Location, facing, relative_bearing

GESTURE_TYPES = {'point': None, 'stop': 'stop', 'come_here': 'come_here',
                 'move_forward': 'move_forward', 'move_backward': 'move_backward'}


def load_scenarios(path: Optional[pathlib.Path] = None) -> List[dict]:
    with open(path or pathlib.Path(__file__).with_name('scenarios.yaml')) as f:
        return yaml.safe_load(f)['scenarios']


def poses(sc: dict):
    rx, ry, ryaw = sc['robot']
    robot = Pose2D(rx, ry, math.radians(ryaw))
    hx, hy = sc['human']
    human = Pose2D(hx, hy, facing((hx, hy), (rx, ry)))
    return human, robot


def direction(spec: dict, locs: Dict[str, Location], human: Pose2D, angle_key: str) -> float:
    """Human-relative angle (rad) from {toward: location} or {<angle_key>: degrees}."""
    if 'toward' in spec:
        return relative_bearing(human, locs[spec['toward']].point)
    return math.radians(spec[angle_key])


def observe(sc: dict, locs: Dict[str, Location], cfg: dict):
    human, robot = poses(sc)
    sp = (speech_mod.parse(sc['speech']['text'], locs, cfg, sc['speech'].get('confidence', 1.0))
          if 'speech' in sc else SpeechObservation())
    ge = GestureObservation()
    if 'gesture' in sc:
        g = sc['gesture']
        if g['type'] not in GESTURE_TYPES:
            raise ValueError(f"{sc['id']}: unknown gesture type {g['type']}")
        if g['type'] == 'point':
            a = direction(g, locs, human, 'angle_deg') + math.radians(g.get('noise_deg', 0.0))
            lm = gesture_mod.synthetic_hand('point_left' if a > 0 else 'point_right', a)
        else:
            lm = gesture_mod.synthetic_hand(GESTURE_TYPES[g['type']])
        ge = gesture_mod.classify(lm, cfg, g.get('score', 0.95))
    hp = HeadPoseObservation()
    if 'head' in sc:
        h = sc['head']
        hp = head_pose.estimate(head_pose.synthetic_face(direction(h, locs, human, 'yaw_deg')), cfg, h.get('score', 0.95))
    return sp, ge, hp, human, robot


def run(sc: dict, locs: Dict[str, Location], cfg: dict) -> dict:
    sp, ge, hp, human, robot = observe(sc, locs, cfg)
    est = fusion.fuse(sp, ge, hp, locs, human, robot, cfg)
    return {'speech': sp.to_dict(), 'gesture': ge.to_dict(), 'head': hp.to_dict(), 'estimate': est.to_dict()}
