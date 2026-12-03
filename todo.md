# CAIRN TODO

## Done
- [x] Phase 0: machine/repo inspection, environment choice (Docker, D1), architecture, roadmap
- [x] Docker image `cairn:jazzy` (Jazzy, gz-sim 8.15, Nav2, SLAM Toolbox), verified versions
- [x] `cairn_description`: diff-drive URDF/Xacro, LiDAR, RGB-D, IMU (tested: tree, sensors, wheel geometry)
- [x] `cairn_simulation`: world generator + SDF, locations.yaml, bridge, pedestrian driver, launch
- [x] Headless sim launch test: sensors publish, robot drives on /cmd_vel (passes)

## Current: Phase 2, navigation
- [ ] `cairn_navigation` package: Nav2 params tuned for 0.2 m radius robot
- [ ] Build map with SLAM Toolbox (scripted exploration / teleop route), save `maps/cairn_home.{yaml,pgm}`
- [ ] AMCL localization on saved map; initial pose from `locations.yaml` spawn
- [ ] Goal-sending script: visit every destination in locations.yaml, record success/time/path length
- [ ] Launch test: robot reaches `kitchen` from spawn
- [ ] Verify pedestrians actually move (check scan/pose) and Nav2 replans around them

## Next phases
- [ ] Phase 3: `cairn_interfaces` msgs; `cairn_ai` (ROS-free) speech parser (typed/Vosk), gesture (MediaPipe + replay), head pose (solvePnP + replay); scenario player
- [ ] Phase 4: synthetic multimodal dataset + validation; rule-based fusion; LogReg + MLP; models A–E comparison; calibration
- [ ] Phase 5: Gymnasium nav env, PPO (SB3), reactive baseline, evaluation over seeds
- [ ] Phase 6: task manager + bringup: input → fusion → clarify/execute → Nav2 → feedback
- [ ] Phase 7: experiments, figures, technical report, demo video

## Bugs / known issues
- gz prints harmless "gz_frame_id not defined in SDF" warnings (the tag is still honoured by gz-sensors 8).

## Blockers
- None. Optional: GUI/RViz needs noVNC or XQuartz setup (not required for tests).

## Deferred (not needed yet)
- CONTRIBUTING.md, CHANGELOG.md (git history serves for now), GitHub Actions CI.
