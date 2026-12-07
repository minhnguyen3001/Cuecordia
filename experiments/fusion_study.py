#!/usr/bin/env python3
"""Phase 4 fusion study: does fusion beat single signals (RQ1), does asking prevent wrong moves (RQ2)?

  .venv/bin/python experiments/fusion_study.py

Writes experiments/results/fusion/{results.json,reliability.png}. Scenes are synthetic
(cuecordia_ai/dataset.py); every seed has its own training and test scenes, and no setting was tuned
on the results. Deterministic for the same library versions.
"""
import itertools
import json
import math
import pathlib

import numpy as np
import sklearn
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from cuecordia_ai import dataset, features, fusion
from cuecordia_ai.types import CLARIFY, EXECUTE
from cuecordia_ai.world import load_config, load_locations

OUT = pathlib.Path(__file__).resolve().parent / 'results' / 'fusion'
SEEDS, N_TRAIN, N_TEST, BINS = 10, 4000, 2000, 10
RULE_MODELS = {'A speech only': ('speech',), 'B pointing only': ('gesture',),
               'C speech + pointing': ('speech', 'gesture'), 'D all three, rules': features.MODALITIES}
LEARNED = ('E logistic regression', 'F small neural net')
FULL = "robot's full policy (D + checks)"
SUBSETS = ('all', 'every signal truthful', 'a signal misleads', 'speech and pointing both say where')
BUDGETS = (0.02, 0.05)    # shares of wrong moves at which models are compared like for like


def _credit(p: np.ndarray, target: int) -> float:
    """1 for the right argmax; 1/k when the target is one of k tied best (as a random pick would score)."""
    top = np.flatnonzero(np.isclose(p, p.max(), rtol=1e-9, atol=1e-12))
    return float(target in top) / len(top)


def _bin(p: np.ndarray) -> int:
    return min(int(float(p.max()) * BINS), BINS - 1)


def reliability(probs: list, targets: list) -> list:
    """[mean confidence, accuracy, count] for each non-empty confidence bin."""
    rows = [[] for _ in range(BINS)]
    for p, t in zip(probs, targets):
        if p is not None:
            rows[_bin(p)].append((float(p.max()), _credit(p, t)))
    return [[float(np.mean([c for c, _ in r])), float(np.mean([a for _, a in r])), len(r)] for r in rows if r]


def acted_at_budget(probs: list, targets: list, budget: float) -> np.ndarray:
    """Per scene, the share of it acted on when the most confident scenes are acted on until wrong moves would
    exceed `budget` (a share of all scenes). Scenes with the same confidence cannot be told apart by a threshold,
    so a tie counts at its average credit and a partly used tie acts on each of its scenes in part."""
    n, acted, wrong = len(targets), np.zeros(len(targets)), 0.0
    scored = sorted(((float(p.max()), i, _credit(p, targets[i])) for i, p in enumerate(probs) if p is not None),
                    key=lambda s: -s[0])
    for _, group in itertools.groupby(scored, key=lambda s: s[0]):
        group = list(group)
        miss = 1 - float(np.mean([c for *_, c in group]))
        k = len(group) if miss == 0 else min(len(group), math.floor((budget * n - wrong) / miss + 1e-9))
        acted[[i for _, i, _ in group]] = k / len(group)
        wrong += k * miss
        if k < len(group):
            break
    return acted


def _credits(probs: list, targets: list) -> np.ndarray:
    return np.array([0.0 if p is None else _credit(p, t) for p, t in zip(probs, targets)])


def correct_within(probs: list, targets: list, budget: float) -> float:
    """Share of all scenes acted on correctly if the most confident are acted on until wrong moves reach `budget`.

    Comparing at equal risk, because one fixed threshold means different things to differently calibrated models.
    """
    return float(acted_at_budget(probs, targets, budget) @ _credits(probs, targets)) / len(targets)


def misleading_wrong_at_budget(probs: list, targets: list, misleading: np.ndarray, budget: float) -> float:
    """Wrong moves among the misleading scenes, acting on the most confident scenes up to `budget` overall."""
    wrong = acted_at_budget(probs, targets, budget) * (1 - _credits(probs, targets))
    return float(wrong[misleading].sum() / max(misleading.sum(), 1))


def metrics(probs: list, targets: list, decision: dict) -> dict:
    """Shares of all scenes (ece: over scenes with evidence). probs[i] is None when nothing says where."""
    n = len(targets)
    out = dict.fromkeys(('accuracy', 'wrong_if_always_acting', 'wrong_action', 'correct_action', 'asks', 'no_evidence'), 0.0)
    for p, t in zip(probs, targets):
        if p is None:
            out['no_evidence'] += 1
            continue
        credit = _credit(p, t)
        out['accuracy'] += credit
        out['wrong_if_always_acting'] += 1 - credit
        second, first = np.sort(p)[-2:]
        if first >= decision['execute_min_posterior'] and first - second >= decision['execute_min_margin']:
            out['correct_action' if int(np.argmax(p)) == t else 'wrong_action'] += 1
        else:
            out['asks'] += 1
    out = {k: v / n for k, v in out.items()}
    rows = reliability(probs, targets)
    total = sum(r[2] for r in rows)
    out['ece'] = sum(abs(c - a) * k for c, a, k in rows) / total if total else 0.0
    for budget in BUDGETS:
        out[f'correct_at_{round(100 * budget)}pct_wrong'] = correct_within(probs, targets, budget)
    return out


def full_policy(scenes: list, locs: dict, cfg: dict) -> dict:
    """What the robot really does: fuse(), with its conflict question and "pointing alone -> confirm" rule."""
    out = dict.fromkeys(('wrong_action', 'correct_action', 'asks', 'no_evidence', 'wrong_without_pointing'), 0.0)
    for s in scenes:
        est = fusion.fuse(s.speech, s.gesture, s.head, locs, s.human, s.robot, cfg)
        if est.decision == EXECUTE:
            out['correct_action' if est.target == s.target else 'wrong_action'] += 1
            if est.target != s.target:     # part of wrong_action: nothing could have contradicted the words
                liks, _ = fusion.modality_likelihoods(s.speech, s.gesture, s.head, locs, s.human, cfg)
                out['wrong_without_pointing'] += 'gesture' not in liks
        else:
            out['asks' if est.decision == CLARIFY else 'no_evidence'] += 1
    return {k: v / len(scenes) for k, v in out.items()}


def _has_evidence(liks: dict) -> bool:
    return 'speech' in liks or 'gesture' in liks     # gaze alone never names a destination, as on the robot


def _softmax(z: np.ndarray) -> np.ndarray:
    e = np.exp(z - z.max())
    return e / e.sum()


def run_seed(seed: int, locs: dict, cfg: dict, n_train: int = N_TRAIN, n_test: int = N_TEST):
    """(test scenes, target indices, {model: probs per scene})."""
    keys = list(locs)
    train = dataset.sample(1000 + seed, n_train, locs, cfg)
    test = dataset.sample(seed, n_test, locs, cfg)
    xs, ys = [], []
    for s in train:
        x, liks = features.features(s.speech, s.gesture, s.head, locs, s.human, cfg)
        if _has_evidence(liks):
            xs.append(x)
            ys.append(np.arange(len(keys)) == keys.index(s.target))
    x_train, y_train = np.vstack(xs), np.concatenate(ys)
    # Each destination is one "is this the one?" row; softmax of the log-odds ranks the destinations of a scene.
    lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(x_train, y_train)
    mlp = make_pipeline(StandardScaler(), MLPClassifier((32, 32), early_stopping=True, max_iter=200,
                                                        random_state=seed)).fit(x_train, y_train)

    def mlp_log_odds(x):
        p = np.clip(mlp.predict_proba(x)[:, 1], 1e-12, 1 - 1e-12)
        return np.log(p / (1 - p))

    scorers = dict(zip(LEARNED, (lr.decision_function, mlp_log_odds)))
    probs = {name: [] for name in (*RULE_MODELS, *LEARNED)}
    for s in test:
        x, liks = features.features(s.speech, s.gesture, s.head, locs, s.human, cfg)
        for name, used in RULE_MODELS.items():
            sub = {m: v for m, v in liks.items() if m in used}
            probs[name].append(fusion.posterior(sub, cfg['weights']) if _has_evidence(sub) else None)
        for name, score in scorers.items():
            probs[name].append(_softmax(score(x)) if _has_evidence(liks) else None)
    return test, [keys.index(s.target) for s in test], probs


def _mean_ci(values: list) -> list:
    """[mean, half-width of the 95% t interval over seeds]."""
    half = stats.t.ppf(0.975, len(values) - 1) * np.std(values, ddof=1) / np.sqrt(len(values))
    return [round(float(np.mean(values)), 4), round(float(half), 4)]


def _plot(curves: dict, path: pathlib.Path) -> None:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(5.5, 5.5))
    ax.plot([0, 1], [0, 1], '--', color='grey', label='perfectly calibrated')
    for name, marker in zip(('D all three, rules', *LEARNED), 'os^'):
        rows = [r for r in curves[name] if r[2] >= 50]     # bins too small to read are left out
        ax.plot([r[0] for r in rows], [r[1] for r in rows], marker=marker, label=name)
    ax.set(xlabel="model's confidence in its top destination", ylabel='share of those that were right',
           xlim=(0, 1), ylim=(0, 1), title='Reliability on synthetic scenes (all seeds pooled)')
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=130)


def main() -> None:
    locs, cfg = load_locations(), load_config()
    per_seed = {name: {sub: [] for sub in SUBSETS} for name in (*RULE_MODELS, *LEARNED, FULL)}
    pooled = {name: ([], []) for name in (*RULE_MODELS, *LEARNED)}
    scenes_all, sizes = [], []
    # Added after review: on misleading scenes, with every model's threshold set so that its overall share of
    # wrong moves equals D's clear-winner rule on the same seed (like for like, not one fixed threshold).
    equal_risk = {name: [] for name in (*RULE_MODELS, *LEARNED)}
    for seed in range(SEEDS):
        test, targets, probs = run_seed(seed, locs, cfg)
        scenes_all += test
        misleading = np.array([s.speech_wrong or s.point_wrong for s in test])
        both = np.array([a is not None and b is not None
                         for a, b in zip(probs['A speech only'], probs['B pointing only'])])
        masks = (np.ones(len(test), bool), ~misleading, misleading, both)
        for sub, mask in zip(SUBSETS, masks):
            idx = np.flatnonzero(mask)
            for name, p in probs.items():
                per_seed[name][sub].append(metrics([p[i] for i in idx], [targets[i] for i in idx], cfg['decision']))
            per_seed[FULL][sub].append(full_policy([test[i] for i in idx], locs, cfg))
        budget = per_seed['D all three, rules']['all'][-1]['wrong_action']
        for name, p in probs.items():
            equal_risk[name].append(misleading_wrong_at_budget(p, targets, misleading, budget))
        for name, p in probs.items():
            pooled[name][0].extend(p)
            pooled[name][1].extend(targets)
        sizes.append({sub: int(mask.sum()) for sub, mask in zip(SUBSETS, masks)})
        print(f'seed {seed}: ' + '  '.join(f"{n[0]} {per_seed[n]['all'][-1]['accuracy']:.3f}" for n in probs))

    summary = {name: {sub: {k: _mean_ci([r[k] for r in rows]) for k in rows[0]} for sub, rows in subs.items()}
               for name, subs in per_seed.items()}
    names = {n[0]: n for n in pooled} | {'full': FULL}
    paired = {f'{metric}: {a} - {b}': _mean_ci([x[metric] - y[metric] for x, y in
                                                zip(per_seed[names[a]]['all'], per_seed[names[b]]['all'])])
              for metric, a, b in (('accuracy', 'C', 'A'), ('accuracy', 'C', 'B'), ('accuracy', 'D', 'C'),
                                   ('accuracy', 'E', 'D'), ('accuracy', 'F', 'D'),
                                   ('correct_at_2pct_wrong', 'E', 'D'), ('correct_at_2pct_wrong', 'F', 'D'),
                                   ('correct_at_5pct_wrong', 'E', 'D'), ('correct_at_5pct_wrong', 'F', 'D'),
                                   ('wrong_action', 'full', 'D'), ('asks', 'full', 'D'))}
    misleading_at_equal_risk = {
        'models': {name: _mean_ci(v) for name, v in equal_risk.items()},
        'paired': {f'{a} - D': _mean_ci([x - y for x, y in zip(equal_risk[names[a]], equal_risk['D all three, rules'])])
                   for a in ('E', 'F')},
        'per_seed': equal_risk}
    n = len(scenes_all)
    data = {
        'target_share': {k: round(sum(s.target == k for s in scenes_all) / n, 4) for k in locs},
        'available_share': {m: round(sum(getattr(s, m).available for s in scenes_all) / n, 4) for m in features.MODALITIES},
        'speech_wrong_share': round(sum(s.speech_wrong for s in scenes_all) / n, 4),
        'point_wrong_share': round(sum(s.point_wrong for s in scenes_all) / n, 4),
        'subset_sizes_per_seed': sizes,
    }
    curves = {name: [[round(c, 4), round(a, 4), k] for c, a, k in reliability(*pooled[name])] for name in pooled}
    OUT.mkdir(parents=True, exist_ok=True)
    result = {'setup': {'seeds': SEEDS, 'train_scenes': N_TRAIN, 'test_scenes': N_TEST, 'sklearn': sklearn.__version__,
                        'decision': cfg['decision']},
              'assumptions': dataset.ASSUMPTIONS, 'data': data, 'summary': summary,
              'paired_differences': paired, 'misleading_wrong_at_equal_risk': misleading_at_equal_risk,
              'reliability': curves, 'per_seed': per_seed}
    (OUT / 'results.json').write_text(json.dumps(result, indent=1) + '\n')
    _plot(curves, OUT / 'reliability.png')

    print(json.dumps(data, indent=1))
    for sub in SUBSETS:
        print(f'\n== {sub} ==')
        for name, subs in summary.items():
            print(f'{name:34s}' + '  '.join(f'{k} {100 * m:5.1f}±{100 * h:.1f}' for k, (m, h) in subs[sub].items()))
    print('\npaired differences (points):')
    for k, (m, h) in paired.items():
        print(f'  {k:40s}{100 * m:7.2f} ±{100 * h:.2f}')
    print("\nwrong moves on misleading scenes, each at D's overall wrong-move share (%):")
    for k, (m, h) in (misleading_at_equal_risk['models'] | misleading_at_equal_risk['paired']).items():
        print(f'  {k:40s}{100 * m:7.2f} ±{100 * h:.2f}')


if __name__ == '__main__':
    main()
