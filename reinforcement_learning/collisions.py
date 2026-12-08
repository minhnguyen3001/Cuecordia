#!/usr/bin/env python3
"""What the chosen PPO and the gap follower collide with, half the people giving way, test episodes (R1).

  .venv/bin/python reinforcement_learning/collisions.py           # as trained
  .venv/bin/python reinforcement_learning/collisions.py --brake   # PPO's forward speed capped by the gap follower's slowdown

Prints counts only; writes nothing. Needs experiments/results/rl/models/ppo_penalty_seed*.zip (train.py).
"""
import argparse
import collections
import multiprocessing

import numpy as np

import policies
from evaluate import CONDITIONS, TEST_SEEDS, load_ppo, models_of
from nav_env import ANGLES, HALF, MAX_RANGE, PERSON_RADIUS, RADIUS, RAYS, NavEnv, box_distance


def brake(obs, action):
    """The gap follower's slowdown: full speed only if the ±40° ahead is clear beyond 0.6 m, none below 0.25 m."""
    ahead = np.take(obs[:RAYS] * MAX_RANGE, range(RAYS // 2 - 4, RAYS // 2 + 5)).min()
    return np.array([min(action[0], np.clip((ahead - 0.25) / 0.35, 0.0, 1.0)), action[1]], np.float32)


def episode(policy, env, seed, use_brake):
    obs, _ = env.reset(seed=seed)
    near = []    # forward speed whenever something was within 0.3 m in the front half
    while True:
        action = policy(obs)
        action = brake(obs, action) if use_brake else action
        close = obs[:RAYS][np.abs(ANGLES) <= np.pi / 2].min() * MAX_RANGE < 0.3
        pos, people = env.pos.copy(), env.people.copy()
        obs, _, done, truncated, info = env.step(action)
        if close:
            near.append(env.v)
        if done or truncated:
            break
    row = {'outcome': info['outcome'], 'near': near}
    if info['outcome'] == 'collision':
        gaps = np.hypot(*(env.people - env.pos).T) - RADIUS - PERSON_RADIUS if len(env.people) else np.zeros(0)
        box = box_distance(env.pos, env.boxes).min(initial=np.inf) - RADIUS
        wall = np.min(np.array(HALF) - np.abs(env.pos)) - RADIUS
        if len(gaps) and gaps.min() <= min(box, wall):
            i = int(gaps.argmin())
            u = (env.people[i] - env.pos) / np.linalg.norm(env.people[i] - env.pos)
            row['hit'] = 'person standing (gave way)' if np.allclose(env.people[i], people[i]) else 'person walking'
            row['robot_closing'] = float(np.dot(env.pos - pos, u) / 0.2)    # m/s toward the person in the last step
        else:
            row['hit'] = 'box' if box <= wall else 'wall'
    return row


def _job(job):
    policy, use_brake = job
    policy = load_ppo(policy) if policy != 'gap follower' else policies.gap_follower
    env = NavEnv(**CONDITIONS['half give way'])
    return [episode(policy, env, s, use_brake) for s in TEST_SEEDS]


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--brake', action='store_true', help='apply the brake to PPO')
    use_brake = p.parse_args().brake
    jobs = {'PPO chosen': [(m, use_brake) for m in models_of('penalty')], 'gap follower': [('gap follower', False)]}
    with multiprocessing.Pool(4) as pool:
        done = iter(pool.map(_job, [j for js in jobs.values() for j in js]))
    for name, js in jobs.items():
        rows = [r for _ in js for r in next(done)]
        hits = [r for r in rows if r['outcome'] == 'collision']
        print(f'\n{name}: {len(rows)} episodes ({len(js)} model(s) x {len(TEST_SEEDS)}), '
              + ', '.join(f'{o} {sum(r["outcome"] == o for r in rows)}' for o in ('success', 'collision', 'timeout')))
        print('  collided with:', dict(collections.Counter(r['hit'] for r in hits)))
        people = [r['robot_closing'] for r in hits if 'robot_closing' in r]
        print(f'  person collisions where the robot drove in (>0.15 m/s toward them): {sum(c > 0.15 for c in people)}, '
              f'robot not closing (<=0.05 m/s): {sum(c <= 0.05 for c in people)}, of {len(people)}')
        near = np.array([v for r in rows for v in r['near']])
        print(f'  steps with something <0.3 m in the front half: {len(near)}, mean speed {near.mean():.2f} m/s, '
              f'above 0.4 m/s in {100 * (near > 0.4).mean():.0f}%')


if __name__ == '__main__':
    main()
