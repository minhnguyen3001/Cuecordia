import os

import numpy as np

from cuecordia_navigation.map_metrics import FREE, OCC, UNKNOWN, compare, load_map, resample

GT = os.path.join(os.path.dirname(__file__), '..', 'maps', 'cuecordia_home.yaml')


def test_ground_truth_against_itself_is_perfect():
    truth, res, _ = load_map(GT)
    assert set(np.unique(truth)) == {FREE, UNKNOWN, OCC}
    assert compare(truth, truth, res) == {'precision': 1.0, 'boundary_recall': 1.0, 'free_coverage': 1.0}


def test_empty_map_scores_zero_recall_and_coverage():
    truth, res, _ = load_map(GT)
    m = compare(np.full_like(truth, UNKNOWN), truth, res)
    assert m['boundary_recall'] == 0 and m['free_coverage'] == 0


def test_resample_handles_offset_origin():
    src = np.array([[FREE, OCC]], dtype=np.uint8)  # cells x in [0,1) free, [1,2) occupied
    out = resample(src, 1.0, (0.0, 0.0), (1, 4), 0.5, (0.0, 0.0))
    assert out.tolist() == [[FREE, FREE, OCC, OCC]]
    out = resample(src, 1.0, (0.0, 0.0), (1, 2), 1.0, (1.0, 0.0))
    assert out.tolist() == [[OCC, UNKNOWN]]
