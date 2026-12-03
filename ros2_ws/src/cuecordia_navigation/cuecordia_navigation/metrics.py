"""Pure helpers for navigation metrics (no ROS imports, unit-tested)."""
import math
from typing import Iterable, Sequence, Tuple

# LiDAR sits on the robot centre; base radius is 0.20 m, so a return closer than this means contact.
COLLISION_CLEARANCE = 0.21


def world_to_start_frame(x: float, y: float, yaw: float, start: Tuple[float, float, float]) -> Tuple[float, float, float]:
    """Express a world pose in the frame of the robot's start pose (SLAM Toolbox's map frame)."""
    sx, sy, syaw = start
    dx, dy = x - sx, y - sy
    c, s = math.cos(-syaw), math.sin(-syaw)
    return c * dx - s * dy, s * dx + c * dy, yaw - syaw


def path_length(points: Iterable[Tuple[float, float]]) -> float:
    pts = list(points)
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def min_valid_range(ranges: Sequence[float], range_min: float, range_max: float) -> float:
    valid = [r for r in ranges if range_min <= r <= range_max and math.isfinite(r)]
    return min(valid) if valid else math.inf


def summarize(trials: Sequence[dict]) -> dict:
    """Aggregate per-goal records into the navigation table in docs/experiments.md."""
    n = len(trials)
    ok = [t for t in trials if t['success']]
    mean = lambda xs: sum(xs) / len(xs) if xs else float('nan')  # noqa: E731
    return {
        'goals': n,
        'success_rate': len(ok) / n if n else float('nan'),
        'collision_rate': sum(t['min_clearance'] < COLLISION_CLEARANCE for t in trials) / n if n else float('nan'),
        'mean_time_s': mean([t['time_s'] for t in ok]),
        'mean_path_m': mean([t['path_m'] for t in ok]),
        'mean_path_ratio': mean([t['path_m'] / t['straight_m'] for t in ok if t['straight_m'] > 0]),
        'recoveries': sum(t['recoveries'] for t in trials),
        'min_clearance_m': min((t['min_clearance'] for t in trials), default=float('nan')),
    }
