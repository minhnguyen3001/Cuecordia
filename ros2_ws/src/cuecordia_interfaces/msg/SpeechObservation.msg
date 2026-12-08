# A parsed spoken (or typed) instruction. Mirrors cuecordia_ai.types.SpeechObservation.
std_msgs/Header header
bool available
string transcript
string action          # go_to | stop | come_here | come_back | move_forward | move_backward | unknown
string target          # location key ("kitchen"), category ("table"), or ""
string qualifier       # nearest | left | right | deictic | several | ""
float32 confidence     # [0, 1]
bool mention           # a place came up in more than a plain command: ask before driving there
