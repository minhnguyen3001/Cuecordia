"""Seeded synthetic "go somewhere" scenes for the fusion study (Phase 4).

  python -m cuecordia_ai.dataset --seed 0 --n 2000        # -> datasets/scenes_seed0.jsonl

A scene has an intended destination and what the sensors would report, produced by the real perception
code: words through speech.parse, synthetic hand and face landmarks through the gesture and head-pose
estimators. ASSUMPTIONS below are invented, not measured from people; every result depends on them.
Walls are ignored, as in fusion. They were fixed before the study ran and are not tuned to any model.
"""
import argparse
import json
import math
import pathlib
import random
from dataclasses import dataclass
from typing import Dict, List

from cuecordia_ai import gesture as gesture_mod, head_pose, speech as speech_mod
from cuecordia_ai.types import GestureObservation, HeadPoseObservation, Pose2D, SpeechObservation
from cuecordia_ai.world import Location, facing, load_config, load_locations, relative_bearing

ASSUMPTIONS = {
    'p_speech': 0.9, 'p_point': 0.6, 'p_face': 0.7,    # sensor produced something (never both speech and point absent)
    'p_named': 0.55, 'p_category': 0.30,               # otherwise "go over there"
    'p_speech_wrong': 0.08,                            # misheard or misspoken: the words mean another place
    'p_misspelt': 0.05,                                # transcript drops one letter
    'asr_conf_right': (0.45, 1.0), 'asr_conf_wrong': (0.35, 0.9),   # overlapping on purpose
    'p_point_wrong': 0.08,                             # points at another place
    'point_sigma_deg': (3.0, 20.0),                    # per-scene aiming error
    'p_gaze_target': 0.55, 'p_gaze_robot': 0.30,       # otherwise looking at some other place
    'gaze_sigma_deg': 15.0, 'robot_gaze_sigma_deg': 5.0, 'max_head_yaw_deg': 75.0,
    'detector_score': (0.6, 1.0),                      # image quality; sets landmark noise, not aiming error
    'hand_noise_per_score_loss': 0.02, 'face_noise_per_score_loss': 0.01,    # hand and face are 0.1 wide
}
AREA = (-5.5, 5.5, -3.5, 3.5)    # x0, x1, y0, y1 inside the outer walls


@dataclass
class Scene:
    target: str
    human: Pose2D
    robot: Pose2D
    speech: SpeechObservation
    gesture: GestureObservation
    head: HeadPoseObservation
    speech_wrong: bool = False
    point_wrong: bool = False


def to_record(s: Scene) -> dict:
    return {'target': s.target, 'human': [s.human.x, s.human.y, s.human.heading],
            'robot': [s.robot.x, s.robot.y, s.robot.heading], 'speech': s.speech.to_dict(),
            'gesture': s.gesture.to_dict(), 'head': s.head.to_dict(),
            'speech_wrong': s.speech_wrong, 'point_wrong': s.point_wrong}


def _spot(rng: random.Random, away_from, distance: float):
    while True:
        p = (rng.uniform(AREA[0], AREA[1]), rng.uniform(AREA[2], AREA[3]))
        if math.dist(p, away_from) >= distance:
            return p


def _other(rng: random.Random, locs: Dict[str, Location], key: str) -> str:
    return rng.choice([k for k in locs if k != key])


def _category_forms(key: str, locs: Dict[str, Location], human: Pose2D) -> List[str]:
    """Phrases that describe `key` without naming it, true from where the person stands."""
    loc = locs[key]
    if loc.category not in speech_mod.CATEGORIES:
        return []
    side = 'left' if relative_bearing(human, loc.point) > 0 else 'right'
    forms = [f'go to that {loc.category}', f'go to the {loc.category} on the {side}']
    members = [k for k in locs if locs[k].category == loc.category]
    if key == min(members, key=lambda k: math.dist((human.x, human.y), locs[k].point)):
        forms.append(f'go to the nearest {loc.category}')
    return forms


def _utterance(rng: random.Random, meant: str, locs: Dict[str, Location], human: Pose2D) -> str:
    """A truthful way of asking for `meant` from where the person stands."""
    a = ASSUMPTIONS
    r = rng.random()
    if r >= a['p_named'] + a['p_category']:
        return 'go over there'
    forms = _category_forms(meant, locs, human)
    if r >= a['p_named'] and forms:
        return rng.choice(forms)
    alias = rng.choice(locs[meant].aliases)
    if rng.random() < a['p_misspelt']:
        i = rng.randrange(len(alias))
        alias = alias[:i] + alias[i + 1:]
    return f'go to the {alias}'


def _scene(rng: random.Random, locs: Dict[str, Location], cfg: dict) -> Scene:
    a = ASSUMPTIONS
    target = rng.choice(list(locs))
    hx, hy = _spot(rng, locs[target].point, 0.8)
    rx, ry = _spot(rng, (hx, hy), 0.5)
    human = Pose2D(hx, hy, facing((hx, hy), (rx, ry)))
    robot = Pose2D(rx, ry, rng.uniform(-math.pi, math.pi))
    has_speech = has_point = False
    while not (has_speech or has_point):
        has_speech, has_point = rng.random() < a['p_speech'], rng.random() < a['p_point']
    s = Scene(target, human, robot, SpeechObservation(), GestureObservation(), HeadPoseObservation())

    if has_speech:
        s.speech_wrong = rng.random() < a['p_speech_wrong']
        meant = _other(rng, locs, target) if s.speech_wrong else target
        text = _utterance(rng, meant, locs, human)
        s.speech_wrong &= text != 'go over there'      # names nothing, so it cannot mislead
        conf = rng.uniform(*a['asr_conf_wrong' if s.speech_wrong else 'asr_conf_right'])
        s.speech = speech_mod.parse(text, locs, cfg, conf)
        # The label follows what was heard: a lost letter can turn "kitchen table" into the kitchen,
        # and a vague phrase picked for another place may still fit the intended one.
        if s.speech.target in locs:
            s.speech_wrong = s.speech.target != target
        else:
            s.speech_wrong &= s.speech.action == 'go_to' and text not in _category_forms(target, locs, human)

    if has_point:
        s.point_wrong = rng.random() < a['p_point_wrong']
        aim_at = _other(rng, locs, target) if s.point_wrong else target
        angle = relative_bearing(human, locs[aim_at].point) + math.radians(rng.gauss(0, rng.uniform(*a['point_sigma_deg'])))
        angle = math.atan2(math.sin(angle), math.cos(angle))
        score = rng.uniform(*a['detector_score'])
        sd = a['hand_noise_per_score_loss'] * (1 - score)
        lm = gesture_mod.synthetic_hand('point_left' if angle > 0 else 'point_right', angle)
        s.gesture = gesture_mod.classify([[c + rng.gauss(0, sd) for c in p] for p in lm], cfg, score)

    if rng.random() < a['p_face']:
        r = rng.random()
        if r < a['p_gaze_target']:
            yaw = relative_bearing(human, locs[target].point) + math.radians(rng.gauss(0, a['gaze_sigma_deg']))
        elif r < a['p_gaze_target'] + a['p_gaze_robot']:
            yaw = math.radians(rng.gauss(0, a['robot_gaze_sigma_deg']))
        else:
            yaw = relative_bearing(human, locs[_other(rng, locs, target)].point)
        limit = math.radians(a['max_head_yaw_deg'])
        yaw = max(-limit, min(limit, math.atan2(math.sin(yaw), math.cos(yaw))))
        score = rng.uniform(*a['detector_score'])
        sd = a['face_noise_per_score_loss'] * (1 - score)
        pts = {k: (u + rng.gauss(0, sd), v + rng.gauss(0, sd)) for k, (u, v) in head_pose.synthetic_face(yaw).items()}
        s.head = head_pose.estimate(pts, cfg, score)
    return s


def sample(seed: int, n: int, locs: Dict[str, Location], cfg: dict) -> List[Scene]:
    rng = random.Random(seed)
    return [_scene(rng, locs, cfg) for _ in range(n)]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--seed', type=int, default=0)
    p.add_argument('--n', type=int, default=2000)
    p.add_argument('--out', type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[2] / 'datasets')
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f'scenes_seed{args.seed}.jsonl'
    scenes = sample(args.seed, args.n, load_locations(), load_config())
    path.write_text(''.join(json.dumps(to_record(s)) + '\n' for s in scenes))
    print(f'wrote {len(scenes)} scenes to {path}')


if __name__ == '__main__':
    main()
