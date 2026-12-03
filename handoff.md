# Handoff

_Last updated: 2026-12-03, end of session 2._

## Current phase
Phases 1–2 **complete** (simulation, Nav2 navigation, SLAM, evaluation, browser viewer).
Next: Phase 3 (human perception).

## Project name
**CAIRN: Confidence-Aware Intent Recognition for Navigation** (renamed from MIRA, which was taken).
The GitHub repo `minhnguyen3001/MIRA` and the local folder keep the old name until the owner renames them.

## Repository state
- `docker/Dockerfile` → image `cairn:jazzy` (Ubuntu 24.04 arm64, ROS 2 Jazzy, gz-sim 8.15, Nav2, SLAM Toolbox,
  RViz, TigerVNC + noVNC). `docker/start_viewer.sh` starts the browser desktop (fluxbox window layout).
- `scripts/cairn.sh`: `image | build | test | sim | shell | view | tour | attach`. Repo mounted at `/cairn`.
- `ros2_ws/src/cairn_description`: robot xacro (+ PosePublisher for ground truth).
- `ros2_ws/src/cairn_simulation`: `scripts/generate_world.py` → `worlds/cairn_home.sdf` and (`--map`) the
  ground-truth map; `config/{locations,bridge,pedestrians}.yaml`; `sim.launch.py` (gui, camera_rate,
  pedestrians, yield_to_robot); `pedestrian_driver` (closed-loop, yields to robot).
- `ros2_ws/src/cairn_navigation`: `config/nav2_params.yaml` (Jazzy defaults + CAIRN changes marked `CAIRN:`,
  plus slam_toolbox section), `maps/cairn_home.*` (generated), `launch/nav.launch.py` (slam, map, params_file,
  pedestrians, yield_to_robot, gui), `nav_tour` (evaluator), `compare_maps`, `rviz/cairn.rviz`.
- Results: `experiments/results/navigation/{amcl,slam,stress}_tour.json`, `slam_map.*`; write-up in `docs/experiments.md`.
- Docs: README, docs/{architecture (D1–D11), installation, try_it_yourself, experiments}.md, todo.md.

## Last successful test commands
```
scripts/cairn.sh test     # => Summary: 19 tests, 0 errors, 0 failures, 0 skipped (~2 min)
```
Viewer verified 2026-12-03: `scripts/cairn.sh view` → noVNC HTTP 200, screenshots show RViz + Gazebo + teleop;
`scripts/cairn.sh tour table_right` succeeded while the viewer ran.

## Outstanding failures
None in tests. Known weaknesses: see todo.md "Bugs / known issues".

## Gotchas learned
- YAML: bare `y` is boolean; quote it.
- nav2_bringup evaluates `slam` as Python: nav.launch.py normalises true/True.
- BasicNavigator publishes an origin initial pose unless `setInitialPose` is called first.
- slam_toolbox ignores `map_start_pose` when mapping from scratch → map frame = spawn pose.
- Map YAML must use `free_thresh: 0.196`, or unknown (205) reads as free.
- `map_saver_cli` needs `save_map_timeout` > 2 s (sim time is slow) → `nav_tour --save-map` sets 15 s.
- Velocity-controlled boxes tip over on friction: gravity off + 1 cm hover.
- Nav2 SUCCEEDED ≠ arrived: always check `/cairn/ground_truth_pose`.
- zsh doesn't word-split `$var`; use xargs.
- Commands needing `-it` (view/tour/attach) can be tested non-interactively with `script -q /dev/null ...`.

## Exact next steps (Phase 3)
1. `ros2_ws/src/cairn_interfaces` (ament_cmake, rosidl): msgs from architecture §7.
2. Repo-root `cairn_ai/` Python package with `pyproject.toml`; host venv via `uv` (mediapipe, opencv, numpy, pytest).
   Check MediaPipe arm64 wheels for Python 3.12 on macOS and in the container before committing to it.
3. `cairn_ai.speech`: grammar-based parser (text → action/target/qualifier/confidence) + tests; Vosk adapter optional.
4. `cairn_ai.gesture` and `cairn_ai.head_pose`: landmark → label/angles functions, tested on synthetic landmarks;
   webcam adapters optional.
5. `cairn_perception` ROS package: scenario player publishing the three observation topics from YAML.
6. Update docs/todo/handoff; commit; push to `origin/main`.

## Resuming
Read README.md, todo.md, this file, docs/architecture.md. Run `open -a Docker && scripts/cairn.sh test`.
User preference: commit and push each tested milestone to `origin/main` (never force-push).
