"""Phase 4: scene sampler, candidate features and study metrics."""
import importlib.util
import pathlib

import numpy as np
import pytest

from cuecordia_ai import dataset, features, fusion
from cuecordia_ai.speech import parse

STUDY = pathlib.Path(__file__).resolve().parents[2] / 'experiments' / 'fusion_study.py'


def _study():
    spec = importlib.util.spec_from_file_location('fusion_study', STUDY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _dicts(scenes):
    return [dataset.to_record(s) for s in scenes]


def test_same_seed_same_scenes(locs, cfg):
    assert _dicts(dataset.sample(3, 50, locs, cfg)) == _dicts(dataset.sample(3, 50, locs, cfg))
    assert _dicts(dataset.sample(3, 50, locs, cfg)) != _dicts(dataset.sample(4, 50, locs, cfg))


def test_scene_mix(locs, cfg):
    scenes = dataset.sample(0, 3000, locs, cfg)
    targets = [s.target for s in scenes]
    assert set(targets) == set(locs)
    assert min(targets.count(k) for k in locs) > 0.7 * len(scenes) / len(locs)
    assert all(s.speech.available or s.gesture.available for s in scenes)
    for modality in ('speech', 'gesture', 'head'):
        share = sum(getattr(s, modality).available for s in scenes) / len(scenes)
        assert 0.4 < share < 0.98, modality
    assert any(s.speech_wrong for s in scenes) and any(s.point_wrong for s in scenes)


def test_misleading_label_follows_what_was_heard(locs, cfg):
    """The study splits scenes on this label, so words naming a place must agree with it."""
    named = [s for s in dataset.sample(0, 20000, locs, cfg) if s.speech.target in locs]
    assert all(s.speech_wrong == (s.speech.target != s.target) for s in named)
    vague = [s for s in dataset.sample(0, 20000, locs, cfg)
             if s.speech.transcript == f'go to that {locs[s.target].category}']
    assert vague and not any(s.speech_wrong for s in vague)


def test_every_alias_names_its_own_place(locs, cfg):
    """A generator phrase that parses to another place would be unlabelled noise."""
    for key, loc in locs.items():
        for alias in loc.aliases:
            obs = parse(f'go to the {alias}', locs, cfg)
            assert (obs.action, obs.target) == ('go_to', key), alias


def test_feature_shape_and_masks(locs, cfg):
    for s in dataset.sample(1, 200, locs, cfg):
        x, liks = features.features(s.speech, s.gesture, s.head, locs, s.human, cfg)
        assert x.shape == (len(locs), len(features.NAMES))
        assert np.isfinite(x).all()
        for m in features.MODALITIES:
            column = x[:, features.NAMES.index(f'{m}_available')]
            assert (column == float(m in liks)).all()


def test_posterior_matches_the_robot(locs, cfg):
    """The study's rule-based model D must be the same arithmetic the robot runs."""
    checked = 0
    for s in dataset.sample(2, 300, locs, cfg):
        est = fusion.fuse(s.speech, s.gesture, s.head, locs, s.human, s.robot, cfg)
        if not est.probs:
            continue
        liks, _ = fusion.modality_likelihoods(s.speech, s.gesture, s.head, locs, s.human, cfg)
        assert [round(float(p), 4) for p in fusion.posterior(liks, cfg['weights'])] == est.probs
        checked += 1
    assert checked > 100


def test_metrics_on_a_hand_worked_case(cfg):
    st = _study()
    # confident right, confident wrong, two-way tie containing the target, no evidence
    probs = [np.array([0.9, 0.05, 0.05]), np.array([0.8, 0.1, 0.1]), np.array([0.5, 0.5, 0.0]), None]
    m = st.metrics(probs, [0, 1, 1, 2], cfg['decision'])
    assert m['accuracy'] == pytest.approx((1 + 0 + 0.5 + 0) / 4)
    assert m['wrong_if_always_acting'] == pytest.approx((0 + 1 + 0.5) / 4)
    assert m['wrong_action'] == pytest.approx(1 / 4)
    assert m['correct_action'] == pytest.approx(1 / 4)
    assert m['asks'] == pytest.approx(1 / 4)
    assert m['no_evidence'] == pytest.approx(1 / 4)
    assert m['ece'] == pytest.approx((0.1 + 0.8 + 0.0) / 3)
    # acting on the most confident first: only the first fits a 2% budget, all three fit 40%
    assert st.correct_within(probs, [0, 1, 1, 2], 0.02) == pytest.approx(1 / 4)
    assert st.correct_within(probs, [0, 1, 1, 2], 0.40) == pytest.approx(1.5 / 4)


def test_tied_confidences_are_acted_on_together(cfg):
    """A confidence threshold cannot pick the right scene out of a tie: each tied scene counts at the group's average."""
    st = _study()
    probs = [np.array([0.9, 0.1]), np.array([0.9, 0.1])]       # same confidence, one right, one wrong
    assert st.correct_within(probs, [0, 1], 0.25) == pytest.approx(0.25)
    assert st.correct_within(probs[::-1], [1, 0], 0.25) == pytest.approx(0.25)   # order of the scenes does not matter
    assert st.correct_within(probs, [0, 1], 0.5) == pytest.approx(0.5)


def test_misleading_wrong_moves_at_equal_risk(cfg):
    st = _study()
    probs = [np.array([0.95, 0.05]), np.array([0.9, 0.1]), np.array([0.8, 0.2]), np.array([0.6, 0.4])]
    targets = [0, 1, 1, 0]
    misleading = np.array([False, True, True, False])
    # budget of one wrong move in four: acts on the first two scenes only
    assert list(st.acted_at_budget(probs, targets, 0.25)) == [1.0, 1.0, 0.0, 0.0]
    assert st.misleading_wrong_at_budget(probs, targets, misleading, 0.25) == pytest.approx(1 / 2)
