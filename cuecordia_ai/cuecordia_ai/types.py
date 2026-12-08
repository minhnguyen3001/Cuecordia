"""Observation and decision records. Field names match the planned cuecordia_interfaces messages.

Angles are radians. Human-relative angles are positive towards the human's LEFT.
"""
import math
from dataclasses import asdict, dataclass, field
from typing import List, Optional

GESTURES = ('none', 'point_left', 'point_right', 'stop', 'come_here', 'move_forward', 'move_backward')
ACTIONS = ('go_to', 'stop', 'come_here', 'come_back', 'move_forward', 'move_backward', 'unknown')
EXECUTE, CLARIFY, REJECT = 'EXECUTE', 'CLARIFY', 'REJECT'


def _clean(d: dict) -> dict:
    """NaN -> None so records serialise to JSON identically in Python and JS."""
    return {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in d.items()}


@dataclass
class SpeechObservation:
    available: bool = False
    transcript: str = ''
    action: str = 'unknown'
    target: str = ''          # location key, category ('table', 'room'), 'table@<room>', or ''
    qualifier: str = ''       # nearest | left | right | deictic | several | ''
    confidence: float = 0.0
    mention: bool = False     # a place came up in more than a plain command: ask before driving there

    def to_dict(self) -> dict:
        return _clean(asdict(self))


@dataclass
class GestureObservation:
    available: bool = False
    gesture: str = 'none'
    pointing_angle: float = math.nan   # rad relative to the human's facing direction, + = human's left
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return _clean(asdict(self))


@dataclass
class HeadPoseObservation:
    available: bool = False
    yaw: float = 0.0      # rad relative to facing the robot, + = human's left
    pitch: float = 0.0    # rad, + = up
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return _clean(asdict(self))


@dataclass
class Pose2D:
    x: float
    y: float
    heading: float = 0.0   # rad, world frame, CCW from +x


@dataclass
class IntentEstimate:
    action: str
    target: str = ''
    confidence: float = 0.0
    decision: str = REJECT
    candidates: List[str] = field(default_factory=list)
    probs: List[float] = field(default_factory=list)
    modality_probs: dict = field(default_factory=dict)   # modality -> list aligned with candidates
    conflicts: List[str] = field(default_factory=list)
    explanation: str = ''
    question: str = ''
    options: List[str] = field(default_factory=list)
    goal: Optional[List[float]] = None   # [x, y] for actions that need a goal point

    def to_dict(self) -> dict:
        return _clean(asdict(self))
