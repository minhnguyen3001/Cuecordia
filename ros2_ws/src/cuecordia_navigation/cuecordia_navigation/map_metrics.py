"""Compare an occupancy map (e.g. from SLAM Toolbox) against the ground-truth map.

  ros2 run cuecordia_navigation compare_maps slam_map.yaml [ground_truth.yaml] [--offset X Y]

--offset shifts the test map's origin into world coordinates (a SLAM map's frame is the robot's
start pose, e.g. --offset -4.5 -2.5 for the default spawn; start yaw must be 0).

Metrics (all cells resampled into the ground-truth grid by world coordinates):
  precision        SLAM-occupied cells within `tol` of a ground-truth obstacle
  boundary_recall  ground-truth obstacle surface cells (touching free space) within `tol` of a SLAM obstacle
  free_coverage    ground-truth free cells that SLAM marks free (how much was explored)
"""
import os
import sys
from typing import Tuple

import numpy as np
import yaml

FREE, UNKNOWN, OCC = 0, 1, 2


def load_map(yaml_path: str) -> Tuple[np.ndarray, float, Tuple[float, float]]:
    """Return (labels[row, col] with row 0 = min y, resolution, origin_xy)."""
    with open(yaml_path) as f:
        meta = yaml.safe_load(f)
    with open(os.path.join(os.path.dirname(os.path.abspath(yaml_path)), meta['image']), 'rb') as f:
        data = f.read()
    # P5 header: magic, width, height, maxval, separated by whitespace (no comments in Nav2 output)
    parts = data.split(maxsplit=4)
    if parts[0] != b'P5':
        raise ValueError(f'{meta["image"]}: only binary PGM (P5) is supported')
    w, h, maxval = int(parts[1]), int(parts[2]), int(parts[3])
    pix = np.frombuffer(parts[4][:w * h], dtype=np.uint8).reshape(h, w)[::-1]
    occ = pix / maxval if meta.get('negate', 0) else (maxval - pix) / maxval
    labels = np.full(pix.shape, UNKNOWN, dtype=np.uint8)
    labels[occ > meta['occupied_thresh']] = OCC
    labels[occ < meta['free_thresh']] = FREE
    return labels, float(meta['resolution']), (float(meta['origin'][0]), float(meta['origin'][1]))


def resample(src, src_res, src_origin, shape, res, origin) -> np.ndarray:
    """Nearest-cell lookup of `src` at the cell centres of the target grid; outside -> UNKNOWN."""
    rows, cols = np.indices(shape)
    x = origin[0] + (cols + 0.5) * res
    y = origin[1] + (rows + 0.5) * res
    c = np.floor((x - src_origin[0]) / src_res).astype(int)
    r = np.floor((y - src_origin[1]) / src_res).astype(int)
    inside = (r >= 0) & (r < src.shape[0]) & (c >= 0) & (c < src.shape[1])
    out = np.full(shape, UNKNOWN, dtype=np.uint8)
    out[inside] = src[r[inside], c[inside]]
    return out


def dilate(mask: np.ndarray, cells: int) -> np.ndarray:
    out = mask.copy()
    for dr in range(-cells, cells + 1):
        for dc in range(-cells, cells + 1):
            out |= np.roll(np.roll(mask, dr, axis=0), dc, axis=1)
    return out


def compare(test: np.ndarray, truth: np.ndarray, res: float, tol: float = 0.1) -> dict:
    k = max(1, round(tol / res))
    t_occ, s_occ = truth == OCC, test == OCC
    surface = t_occ & dilate(truth == FREE, 1)
    return {
        'precision': float((s_occ & dilate(t_occ, k)).sum() / max(s_occ.sum(), 1)),
        'boundary_recall': float((surface & dilate(s_occ, k)).sum() / max(surface.sum(), 1)),
        'free_coverage': float(((truth == FREE) & (test == FREE)).sum() / max((truth == FREE).sum(), 1)),
    }


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('test_map')
    ap.add_argument('truth_map', nargs='?')
    ap.add_argument('--offset', nargs=2, type=float, default=(0.0, 0.0), metavar=('X', 'Y'))
    a, _ = ap.parse_known_args()
    args = [a.test_map] + ([a.truth_map] if a.truth_map else [])
    if len(args) > 1:
        truth_path = args[1]
    else:
        from ament_index_python.packages import get_package_share_directory
        truth_path = os.path.join(get_package_share_directory('cuecordia_navigation'), 'maps', 'cuecordia_home.yaml')
    truth, res, origin = load_map(truth_path)
    test, tres, torigin = load_map(args[0])
    torigin = (torigin[0] + a.offset[0], torigin[1] + a.offset[1])
    metrics = compare(resample(test, tres, torigin, truth.shape, res, origin), truth, res)
    print(yaml.safe_dump(metrics, sort_keys=False))
