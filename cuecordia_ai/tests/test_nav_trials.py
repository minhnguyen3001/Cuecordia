"""The aggregation behind the repeated navigation trials (scripts/nav_trials.py)."""
import importlib.util
import pathlib

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / 'scripts' / 'nav_trials.py'
spec = importlib.util.spec_from_file_location('nav_trials', SCRIPT)
trials = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trials)


def _tour(success, collision, goals):
    return {'summary': {'success_rate': success, 'collision_rate': collision, 'recoveries': 2},
            'trials': [{'success': ok, 'path_m': path, 'straight_m': straight, 'final_error_m': err,
                        'time_s': 10.0, 'min_clearance': 0.3, 'recoveries': 1}
                       for ok, path, straight, err in goals]}


def test_intervals_are_over_tours_not_goals():
    s = trials.summarise([_tour(1.0, 0.0, [(True, 3.0, 2.0, 0.1)]), _tour(0.5, 0.5, [(False, 9.0, 1.0, 4.0)])])
    assert s['success_rate'][0] == pytest.approx(0.75)
    assert s['success_rate'][1] == pytest.approx(12.706 * 0.25, rel=1e-3)     # t(0.975, 1) * sd / sqrt(2)
    assert (s['goals'], s['reached'], s['median_path_ratio'], s['max_final_error_m']) == (2, 1, 1.5, 0.1)


def test_reached_means_the_robot_was_really_there():
    s = trials.summarise([_tour(1.0, 0.0, [(True, 3.0, 2.0, 0.1), (True, 8.0, 2.0, 3.3)])])     # Nav2 was wrong once
    # the largest error is over what Nav2 called a success, so that its wrong ones stay visible
    assert (s['reached'], s['reached_rate'][0], s['max_final_error_m'], s['false_successes']) == (1, 0.5, 3.3, 1)
    assert (s['mean_time_s'], s['near_collisions'], s['total_recoveries']) == (10.0, 0, 2)


def test_every_tour_visits_each_place_once_and_ends_at_home():
    goals = trials.tour_goals(3)
    assert goals[-1] == 'home' and len(goals) == 9 and len(set(goals)) == 9
    assert goals == trials.tour_goals(3) != trials.tour_goals(4)


def test_a_tour_that_hangs_is_killed_and_the_run_goes_on(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[:2] == ['docker', 'run']:
            raise trials.subprocess.TimeoutExpired(cmd, kwargs.get('timeout'))

    monkeypatch.setattr(trials.subprocess, 'run', fake_run)
    trials.run_tour('yielding', 3)                            # must not raise
    name = calls[0][calls[0].index('--name') + 1]
    assert name == 'cuecordia_trial_yielding_seed3'
    assert ['docker', 'kill', name] == calls[1][:3]
