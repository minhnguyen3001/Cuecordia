# Head orientation. Mirrors cuecordia_ai.types.HeadPoseObservation.
std_msgs/Header header
bool available
float32 yaw            # rad relative to facing the robot, + = human's left
float32 pitch          # rad, + = up
float32 confidence     # [0, 1]
