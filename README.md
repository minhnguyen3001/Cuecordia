<div align="center">

# CAIRN

**Confidence-Aware Intent Recognition for Navigation**

A simulated home robot that listens to what you say, follows where you point and notices where you look.
When those signals disagree, it asks instead of guessing.

[**▶ Try it in your browser**](https://minhnguyen3001.github.io/MIRA/)

![ROS 2 Jazzy](https://img.shields.io/badge/ROS_2-Jazzy-22314E?style=for-the-badge&logo=ros&logoColor=white)
![Gazebo Harmonic](https://img.shields.io/badge/Gazebo-Harmonic-F58113?style=for-the-badge)
![Nav2](https://img.shields.io/badge/Nav2-navigation-2B6CB0?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-013243?style=for-the-badge&logo=numpy&logoColor=white)
![MediaPipe](https://img.shields.io/badge/MediaPipe-0097A7?style=for-the-badge&logo=mediapipe&logoColor=white)
<br>
![JavaScript](https://img.shields.io/badge/JavaScript-ES_modules-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Ubuntu](https://img.shields.io/badge/Ubuntu-24.04-E95420?style=for-the-badge&logo=ubuntu&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-555555?style=for-the-badge)

</div>

![Demo: typing "go to the nearest table" makes the robot unsure between two tables; pointing at one makes it go there; saying "west" while pointing east makes it ask which one, and it drives to the answer](docs/images/demo.gif)

## The idea in 30 seconds

Say "go to the table" in a room with two tables, and a person knows which one you mean from where you point or look.
Most robots either pick one at random or refuse. CAIRN combines **three signals**:

| Signal | What the robot gets from it |
|---|---|
| 🗣️ **Speech** | the action and the place: "go to the **east table**", "the **nearest** table", "come here" |
| 👉 **Pointing** | a direction from your hand |
| 👀 **Gaze** | where your face is turned (it counts half as much, because people glance around) |

It turns each signal into a probability for every place in the house, weighs each by how reliably it was sensed,
and then makes one of three decisions:

| Decision | When | Example |
|---|---|---|
| ✅ **Go** | one place is clearly the most likely | "Go to the kitchen" |
| ❓ **Ask first** | the signals disagree, or two places are close | "You said east table but pointed west. Which one?" |
| ⛔ **Won't act** | nothing usable was understood | "Do the thing" |

## How an instruction flows

```mermaid
flowchart LR
    You(["🧑 You"]) -->|speak| S["🗣️ Speech parser"]
    You -->|point| G["👉 Gesture classifier"]
    You -->|look| H["👀 Head-pose estimator"]
    S --> F{"⚖️ Fusion<br/>how sure am I?"}
    G --> F
    H --> F
    F -->|clear winner| N["🧭 Nav2 drives<br/>the robot"]
    F -->|signals disagree| Q["❓ Robot asks<br/>which one"]
    F -->|nothing usable| R["⛔ Robot says it<br/>didn't understand"]
    Q -->|you answer| N
    N --> W["🏠 Gazebo<br/>simulated home"]
```

More diagrams (ROS graph, UML classes, a full sequence, the decision rules): [docs/architecture.md](docs/architecture.md).

## Try it

| I want to… | Do this | Needs |
|---|---|---|
| **Play with it now** | Open **https://minhnguyen3001.github.io/MIRA/** | a browser |
| Run the website locally | `python3 -m http.server 8000 --directory web` → http://localhost:8000 | Python 3 |
| Watch the full robot simulation | `scripts/cairn.sh image` once, then `scripts/cairn.sh view` → http://localhost:6080/vnc.html | Docker |
| Run every test | `scripts/cairn.sh test` (ROS), `.venv/bin/python -m pytest cairn_ai/tests`, `node --test web/tests/*.test.mjs` | Docker, Python, Node |

Step-by-step guide, from one minute to fifteen: **[docs/try_it_yourself.md](docs/try_it_yourself.md)**.
Setup details: [docs/installation.md](docs/installation.md).

## Progress

| Phase | What | Status |
|---|---|---|
| 0 | Environment: Docker image with ROS 2 Jazzy, Gazebo Harmonic, Nav2 | ✅ done |
| 1 | Simulation: robot with LiDAR, camera, IMU; 5-room home; walking pedestrians | ✅ done |
| 2 | Navigation: Nav2 on a known map and with live SLAM mapping, measured on ground truth | ✅ done |
| 3 | Perception: speech, gesture and head pose; ROS messages and scenario replay; interactive website | ✅ done |
| 4 | Fusion study: rule-based (done) vs. machine-learned (logistic regression, small neural net) on a synthetic dataset | 🚧 next |
| 5 | Reinforcement learning for moving around people (Gymnasium + PPO) | ⬜ planned |
| 6 | Full pipeline in ROS: instruction → decision → clarification → Nav2 | ⬜ planned |
| 7 | Repeated trials, report, demo video | ⬜ planned |

## Results so far

**Navigation** in the full simulation, visiting all 9 destinations. Success is judged on the simulator's true robot
position, not the robot's own report ([details and caveats](docs/experiments.md)).

| Condition | Places reached | Collisions | Recovery moves |
|---|---|---|---|
| Known map, pedestrians step aside | 9 / 9 (two runs) | 0 | 8 / 5 |
| Robot builds its map while driving (SLAM) | 9 / 9 and 7 / 9 | 0 | 15 / 16 |
| Known map, pedestrians **don't** step aside | 1 / 9: robot got boxed in | ~1 | 103 |

SLAM map vs. the true map: 99% of mapped walls are real, 78% of wall surface and 88% of free floor were found.
These are 1–2 runs per condition: early numbers, not statistics.

**Intent recognition** (does combining signals beat any single one? does asking first prevent wrong moves?):
not measured yet; that is Phase 4. The website's research cases are pass/fail checks, not accuracy figures.

## Tech stack

| | Technology | Used for |
|---|---|---|
| <img src="https://cdn.simpleicons.org/ros/22314E" width="22"> | **ROS 2 Jazzy** | robot software framework: nodes, topics, messages |
| 🌍 | **Gazebo Harmonic** | physics and sensor simulation of the home |
| 🧭 | **Nav2**, **SLAM Toolbox** | path planning, obstacle avoidance, localization, mapping |
| <img src="https://cdn.simpleicons.org/python/3776AB" width="22"> | **Python 3.12**, NumPy, PyYAML | perception and fusion library `cairn_ai`, ROS nodes, evaluation |
| <img src="https://cdn.simpleicons.org/mediapipe/0097A7" width="22"> | **MediaPipe** | hand and face landmarks (website camera mode) |
| <img src="https://cdn.simpleicons.org/javascript/F7DF1E" width="22"> | **JavaScript** (no framework, no build step) | the interactive website |
| <img src="https://cdn.simpleicons.org/docker/2496ED" width="22"> | **Docker**, Ubuntu 24.04 | reproducible ROS environment on any machine |
| <img src="https://cdn.simpleicons.org/pytest/0A9EDC" width="22"> | **pytest**, `node:test`, launch_testing | 73 + 10 + 33 automated tests |
| <img src="https://cdn.simpleicons.org/githubactions/2088FF" width="22"> | **GitHub Actions + Pages** | tests and publishes the website |
| ⏳ | scikit-learn, PyTorch, Gymnasium, Stable-Baselines3 | planned for Phases 4–5 |

## Repository layout

```
cairn_ai/            🧠 perception + fusion library (plain Python, no ROS needed)
web/                 🌐 interactive website (static files) and its tests
ros2_ws/src/
  cairn_description/   🤖 robot model (URDF)
  cairn_simulation/    🏠 home world, pedestrians, list of named places
  cairn_navigation/    🧭 Nav2 / SLAM setup, evaluation tour, map comparison
  cairn_interfaces/    ✉️ ROS message definitions
  cairn_perception/    👂 ROS node that replays research scenarios as observations
docker/              🐳 container image
scripts/             🛠️ cairn.sh (build/test/run), build_web_data.py
experiments/results/ 📊 raw measured results
docs/                📚 architecture, guides, experiment write-ups
```

## Limitations

- Simulation only. The people are simple moving boxes, and gesture/gaze data comes from synthetic landmarks,
  so results will not represent real human behaviour.
- Speech is typed text (or the browser's own speech recognizer); there is no offline speech recognition yet.
- The website's robot drives with a simplified path planner; the real Nav2 stack runs only in the simulation.
- No GPU in Docker on macOS, so the simulated camera is low resolution.

## License

MIT, see [LICENSE](LICENSE).
