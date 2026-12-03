"""Static hand-gesture classification from 21 hand landmarks (MediaPipe Hands layout).

Input: landmarks as (x, y, z) in image-normalised coordinates of an UNMIRRORED camera that faces the
person (x right, y down, z away from the camera, same scale as x). The person's left therefore
appears at image +x.

Vocabulary (chosen so each is recognisable from a single frame):
  stop           open palm, four fingers up
  point_left/right  only the index finger out, roughly horizontal
  move_forward   index finger pointing up
  move_backward  index finger pointing down
  come_here      index + middle finger out (V)
  none           anything else
Confidence is the weakest finger-state margin times the detector's own score.
"""
import math
from typing import Sequence, Tuple

from cuecordia_ai.types import GestureObservation

WRIST = 0
THUMB = (2, 3, 4)                 # mcp, ip, tip
FINGERS = {'index': (5, 6, 8), 'middle': (9, 10, 12), 'ring': (13, 14, 16), 'pinky': (17, 18, 20)}  # mcp, pip, tip

Point = Tuple[float, float, float]


def _d(a: Point, b: Point) -> float:
    return math.dist(a, b)


def finger_ratios(lm: Sequence[Point]) -> dict:
    """dist(wrist, tip) / dist(wrist, pip): about 1.4 when extended, below 1.0 when curled."""
    return {name: _d(lm[WRIST], lm[tip]) / max(_d(lm[WRIST], lm[pip]), 1e-9) for name, (_, pip, tip) in FINGERS.items()}


def _margin_extended(r: float, cfg: dict) -> float:
    return max(0.0, min(1.0, (r - cfg['curled_ratio']) / cfg['margin_width']))


def _margin_curled(r: float, cfg: dict) -> float:
    return max(0.0, min(1.0, (cfg['extended_ratio'] - r) / cfg['margin_width']))


def classify(lm: Sequence[Point], cfg: dict, detector_score: float = 1.0) -> GestureObservation:
    if lm is None or len(lm) != 21:
        return GestureObservation()
    g = cfg['gesture']
    r = finger_ratios(lm)
    ext = {k: v >= g['extended_ratio'] for k, v in r.items()}
    cur = {k: v <= g['curled_ratio'] for k, v in r.items()}

    def conf(extended: Sequence[str], curled: Sequence[str]) -> float:
        m = [_margin_extended(r[f], g) for f in extended] + [_margin_curled(r[f], g) for f in curled]
        return round(min(m) * detector_score, 4) if m else 0.0

    obs = GestureObservation(available=True)
    if all(ext.values()):
        up = lm[FINGERS['middle'][0]][1] < lm[WRIST][1]       # fingers above the wrist (y down)
        if up:
            obs.gesture, obs.confidence = 'stop', conf(list(FINGERS), [])
        return obs
    if ext['index'] and ext['middle'] and cur['ring'] and cur['pinky']:
        obs.gesture, obs.confidence = 'come_here', conf(['index', 'middle'], ['ring', 'pinky'])
        return obs
    if ext['index'] and cur['middle'] and cur['ring'] and cur['pinky']:
        mcp, tip = lm[FINGERS['index'][0]], lm[FINGERS['index'][2]]
        vx, vy, vz = tip[0] - mcp[0], tip[1] - mcp[1], tip[2] - mcp[2]
        c = conf(['index'], ['middle', 'ring', 'pinky'])
        horizontal = math.hypot(vx, vz)
        if horizontal >= abs(vy):
            # Human frame: forward = towards the camera (-z), left = image +x.
            angle = math.atan2(vx, -vz)
            obs.gesture = 'point_left' if angle > 0 else 'point_right'
            obs.pointing_angle = round(angle, 6)
            # A finger aimed straight at the camera is foreshortened and its direction unreliable.
            obs.confidence = round(c * min(1.0, horizontal / max(math.hypot(vx, vy, vz), 1e-9) * 1.2), 4)
        else:
            obs.gesture = 'move_forward' if vy < 0 else 'move_backward'
            obs.confidence = c
        return obs
    return obs


def synthetic_hand(gesture: str, angle: float = 0.0, scale: float = 0.1,
                   origin: Point = (0.5, 0.6, 0.0)) -> list:
    """Plausible landmarks for a gesture (tests, dataset generation, web fixtures).

    The hand is built palm-flat with fingers along a local "up" axis, then the whole hand is aimed:
    up for stop/come_here/move_forward, down for move_backward, and horizontally at `angle`
    (rad, + = person's left) for point_left/point_right, like a real pointing arm.
    """
    if gesture in ('point_left', 'point_right'):
        u = (math.sin(angle), 0.0, -math.cos(angle))     # person's left = image +x, forward = -z
        v = (0.0, 1.0, 0.0)                              # across the palm (thumb side up/down)
    elif gesture == 'move_backward':
        u, v = (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)
    else:
        u, v = (0.0, -1.0, 0.0), (1.0, 0.0, 0.0)
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])  # palm normal

    def at(a: float, b: float, c: float = 0.0) -> Point:
        """a along the fingers, b across the palm, c out of the palm; in units of `scale`."""
        return tuple(origin[k] + (a * u[k] + b * v[k] + c * n[k]) * scale for k in range(3))

    extended = {'stop': set(FINGERS), 'come_here': {'index', 'middle'}, 'move_forward': {'index'},
                'move_backward': {'index'}, 'point_left': {'index'}, 'point_right': {'index'},
                'none': set()}[gesture]
    across = {'index': -0.3, 'middle': -0.1, 'ring': 0.1, 'pinky': 0.3}
    lm = [at(0, 0)] * 21
    for name, (mcp, pip, tip) in FINGERS.items():
        b = across[name]
        lm[mcp] = at(0.9, b)
        if name in extended:
            lm[pip], lm[pip + 1], lm[tip] = at(1.3, b), at(1.55, b), at(1.8, b)
        else:  # curled into the palm: tip ends closer to the wrist than the pip joint
            lm[pip], lm[pip + 1], lm[tip] = at(1.15, b, 0.2), at(1.0, b, 0.35), at(0.8, b, 0.3)
    lm[1], lm[2], lm[3], lm[4] = at(0.2, -0.3), at(0.4, -0.5), at(0.6, -0.6), at(0.75, -0.65)
    return lm
