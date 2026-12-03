# CAIRN: Confidence-Aware Intent Recognition for Navigation

A simulated indoor mobile robot that will understand people through **speech, hand gestures and
head pose**, fuse them with **explicit confidence**, ask for **clarification** when instructions
conflict, and **navigate** to the intended place with Nav2 while avoiding moving pedestrians.
A separate **reinforcement-learning** experiment studies local navigation around dynamic obstacles.

Research direction: confidence-aware multimodal human-intent recognition for autonomous mobile robot
navigation in dynamic indoor environments. Simulation only, $0 hardware.

> **Status: Phase 1 (simulation foundation) done.** The robot, world, sensors and ROS bridge run
> headless and pass automated tests. Navigation, perception, fusion and RL are designed
> (see [docs/architecture.md](docs/architecture.md)) but not implemented yet. No evaluation results
> exist yet; none are claimed.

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
scripts/cairn.sh sim     # launch the simulation
```
Full instructions: [docs/installation.md](docs/installation.md).

## What works now

- Differential-drive robot with 2D LiDAR (360 beams), RGB-D camera (320×240), IMU and odometry.
- 12 × 8 m home: living room (two tables), kitchen, corridor, meeting room, lobby; two moving pedestrians.
- All sensor topics bridged to ROS 2 at their configured rates (/scan and /camera at 10 Hz).
- Tests: URDF tree, world/destination collision checks, and a launch test that boots Gazebo and drives the robot.

## Repository layout

```
docker/            Dockerfile for the ROS 2 Jazzy + Gazebo Harmonic image
scripts/cairn.sh    build / test / sim helper
ros2_ws/src/
  cairn_description/   robot URDF/Xacro
  cairn_simulation/    world, bridge, pedestrians, launch
docs/              architecture, installation
todo.md, handoff.md   progress tracking and session handoff
```

## Results

None yet. Experiments start in Phase 4 (fusion) and Phase 5 (RL).

## Limitations

- Simulation only; software rendering (no GPU in Docker on macOS) limits camera resolution and rate.
- Pedestrians are simple shuttling boxes, not humanlike agents.
- Multimodal data will be synthetic; results will not represent real human performance.

## Demo video

_Placeholder: recorded in Phase 7._

## License

MIT, see [LICENSE](LICENSE).
