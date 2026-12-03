"""Head yaw/pitch from five face landmarks with a fixed 3D face model (weak perspective).

Input: image points of an UNMIRRORED camera facing the person, keys
  left_eye, right_eye   outer eye corners (the person's left eye appears at image +x)
  nose                  nose tip
  mouth_left, mouth_right
(MediaPipe FaceMesh indices: 263, 33, 1, 291, 61.)

Model, in units of the outer-eye-corner distance: eyes on the x axis, nose tip 0.45 below the eye line
and 0.5 in front of it. Under weak perspective the nose offset from the eye midpoint gives
  yaw   (+ = person turns to their left) and pitch (+ = looking up)
in closed form from the nose offset relative to the eye midpoint (see estimate()).
Exact for the model; real faces deviate (roughly +-10 deg), so the output is evidence, not truth.
Confidence falls quadratically to 0 at max_reliable_yaw, where landmarks self-occlude.
"""
import math
from typing import Dict, Tuple

from cuecordia_ai.types import HeadPoseObservation

NOSE_DEPTH, NOSE_DROP = 0.5, 0.45
MODEL = {'left_eye': (0.5, 0.0, 0.0), 'right_eye': (-0.5, 0.0, 0.0), 'nose': (0.0, NOSE_DROP, -NOSE_DEPTH),
         'mouth_left': (0.35, 0.9, -0.05), 'mouth_right': (-0.35, 0.9, -0.05)}
Point2 = Tuple[float, float]


def estimate(pts: Dict[str, Point2], cfg: dict, detector_score: float = 1.0) -> HeadPoseObservation:
    if not pts or any(k not in pts for k in ('left_eye', 'right_eye', 'nose')):
        return HeadPoseObservation()
    (lx, ly), (rx, ry), (nx, ny) = pts['left_eye'], pts['right_eye'], pts['nose']
    eye_d = math.hypot(lx - rx, ly - ry)
    if eye_d < 1e-6:
        return HeadPoseObservation()
    mx, my = (lx + rx) / 2, (ly + ry) / 2
    ox, oy = (nx - mx) / eye_d, (ny - my) / eye_d
    # With unit scale: eye_d = cos(yaw), ox = D*tan(yaw), oy = Y/cos(yaw), where (D, Y) is the nose's
    # (depth, drop) after pitching, a rotation of (NOSE_DEPTH, NOSE_DROP), so D^2 + Y^2 = R^2.
    # Eliminating D, Y gives a quadratic in t = cos^2(yaw); take the root in (0, 1].
    r2 = NOSE_DROP ** 2 + NOSE_DEPTH ** 2
    big_s = ox * ox + oy * oy + r2
    t = min(1.0, 2 * r2 / (big_s + math.sqrt(max(big_s * big_s - 4 * oy * oy * r2, 0.0))))
    yaw = math.copysign(math.acos(math.sqrt(t)), ox)
    drop = oy * math.cos(yaw)
    depth = math.sqrt(max(r2 - drop * drop, 0.0))     # nose stays in front of the eyes
    pitch = math.atan2(NOSE_DROP, NOSE_DEPTH) - math.atan2(drop, depth)
    lim = math.radians(cfg['head']['max_reliable_yaw_deg'])
    conf = max(0.0, 1.0 - (yaw / lim) ** 2) * detector_score
    return HeadPoseObservation(available=True, yaw=round(yaw, 6), pitch=round(pitch, 6), confidence=round(conf, 4))


def synthetic_face(yaw: float, pitch: float = 0.0, scale: float = 0.1,
                   center: Point2 = (0.5, 0.45)) -> Dict[str, Point2]:
    """Project the face model rotated by pitch then yaw (orthographic, image y down)."""
    out = {}
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    for k, (x, y, z) in MODEL.items():
        y, z = y * cp + z * sp, -y * sp + z * cp        # pitch about x (+ = up, since image y is down)
        x, z = x * cy - z * sy, x * sy + z * cy         # yaw about y (+ = towards image +x)
        out[k] = (center[0] + x * scale, center[1] + y * scale)
    return out
