"""A small 2D local-navigation world: reach a goal 3 m or more away without touching boxes, walls or people.

Kinematic only (no wheel slip, no sensor noise). The robot matches Cuecordia's: 0.2 m radius, up to
0.5 m/s. People walk back and forth like the Gazebo pedestrians; a yielding person stops while the
robot is close in front, the others keep walking. The policy sees only what the robot could: a 36-ray
range scan now and one step ago (or more, `frames`), the goal's distance and bearing, and its own speed.
"""
import math

import gymnasium as gym
import numpy as np

HALF = (4.0, 3.0)                 # arena half width and height (m)
DT = 0.2
V_MAX, V_BACK, W_MAX = 0.5, 0.2, 1.9
RADIUS, PERSON_RADIUS = 0.2, 0.2
RAYS, MAX_RANGE = 36, 5.0
ANGLES = np.linspace(-math.pi, math.pi, RAYS, endpoint=False)    # ray RAYS // 2 looks straight ahead
GOAL_TOLERANCE, YIELD_DISTANCE = 0.25, 0.9


def raycast(origin: np.ndarray, dirs: np.ndarray, circles: np.ndarray, radius: float, boxes: np.ndarray,
            half=HALF, max_range: float = MAX_RANGE) -> np.ndarray:
    """Distance along each unit direction to the first circle, box (xmin, ymin, xmax, ymax) or arena wall."""
    safe = np.where(np.abs(dirs) < 1e-12, 1e-12, dirs)
    # arena walls, seen from inside: the nearer of the two exits
    dist = np.min((np.sign(safe) * half - origin) / safe, axis=1)
    if len(circles):
        rel = circles - origin
        along = dirs @ rel.T
        off2 = (rel ** 2).sum(axis=1) - along ** 2
        t = along - np.sqrt(np.maximum(radius ** 2 - off2, 0.0))
        t = np.where((off2 <= radius ** 2) & (along > 0), np.maximum(t, 0.0), np.inf)
        dist = np.minimum(dist, t.min(axis=1))
    if len(boxes):
        t1 = (boxes[None, :, :2] - origin) / safe[:, None, :]
        t2 = (boxes[None, :, 2:] - origin) / safe[:, None, :]
        near = np.minimum(t1, t2).max(axis=2)
        far = np.maximum(t1, t2).min(axis=2)
        t = np.where(far >= np.maximum(near, 0.0), np.maximum(near, 0.0), np.inf)
        dist = np.minimum(dist, t.min(axis=1))
    return np.clip(dist, 0.0, max_range)


def box_distance(point: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    """Distance from a point to each box (0 inside)."""
    if not len(boxes):
        return np.zeros(0)
    gap = np.maximum(np.maximum(boxes[:, :2] - point, point - boxes[:, 2:]), 0.0)
    return np.hypot(gap[:, 0], gap[:, 1])


class NavEnv(gym.Env):
    def __init__(self, people=(0, 4), p_yield: float = 0.5, boxes=(2, 5), max_steps: int = 200,
                 frames: int = 2, collision_penalty: float = 10.0):
        self.n_people, self.p_yield, self.n_boxes, self.max_steps = people, p_yield, boxes, max_steps
        self.frames, self.collision_penalty = frames, collision_penalty     # scans kept, newest first
        self.action_space = gym.spaces.Box(-1.0, 1.0, (2,), np.float32)       # forward speed, turn rate
        self.observation_space = gym.spaces.Box(-1.0, 1.0, (frames * RAYS + 5,), np.float32)

    # ---------------------------------------------------------------- episode set-up
    def _free_point(self, margin: float) -> np.ndarray:
        while True:
            p = self.np_random.uniform((-HALF[0] + margin, -HALF[1] + margin), (HALF[0] - margin, HALF[1] - margin))
            if box_distance(p, self.boxes).min(initial=np.inf) > margin:
                return p

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        rng = self.np_random
        boxes = []
        wanted = rng.integers(self.n_boxes[0], self.n_boxes[1] + 1)
        for _ in range(200):
            if len(boxes) == wanted:
                break
            size = rng.uniform(0.3, 0.8, 2)
            lo = rng.uniform((-HALF[0] + 0.7, -HALF[1] + 0.7), (HALF[0] - 0.7 - size[0], HALF[1] - 0.7 - size[1]))
            hi = lo + size
            # keep gaps wider than the robot between boxes
            if all(np.any(lo > b[2:] + 0.7) or np.any(hi < b[:2] - 0.7) for b in boxes):
                boxes.append(np.concatenate([lo, hi]))
        self.boxes = np.array(boxes).reshape(-1, 4)

        self.pos = self._free_point(0.4)
        self.goal = self._free_point(0.4)
        while math.dist(self.pos, self.goal) < 3.0:
            self.goal = self._free_point(0.4)
        self.theta = float(rng.uniform(-math.pi, math.pi))

        people = []
        wanted = rng.integers(self.n_people[0], self.n_people[1] + 1)
        inflated = self.boxes + np.array([-1, -1, 1, 1]) * PERSON_RADIUS
        for _ in range(500):
            if len(people) == wanted:
                break
            axis = int(rng.integers(2))
            reach = HALF[axis] - 0.3
            low = rng.uniform(-reach, reach - 2.0)
            high = rng.uniform(low + 2.0, reach)
            lane = rng.uniform(-HALF[1 - axis] + 0.3, HALF[1 - axis] - 0.3)
            at = rng.uniform(low, high)
            start = np.array([at, lane] if axis == 0 else [lane, at])
            crosses = np.any((inflated[:, axis] < high) & (inflated[:, axis + 2] > low)
                             & (inflated[:, 1 - axis] < lane) & (inflated[:, 3 - axis] > lane))
            if not crosses and math.dist(start, self.pos) > 1.2:
                people.append((start, axis, low, high, rng.uniform(0.3, 0.6), rng.choice((-1.0, 1.0)),
                               rng.random() < self.p_yield))
        columns = list(zip(*people)) or [[]] * 7
        self.people = np.array(columns[0], float).reshape(-1, 2)
        self.axis = np.array(columns[1], int)
        self.low, self.high, self.speed, self.heading_p = (np.array(c, float) for c in columns[2:6])
        self.yields = np.array(columns[6], bool)

        self.v = self.w = 0.0
        self.t = 0
        self.history = []
        return self.observe(), {}

    # ---------------------------------------------------------------- sensing
    def observe(self) -> np.ndarray:
        a = self.theta + ANGLES
        scan = raycast(self.pos, np.stack([np.cos(a), np.sin(a)], axis=1), self.people, PERSON_RADIUS,
                       self.boxes) / MAX_RANGE
        self.history = [scan, *self.history][:self.frames] if self.history else [scan] * self.frames
        to_goal = self.goal - self.pos
        bearing = math.atan2(to_goal[1], to_goal[0]) - self.theta
        state = [min(np.hypot(*to_goal) / 8.0, 1.0), math.sin(bearing), math.cos(bearing),
                 self.v / V_MAX, self.w / W_MAX]
        return np.concatenate([*self.history, state]).astype(np.float32)

    def clearance(self) -> float:
        """Gap between the robot's edge and the nearest thing; <= 0 means contact."""
        walls = np.min(np.array(HALF) - np.abs(self.pos)) - RADIUS
        people = np.hypot(*(self.people - self.pos).T).min(initial=np.inf) - RADIUS - PERSON_RADIUS
        boxes = box_distance(self.pos, self.boxes).min(initial=np.inf) - RADIUS
        return float(min(walls, people, boxes))

    # ---------------------------------------------------------------- dynamics
    def _walk(self) -> None:
        for i, axis in enumerate(self.axis.astype(int)):
            at = self.people[i, axis]
            if at >= self.high[i]:
                self.heading_p[i] = -1.0
            elif at <= self.low[i]:
                self.heading_p[i] = 1.0
            rel = self.pos - self.people[i]
            if self.yields[i] and rel[axis] * self.heading_p[i] > 0 and np.hypot(*rel) < YIELD_DISTANCE:
                continue
            self.people[i, axis] += self.heading_p[i] * self.speed[i] * DT

    def step(self, action):
        a = np.clip(np.asarray(action, float), -1.0, 1.0)
        self.v = float(a[0] * (V_MAX if a[0] >= 0 else V_BACK))      # 0 means stand still
        self.w = float(a[1] * W_MAX)
        before = math.dist(self.pos, self.goal)
        self.theta += self.w * DT
        self.pos = self.pos + self.v * DT * np.array([math.cos(self.theta), math.sin(self.theta)])
        self._walk()
        self.t += 1

        gap, dist = self.clearance(), math.dist(self.pos, self.goal)
        reward = 2.0 * (before - dist) - 0.01 - 0.05 * max(0.0, 0.2 - gap) / 0.2
        outcome = 'collision' if gap <= 0 else 'success' if dist < GOAL_TOLERANCE else ''
        reward += {'collision': -self.collision_penalty, 'success': 10.0}.get(outcome, 0.0)
        truncated = not outcome and self.t >= self.max_steps
        info = {'outcome': outcome or ('timeout' if truncated else ''), 'clearance': gap, 'time': self.t * DT}
        return self.observe(), float(reward), bool(outcome), truncated, info
