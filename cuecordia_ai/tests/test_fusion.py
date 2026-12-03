import math

import pytest

from cuecordia_ai import fusion
from cuecordia_ai.scenario import load_scenarios, run
from cuecordia_ai.types import CLARIFY, EXECUTE, REJECT, GestureObservation, HeadPoseObservation, Pose2D, SpeechObservation

SCENARIOS = load_scenarios()


@pytest.mark.parametrize('sc', SCENARIOS, ids=[s['id'] for s in SCENARIOS])
def test_scenario(sc, locs, cfg):
    est = run(sc, locs, cfg)['estimate']
    exp = sc['expect']
    assert (est['decision'], est['action']) == (exp['decision'], exp['action']), est['explanation']
    if 'target' in exp:
        assert est['target'] == exp['target']
    if 'options' in exp:
        assert sorted(est['options']) == sorted(exp['options'])
    if 'conflicts' in exp:
        assert est['conflicts'] == exp['conflicts']
    if est['decision'] == CLARIFY:
        assert est['question']
    if est['decision'] == EXECUTE and est['action'] != 'stop':
        assert est['goal'] is not None


HUMAN, ROBOT = Pose2D(-3.0, 3.2, -math.pi / 2), Pose2D(-3.0, 0.3, math.pi / 2)
NONE_S, NONE_G, NONE_H = SpeechObservation(), GestureObservation(), HeadPoseObservation()


def test_nothing_is_rejected(locs, cfg):
    assert fusion.fuse(NONE_S, NONE_G, NONE_H, locs, HUMAN, ROBOT, cfg).decision == REJECT


def test_low_confidence_stop_is_still_obeyed(locs, cfg):
    sp = SpeechObservation(True, 'stop', 'stop', confidence=cfg['decision']['stop_min_confidence'])
    assert fusion.fuse(sp, NONE_G, NONE_H, locs, HUMAN, ROBOT, cfg).action == 'stop'


def test_posterior_is_a_distribution(locs, cfg):
    sp = SpeechObservation(True, 'go to the table', 'go_to', 'table', 'deictic', 0.8)
    est = fusion.fuse(sp, NONE_G, NONE_H, locs, HUMAN, ROBOT, cfg)
    assert sum(est.probs) == pytest.approx(1.0, abs=1e-3)
    tables = [k for k in locs if locs[k].category == 'table']
    assert set(est.options) <= {locs[k].label for k in tables}


def test_less_confident_speech_never_increases_certainty(locs, cfg):
    def conf(c):
        sp = SpeechObservation(True, 'go to the kitchen', 'go_to', 'kitchen', '', c)
        return fusion.fuse(sp, NONE_G, NONE_H, locs, HUMAN, ROBOT, cfg).confidence
    values = [conf(c) for c in (0.5, 0.7, 0.9, 1.0)]
    assert values == sorted(values)


def test_gaze_at_robot_is_ignored(locs, cfg):
    sp = SpeechObservation(True, 'go to the nearest table', 'go_to', 'table', 'nearest', 0.9)
    base = fusion.fuse(sp, NONE_G, NONE_H, locs, HUMAN, ROBOT, cfg)
    gaze = fusion.fuse(sp, NONE_G, HeadPoseObservation(True, yaw=math.radians(5), confidence=1.0),
                       locs, HUMAN, ROBOT, cfg)
    assert gaze.probs == base.probs


def test_come_here_stops_short_of_the_person(locs, cfg):
    sp = SpeechObservation(True, 'come here', 'come_here', confidence=0.9)
    est = fusion.fuse(sp, NONE_G, NONE_H, locs, HUMAN, ROBOT, cfg)
    gap = math.dist(est.goal, (HUMAN.x, HUMAN.y))
    assert gap == pytest.approx(cfg['motion']['come_here_stop_distance_m'], abs=1e-3)


def test_contradicting_motion_gesture_asks(locs, cfg):
    sp = SpeechObservation(True, 'come here', 'come_here', confidence=0.9)
    ge = GestureObservation(True, 'move_backward', confidence=0.8)
    est = fusion.fuse(sp, ge, NONE_H, locs, HUMAN, ROBOT, cfg)
    assert est.decision == CLARIFY and est.conflicts == ['speech_vs_gesture_action']
