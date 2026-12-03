import math

from cuecordia_navigation.metrics import (COLLISION_CLEARANCE, min_valid_range, path_length, summarize,
                                      world_to_start_frame)


def test_path_length():
    assert path_length([(0, 0), (3, 0), (3, 4)]) == 7
    assert path_length([(1, 1)]) == 0


def test_min_valid_range_ignores_inf_and_out_of_range():
    assert min_valid_range([math.inf, 0.05, 2.0, 1.5], 0.12, 10.0) == 1.5
    assert min_valid_range([math.inf], 0.12, 10.0) == math.inf


def test_summarize_counts_collisions_and_successes():
    t = dict(success=True, time_s=10, path_m=6, straight_m=5, recoveries=0, min_clearance=0.5)
    bad = dict(t, success=False, min_clearance=COLLISION_CLEARANCE - 0.01, recoveries=2)
    s = summarize([t, bad])
    assert s['success_rate'] == 0.5 and s['collision_rate'] == 0.5
    assert s['mean_path_ratio'] == 1.2 and s['recoveries'] == 2


def test_world_to_start_frame():
    assert world_to_start_frame(0, 0, 0, (-4.5, -2.5, 0)) == (4.5, 2.5, 0)
    x, y, yaw = world_to_start_frame(0, 1, 0, (0, 0, math.pi / 2))  # start facing +y: (0,1) is straight ahead
    assert abs(x - 1) < 1e-9 and abs(y) < 1e-9 and abs(yaw + math.pi / 2) < 1e-9
