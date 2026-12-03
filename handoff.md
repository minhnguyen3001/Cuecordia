# Handoff

_Last updated: 2026-12-02, end of session 1._

## Current phase
Phase 1 (simulation foundation) **complete**. Next: Phase 2 (Nav2 + SLAM).

## Repository state
- `docker/Dockerfile`: image `cairn:jazzy` (Ubuntu 24.04 arm64, ROS 2 Jazzy, gz-sim 8.15.0, Nav2, SLAM Toolbox, Python 3.12.3).
- `scripts/cairn.sh`: `image | build | test | sim | shell`; all ROS work runs in the container with the repo mounted at `/cairn`.
- `ros2_ws/src/cairn_description`: robot xacro (`urdf/cairn.urdf.xacro`, `urdf/cairn.gazebo.xacro`).
- `ros2_ws/src/cairn_simulation`: `scripts/generate_world.py` → `worlds/cairn_home.sdf`; `config/{locations,bridge,pedestrians}.yaml`; `launch/sim.launch.py` (args `gui`, `camera_rate`, `pedestrians`); node `pedestrian_driver`.
- Docs: `README.md`, `docs/architecture.md` (includes planned message definitions), `docs/installation.md`, `todo.md`.

## Last successful test commands
```
scripts/cairn.sh test
# => Summary: 9 tests, 0 errors, 0 failures, 0 skipped
#    cairn_description: 3 passed; cairn_simulation: 4 world tests + test_sim_launch (sensors + drive) passed
```
Smoke run: `/scan` 9.98 Hz, `/camera/image_raw` 9.98 Hz, all bridged topics present.

## Outstanding failures
None.

## Important decisions
See `docs/architecture.md` §9 (D1–D5). Key: Docker + headless Gazebo; Nav2 stays primary, RL separate;
ROS-free `cairn_ai` core planned for perception/fusion so ML runs on the host.

## Gotchas learned
- YAML: bare `y` parses as boolean. Quote axis names in params files.
- With fixed-joint lumping, sensors show up under `base_footprint` in gz; frame ids are set via `gz_frame_id`.
- Gazebo topics are absolute (`/scan`, `/odom`, `/cmd_vel`), no model prefix.
- Docker Desktop must be running (`open -a Docker`).

## Exact next steps
1. Create `ros2_ws/src/cairn_navigation` (ament_python): `config/nav2_params.yaml` (robot_radius 0.2, use_sim_time), `config/slam.yaml`, launch `slam.launch.py` and `nav.launch.py` (includes sim + nav2_bringup).
2. Map the world with SLAM Toolbox: drive a scripted waypoint route via `/cmd_vel` or Nav2 in SLAM mode; save the map to `cairn_navigation/maps/`.
3. Localization with AMCL on the saved map; `scripts/nav_tour.py` sends NavigateToPose to every `locations.yaml` entry and logs metrics.
4. Add a launch test: reach `kitchen` from spawn.
5. Update todo.md / handoff.md, commit, push to `origin/main`.

## Resuming
Read README.md, todo.md, this file and docs/architecture.md; run `open -a Docker && scripts/cairn.sh test` to confirm the state.
User preference: commit and push each tested milestone to GitHub `origin/main` (no force-push).
