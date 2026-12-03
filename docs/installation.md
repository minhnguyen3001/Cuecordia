# Installation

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
   scripts/cairn.sh image
   ```
3. Build and test the ROS workspace:
   ```bash
   scripts/cairn.sh build
   scripts/cairn.sh test      # unit tests + headless simulation test (~1 min)
   ```
4. Run the simulation:
   ```bash
   scripts/cairn.sh sim                     # headless
   scripts/cairn.sh sim camera_rate:=5      # lighter
   scripts/cairn.sh shell                   # second terminal: docker exec / inspect topics
   ```

Next: [try_it_yourself.md](try_it_yourself.md) (browser viewer, clicking Nav2 goals, measured tours).

Linux hosts with ROS 2 Jazzy installed natively can skip Docker and use `colcon build` in `ros2_ws/`.
