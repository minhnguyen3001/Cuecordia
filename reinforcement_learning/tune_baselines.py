#!/usr/bin/env python3
"""Grid-search both reactive baselines on validation episodes, so PPO is not compared with a weak opponent.

  .venv/bin/python reinforcement_learning/tune_baselines.py

Prints the best settings (score = success - collision, half the people give way); the defaults in
policies.py are the winners. Writes experiments/results/rl/baseline_tuning.json.
"""
import functools
import itertools
import json
import multiprocessing

import policies
from evaluate import CONDITIONS, OUT, run

VALIDATION_SEEDS = range(200_000, 200_300)
GRIDS = {
    'gap follower': (policies.gap_follower,
                     {'look': (0.4, 0.6, 0.8, 1.0), 'width': (3, 4, 5, 6), 'stop': (0.15, 0.25, 0.35, 0.45)}),
    'dynamic window': (policies.dynamic_window,
                       {'margin': (0.0, 0.03, 0.08, 0.15), 'horizon': (1.0, 1.5, 2.0, 2.5), 'clear_weight': (0.2, 0.5, 1.0, 1.5)}),
}


def _score(job):
    name, settings = job
    r = run(functools.partial(GRIDS[name][0], **settings), VALIDATION_SEEDS, **CONDITIONS['half give way'])
    return name, settings, r


def main() -> None:
    jobs = [(name, dict(zip(grid, values))) for name, (_, grid) in GRIDS.items()
            for values in itertools.product(*grid.values())]
    with multiprocessing.Pool() as pool:
        done = pool.map(_score, jobs)
    best = {}
    for name in GRIDS:
        _, settings, r = max((d for d in done if d[0] == name), key=lambda d: d[2]['success'] - d[2]['collision'])
        best[name] = {'settings': settings, 'validation': r}
        print(name, settings, f"success {100 * r['success']:.1f}  collision {100 * r['collision']:.1f}  "
                              f"timeout {100 * r['timeout']:.1f}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'baseline_tuning.json').write_text(json.dumps(
        {'validation_episodes': len(VALIDATION_SEEDS), 'tried_per_baseline': 64, 'best': best}, indent=1) + '\n')


if __name__ == '__main__':
    main()
