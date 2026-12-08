# Cuecordia system design

This page explains how Cuecordia is built, from the big picture down to message fields.
Read the first two diagrams for the overview; the rest is for people working on the code.

**Legend used in every diagram:** solid green boxes are built and tested; dashed grey boxes are planned.

## 1. The big picture

```mermaid
flowchart TB
    subgraph IN["Human input"]
        direction LR
        mic["🎤 Microphone / typed text"]
        cam["📷 Webcam"]
        rep["📼 Scenario replay"]
    end

    subgraph AI["cuecordia_ai: plain Python, no ROS"]
        direction LR
        sp["🗣️ Speech parser"]
        ge["👉 Gesture classifier"]
        hp["👀 Head-pose estimator"]
        fu["⚖️ Fusion + decision<br/>Go / Ask / Won't act"]
        sp --> fu
        ge --> fu
        hp --> fu
    end

    subgraph ROS["ROS 2 Jazzy"]
        direction LR
        per["cuecordia_perception<br/>scenario player"]
        fn["cuecordia_intent_fusion"]
        tm["cuecordia_task_manager<br/>clarify or execute"]
        nav["Nav2 + AMCL / SLAM"]
        per --> fn --> tm --> nav
    end

    sim["🏠 Gazebo Harmonic<br/>robot + home + pedestrians"]
    web["🌐 Website<br/>same logic in JavaScript"]

    IN --> AI
    rep --> per
    AI -. used by .-> per
    AI -. used by .-> fn
    nav -->|/cmd_vel| sim
    sim -->|/scan /odom /tf| nav
    AI -. ported to .-> web

    classDef done fill:#e3efdf,stroke:#4f7a4a,color:#1d2a1b
    classDef planned fill:#f1f1f1,stroke:#999,stroke-dasharray:4 3,color:#666
    class mic,rep,sp,ge,hp,fu,per,fn,tm,nav,sim,web done
    class cam planned
```

The design rule behind it: **all the thinking lives in `cuecordia_ai`, a plain Python package**. ROS nodes only
convert messages and call into it, and the website runs a line-by-line JavaScript copy of it. That keeps the
logic testable in under a second on any laptop, and guarantees that the website, the tests and the robot agree.

The webcam is marked planned for the Python side; the website already supports it in the browser.

## 2. How the robot decides

Every signal gives a probability for each of the 9 named places. The robot multiplies them together, each weighted
by how reliably it was sensed (gaze gets half weight), and then applies these rules **in order**:

```mermaid
flowchart TD
    A([New observations]) --> B{"Stop word or<br/>raised palm?"}
    B -->|yes| STOP["⛔ Stop now"]
    B -->|no| C{"Simple move?<br/>come here / back,<br/>forward / backward"}
    C -->|yes| MOVE["✅ Do it"]
    C -->|no| D{"Words and pointing<br/>name different places?"}
    D -->|yes| ASK1["❓ Ask: which one?"]
    D -->|no| E{"Best place ≥ 70%<br/>and ≥ 30 points ahead?"}
    E -->|yes| F{"Only pointing,<br/>no words?"}
    F -->|no| GO["✅ Go there"]
    F -->|yes| ASK2["❓ Confirm first"]
    E -->|no| G{"Any place<br/>≥ 15% likely?"}
    G -->|yes| ASK3["❓ Offer the top 2–3"]
    G -->|no| REJ["⛔ Say it didn't understand"]

    classDef go fill:#e3efdf,stroke:#4f7a4a
    classDef ask fill:#f6ecd5,stroke:#b8862b
    classDef no fill:#f3e0e0,stroke:#9c3b3b
    class MOVE,GO go
    class ASK1,ASK2,ASK3 ask
    class STOP,REJ no
```

All thresholds live in one file, [`cuecordia_ai/cuecordia_ai/config.json`](../cuecordia_ai/cuecordia_ai/config.json).

| Signal | How it becomes a probability per place |
|---|---|
| Speech | a named place gets 90%; "nearest table" prefers tables closer to the person; "left/right" picks the side; a fuzzy (misheard) match counts 15% less |
| Pointing | the closer a place lies to the pointing line, the higher (Gaussian, σ = 15°) |
| Gaze | same as pointing but wider (σ = 30°), ignored when the head is turned more than 60° |
| Combining | Σ weight × confidence × log-probability, then normalised; weights: speech 1, pointing 1, gaze 0.5 |

A **conflict** means speech and pointing are both reasonably confident (≥ 0.5), favour different places, and each
gives the other's favourite less than a quarter of its own favourite's probability.

## 3. One instruction, start to finish

What happens when you say "go to the east table" while pointing at the west table. The ROS nodes and the website
both behave this way. An answer goes back through the same fusion as any other instruction.

```mermaid
sequenceDiagram
    actor U as You
    participant P as Perception
    participant F as Fusion
    participant T as Task manager
    participant N as Nav2
    participant G as Gazebo robot

    U->>P: "Go to the east table" + points west
    P->>F: speech: go_to table_right (0.93)<br/>gesture: point (0.78)
    F->>F: east 59%, west 32% → conflict
    F->>T: decision CLARIFY, options [east, west]
    T->>U: "You said east but pointed west. Which one?"
    U->>T: "West table"
    T->>F: speech: go_to table_left (1.0)
    F->>T: decision EXECUTE
    T->>N: NavigateToPose(west table)
    N->>G: /cmd_vel
    G-->>N: /scan, /odom
    N-->>T: succeeded
    T->>U: "I'm there."
```

## 4. Code structure (UML)

Classes and main functions in `cuecordia_ai`. Every observation carries `available` and `confidence`,
so the fusion always knows what is missing and how much to trust what is there.

```mermaid
classDiagram
    direction LR
    class SpeechObservation {
        bool available
        str transcript
        str action
        str target
        str qualifier
        float confidence
        bool mention
    }
    class GestureObservation {
        bool available
        str gesture
        float pointing_angle
        float confidence
    }
    class HeadPoseObservation {
        bool available
        float yaw
        float pitch
        float confidence
    }
    class IntentEstimate {
        str action
        str target
        float confidence
        str decision
        List~str~ candidates
        List~float~ probs
        List~str~ conflicts
        str explanation
        str question
        List~str~ options
    }
    class Location {
        str key
        str label
        str category
        str room
        tuple point
        tuple aliases
    }
    class Pose2D {
        float x
        float y
        float heading
    }
    class speech {
        parse(text, locations, cfg, asr_confidence) SpeechObservation
    }
    class gesture {
        classify(landmarks, cfg, score) GestureObservation
        synthetic_hand(gesture, angle) landmarks
    }
    class head_pose {
        estimate(face_points, cfg, score) HeadPoseObservation
        synthetic_face(yaw, pitch) face_points
    }
    class fusion {
        fuse(speech, gesture, head, locations, human, robot, cfg) IntentEstimate
    }
    class scenario {
        load_scenarios() list
        observe(scenario, locations, cfg)
        run(scenario, locations, cfg) dict
    }
    speech ..> SpeechObservation : creates
    gesture ..> GestureObservation : creates
    head_pose ..> HeadPoseObservation : creates
    fusion ..> IntentEstimate : creates
    fusion --> Location : scores each
    fusion --> Pose2D : human and robot
    scenario --> speech
    scenario --> gesture
    scenario --> head_pose
    scenario --> fusion
```

How the website stays identical to the Python code:

```mermaid
flowchart LR
    py["cuecordia_ai<br/>(Python)"] --> b["scripts/build_web_data.py"]
    b --> d["web/data/*.json<br/>world, config, scenarios, results"]
    b --> fx["web/tests/fixtures.json<br/>2,921 input → expected output cases"]
    js["web/js/cuecordia.js<br/>(JavaScript port)"] --> t{"node --test<br/>parity tests"}
    fx --> t
    t -->|pass| pages["GitHub Pages<br/>deploy"]
    d --> pages
```

## 5. ROS graph

```mermaid
flowchart LR
    sp["scenario_player"] -->|/cuecordia/speech| fz["intent fusion"]
    sp -->|/cuecordia/gesture| fz
    sp -->|/cuecordia/head_pose| fz
    sp -->|/cuecordia/human_pose| fz
    fz -->|/cuecordia/intent| tm["task manager"]
    tm -->|/cuecordia/robot_say| you(["you"])
    you -->|/cuecordia/answer| tm
    tm -->|answer as observations| fz
    tm -->|navigate_to_pose| nav2["Nav2"]
    nav2 -->|/cmd_vel| gz["Gazebo + ros_gz_bridge"]
    gz -->|/scan /odom /tf /imu /camera| nav2
    gz -->|/cuecordia/ground_truth_pose| ev["nav_tour evaluator"]
    ev -->|navigate_to_pose| nav2

    classDef done fill:#e3efdf,stroke:#4f7a4a
    classDef planned fill:#f1f1f1,stroke:#999,stroke-dasharray:4 3,color:#666
    class sp,fz,tm,nav2,gz,ev done
```

### Packages

| Package | Status | What it does |
|---|---|---|
| `cuecordia_ai/` (repo root, pip) | ✅ | speech parser, gesture classifier, head pose, fusion, 12 research scenarios, synthetic scene sampler and features |
| `experiments/` | ✅ | `fusion_study.py` (six models, 10 seeds) and the measured results |
| `web/` | ✅ | interactive website: JS port of `cuecordia_ai`, floor-plan simulator, research cases |
| `cuecordia_description` | ✅ | robot model: differential drive, LiDAR, RGB-D camera, IMU |
| `cuecordia_simulation` | ✅ | home world (generated), named places, ROS–Gazebo bridge, pedestrians |
| `cuecordia_navigation` | ✅ | Nav2 + SLAM settings, map, `nav_tour` evaluator, `compare_maps` |
| `cuecordia_interfaces` | ✅ | message definitions (below) |
| `cuecordia_perception` | ✅ | `scenario_player`: replays scenarios as observation messages |
| `cuecordia_intent_fusion` | ✅ | ROS wrapper around `cuecordia_ai.fusion` |
| `cuecordia_task_manager` | ✅ | clarification dialogue and Nav2 goals |
| `cuecordia_bringup` | ✅ | one launch file for the whole system |
| `reinforcement_learning/` | ✅ | 2D Gymnasium environment, two baselines, PPO training and evaluation |

### Topics

| Topic | Type | Direction | Rate |
|---|---|---|---|
| `/cuecordia/speech` | cuecordia_interfaces/SpeechObservation | perception → fusion, task manager (stop) | per instruction |
| `/cuecordia/gesture` | cuecordia_interfaces/GestureObservation | perception → fusion, task manager (stop) | per instruction |
| `/cuecordia/head_pose` | cuecordia_interfaces/HeadPoseObservation | perception → fusion | per instruction |
| `/cuecordia/human_pose` | geometry_msgs/PoseStamped (map) | perception → fusion | per instruction |
| `/cuecordia/scenario` | std_msgs/String | replay only | per instruction |
| `/cuecordia/intent` | cuecordia_interfaces/IntentEstimate | fusion → task manager | per instruction |
| `/cuecordia/robot_say` | std_msgs/String | task manager → you | when it speaks |
| `/cuecordia/answer` | std_msgs/String | you → task manager | per answer |
| `/cuecordia/task_status` | std_msgs/String | task manager → anyone | on change |
| `/cuecordia/cancel` | std_srvs/Trigger (service) | you → task manager | – |
| `/clock` | rosgraph_msgs/Clock | gz→ROS | sim |
| `/cmd_vel` | geometry_msgs/Twist | ROS→gz | – |
| `/odom` | nav_msgs/Odometry | gz→ROS | 30 Hz |
| `/tf` | tf2_msgs/TFMessage | gz→ROS | 30 Hz |
| `/joint_states` | sensor_msgs/JointState | gz→ROS | sim |
| `/scan` | sensor_msgs/LaserScan (360 beams, 0.12–10 m) | gz→ROS | 10 Hz |
| `/imu` | sensor_msgs/Imu | gz→ROS | 50 Hz |
| `/camera/image_raw`, `/camera/depth/image_raw`, `/camera/camera_info` | sensor_msgs (320×240) | gz→ROS | 10 Hz |
| `/model/pedestrian_N/cmd_vel`, `/model/pedestrian_N/pose` | Twist / PoseStamped | both | 20 Hz |
| `/cuecordia/ground_truth_pose` | geometry_msgs/PoseStamped (world) | gz→ROS | 20 Hz, **evaluation only** |
| `/map`, `/amcl_pose`, `navigate_to_pose` action | Nav2 standard | – | – |

### Messages

Defined in [`ros2_ws/src/cuecordia_interfaces/msg/`](../ros2_ws/src/cuecordia_interfaces/msg); field names match the
`cuecordia_ai` classes above one to one, plus a `std_msgs/Header`.
Angles are radians, relative to the person: pointing is relative to where they face (+ = their left),
head yaw is relative to facing the robot.

| Message | Fields |
|---|---|
| `SpeechObservation` | available, transcript, action, target, qualifier, confidence, mention |
| `GestureObservation` | available, gesture, pointing_angle (NaN if not pointing), confidence |
| `HeadPoseObservation` | available, yaw, pitch, confidence |
| `IntentEstimate` | action, target, confidence, decision, candidates[], probs[], conflicts[], explanation, question, options[], has_goal, goal |

The fusion node takes the robot's pose from TF (`map → base_footprint`). While it is unknown or more than 1 s old
(`max_pose_age_s`) an instruction gets a REJECT saying so, never a movement;
a stop still works then, because the task manager reads it from the speech and gesture topics itself (D22).
The four observation messages of one instruction must carry the same stamp.

## 6. Robot and world

**Robot:** differential drive, 0.20 m radius, wheel radius 0.05 m, wheel separation 0.34 m, two casters.
TF tree: `map → odom → base_footprint → base_link → {wheels, lidar_link, camera_link → camera_optical_frame, imu_link}`.
`odom → base_footprint` comes from Gazebo's DiffDrive; `map → odom` from AMCL or SLAM Toolbox.

**World** `cuecordia_home`, 12 × 8 m:

```
┌──────────────────────┬──────────────────────┐
│ Living room          │ Kitchen              │
│  sofa                │  counter             │
│  west table  east t. │         kitchen table│
├────────  ────────────┴──────  ──────────────┤
│                 Corridor  (pedestrian)      │
│ Lobby               ┌───────  ──────────────┤
│  shelf  🤖 dock     │ Meeting room          │
│                     │      meeting table    │
└─────────────────────┴───────────────────────┘
```

Generated by `cuecordia_simulation/scripts/generate_world.py` (a test fails if the world file is stale).
The 9 named places, with their labels and aliases, are in `cuecordia_simulation/config/locations.yaml`,
the single list used by the simulation, the fusion and the website.

## 7. Runtime environment

ROS 2 Jazzy + Gazebo Harmonic (gz-sim 8) in an Ubuntu 24.04 Docker container (`docker/Dockerfile`,
`scripts/cuecordia.sh`). Gazebo runs without a window, rendering sensors in software, so no GPU or display is needed;
a browser desktop (noVNC) shows RViz and Gazebo on demand. `cuecordia_ai` is on the container's `PYTHONPATH`.
See [installation.md](installation.md).

## 8. Design principles

1. **Thinking in plain Python, ROS as a thin shell.** Fast to test, easy to reuse (the website proves it).
2. **Nav2 drives the robot.** Reinforcement learning is a separate experiment and stays off the main path
   until it passes controlled tests.
3. **Replayable inputs first.** Every perception module has a scripted source; webcam and microphone are optional.
4. **Uncertainty is explicit.** Every observation says whether it is available and how confident it is;
   the output is always a decision (go / ask / won't act), never just a guess.
5. **Judge on ground truth.** Navigation success is measured on the simulator's true robot pose.

## 9. Decisions log

| # | Decision | Why |
|---|---|---|
| D1 | Docker (Ubuntu 24.04 arm64) instead of native macOS ROS or a UTM VM | Jazzy has Tier-1 arm64 Debian packages; native macOS is Tier 3 and Gazebo/Nav2 there are fragile; a container is reproducible and disposable. |
| D2 | Gazebo server-only, headless EGL rendering, no GUI by default | Docker on macOS has no GPU or X; camera/LiDAR still render via Mesa. GUI/RViz via noVNC (D11). |
| D3 | Pedestrians are boxes driven by VelocityControl, not animated actors | Actor skins need Fuel downloads at runtime and actors don't collide; boxes are deterministic and visible to the LiDAR. |
| D4 | Sensors: 320×240 RGB-D at 10 Hz, 360-beam LiDAR at 10 Hz | Software rendering budget; configurable via `camera_rate` launch arg. |
| D5 | World generated from a Python layout table | One source of truth; a test guards against stale SDF. |
| D6 | Primary navigation = AMCL on a ground-truth map generated from the layout; SLAM Toolbox is a second mode | Known map isolates navigation from mapping errors; the SLAM map is scored against it (`compare_maps`). |
| D7 | Navigation is evaluated on Gazebo ground truth (`/cuecordia/ground_truth_pose`), never on Nav2's own result | Observed Nav2 reporting SUCCEEDED while the robot was 8 m away after AMCL diverged. |
| D8 | Pedestrians are closed-loop waypoint walkers that stop when the robot is <0.9 m ahead (`yield_to_robot`) | Non-yielding 70 kg kinematic boxes shove the robot, which breaks odometry and AMCL; real people yield. `yield_to_robot:=false` keeps the stress case. This makes the benchmark easier and is reported as such. Shoving ended with D34. |
| D9 | Jazzy default Nav2 stack (MPPI controller, NavFn) with only footprint/inflation/initial-pose changes | Defaults reached 9/9 goals; tune only against measured failures. |
| D10 | SLAM map frame = robot start pose; tour converts goals, `compare_maps --offset` converts the map | slam_toolbox ignores `map_start_pose` when mapping from scratch (observed). |
| D11 | Browser viewer via TigerVNC + noVNC inside the container (`scripts/cuecordia.sh view`) | No X server or GPU on macOS Docker; works in any browser with zero host installs. |
| D12 | `cuecordia_ai` is ROS-free and all thresholds live in one JSON file shared with the website | Testable on the host in < 1 s; the website and ROS nodes cannot drift from the reference. |
| D13 | Website runs fusion client-side from a JS port, checked against 2,921 Python-generated fixtures | Zero latency, static hosting, no server to run; parity tests make the port trustworthy. |
| D14 | Website driving uses a 0.1 m grid A* with 0.32 m inflation, not Nav2 | Nav2 cannot run in a browser; the page says so. Nav2 numbers come only from the Gazebo runs. |
| D15 | Head pose is closed-form from five face landmarks, not solvePnP | No camera calibration needed and exact on the synthetic face model; ignores roll and lens distortion. |
| D16 | ROS nodes import `cuecordia_ai` via `PYTHONPATH=/cuecordia/cuecordia_ai` in the image instead of a colcon package | Keeps one copy of the code, usable both on the host (venv) and in the container. |
| D17 | Website deployed by GitHub Actions to Pages, gated on the parity tests | Free static hosting; a logic mismatch can never reach the public site. |
| D18 | The fusion study uses synthetic scenes run through the real perception code, with every assumption listed in `dataset.py` | No dataset of people giving this house instructions exists; this tests the decision logic, not human behaviour ([experiments.md](experiments.md#f1-fusion-study-phase-4)). |
| D19 | The robot keeps the rule-based fusion; the learned models stay in the study | Same accuracy; at equal risk the learned models make 1.9 and 2.8 points more correct moves at 2% wrong moves (0.4 and 1.0 at 5%), and as many wrong moves when a signal misleads (corrected after review: the earlier "twice as likely to follow a misleading signal" came from comparing at one shared threshold). The evidence no longer favours the rules on accuracy or safety. They stay because the learned gain is small and measured only on scenes from the generator they were trained on, and the rules are readable, explain each decision and are the exact code the website runs. |
| D20 | An answer to a question is republished as ordinary observations (the parser's confidence: 1.0 for an exact name, less for a fuzzy one) instead of being acted on directly | One decision path: the answer is fused and checked like any command. |
| D21 | The task manager stops driving when it asks, but keeps driving when it does not understand; a question expires after 30 s | Asking means the goal is in doubt; stray noise is not a reason to stop (there is "stop" for that); a late "yes" must not move the robot. |
| D22 | Stop is read by the task manager straight from `/cuecordia/speech` and `/cuecordia/gesture` (at or above `decision.stop_min_confidence`), besides `/cuecordia/answer` and `/cuecordia/cancel`; an instruction stamped before the last stop is ignored | Stop must not wait for the robot's pose (TF) or for the other sensors' messages with the same stamp, which fusion needs for everything else. What stop still depends on: the task manager running, its message arriving, and Nav2 honouring the cancel (the task manager reports "stopped" without waiting for Nav2's confirmation). Fusion refuses instructions while the pose from TF is more than 1 s old, so a goal relative to the robot ("come here", "move forward") is not built on an old one. The task manager takes only the final heading from TF, unchecked. |
| D23 | The reinforcement-learning experiment uses its own small 2D kinematic world, not Gazebo | Training needs millions of steps; Gazebo here runs at about real time. The price: the result says nothing direct about the simulated robot. |
| D24 | No learned policy on the robot | The tuned gap follower collided less than PPO in every test condition ([R1](experiments.md#r1-reinforcement-learning-for-local-navigation-phase-5)). |
| D25 | On the website, someone who has not moved for 3 s is driven around; if there is no way round, the robot backs off (a walker may be waiting for the robot) or says someone is in the only way | Mutual yielding froze both for good: the walker waited for the robot, the robot for the walker. The user is an obstacle too. This is the website's planner; Nav2 in the simulator is unchanged. |
| D26 | Six languages (English, Vietnamese, Mandarin, Spanish, French, Hindi), as word lists in `languages.json` read by Python and the website; typed words are matched to a language automatically, the person picks it for the microphone | The browser recogniser needs the language set in advance. Lists are small, readable and testable. They were written without native-speaker review. "stop" is understood in every language. |
| D27 | Hearing stays with the browser's recogniser; the website only picks the accent and, when the best guess is not a command, takes the next guess that is (with less confidence, never skipping past a "don't") | No download and quick replies. How well quiet, loud, noisy or accented speech is heard is the recogniser's; it has not been measured here. Whisper in the browser is the fallback if it proves too weak. |
| D28 | On the website, an optional small language model (Qwen 3.5 2B via WebLLM, in the browser) reads what the word lists cannot. The lists decide stops and short commands; longer or unread sentences go to the model. It may stop the robot but never move it alone: it asks, unless the lists read the same thing as a plain command (D29). After "don't" it may only stop; late replies are dropped | The owner wants free-form speech at no cost: no server, no key, nothing typed leaves the computer. A model can be wrong, so a person confirms every movement. As the page uses them, 2B and 4B scored the same and 4B was more than twice as slow ([M1](experiments.md#m1-free-form-sentences-with-a-small-language-model)). Not used in ROS. |
| D29 | A sentence that holds more than a place, "go" words and politeness words is marked `mention`; fusion then asks wherever it would have driven to a place. Words saying where something is ("in", "on", "my") count only beside a "go" word, and a "?" without one makes a sentence a question about the place. Two destinations in one sentence get "which one?" (a room holding a named table is not a second one) | The owner chose asking over driving: a place merely mentioned moved the robot. A list of allowed words errs towards asking. Cost and measurements: [M2](experiments.md#m2-asking-when-a-place-is-only-mentioned). |
| D30 | In SLAM mode the global costmap counts unknown cells as free (`track_unknown_space` false, set by `nav.launch.py`); NavFn stays | Specks of unknown in the half-built map trapped NavFn's path trace: 34 failed plans in 5 of 5 tours, 2 missed goals; 0 in 5 tours after ([N1](experiments.md#slam-the-planner-trapped-by-a-half-built-map-fixed)). Smac 2D was worse (31/45). |
| D31 | Japanese, Korean and Russian added to the D26 word lists. Japanese and Korean are matched like Chinese, as substrings with spaces dropped; Russian like the other spaced languages, with each needed case form listed (кухня, кухню, кухне) and ё read as е. Japanese is recognised by its kana, so kanji-only text reads as Chinese. When the leftover words are checked (D29), place names are removed first | Japanese writes no spaces; Korean glues particles and endings to words ("부엌으로") and recognisers space it loosely. Substrings can sit inside other words, so short negation and question words err towards not moving ("だいどころ" holds "どこ", where, so the hiragana spelling of the kitchen was left out). A Korean ending ("방으로") ate into a place name ("주방으로") before places went first; the fixtures for the other languages did not change. Not reviewed by native speakers. |
| D32 | "The table in the kitchen" means the table there. A room with one table: go to it. With two: speech says `table@living_room`, so the rules ask which, and pointing or "the left one" chooses among that room's tables only. A room with none, or "the table then the kitchen": ask | Before, the robot drove to the middle of the room without asking. The owner chose this. |
| D33 | A watchdog node publishes one zero `/cmd_vel` when a moving command is followed by 0.5 s of silence (simulation time). It listens beside the command path, not in it | Gazebo's diff drive keeps the last command for ever, so a frozen Nav2 left the robot driving. It cannot help if a node keeps sending a stale speed. A real base should have this in its motor controller too. |
| D34 | Pedestrian boxes hold the line and heading of their spawn pose (feedback on lateral offset and yaw, sent in the body frame, which is what Gazebo's VelocityControl uses). With `yield_to_robot:=false` a pedestrian still walks into the robot's space, but turns back when its box comes within 5 cm of the robot's 0.20 m disc while the robot's centre is ahead of it; a robot at its side behind centre or at its back is walked away from. Pedestrian 1's line moved from y 0.30 to 0.55, 0.20 m clear of a robot parked at the corridor goal | A VelocityControl box ignores contact: it shoved a stopped robot metres (the robot was then lost) or stood against it for good, which the collision monitor turns into a deadlock; contact also spun boxes off their lines ([N1](experiments.md#what-pinned-is-non-yielding-pedestrians)). Turning back only while the robot is ahead means it cannot flip back the next step. |
| D35 | With `yield_to_robot:=false` a pedestrian stands 5 s at each end of its line. Give-way behaviour is unchanged | A robot waiting beside the kitchen door held pedestrian 1 between itself and the line end, so it swept the doorway every few seconds for as long as the robot stayed ([N1](experiments.md#why-the-2-kitchen-table-goals-failed)). The pause leaves the door clear for about 5 s of each cycle. The line itself is unchanged, so people still cross the doorways |
