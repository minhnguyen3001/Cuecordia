"""Per-destination features for learned fusion, built from the same likelihoods the rule-based fusion uses.

One row per destination, so a model scores destinations with shared weights and cannot memorise which
place is popular. Per modality: available, confidence, log-likelihood, confidence x log-likelihood and
likelihood relative to the best destination (all zero when the modality says nothing about where).
"""
from typing import Dict, Tuple

import numpy as np

from cuecordia_ai import fusion
from cuecordia_ai.types import GestureObservation, HeadPoseObservation, Pose2D, SpeechObservation
from cuecordia_ai.world import Location

MODALITIES = ('speech', 'gesture', 'head')
FIELDS = ('available', 'confidence', 'log_lik', 'conf_log_lik', 'rel_lik')
NAMES = tuple(f'{m}_{f}' for m in MODALITIES for f in FIELDS)


def features(speech: SpeechObservation, gesture: GestureObservation, head: HeadPoseObservation,
             locs: Dict[str, Location], human: Pose2D, cfg: dict) -> Tuple[np.ndarray, dict]:
    """(len(locs) x len(NAMES) matrix, {modality: (likelihood, confidence)})."""
    liks, _ = fusion.modality_likelihoods(speech, gesture, head, locs, human, cfg)
    x = np.zeros((len(locs), len(NAMES)))
    for i, m in enumerate(MODALITIES):
        if m in liks:
            lik, conf = liks[m]
            block = x[:, i * len(FIELDS):(i + 1) * len(FIELDS)]
            block[:, 0], block[:, 1] = 1.0, conf
            block[:, 2], block[:, 3], block[:, 4] = np.log(lik), conf * np.log(lik), lik / lik.max()
    return x, liks
