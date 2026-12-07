"""Hand-written reactive baselines. Each maps the same observation the learned policy gets to an action.

Neither remembers anything or predicts motion: they treat what the latest scan shows as standing still,
as a basic reactive layer does. Their settings were chosen on validation episodes (tune_baselines.py).
"""
import math

import numpy as np

from nav_env import ANGLES, MAX_RANGE, RADIUS, RAYS, V_BACK, V_MAX, W_MAX


def _read(obs: np.ndarray):
    scan = obs[:RAYS] * MAX_RANGE
    goal_dist, sin_b, cos_b = obs[2 * RAYS] * 8.0, obs[2 * RAYS + 1], obs[2 * RAYS + 2]
    return scan, float(goal_dist), math.atan2(sin_b, cos_b)


def _action(v: float, w: float) -> np.ndarray:
    return np.array([v / (V_MAX if v >= 0 else V_BACK), np.clip(w / W_MAX, -1, 1)], np.float32)


def stand_still(obs: np.ndarray) -> np.ndarray:
    """Reference: how often people walk into a robot that does nothing."""
    return np.zeros(2, np.float32)


def gap_follower(obs: np.ndarray, look: float = 0.6, width: int = 4, stop: float = 0.25) -> np.ndarray:
    """Head for the free direction closest to the goal; slow down as the way ahead closes."""
    scan, goal_dist, bearing = _read(obs)
    need = min(look, goal_dist)
    free = np.array([np.take(scan, range(i - width, i + width + 1), mode='wrap').min() > need for i in range(RAYS)])
    if not free.any():
        return _action(0.0, W_MAX / 2)
    turn = np.angle(np.exp(1j * (ANGLES - bearing)))
    heading = ANGLES[np.where(free, np.abs(turn), np.inf).argmin()]
    if free[np.abs(turn).argmin()]:
        heading = bearing
    ahead = np.take(scan, range(RAYS // 2 - width, RAYS // 2 + width + 1)).min()
    v = V_MAX * max(0.0, math.cos(heading)) * float(np.clip((ahead - stop) / max(look - stop, 1e-6), 0.0, 1.0))
    return _action(v, 2.5 * heading)


_V = np.linspace(-V_BACK, V_MAX, 8)
_W = np.linspace(-W_MAX, W_MAX, 15)
_VV, _WW = (g.ravel() for g in np.meshgrid(_V, _W))


def dynamic_window(obs: np.ndarray, margin: float = 0.03, horizon: float = 1.5, clear_weight: float = 0.5) -> np.ndarray:
    """Roll out sampled (v, w) arcs against the scanned points and take the best collision-free one."""
    scan, goal_dist, bearing = _read(obs)
    hit = scan < MAX_RANGE - 1e-3
    points = np.stack([scan[hit] * np.cos(ANGLES[hit]), scan[hit] * np.sin(ANGLES[hit])], axis=1)
    goal = goal_dist * np.array([math.cos(bearing), math.sin(bearing)])
    steps = 10
    theta = _WW[:, None] * (np.arange(1, steps + 1) * horizon / steps)[None, :]
    path = np.stack([np.cumsum(_VV[:, None] * np.cos(theta), axis=1), np.cumsum(_VV[:, None] * np.sin(theta), axis=1)],
                    axis=2) * horizon / steps
    if len(points):
        gap = np.sqrt(((path[:, :, None, :] - points[None, None]) ** 2).sum(-1)).min(axis=(1, 2)) - RADIUS
        limit = min(margin, float(np.hypot(*points.T).min()) - RADIUS - 0.01)    # may always back away
    else:
        gap, limit = np.full(len(_VV), 1.0), margin
    end = path[:, -1]
    to_goal = goal - end
    aim = np.cos(np.arctan2(to_goal[:, 1], to_goal[:, 0]) - theta[:, -1])
    score = (goal_dist - np.hypot(*to_goal.T)) + 0.3 * aim + clear_weight * np.minimum(gap, 0.5) + 0.1 * _VV
    score = np.where(gap > limit, score, -np.inf)
    best = int(score.argmax())
    if not np.isfinite(score[best]):
        return _action(0.0, W_MAX / 2)
    return _action(float(_VV[best]), float(_WW[best]))


BASELINES = {'gap follower': gap_follower, 'dynamic window': dynamic_window}
