"""cuecordia_ai dataclasses -> cuecordia_interfaces messages (field names are identical)."""
import math

from cuecordia_interfaces.msg import GestureObservation, HeadPoseObservation, SpeechObservation
from geometry_msgs.msg import PoseStamped


def speech_msg(obs, header):
    return SpeechObservation(header=header, available=obs.available, transcript=obs.transcript, action=obs.action,
                             target=obs.target, qualifier=obs.qualifier, confidence=float(obs.confidence))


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
