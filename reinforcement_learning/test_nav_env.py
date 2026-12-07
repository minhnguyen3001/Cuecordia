"""Checks for the 2D navigation environment and the reactive baselines.

  .venv/bin/python -m pytest reinforcement_learning
"""
import math

import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

import evaluate
import nav_env
import policies
from nav_env import NavEnv


def test_gymnasium_contract():
    check_env(NavEnv(), skip_render_check=True)


def test_same_seed_same_episode():
    def rollout():
        env = NavEnv()
        obs = [env.reset(seed=5)[0]]
        for _ in range(30):
            obs.append(env.step(np.array([1.0, 0.3], dtype=np.float32))[0])
        return np.array(obs)
    assert np.array_equal(rollout(), rollout())


def test_rays_hit_what_is_there():
    dirs = np.array([[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0]])
    circles = np.array([[2.0, 0.0]])
    boxes = np.array([[-0.5, 1.0, 0.5, 2.0]])          # xmin, ymin, xmax, ymax
    d = nav_env.raycast(np.zeros(2), dirs, circles, 0.5, boxes, half=(4.0, 3.0), max_range=10.0)
    assert d == pytest.approx([1.5, 1.0, 4.0])          # person, box, arena wall


def _quiet(env):
    """A bare arena: robot at the origin facing +x, goal 2 m ahead, nobody about."""
    env.reset(seed=0)
    env.boxes = np.zeros((0, 4))
    env.people = np.zeros((0, 2))
    env.axis = env.speed = env.heading_p = env.low = env.high = np.zeros(0)
    env.yields = np.zeros(0, bool)
    env.pos, env.theta, env.goal = np.zeros(2), 0.0, np.array([2.0, 0.0])
    return env


def test_driving_ahead_reaches_the_goal():
    env = _quiet(NavEnv())
    for _ in range(40):
        _, reward, done, truncated, info = env.step(np.array([1.0, 0.0], dtype=np.float32))
        if done or truncated:
            break
    assert done and info['outcome'] == 'success' and reward > 5


def test_hitting_a_box_ends_the_episode():
    env = _quiet(NavEnv())
    env.boxes = np.array([[0.6, -0.3, 0.9, 0.3]])
    for _ in range(40):
        _, reward, done, _, info = env.step(np.array([1.0, 0.0], dtype=np.float32))
        if done:
            break
    assert done and info['outcome'] == 'collision' and reward < -5
    assert env.pos[0] == pytest.approx(0.4, abs=0.11)   # robot radius 0.2 short of the box face


@pytest.mark.parametrize('yields', [True, False])
def test_only_yielding_people_stop_for_the_robot(yields):
    env = _quiet(NavEnv())
    env.people = np.array([[0.7, 0.0]])
    env.axis, env.low, env.high = np.array([0]), np.array([-3.0]), np.array([3.0])
    env.speed, env.heading_p = np.array([0.5]), np.array([-1.0])      # walking towards the robot
    env.yields = np.array([yields])
    env.step(np.array([-1.0, 0.0], dtype=np.float32) * 0)
    assert env.people[0, 0] == pytest.approx(0.7 if yields else 0.6)


def test_episodes_start_free_and_apart():
    env = NavEnv(people=(4, 4))
    for seed in range(200):
        env.reset(seed=seed)
        assert env.clearance() > 0.1
        assert math.dist(env.pos, env.goal) >= 3.0
        assert nav_env.box_distance(env.goal, env.boxes).min(initial=9.0) > 0.3


@pytest.mark.parametrize('name', ['gap follower', 'dynamic window'])
def test_baselines_cross_an_empty_arena(name):
    env = _quiet(NavEnv())
    env.goal = np.array([2.0, 1.5])
    policy = policies.BASELINES[name]
    obs = env.observe()
    for _ in range(env.max_steps):
        obs, _, done, truncated, info = env.step(policy(obs))
        if done or truncated:
            break
    assert info['outcome'] == 'success'


def test_history_is_newest_first_and_two_frames_is_the_default():
    four, two = NavEnv(frames=4), NavEnv()
    a, b = four.reset(seed=3)[0], two.reset(seed=3)[0]
    assert a.shape == (4 * nav_env.RAYS + 5,) and b.shape == (2 * nav_env.RAYS + 5,)
    seen = [a[:nav_env.RAYS]]
    for _ in range(3):
        a = four.step(np.array([1.0, 0.5], dtype=np.float32))[0]
        b = two.step(np.array([1.0, 0.5], dtype=np.float32))[0]
        seen.insert(0, a[:nav_env.RAYS])
    assert np.array_equal(a[:4 * nav_env.RAYS], np.concatenate(seen))
    assert np.array_equal(a[:2 * nav_env.RAYS], b[:2 * nav_env.RAYS])
    assert np.array_equal(a[-5:], b[-5:])


def test_collision_penalty_is_a_setting():
    env = _quiet(NavEnv(collision_penalty=30.0))
    env.boxes = np.array([[0.25, -0.3, 0.5, 0.3]])
    _, reward, done, _, _ = env.step(np.array([1.0, 0.0], dtype=np.float32))
    assert done and reward < -29


def test_evaluation_shares_and_separate_episode_sets():
    r = evaluate.run(policies.stand_still, range(5), people=(0, 0))
    assert (r['success'], r['collision'], r['timeout'], r['time_s']) == (0.0, 0.0, 1.0, None)
    assert not set(evaluate.TEST_SEEDS) & set(evaluate.VALIDATION_SEEDS)


def test_paired_difference_over_shared_episodes():
    def rows(*outcomes):
        return [{'outcome': o, 'time': 1.0, 'clearance': 0.1} for o in outcomes]
    seeds = [rows('success', 'collision'), rows('success', 'success')]      # two training seeds, two episodes
    mean, half = evaluate.paired(seeds, rows('success', 'success'), 'success')
    assert mean == pytest.approx(-0.25)                                      # per episode: 0 and -0.5
    assert half == pytest.approx(1.96 * np.std([0.0, -0.5], ddof=1) / math.sqrt(2))
