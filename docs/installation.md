# Installation

What you need depends on what you want to run:

| Part | Needs | Install |
|---|---|---|
| Website | nothing (or Python 3 to serve it locally) | – |
| `cuecordia_ai` library + tests | Python ≥ 3.10, [uv](https://docs.astral.sh/uv/) or pip | `uv venv && uv pip install -e 'cuecordia_ai[dev]'` |
| Website logic tests | Node.js ≥ 18 | – |
| ROS 2 simulation | Docker Desktop | steps below |
| Reinforcement-learning experiment (optional; pulls in PyTorch, the environment grows to about 900 MB) | the `cuecordia_ai` environment | `uv pip install -r reinforcement_learning/requirements.txt` |

## Tested host

macOS 27.2 on Apple M2 (arm64), 24 GB RAM, Docker Desktop 29.8 (VM: 8 CPUs, 8 GB). Python 3.12 on the host.

## Why Docker

| Option | Verdict |
|---|---|
| Native macOS ROS 2 Jazzy | Tier 3 platform, build from source; Gazebo + Nav2 on macOS unreliable. Rejected. |
| UTM Ubuntu 24.04 ARM VM | Works, but GPU-less GUI, manual setup, harder to reproduce. Fallback only. |
| **Docker `ros:jazzy-ros-base` (arm64)** | Native arm64 image, official Jazzy apt packages for Gazebo Harmonic, Nav2, SLAM Toolbox. **Chosen.** |

Version pairing (official): ROS 2 Jazzy ↔ Ubuntu 24.04 ↔ Gazebo Harmonic (gz-sim 8) ↔ Python 3.12.
Verified in the image: gz-sim 8.15.0, Python 3.12.3, Ubuntu 24.04.5, aarch64.

Limitations: no GPU acceleration in the container (Mesa software rendering), so camera resolution and
rates are kept low. The Gazebo GUI and RViz are not shown by default (no display); headless runs
are fully functional.

## Steps

1. Install and start Docker Desktop (the only host-level dependency).
2. Build the image (one time, about 5 GB on disk):
   ```bash
   scripts/cuecordia.sh image
   ```
3. Build and test the ROS workspace:
   ```bash
   scripts/cuecordia.sh build
   scripts/cuecordia.sh test      # 66 tests incl. headless simulation + Nav2 (a few minutes)
   ```
4. Run the simulation:
   ```bash
   scripts/cuecordia.sh sim                     # headless
   scripts/cuecordia.sh sim camera_rate:=5      # lighter
   scripts/cuecordia.sh shell                   # second terminal: docker exec / inspect topics
   ```
5. After changing `cuecordia_ai` (logic or `config.json`), regenerate the website data and check the JS port still agrees:
   ```bash
   .venv/bin/python -m pytest cuecordia_ai/tests
   .venv/bin/python scripts/build_web_data.py
   node --test web/tests/*.test.mjs
   ```
   Any logic change must also be made in `web/js/cuecordia.js`; the parity tests fail until it is.

Next: [try_it_yourself.md](try_it_yourself.md) (browser viewer, clicking Nav2 goals, measured tours).

Linux hosts with ROS 2 Jazzy installed natively can skip Docker and use `colcon build` in `ros2_ws/`.
