import math

import pytest

from cuecordia_ai.head_pose import estimate, synthetic_face


@pytest.mark.parametrize('yaw', [-55, -30, -5, 0, 20, 45])
@pytest.mark.parametrize('pitch', [-20, 0, 15])
def test_recovers_model_pose(yaw, pitch, cfg):
    obs = estimate(synthetic_face(math.radians(yaw), math.radians(pitch)), cfg)
    assert math.degrees(obs.yaw) == pytest.approx(yaw, abs=0.01)
    assert math.degrees(obs.pitch) == pytest.approx(pitch, abs=0.01)


def test_confidence_drops_with_yaw(cfg):
    c = [estimate(synthetic_face(math.radians(d)), cfg).confidence for d in (0, 30, 55, 70)]
    assert c[0] == 1.0 and c[0] > c[1] > c[2] > 0 and c[3] == 0


def test_missing_face(cfg):
    assert not estimate({}, cfg).available
    assert not estimate({'nose': (0, 0)}, cfg).available
