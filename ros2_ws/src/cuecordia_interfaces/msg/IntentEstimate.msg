# Fused intent and the decision taken on it. Mirrors cuecordia_ai.types.IntentEstimate.
std_msgs/Header header
string action
string target          # location key in locations.yaml, or ""
float32 confidence
string decision        # EXECUTE | CLARIFY | REJECT
string[] candidates
float32[] probs        # aligned with candidates
string[] conflicts     # e.g. "speech_vs_gesture_target"
string explanation
string question        # clarification question when decision == CLARIFY
string[] options
bool has_goal
geometry_msgs/Point goal   # map frame, valid when has_goal
