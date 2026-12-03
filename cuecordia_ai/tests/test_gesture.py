import math
import random

import pytest

from cuecordia_ai.gesture import classify, synthetic_hand


@pytest.mark.parametrize('g', ['stop', 'come_here', 'move_forward', 'move_backward'])
def test_static_gestures(g, cfg):
    obs = classify(synthetic_hand(g), cfg)
    assert obs.gesture == g and obs.confidence > 0.7 and math.isnan(obs.pointing_angle)


@pytest.mark.parametrize('deg', [-150, -90, -45, -10, 10, 45, 90, 150])
def test_pointing_direction_recovered(deg, cfg):
    obs = classify(synthetic_hand('point_left' if deg > 0 else 'point_right', math.radians(deg)), cfg)
    assert obs.gesture == ('point_left' if deg > 0 else 'point_right')
    assert math.degrees(obs.pointing_angle) == pytest.approx(deg, abs=1e-3)


def test_no_hand_and_fist(cfg):
    assert not classify(None, cfg).available
    assert not classify([(0, 0, 0)] * 5, cfg).available
    fist = classify(synthetic_hand('none'), cfg)
    assert fist.available and fist.gesture == 'none' and fist.confidence == 0


def test_detector_score_scales_confidence(cfg):
    hi = classify(synthetic_hand('stop'), cfg, 1.0).confidence
    lo = classify(synthetic_hand('stop'), cfg, 0.5).confidence
    assert lo == pytest.approx(hi / 2, abs=1e-3)


def test_robust_to_landmark_noise(cfg):
    """2 mm-scale jitter (1.5% of hand size) must not flip any label."""
    rng = random.Random(0)
    for g in ['stop', 'come_here', 'move_forward', 'move_backward']:
        for _ in range(50):
            lm = [(x + rng.gauss(0, 0.0015), y + rng.gauss(0, 0.0015), z + rng.gauss(0, 0.0015))
                  for x, y, z in synthetic_hand(g)]
            assert classify(lm, cfg).gesture == g
