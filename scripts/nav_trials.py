#!/usr/bin/env python3
"""Repeated Nav2 tours with shuffled goal orders, each in a fresh simulator (Phase 7).

  .venv/bin/python scripts/nav_trials.py --tours 5          # runs what is missing, then summarises

Every tour visits the 8 destinations in a seeded random order and returns home. Per-goal records go to
experiments/results/navigation/<--dir>/<condition>_seed<n>.json (existing files are kept, so the script
resumes after an interruption); the summary with 95% intervals over tours to summary.json there.
"""
import argparse
import json
import pathlib
import random
import statistics
import subprocess

import yaml
from scipy import stats

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / 'experiments' / 'results' / 'navigation' / 'trials'
LOCATIONS = ROOT / 'ros2_ws' / 'src' / 'cuecordia_simulation' / 'config' / 'locations.yaml'
ARRIVED_M, TOUCHING_M = 0.5, 0.21        # true distance that counts as there; LiDAR range that counts as a collision
CONDITIONS = {'yielding': 'yield_to_robot:=true', 'non_yielding': 'yield_to_robot:=false'}


def tour_goals(seed: int) -> list:
    places = [k for k in yaml.safe_load(LOCATIONS.read_text())['locations'] if k != 'home']
    return random.Random(seed).sample(places, len(places)) + ['home']


def run_tour(condition: str, seed: int, out: pathlib.Path = OUT) -> None:
    name = f'{condition}_seed{seed}'
    inside = (f'source /opt/ros/jazzy/setup.bash && source ros2_ws/install/setup.bash && '
              f'(ros2 launch cuecordia_navigation nav.launch.py {CONDITIONS[condition]} >ros2_ws/log/{name}.log 2>&1 &) && '
              f'ros2 run cuecordia_navigation nav_tour --goals {" ".join(tour_goals(seed))} '
              f'--out {out.relative_to(ROOT)}/{name}.json >ros2_ws/log/{name}_tour.log 2>&1')
    container = f'cuecordia_trial_{name}'
    try:
        subprocess.run(['docker', 'run', '--rm', '--name', container, '-v', f'{ROOT}:/cuecordia', '-w', '/cuecordia',
                        'cuecordia:jazzy', 'bash', '-c', inside], check=False, timeout=45 * 60)
    except subprocess.TimeoutExpired:
        # Killing the docker client leaves the container (and its simulator) running; it would disturb the next tour.
        print(f'{name}: timed out, killing {container}', flush=True)
        subprocess.run(['docker', 'kill', container], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def mean_ci(values: list) -> list:
    """[mean, half-width of the 95% t interval]; half-width None for a single value."""
    if len(values) < 2:
        return [values[0], None]
    half = stats.t.ppf(0.975, len(values) - 1) * statistics.stdev(values) / len(values) ** 0.5
    return [statistics.fmean(values), float(half)]


def summarise(tours: list) -> dict:
    """Tours are the independent unit: goals within one tour share a simulator run and affect each other."""
    per_tour = {
        'success_rate': [t['summary']['success_rate'] for t in tours],
        'collision_rate': [t['summary']['collision_rate'] for t in tours],
        'recoveries': [t['summary']['recoveries'] for t in tours],
    }
    # Nav2's own "succeeded" is not enough: it has reported success metres away from the goal
    arrived = [[g['success'] and g['final_error_m'] <= ARRIVED_M for g in t['trials']] for t in tours]
    every = [g for t in tours for g in t['trials']]
    won = [g for g, ok in zip(every, (ok for tour in arrived for ok in tour)) if ok]
    ratios = [g['path_m'] / g['straight_m'] for g in won if g['straight_m'] > 0.5]
    return ({'tours': len(tours), 'goals': len(every), 'reached': len(won),
             'reached_rate': mean_ci([sum(a) / len(a) for a in arrived]),
             'mean_time_s': statistics.fmean(g['time_s'] for g in won) if won else None,
             'near_collisions': sum(g['min_clearance'] < TOUCHING_M for g in every),
             'total_recoveries': sum(g['recoveries'] for g in every)}
            | {k: mean_ci(v) for k, v in per_tour.items()}
            | {'median_path_ratio': statistics.median(ratios) if ratios else None,
               'max_final_error_m': max((g['final_error_m'] for g in every if g['success']), default=None),
               'false_successes': sum(g['success'] for g in every) - len(won)})


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--tours', type=int, default=5)
    ap.add_argument('--conditions', nargs='*', default=list(CONDITIONS), choices=list(CONDITIONS))
    ap.add_argument('--dir', default='trials', help='folder under experiments/results/navigation')
    args = ap.parse_args()
    out = OUT.parent / args.dir
    out.mkdir(parents=True, exist_ok=True)
    (ROOT / 'ros2_ws' / 'log').mkdir(exist_ok=True)
    subprocess.run(['bash', str(ROOT / 'scripts' / 'cuecordia.sh'), 'build'], check=True, stdout=subprocess.DEVNULL)
    for seed in range(args.tours):          # alternate conditions so an early stop leaves both comparable
        for condition in args.conditions:
            path = out / f'{condition}_seed{seed}.json'
            if not path.exists():
                print(f'running {path.stem}: {tour_goals(seed)}', flush=True)
                run_tour(condition, seed, out)
            if path.exists():
                s = json.loads(path.read_text())['summary']
                print(f'{path.stem}: success {s["success_rate"]:.2f} collision {s["collision_rate"]:.2f}', flush=True)
            else:
                print(f'{path.stem}: no result, see ros2_ws/log/', flush=True)
    summary = {}
    for condition in CONDITIONS:
        tours = [json.loads(p.read_text()) for p in sorted(out.glob(f'{condition}_seed*.json'))]
        if tours:
            summary[condition] = summarise(tours)
    (out / 'summary.json').write_text(json.dumps(summary, indent=1) + '\n')
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
