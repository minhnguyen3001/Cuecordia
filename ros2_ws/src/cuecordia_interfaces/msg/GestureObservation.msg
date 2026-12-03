# A classified hand gesture. Mirrors cuecordia_ai.types.GestureObservation.
std_msgs/Header header
bool available
string gesture         # none | point_left | point_right | stop | come_here | move_forward | move_backward
float32 pointing_angle # rad relative to the human's facing direction, + = human's left; NaN if not pointing
float32 confidence     # [0, 1]
