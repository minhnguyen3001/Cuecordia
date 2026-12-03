# CAIRN: Confidence-Aware Intent Recognition for Navigation

A simulated indoor mobile robot that will understand people through **speech, hand gestures and
head pose**, fuse them with **explicit confidence**, ask for **clarification** when instructions
conflict, and **navigate** to the intended place with Nav2 while avoiding moving pedestrians.
A separate **reinforcement-learning** experiment studies local navigation around dynamic obstacles.

Research direction: confidence-aware multimodal human-intent recognition for autonomous mobile robot
navigation in dynamic indoor environments. Simulation only, $0 hardware.

> **Status: Phases 1–2 done, Phase 3 core done.** The robot drives itself between rooms with Nav2
> (known map or SLAM), evaluated against simulator ground truth. Speech parsing, gesture and head-pose
> recognition and rule-based confidence-aware fusion are implemented and tested in `cairn_ai/`, and you can
> try them in an **interactive website** (`web/`). Not done yet: the ROS nodes that wrap `cairn_ai`, ML
> fusion, the task manager and RL.

## Research questions

- **RQ1** Does combining speech, gesture and head pose improve intent recognition over single modalities?
- **RQ2** Can confidence-aware fusion reduce incorrect robot actions under contradictory or incomplete instructions?
- **RQ3** Can RL improve selected navigation behaviours among dynamic obstacles?

These are not claimed to be novel; the goal is a reproducible, honest simulated study.

## Architecture

Human input → perception (speech / gesture / head pose) → intent fusion (rule-based vs. ML) →
confidence and conflict check → task manager (execute or clarify) → Nav2 → Gazebo robot → completion feedback.
Details, topics and message definitions: [docs/architecture.md](docs/architecture.md).

## Tech stack

ROS 2 Jazzy · Gazebo Harmonic · Nav2 · SLAM Toolbox · URDF/Xacro · Python 3.12 · (planned) OpenCV, MediaPipe,
Vosk/Whisper, PyTorch, scikit-learn, Gymnasium, Stable-Baselines3 · Docker (Ubuntu 24.04 arm64).

## Quick start

```bash
scripts/cairn.sh image   # build the Docker image (once)
scripts/cairn.sh test    # build workspace, run unit + headless simulation tests
scripts/cairn.sh view    # watch + drive it in your browser: http://localhost:6080/vnc.html
```
**Interactive website:** https://minhnguyen3001.github.io/MIRA/ (deployed from `web/` by `.github/workflows/pages.yml`).
To run it locally (no Docker needed): `python3 -m http.server 8000 --directory web`, then open
http://localhost:8000. Type or speak an instruction, set where you point and look, and watch the robot decide
to go, ask, or refuse; drag yourself or the robot around the house. Camera and microphone input are optional
(Chrome/Edge; camera needs an internet connection to fetch the MediaPipe model).

**Try it yourself (click goals in RViz, drive with the keyboard, run a measured tour):
[docs/try_it_yourself.md](docs/try_it_yourself.md).** Setup details: [docs/installation.md](docs/installation.md).

## What works now

- Differential-drive robot with 2D LiDAR (360 beams), RGB-D camera (320×240), IMU and odometry.
- 12 × 8 m home: living room (two tables), kitchen, corridor, meeting room, lobby; two moving pedestrians.
- All sensor topics bridged to ROS 2 at their configured rates (/scan and /camera at 10 Hz).
- Nav2 navigation to 9 named destinations: AMCL on a ground-truth map, or SLAM Toolbox mapping online.
- `nav_tour` evaluator: success, time, path length, ground-truth error, recoveries, LiDAR clearance.
- Browser viewer (noVNC): RViz + Gazebo GUI + keyboard teleop, no host installs beyond Docker.
- Tests (19): URDF, world/map consistency, metrics, a sim launch test (sensors + driving) and a Nav2
  launch test (lobby → kitchen judged on ground truth).
- `cairn_ai`: typed-speech command parser (aliases, "nearest table", left/right, fuzzy matching, deictic
  "go there"), MediaPipe-landmark gesture classifier (point, stop, come here, forward, backward), head yaw/pitch
  from five face landmarks, confidence-weighted fusion with conflict detection and clarification, 12 research
  scenarios. 73 host tests: `.venv/bin/python -m pytest cairn_ai/tests`.
- Website: same decisions as the Python code (682 shared fixtures + 12 scenarios match; `node --test web/tests/`),
  live recomputation on every input, simplified path planner with pedestrians.

## Repository layout

```
docker/            Dockerfile for the ROS 2 Jazzy + Gazebo Harmonic image
scripts/cairn.sh    build / test / sim helper
ros2_ws/src/
  cairn_description/   robot URDF/Xacro
  cairn_simulation/    world, bridge, pedestrians, launch
  cairn_navigation/    Nav2/SLAM config, map, nav_tour evaluator, map metrics, RViz layout
cairn_ai/          ROS-free perception + fusion (Python), config.json, scenarios.yaml, tests
web/               interactive website (static, no build step) + JS parity tests
scripts/build_web_data.py  regenerates web/data and web/tests/fixtures.json from cairn_ai
experiments/results/ raw measured results (JSON, SLAM map)
docs/              architecture, installation, try_it_yourself, experiments
```

## Results

Navigation (Phase 2, details and caveats in [docs/experiments.md](docs/experiments.md)):

| Condition | Goals reached | Collisions | Recoveries |
|---|---|---|---|
| Known map + AMCL, pedestrians yield | 9/9 (two runs) | 0 | 8 / 5 |
| SLAM Toolbox online mapping | 9/9 and 7/9 (two runs) | 0 | 15 / 16 |
| Known map, pedestrians **don't** yield | 1/9: robot pinned, never recovered | ~1 incident | 103 |

SLAM map vs. ground truth: precision 0.99, obstacle-surface recall 0.78, free-space coverage 0.88.
Small n (1–2 tours per condition); repeated randomised trials come in Phase 7.
Intent-fusion (RQ1/RQ2) and RL (RQ3) results: not yet run. (The website's per-scenario decisions are
functional tests, not an accuracy measurement.)

## Limitations

- Simulation only; software rendering (no GPU in Docker on macOS) limits camera resolution and rate.
- Pedestrians are boxes on fixed lines that stop for the robot by default (non-yielding pedestrians defeat Nav2).
- Multimodal data will be synthetic; results will not represent real human performance.
- Speech is typed text (or the browser's own speech recogniser); there is no offline ASR yet.
- Website driving is a simplified grid planner, not Nav2.

## Demo video

_Placeholder: recorded in Phase 7._

## License

MIT, see [LICENSE](LICENSE).
