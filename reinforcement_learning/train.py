#!/usr/bin/env python3
"""Train one PPO seed on NavEnv (CPU; run several seeds as separate processes).

  .venv/bin/python reinforcement_learning/train.py --seed 0 --steps 8000000 [--variant history]

Writes experiments/results/rl/models/ppo_<variant>_seed<seed>.zip (local only) and .json with the learning curve.
"""
import argparse
import collections
import json
import pathlib
import time

import stable_baselines3
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.env_util import make_vec_env

from nav_env import NavEnv

OUT = pathlib.Path(__file__).resolve().parents[1] / 'experiments' / 'results' / 'rl' / 'models'
PPO_SETTINGS = {'n_steps': 1024, 'batch_size': 256, 'n_epochs': 10, 'gamma': 0.99, 'learning_rate': 3e-4,
                'policy_kwargs': {'net_arch': [128, 128]}}
ENVS = 8
# Environment settings per variant. Chosen between on validation episodes by evaluate.py --select.
VARIANTS = {'default': {}, 'penalty': {'collision_penalty': 30.0}, 'history': {'frames': 4},
            'both': {'collision_penalty': 30.0, 'frames': 4}}


class Curve(BaseCallback):
    """Success and collision share of the last 1,000 training episodes, every `every` steps."""

    def __init__(self, every: int = 100_000):
        super().__init__()
        self.every, self.next, self.points = every, every, []
        self.recent = collections.deque(maxlen=1000)

    def _on_step(self) -> bool:
        self.recent.extend(i['outcome'] for i, done in zip(self.locals['infos'], self.locals['dones']) if done)
        if self.num_timesteps >= self.next and self.recent:
            share = {k: round(sum(o == k for o in self.recent) / len(self.recent), 3) for k in ('success', 'collision')}
            self.points.append({'steps': self.num_timesteps} | share)
            print(self.points[-1], flush=True)
            self.next += self.every
        return True


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--seed', type=int, default=0)
    p.add_argument('--steps', type=int, default=8_000_000)
    p.add_argument('--variant', choices=list(VARIANTS), default='default')
    args = p.parse_args()
    torch.set_num_threads(1)
    start = time.time()
    env = make_vec_env(NavEnv, n_envs=ENVS, seed=1000 * args.seed,     # far below the test and validation seeds
                       env_kwargs=VARIANTS[args.variant])
    model = PPO('MlpPolicy', env, seed=args.seed, device='cpu', **PPO_SETTINGS)
    curve = Curve()
    model.learn(args.steps, callback=curve)
    OUT.mkdir(parents=True, exist_ok=True)
    name = f'ppo_{args.variant}_seed{args.seed}'
    model.save(OUT / name)
    (OUT / f'{name}.json').write_text(json.dumps(
        {'variant': args.variant, 'env': VARIANTS[args.variant], 'seed': args.seed, 'steps': model.num_timesteps, 'minutes': round((time.time() - start) / 60, 1),
         'envs': ENVS, 'settings': PPO_SETTINGS, 'stable_baselines3': stable_baselines3.__version__,
         'torch': torch.__version__, 'curve': curve.points}, indent=1) + '\n')


if __name__ == '__main__':
    main()
