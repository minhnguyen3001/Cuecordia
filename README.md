<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo-light.svg" alt="Cuecordia" height="64">
  </picture>
</p>

<p align="center">
  <b>Confidence-aware intent recognition for robot navigation</b><br>
  <i>cue + concordia: the robot acts when your cues agree</i><br><br>
  A simulated home robot that understands what you say, where you point and where you look,<br>
  and asks when it isn't sure.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/status-under%20development-DFB317" alt="status: under development">
  <img src="https://img.shields.io/badge/ROS%202-Jazzy-22314E?logo=ros&logoColor=white" alt="ROS 2 Jazzy">
  <img src="https://img.shields.io/badge/Gazebo-Harmonic-F58113?logo=data:image/svg%2Bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0xMiAxIDIgNi41djExTDEyIDIzbDEwLTUuNXYtMTFMMTIgMXptMCAyLjMgNy42IDQuMkwxMiAxMS43IDQuNCA3LjUgMTIgMy4zek00IDkuMmw3IDMuOXY3LjZsLTctMy45VjkuMnptOSAxMS41di03LjZsNy0zLjl2Ny42bC03IDMuOXoiLz48L3N2Zz4%3D" alt="Gazebo Harmonic">
  <img src="https://img.shields.io/badge/Nav2-SLAM%20Toolbox-2B6CB0?logo=data:image/svg%2Bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0xMiAyIDQuNSAyMSAxMiAxNi44IDE5LjUgMjF6Ii8%2BPC9zdmc%2B" alt="Nav2 and SLAM Toolbox">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/NumPy-fusion-013243?logo=numpy&logoColor=white" alt="NumPy">
  <img src="https://img.shields.io/badge/MediaPipe-hand%20%2B%20face-0097A7?logo=mediapipe&logoColor=white" alt="MediaPipe">
  <img src="https://img.shields.io/badge/JavaScript-ES%20modules-C9A800?logo=javascript&logoColor=white" alt="JavaScript ES modules">
  <img src="https://img.shields.io/badge/Docker-Ubuntu%2024.04-2496ED?logo=docker&logoColor=white" alt="Docker, Ubuntu 24.04">
  <img src="https://img.shields.io/badge/pytest-node%3Atest-0A9EDC?logo=pytest&logoColor=white" alt="pytest and node:test">
  <img src="https://img.shields.io/badge/license-MIT-0A7BBB" alt="license: MIT">
</p>

<p align="center">
  <a href="https://minhnguyen3001.github.io/Cuecordia/"><b>Live demo</b></a> &nbsp;|&nbsp;
  <a href="docs/try_it_yourself.md">Try it yourself</a> &nbsp;|&nbsp;
  <a href="docs/architecture.md">System design</a> &nbsp;|&nbsp;
  <a href="docs/experiments.md">Experiments</a>
</p>

![Demo: "go to the nearest table" leaves the robot unsure; pointing makes it go; saying "west" while pointing east makes it ask which one](docs/images/demo.gif)

## How it works

You can instruct the [live demo](https://minhnguyen3001.github.io/Cuecordia/) in English, Vietnamese, Mandarin,
Spanish, French, Hindi, Japanese, Korean or Russian ([how](docs/try_it_yourself.md#7-talking-to-the-website-in-other-languages)).
For anything the word lists miss, you can load a free [AI model that runs in your browser](docs/try_it_yourself.md#8-saying-anything-the-optional-ai-model);
it never moves the robot on its own say-so.

Each signal (🗣️ speech, 👉 pointing, 👀 gaze) becomes a probability for every place in the house, weighted by
how reliably it was sensed. The robot combines them and makes one of three decisions:

| | Decision | When |
|---|---|---|
| ✅ | **Go** | one place is clearly most likely (≥ 70%, and 30 points ahead of the next) |
| ❓ | **Ask first** | words and pointing disagree, two places are close, or there is only a gesture |
| ⛔ | **Won't act** | nothing usable was understood |

```mermaid
flowchart LR
    You(["🧑 You"]) -->|speak| S["🗣️ Speech"]
    You -->|point| G["👉 Gesture"]
    You -->|look| H["👀 Head pose"]
    S & G & H --> F{"⚖️ Fusion"}
    F -->|clear| N["🧭 Nav2"]
    F -->|unclear| Q["❓ Ask"]
    Q -->|answer| N
    N --> W["🏠 Gazebo robot"]
```

The decision logic is plain Python (`cuecordia_ai/`); ROS 2 nodes wrap it, and the website runs a JavaScript port
checked against the Python on 2,629 shared test cases. Diagrams, UML and design decisions: [docs/architecture.md](docs/architecture.md).

## Quick start

| Goal | Command |
|---|---|
| Try it, nothing to install | open the [live demo](https://minhnguyen3001.github.io/Cuecordia/) |
| Website locally | `python3 -m http.server 8000 --directory web` |
| Full simulation in your browser | `scripts/cuecordia.sh image` (once), then `scripts/cuecordia.sh view` → http://localhost:6080/vnc.html |
| Instruct the simulated robot, end to end | `scripts/cuecordia.sh e2e` ([what it does](docs/try_it_yourself.md#6-instruct-the-robot-in-ros)) |
| All tests | `scripts/cuecordia.sh test` · `.venv/bin/python -m pytest cuecordia_ai/tests` · `node --test web/tests/*.test.mjs` |

The simulation needs only Docker. Setup: [docs/installation.md](docs/installation.md).

## Results so far

Nav2 tours of all 9 places, judged on the simulator's true robot position ([details](docs/experiments.md#n1-nav2-destination-tours)):

| Condition | Places reached | Goals with a near-collision |
|---|---|---|
| Known map, pedestrians step aside (5 tours, shuffled order) | 45/45 | 0 |
| Known map, pedestrians don't step aside (5 tours, shuffled order) | 45/45 | 2 |
| Live SLAM mapping, pedestrians step aside (5 tours) | 45/45 | 1 |

The simulated pedestrians are simple: one that does not step aside walks up to the robot, turns back on touching it,
and pauses 5 s at each end of its walk. Without that pause the second row was 43/45 and 8, because a waiting robot could
trap the pedestrian in a doorway ([details](docs/experiments.md#why-the-2-kitchen-table-goals-failed)). An earlier
version pushed the robot along, and reached only 23/45. These differences come from the test world, not a better robot.

Understanding where you want it to go, on 20,000 synthetic test scenes (no real people; [details](docs/experiments.md#f1-fusion-study-phase-4)):

| Signals | Picks the right place | Wrong moves if it never asks | Wrong moves when it may ask | Asks |
|---|---|---|---|---|
| Speech only | 52% | 15% | 2.1% | 33% |
| Pointing only | 33% | 28% | 0.3% | 58% |
| Speech + pointing | 68% | 21% | 1.9% | 45% |
| Speech + pointing + gaze | 68% | 21% | 1.9% | 44% |
| The same, plus the robot's own ask-first rules (what it runs) | – | – | 1.7% | 53% |

Combining signals helps, and asking prevents most wrong moves but costs many questions.

Reinforcement learning for moving among people, in a separate small 2D world, did **not** beat a tuned hand-written
driver: with half the people giving way it reached the goal in 83% of runs and collided in 17%, against 86% and 12%
([details](docs/experiments.md#r1-reinforcement-learning-for-local-navigation-phase-5)).

A place that is only mentioned ("we ate in the kitchen yesterday") now gets a question instead of a drive. On 35 new
sentences, unwanted drives fell from 17 of 20 to 0. The price is more questions: on an older set of chatty requests,
those driven without one fell from 29 to 6 of 58
([details](docs/experiments.md#m2-asking-when-a-place-is-only-mentioned); the sentences were written by AI, not people).

Navigation runs are few and the other data is synthetic, so treat these as early numbers.

## Repository

```
cuecordia_ai/        perception + fusion library (Python, no ROS)
web/             interactive website and its tests
experiments/     fusion study script and measured results
reinforcement_learning/   2D navigation world, baselines, PPO training and evaluation
ros2_ws/src/     robot, world, navigation, messages, perception, fusion and task-manager nodes (ROS 2)
docker/          container image          scripts/   build, test, run helpers
docs/            guides, system design, experiments
```

## Limitations

Simulation only: pedestrians are moving boxes and gesture/gaze data is synthetic. Speech is typed or uses the
browser's recognizer, whose accuracy with noise or accents has not been measured. The non-English word lists have not
been checked by native speakers, and the robot replies in English. The website drives with a simplified planner;
Nav2 runs only in the simulation.

## License

[MIT](LICENSE)
