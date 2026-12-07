"""cuecordia_ai dataclasses <-> cuecordia_interfaces messages (field names are identical)."""
import math

from cuecordia_ai import types
from cuecordia_interfaces.msg import GestureObservation, HeadPoseObservation, IntentEstimate, SpeechObservation
from geometry_msgs.msg import Point, PoseStamped


def speech_msg(obs, header):
    return SpeechObservation(header=header, available=obs.available, transcript=obs.transcript, action=obs.action,
                             target=obs.target, qualifier=obs.qualifier, confidence=float(obs.confidence),
                             mention=obs.mention)


def gesture_msg(obs, header):
    return GestureObservation(header=header, available=obs.available, gesture=obs.gesture,
                              pointing_angle=float(obs.pointing_angle), confidence=float(obs.confidence))


def head_msg(obs, header):
    return HeadPoseObservation(header=header, available=obs.available, yaw=float(obs.yaw),
                               pitch=float(obs.pitch), confidence=float(obs.confidence))


def pose_msg(pose, header):
    """Pose2D -> PoseStamped with a yaw-only quaternion."""
    msg = PoseStamped(header=header)
    msg.pose.position.x, msg.pose.position.y = float(pose.x), float(pose.y)
    msg.pose.orientation.z, msg.pose.orientation.w = math.sin(pose.heading / 2), math.cos(pose.heading / 2)
    return msg


# Messages carry float32; rounding to cuecordia_ai's own precision keeps threshold comparisons identical.
def speech_obs(m):
    return types.SpeechObservation(m.available, m.transcript, m.action, m.target, m.qualifier, round(m.confidence, 4), m.mention)


def gesture_obs(m):
    return types.GestureObservation(m.available, m.gesture, round(m.pointing_angle, 6), round(m.confidence, 4))


def head_obs(m):
    return types.HeadPoseObservation(m.available, round(m.yaw, 6), round(m.pitch, 6), round(m.confidence, 4))


def pose2d(m):
    """PoseStamped (yaw-only quaternion) -> Pose2D."""
    q = m.pose.orientation
    return types.Pose2D(m.pose.position.x, m.pose.position.y, 2 * math.atan2(q.z, q.w))


def intent_msg(est, header):
    return IntentEstimate(
        header=header, action=est.action, target=est.target, confidence=float(est.confidence), decision=est.decision,
        candidates=est.candidates, probs=[float(p) for p in est.probs], conflicts=est.conflicts,
        explanation=est.explanation, question=est.question, options=est.options, has_goal=est.goal is not None,
        goal=Point(x=float(est.goal[0]), y=float(est.goal[1])) if est.goal else Point())
