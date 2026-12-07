#!/usr/bin/env python3
"""Choose a PPO variant on validation episodes, then compare it and the baselines on test episodes.

  .venv/bin/python reinforcement_learning/evaluate.py --select    # -> experiments/results/rl/selection.json
  .venv/bin/python reinforcement_learning/evaluate.py             # -> experiments/results/rl/results.json

Reads experiments/results/rl/models/ppo_<variant>_seed*.zip (train.py).
"""
import argparse
import json
import multiprocessing
import pathlib

import numpy as np
from scipy import stats

import policies
from nav_env import NavEnv

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / 'experiments' / 'results' / 'rl'
VALIDATION_SEEDS = range(200_000, 201_000)  # settings and variants are chosen on these
TEST_SEEDS = range(300_000, 301_000)        # never used for training or for choosing anything
CONDITIONS = {'no people': {'people': (0, 0)},
              'everyone gives way': {'people': (2, 4), 'p_yield': 1.0},
              'half give way': {'people': (2, 4), 'p_yield': 0.5},
              'nobody gives way': {'people': (2, 4), 'p_yield': 0.0}}
OUTCOMES = ('success', 'collision', 'timeout')


def episode(policy, env: NavEnv, seed: int) -> dict:
    obs, _ = env.reset(seed=seed)
    gap = env.clearance()
    while True:
        obs, _, done, truncated, info = env.step(policy(obs))
        gap = min(gap, info['clearance'])
        if done or truncated:
            return {'outcome': info['outcome'], 'time': info['time'], 'clearance': max(gap, 0.0)}


def summarise(rows: list) -> dict:
    times = [r['time'] for r in rows if r['outcome'] == 'success']
    return ({o: sum(r['outcome'] == o for r in rows) / len(rows) for o in OUTCOMES}
            | {'time_s': float(np.mean(times)) if times else None,
               'min_clearance_m': float(np.mean([r['clearance'] for r in rows]))})


def episodes(policy, seeds=TEST_SEEDS, **env_kwargs) -> list:
    env = NavEnv(**env_kwargs)
    return [episode(policy, env, s) for s in seeds]


def run(policy, seeds=TEST_SEEDS, **env_kwargs) -> dict:
    return summarise(episodes(policy, seeds, **env_kwargs))


def paired(per_seed_rows: list, other_rows: list, outcome: str) -> list:
    """[mean, 95% half-width] of (learned, averaged over its seeds) - other, episode by episode.

    The interval covers which episodes were drawn; spread between training seeds is reported separately.
    """
    learned = np.mean([[r['outcome'] == outcome for r in rows] for rows in per_seed_rows], axis=0)
    diff = learned - np.array([r['outcome'] == outcome for r in other_rows])
    return [float(diff.mean()), float(1.96 * diff.std(ddof=1) / np.sqrt(len(diff)))]


def load_ppo(path: pathlib.Path):
    import torch
    from stable_baselines3 import PPO
    torch.set_num_threads(1)
    model = PPO.load(path, device='cpu')
    return lambda obs: model.predict(obs, deterministic=True)[0]


def _job(job):
    policy, seeds, condition, frames = job
    if isinstance(policy, pathlib.Path):
        policy = load_ppo(policy)
    return episodes(policy, seeds, frames=frames, **CONDITIONS[condition])


def models_of(variant: str) -> list:
    return sorted((OUT / 'models').glob(f'ppo_{variant}_seed*.zip'))


def frames_of(model: pathlib.Path) -> int:
    return json.loads(model.with_suffix('.json').read_text())['env'].get('frames', 2)


def select(variants=('default', 'penalty', 'history', 'both')) -> None:
    """Best variant by success - collision with half the people giving way, averaged over its seeds."""
    jobs = [(m, VALIDATION_SEEDS, 'half give way', frames_of(m)) for v in variants for m in models_of(v)]
    with multiprocessing.Pool() as pool:
        done = pool.map(_job, jobs)
    table = {}
    for v in variants:
        rows = [summarise(r) for (m, *_), r in zip(jobs, done) if m in models_of(v)]
        table[v] = {k: float(np.mean([r[k] for r in rows])) for k in OUTCOMES} | {'seeds': len(rows)}
    best = max(table, key=lambda v: table[v]['success'] - table[v]['collision'])
    for v, r in table.items():
        print(f"{v:8s} success {100 * r['success']:5.1f}  collision {100 * r['collision']:5.1f}  "
              f"timeout {100 * r['timeout']:5.1f}  ({r['seeds']} seeds){'  <- chosen' if v == best else ''}")
    (OUT / 'selection.json').write_text(json.dumps(
        {'validation_episodes': len(VALIDATION_SEEDS), 'condition': 'half give way', 'chosen': best,
         'variants': table}, indent=1) + '\n')


def compare() -> None:
    chosen = json.loads((OUT / 'selection.json').read_text())['chosen']
    learned = {'PPO first try': models_of('default')}
    if chosen != 'default':
        learned[f'PPO chosen ({chosen})'] = models_of(chosen)
    if any(len(m) < 2 for m in learned.values()):
        raise SystemExit('need at least two trained models per variant; run train.py first')
    fixed = {'stand still': policies.stand_still} | policies.BASELINES
    jobs = [(p, TEST_SEEDS, c, 2) for p in fixed.values() for c in CONDITIONS]
    jobs += [(m, TEST_SEEDS, c, frames_of(m)) for models in learned.values() for m in models for c in CONDITIONS]
    with multiprocessing.Pool() as pool:
        done = iter(pool.map(_job, jobs))
    raw = {name: {c: next(done) for c in CONDITIONS} for name in fixed}
    results = {name: {c: summarise(rows) for c, rows in by.items()} for name, by in raw.items()}
    ci, per_seed, training, differences = {}, {}, {}, {}
    for name, models in learned.items():
        runs = [{c: next(done) for c in CONDITIONS} for _ in models]
        differences[name] = {other: {c: {o: paired([r[c] for r in runs], raw[other][c], o) for o in OUTCOMES}
                                     for c in CONDITIONS} for other in policies.BASELINES}
        per_seed[name] = [{c: summarise(r[c]) for c in CONDITIONS} for r in runs]
        t = stats.t.ppf(0.975, len(models) - 1) / np.sqrt(len(models))
        results[name] = {c: {m: float(np.mean([s[c][m] for s in per_seed[name]])) for m in per_seed[name][0][c]}
                         for c in CONDITIONS}
        ci[name] = {c: {m: float(t * np.std([s[c][m] for s in per_seed[name]], ddof=1)) for m in OUTCOMES}
                    for c in CONDITIONS}
        training[name] = [json.loads(m.with_suffix('.json').read_text()) for m in models]
        for row in training[name]:
            row.pop('curve', None)
    (OUT / 'results.json').write_text(json.dumps(
        {'test_episodes': len(TEST_SEEDS), 'results': results, 'ci95_over_training_seeds': ci,
         'paired_difference_from_baseline': differences, 'training': training, 'per_seed': per_seed}, indent=1) + '\n')
    for c in CONDITIONS:
        print(f'\n== {c} ==')
        for name, r in results.items():
            extra = f"  (±{100 * ci[name][c]['success']:.1f} / ±{100 * ci[name][c]['collision']:.1f})" if name in ci else ''
            print(f"{name:22s} success {100 * r[c]['success']:5.1f}  collision {100 * r[c]['collision']:5.1f}  "
                  f"timeout {100 * r[c]['timeout']:5.1f}  time {r[c]['time_s'] or float('nan'):5.1f} s{extra}")
        for name, by in differences.items():
            for other, d in by.items():
                print(f"  {name} - {other}: " + '  '.join(f'{o} {100 * d[c][o][0]:+.1f}±{100 * d[c][o][1]:.1f}'
                                                      for o in ('success', 'collision')))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--select', action='store_true', help='choose the PPO variant on validation episodes')
    select() if p.parse_args().select else compare()


if __name__ == '__main__':
    main()
