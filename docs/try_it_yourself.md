# Try Cuecordia yourself

Pick the path that fits how much time you have:

| Time | Path | You need |
|---|---|---|
| 1 minute | [0. The website](#0-the-interactive-website): talk to the robot in your browser | a browser |
| 5 minutes | [1. Automated tests](#1-run-the-automated-tests-2-minutes-no-window): see everything pass | Docker |
| 15 minutes | [2. Drive the real simulation](#2-watch-and-drive-the-robot-in-your-browser) and [3. a measured tour](#3-send-the-robot-on-a-measured-tour) | Docker |
| 5 minutes | [5. Replay perception scenarios in ROS](#5-replay-perception-scenarios-in-ros) | Docker |
| 5 minutes | [6. Instruct the robot in ROS](#6-instruct-the-robot-in-ros): it asks, you answer, it drives | Docker |

Docker paths: start Docker Desktop (`open -a Docker` on macOS). First time only:
`scripts/cuecordia.sh image && scripts/cuecordia.sh build` (about 5 GB, a few minutes).

## 0. The interactive website

Open **https://minhnguyen3001.github.io/Cuecordia/**, or run it from your copy of the repo:
```bash
python3 -m http.server 8000 --directory web     # then open http://localhost:8000
```
Type or say an instruction (or click an example), pick what your hand and gaze do, or turn on your camera.
The robot responds by itself as soon as your signals settle: it drives, or asks which place you meant.
Enter or **Send again** repeats an instruction (Enter also skips the short wait after typing).
Questions ("where is the kitchen?"), "later" and "don't" never start a move, and typing "don't" while the robot is
driving stops it. The moon/sun button switches between light and dark themes.
Things to try:
- "Go to the nearest table" with your hand down, then drag yourself or the robot: the guess changes.
- Choose **Point**, drag the teal handle at the other table: the robot asks instead of guessing.
- Open **How reliable are the sensors?** and lower speech recognition: watch it stop acting.
- Click any **research case**; the check mark confirms the page agrees with the Python code.

Microphone and camera buttons appear in Chrome/Edge when the page is served from localhost or https.
Logic tests: `node --test web/tests/*.test.mjs` (needs Node 18+).

## 1. Run the automated tests (2 minutes, no window)

```bash
scripts/cuecordia.sh test
```
Expect `Summary: N tests, 0 errors, 0 failures`. This boots Gazebo headless, checks every sensor,
drives the robot, and sends Nav2 from the lobby to the kitchen, judged on Gazebo's true robot pose.

## 2. Watch and drive the robot in your browser

Terminal 1:
```bash
scripts/cuecordia.sh view
```
Wait for `Viewer ready`, then open **http://localhost:6080/vnc.html** and click **Connect**.
You get a desktop with three windows (give it ~30–60 s to load):

| Window | What to do |
|---|---|
| **RViz** (left: map, robot, LiDAR, costmaps) | Click **Nav2 Goal** in the toolbar, then click-and-drag on the map (drag sets the final heading): the robot plans and drives there. The Navigation 2 panel shows progress. |
| **Gazebo** (top right: 3D world) | Watch the robot and the two orange pedestrians. Orbit with left-drag, zoom with scroll. |
| **Teleop** (bottom right) | Click it to focus, then drive by hand: hold `i` forward, `,` back, `j`/`l` turn; `k` stop. The robot stops half a second after the last key. (Don't mix with Nav2 goals.) |

The robot starts in the lobby (bottom-left). Rooms: living room with two tables (top-left),
kitchen (top-right), corridor (middle), meeting room (bottom-right).

Lighter options: `scripts/cuecordia.sh view gui:=false` (no Gazebo window, RViz only, much less CPU),
`scripts/cuecordia.sh view slam:=true` (build the map live in RViz while you drive),
`scripts/cuecordia.sh view yield_to_robot:=false` (pedestrians no longer stop for the robot).

## 3. Send the robot on a measured tour

While `view` runs, in terminal 2:
```bash
scripts/cuecordia.sh tour kitchen table_left home     # or no names = all 9 destinations
```
Each goal prints success, time, path length, final error against the true pose, recoveries and
minimum LiDAR clearance, followed by a summary. Destination names are in
`ros2_ws/src/cuecordia_simulation/config/locations.yaml`.

## 4. Poke around

```bash
scripts/cuecordia.sh attach            # shell inside the running container
ros2 topic list
ros2 topic hz /scan
ros2 topic echo /cuecordia/ground_truth_pose --once
```

## 5. Replay perception scenarios in ROS

The 12 research scenarios (the same ones as on the website) can be published as ROS messages:
```bash
scripts/cuecordia.sh shell
ros2 run cuecordia_perception scenario_player --ros-args -p scenario:=speech_gesture_conflict &
ros2 topic echo /cuecordia/gesture --once      # gesture: point_right, pointing_angle: -0.90, confidence: 0.78
```
Leave out `-p scenario:=...` to cycle through all 12 (one per second). Topics: `/cuecordia/speech`, `/cuecordia/gesture`,
`/cuecordia/head_pose`, `/cuecordia/human_pose`, `/cuecordia/scenario`. Scenario definitions: `cuecordia_ai/cuecordia_ai/scenarios.yaml`.

## 6. Instruct the robot in ROS

Automatic check of the whole system (Gazebo, Nav2, fusion, task manager), no window:
```bash
scripts/cuecordia.sh e2e
```
It gives the robot conflicting words and pointing, answers its question, stops it mid-drive, and checks on the
simulator's true position where it ends up. Records: `experiments/results/e2e/dialogue.json`. Its stop is sent as an
answer (`/cuecordia/answer`), not through the speech topic or fusion (those paths have their own node tests), and how
long or how far the robot takes to stop is not measured.

By hand, with the same system inside the container:
```bash
scripts/cuecordia.sh shell
ros2 launch cuecordia_bringup cuecordia.launch.py scenario:=speech_gesture_conflict > /tmp/system.log 2>&1 &
ros2 topic echo /cuecordia/robot_say &         # what the robot says
# wait for the question (the scenario is played once, 60 s after start), then:
ros2 topic pub --once /cuecordia/answer std_msgs/msg/String "{data: 'east table'}"
ros2 service call /cuecordia/cancel std_srvs/srv/Trigger      # stop at any time
```
The scenario plays once (`period:=<seconds>` sets when). To instruct again, play it once more from a second shell:
`ros2 run cuecordia_perception scenario_player --ros-args -p scenario:=speech_gesture_conflict -p repeat:=false -p use_sim_time:=true`.

Answers are read cautiously: a place name or "yes" (when one place was offered) is acted on; "no", "not the
kitchen", two places at once or anything unclear make the robot stay or ask again; "stop" always stops.

## 7. Talking to the website in other languages

Typed words are recognised in any of these languages by themselves. For the microphone, first pick the language and
accent above the text box, then press it (Chrome, Edge or Safari).

| Language | To the kitchen | Stop |
|---|---|---|
| English | Go to the kitchen | stop |
| Tiếng Việt | Đi đến nhà bếp | dừng lại |
| 中文 | 去厨房 | 停下 |
| Español | Ve a la cocina | detente |
| Français | Va à la cuisine | arrête |
| हिन्दी | रसोई में जाओ | रुको |
| 日本語 | 台所に行って | 止まって |
| 한국어 | 부엌으로 가 | 멈춰 |
| Русский | Иди на кухню | стой |

- The robot **answers in English**, and you answer its questions by clicking, or by saying "yes" or "no" in English.
  "Yes" counts only when the robot offered a single choice, within 30 seconds. Typing it and pressing Enter works too, except for the
  AI model's questions, which disappear as soon as you type.
- If your sentence holds more than a place and a plain request ("we ate in the kitchen yesterday"), the robot asks
  before driving. The words it treats as politeness are the `polite` lists in the file below.
- Japanese is told apart from Chinese by its kana: a sentence written only in kanji ("停止") is read as Chinese.
- The word lists have not been checked by native speakers. Where unsure, they err towards not moving: for example
  Japanese "台所に行ってくれない？" ("won't you go to the kitchen?") holds a "not" and is not obeyed.
- Known gap: Korean "부엌에 가" means both "go to the kitchen" and "going to the kitchen?". If the recogniser writes
  no "?", the robot goes.
- The word lists are in `cuecordia_ai/cuecordia_ai/languages.json`. Add a phrase there, then run
  `.venv/bin/python scripts/build_web_data.py` and both test commands.
- How well it hears depends on your browser's recogniser and microphone. **This has not been measured.** To check it,
  say the two sentences above at a quiet, normal and loud voice, then again with music or talk in the room, and note
  which ones appear correctly in the text box.

## 8. Saying anything: the optional AI model

The word lists understand set phrases. For everything else, press **Understand any sentence** on the website. It
downloads a free open model (Qwen 3.5 2B, Apache-2.0 licence, about 1.1 GB, once) and runs it on your own computer.
It needs a browser with WebGPU (recent Chrome or Edge) and a few gigabytes of free graphics memory; the button is hidden
where WebGPU is missing. Then type or say a sentence and press Enter.

- Try "I'm parched, could you head where the water is" or "your battery must be low, go and recharge".
- The model **never moves the robot on its own say-so**: it asks, and you click the place to confirm. It acts on a stop
  at once.
- Stops and short commands are still answered instantly by the word lists. Longer sentences go to the model, which takes
  a few seconds. If the lists read it as a plain command and the model agrees, the robot just goes.
- For a longer typed sentence, press Enter: the robot does not act on it while you are still typing.
- A sentence with "don't" never becomes a question about moving.
- It can misread you. How often is measured in [experiments.md](experiments.md#m1-free-form-sentences-with-a-small-language-model).

## Troubleshooting

- **Page doesn't load:** wait until terminal 1 prints `Viewer ready`; make sure nothing else uses port 6080.
- **"container name cuecordia_view already in use":** a previous viewer is still running: `docker rm -f cuecordia_view`.
- **Slow or choppy:** software rendering on CPU. Use `gui:=false`, or close the Gazebo window.
- **Stop everything:** Ctrl-C in terminal 1 (the container is removed automatically).
