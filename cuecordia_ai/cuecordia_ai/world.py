"""Semantic locations and the geometry shared by all modalities."""
import json
import math
import pathlib
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import yaml

from cuecordia_ai.types import Pose2D

_REPO = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_LOCATIONS = _REPO / 'ros2_ws' / 'src' / 'cuecordia_simulation' / 'config' / 'locations.yaml'


@dataclass(frozen=True)
class Location:
    key: str
    label: str
    category: str
    room: str
    pose: Tuple[float, float, float]
    point: Tuple[float, float]          # the object itself if given, else the approach pose
    aliases: Tuple[str, ...]


def load_locations(path: Optional[pathlib.Path] = None) -> Dict[str, Location]:
    with open(path or DEFAULT_LOCATIONS) as f:
        raw = yaml.safe_load(f)['locations']
    out = {}
    for key, v in raw.items():
        pose = tuple(float(x) for x in v['pose'])
        point = tuple(float(x) for x in v.get('object', pose[:2]))
        out[key] = Location(key, v.get('label', key.replace('_', ' ')), v['category'], v['room'],
                            pose, point, tuple(v.get('aliases', [])))
    return out


def load_config(path: Optional[pathlib.Path] = None) -> dict:
    with open(path or pathlib.Path(__file__).with_name('config.json')) as f:
        return json.load(f)


def wrap(a: float) -> float:
    """Wrap an angle to (-pi, pi]."""
    return math.atan2(math.sin(a), math.cos(a))


def bearing(frm: Tuple[float, float], to: Tuple[float, float]) -> float:
    return math.atan2(to[1] - frm[1], to[0] - frm[0])


def relative_bearing(human: Pose2D, point: Tuple[float, float]) -> float:
    """Angle of `point` seen from the human, relative to where they face (+ = their left)."""
    return wrap(bearing((human.x, human.y), point) - human.heading)


def facing(frm: Tuple[float, float], to: Tuple[float, float]) -> float:
    """Heading of a person at `frm` looking at `to` (people face the robot they talk to)."""
    return bearing(frm, to)


def keys(locs: Dict[str, Location]) -> List[str]:
    return list(locs)
